#!/usr/bin/env python3
"""Prueba de identidades técnicas y mínimo privilegio (mejora C5, ADR-003).
Corre DENTRO de la red interna de Docker, porque los servicios no publican puertos:
    docker compose --profile test run --rm tester
Llama directo a cada microservicio con la clave de distintos servicios y verifica que solo el
servicio dueño de cada paso pueda ejecutarlo. Usa IDs inexistentes: un 404 significa "autorizado,
pero no existe" y un 403 significa "rechazado por identidad". No modifica datos reales."""
import json, os, sys, urllib.error, urllib.request

try: sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception: pass

def clave(n):
    ruta = f"/run/secrets/SVC_{n.upper()}_KEY"   # Docker secret montado solo en el contenedor tester
    return open(ruta).read().strip() if os.path.exists(ruta) else os.environ[f"SVC_{n.upper()}_KEY"]

KEYS = {n: clave(n) for n in ("orders", "payments", "delivery", "graphql")}
KEYS["falsa"] = "clave-inventada-que-no-existe"
NO_EXISTE = 999999999
ok = total = 0


def req(method, url, quien=None, body=None):
    h = {"Content-Type": "application/json"}
    if quien: h["X-Service-Key"] = KEYS[quien]
    data = json.dumps(body).encode() if body is not None else None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h, method=method), timeout=10) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return 0


def caso(desc, method, url, quien, esperado, body=None):
    global ok, total
    obtenido = req(method, url, quien, body)
    total += 1; ok += obtenido == esperado
    print(f"[{'PASS' if obtenido == esperado else 'FAIL'}] {desc:<66} {quien or 'sin clave':<9} esperado {esperado}  obtenido {obtenido}")


ORD, INV, CLI = "http://orders:8080", "http://inventory:8080", "http://clients:8080"
DEL, NOT = "http://delivery:8080", "http://notifications:8080"
pagado = {"estado": "PAGADO"}

print("== Orders: ¿quién puede cambiar el estado de un pedido? ==")
caso("Sin clave de servicio -> rechazado", "PATCH", f"{ORD}/orders/{NO_EXISTE}/status", None, 403, pagado)
caso("Clave inventada -> rechazado", "PATCH", f"{ORD}/orders/{NO_EXISTE}/status", "falsa", 403, pagado)
caso("GraphQL NO puede marcar PAGADO (antes sí podía)", "PATCH", f"{ORD}/orders/{NO_EXISTE}/status", "graphql", 403, pagado)
caso("Delivery NO puede marcar PAGADO", "PATCH", f"{ORD}/orders/{NO_EXISTE}/status", "delivery", 403, pagado)
caso("Payments SÍ puede marcar PAGADO (404 = autorizado, no existe)", "PATCH", f"{ORD}/orders/{NO_EXISTE}/status", "payments", 404, pagado)
caso("Payments NO puede marcar ENTREGADO", "PATCH", f"{ORD}/orders/{NO_EXISTE}/status", "payments", 403, {"estado": "ENTREGADO"})
caso("Delivery SÍ puede marcar EN_DESPACHO", "PATCH", f"{ORD}/orders/{NO_EXISTE}/status", "delivery", 404, {"estado": "EN_DESPACHO"})
caso("GraphQL sin usuario NO lee pedidos (antes: bypass interno)", "GET", f"{ORD}/orders/{NO_EXISTE}", "graphql", 401)
caso("Payments sin usuario SÍ lee pedidos (lo necesita para cobrar)", "GET", f"{ORD}/orders/{NO_EXISTE}", "payments", 404)

print("== Inventory: reservas de stock ==")
reserva = {"ref": "PRUEBA-ID", "items": []}
caso("GraphQL NO puede reservar stock (antes sí podía)", "POST", f"{INV}/stock/reservations", "graphql", 403, reserva)
caso("Payments NO puede reservar stock", "POST", f"{INV}/stock/reservations", "payments", 403, reserva)
caso("Orders SÍ puede reservar (400 = autorizado, ítems vacíos)", "POST", f"{INV}/stock/reservations", "orders", 400, reserva)
caso("Orders NO puede confirmar una reserva", "POST", f"{INV}/stock/reservations/NO-EXISTE/confirm", "orders", 403)
caso("Payments SÍ puede confirmar una reserva", "POST", f"{INV}/stock/reservations/NO-EXISTE/confirm", "payments", 204)
caso("GraphQL NO puede liberar reservas", "DELETE", f"{INV}/stock/reservations/NO-EXISTE", "graphql", 403)

print("== Clients: datos de contacto y elegibilidad ==")
caso("GraphQL NO ve datos de contacto", "GET", f"{CLI}/clients/{NO_EXISTE}/eligibility", "graphql", 403)
caso("Delivery NO ve datos de contacto (antes sí)", "GET", f"{CLI}/clients/{NO_EXISTE}/eligibility", "delivery", 403)
caso("Orders SÍ consulta elegibilidad", "GET", f"{CLI}/clients/{NO_EXISTE}/eligibility", "orders", 404)

print("== Delivery y Notifications: solo Payments ==")
caso("Orders NO crea órdenes de despacho", "POST", f"{DEL}/dispatch-orders", "orders", 403, {"idPedido": 0, "idCliente": 0, "direccion": ""})
caso("Payments SÍ (400 = autorizado, datos inválidos)", "POST", f"{DEL}/dispatch-orders", "payments", 400, {"idPedido": 0, "idCliente": 0, "direccion": ""})
nota = {"tipo": "BOLETA", "destinatario": "sin-arroba", "asunto": "x", "cuerpo": "x"}
caso("Delivery NO envía correos (antes sí)", "POST", f"{NOT}/notifications", "delivery", 403, nota)
caso("Payments SÍ (400 = autorizado, destinatario inválido)", "POST", f"{NOT}/notifications", "payments", 400, nota)

print(f"RESULTADO: {ok}/{total} pruebas OK")
sys.exit(0 if ok == total else 1)
