#!/usr/bin/env python3
"""Verifica el mínimo privilegio en secretos (C5): cada contenedor monta en /run/secrets SOLO los que usa,
y ningún secreto viaja en variables de entorno.
Uso (con el sistema levantado):  python scripts/verificar_secretos.py
Muestra solo NOMBRES de archivos y variables, nunca valores (seguro para grabar en video)."""
from comun import Reporte, compose

SENSIBLE = ("PWD", "PASSWORD", "SECRET", "KEY", "TOKEN")
# Debe coincidir con docker-compose.yml y con la matriz de identidades (docs/08, ADR-003)
ESPERADO = {
    "clients":       {"DB_CLIENTS_PWD", "JWT_SECRET", "SEED_ADMIN_PWD", "GATEWAY_INTERNAL_TOKEN", "SVC_ORDERS_KEY", "SVC_PAYMENTS_KEY"},
    "inventory":     {"DB_INVENTORY_PWD", "GATEWAY_INTERNAL_TOKEN", "SVC_ORDERS_KEY", "SVC_PAYMENTS_KEY", "SVC_GRAPHQL_KEY"},
    "orders":        {"DB_ORDERS_PWD", "GATEWAY_INTERNAL_TOKEN", "SVC_ORDERS_KEY", "SVC_PAYMENTS_KEY", "SVC_DELIVERY_KEY", "SVC_GRAPHQL_KEY"},
    "payments":      {"DB_PAYMENTS_PWD", "GATEWAY_INTERNAL_TOKEN", "SVC_PAYMENTS_KEY", "WEBHOOK_SECRET"},
    "delivery":      {"DB_DELIVERY_PWD", "GATEWAY_INTERNAL_TOKEN", "SVC_DELIVERY_KEY", "SVC_PAYMENTS_KEY"},
    "notifications": {"DB_NOTIFICATIONS_PWD", "GATEWAY_INTERNAL_TOKEN", "SVC_PAYMENTS_KEY"},
    "graphql":       {"GATEWAY_INTERNAL_TOKEN", "SVC_GRAPHQL_KEY"},
    "gateway":       {"JWT_SECRET", "GATEWAY_INTERNAL_TOKEN"},
}
# Ejemplos de lo que un contenedor comprometido NO debe poder leer
NUNCA = {
    "orders": ["WEBHOOK_SECRET", "JWT_SECRET", "DB_PAYMENTS_PWD"],
    "notifications": ["JWT_SECRET", "WEBHOOK_SECRET", "SVC_ORDERS_KEY"],
    "gateway": ["DB_ORDERS_PWD", "WEBHOOK_SECRET", "ORACLE_PWD"],
    "graphql": ["JWT_SECRET", "DB_INVENTORY_PWD"],
}

R = Reporte("secretos.txt")
for svc, esperado in ESPERADO.items():
    p = compose("exec", "-T", svc, "ls", "-1", "/run/secrets", check=False)
    if p.returncode != 0:
        R.check(f"{svc}: contenedor accesible", False, p.stderr.strip()[:120]); continue
    montados = {l.strip() for l in p.stdout.splitlines() if l.strip()}
    R.check(f"{svc}: monta exactamente sus {len(esperado)} secretos", montados == esperado,
            f"-> {sorted(montados)}" + (f"  sobran {sorted(montados - esperado)}" if montados - esperado else "")
            + (f"  faltan {sorted(esperado - montados)}" if esperado - montados else ""))
    for n in NUNCA.get(svc, []):
        R.check(f"{svc}: NO tiene {n}", n not in montados)
    env = compose("exec", "-T", svc, "printenv", check=False)
    en_env = sorted({l.split("=", 1)[0] for l in env.stdout.splitlines() if "=" in l} &
                    {n for s in ESPERADO.values() for n in s})
    R.check(f"{svc}: ningún secreto en variables de entorno", not en_env, f"({en_env})" if en_env else "")
R.cerrar()
