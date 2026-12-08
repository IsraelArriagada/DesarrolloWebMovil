#!/usr/bin/env python3
"""Auth Service de Craft & Beer (Evaluación 3).

Responsabilidades (separadas del resto de los servicios):
  * AUTENTICACIÓN: emite el JWT (POST /auth/login) después de pedir a clients que verifique las
    credenciales (clients es el dueño de USUARIO, BCrypt y el bloqueo por intentos).
  * VALIDACIÓN Y AUTORIZACIÓN: el API Gateway le consulta en CADA petición protegida, ANTES de enrutar
    (POST /auth/authorize): firma HS256, emisor, audiencia, expiración y la política de roles de la ruta.
  * Secretos: JWT_SECRET, GATEWAY_INTERNAL_TOKEN y SVC_AUTH_KEY se piden a Vault con el token propio
    del servicio (política "auth"). Los logs dicen qué se pidió, nunca el valor.

Solo acepta llamadas del API Gateway (cabecera X-Gateway-Token comparada en tiempo constante).
Solo biblioteca estándar de Python: sin dependencias que instalar.
"""
import base64
import hashlib
import hmac
import json
import logging
import os
import re
import sys
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

logging.basicConfig(level=logging.INFO, stream=sys.stdout,
                    format="%(asctime)s.%(msecs)03d %(levelname)s: %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("auth")

SERVICE = "auth"
VAULT_ADDR = os.environ.get("VAULT_ADDR", "")
SECRETS_DIR = os.environ.get("SECRETS_DIR", "/run/secrets")
CLIENTS_URL = os.environ.get("CLIENTS_URL", "http://clients:8080")
ISSUER, AUDIENCE, TTL_MIN, SKEW_S = "craftbeer", "craftbeer-api", 30, 10


# ----------------------------------------------------------------- secretos (Vault)
def _file(name):
    p = os.path.join(SECRETS_DIR, name)
    return open(p, encoding="utf-8").read().strip() if os.path.exists(p) else None


def secreto(name):
    token = _file("VAULT_TOKEN")
    if VAULT_ADDR and token:
        path = f"secret/data/craftbeer/{name}"
        for intento in range(1, 11):
            req = urllib.request.Request(f"{VAULT_ADDR.rstrip('/')}/v1/{path}", headers={"X-Vault-Token": token})
            try:
                with urllib.request.urlopen(req, timeout=5) as r:
                    d = json.load(r)["data"]
                    v = d["data"]["value"].strip()
                    log.info("SecretManager[auth] Vault OK: GET %s (versión %s, %d caracteres; el valor no se registra)",
                             path, d["metadata"]["version"], len(v))
                    return v
            except urllib.error.HTTPError as e:
                if e.code == 403:
                    log.error("SecretManager[auth] Vault DENEGÓ %s (403): no está en la política de 'auth'", path)
                    raise SystemExit(1)
                log.warning("SecretManager[auth] Vault respondió %s; reintento %d/10", e.code, intento)
            except OSError as e:
                log.warning("SecretManager[auth] Vault no disponible (%s); reintento %d/10", type(e).__name__, intento)
            time.sleep(2)
    v = _file(name) or os.environ.get(name)
    if not v:
        raise SystemExit(f"Falta el secreto {name}")
    log.warning("SecretManager[auth] %s leído SIN Vault (archivo/variable local)", name)
    return v


JWT_SECRET = secreto("JWT_SECRET").encode()
GATEWAY_TOKEN = secreto("GATEWAY_INTERNAL_TOKEN")
MY_KEY = secreto("SVC_AUTH_KEY")


# ----------------------------------------------------------------- JWT HS256
def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def emitir(sub, rol):
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {"sub": str(sub), "role": rol, "iss": ISSUER, "aud": AUDIENCE, "iat": now, "nbf": now, "exp": now + TTL_MIN * 60}
    h = _b64(json.dumps(header, separators=(",", ":")).encode())
    p = _b64(json.dumps(payload, separators=(",", ":")).encode())
    sig = _b64(hmac.new(JWT_SECRET, f"{h}.{p}".encode(), hashlib.sha256).digest())
    return f"{h}.{p}.{sig}", payload["exp"]


def validar(token):
    """Devuelve (claims, None) o (None, motivo)."""
    try:
        h, p, s = token.split(".")
        header = json.loads(_unb64(h))
        if header.get("alg") != "HS256":
            return None, "algoritmo no permitido"
        esperado = _b64(hmac.new(JWT_SECRET, f"{h}.{p}".encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(esperado, s):
            return None, "firma inválida"
        c = json.loads(_unb64(p))
    except Exception:
        return None, "token mal formado"
    now = time.time()
    if c.get("iss") != ISSUER or c.get("aud") != AUDIENCE:
        return None, "emisor o audiencia incorrectos"
    if now > c.get("exp", 0) + SKEW_S:
        return None, "token expirado"
    if now + SKEW_S < c.get("nbf", 0):
        return None, "token aún no válido"
    if not c.get("sub") or not c.get("role"):
        return None, "faltan claims"
    return c, None


# ----------------------------------------------------------------- política de autorización
# (método, ruta pública del Gateway, roles permitidos). None = cualquier usuario autenticado; los servicios
# además validan PROPIEDAD del recurso (un cliente solo ve lo suyo).
POLITICA = [
    ("POST",  r"^/api/v1/products$",                     {"ADMIN"}),
    ("PUT",   r"^/api/v1/products/\d+$",                 {"ADMIN"}),
    ("PATCH", r"^/api/v1/products/\d+/availability$",    {"ADMIN"}),
    ("GET",   r"^/api/v1/admin/outbox$",                 {"ADMIN"}),
    ("GET",   r"^/api/v1/reports/sales$",                {"ADMIN", "DUENO"}),
    ("POST",  r"^/api/v1/receipts/\d+/resend$",          {"ADMIN", "CAJERO"}),
    ("GET",   r"^/api/v1/dispatch-orders$",              {"ADMIN", "DESPACHO"}),
    ("PATCH", r"^/api/v1/dispatch-orders/\d+/status$",   {"ADMIN", "DESPACHO"}),
    ("POST",  r"^/api/v1/orders$",                       {"CLIENTE"}),
    ("GET",   r"^/api/v1/orders/me$",                    {"CLIENTE"}),
    ("POST",  r"^/api/v1/payments$",                     {"CLIENTE"}),
    ("GET",   r"^/api/v1/clients/me$",                   {"CLIENTE"}),
]


def autorizar(method, path, rol):
    for m, rx, roles in POLITICA:
        if m == method.upper() and re.match(rx, path):
            return (rol in roles), f"{m} {rx} requiere {'/'.join(sorted(roles))}"
    return True, "ruta protegida: cualquier usuario autenticado (el servicio valida propiedad)"


def mask(correo):
    i = correo.find("@")
    return "***" if i <= 1 else correo[0] + "***" + correo[i:]


# ----------------------------------------------------------------- HTTP
class H(BaseHTTPRequestHandler):
    server_version = "auth"
    sys_version = ""
    # INC-02: HTTP/1.1 con keep-alive. Con HTTP/1.0 el servidor cerraba cada conexión y el pool de HttpClient del
    # Gateway a veces reutilizaba una ya cerrada: la validación fallaba al instante y el usuario recibía un 401.
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):  # el log de acceso lo hacemos nosotros, con cid
        pass

    def _json(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        if getattr(self, "cid", None):
            self.send_header("X-Correlation-Id", self.cid)
        self.end_headers()
        self.wfile.write(b)

    def _body(self):
        try:
            if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
                # INC-01: aceptar también cuerpos "chunked" (antes se leían como vacíos)
                data = b""
                while True:
                    size = int(self.rfile.readline().strip().split(b";")[0], 16)
                    if size == 0:
                        self.rfile.readline()
                        break
                    data += self.rfile.read(size)
                    self.rfile.readline()
                    if len(data) > 16384:
                        return None
            else:
                n = int(self.headers.get("Content-Length") or 0)
                if n > 16384:
                    return None
                data = self.rfile.read(n)
            return json.loads(data or b"{}")
        except ValueError:
            return None

    def _desde_gateway(self):
        tok = self.headers.get("X-Gateway-Token") or ""
        ok = hmac.compare_digest(tok.encode(), GATEWAY_TOKEN.encode())
        if not ok:
            log.warning("cid=%s SECRETOS: RECHAZADO %s %s: X-Gateway-Token %s -> 403", self.cid, self.command, self.path,
                        "ausente" if not tok else "no coincide con GATEWAY_INTERNAL_TOKEN (Vault)")
        return ok

    def do_GET(self):
        self.cid = None
        if self.path == "/health":
            return self._json(200, {"status": "Healthy"})
        self._json(404, {"error": "No encontrado"})

    def do_POST(self):
        self.cid = (self.headers.get("X-Correlation-Id") or "")[:64] or "-"
        if self.path not in ("/auth/login", "/auth/authorize"):
            return self._json(404, {"error": "No encontrado"})
        if not self._desde_gateway():
            return self._json(403, {"error": "Acceso directo no permitido"})
        b = self._body()
        if b is None:
            return self._json(400, {"error": "JSON inválido"})
        if self.path == "/auth/login":
            return self.login(b)
        return self.authorize(b)

    # --- autenticación
    def login(self, b):
        correo = str(b.get("correo") or "").strip()
        log.info("cid=%s AUTENTICACIÓN: login de %s -> pido a clients que verifique las credenciales (BCrypt)", self.cid, mask(correo))
        req = urllib.request.Request(f"{CLIENTS_URL}/internal/credentials/verify",
                                     data=json.dumps({"correo": correo, "password": b.get("password") or ""}).encode(),
                                     headers={"Content-Type": "application/json", "X-Service-Key": MY_KEY,
                                              "X-Correlation-Id": self.cid}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=8) as r:
                d = json.load(r)
        except urllib.error.HTTPError as e:
            motivo = {401: "credenciales inválidas", 423: "cuenta bloqueada"}.get(e.code, f"HTTP {e.code}")
            log.warning("cid=%s AUTENTICACIÓN FALLIDA para %s: %s -> sin token", self.cid, mask(correo), motivo)
            try:
                return self._json(e.code if e.code in (401, 423) else 502, json.load(e))
            except ValueError:
                return self._json(502, {"error": "Error de autenticación"})
        except OSError:
            log.error("cid=%s clients no disponible: no se puede autenticar -> 503", self.cid)
            return self._json(503, {"error": "Servicio de autenticación no disponible"})
        token, exp = emitir(d["sub"], d["rol"])
        log.info("cid=%s AUTENTICACIÓN OK: JWT HS256 emitido sub=%s rol=%s exp=%s (firmado con JWT_SECRET)",
                 self.cid, d["sub"], d["rol"], time.strftime("%H:%M:%S", time.localtime(exp)))
        self._json(200, {"token": token, "rol": d["rol"], "expiraEnMin": TTL_MIN})

    # --- validación + autorización (consultada por el Gateway antes de enrutar)
    def authorize(self, b):
        method, path = str(b.get("method") or ""), str(b.get("path") or "")
        claims, motivo = validar(str(b.get("token") or ""))
        if not claims:
            log.warning("cid=%s VALIDACIÓN: %s %s -> NO AUTENTICADO (%s) -> 401", self.cid, method, path, motivo)
            return self._json(401, {"authenticated": False, "reason": motivo})
        ok, regla = autorizar(method, path, claims["role"])
        log.info("cid=%s VALIDACIÓN: token válido (firma, emisor, audiencia, expiración) sub=%s rol=%s | AUTORIZACIÓN %s %s -> %s (%s)",
                 self.cid, claims["sub"], claims["role"], method, path, "PERMITIDO" if ok else "DENEGADO", regla)
        self._json(200, {"authenticated": True, "authorized": ok, "sub": claims["sub"], "role": claims["role"],
                         "exp": claims["exp"], "rule": regla})


if __name__ == "__main__":
    log.info("Auth Service escuchando en :8080 (emite y valida JWT; política de %d reglas)", len(POLITICA))
    ThreadingHTTPServer(("0.0.0.0", 8080), H).serve_forever()
