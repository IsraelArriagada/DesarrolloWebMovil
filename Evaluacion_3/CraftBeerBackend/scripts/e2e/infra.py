"""Utilidades de las pruebas de extremo a extremo (Evaluación 3).

- Logs de contenedores filtrados por identificador de correlación (cid).
- Verificación de persistencia INDEPENDIENTE de la pantalla: consulta SQL directa en Oracle con el usuario
  del esquema (la clave se lee de ./secrets y se envía por stdin, nunca en la línea de comandos ni en la evidencia).
- Detención/arranque controlado de contenedores para los escenarios de fallo.
- Depuración de evidencias: nunca se guardan tokens, contraseñas ni cabeceras Authorization.
"""
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import pathlib
import re
import subprocess
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
SERVICIOS_LOG = ["gateway", "auth", "clients", "inventory", "orders", "payments", "delivery", "notifications", "graphql", "pasarela"]
TZ = dt.datetime.now().astimezone().tzinfo


def ahora_iso():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def run(cmd, inp=None, timeout=120):
    p = subprocess.run(cmd, cwd=ROOT, input=inp, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def secreto(nombre):
    return (ROOT / "secrets" / nombre).read_text(encoding="ascii").strip()


def commit():
    c, out = run(["git", "rev-parse", "--short", "HEAD"])
    if c == 0:
        return out.strip()
    v = ROOT / "VERSION"
    return v.read_text(encoding="utf-8").strip() if v.exists() else "desconocida"


# ------------------------------------------------------------------ logs por cid
def logs_por_cid(cids, desde, servicios=None, extra=()):
    """Devuelve {servicio: [líneas]} con las líneas que contienen alguno de los cid (o de los textos extra)."""
    claves = [c for c in list(cids) + list(extra) if c]
    res = {}
    for s in servicios or SERVICIOS_LOG:
        _, out = run(["docker", "compose", "logs", "--no-color", "--since", desde, s], timeout=60)
        lineas = [ln for ln in out.splitlines() if any(k in ln for k in claves)]
        if lineas:
            res[s] = [limpiar(ln) for ln in lineas]
    return res


TOKEN_RX = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")


VAULT_RX = re.compile(r"(Root Token|Unseal Key|root_token|token_id)(\"?\s*[:=]\s*\"?)[A-Za-z0-9.+/=_-]{8,}")


def limpiar(texto):
    """Quita JWT y credenciales de Vault (modo dev imprime token raíz y unseal key) y cualquier valor de ./secrets."""
    texto = TOKEN_RX.sub("<JWT depurado>", texto)
    texto = VAULT_RX.sub(r"\1\2<depurado>", texto)
    d = ROOT / "secrets"
    if d.exists():
        for f in d.iterdir():
            try:
                v = f.read_text(encoding="ascii").strip()
            except Exception:
                continue
            if len(v) >= 8:
                texto = texto.replace(v, f"<{f.name} depurado>")
    return texto


# ------------------------------------------------------------------ persistencia (Oracle)
def bd(esquema, sql):
    """Ejecuta un SELECT como el usuario del esquema y devuelve lista de dicts (CSV de sqlplus)."""
    pwd = secreto(f"DB_{esquema.upper()}_PWD")
    script = (f"CONNECT {esquema}/{pwd}@//localhost:1521/XEPDB1\n"
              "SET MARKUP CSV ON QUOTE OFF\nSET FEEDBACK OFF\nSET PAGESIZE 50000\nSET LINESIZE 32000\n"
              f"{sql.rstrip(';')};\nEXIT\n")
    c, out = run(["docker", "compose", "exec", "-T", "oracle", "sqlplus", "-S", "-L", "/nolog"], inp=script, timeout=60)
    lineas = [ln for ln in out.splitlines() if ln.strip() and not ln.startswith("Connected")]
    if c != 0 or any(ln.startswith(("ORA-", "SP2-")) for ln in lineas):
        return {"error": "\n".join(lineas)[-500:]}
    if not lineas:
        return []
    cab = lineas[0].split(",")
    return [dict(zip(cab, ln.split(","))) for ln in lineas[1:]]


# ------------------------------------------------------------------ fallos controlados
def detener(servicio):
    return run(["docker", "compose", "stop", servicio], timeout=120)


def iniciar(servicio, esperar_healthy=True, limite=240):
    run(["docker", "compose", "start", servicio], timeout=120)
    if not esperar_healthy:
        return True
    t0 = time.time()
    while time.time() - t0 < limite:
        _, out = run(["docker", "compose", "ps", "--format", "{{.Service}} {{.Health}}", servicio])
        if "healthy" in out and "unhealthy" not in out:
            return True
        time.sleep(3)
    return False


# ------------------------------------------------------------------ JWT de prueba (sesión expirada)
def jwt_expirado(sub="1", rol="CLIENTE"):
    """Token firmado correctamente con JWT_SECRET pero vencido hace 1 hora: prueba de sesión expirada."""
    key = secreto("JWT_SECRET").encode()
    b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()
    now = int(time.time())
    h = b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    p = b64(json.dumps({"sub": sub, "role": rol, "iss": "craftbeer", "aud": "craftbeer-api", "iat": now - 5400,
                        "nbf": now - 5400, "exp": now - 3600}, separators=(",", ":")).encode())
    return f"{h}.{p}.{b64(hmac.new(key, f'{h}.{p}'.encode(), hashlib.sha256).digest())}"


def webhook_firmado(order_id, tx, amount, status="APPROVED", firma_valida=True):
    body = json.dumps({"orderId": order_id, "txId": tx, "amount": amount, "status": status}, separators=(",", ":"))
    sig = hmac.new(secreto("WEBHOOK_SECRET").encode(), body.encode(), hashlib.sha256).hexdigest()
    return body, (sig if firma_valida else "0" * 64)


# ------------------------------------------------------------------ Vault
def vault_leer(servicio, secreto_nombre):
    """Lee un secreto de Vault con el token de UN servicio. Devuelve (código, resumen sin el valor)."""
    tok = secreto(f"VAULT_TOKEN_{servicio.upper()}")
    c, out = run(["docker", "compose", "exec", "-T", "-e", "VAULT_ADDR=http://127.0.0.1:8200", "-e", f"VAULT_TOKEN={tok}",
                  "vault", "vault", "kv", "get", "-mount=secret", "-field=value", f"craftbeer/{secreto_nombre}"], timeout=60)
    if c == 0:
        return 0, f"OK: Vault entregó el secreto ({len(out.strip())} caracteres; valor no registrado)"
    msg = " ".join(ln.strip() for ln in out.splitlines() if ln.strip())
    return c, msg.replace(tok, "<token depurado>")[:400]
