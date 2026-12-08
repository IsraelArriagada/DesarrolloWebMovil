#!/usr/bin/env python3
"""Pasarela de pago de PRUEBA (sandbox) que reemplaza a Servipag/Webpay en el entorno local.

Cumple el mismo contrato que un proveedor real:
  1. El navegador llega a GET /checkout?id=<checkoutId> (URL entregada por PaymentsService).
  2. El usuario aprueba o rechaza.
  3. La pasarela envía al backend un webhook firmado con HMAC-SHA256 (cabecera X-Signature)
     y redirige al navegador de vuelta a la tienda.
El navegador NUNCA conoce WEBHOOK_SECRET ni puede marcar un pedido como pagado: solo este
servicio (el "proveedor") firma la notificación, y PaymentsService verifica firma, monto e idempotencia.

Solo biblioteca estándar. Secretos por Docker secrets (/run/secrets/WEBHOOK_SECRET).
"""
import hashlib
import hmac
import html
import json
import logging
import os
import re
import secrets
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

logging.basicConfig(level=logging.INFO, format="%(asctime)s pasarela %(levelname)s %(message)s")
log = logging.getLogger()

WEBHOOK_URL = os.environ.get("WEBHOOK_URL", "http://gateway:8080/api/v1/payments/webhook")
RETURN_URL = os.environ.get("RETURN_URL", "http://localhost:8080/cuenta.html")
PORT = int(os.environ.get("PORT", "5100"))
# Chrome aplica form-action también a la redirección posterior al POST: se permite el origen de retorno.
_r = urllib.parse.urlparse(RETURN_URL)
RETURN_ORIGIN = f"{_r.scheme}://{_r.netloc}"
CHECKOUT_RE = re.compile(r"^fake-checkout-(\d{1,12})-(\d{1,10})$")
# checkoutId -> txId. Un doble clic o un reintento reutiliza la misma transacción (prueba de idempotencia).
TX_BY_CHECKOUT: dict[str, str] = {}


def secret() -> str:
    path = os.path.join(os.environ.get("SECRETS_DIR", "/run/secrets"), "WEBHOOK_SECRET")
    if os.path.exists(path):
        with open(path, encoding="ascii") as f:
            return f.read().strip()
    v = os.environ.get("WEBHOOK_SECRET", "")
    if not v:
        raise RuntimeError("WEBHOOK_SECRET no configurado")
    return v


def send_webhook(order_id: int, tx: str, amount: int, status: str) -> tuple[int, dict]:
    body = json.dumps({"orderId": order_id, "txId": tx, "amount": amount, "status": status},
                      separators=(",", ":")).encode()
    sig = hmac.new(secret().encode(), body, hashlib.sha256).hexdigest()
    # Evaluación 3: el webhook lleva su propio cid ("pasarela-<pedido>-<tx>") para seguirlo en los logs.
    cid = f"pasarela-{order_id}-{tx[-8:]}"
    req = urllib.request.Request(WEBHOOK_URL, data=body, method="POST",
                                 headers={"Content-Type": "application/json", "X-Signature": sig, "X-Correlation-Id": cid})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}
    except OSError as e:
        log.warning("webhook no entregado: %s", e)
        return 503, {"error": "backend no disponible"}


PAGE = """<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Pasarela de prueba</title>
<style>body{{font-family:system-ui,sans-serif;background:#f4f4f7;display:grid;place-items:center;min-height:100vh;margin:0}}
.c{{background:#fff;border-radius:16px;box-shadow:0 8px 30px #0002;padding:32px;max-width:380px;width:90%}}
h1{{font-size:20px;margin:0 0 4px}}.m{{font-size:32px;font-weight:800;margin:16px 0}}
.b{{display:block;width:100%;padding:12px;border:0;border-radius:999px;font-weight:700;font-size:15px;margin-top:10px;cursor:pointer}}
.ok{{background:#1FAE93;color:#fff}}.no{{background:#eee}}.t{{color:#777;font-size:13px}}
.w{{background:#FFF3CD;border-radius:8px;padding:8px;font-size:12px;color:#7a5b00}}</style></head>
<body><div class="c"><p class="w">ENTORNO DE PRUEBA &mdash; no se realiza ningún cargo real.</p>
<h1>Pago Craft &amp; Beer</h1><p class="t">Pedido #{oid}</p><div class="m">${monto}</div>
<form method="post" action="/checkout/confirm">
<input type="hidden" name="id" value="{cid}">
<button class="b ok" name="decision" value="APPROVED">Aprobar pago</button>
<button class="b no" name="decision" value="REJECTED">Rechazar</button></form></div></body></html>"""


class H(BaseHTTPRequestHandler):
    server_version = "PasarelaPrueba/1.0"

    def log_message(self, fmt, *args):  # sin datos sensibles en logs
        log.info("%s %s", self.command, self.path.split("?")[0])

    def _send(self, code: int, body: str, ctype="text/html; charset=utf-8", headers=None):
        b = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", f"default-src 'none'; style-src 'unsafe-inline'; form-action 'self' {RETURN_ORIGIN}")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def _redirect(self, url: str):
        self.send_response(303)
        self.send_header("Location", url)
        self.end_headers()

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == "/health":
            return self._send(200, "Healthy", "text/plain")
        if u.path != "/checkout":
            return self._send(404, "No encontrado", "text/plain")
        cid = urllib.parse.parse_qs(u.query).get("id", [""])[0]
        m = CHECKOUT_RE.match(cid)
        if not m:
            return self._send(400, "Checkout inválido", "text/plain")
        monto = f"{int(m.group(2)):,}".replace(",", ".")
        self._send(200, PAGE.format(oid=html.escape(m.group(1)), monto=monto, cid=html.escape(cid)))

    def do_POST(self):
        if self.path != "/checkout/confirm":
            return self._send(404, "No encontrado", "text/plain")
        n = min(int(self.headers.get("Content-Length", "0") or 0), 2048)
        form = urllib.parse.parse_qs(self.rfile.read(n).decode())
        cid = form.get("id", [""])[0]
        decision = form.get("decision", [""])[0]
        m = CHECKOUT_RE.match(cid)
        if not m or decision not in ("APPROVED", "REJECTED"):
            return self._send(400, "Solicitud inválida", "text/plain")
        oid, amount = int(m.group(1)), int(m.group(2))
        tx = TX_BY_CHECKOUT.setdefault(cid, "TX-" + secrets.token_hex(8).upper())
        status, resp = send_webhook(oid, tx, amount, decision)
        log.info("webhook pedido=%s decision=%s cid=pasarela-%s-%s -> %s", oid, decision, oid, tx[-8:], status)
        if decision == "REJECTED":
            result = "rechazado"
        elif status == 200 and (resp.get("confirmado") or resp.get("duplicado")):
            result = "ok"
        else:
            result = "error"
        q = urllib.parse.urlencode({"pedido": oid, "pago": result})
        self._redirect(f"{RETURN_URL}?{q}")


if __name__ == "__main__":
    log.info("Pasarela de prueba en :%s -> webhook %s", PORT, WEBHOOK_URL)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
