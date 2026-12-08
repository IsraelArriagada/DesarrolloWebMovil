#!/usr/bin/env python3
"""Para la demostración (rápido): con el token de Vault de UN servicio, pide un secreto propio y uno ajeno.
    python scripts/vault_permiso.py                 (orders: DB_ORDERS_PWD y WEBHOOK_SECRET)
    python scripts/vault_permiso.py orders DB_ORDERS_PWD WEBHOOK_SECRET
Nunca muestra valores: solo si Vault entregó o negó."""
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "e2e"))
from infra import vault_leer  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
svc = sys.argv[1] if len(sys.argv) > 1 else "orders"
nombres = sys.argv[2:] or ["DB_ORDERS_PWD", "WEBHOOK_SECRET"]
for n in nombres:
    c, msg = vault_leer(svc, n)
    if c == 0:
        print(f"[ENTREGA] Vault le entrega a '{svc}' el secreto {n} (valor no mostrado)")
    elif "permission denied" in msg.lower():
        print(f"[NIEGA]   Vault le niega a '{svc}' el secreto {n}: 403 permission denied")
    else:
        print(f"[ERROR]   {n}: {msg[:200]}")
