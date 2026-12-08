#!/usr/bin/env python3
"""Para la demostración: muestra, contenedor por contenedor, todas las líneas de log de UNA acción del usuario.
    python scripts/ver_cadena.py web-1a2b3c4d5e6f          (el cid se copia de la pestaña Red del navegador)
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
orden = [("gateway", "API GATEWAY"), ("auth", "AUTH SERVICE"), ("clients", "CLIENTS"), ("inventory", "INVENTORY"),
         ("orders", "ORDERS"), ("payments", "PAYMENTS"), ("delivery", "DELIVERY"), ("notifications", "NOTIFICATIONS"),
         ("graphql", "GRAPHQL GATEWAY"), ("pasarela", "PASARELA (doble del proveedor)")]
for svc, titulo in orden:
    _, out = run(["docker", "compose", "logs", "--no-color", "--no-log-prefix", svc], timeout=60)
    lineas = [limpiar(l) for l in out.splitlines() if cid in l]
    if not lineas:
        continue
    print(f"\n===== {titulo} ({svc}) =====")
    for l in lineas:
        print("  " + l)
print()
