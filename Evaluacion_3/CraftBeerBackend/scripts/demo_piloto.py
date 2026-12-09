#!/usr/bin/env python3
"""Piloto automático de la demostración del video (Evaluación 3, módulo Pedidos + Pagos).

    python scripts/demo_piloto.py preparar   # ANTES de grabar: base limpia + sistema arriba + cuenta demo
    python scripts/demo_piloto.py grabar     # la demo, paso a paso

Tres ventanas:
  * ESTA ventana = tu CONTROL (ponla en el segundo monitor, no se graba): dice qué hace el piloto, qué debes
    señalar y qué decir; avanzas con Enter.
  * Chrome (mitad izquierda del monitor principal): la tienda, con el panel F12 en Network.
  * "Windows PowerShell" (mitad derecha del monitor principal): escribe y ejecuta los comandos de verdad y
    resalta en amarillo, numeradas (▶1, ▶2...), las líneas que debes señalar.
Todo ocurre sobre el sistema real en ejecución.
"""
import json
import os
import pathlib
import subprocess
import sys
import textwrap
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
PY = sys.executable
BASE = "http://localhost:8080"
GH = "https://github.com/IsraelArriagada/DesarrolloWebMovil/blob/evaluacion-3/Evaluacion_3/CraftBeerBackend"
CUENTA = {"nombre": "Ana Demo", "correo": "demo@prueba.cl", "password": "Demo2026x", "telefono": "+56912345678",
          "fechaNacimiento": "1995-03-15", "direccion": "Av. Providencia 1234, Santiago", "aceptaTerminos": True}
PERFIL = ROOT / ".demo_perfil_chrome"
COLA = ROOT / ".demo_cola"
OCULTAR = ["CorrelationMiddleware"]  # entrada/salida de cada servicio: redundante con el Gateway

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def cls():
    os.system("cls" if os.name == "nt" else "clear")


def guion(paso, piloto=None, tu=None, di=None):
    """Lo que se ve en la ventana de CONTROL (no se graba)."""
    cls()
    print(f"==================== PASO {paso} ====================\n")
    if piloto:
        print("PILOTO:  " + "\n         ".join(textwrap.wrap(piloto, 90)) + "\n")
    if tu:
        print("TÚ:      " + "\n         ".join(textwrap.wrap(tu, 90)) + "\n")
    if di:
        print("DI:      «" + "\n          ".join(textwrap.wrap(di, 88)) + "»\n")


TOTAL_PAUSAS = 18
_pausa_n = 0


def _vaciar_teclado():
    """Descarta teclas presionadas mientras el piloto trabajaba (evita saltarse pasos con un Enter de más)."""
    try:
        import msvcrt
        while msvcrt.kbhit():
            msvcrt.getwch()
    except ImportError:
        pass


def pausa(siguiente, mirar):
    """Muestra qué pasará al presionar Enter y a qué ventana mirar; luego espera 2 s para que alcances a mirar."""
    global _pausa_n
    _pausa_n += 1
    print("-" * 60)
    print(f"AL PRESIONAR ENTER:  {siguiente}")
    print(f"MIRA:                {mirar}")
    _vaciar_teclado()
    try:
        input(f"\n[Enter = paso {_pausa_n} de {TOTAL_PAUSAS}] ")
    except EOFError:
        pass
    print(f"... comenzando en 2 segundos: mira {mirar}")
    time.sleep(2)
    print("... en curso, espera (no presiones Enter)")


_n = 0


def visor(mostrar, cmd, resaltar=(), todas=(), cls_=True, filtro=None, ocultar=OCULTAR):
    """Envía un comando a la ventana de presentación y espera a que termine de mostrarse."""
    global _n
    _n += 1
    f = COLA / f"{_n:03d}.json"
    tmp = COLA / f"{_n:03d}.tmp"
    tmp.write_text(json.dumps({"mostrar": mostrar, "cmd": cmd, "resaltar": list(resaltar), "todas": list(todas),
                               "cls": cls_, "filtro": filtro, "ocultar": list(ocultar)}), encoding="utf-8")
    tmp.replace(f)
    hecho = COLA / f"{_n:03d}.hecho"
    t0 = time.time()
    while not hecho.exists() and time.time() - t0 < 180:
        time.sleep(0.2)
    try:
        hecho.unlink()
    except OSError:
        pass


def py(script, *args):
    return [PY, "-X", "utf8", f"scripts/{script}", *args], f"python scripts\\{script} {' '.join(args)}".rstrip()


def pantalla():
    try:
        import ctypes
        u = ctypes.windll.user32
        return u.GetSystemMetrics(0), u.GetSystemMetrics(1)
    except Exception:
        return 1920, 1080


def abrir_visor():
    for f in COLA.glob("*"):
        try:
            f.unlink()
        except OSError:
            pass
    comando = f"& '{PY}' -X utf8 scripts\\demo_visor.py"
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    try:  # consola clásica: permite fijar tamaño de letra y posición
        subprocess.Popen(["conhost.exe", "powershell.exe", "-NoLogo", "-NoExit", "-Command", comando], cwd=ROOT)
    except OSError:
        subprocess.Popen(["powershell.exe", "-NoLogo", "-NoExit", "-Command", comando], cwd=ROOT, creationflags=flags)


# ----------------------------------------------------------------------------------- preparar
def preparar():
    print("1/3 Dejando la base de datos limpia (docker compose down -v)...")
    subprocess.run([PY, "scripts/eval3.py", "reset"], cwd=ROOT)
    print("2/3 Levantando el sistema (3 a 5 minutos)...")
    p = subprocess.run([PY, "scripts/eval3.py", "up"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if "TODO HEALTHY" not in (p.stdout or ""):
        print((p.stdout or "")[-2000:])
        sys.exit("El sistema no quedó healthy. Revisa Docker Desktop y vuelve a ejecutar.")
    print("3/3 Creando la cuenta de demostración demo@prueba.cl ...")
    req = urllib.request.Request(f"{BASE}/api/v1/clients", data=json.dumps(CUENTA).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            print("   cuenta creada:", r.status)
    except urllib.error.HTTPError as e:
        print("   respuesta:", e.code, e.read().decode(errors="replace")[:200])
    print("\nListo. Ahora ejecuta DEMO_2_GRABAR.cmd.")


# ----------------------------------------------------------------------------------- grabar
def grabar():
    from playwright.sync_api import sync_playwright

    COLA.mkdir(exist_ok=True)
    ancho, alto = pantalla()
    w_chrome = int(ancho * 0.55)
    abrir_visor()
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            str(PERFIL), headless=False, no_viewport=True, locale="es-CL",
            args=["--auto-open-devtools-for-tabs", "--window-position=0,0", f"--window-size={w_chrome},{alto - 40}",
                  "--disable-features=Translate"],
            ignore_default_args=["--enable-automation"])
        diagrama = ctx.pages[0] if ctx.pages else ctx.new_page()
        diagrama.goto(f"{GH}/docs/eval3/03_recorrido_solicitudes.md")

        guion("0 — dejar todo listo (todavía NO grabes)",
              piloto="Abrió Chrome (mitad izquierda) y la ventana 'Windows PowerShell' (mitad derecha) del monitor principal.",
              tu="1) Arrastra ESTA ventana a tu segundo monitor. "
                 "2) En el panel F12 de Chrome: si aparece el aviso azul 'DevTools is now available in Spanish', clic en "
                 "'Don't show again'. 3) Tres puntos ⋮ del panel F12 → Dock side → ícono 'Dock to bottom' (panel abajo). "
                 "4) Pestaña Network: marca 'Keep log' y clic en 'Fetch/XHR'. "
                 "5) En la página, haz clic en el diagrama de cajas para verlo grande. "
                 "6) Empieza a grabar el MONITOR PRINCIPAL y vuelve a esta ventana.")
        pausa("empieza la presentación (paso 1.1, diagrama)", "CHROME (izquierda), el diagrama")

        # ---------------- Parte 1
        guion("1.1 — diagrama",
              tu="Recorre el diagrama con el puntero: Navegador → web (nginx) → API Gateway → 1. /auth/authorize y Auth "
                 "Service → 2. enruta… → orders → Oracle 21c → Vault → etiqueta X-Correlation-Id.",
              di="Hola, soy Israel Arriagada, sección 1. Les muestro el módulo de pedidos y pagos de Craft & Beer integrado "
                 "de punta a punta. El navegador entra por nginx al API Gateway. Antes de enrutar, el Gateway le pregunta al "
                 "Auth Service si el usuario puede hacer esa acción. Luego envía la llamada al microservicio, que guarda en "
                 "Oracle. Todos los servicios obtienen sus secretos de Vault. Cada acción lleva un identificador, el cid, que "
                 "aparece en todos los contenedores.")
        pausa("se escribe y ejecuta 'docker compose ps'", "POWERSHELL (derecha)")
        visor("docker compose ps", ["docker", "compose", "ps", "--format", "table {{.Service}}\t{{.Status}}"])
        guion("1.2 — contenedores", tu="Señala la lista en la ventana PowerShell.",
              di="Estos son los contenedores: web, gateway, auth, vault, los microservicios y Oracle. Todos están funcionando.")
        pausa("el piloto inicia sesión y arma el carrito", "CHROME (izquierda)")

        # ---------------- Parte 2: pedido
        guion("2.1 — iniciar sesión y armar el carrito", piloto="Inicia sesión y agrega una IPA Tropical al carrito.")
        tienda = ctx.new_page()
        tienda.goto(f"{BASE}/cuenta.html")
        tienda.type("#lCorreo", CUENTA["correo"], delay=60)
        tienda.type("#lPass", CUENTA["password"], delay=60)
        tienda.click("#formLogin button")
        tienda.wait_for_selector("#vistaCliente:not(.oculto)")
        time.sleep(1)
        tienda.goto(f"{BASE}/productos.html")
        # El carrito vive en localStorage del perfil de Chrome: se vacía para que el pedido sea siempre 1 IPA ($3.990)
        tienda.evaluate("localStorage.removeItem(Carrito.KEY); document.dispatchEvent(new Event('carrito'))")
        tienda.wait_for_selector(".btn-agregar:not([disabled])")
        time.sleep(1)
        tienda.locator("article", has_text="IPA Tropical").locator(".btn-agregar").first.click()
        time.sleep(0.8)
        tienda.click("#btnCarrito")
        tienda.wait_for_selector("#formCheckout")
        tienda.check("#mayor")
        guion("2.1 — iniciar sesión y armar el carrito", piloto="Listo el carrito. Con Enter confirma el pedido.",
              di="Inicié sesión y confirmo un pedido. El navegador solo envía el producto y la cantidad; el total lo calcula el servidor.")
        pausa("el piloto presiona 'Confirmar pedido'", "CHROME (izquierda)")
        tienda.click("#btnConfirmar")
        tienda.wait_for_selector("#btnPagar")
        guion("2.2 — punto 1: el frontend llamó al Gateway",
              tu="En Chrome, panel Network: clic en la fila 'orders' → pestaña Headers. Señala Request URL "
                 "(/api/v1/orders), Status Code 201 y, bajando a Request Headers, x-correlation-id (web-…).",
              di="Punto uno: el frontend llamó al API Gateway en /api/v1/orders y recibió 201, creado. Nunca habla directo con "
                 "un microservicio. Este es el cid de la acción.")
        pausa("se ejecuta ver_cadena.py pedido (logs del pedido)", "POWERSHELL (derecha)")

        cmd, ver = py("ver_cadena.py", "pedido")
        visor(ver, cmd, resaltar=["GW AUTH", r"ENRUTADO a POST http://orders", "VALIDACIÓN: token válido",
                                  "SP_RESERVAR_STOCK", "SECRETOS: PERMITIDO POST /orders", "BEGIN TRANSACTION",
                                  "SP_CREAR_PEDIDO", "INSERT INTO DETALLE_PEDIDO", r"\[tx\] COMMIT"])
        guion("2.3 — puntos 2 a 5 en los logs",
              tu="En la ventana PowerShell señala las líneas amarillas en orden (sube con la rueda si hace falta).",
              di="Este comando muestra los logs de ese mismo cid en cada contenedor. "
                 "[▶1 y ▶2] Punto dos: el Gateway le pidió la validación al Auth Service y, con el permiso, enrutó la llamada "
                 "a orders. La línea de la consulta no trae el cid porque se escribe antes de asignarlo; lo dejé registrado como "
                 "incidencia. [▶3] Punto tres: el Auth Service validó la firma y la vigencia del token, y que el rol CLIENTE "
                 "puede crear pedidos, antes del enrutamiento. [▶4] Inventory reservó el stock a pedido de orders. "
                 "[▶5] Punto cuatro: orders aceptó la llamada porque trae el secreto del Gateway, que comparó con el valor que "
                 "obtuvo de Vault; sin él la rechaza con 403. [▶6 a ▶9] Punto cinco: orders creó el pedido y su detalle en "
                 "Oracle dentro de una transacción, confirmada con COMMIT.")
        pausa("se ejecuta 'docker compose logs orders | findstr SecretManager'", "POWERSHELL (derecha)")
        visor("docker compose logs orders | findstr SecretManager", ["docker", "compose", "logs", "orders"],
              filtro="SecretManager", todas=["Vault OK"])
        guion("2.4 — los secretos vienen de Vault", tu="Señala las líneas amarillas.",
              di="Al arrancar, orders le pidió a Vault solo sus secretos, con su propio token. El log dice cuál pidió, nunca el valor.")
        pausa("el piloto presiona 'Pagar' y abre la pasarela", "CHROME (izquierda)")

        # ---------------- Parte 3: pago
        tienda.bring_to_front()
        tienda.click("#btnPagar")
        tienda.wait_for_url("**localhost:5100/checkout**")
        guion("3.1 — pasarela de prueba", piloto="Abrió la pasarela. Con Enter aprueba el pago.",
              di="Pago en la pasarela de prueba, que simula al proveedor real con su mismo contrato.")
        pausa("el piloto presiona 'Aprobar pago'", "CHROME (izquierda)")
        tienda.click("button[value=APPROVED]")
        tienda.wait_for_url("**/cuenta.html**")
        tienda.wait_for_selector("#detallePedido .chip")
        guion("3.1 — pedido pagado", tu="Señala en Chrome el aviso verde y el estado PAGADO.",
              di="El pedido queda pagado, pero no porque lo diga el navegador: lo confirma el proveedor con un aviso firmado al backend.")
        pausa("se ejecuta ver_cadena.py webhook (confirmación del pago)", "POWERSHELL (derecha)")

        cmd, ver = py("ver_cadena.py", "webhook")
        visor(ver, cmd, resaltar=["payments/webhook desde", r"PATCH /orders/\d+/status: X-Service-Key",
                                  "PENDIENTE_PAGO -> PAGADO", "webhook ACEPTADO", "SP_CONFIRMAR_PAGO",
                                  "INSERT INTO OUTBOX_EVENTO", r"\[tx\] COMMIT"])
        guion("3.2 — la confirmación firmada", tu="Señala las líneas amarillas en orden.",
              di="[▶1] Este aviso viene del proveedor, no de un usuario, así que no pasa por el Auth Service; lo protege una "
                 "firma. [▶2 y ▶3] Orders marcó el pedido como pagado solo porque la orden vino de payments, con su clave; "
                 "ningún otro servicio puede hacerlo. [▶4] Payments verificó la firma con el secreto que obtuvo de Vault. "
                 "[▶5 a ▶7] Luego, en una sola transacción, confirmó el pago, emitió la boleta y guardó las tareas siguientes, "
                 "para que nada se pierda si un servicio está caído.")
        pausa("se ejecuta ver_bd.py ultimo (base de datos)", "POWERSHELL (derecha)")
        cmd, ver = py("ver_bd.py", "ultimo")
        visor(ver, cmd, todas=["PAGADO", "APROBADO", "ENVIADO", "B-0"])
        guion("3.3 — la base de datos", tu="Señala las filas amarillas.",
              di="Esta es una consulta directa a Oracle, no la pantalla: pedido pagado, pago aprobado por el total del pedido, boleta emitida "
                 "y todas las tareas enviadas. Si recargo la tienda, el pedido sigue pagado porque vive en la base.")
        pausa("se ejecutan curl (sin sesión) y ver_cadena.py mispedidos", "POWERSHELL (derecha)")

        # ---------------- Parte 4: rechazos
        visor(f"curl.exe -i {BASE}/api/v1/orders/me",
              ["curl.exe" if os.name == "nt" else "curl", "-s", "-i", f"{BASE}/api/v1/orders/me"], resaltar=["401"])
        cmd, ver = py("ver_cadena.py", "mispedidos")
        visor(ver, cmd, resaltar=["401 NO enrutado"], cls_=False)
        guion("4.1 — sin sesión", tu="Señala ▶1 (401) y ▶2 (NO enrutado).",
              di="Sin sesión, la respuesta es 401 y el Gateway no enruta: orders nunca recibe la petición.")
        pausa("la tienda intenta crear un producto (403) y se ejecuta ver_cadena.py producto", "CHROME (fila 'products' en Network) y luego POWERSHELL")

        tienda.bring_to_front()
        tienda.evaluate("""async () => { await api('/products', {method:'POST',
                 body:{nombre:'Producto pirata', categoria:'Botellas', precio:1, stock:1}}); }""")
        cmd, ver = py("ver_cadena.py", "producto")
        visor(ver, cmd, resaltar=["DENEGADO", "403 NO enrutado"])
        guion("4.2 — rol sin permiso",
              tu="En Chrome, Network: señala la fila 'products' en rojo (403). Luego en PowerShell las líneas amarillas.",
              di="Como cliente intento crear un producto directamente en la API. [▶1] El Auth Service lo deniega porque "
                 "requiere ADMIN, [▶2] y el Gateway no enruta.")
        pausa("se ejecutan webhook_falso.py y ver_cadena.py demo-webhook-falso", "POWERSHELL (derecha)")

        cmd, ver = py("webhook_falso.py", "1")
        visor(ver, cmd, resaltar=["Respuesta: 401"], ocultar=["Para ver qué hizo"])
        cmd, ver = py("ver_cadena.py", "demo-webhook-falso")
        visor(ver, cmd, resaltar=["webhook RECHAZADO"], cls_=False)
        guion("4.3 — pago falso", tu="Señala ▶1 y ▶2.",
              di="Alguien envía un aviso falso diciendo que el pedido se pagó con un peso. Payments verifica la firma con su "
                 "secreto de Vault, no coincide, y lo rechaza sin tocar la base.")
        pausa("se ejecuta vault_permiso.py", "POWERSHELL (derecha)")

        cmd, ver = py("vault_permiso.py")
        visor(ver, cmd, resaltar=[r"\[ENTREGA\]", r"\[NIEGA\]"])
        guion("4.4 — Vault solo entrega lo propio", tu="Señala ▶1 y ▶2.",
              di="Con el token de orders, Vault entrega la clave de su base de datos, pero niega el secreto de pagos. Si "
                 "alguien compromete orders, no puede falsificar pagos.")
        pausa("Chrome abre los resultados en GitHub", "CHROME (izquierda)")

        # ---------------- Parte 5
        res = ctx.new_page()
        res.goto(f"{GH}/evidencia/eval3/RUN01/registro.md")
        guion("5.1 — resultados", tu="En Chrome baja lentamente por la tabla de pruebas.",
              di="Esto no es solo una demo. 22 pruebas automáticas parten desde el navegador y guardan captura, red, logs por "
                 "cid y una consulta a la base. Las corrí tres veces desde la base limpia, dos en escritorio y una en celular "
                 "emulado: 63 de 63 aprobadas, más 85 de 85 pruebas de regresión.")
        pausa("Chrome abre la bitácora en INC-01", "CHROME (izquierda)")
        bit = ctx.new_page()
        bit.goto(f"{GH}/docs/eval3/04_bitacora_e_incidencias.md")
        try:
            bit.get_by_text("INC-01 — Toda ruta protegida", exact=False).first.scroll_into_view_if_needed(timeout=8000)
        except Exception:
            pass
        guion("5.1 — errores corregidos", tu="Señala el título INC-01 en Chrome.",
              di="Los ensayos encontraron tres defectos reales. Por ejemplo, todas las rutas protegidas respondían 401 porque "
                 "el Gateway enviaba la consulta al Auth Service sin su largo. Lo corregimos y lo volvimos a probar. Los "
                 "registros que fallaron se conservan.")
        pausa("nada nuevo: dices el cierre", "la cámara sigue en el monitor principal")
        guion("5.2 — límites y cierre", tu="Al terminar de hablar, detén la grabación y presiona Enter.",
              di="Lo que no está demostrado: la pasarela y el correo son de prueba, el celular fue emulado, Vault está en modo "
                 "laboratorio, la expiración de pedidos impagos no se probó y no hubo pruebas de rendimiento. Por eso no digo "
                 "que esté listo para producción. Lo que sí sostengo con evidencia es que, en el entorno evaluado, el módulo de "
                 "pedidos y pagos funciona de punta a punta, y con eso la plataforma comercial cumple su objetivo. Gracias.")
        pausa("termina la demo (detén la grabación ANTES de presionar Enter)", "ESTA ventana")
        tmp = COLA / "999.tmp"
        tmp.write_text(json.dumps({"fin": True}), encoding="utf-8")
        tmp.replace(COLA / "999.json")
        ctx.close()
    print("Fin de la demostración. Puedes cerrar las ventanas.")


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "grabar"
    {"preparar": preparar, "grabar": grabar}[modo]()
