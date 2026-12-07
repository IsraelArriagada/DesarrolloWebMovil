#!/usr/bin/env python3
"""Pruebas de integración contra el Gateway (http://localhost:5000). Requiere 'docker compose up' y .env.
Uso:  python scripts/smoke_test.py      -> imprime PASS/FAIL y guarda evidencia en evidencia_pruebas.txt
Secciones 1-9: pruebas originales de la Evaluación 2. Sección 10: pruebas de las mejoras (recuperación)."""
import datetime, os, random, urllib.error, urllib.request
from comun import Reporte, call, login, login_staff, webhook

R = Reporte("evidencia_pruebas.txt")
check = R.check
stamp = datetime.datetime.now().strftime("%H%M%S")

def register(mail, nac="1990-01-01"):
    return call("POST", "/clients", {"nombre": "Test", "correo": mail, "password": "Clave1234", "fechaNacimiento": nac, "aceptaTerminos": True})

R.nota("== 1. Registro y edad (C4) ==")
s, _ = register(f"a{stamp}@t.cl"); check("Registro mayor de edad -> 201", s == 201)
s, _ = register(f"m{stamp}@t.cl", "2015-01-01"); check("Registro menor de edad -> 422", s == 422)
s, _ = register(f"a{stamp}@t.cl"); check("Correo duplicado -> 409", s == 409)

R.nota("== 2. Login (C4) ==")
s, r = call("POST", "/auth/login", {"correo": f"a{stamp}@t.cl", "password": "Clave1234"}); check("Login OK -> 200", s == 200)
tokA = r["token"]
register(f"b{stamp}@t.cl"); tokB = login(f"b{stamp}@t.cl", "Clave1234")

R.nota("== 3. Sin token / suplantación de cabeceras / acceso directo (C5) ==")
s, _ = call("POST", "/orders", {"items": []}); check("Sin token -> 401", s == 401)
s, _ = call("GET", "/reports/sales", token=tokA, headers={"X-User-Role": "ADMIN", "X-User-Id": "1"}); check("Spoof X-User-Role no eleva privilegios -> 403", s == 403)
try:
    urllib.request.urlopen("http://localhost:5103/orders/me", timeout=3); direct = 200
except urllib.error.HTTPError as e: direct = e.code
except Exception: direct = 0  # puerto no publicado
check("Acceso directo a servicio rechazado (403 o inalcanzable)", direct in (0, 403), f"(resp={direct})")

R.nota("== 4. Catálogo y pedido (C1, C8) ==")
s, prods = call("GET", "/products"); check("Catálogo público -> 200", s == 200 and len(prods) > 0)
s, o = call("POST", "/orders", {"items": [{"idProducto": 1, "cantidad": 2}], "direccion": "Calle 1", "distanciaKm": 1, "confirmaMayorEdad": True}, tokA)
check("Crear pedido -> 201 y total = 2*3990", s == 201 and o["total"] == 7980, f"({o})")
oid = o["id"]
s, _ = call("GET", f"/orders/{oid}", token=tokB); check("Ownership: otro cliente -> 404", s == 404)
s, _ = call("GET", f"/orders/{oid}", token=tokA); check("Dueño ve su pedido -> 200", s == 200)
s, _ = call("POST", "/orders", {"items": [{"idProducto": 1, "cantidad": 99999}], "direccion": "x", "confirmaMayorEdad": True}, tokA); check("Cantidad excesiva -> 400", s == 400)
s, _ = call("POST", "/orders", {"items": [{"idProducto": 6, "cantidad": 16}], "direccion": "x", "confirmaMayorEdad": True}, tokA); check("Sin stock -> 409", s == 409)

R.nota("== 5. Pagos (C8) ==")
s, r = call("POST", "/payments", {"idPedido": oid}, tokA); check("Iniciar pago -> 200 con monto del servidor", s == 200 and r["monto"] == 7980)
s, r2 = call("POST", "/payments", {"idPedido": oid}, tokA); check("[Mejora] Reintentar inicio de pago no duplica el PAGO pendiente", s == 200 and r2.get("reutilizado") is True)
s, _ = call("POST", "/payments", {"idPedido": oid, "metodo": "BITCOIN"}, tokA); check("[Mejora] Método de pago no soportado -> 400 (antes 500)", s == 400)
s, _ = webhook(oid, f"TX-{stamp}", 1, "APPROVED"); check("Webhook monto distinto -> 422", s == 422)
s, _ = call("POST", "/payments/webhook", raw=b'{"orderId":1}', headers={"X-Signature": "bad"}); check("Webhook firma inválida -> 401", s == 401)
s, r = webhook(oid, f"TX-{stamp}", 7980); check("Webhook válido -> confirmado", s == 200 and r.get("confirmado"), f"({r})")
check("[Mejora] Outbox: los 4 efectos del pago se entregaron al instante", s == 200 and r.get("efectosPendientes") == 0)
s, r = webhook(oid, f"TX-{stamp}", 7980); check("Pago duplicado idempotente (no doble cobro)", s == 200 and r.get("duplicado"))
s, r = call("GET", f"/receipts/{oid}", token=tokA); check("Boleta emitida", s == 200 and r["numero"].startswith("B-"))
s, _ = call("GET", f"/receipts/{oid}", token=tokB); check("Boleta ajena -> 404", s == 404)
s, r = call("GET", f"/orders/{oid}", token=tokA); check("Pedido queda PAGADO", s == 200 and r["estado"] == "PAGADO")

R.nota("== 6. Anulación y recuperación de stock (C8) ==")
s, st0 = call("GET", "/products/2"); st = st0["stock"]
s, o2 = call("POST", "/orders", {"items": [{"idProducto": 2, "cantidad": 3}], "direccion": "Calle 2", "confirmaMayorEdad": True}, tokA)
s, st1 = call("GET", "/products/2"); check("Reserva descuenta stock", st1["stock"] == st - 3)
s, _ = call("PATCH", f"/orders/{o2['id']}/cancel", {"motivo": "prueba"}, tokA); check("Anular pedido -> 200", s == 200)
s, st2 = call("GET", "/products/2"); check("Anulación recupera stock", st2["stock"] == st)

R.nota("== 7. GraphQL (C6) ==")
def gql(q, tok): return call("POST", "/graphql", {"query": q}, tok)
s, r = gql("{ resumenPedido(id:%d){ referencia total items{ cantidad producto{ nombre } } } }" % oid, tokA)
check("GraphQL resumenPedido agrega Orders+Inventory", s == 200 and r.get("data", {}).get("resumenPedido") and not r.get("errors"), f"({r})")
s, r = gql("{ resumenPedido(id:%d){ idCliente } }" % oid, tokA); check("GraphQL: campo idCliente denegado a CLIENTE", bool(r.get("errors")))
s, r = gql("{ resumenPedido(id:%d){ referencia } }" % oid, tokB); check("GraphQL: pedido ajeno -> null", s == 200 and r["data"]["resumenPedido"] is None)
s, r = gql("{ catalogo{ nodes{ id } } }", None); check("GraphQL sin token -> 401", s == 401)
bomb = "{ a:catalogo(first:20){nodes{id}} " + " ".join(f"b{i}:catalogo(first:20){{nodes{{id}}}}" for i in range(30)) + " }"
s, r = gql(bomb, tokA); check("GraphQL rechaza consulta de costo excesivo", bool(r and r.get("errors")))
s, r = gql("{ catalogo(first:500){ nodes{ id } } }", tokA); check("GraphQL limita tamaño de página", bool(r and r.get("errors")))

R.nota("== 8. Roles (C4) ==")
s, _ = call("GET", "/dispatch-orders", token=tokA); check("CLIENTE no accede a despacho -> 403", s == 403)
s, _ = call("POST", "/products", {"id": 99, "nombre": "x", "categoria": "x", "precio": 1, "stock": 1}, tokA); check("CLIENTE no crea productos -> 403", s == 403)

R.nota("== 9. Despacho con verificación de edad (C8, Ley 19.925) ==")
tokD = login_staff("despacho")
if check("Login staff DESPACHO (clave SEED_ADMIN_PWD)", tokD is not None):
    s, q = call("GET", "/dispatch-orders?estado=PENDIENTE&size=50", token=tokD); check("DESPACHO ve cola (creada por el outbox de Pagos)", s == 200 and any(x["idPedido"] == oid for x in q))
    did = next((x["id"] for x in q if x["idPedido"] == oid), None)
    call("PATCH", f"/dispatch-orders/{did}/status", {"estado": "EN_PREPARACION"}, tokD); call("PATCH", f"/dispatch-orders/{did}/status", {"estado": "EN_RUTA"}, tokD)
    s, _ = call("PATCH", f"/dispatch-orders/{did}/status", {"estado": "ENTREGADO"}, tokD); check("Entrega sin verificar edad -> 422", s == 422)
    s, _ = call("PATCH", f"/dispatch-orders/{did}/status", {"estado": "ENTREGADO", "edadVerificada": True}, tokD); check("Entrega con edad verificada -> 200", s == 200)
    s, r = call("GET", f"/orders/{oid}", token=tokA); check("Pedido sincronizado a ENTREGADO por Delivery", r and r["estado"] == "ENTREGADO")

R.nota("== 10. Mejoras de la recuperación ==")
s, r = call("POST", "/auth/login", {"correo": f"noexiste{stamp}@t.cl", "password": "Clave1234"})
check("[C4] Login con correo inexistente -> 401 con el mismo mensaje", s == 401 and r and r.get("error") == "Credenciales inválidas")
# Idempotency-Key: el doble clic no crea dos pedidos ni reserva dos veces
_, p3 = call("GET", "/products/3"); st3 = p3["stock"]
clave = f"prueba-{stamp}-{random.randint(1000, 9999)}"
pedido = {"items": [{"idProducto": 3, "cantidad": 1}], "direccion": "Calle 3", "confirmaMayorEdad": True}
s1, a = call("POST", "/orders", pedido, tokA, headers={"Idempotency-Key": clave})
s2, b = call("POST", "/orders", pedido, tokA, headers={"Idempotency-Key": clave})
check("[C8] Misma Idempotency-Key -> mismo pedido (201 y luego 200)", s1 == 201 and s2 == 200 and a["id"] == b["id"] and b.get("reutilizado") is True, f"(ids {a and a.get('id')} / {b and b.get('id')})")
_, p3b = call("GET", "/products/3"); check("[C8] El reintento NO reservó stock dos veces", p3b["stock"] == st3 - 1, f"(stock {st3} -> {p3b['stock']})")
s, _ = call("POST", "/orders", pedido, tokB, headers={"Idempotency-Key": clave}); check("[C8] La clave es por cliente: otro cliente con la misma clave crea su propio pedido", s == 201)
s, _ = call("POST", "/orders", pedido, tokA, headers={"Idempotency-Key": "x"}); check("[C1] Idempotency-Key mal formada -> 400", s == 400)
s, _ = call("POST", "/orders", {"items": [{"idProducto": 1, "cantidad": 1}, {"idProducto": 1, "cantidad": 2}], "direccion": "x", "confirmaMayorEdad": True}, tokA)
check("[C1] Producto repetido en el pedido -> 400", s == 400)
tokAdm = login_staff("admin")
if check("Login staff ADMIN", tokAdm is not None):
    s, ev = call("GET", f"/admin/outbox?pedido={oid}", token=tokAdm)
    tipos = sorted(e["tipo"] for e in ev) if s == 200 else []
    check("[C8] /admin/outbox: 4 efectos del pago ENVIADOS", s == 200 and len(ev) == 4 and all(e["estado"] == "ENVIADO" for e in ev), f"({tipos})")
    s, _ = call("GET", "/admin/outbox", token=tokA); check("[C4] CLIENTE no ve el outbox -> 403", s == 403)
    pid = random.randint(100000, 999999)
    prod = {"id": pid, "nombre": "Producto prueba", "categoria": "Pruebas", "precio": 1000, "stock": 1}
    s1, _ = call("POST", "/products", prod, tokAdm); s2, _ = call("POST", "/products", prod, tokAdm)
    check("[C1] Producto con id duplicado -> 409 (antes 500)", s1 == 201 and s2 == 409, f"({s1}, {s2})")
    s, _ = call("PUT", "/clients/999999999", {"nombre": "X"}, tokAdm); check("[C1] Editar cliente inexistente -> 404 (antes 204)", s == 404)
s, w = webhook(a["id"], f"TX-{stamp}-IDEM", a["total"])
s, _ = call("PATCH", f"/orders/{a['id']}/cancel", {"motivo": "arrepentido"}, tokA)
check("[C8] Cliente NO puede anular un pedido PAGADO -> 409 (antes quedaba cobrado y anulado)", s == 409)
_, c = call("POST", "/orders", pedido, tokB)
s, _ = call("PATCH", f"/orders/{c['id']}/cancel", {"motivo": "arrepentido"}, tokB)
check("[C8] Cliente SÍ puede anular su pedido pendiente de pago", s == 200)

R.cerrar()
