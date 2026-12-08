#!/usr/bin/env python3
"""Pruebas de integración de extremo a extremo contra el despliegue real (docker compose).

Uso (Windows / macOS / Linux, sin dependencias externas):
    python scripts/smoke_test.py                 # funcionales + seguridad + concurrencia
    python scripts/smoke_test.py --resiliencia   # además: caída de inventory, reinicio y persistencia
                                                 # (usa `docker compose stop/start/restart`)
Lee WEBHOOK_SECRET y SEED_ADMIN_PWD desde ./secrets (o variables de entorno).
Guarda la evidencia en evidencia/smoke_<fecha>.txt y evidencia_pruebas.txt (última ejecución),
con commit de git, fecha y resultado de cada caso. Cada caso indica la regla y el ID de prueba
usado en docs/07_trazabilidad.md (T01..T85; T72..T85 = mejoras de integridad, ver ADR-002/003).
"""
import concurrent.futures as cf
import datetime
import hashlib
import hmac
import json
import os
import pathlib
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
WEB = os.environ.get("WEB", "http://localhost:8080")
GW = WEB + "/api/v1"
PASARELA = os.environ.get("PASARELA", "http://localhost:5100")
RESILIENCIA = "--resiliencia" in sys.argv


def secret(name: str) -> str:
    f = ROOT / "secrets" / name
    if f.exists():
        return f.read_text(encoding="ascii").strip()
    v = os.environ.get(name)
    if not v:
        sys.exit(f"Falta el secreto {name}: ejecuta `python scripts/gen_secrets.py` o define la variable.")
    return v


SECRET = secret("WEBHOOK_SECRET")
ADMIN_PWD = secret("SEED_ADMIN_PWD")
out, results = [], []


def call(method, path, body=None, token=None, headers=None, raw=None, base=GW, timeout=15):
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = "Bearer " + token
    h.update(headers or {})
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(base + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            txt = r.read()
            try:
                return r.status, json.loads(txt or b"null")
            except ValueError:
                return r.status, txt.decode(errors="replace")
    except urllib.error.HTTPError as e:
        txt = e.read()
        try:
            return e.code, json.loads(txt or b"null")
        except ValueError:
            return e.code, txt.decode(errors="replace")
    except OSError:
        return 0, None


def check(tid, name, cond, detail=""):
    results.append(bool(cond))
    line = f"[{'PASS' if cond else 'FAIL'}] {tid} {name} {detail}".rstrip()
    print(line)
    out.append(line)


def section(t):
    time.sleep(1.1)  # separa ventanas del rate limit (10 req/s por ruta y cliente) entre secciones
    print(f"\n== {t}")
    out.append(f"\n== {t}")


def port_closed(port):
    s = socket.socket()
    s.settimeout(2)
    try:
        return s.connect_ex(("127.0.0.1", port)) != 0
    finally:
        s.close()


def webhook(order_id, tx, amount, status="APPROVED"):
    body = json.dumps({"orderId": order_id, "txId": tx, "amount": amount, "status": status}).encode()
    sig = hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
    return call("POST", "/payments/webhook", raw=body, headers={"X-Signature": sig})


def gql(q, tok, variables=None):
    return call("POST", "/graphql", {"query": q, "variables": variables or {}}, tok)


def compose(*args):
    return subprocess.run(["docker", "compose", *args], cwd=ROOT, capture_output=True, text=True, timeout=300)


def wait_healthy(service, seconds=180):
    t0 = time.time()
    while time.time() - t0 < seconds:
        r = compose("ps", "--format", "json", service)
        if '"Health":"healthy"' in r.stdout.replace(" ", ""):
            return True
        time.sleep(3)
    return False


def git_commit():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip() or "sin-git"
    except OSError:
        return "sin-git"


stamp = datetime.datetime.now().strftime("%H%M%S%f")[:9]
out.append(f"Craft & Beer — smoke test  fecha={datetime.datetime.now().isoformat(timespec='seconds')}  commit={git_commit()}  web={WEB}")


def register(mail, nac="1990-01-01"):
    return call("POST", "/clients", {"nombre": "Test", "correo": mail, "password": "Clave1234", "fechaNacimiento": nac, "aceptaTerminos": True})


def login(mail, pwd="Clave1234"):
    s, r = call("POST", "/auth/login", {"correo": mail, "password": pwd})
    return r.get("token") if s == 200 and isinstance(r, dict) else None


# ---------------------------------------------------------------- 1. Frontera de red
section("Frontera de red y despliegue")
s, html = call("GET", "/index.html", base=WEB)
check("T01", "Frontend servido por web:8080", s == 200 and "Craft" in str(html))
check("T02", "API Gateway NO publicado en el host (5000)", port_closed(5000))
check("T03", "Oracle NO publicado en el host (1521)", port_closed(1521))
s, _ = call("GET", "/health", base=PASARELA)
check("T04", "Pasarela de prueba disponible", s == 200)
s, _ = call("POST", "/stock/reservations", {"ref": "X", "items": [{"idProducto": 1, "cantidad": 1}]})
check("T05", "Ruta interna /stock/reservations no existe en el Gateway -> 404", s == 404, f"(resp={s})")

# ---------------------------------------------------------------- 2. Registro y sesión
section("Registro, autenticación y edad")
s, _ = register(f"a{stamp}@t.cl"); check("T07", "Registro mayor de edad -> 201", s == 201)
s, _ = register(f"m{stamp}@t.cl", "2015-01-01"); check("T08", "Registro menor de edad -> 422 (Ley 19.925)", s == 422)
s, _ = register(f"a{stamp}@t.cl"); check("T09", "Correo duplicado -> 409", s == 409)
s, r = call("POST", "/auth/login", {"correo": f"a{stamp}@t.cl", "password": "Clave1234"}); check("T10", "Login OK -> 200 con JWT", s == 200 and r.get("token"))
tokA = r["token"]
register(f"b{stamp}@t.cl"); tokB = login(f"b{stamp}@t.cl")
s, _ = call("POST", "/auth/login", {"correo": f"a{stamp}@t.cl", "password": "mala"}); check("T11", "Login con clave incorrecta -> 401", s == 401)
s, meA = call("GET", "/clients/me", token=tokA)
check("T70", "Perfil propio -> 200 sin datos sensibles", s == 200 and "ID_CLIENTE" in meA and "PASSWORD_HASH" not in meA and "FECHA_NACIMIENTO" not in meA)
s, _ = call("PUT", f"/clients/{meA['ID_CLIENTE']}", {"nombre": "Intruso", "telefono": None, "direccion": None}, tokB)
check("T71", "Editar perfil ajeno -> 403", s == 403)
s, _ = call("GET", "/clients/1/eligibility", token=tokA)
check("T06", "Endpoint interno /clients/{id}/eligibility rechaza tráfico del Gateway (403/404)", s in (403, 404), f"(resp={s})")

# ---------------------------------------------------------------- 3. Autorización y suplantación
section("Autorización y suplantación de identidad")
s, _ = call("POST", "/orders", {"items": []}); check("T12", "Sin token -> 401", s == 401)
s, _ = call("GET", "/reports/sales", token=tokA, headers={"X-User-Role": "ADMIN", "X-User-Id": "1"})
check("T13", "Spoof X-User-Role no eleva privilegios -> 403", s == 403)
s, _ = call("GET", "/orders/me", token="eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIiwicm9sZSI6IkFETUlOIn0.firma-falsa")
check("T14", "JWT con firma falsa -> 401", s == 401)

# ---------------------------------------------------------------- 4. Catálogo y pedidos
section("Catálogo, pedidos y cálculo en servidor")
s, prods = call("GET", "/products"); check("T15", "Catálogo público -> 200", s == 200 and len(prods) > 0)
s, o = call("POST", "/orders", {"items": [{"idProducto": 1, "cantidad": 2}], "direccion": "Calle 1", "distanciaKm": 1, "confirmaMayorEdad": True}, tokA)
check("T16", "Crear pedido -> 201 y total = 2*3990", s == 201 and o["total"] == 7980, f"({o})")
oid = o["id"]
s, o2 = call("POST", "/orders", {"items": [{"idProducto": 1, "cantidad": 1, "precioUnitario": 1, "precio": 1}], "total": 1, "subtotal": 1,
                                 "direccion": "Calle 1", "distanciaKm": 1, "confirmaMayorEdad": True}, tokA)
check("T17", "Precio/total enviados por el navegador se ignoran (total=3990)", s == 201 and o2["total"] == 3990, f"({o2})")
s, o3 = call("POST", "/orders", {"items": [{"idProducto": 3, "cantidad": 1}], "direccion": "Lejos", "distanciaKm": 10, "confirmaMayorEdad": True}, tokA)
check("T18", "Despacho fuera de radio y < $25.000 cobra tarifa (3790+2990)", s == 201 and o3["costoEnvio"] == 2990 and o3["total"] == 6780, f"({o3})")
s, _ = call("GET", f"/orders/{oid}", token=tokB); check("T19", "Propiedad: otro cliente -> 404 sin datos", s == 404)
s, _ = call("GET", f"/orders/{oid}", token=tokB, headers={"X-Service-Key": "cualquiera", "X-Gateway-Token": "x"})
check("T20", "Cabeceras internas enviadas por el cliente se descartan -> 404", s == 404)
s, _ = call("GET", f"/orders/{oid}", token=tokA); check("T21", "Dueño ve su pedido -> 200", s == 200)
s, _ = call("POST", "/orders", {"items": [{"idProducto": 1, "cantidad": 99999}], "direccion": "x", "confirmaMayorEdad": True}, tokA); check("T22", "Cantidad excesiva -> 400", s == 400)
s, _ = call("POST", "/orders", {"items": [{"idProducto": 6, "cantidad": 16}], "direccion": "x", "confirmaMayorEdad": True}, tokA); check("T23", "Sin stock -> 409", s == 409)
s, _ = call("POST", "/orders", {"items": [{"idProducto": 1, "cantidad": 1}], "direccion": "x", "confirmaMayorEdad": False}, tokA); check("T24", "Sin confirmar mayoría de edad -> 422", s == 422)

# ---------------------------------------------------------------- 5. Pagos
section("Pagos: inicio, webhook firmado e idempotencia")
s, p = call("POST", "/payments", {"idPedido": oid, "metodo": "SERVIPAG"}, tokA)
check("T25", "Iniciar pago: monto = total del pedido y checkoutUrl", s == 200 and p["monto"] == 7980 and "checkout" in p.get("checkoutUrl", ""), f"({p})")
s, _ = call("POST", "/payments", {"idPedido": oid}, tokB); check("T26", "Iniciar pago de pedido ajeno -> 404", s == 404)
s, page = call("GET", f"/checkout?id=fake-checkout-{oid}-7980", base=PASARELA); check("T27", "Pasarela muestra checkout válido", s == 200 and "7.980" in str(page))
s, _ = call("GET", "/checkout?id=<script>", base=PASARELA); check("T28", "Pasarela rechaza checkout malformado -> 400", s == 400)
s, _ = webhook(oid, f"TX-{stamp}", 1, "APPROVED"); check("T29", "Webhook con monto alterado -> 422", s == 422)
s, _ = call("POST", "/payments/webhook", raw=b'{"orderId":1}', headers={"X-Signature": "bad"}); check("T30", "Webhook firma inválida -> 401", s == 401)
s, _ = call("POST", "/payments/webhook", raw=json.dumps({"orderId": oid, "txId": "X", "amount": 7980, "status": "APPROVED"}).encode())
check("T31", "Navegador sin firma no puede marcar pagado -> 401", s == 401)
s, r = webhook(oid, f"TX-{stamp}", 7980); check("T32", "Webhook válido -> confirmado", s == 200 and r.get("confirmado"))
s, r = webhook(oid, f"TX-{stamp}", 7980); check("T33", "Webhook duplicado idempotente (sin doble cobro)", s == 200 and r.get("duplicado"))
s, r = webhook(oid, f"TX-OTRA-{stamp}", 7980); check("T34", "Segunda transacción para pedido ya pagado -> duplicado", s == 200 and r.get("duplicado"))
s, r = call("GET", f"/orders/{oid}", token=tokA); check("T35", "Pedido queda PAGADO", r.get("estado") == "PAGADO", f"({r.get('estado')})")
s, r = call("GET", f"/receipts/{oid}", token=tokA); check("T36", "Boleta emitida", s == 200 and r["numero"].startswith("B-"))
s, _ = call("GET", f"/receipts/{oid}", token=tokB); check("T37", "Boleta ajena -> 404", s == 404)

# ---------------------------------------------------------------- 6. Anulación y stock
section("Anulación y recuperación de stock")
s, st0 = call("GET", "/products/2"); st = st0["stock"]
s, o4 = call("POST", "/orders", {"items": [{"idProducto": 2, "cantidad": 3}], "direccion": "Calle 2", "confirmaMayorEdad": True}, tokA)
s, st1 = call("GET", "/products/2"); check("T38", "Reserva descuenta stock", st1["stock"] == st - 3)
s, _ = call("PATCH", f"/orders/{o4['id']}/cancel", {"motivo": "prueba"}, tokB); check("T39", "Anular pedido ajeno -> 404", s == 404)
s, _ = call("PATCH", f"/orders/{o4['id']}/cancel", {"motivo": "prueba"}, tokA); check("T40", "Anular pedido -> 200", s == 200)
s, st2 = call("GET", "/products/2"); check("T41", "Anulación recupera stock", st2["stock"] == st)
s, _ = call("PATCH", f"/orders/{o4['id']}/cancel", {"motivo": "otra vez"}, tokA); check("T42", "Anular dos veces -> 409", s == 409)

# ---------------------------------------------------------------- 7. GraphQL
section("GraphQL Gateway privado")
s, r = gql("{ resumenPedido(id:%d){ referencia total items{ cantidad producto{ nombre } } } }" % oid, tokA)
check("T43", "resumenPedido agrega Orders+Inventory", s == 200 and r.get("data", {}).get("resumenPedido") and not r.get("errors"), f"({r})")
s, r = gql("{ resumenPedido(id:%d){ idCliente } }" % oid, tokA); check("T44", "Campo idCliente denegado a CLIENTE", bool(r.get("errors")))
s, r = gql("{ resumenPedido(id:%d){ referencia } }" % oid, tokB); check("T45", "Pedido ajeno -> null", s == 200 and r["data"]["resumenPedido"] is None)
s, r = gql("{ catalogo{ nodes{ id } } }", None); check("T46", "GraphQL sin token -> 401", s == 401)
s, r = gql("{ catalogo(first:5){ nodes{ id stockInterno } } }", tokA); check("T47", "stockInterno denegado a CLIENTE", bool(r and r.get("errors")))
bomb = "{ a:catalogo(first:20){nodes{id}} " + " ".join(f"b{i}:catalogo(first:20){{nodes{{id}}}}" for i in range(30)) + " }"
s, r = gql(bomb, tokA); check("T48", "Rechaza consulta de costo excesivo", bool(r and r.get("errors")))
s, r = gql("{ catalogo(first:500){ nodes{ id } } }", tokA); check("T49", "Limita tamaño de página", bool(r and r.get("errors")))
s, r = gql("{ __schema { types { name } } }", tokA); check("T50", "Introspección deshabilitada fuera de Development", bool(r and r.get("errors")))

# ---------------------------------------------------------------- 8. Roles staff
section("Roles de personal")
s, _ = call("GET", "/dispatch-orders", token=tokA); check("T51", "CLIENTE no accede a despacho -> 403", s == 403)
s, _ = call("POST", "/products", {"id": 99, "nombre": "x", "categoria": "x", "precio": 1, "stock": 1}, tokA); check("T52", "CLIENTE no crea productos -> 403", s == 403)
tokAdm = login("admin@craftbeer.cl", ADMIN_PWD)
tokCaj = login("cajero@craftbeer.cl", ADMIN_PWD)
tokD = login("despacho@craftbeer.cl", ADMIN_PWD)
check("T53", "Login staff (admin, cajero, despacho)", tokAdm and tokCaj and tokD)
s, _ = call("GET", "/reports/sales", token=tokCaj); check("T54", "CAJERO no ve reporte de ventas -> 403", s == 403)
s, rep = call("GET", "/reports/sales", token=tokAdm); check("T55", "ADMIN ve reporte de ventas", s == 200 and isinstance(rep, list))
s, r = gql("{ catalogo(first:5){ nodes{ id stockInterno } } }", tokAdm); check("T56", "ADMIN obtiene stockInterno", s == 200 and not r.get("errors"))
if tokD:
    s, q = call("GET", "/dispatch-orders?size=50", token=tokD); check("T57", "DESPACHO ve cola", s == 200)
    did = next((x["id"] for x in q if x["idPedido"] == oid), None)
    call("PATCH", f"/dispatch-orders/{did}/status", {"estado": "EN_PREPARACION"}, tokD)
    call("PATCH", f"/dispatch-orders/{did}/status", {"estado": "EN_RUTA"}, tokD)
    s, _ = call("PATCH", f"/dispatch-orders/{did}/status", {"estado": "ENTREGADO"}, tokD); check("T58", "Entrega sin verificar edad -> 422", s == 422)
    s, _ = call("PATCH", f"/dispatch-orders/{did}/status", {"estado": "ENTREGADO", "edadVerificada": True}, tokD); check("T59", "Entrega con edad verificada -> 200", s == 200)
    s, r = call("GET", f"/orders/{oid}", token=tokA); check("T60", "Estado de despacho se refleja en el pedido (ENTREGADO)", r.get("estado") == "ENTREGADO", f"({r.get('estado')})")

# ---------------------------------------------------------------- 9. Concurrencia (sobreventa)
section("Concurrencia: sin sobreventa")
pid = int(time.time()) % 100000 + 1000
s, _ = call("POST", "/products", {"id": pid, "nombre": f"Lote prueba {pid}", "categoria": "Botellas", "precio": 1000, "stock": 15}, tokAdm)
# Se reutilizan A y B (4 pedidos simultáneos cada uno) para no gastar el límite de registro/login (10/min por IP).
clientes = [tokA, tokB] * 4
def comprar(tk):
    return call("POST", "/orders", {"items": [{"idProducto": pid, "cantidad": 2}], "direccion": "x", "distanciaKm": 1, "confirmaMayorEdad": True}, tk)[0]
with cf.ThreadPoolExecutor(8) as ex:
    codes = list(ex.map(comprar, clientes))
s, pr = call("GET", f"/products/{pid}")
check("T61", "8 compras simultáneas de 2u con stock 15: 7 OK y 1 rechazada",
      codes.count(201) == 7 and codes.count(409) == 1 and pr["stock"] == 1, f"(códigos={sorted(codes)} stock_final={pr.get('stock')})")

# ---------------------------------------------------------------- 10. Rate limit
section("Límite de solicitudes por cliente")
with cf.ThreadPoolExecutor(20) as ex:
    codes = list(ex.map(lambda _: call("GET", "/products/1")[0], range(25)))
check("T62", "Más de 10 req/s a una ruta -> 429", 429 in codes, f"(429={codes.count(429)} de 25)")
time.sleep(2)

# ---------------------------------------------------------------- 11b. Integridad e identidades (recuperación)
section("Integridad: idempotencia, outbox de pagos y reglas de anulación")
s, r = call("POST", "/auth/login", {"correo": f"noexiste{stamp}@t.cl", "password": "Clave1234"})
check("T72", "Login con correo inexistente -> 401 con el mismo mensaje (sin enumeración)", s == 401 and isinstance(r, dict) and r.get("error") == "Credenciales inválidas")
_, p3 = call("GET", "/products/3"); st3 = p3["stock"]
clave = f"smoke-{stamp}-idem"
ped = {"items": [{"idProducto": 3, "cantidad": 1}], "direccion": "Calle Idempotente 3", "distanciaKm": 1, "confirmaMayorEdad": True}
s1, a = call("POST", "/orders", ped, tokA, headers={"Idempotency-Key": clave})
s2, b = call("POST", "/orders", ped, tokA, headers={"Idempotency-Key": clave})
check("T73", "Misma Idempotency-Key -> mismo pedido (201 y luego 200, reutilizado)",
      s1 == 201 and s2 == 200 and a["id"] == b["id"] and b.get("reutilizado") is True, f"({s1}/{s2})")
_, p3b = call("GET", "/products/3"); check("T74", "El reintento NO reservó stock dos veces", p3b["stock"] == st3 - 1, f"(stock {st3} -> {p3b['stock']})")
s, _ = call("POST", "/orders", ped, tokB, headers={"Idempotency-Key": clave}); check("T75", "La clave es por cliente: otro cliente con la misma clave crea su pedido", s == 201)
s, _ = call("POST", "/orders", ped, tokA, headers={"Idempotency-Key": "x"}); check("T76", "Idempotency-Key mal formada -> 400", s == 400)
s, _ = call("POST", "/orders", {"items": [{"idProducto": 1, "cantidad": 1}, {"idProducto": 1, "cantidad": 2}], "direccion": "x", "confirmaMayorEdad": True}, tokA)
check("T77", "Producto repetido en el pedido -> 400", s == 400)
time.sleep(1.1)
s, r1 = call("POST", "/payments", {"idPedido": o2["id"]}, tokA)
s, r2 = call("POST", "/payments", {"idPedido": o2["id"]}, tokA)
check("T78", "Reintentar el inicio de pago reutiliza el PAGO pendiente (no duplica filas)", s == 200 and r1.get("reutilizado") is False and r2.get("reutilizado") is True)
s, _ = call("POST", "/payments", {"idPedido": o2["id"], "metodo": "BITCOIN"}, tokA); check("T79", "Método de pago no soportado -> 400 (antes 500)", s == 400)
s, w = webhook(o2["id"], f"TX-{stamp}-O2", o2["total"])
check("T80", "Webhook: los 4 efectos del pago (outbox) se entregan al instante", s == 200 and w.get("confirmado") and w.get("efectosPendientes") == 0, f"({w})")
s, _ = call("PATCH", f"/orders/{o2['id']}/cancel", {"motivo": "arrepentido"}, tokA)
check("T81", "Cliente NO puede anular un pedido PAGADO -> 409 (antes quedaba cobrado y anulado)", s == 409)
if tokAdm:
    s, ev = call("GET", f"/admin/outbox?pedido={o2['id']}", token=tokAdm)
    check("T82", "/admin/outbox: PEDIDO_PAGADO, RESERVA_CONFIRMAR, DESPACHO_CREAR y BOLETA_NOTIFICAR ENVIADOS",
          s == 200 and len(ev) == 4 and all(e["estado"] == "ENVIADO" for e in ev), f"({[e['tipo'] for e in ev] if s == 200 else s})")
    s, _ = call("GET", "/admin/outbox", token=tokA); check("T83", "CLIENTE no ve el outbox -> 403", s == 403)
    s, _ = call("PUT", "/clients/999999999", {"nombre": "X"}, tokAdm); check("T84", "Editar cliente inexistente -> 404 (antes 204)", s == 404)
    s, _ = call("POST", "/products", {"id": pid, "nombre": "Duplicado", "categoria": "Botellas", "precio": 1000, "stock": 1}, tokAdm)
    check("T85", "Crear producto con id existente -> 409 (antes 500)", s == 409)

# ---------------------------------------------------------------- 11. Resiliencia (opcional)
if RESILIENCIA:
    section("Resiliencia: caída de dependencias y persistencia")
    compose("stop", "inventory")
    time.sleep(2)
    s, _ = call("POST", "/orders", {"items": [{"idProducto": 1, "cantidad": 1}], "direccion": "x", "confirmaMayorEdad": True}, tokA)
    check("T63", "Inventory caído: crear pedido -> 503 controlado (sin pedido huérfano)", s == 503, f"(resp={s})")
    s, r = gql("{ resumenPedido(id:%d){ referencia items{ producto{ nombre } } } }" % oid, tokA)
    leak = "at " in json.dumps(r) and ".cs:" in json.dumps(r)
    check("T64", "Inventory caído: GraphQL responde con errors y sin stack trace", s == 200 and r.get("errors") and not leak)
    s, r = call("GET", f"/orders/{oid}", token=tokA); check("T65", "Inventory caído: consulta de pedidos sigue operando", s == 200)
    compose("start", "inventory")
    check("T66", "Inventory se recupera (healthy)", wait_healthy("inventory"))
    s, _ = call("GET", "/products"); check("T67", "Catálogo disponible tras recuperación", s == 200)
    compose("restart", "orders", "payments")
    wait_healthy("orders"); wait_healthy("payments")
    s, r = call("GET", f"/orders/{oid}", token=tokA); check("T68", "Pedido persiste tras reiniciar orders", s == 200 and r["total"] == 7980)
    s, r = call("GET", f"/receipts/{oid}", token=tokA); check("T69", "Boleta persiste tras reiniciar payments", s == 200)

ok, total = sum(results), len(results)
out.append(f"\nRESULTADO: {ok}/{total} pruebas OK  ({datetime.datetime.now().isoformat(timespec='seconds')})")
print(out[-1])
(ROOT / "evidencia").mkdir(exist_ok=True)
name = ROOT / "evidencia" / f"smoke_{datetime.datetime.now():%Y%m%d_%H%M%S}{'_resiliencia' if RESILIENCIA else ''}.txt"
name.write_text("\n".join(out), encoding="utf-8")
(ROOT / "evidencia_pruebas.txt").write_text("\n".join(out), encoding="utf-8")
print(f"Evidencia: {name.relative_to(ROOT)}")
sys.exit(0 if ok == total else 1)
