#!/usr/bin/env python3
"""Piloto automático de la demostración del video (Evaluación 3, módulo Pedidos + Pagos).

    python scripts/demo_piloto.py preparar   # ANTES de grabar: base limpia + sistema arriba + cuenta demo
    python scripts/demo_piloto.py grabar     # MIENTRAS grabas: hace cada paso y espera Enter entre pasos

Todo ocurre de verdad sobre el sistema en ejecución: un Chrome visible (con F12 abierto) hace los clics y
esta ventana muestra los logs de los contenedores y la base de datos. Entre paso y paso se detiene hasta
que presionas Enter en ESTA ventana, para que puedas grabar con calma y poner la voz después.
"""
import json
import os
import pathlib
import subprocess
import sys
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

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def cls():
    os.system("cls" if os.name == "nt" else "clear")


def pausa(etiqueta):
    """Espera Enter. Muestra solo una marca discreta con el número de paso del guion."""
    try:
        input(f"\n[{etiqueta} · Enter] ")
    except EOFError:
        pass


def correr(*args):
    """Ejecuta un comando y muestra su salida en esta ventana (como si se hubiera escrito a mano)."""
    print(f"PS> {' '.join(args)}")
    subprocess.run(list(args), cwd=ROOT)


def correr_py(script, *args):
    print(f"PS> python scripts\\{script} {' '.join(args)}".rstrip())
    subprocess.run([PY, f"scripts/{script}", *args], cwd=ROOT)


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
    print("\nListo. Ahora:")
    print("  1) Ejecuta DEMO_2_GRABAR.cmd (todavía sin grabar) y sigue la indicación del paso 0.")
    print("  2) Cuando el paso 0 esté listo, empieza a grabar la pantalla y presiona Enter.")


# ----------------------------------------------------------------------------------- grabar
def grabar():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            str(PERFIL), headless=False, no_viewport=True, locale="es-CL",
            args=["--auto-open-devtools-for-tabs", "--window-position=0,0", "--window-size=1250,1040",
                  "--disable-features=Translate"],
            ignore_default_args=["--enable-automation"])
        diagrama = ctx.pages[0] if ctx.pages else ctx.new_page()
        diagrama.goto(f"{GH}/docs/eval3/03_recorrido_solicitudes.md")

        cls()
        print("PASO 0 — Preparación de la ventana (todavía NO grabes)")
        print("  a) Pon esta ventana de PowerShell a la DERECHA de la pantalla: haz clic en ella y presiona")
        print("     la tecla Windows + flecha derecha. Chrome queda a la izquierda.")
        print("  b) En el panel F12 de Chrome: pestaña Network, marca 'Keep log' y haz clic en 'Fetch/XHR'")
        print("     (Chrome lo recuerda: solo la primera vez).")
        print("  c) En Chrome, baja con la rueda hasta que se vea el diagrama de cajas.")
        print("  d) Empieza a grabar la pantalla y vuelve a hacer clic en esta ventana.")
        pausa("0 · listo para grabar")

        # ---------------- Parte 1
        cls()
        pausa("1.1 diagrama (habla sobre el diagrama de Chrome)")
        correr("docker", "compose", "ps", "--format", "table {{.Service}}\t{{.Status}}")
        pausa("1.2 contenedores")

        # ---------------- Parte 2: pedido
        cls()
        tienda = ctx.new_page()
        tienda.goto(f"{BASE}/cuenta.html")
        tienda.fill("#lCorreo", "")
        tienda.type("#lCorreo", CUENTA["correo"], delay=60)
        tienda.type("#lPass", CUENTA["password"], delay=60)
        tienda.click("#formLogin button")
        tienda.wait_for_selector("#vistaCliente:not(.oculto)")
        time.sleep(1)
        tienda.goto(f"{BASE}/productos.html")
        tienda.wait_for_selector(".btn-agregar:not([disabled])")
        time.sleep(1)
        tienda.locator("article", has_text="IPA Tropical").locator(".btn-agregar").first.click()
        time.sleep(0.8)
        tienda.click("#btnCarrito")
        tienda.wait_for_selector("#formCheckout")
        tienda.check("#mayor")
        time.sleep(1)
        pausa("2.1 carrito listo — sigue para confirmar el pedido")
        tienda.click("#btnConfirmar")
        tienda.wait_for_selector("#btnPagar")
        print("Pedido confirmado. En Chrome, en Network, haz clic en la fila 'orders' y muestra Headers")
        print("(Request URL, Status Code 201 y, más abajo, x-correlation-id).")
        pausa("2.2 punto 1 — Network")

        cls()
        correr_py("ver_cadena.py", "pedido")
        pausa("2.3 puntos 2 a 5 — sube con la rueda para recorrer la salida")
        cls()
        print("PS> docker compose logs orders | findstr SecretManager")
        out = subprocess.run(["docker", "compose", "logs", "orders"], cwd=ROOT, capture_output=True, text=True,
                             encoding="utf-8", errors="replace").stdout
        print("\n".join(l for l in out.splitlines() if "SecretManager" in l))
        pausa("2.4 secretos desde Vault")

        # ---------------- Parte 3: pago
        cls()
        tienda.bring_to_front()
        tienda.click("#btnPagar")
        tienda.wait_for_url("**localhost:5100/checkout**")
        time.sleep(1.5)
        pausa("3.1 pasarela de prueba — sigue para aprobar el pago")
        tienda.click("button[value=APPROVED]")
        tienda.wait_for_url("**/cuenta.html**")
        tienda.wait_for_selector("#detallePedido .chip")
        time.sleep(1.5)
        pausa("3.1 pedido PAGADO en la tienda")

        cls()
        correr_py("ver_cadena.py", "webhook")
        pausa("3.2 webhook firmado — sube con la rueda para recorrer la salida")
        cls()
        correr_py("ver_bd.py", "ultimo")
        pausa("3.3 base de datos")

        # ---------------- Parte 4: rechazos
        cls()
        correr("curl.exe" if os.name == "nt" else "curl", "-s", "-i", f"{BASE}/api/v1/orders/me")
        print()
        correr_py("ver_cadena.py", "mispedidos")
        pausa("4.1 sin sesión")

        cls()
        tienda.bring_to_front()
        r = tienda.evaluate("""async () => { const r = await api('/products', {method:'POST',
                 body:{nombre:'Producto pirata', categoria:'Botellas', precio:1, stock:1}}); return r.status; }""")
        print(f"Desde la tienda (sesión de cliente) se intentó crear un producto: HTTP {r}.")
        print("En Chrome, en Network, se ve la fila 'products' en rojo con 403.")
        print()
        correr_py("ver_cadena.py", "producto")
        pausa("4.2 rol sin permiso")

        cls()
        correr_py("webhook_falso.py", "1")
        print()
        correr_py("ver_cadena.py", "demo-webhook-falso")
        pausa("4.3 pago falso")

        cls()
        correr_py("vault_permiso.py")
        pausa("4.4 Vault")

        # ---------------- Parte 5
        cls()
        res = ctx.new_page()
        res.goto(f"{GH}/evidencia/eval3/RUN01/registro.md")
        pausa("5.1 resultados — baja lentamente por la tabla en Chrome")
        bit = ctx.new_page()
        bit.goto(f"{GH}/docs/eval3/04_bitacora_e_incidencias.md")
        try:
            bit.get_by_text("INC-01 — Toda ruta protegida", exact=False).first.scroll_into_view_if_needed(timeout=8000)
        except Exception:
            pass
        pausa("5.1 bitácora INC-01")
        pausa("5.2 límites y cierre — detén la grabación y luego presiona Enter")
        ctx.close()
    print("Fin de la demostración.")


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "grabar"
    {"preparar": preparar, "grabar": grabar}[modo]()
