#!/usr/bin/env python3
"""Verifica que cada contenedor reciba SOLO los secretos que necesita (mejora C5, mínimo privilegio).
Uso (con el sistema levantado):  python scripts/verificar_secretos.py
Muestra solo NOMBRES de variables, nunca sus valores (seguro para grabar en video)."""
from comun import Reporte, compose

SENSIBLE = ("PWD", "PASSWORD", "SECRET", "KEY", "TOKEN")
ESPERADO = {
    "clients":       {"DB_CLIENTS_PWD", "GATEWAY_INTERNAL_TOKEN", "JWT_SECRET", "SEED_ADMIN_PWD", "SVC_ORDERS_KEY", "SVC_PAYMENTS_KEY"},
    "inventory":     {"DB_INVENTORY_PWD", "GATEWAY_INTERNAL_TOKEN", "SVC_ORDERS_KEY", "SVC_PAYMENTS_KEY", "SVC_GRAPHQL_KEY"},
    "orders":        {"DB_ORDERS_PWD", "GATEWAY_INTERNAL_TOKEN", "SVC_ORDERS_KEY", "SVC_PAYMENTS_KEY", "SVC_DELIVERY_KEY", "SVC_GRAPHQL_KEY"},
    "payments":      {"DB_PAYMENTS_PWD", "GATEWAY_INTERNAL_TOKEN", "SVC_PAYMENTS_KEY", "WEBHOOK_SECRET"},
    "delivery":      {"DB_DELIVERY_PWD", "GATEWAY_INTERNAL_TOKEN", "SVC_DELIVERY_KEY", "SVC_PAYMENTS_KEY"},
    "notifications": {"DB_NOTIFICATIONS_PWD", "GATEWAY_INTERNAL_TOKEN", "SVC_PAYMENTS_KEY"},
    "graphql":       {"GATEWAY_INTERNAL_TOKEN", "SVC_GRAPHQL_KEY"},
    "gateway":       {"GATEWAY_INTERNAL_TOKEN", "JWT_SECRET"},
}
# Ejemplos que antes SÍ estaban (todos recibían el .env completo) y ahora no deben estar
NUNCA = {
    "orders": ["WEBHOOK_SECRET", "JWT_SECRET", "DB_PAYMENTS_PWD", "SEED_ADMIN_PWD"],
    "notifications": ["JWT_SECRET", "WEBHOOK_SECRET", "DB_CLIENTS_PWD"],
    "gateway": ["DB_ORDERS_PWD", "WEBHOOK_SECRET", "ORACLE_PWD"],
    "graphql": ["JWT_SECRET", "DB_INVENTORY_PWD"],
}

R = Reporte("evidencia_secretos.txt")
for svc, esperado in ESPERADO.items():
    p = compose("exec", "-T", svc, "printenv", check=False)
    if p.returncode != 0:
        R.check(f"{svc}: contenedor accesible", False, p.stderr.strip()[:120]); continue
    nombres = {l.split("=", 1)[0] for l in p.stdout.splitlines() if "=" in l}
    sensibles = {n for n in nombres if any(x in n for x in SENSIBLE)}
    R.check(f"{svc}: recibe exactamente sus {len(esperado)} secretos", sensibles == esperado,
            f"-> {sorted(sensibles)}" + (f"  sobran {sorted(sensibles - esperado)}" if sensibles - esperado else "")
            + (f"  faltan {sorted(esperado - sensibles)}" if esperado - sensibles else ""))
    for n in NUNCA.get(svc, []):
        R.check(f"{svc}: NO conoce {n}", n not in nombres)
R.cerrar()
