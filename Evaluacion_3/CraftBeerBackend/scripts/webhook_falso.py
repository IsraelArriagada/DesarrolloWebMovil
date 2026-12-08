#!/usr/bin/env python3
"""Para la demostración: alguien intenta marcar un pedido como pagado enviando un webhook FALSO
(firma inventada) a la ruta pública de la pasarela. Debe responder 401 y no registrar ningún pago.
    python scripts/webhook_falso.py 1        (1 = número del pedido)"""
import json
import sys
import urllib.error
import urllib.request

pedido = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 1
body = json.dumps({"orderId": pedido, "txId": "TX-FALSO", "amount": 1, "status": "APPROVED"}).encode()
req = urllib.request.Request("http://localhost:8080/api/v1/payments/webhook", data=body, method="POST",
                             headers={"Content-Type": "application/json", "X-Signature": "0" * 64,
                                      "X-Correlation-Id": "demo-webhook-falso"})
print(f"Enviando webhook FALSO: pedido {pedido} pagado por $1, con una firma inventada...")
try:
    with urllib.request.urlopen(req, timeout=10) as r:
        print("Respuesta:", r.status, r.read().decode())
except urllib.error.HTTPError as e:
    print("Respuesta:", e.code, e.read().decode())
print('Para ver qué hizo el backend:  python scripts\\ver_cadena.py demo-webhook-falso')
