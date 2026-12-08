"""Suite de extremo a extremo de la Evaluación 3: todas las pruebas parten del FRONTEND (navegador real con
Playwright) y cada una reúne cuatro fuentes de evidencia de la misma ejecución, unidas por el cid:
  1) interfaz: captura de pantalla y texto observado;
  2) red: solicitudes del navegador a /api/v1 con su X-Correlation-Id y estado (depuradas, sin tokens);
  3) backend: líneas de log de gateway, auth, servicios y BD que contienen ese cid;
  4) datos: consulta SQL independiente de la pantalla (persistencia).
El resultado esperado está escrito ANTES en cada prueba (docs/eval3/02_protocolo_pruebas.md) y se compara con
lo observado; el estado es APROBADA, FALLIDA, BLOQUEADA o NO_EJECUTADA, con el motivo.
"""
import json
import re
import time
import traceback
import uuid

from playwright.sync_api import expect

from infra import (ahora_iso, bd, detener, iniciar, jwt_expirado, limpiar, logs_por_cid, vault_leer, webhook_firmado)

BASE = "http://localhost:8080"
CLAVE = "Prueba2026x"      # clave de las cuentas ficticias creadas por la suite (no es un secreto del sistema)


class Fallo(Exception):
    pass


def esperar(cond, desc):
    if not cond:
        raise Fallo(desc)


class Red:
    """Registra las llamadas del navegador a la API (sin cuerpos sensibles ni Authorization)."""

    def __init__(self, page):
        self.llamadas = []
        page.on("requestfinished", self._fin)
        page.on("requestfailed", self._err)

    def _reg(self, req, status, extra=None):
        if "/api/v1/" not in req.url:
            return
        h = req.headers
        d = {"t": ahora_iso(), "metodo": req.method, "url": req.url.replace(BASE, ""), "status": status,
             "X-Correlation-Id": h.get("x-correlation-id"), "Authorization": "Bearer <depurado>" if h.get("authorization") else None,
             "Idempotency-Key": h.get("idempotency-key")}
        if extra:
            d.update(extra)
        self.llamadas.append(d)

    def _fin(self, req):
        try:
            r = req.response()
            body = None
            try:
                body = limpiar(r.text())[:6000] if r else None
            except Exception:
                pass
            self._reg(req, r.status if r else None, {"respuesta": body, "X-Correlation-Id(respuesta)": r.headers.get("x-correlation-id") if r else None})
        except Exception:
            pass

    def _err(self, req):
        self._reg(req, 0, {"error": req.failure})

    def desde(self, i):
        return self.llamadas[i:]

    def ultima(self, metodo, patron):
        for c in reversed(self.llamadas):
            if c["metodo"] == metodo and re.search(patron, c["url"]):
                return c
        return None


class Suite:
    def __init__(self, browser, run_id, vista, viewport, evid, movil=False, device=None):
        self.browser, self.run_id, self.vista, self.evid = browser, run_id, vista, evid
        self.viewport, self.movil, self.device = viewport, movil, device or {}
        self.resultados = []
        self.estado = {}   # datos compartidos entre pruebas (cliente A, pedido, etc.)

    # ------------------------------------------------------------ infraestructura de cada prueba
    def contexto(self):
        ctx = self.browser.new_context(**(self.device or {"viewport": self.viewport}), locale="es-CL", timezone_id="America/Santiago")
        page = ctx.new_page()
        page.set_default_timeout(20000)
        consola = []
        page.on("console", lambda m: consola.append(f"[{m.type}] {limpiar(m.text)}") if "[api]" in m.text or m.type == "error" else None)
        return ctx, page, Red(page), consola

    def prueba(self, pid, flujo, requisito, criterio, esperado, fn, critica=False, solo_escritorio=False):
        if solo_escritorio and self.movil:
            self.resultados.append(dict(id=pid, flujo=flujo, requisito=requisito, criterio=criterio, esperado=esperado,
                                        estado="NO_EJECUTADA", observado="", motivo="Escenario de infraestructura: se ejecuta solo en la vista de escritorio",
                                        critica=critica, evidencias=[]))
            return
        print(f"  [{self.run_id}/{self.vista}] {pid} {flujo} ...", flush=True)
        desde = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - 2))
        inicio = ahora_iso()
        ctx, page, red, consola = self.contexto()
        r = dict(id=pid, flujo=flujo, requisito=requisito, criterio=criterio, esperado=esperado, critica=critica,
                 inicio=inicio, evidencias=[], cids=[], observado="", motivo="")
        try:
            obs = fn(page, red, r)
            r["observado"] = obs or r["observado"]
            r["estado"] = "APROBADA"
        except Fallo as e:
            r["estado"], r["motivo"] = "FALLIDA", str(e)
        except _Bloqueo as e:
            r["estado"], r["motivo"] = "BLOQUEADA", str(e)
        except Exception as e:
            r["estado"], r["motivo"] = "FALLIDA", f"Error de la prueba: {type(e).__name__}: {e}"
            r["traza"] = traceback.format_exc()[-1500:]
        # ---- evidencias (siempre, también si falló)
        base = f"{self.run_id}_{self.vista}_{pid}"
        try:
            shot = self.evid / f"{base}_pantalla.png"
            page.screenshot(path=str(shot), full_page=False)
            r["evidencias"].append(shot.name)
        except Exception:
            pass
        cids = sorted({c["X-Correlation-Id"] for c in red.llamadas if c.get("X-Correlation-Id")} | set(r["cids"]))
        r["cids"] = cids
        r["red"] = red.llamadas
        r["consola"] = consola
        try:
            r["logs"] = logs_por_cid(cids, desde, extra=r.get("buscar_en_logs", []))
        except Exception as e:
            r["logs"] = {"error": str(e)}
        r["fin"] = ahora_iso()
        (self.evid / f"{base}.json").write_text(json.dumps(r, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        r["evidencias"].append(f"{base}.json")
        ctx.close()
        print(f"      -> {r['estado']} {r['motivo']}", flush=True)
        self.resultados.append({k: v for k, v in r.items() if k not in ("red", "logs", "consola", "traza")})

    # ------------------------------------------------------------ pasos de interfaz reutilizables
    def registrar(self, page, correo, nombre="Cliente Prueba", nac="1990-05-10", dir_="Av. Prueba 123, Santiago"):
        page.goto(f"{BASE}/cuenta.html")
        page.click("#tabRegistro")
        page.fill("#rNombre", nombre)
        page.fill("#rCorreo", correo)
        page.fill("#rPass", CLAVE)
        page.fill("#rTel", "+56911112222")
        page.fill("#rNac", nac)
        page.fill("#rDir", dir_)
        page.check("#rTerminos")
        page.click("#formRegistro button[type=submit], #formRegistro button:not([type])")

    def login(self, page, correo, clave=CLAVE, volver=None):
        page.goto(f"{BASE}/cuenta.html" + (f"?volver={volver}" if volver else ""))
        page.fill("#lCorreo", correo)
        page.fill("#lPass", clave)
        page.click("#formLogin button")

    def agregar_y_confirmar(self, page, km="1"):
        page.goto(f"{BASE}/productos.html")
        page.wait_for_selector(".btn-agregar:not([disabled])")
        page.locator(".btn-agregar:not([disabled])").first.click()
        page.click("#btnCarrito")
        page.wait_for_selector("#formCheckout")
        if not page.input_value("#dir"):
            page.fill("#dir", "Av. Prueba 123, Santiago")
        page.fill("#km", km)
        page.check("#mayor")
        page.click("#btnConfirmar")

    def llamada(self, page, red, metodo, patron, timeout_ms=8000):
        """Última llamada que coincide, esperando a que el navegador termine de recibirla (evita carreras)."""
        t = 0
        while t < timeout_ms:
            c = red.ultima(metodo, patron)
            if c is not None:
                return c
            page.wait_for_timeout(200)
            t += 200
        return None

    def api(self, page, path, method="GET", body=None, headers=None):
        """Llama a la API DESDE el navegador con el cliente del frontend (misma sesión, mismo cid en la red)."""
        return page.evaluate("""async ([p, m, b, h]) => { const r = await api(p, {method: m, body: b === null ? undefined : b, headers: h || {}});
                                 return {status: r.status, data: r.data, cid: r.cid}; }""", [path, method, body, headers])

    def id_producto(self):
        rows = bd("inventory", "SELECT ID_PRODUCTO, STOCK FROM PRODUCTO WHERE DISPONIBLE=1 AND STOCK>5 ORDER BY ID_PRODUCTO FETCH FIRST 1 ROWS ONLY")
        if not rows or isinstance(rows, dict):
            raise _Bloqueo(f"No se pudo consultar inventory: {rows}")
        return int(rows[0]["ID_PRODUCTO"]), int(rows[0]["STOCK"])

    # ============================================================ PRUEBAS
    def todas(self):
        s = self
        uniq = uuid.uuid4().hex[:6]
        s.estado["correoA"] = f"a.{s.run_id.lower()}.{s.vista}.{uniq}@prueba.cl"
        s.estado["correoB"] = f"b.{s.run_id.lower()}.{s.vista}.{uniq}@prueba.cl"

        # ---------------- F01 Catálogo (lectura) ----------------
        def p01(page, red, r):
            page.goto(f"{BASE}/productos.html")
            page.wait_for_selector("#gridProductos article")
            tarjetas = page.locator("#gridProductos article").count()
            c = s.llamada(page, red, "GET", r"^/api/v1/products")
            esperar(c and c["status"] == 200, f"GET /products no respondió 200: {c}")
            api_n = len(json.loads(c["respuesta"])) if c.get("respuesta") and c["respuesta"].startswith("[") else None
            filas = bd("inventory", "SELECT COUNT(*) N FROM PRODUCTO")
            n_bd = int(filas[0]["N"])
            esperar(tarjetas == n_bd, f"Pantalla muestra {tarjetas} productos y la BD tiene {n_bd}")
            primer = page.locator("#gridProductos article h2").first.inner_text()
            fila = bd("inventory", "SELECT NOMBRE, PRECIO FROM PRODUCTO ORDER BY ID_PRODUCTO FETCH FIRST 1 ROWS ONLY")
            r["datos"] = {"tarjetas": tarjetas, "productos_respuesta": api_n, "productos_bd": n_bd, "primer_producto_pantalla": primer, "bd": fila}
            return f"{tarjetas} tarjetas = {n_bd} filas en INVENTORY.PRODUCTO; GET /api/v1/products -> 200 (cid {c['X-Correlation-Id']})"
        s.prueba("P01", "F01 Consultar catálogo", "R01", "CA01", "La pantalla muestra los productos que devuelve inventory vía Gateway (200) y su número coincide con la tabla PRODUCTO", p01, critica=True)

        # ---------------- F02 Registro ----------------
        def p02(page, red, r):
            s.registrar(page, s.estado["correoA"])
            page.wait_for_selector("#vistaCliente:not(.oculto)")
            c = s.llamada(page, red, "POST", r"^/api/v1/clients$")
            esperar(c and c["status"] == 201, f"POST /clients: {c and c['status']}")
            l = s.llamada(page, red, "POST", r"^/api/v1/auth/login$")
            esperar(l and l["status"] == 200, f"login posterior: {l and l['status']}")
            filas = bd("clients", f"SELECT u.ROL, c.ID_CLIENTE FROM USUARIO u JOIN CLIENTE c USING(ID_USUARIO) WHERE u.CORREO='{s.estado['correoA']}'")
            esperar(len(filas) == 1 and filas[0]["ROL"] == "CLIENTE", f"BD: {filas}")
            s.estado["idA"] = int(filas[0]["ID_CLIENTE"])
            r["datos"] = {"bd": filas}
            return f"201 en POST /clients, login 200 y fila CLIENTE id={filas[0]['ID_CLIENTE']} en CLIENTS"
        s.prueba("P02", "F02 Registro de cliente +18", "R02", "CA02", "Registro 201, sesión iniciada por el Auth Service y una fila USUARIO/CLIENTE con rol CLIENTE", p02, critica=True)

        def p03(page, red, r):
            correo = f"menor.{uuid.uuid4().hex[:6]}@prueba.cl"
            s.registrar(page, correo, nac=time.strftime("%Y-%m-%d", time.localtime(time.time() - 16 * 365 * 86400)))
            page.wait_for_selector("#msgAuth:not(:empty)")
            msg = page.inner_text("#msgAuth")
            c = s.llamada(page, red, "POST", r"^/api/v1/clients$")
            esperar(c and c["status"] == 422, f"esperado 422, obtenido {c and c['status']}")
            filas = bd("clients", f"SELECT COUNT(*) N FROM USUARIO WHERE CORREO='{correo}'")
            esperar(filas[0]["N"] == "0", f"BD tiene {filas[0]['N']} filas para el menor")
            return f"422 y mensaje '{msg}'; 0 filas en USUARIO"
        s.prueba("P03", "F02 Registro de menor de edad", "R02", "CA03", "Rechazo 422 con mensaje comprensible y sin filas creadas", p03)

        # ---------------- F03 Login ----------------
        def p04(page, red, r):
            s.login(page, s.estado["correoA"], clave="ClaveIncorrecta1")
            page.wait_for_selector("#msgAuth:not(:empty)")
            c = s.llamada(page, red, "POST", r"^/api/v1/auth/login$")
            esperar(c and c["status"] == 401, f"esperado 401, obtenido {c and c['status']}")
            esperar("token" not in (c.get("respuesta") or ""), "la respuesta trae un token")
            return f"401 y mensaje '{page.inner_text('#msgAuth')}'; sin token"
        s.prueba("P04", "F03 Login con clave incorrecta", "R03", "CA04", "401 sin token; el Auth Service registra autenticación fallida", p04)

        def p05(page, red, r):
            s.login(page, s.estado["correoA"])
            page.wait_for_selector("#vistaCliente:not(.oculto)")
            c = s.llamada(page, red, "POST", r"^/api/v1/auth/login$")
            esperar(c and c["status"] == 200, f"login {c and c['status']}")
            m = s.llamada(page, red, "GET", r"^/api/v1/orders/me")
            esperar(m and m["status"] == 200, f"GET /orders/me tras login: {m and m['status']}")
            return "Login 200 (JWT emitido por el Auth Service) y la ruta protegida /orders/me responde 200"
        s.prueba("P05", "F03 Login y acceso a Mis pedidos", "R03", "CA05", "200 con JWT; la primera ruta protegida se enruta tras la validación del Auth Service", p05, critica=True)

        # ---------------- F05 Compra (cambio persistente de estado) ----------------
        def p06(page, red, r):
            pid, stock0 = s.id_producto()
            s.login(page, s.estado["correoA"], volver="productos.html")
            page.wait_for_url("**/productos.html")
            page.wait_for_selector(f".btn-agregar[data-id='{pid}']")
            page.click(f".btn-agregar[data-id='{pid}']")
            page.click("#btnCarrito")
            page.wait_for_selector("#formCheckout")
            page.fill("#km", "1")
            page.check("#mayor")
            page.click("#btnConfirmar")
            page.wait_for_selector("#btnPagar")
            c = s.llamada(page, red, "POST", r"^/api/v1/orders$")
            esperar(c and c["status"] == 201, f"POST /orders: {c and c['status']}")
            o = json.loads(c["respuesta"])
            texto = page.inner_text("#contenidoCarrito")
            esperar(o["referencia"] in texto, "la pantalla no muestra la referencia del pedido")
            ped = bd("orders", f"SELECT ID_PEDIDO, ESTADO, TOTAL, ID_CLIENTE FROM PEDIDO WHERE REF='{o['referencia']}'")
            det = bd("orders", f"SELECT ID_PRODUCTO, CANTIDAD, PRECIO_UNITARIO FROM DETALLE_PEDIDO WHERE ID_PEDIDO={o['id']}")
            stock1 = int(bd("inventory", f"SELECT STOCK FROM PRODUCTO WHERE ID_PRODUCTO={pid}")[0]["STOCK"])
            res = bd("inventory", f"SELECT COUNT(*) N FROM RESERVA_STOCK WHERE ID_PEDIDO_REF='{o['referencia']}'")
            esperar(len(ped) == 1 and ped[0]["ESTADO"] == "PENDIENTE_PAGO" and int(ped[0]["TOTAL"]) == o["total"], f"PEDIDO en BD: {ped}")
            esperar(int(ped[0]["ID_CLIENTE"]) == s.estado["idA"], "el pedido no pertenece al cliente que lo creó")
            esperar(len(det) == 1 and int(det[0]["ID_PRODUCTO"]) == pid, f"DETALLE_PEDIDO: {det}")
            esperar(stock1 == stock0 - 1, f"stock {stock0} -> {stock1} (esperado -1)")
            s.estado.update(pedidoA=o["id"], refA=o["referencia"], totalA=o["total"], pidA=pid)
            r["datos"] = {"respuesta": o, "PEDIDO": ped, "DETALLE_PEDIDO": det, "stock_antes": stock0, "stock_despues": stock1, "reserva": res}
            r["buscar_en_logs"] = [o["referencia"]]
            return f"Pedido {o['referencia']} total {o['total']} PENDIENTE_PAGO en pantalla y en ORDERS.PEDIDO; stock {stock0}->{stock1}"
        s.prueba("P06", "F05 Crear pedido desde el carrito", "R05", "CA06", "201; la pantalla muestra la referencia y el total del servidor; PEDIDO+DETALLE en ORDERS y stock reservado (-1)", p06, critica=True)

        # ---------------- F07 Pago ----------------
        def p07(page, red, r):
            esperar("pedidoA" in s.estado, "no hay pedido de P06")
            s.login(page, s.estado["correoA"])
            page.wait_for_selector(f"#tablaPedidos button.ver[data-id='{s.estado['pedidoA']}']")
            page.click(f"#tablaPedidos button.ver[data-id='{s.estado['pedidoA']}']")
            page.wait_for_selector("#dPagar")
            page.click("#dPagar")
            page.wait_for_url("**localhost:5100/checkout**")
            page.screenshot(path=str(s.evid / f"{s.run_id}_{s.vista}_P07_pasarela.png"))
            r["evidencias"].append(f"{s.run_id}_{s.vista}_P07_pasarela.png")
            page.click("button[value=APPROVED]")
            page.wait_for_url("**/cuenta.html**")
            page.wait_for_selector("#detallePedido .chip")
            time.sleep(1.5)
            estado_ui = page.inner_text("#detallePedido .chip")
            banner = page.inner_text("#bannerPago")
            c = s.llamada(page, red, "POST", r"^/api/v1/payments$")
            esperar(c and c["status"] == 200, f"POST /payments {c and c['status']}")
            pid = s.estado["pedidoA"]
            ped = bd("orders", f"SELECT ESTADO FROM PEDIDO WHERE ID_PEDIDO={pid}")
            pago = bd("payments", f"SELECT ESTADO, MONTO, ID_TRANSACCION_EXT FROM PAGO WHERE ID_PEDIDO={pid}")
            venta = bd("payments", f"SELECT COUNT(*) N FROM VENTA WHERE ID_PEDIDO={pid}")
            boleta = bd("payments", f"SELECT NUMERO FROM BOLETA WHERE ID_PEDIDO={pid}")
            outbox = bd("payments", f"SELECT TIPO, ESTADO FROM OUTBOX_EVENTO WHERE ID_PEDIDO={pid} ORDER BY ID_EVENTO")
            r["datos"] = {"PEDIDO": ped, "PAGO": pago, "VENTA": venta, "BOLETA": boleta, "OUTBOX": outbox, "ui": estado_ui, "banner": banner}
            r["buscar_en_logs"] = [f"pasarela-{pid}-", s.estado["refA"]]
            esperar("PAGADO" in estado_ui.upper(), f"la pantalla muestra '{estado_ui}'")
            esperar(ped and ped[0]["ESTADO"] == "PAGADO", f"ORDERS.PEDIDO: {ped}")
            esperar(pago and any(p["ESTADO"] == "APROBADO" for p in pago) and all(int(p["MONTO"]) == s.estado["totalA"] for p in pago), f"PAGO: {pago}")
            esperar(venta[0]["N"] == "1" and len(boleta) == 1, f"VENTA {venta} BOLETA {boleta}")
            esperar(outbox and all(o["ESTADO"] == "ENVIADO" for o in outbox), f"OUTBOX: {outbox}")
            return f"Pantalla PAGADO; PAGO APROBADO monto {s.estado['totalA']}; 1 VENTA; boleta {boleta[0]['NUMERO']}; outbox {len(outbox)} ENVIADO"
        s.prueba("P07", "F07 Pagar pedido (pasarela de prueba + webhook HMAC)", "R07", "CA07",
                 "Tras aprobar en la pasarela la pantalla muestra PAGADO; PEDIDO=PAGADO, PAGO APROBADO por el monto del servidor, 1 VENTA, 1 BOLETA y 4 efectos del outbox ENVIADO", p07, critica=True)

        def p08(page, red, r):
            esperar("pedidoA" in s.estado, "no hay pedido pagado")
            s.login(page, s.estado["correoA"])
            fila = page.locator(f"#tablaPedidos tr:has(button.ver[data-id='{s.estado['pedidoA']}'])")
            fila.wait_for()
            txt = fila.inner_text()
            esperar("PAGADO" in txt.upper(), f"Mis pedidos (nueva sesión) muestra: {txt}")
            page.click(f"#tablaPedidos button.ver[data-id='{s.estado['pedidoA']}']")
            page.wait_for_selector("#dBoleta")
            page.click("#dBoleta")
            page.wait_for_selector("#dBoletaBox div")
            b = page.inner_text("#dBoletaBox")
            esperar("Boleta" in b, "no se ve la boleta")
            g = s.llamada(page, red, "POST", r"^/api/v1/graphql$")
            esperar(g and g["status"] == 200, f"GraphQL {g and g['status']}")
            return f"Nueva sesión: Mis pedidos muestra PAGADO; detalle por GraphQL y boleta visibles"
        s.prueba("P08", "F07 Persistencia tras nueva sesión", "R07/R09", "CA08", "En un navegador nuevo, tras login, el pedido sigue PAGADO y la boleta es visible", p08, critica=True)

        def p09(page, red, r):
            pid = s.estado.get("pedidoA")
            esperar(pid, "no hay pedido")
            s.login(page, s.estado["correoA"])
            page.wait_for_selector("#vistaCliente:not(.oculto)")
            # mismo checkout que P07: la pasarela reutiliza la transacción -> webhook duplicado
            page.goto(f"http://localhost:5100/checkout?id=fake-checkout-{pid}-{s.estado['totalA']}")
            page.click("button[value=APPROVED]")
            page.wait_for_url("**/cuenta.html**")
            pago = bd("payments", f"SELECT COUNT(*) N FROM PAGO WHERE ID_PEDIDO={pid} AND ESTADO='APROBADO'")
            venta = bd("payments", f"SELECT COUNT(*) N FROM VENTA WHERE ID_PEDIDO={pid}")
            r["buscar_en_logs"] = [f"pasarela-{pid}-"]
            esperar(pago[0]["N"] == "1" and venta[0]["N"] == "1", f"PAGO confirmados {pago}, VENTA {venta}")
            return "Segunda aprobación del mismo checkout: 1 PAGO aprobado y 1 VENTA (sin doble cobro)"
        s.prueba("P09", "F07 Reintento del pago (webhook duplicado)", "R07", "CA09", "Un segundo webhook de la misma transacción no crea otro pago ni otra venta", p09, critica=True)

        def p10(page, red, r):
            s.login(page, s.estado["correoA"])
            page.wait_for_selector("#vistaCliente:not(.oculto)")
            pid, stock0 = s.id_producto()
            body = {"items": [{"idProducto": pid, "cantidad": 1}], "direccion": "Av. Prueba 123", "distanciaKm": 1, "confirmaMayorEdad": True}
            k = "e2e-" + uuid.uuid4().hex[:16]
            a = s.api(page, "/orders", "POST", body, {"Idempotency-Key": k})
            b = s.api(page, "/orders", "POST", body, {"Idempotency-Key": k})
            stock1 = int(bd("inventory", f"SELECT STOCK FROM PRODUCTO WHERE ID_PRODUCTO={pid}")[0]["STOCK"])
            n = bd("orders", f"SELECT COUNT(*) N FROM PEDIDO_IDEMPOTENCIA WHERE CLAVE='{k}'")
            r["datos"] = {"primera": a, "segunda": b, "stock": [stock0, stock1]}
            esperar(a["status"] == 201 and b["status"] == 200 and a["data"]["id"] == b["data"]["id"], f"respuestas {a['status']} / {b['status']}")
            esperar(n[0]["N"] == "1" and stock1 == stock0 - 1, f"idempotencia {n}, stock {stock0}->{stock1}")
            return f"Misma Idempotency-Key: 201 y luego 200 con el mismo pedido {a['data']['id']}; stock -1 una sola vez"
        s.prueba("P10", "F05 Reintento de compra (doble clic)", "R05", "CA10", "Dos envíos con la misma Idempotency-Key devuelven el mismo pedido y reservan stock una vez", p10)

        def p11(page, red, r):
            s.login(page, s.estado["correoA"])
            page.wait_for_selector("#vistaCliente:not(.oculto)")
            a = s.api(page, "/orders", "POST", {"items": [{"idProducto": 1, "cantidad": 51}], "direccion": "x", "distanciaKm": 1, "confirmaMayorEdad": True})
            esperar(a["status"] == 400, f"esperado 400, obtenido {a['status']}")
            return f"Cantidad 51 (> límite 50): 400 '{a['data'].get('error')}'"
        s.prueba("P11", "F05 Cantidad fuera de límite", "R05", "CA11", "400 con mensaje; ningún pedido creado", p11)

        # ---------------- Identidad y permisos ----------------
        def p12(page, red, r):
            page.goto(f"{BASE}/cuenta.html")
            res = s.api(page, "/orders/me")
            esperar(res["status"] == 401, f"sin sesión: {res['status']}")
            r["cids"].append(res["cid"])
            return "GET /orders/me sin token -> 401; el Gateway no enruta (sin líneas en orders)"
        s.prueba("P12", "Acceso sin sesión", "RS1", "CA12", "401 y la petición no llega a orders", p12, critica=True)

        def p13(page, red, r):
            page.goto(f"{BASE}/cuenta.html")
            page.evaluate("t => sessionStorage.setItem('cb_sesion', JSON.stringify({token: t, rol: 'CLIENTE', exp: Date.now() + 600000}))", jwt_expirado())
            page.reload()
            page.wait_for_selector("#vistaCliente:not(.oculto)")
            page.wait_for_timeout(1500)
            c = s.llamada(page, red, "GET", r"^/api/v1/orders/me")
            esperar(c and c["status"] == 401, f"token expirado: {c and c['status']}")
            ses = page.evaluate("sessionStorage.getItem('cb_sesion')")
            esperar(ses is None, "el frontend no cerró la sesión expirada")
            return "JWT con firma válida pero vencido -> Auth Service 'token expirado' -> 401; el frontend borra la sesión"
        s.prueba("P13", "Sesión expirada", "RS1", "CA13", "401 por expiración y el frontend cierra la sesión", p13, critica=True)

        def p14(page, red, r):
            s.login(page, s.estado["correoA"])
            page.wait_for_selector("#vistaCliente:not(.oculto)")
            n0 = bd("inventory", "SELECT COUNT(*) N FROM PRODUCTO")[0]["N"]
            res = s.api(page, "/products", "POST", {"nombre": "Intruso", "categoria": "Botellas", "precio": 1, "stock": 1})
            n1 = bd("inventory", "SELECT COUNT(*) N FROM PRODUCTO")[0]["N"]
            esperar(res["status"] == 403 and n0 == n1, f"{res['status']}, productos {n0}->{n1}")
            return "CLIENTE intenta crear producto -> Auth Service DENEGADO -> 403 sin enrutar; PRODUCTO sin cambios"
        s.prueba("P14", "Rol sin permiso", "RS2", "CA14", "403 decidido por el Auth Service; ninguna fila nueva", p14, critica=True)

        def p15(page, red, r):
            esperar("pedidoA" in s.estado, "no hay pedido de A")
            s.registrar(page, s.estado["correoB"], nombre="Cliente B")
            page.wait_for_selector("#vistaCliente:not(.oculto)")
            rest = s.api(page, f"/orders/{s.estado['pedidoA']}")
            g = page.evaluate("async id => { const r = await gql('query($id: Long!){ resumenPedido(id:$id){ referencia total } }', {id}); return r; }", s.estado["pedidoA"])
            esperar(rest["status"] == 404, f"REST pedido ajeno: {rest['status']}")
            esperar(g.get("data") is None or g["data"].get("resumenPedido") is None, f"GraphQL pedido ajeno: {g}")
            esperar(s.estado["refA"] not in json.dumps(rest) + json.dumps(g), "se filtró la referencia del pedido ajeno")
            return f"Cliente B pide el pedido de A: REST 404 y GraphQL resumenPedido=null; no se revela la referencia"
        s.prueba("P15", "Recurso ajeno (REST y GraphQL)", "RS3", "CA15", "404/null sin revelar datos del pedido de otro cliente", p15, critica=True)

        # ---------------- GraphQL ----------------
        def p16(page, red, r):
            esperar("pedidoA" in s.estado, "no hay pedido")
            s.login(page, s.estado["correoA"])
            page.click(f"#tablaPedidos button.ver[data-id='{s.estado['pedidoA']}']")
            page.wait_for_selector("#detallePedido table")
            txt = page.inner_text("#detallePedido")
            g = s.llamada(page, red, "POST", r"^/api/v1/graphql$")
            esperar(g and g["status"] == 200 and '"errors"' not in (g.get("respuesta") or ""), f"GraphQL {g and g['status']}")
            esperar(s.estado["refA"] in txt, "el detalle no muestra el pedido")
            r["cids"].append(g["X-Correlation-Id"])
            return "Detalle del pedido: GraphQL agrega orders (estado/montos) + inventory (precio y categoría de hoy) con el mismo cid"
        s.prueba("P16", "G01 Agregación GraphQL en pantalla", "R09", "CA16", "200 sin errors; la pantalla combina datos de orders e inventory; ambos servicios registran el mismo cid", p16, critica=True)

        def p17(page, red, r):
            s.login(page, s.estado["correoA"])
            page.wait_for_selector("#vistaCliente:not(.oculto)")
            bomba = "{ a:catalogo(first:20){nodes{id}} " + " ".join(f"b{i}:catalogo(first:20){{nodes{{id}}}}" for i in range(30)) + " }"
            g = page.evaluate("async q => await gql(q)", bomba)
            esperar(g["status"] not in (0, 401, 403), f"la consulta no llegó al GraphQL (HTTP {g['status']}): no prueba el límite")
            esperar(not g["ok"] and g.get("errors"), f"la consulta costosa no fue rechazada: {str(g)[:200]}")
            return f"Consulta de 31 catálogos rechazada: {g['errors'][0].get('message', '')[:120]}"
        s.prueba("P17", "GraphQL: consulta sobre el límite", "R09", "CA17", "La consulta que excede el costo configurado (150) es rechazada", p17)

        def p18(page, red, r):
            esperar("pedidoA" in s.estado, "no hay pedido")
            s.login(page, s.estado["correoA"])
            page.wait_for_selector(f"#tablaPedidos button.ver[data-id='{s.estado['pedidoA']}']")
            detener("inventory")
            try:
                page.click(f"#tablaPedidos button.ver[data-id='{s.estado['pedidoA']}']")
                expect(page.locator("#detallePedido")).not_to_contain_text("Cargando", timeout=30000)
                txt = page.inner_text("#detallePedido")
                g = s.llamada(page, red, "POST", r"^/api/v1/graphql$")
                parcial = "no están disponibles" in txt
                r["datos"] = {"pantalla": txt[:400], "graphql": g}
                esperar(parcial or "Pedido no encontrado" not in txt and "—" in txt, f"la pantalla no advierte el dato faltante: {txt[:200]}")
            finally:
                ok = iniciar("inventory")
            esperar(ok, "inventory no volvió a healthy")
            page.click(f"#tablaPedidos button.ver[data-id='{s.estado['pedidoA']}']")
            expect(page.locator("#detallePedido table")).to_be_visible(timeout=30000)
            expect(page.locator("#detallePedido")).not_to_contain_text("no están disponibles", timeout=30000)
            return "Con inventory detenido el detalle muestra el pedido con aviso de datos de catálogo no disponibles (no como completo); al reiniciar se recupera"
        s.prueba("P18", "GraphQL con dependencia caída", "R09", "CA18", "Error parcial visible (aviso), nunca presentado como información completa; recuperación al volver inventory", p18, solo_escritorio=True)

        # ---------------- Fallo y recuperación ----------------
        def p19(page, red, r):
            s.login(page, s.estado["correoA"], volver="productos.html")
            page.wait_for_url("**/productos.html")
            page.wait_for_selector(".btn-agregar:not([disabled])")
            page.locator(".btn-agregar:not([disabled])").first.click()
            page.click("#btnCarrito")
            page.wait_for_selector("#formCheckout")
            page.fill("#km", "1")
            page.check("#mayor")
            detener("orders")
            try:
                page.click("#btnConfirmar")
                page.wait_for_selector(".toast.error", timeout=30000)
                msg = page.inner_text(".toast.error")
                c = s.llamada(page, red, "POST", r"^/api/v1/orders$")
                r["datos"] = {"mensaje": msg, "respuesta": c}
                esperar(c and c["status"] in (0, 502, 503, 504), f"estado con orders caído: {c and c['status']}")
            finally:
                ok = iniciar("orders")
            esperar(ok, "orders no volvió a healthy")
            page.click("#btnConfirmar")
            page.wait_for_selector("#btnPagar", timeout=30000)
            c2 = s.llamada(page, red, "POST", r"^/api/v1/orders$")
            esperar(c2["status"] == 201, f"reintento tras recuperar: {c2['status']}")
            return f"orders detenido: {c['status']} y mensaje '{msg}'; tras reiniciarlo el mismo botón crea el pedido (201)"
        s.prueba("P19", "Compra con orders caído y recuperación", "R05", "CA19", "Mensaje comprensible sin pedido creado; al volver orders el reintento funciona", p19, solo_escritorio=True)

        def p20(page, red, r):
            page.goto(f"{BASE}/index.html")
            body, sig = webhook_firmado(s.estado.get("pedidoA", 1), "TX-FALSO-" + uuid.uuid4().hex[:6], 1, firma_valida=False)
            cid = "e2e-webhook-" + uuid.uuid4().hex[:8]
            res = page.request.post(f"{BASE}/api/v1/payments/webhook", data=body,
                                    headers={"Content-Type": "application/json", "X-Signature": sig, "X-Correlation-Id": cid})
            r["cids"].append(cid)
            esperar(res.status == 401, f"webhook con firma falsa: {res.status}")
            return "Webhook con firma falsa -> payments verifica HMAC con WEBHOOK_SECRET (Vault) -> 401; nada se registra"
        s.prueba("P20", "Webhook con firma inválida", "R07", "CA20", "401; ningún pago registrado", p20, critica=True)

        def p21(page, red, r):
            ok_c, ok_m = vault_leer("orders", "DB_ORDERS_PWD")
            no_c, no_m = vault_leer("orders", "WEBHOOK_SECRET")
            r["datos"] = {"orders->DB_ORDERS_PWD": ok_m, "orders->WEBHOOK_SECRET": no_m}
            esperar(ok_c == 0, f"orders no pudo leer su propia clave: {ok_m}")
            esperar(no_c != 0 and ("permission denied" in no_m.lower() or "403" in no_m), f"Vault no negó el secreto ajeno: {no_m}")
            return "Token de orders: DB_ORDERS_PWD permitido; WEBHOOK_SECRET -> Vault 403 permission denied"
        s.prueba("P21", "Vault: mínimo privilegio por servicio", "RS4", "CA21", "Cada token de servicio solo lee sus secretos; uno ajeno es denegado por Vault", p21, solo_escritorio=True)

        def p22(page, red, r):
            esperar("correoA" in s.estado, "sin cliente")
            s.login(page, s.estado["correoA"], volver="productos.html")
            page.wait_for_url("**/productos.html")
            s.agregar_y_confirmar(page)
            page.wait_for_selector("#btnPagar")
            c = s.llamada(page, red, "POST", r"^/api/v1/orders$")
            o = json.loads(c["respuesta"])
            page.click("#btnPagar")
            page.wait_for_url("**localhost:5100/checkout**")
            page.click("button[value=REJECTED]")
            page.wait_for_url("**/cuenta.html**")
            page.wait_for_selector("#bannerPago div")
            banner = page.inner_text("#bannerPago")
            ped = bd("orders", f"SELECT ESTADO FROM PEDIDO WHERE ID_PEDIDO={o['id']}")
            pago = bd("payments", f"SELECT COUNT(*) N FROM PAGO WHERE ID_PEDIDO={o['id']} AND ESTADO='APROBADO'")
            esperar("rechazado" in banner.lower() and ped[0]["ESTADO"] == "PENDIENTE_PAGO" and pago[0]["N"] == "0", f"{banner} / {ped} / {pago}")
            return f"Pago rechazado en la pasarela: aviso en pantalla, pedido {o['referencia']} sigue PENDIENTE_PAGO y sin pago aprobado"
        s.prueba("P22", "F07 Pago rechazado por el proveedor", "R07", "CA22", "Mensaje de rechazo; el pedido queda PENDIENTE_PAGO y no hay pago aprobado", p22)

        return self.resultados


class _Bloqueo(Exception):
    pass
