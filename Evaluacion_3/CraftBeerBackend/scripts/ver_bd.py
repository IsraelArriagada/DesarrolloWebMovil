#!/usr/bin/env python3
"""Para la demostración: consulta directa en Oracle (independiente de la pantalla) del estado de un pedido.
    python scripts/ver_bd.py PED-1A2B3C4D5E6F
    python scripts/ver_bd.py ultimo          (el último pedido creado)
Muestra PEDIDO y DETALLE (esquema ORDERS), PAGO, VENTA, BOLETA y OUTBOX (PAYMENTS) y la reserva (INVENTORY)."""
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "e2e"))
from infra import bd  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
if len(sys.argv) < 2 or not sys.argv[1].replace("-", "").isalnum():
    sys.exit(__doc__)
ref = sys.argv[1]
if ref.lower() == "ultimo":
    u = bd("orders", "SELECT REF FROM PEDIDO ORDER BY ID_PEDIDO DESC FETCH FIRST 1 ROWS ONLY")
    if not u or isinstance(u, dict):
        sys.exit(f"No hay pedidos todavía. {u if isinstance(u, dict) else ''}")
    ref = u[0]["REF"]
    print(f"Último pedido: {ref}")


def tabla(titulo, filas):
    print(f"\n--- {titulo}")
    if isinstance(filas, dict):
        print("  error:", filas.get("error"))
        return
    if not filas:
        print("  (sin filas)")
        return
    cab = list(filas[0].keys())
    print("  " + " | ".join(cab))
    for f in filas:
        print("  " + " | ".join(str(f[c]) for c in cab))


ped = bd("orders", f"SELECT ID_PEDIDO, REF, ID_CLIENTE, ESTADO, SUBTOTAL, COSTO_ENVIO, TOTAL FROM PEDIDO WHERE REF='{ref}'")
tabla("ORDERS.PEDIDO", ped)
if ped and not isinstance(ped, dict):
    pid = ped[0]["ID_PEDIDO"]
    tabla("ORDERS.DETALLE_PEDIDO", bd("orders", f"SELECT ID_PRODUCTO, NOMBRE_PRODUCTO, PRECIO_UNITARIO, CANTIDAD FROM DETALLE_PEDIDO WHERE ID_PEDIDO={pid}"))
    tabla("INVENTORY.RESERVA_STOCK", bd("inventory", f"SELECT ID_PRODUCTO, CANTIDAD, ESTADO FROM RESERVA_STOCK WHERE ID_PEDIDO_REF='{ref}'"))
    tabla("PAYMENTS.PAGO", bd("payments", f"SELECT ID_PAGO, MONTO, METODO, ESTADO, ID_TRANSACCION_EXT FROM PAGO WHERE ID_PEDIDO={pid}"))
    tabla("PAYMENTS.VENTA", bd("payments", f"SELECT ID_VENTA, TOTAL, FECHA FROM VENTA WHERE ID_PEDIDO={pid}"))
    tabla("PAYMENTS.BOLETA", bd("payments", f"SELECT NUMERO, TOTAL, EMITIDA FROM BOLETA WHERE ID_PEDIDO={pid}"))
    tabla("PAYMENTS.OUTBOX_EVENTO", bd("payments", f"SELECT TIPO, ESTADO, INTENTOS, CORRELATION_ID FROM OUTBOX_EVENTO WHERE ID_PEDIDO={pid} ORDER BY ID_EVENTO"))
print()
