#!/usr/bin/env python3
"""Verifica el mínimo privilegio en secretos (Evaluación 3: HashiCorp Vault).

1) Cada contenedor de aplicación monta en /run/secrets SOLO su token de Vault (VAULT_TOKEN) y no tiene
   secretos en variables de entorno.
2) Con el token de cada servicio, Vault entrega SUS secretos (política del servicio) y NIEGA (403) los ajenos.
Uso (con el sistema levantado):  python scripts/verificar_secretos.py
Muestra solo NOMBRES y resultados, nunca valores (seguro para grabar en video)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "e2e"))
from comun import Reporte, compose  # noqa: E402
from infra import vault_leer  # noqa: E402

# Debe coincidir con vault/init.sh (políticas) y con la matriz de identidades (ADR-003, ADR-004)
POLITICA = {
    "gateway":       {"GATEWAY_INTERNAL_TOKEN"},
    "auth":          {"JWT_SECRET", "GATEWAY_INTERNAL_TOKEN", "SVC_AUTH_KEY"},
    "clients":       {"DB_CLIENTS_PWD", "SEED_ADMIN_PWD", "GATEWAY_INTERNAL_TOKEN", "SVC_ORDERS_KEY", "SVC_PAYMENTS_KEY", "SVC_AUTH_KEY"},
    "inventory":     {"DB_INVENTORY_PWD", "GATEWAY_INTERNAL_TOKEN", "SVC_ORDERS_KEY", "SVC_PAYMENTS_KEY", "SVC_GRAPHQL_KEY"},
    "orders":        {"DB_ORDERS_PWD", "GATEWAY_INTERNAL_TOKEN", "SVC_ORDERS_KEY", "SVC_PAYMENTS_KEY", "SVC_DELIVERY_KEY", "SVC_GRAPHQL_KEY"},
    "payments":      {"DB_PAYMENTS_PWD", "GATEWAY_INTERNAL_TOKEN", "SVC_PAYMENTS_KEY", "WEBHOOK_SECRET"},
    "delivery":      {"DB_DELIVERY_PWD", "GATEWAY_INTERNAL_TOKEN", "SVC_DELIVERY_KEY", "SVC_PAYMENTS_KEY"},
    "notifications": {"DB_NOTIFICATIONS_PWD", "GATEWAY_INTERNAL_TOKEN", "SVC_PAYMENTS_KEY"},
    "graphql":       {"GATEWAY_INTERNAL_TOKEN", "SVC_GRAPHQL_KEY"},
}
# Ejemplos de lo que un servicio comprometido NO debe poder leer
NUNCA = {
    "gateway": ["JWT_SECRET", "DB_ORDERS_PWD", "WEBHOOK_SECRET"],
    "auth": ["DB_CLIENTS_PWD", "WEBHOOK_SECRET"],
    "orders": ["WEBHOOK_SECRET", "JWT_SECRET", "DB_PAYMENTS_PWD"],
    "payments": ["JWT_SECRET", "DB_ORDERS_PWD"],
    "notifications": ["JWT_SECRET", "WEBHOOK_SECRET", "SVC_ORDERS_KEY"],
    "graphql": ["JWT_SECRET", "DB_INVENTORY_PWD"],
}
TODOS = {n for s in POLITICA.values() for n in s} | {"VAULT_ROOT_TOKEN", "ORACLE_PWD"}

R = Reporte("secretos.txt")
for svc, permitidos in POLITICA.items():
    p = compose("exec", "-T", svc, "ls", "-1", "/run/secrets", check=False)
    if p.returncode != 0:
        R.check(f"{svc}: contenedor accesible", False, p.stderr.strip()[:120])
        continue
    montados = {ln.strip() for ln in p.stdout.splitlines() if ln.strip()}
    R.check(f"{svc}: solo monta su token de Vault", montados == {"VAULT_TOKEN"}, f"-> {sorted(montados)}")
    env = compose("exec", "-T", svc, "printenv", check=False)
    en_env = sorted({ln.split("=", 1)[0] for ln in env.stdout.splitlines() if "=" in ln} & TODOS)
    R.check(f"{svc}: ningún secreto en variables de entorno", not en_env, f"({en_env})" if en_env else "")
    for n in sorted(permitidos):
        c, msg = vault_leer(svc, n)
        R.check(f"{svc}: Vault entrega {n}", c == 0, msg if c else "")
    for n in NUNCA.get(svc, []):
        c, msg = vault_leer(svc, n)
        R.check(f"{svc}: Vault NIEGA {n}", c != 0 and "permission denied" in msg.lower(), msg[:160])
R.cerrar()
