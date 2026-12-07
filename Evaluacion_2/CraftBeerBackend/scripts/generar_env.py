#!/usr/bin/env python3
"""Crea .env a partir de .env.example con secretos aleatorios nuevos (no reemplaza un .env existente).
Uso (Windows, Mac o Linux):  python scripts/generar_env.py   [--forzar]"""
import os, secrets, string, sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EJEMPLO, DESTINO = os.path.join(RAIZ, ".env.example"), os.path.join(RAIZ, ".env")
NO_SECRETOS = {"PAYMENT_PROVIDER", "MAIL_PROVIDER", "CORS_ORIGINS"}
ALFANUM = string.ascii_letters + string.digits

def clave_oracle(n=24):
    # Oracle: debe empezar con letra; usamos solo letras y números para evitar problemas de comillas
    return secrets.choice(string.ascii_letters) + "".join(secrets.choice(ALFANUM) for _ in range(n - 2)) + secrets.choice(string.digits)

def valor(nombre):
    if nombre.endswith("_PWD"):
        return clave_oracle()
    return secrets.token_urlsafe(48)  # JWT_SECRET, tokens y claves de servicio: 64 caracteres

if os.path.exists(DESTINO) and "--forzar" not in sys.argv:
    sys.exit(".env ya existe; no lo toco. Usa --forzar para regenerarlo (y luego 'docker compose down -v').")

lineas = []
with open(EJEMPLO, encoding="utf-8") as f:
    for linea in f:
        s = linea.rstrip("\n")
        if s and not s.startswith("#") and "=" in s:
            k, v = s.split("=", 1)
            if k not in NO_SECRETOS:
                s = f"{k}={valor(k)}"
        lineas.append(s)
with open(DESTINO, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(lineas) + "\n")
print(".env creado con secretos aleatorios. La clave del staff está en SEED_ADMIN_PWD (no la muestres en el video).")
