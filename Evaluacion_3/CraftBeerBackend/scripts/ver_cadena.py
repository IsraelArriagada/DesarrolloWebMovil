#!/usr/bin/env python3
"""Para la demostración: muestra, contenedor por contenedor, todas las líneas de log de UNA acción del usuario.
    python scripts/ver_cadena.py web-1a2b3c4d5e6f          (el cid se copia de la pestaña Red del navegador)
    python scripts/ver_cadena.py pedido                    (la ÚLTIMA creación de pedido: POST /api/v1/orders)
    python scripts/ver_cadena.py pago                      (el ÚLTIMO inicio de pago: POST /api/v1/payments)
    python scripts/ver_cadena.py webhook                   (la ÚLTIMA confirmación de la pasarela: POST /api/v1/payments/webhook)
    python scripts/ver_cadena.py producto                  (el ÚLTIMO intento de crear producto: POST /api/v1/products)
    python scripts/ver_cadena.py mispedidos                (la ÚLTIMA consulta de Mis pedidos: GET /api/v1/orders/me)
    python scripts/ver_cadena.py pasarela-7-               (webhook del pedido 7: su cid empieza con "pasarela-7-")
Orden: frontend (nginx) -> gateway -> auth -> servicios -> base de datos. Sin secretos (logs depurados)."""
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "e2e"))
from infra import limpiar, run  # noqa: E402

for _s in (sys.stdout,):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

if len(sys.argv) < 2:
    sys.exit(__doc__)
cid = sys.argv[1]
ATAJOS = {"pedido": ("POST", "/api/v1/orders"), "pago": ("POST", "/api/v1/payments"),
          "webhook": ("POST", "/api/v1/payments/webhook"), "producto": ("POST", "/api/v1/products"),
          "mispedidos": ("GET", "/api/v1/orders/me")}
if cid.lower() in ATAJOS:
    import re
    metodo, ruta = ATAJOS[cid.lower()]
    _, out = run(["docker", "compose", "logs", "--no-color", "--no-log-prefix", "gateway"], timeout=60)
    rx = re.compile(r"cid=(\S+) GW <- " + metodo + " " + re.escape(ruta) + r"(\?\S*)? ")
    encontrados = [m.group(1) for m in map(rx.search, out.splitlines()) if m]
    if not encontrados:
        sys.exit(f"No hay ninguna petición {metodo} {ruta} en el log del Gateway todavía.")
    cid = encontrados[-1]
    print(f"Última {metodo} {ruta}: cid = {cid}")
orden = [("gateway", "API GATEWAY"), ("auth", "AUTH SERVICE"), ("clients", "CLIENTS"), ("inventory", "INVENTORY"),
         ("orders", "ORDERS"), ("payments", "PAYMENTS"), ("delivery", "DELIVERY"), ("notifications", "NOTIFICATIONS"),
         ("graphql", "GRAPHQL GATEWAY"), ("pasarela", "PASARELA (doble del proveedor)")]
import re as _re
_hora = _re.compile(r"^\s*(\d\d:\d\d:\d\d\.\d{3})")


def _gw_auth_sin_cid(todas, cid):
    """INC-06: el Gateway valida con el Auth Service apenas recibe la petición, antes de su línea "GW <-", y esa
    línea "GW AUTH" se escribe SIN cid. Se toma la línea GW AUTH (sin cid) inmediatamente anterior a cada
    "GW <-" de este cid en el log, que es la consulta de esta misma petición."""
    res, usadas = [], set()
    for i, l in enumerate(todas):
        if cid not in l:
            continue
        if "GW <-" in l and "con JWT" in l:
            # la más cercana hacia atrás (hasta 3 líneas, por si otra petición se intercaló)
            for j in range(i - 1, max(i - 4, -1), -1):
                if "GW AUTH" in todas[j] and "cid=" not in todas[j] and j not in usadas:
                    usadas.add(j)
                    res.append(todas[j].rstrip() + "   [sin cid en el log: es la consulta de esta petición]")
                    break
        res.append(l)
    return res


for svc, titulo in orden:
    _, out = run(["docker", "compose", "logs", "--no-color", "--no-log-prefix", svc], timeout=60)
    lineas = [limpiar(l) for l in out.splitlines() if cid in l]
    if svc == "gateway":
        lineas = _gw_auth_sin_cid([limpiar(l) for l in out.splitlines()], cid)
    if not lineas:
        continue
    print(f"\n===== {titulo} ({svc}) =====")
    for l in lineas:
        print("  " + l)
print()
