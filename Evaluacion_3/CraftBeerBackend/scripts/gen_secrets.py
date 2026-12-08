#!/usr/bin/env python3
"""Genera los secretos del despliegue local (uno por archivo en ./secrets) y el .env de configuración.

Funciona igual en Windows, macOS y Linux (solo biblioteca estándar):
    python scripts/gen_secrets.py              # crea lo que falte, no toca lo existente
    python scripts/gen_secrets.py --rotate JWT_SECRET WEBHOOK_SECRET   # rota secretos puntuales
    python scripts/gen_secrets.py --force      # regenera TODO (requiere `docker compose down -v`)

Los valores nunca se imprimen ni se versionan (./secrets y .env están en .gitignore).
Cada contenedor monta solo los archivos que necesita (ver docker-compose.yml y docs/secretos.md).
"""
import argparse
import pathlib
import secrets
import string
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SECRETS_DIR = ROOT / "secrets"
ENV_FILE = ROOT / ".env"
ALNUM = string.ascii_letters + string.digits

# nombre -> (longitud, descripción). Solo alfanuméricos: evitan problemas de escape en sqlplus y cadenas de conexión.
SECRETS = {
    "ORACLE_PWD": (24, "SYS/SYSTEM de Oracle (solo el contenedor oracle)"),
    "DB_CLIENTS_PWD": (24, "usuario Oracle CLIENTS"),
    "DB_INVENTORY_PWD": (24, "usuario Oracle INVENTORY"),
    "DB_ORDERS_PWD": (24, "usuario Oracle ORDERS"),
    "DB_PAYMENTS_PWD": (24, "usuario Oracle PAYMENTS"),
    "DB_DELIVERY_PWD": (24, "usuario Oracle DELIVERY"),
    "DB_NOTIFICATIONS_PWD": (24, "usuario Oracle NOTIFICATIONS"),
    "JWT_SECRET": (64, "firma HS256 de los JWT (solo el Auth Service: emite y valida)"),
    "GATEWAY_INTERNAL_TOKEN": (48, "identidad del API Gateway ante los servicios"),
    "SVC_ORDERS_KEY": (48, "identidad de servicio de orders"),
    "SVC_PAYMENTS_KEY": (48, "identidad de servicio de payments"),
    "SVC_DELIVERY_KEY": (48, "identidad de servicio de delivery"),
    "SVC_GRAPHQL_KEY": (48, "identidad de servicio del GraphQL Gateway"),
    "SVC_AUTH_KEY": (48, "identidad de servicio del Auth Service (verifica credenciales en clients)"),
    "WEBHOOK_SECRET": (48, "HMAC compartido con el proveedor de pagos (pasarela de prueba)"),
    "SEED_ADMIN_PWD": (16, "clave inicial de los usuarios staff de prueba"),
    # Evaluación 3 — HashiCorp Vault (administrador de secretos)
    "VAULT_ROOT_TOKEN": (40, "token raíz de Vault: SOLO vault y vault-init (carga secretos y políticas)"),
}
# Un token de Vault por servicio ("secret zero"): es lo único que el servicio recibe como archivo.
# vault-init lo registra en Vault con la política del servicio (solo puede leer SUS secretos).
VAULT_SERVICES = ["gateway", "auth", "clients", "inventory", "orders", "payments", "delivery", "notifications", "graphql"]
for _s in VAULT_SERVICES:
    SECRETS[f"VAULT_TOKEN_{_s.upper()}"] = (40, f"token de Vault del servicio {_s} (política {_s})")

ENV_TEMPLATE = """# Configuración NO secreta. Los secretos viven en ./secrets (un archivo por secreto).
PAYMENT_PROVIDER=fake
MAIL_PROVIDER=fake
# URL pública de la pasarela de pago de prueba (el navegador es redirigido aquí)
PAYMENT_CHECKOUT_URL=http://localhost:5100
# Orígenes permitidos por CORS en el Gateway (el frontend se sirve en :8080)
CORS_ORIGINS=http://localhost:8080,http://127.0.0.1:8080
"""


def gen(n: int) -> str:
    # Primer carácter letra: Oracle exige que la contraseña no empiece con dígito.
    return secrets.choice(string.ascii_letters) + "".join(secrets.choice(ALNUM) for _ in range(n - 1))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="regenerar todos los secretos")
    ap.add_argument("--rotate", nargs="*", default=[], metavar="NOMBRE", help="regenerar solo estos secretos")
    a = ap.parse_args()

    unknown = [r for r in a.rotate if r not in SECRETS]
    if unknown:
        print("Secretos desconocidos:", ", ".join(unknown), file=sys.stderr)
        return 2

    SECRETS_DIR.mkdir(exist_ok=True)
    created, kept = [], []
    for name, (length, _desc) in SECRETS.items():
        f = SECRETS_DIR / name
        if f.exists() and not a.force and name not in a.rotate:
            kept.append(name)
            continue
        f.write_text(gen(length), encoding="ascii", newline="")
        created.append(name)

    if not ENV_FILE.exists() or a.force:
        ENV_FILE.write_text(ENV_TEMPLATE, encoding="utf-8")
        print("Creado .env (configuración no secreta)")

    print(f"Secretos nuevos/rotados: {', '.join(created) or 'ninguno'}")
    print(f"Secretos conservados:    {len(kept)}")
    if any(n.startswith(("DB_", "ORACLE_")) for n in created) and kept:
        print("AVISO: rotaste una clave de base de datos. Si el volumen de Oracle ya existe, ejecuta "
              "`docker compose down -v` o cambia la clave en Oracle con ALTER USER antes de reiniciar.")
    if "JWT_SECRET" in created:
        print("Nota: rotar JWT_SECRET invalida todas las sesiones activas (revocación masiva).")
    print("Clave de usuarios staff: archivo secrets/SEED_ADMIN_PWD")
    return 0


if __name__ == "__main__":
    sys.exit(main())
