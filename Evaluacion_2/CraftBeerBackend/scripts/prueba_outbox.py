#!/usr/bin/env python3
"""Prueba de resiliencia del pago (mejora C8: outbox transaccional).
Escenario: Delivery y Notifications están CAÍDOS justo cuando llega el pago.
  Antes: el pago quedaba confirmado pero NUNCA se creaba el despacho ni se enviaba la boleta.
  Ahora: los efectos quedan PENDIENTES en OUTBOX_EVENTO y se entregan solos cuando los servicios vuelven.
Uso (con el sistema levantado):  python scripts/prueba_outbox.py"""
import time
from comun import Reporte, call, compose, login_staff, nuevo_cliente, webhook

R = Reporte("evidencia_outbox.txt")
check = R.check

tok = nuevo_cliente("outbox")
tokAdm, tokD = login_staff("admin"), login_staff("despacho")
if not check("Login cliente, ADMIN y DESPACHO", tok and tokAdm and tokD):
    R.cerrar()

s, o = call("POST", "/orders", {"items": [{"idProducto": 3, "cantidad": 1}], "direccion": "Av. Siempre Viva 742", "confirmaMayorEdad": True}, tok)
check("Pedido creado (PENDIENTE_PAGO)", s == 201, f"(id={o and o.get('id')}, total={o and o.get('total')})")
oid, total = o["id"], o["total"]

def outbox():
    _, ev = call("GET", f"/admin/outbox?pedido={oid}", token=tokAdm)
    return {e["tipo"]: e for e in (ev or [])}

R.nota("-- Se detienen Delivery y Notifications (simula una caída) --")
compose("stop", "delivery", "notifications")
try:
    s, r = webhook(oid, f"TX-OUTBOX-{oid}", total)
    check("Pago confirmado aunque Delivery/Notifications estén caídos", s == 200 and r.get("confirmado"), f"({r})")
    check("La respuesta informa efectos pendientes", (r or {}).get("efectosPendientes", 0) >= 2)
    ev = outbox()
    for t, e in sorted(ev.items()):
        R.nota(f"   {t:<18} {e['estado']:<10} intentos={e['intentos']}  error={e['ultimoError'] or '-'}")
    check("PEDIDO_PAGADO y RESERVA_CONFIRMAR entregados (Orders e Inventory arriba)",
          ev.get("PEDIDO_PAGADO", {}).get("estado") == "ENVIADO" and ev.get("RESERVA_CONFIRMAR", {}).get("estado") == "ENVIADO")
    check("DESPACHO_CREAR y BOLETA_NOTIFICAR quedan PENDIENTES (no se pierden)",
          ev.get("DESPACHO_CREAR", {}).get("estado") == "PENDIENTE" and ev.get("BOLETA_NOTIFICAR", {}).get("estado") == "PENDIENTE")
    s, p = call("GET", f"/orders/{oid}", token=tok)
    check("El pedido quedó PAGADO (el job de expiración ya no lo anulará)", s == 200 and p["estado"] == "PAGADO")
    time.sleep(8)  # deja que el worker reintente y falle con espera exponencial
finally:
    R.nota("-- Se levantan de nuevo Delivery y Notifications --")
    compose("start", "delivery", "notifications")

R.nota("Esperando que el worker del outbox reintente (espera exponencial: 5 s, 10 s, 20 s, 40 s ...)")
t0 = time.time()
while time.time() - t0 < 150:
    ev = outbox()
    if ev and all(e["estado"] == "ENVIADO" for e in ev.values()):
        break
    time.sleep(5)
for t, e in sorted(ev.items()):
    R.nota(f"   {t:<18} {e['estado']:<10} intentos={e['intentos']}")
check(f"Todos los efectos ENVIADOS tras la recuperación ({int(time.time() - t0)} s)", all(e["estado"] == "ENVIADO" for e in ev.values()) and len(ev) == 4)
check("Los reintentos quedaron registrados (intentos > 1)", ev.get("DESPACHO_CREAR", {}).get("intentos", 0) > 1)
s, q = call("GET", "/dispatch-orders?estado=PENDIENTE&size=50", token=tokD)
check("La orden de despacho existe en Delivery", s == 200 and any(x["idPedido"] == oid for x in q))
R.cerrar()
