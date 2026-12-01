"""
Consumidor STOMP — Craft & Beer (PR 10)
Escucha /queue/pedidos, entiende los 4 formatos y confirma cada mensaje.

  - Mensaje válido   → se muestra y se hace ACK (sale de la cola).
  - Mensaje inválido → se copia a /queue/pedidos.invalidos con el motivo
                       y se hace ACK, para que no bloquee la cola.

  python consumidor.py
"""
import argparse
import json
import os
import time

import stomp

from formatos import interpretar

DESTINO = "/queue/pedidos"
DESTINO_INVALIDOS = "/queue/pedidos.invalidos"


def pesos(valor: int) -> str:
    return "$" + f"{valor:,}".replace(",", ".")


class Escuchador(stomp.ConnectionListener):
    def __init__(self, conexion):
        self.conexion = conexion
        self.procesados = 0
        self.rechazados = 0

    def on_error(self, frame):
        print(f"ERROR del broker: {frame.body}")

    def on_disconnected(self):
        print("Conexión STOMP cerrada")

    def on_message(self, frame):
        ack_id = frame.headers["ack"]
        try:
            formato, contenido = interpretar(frame.body, frame.headers)
        except Exception as exc:  # cualquier mensaje mal formado
            self.rechazar(frame, exc, ack_id)
            return

        print(f"\n[RECIBIDO] formato={formato}")
        if isinstance(contenido, str):
            print(contenido)
        else:
            print(json.dumps(contenido, ensure_ascii=False, indent=2))
            print(f"→ Pedido #{contenido['id']}: {contenido['cantidad']} x {contenido['cerveza']} "
                  f"para {contenido['cliente']} — total {pesos(contenido['total'])}")
        self.conexion.ack(id=ack_id)
        self.procesados += 1

    def rechazar(self, frame, exc, ack_id):
        print(f"\n[MENSAJE NO VÁLIDO] {exc} → enviado a {DESTINO_INVALIDOS}")
        self.conexion.send(
            destination=DESTINO_INVALIDOS,
            body=frame.body,
            headers={
                "content-type": frame.headers.get("content-type", "text/plain"),
                "x-formato": frame.headers.get("x-formato", ""),
                "x-motivo": str(exc)[:200],
                "persistent": "true",
            },
        )
        self.conexion.ack(id=ack_id)
        self.rechazados += 1


def main():
    parser = argparse.ArgumentParser(description="Consumidor STOMP de pedidos Craft & Beer")
    parser.add_argument("--host", default=os.getenv("STOMP_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("STOMP_PORT", "61613")))
    parser.add_argument("--usuario", default=os.getenv("STOMP_USUARIO", "craftbeer"))
    parser.add_argument("--clave", default=os.getenv("STOMP_CLAVE", "craftbeer123"))
    args = parser.parse_args()

    conexion = stomp.Connection12([(args.host, args.port)], vhost="/")
    escuchador = Escuchador(conexion)
    conexion.set_listener("pedidos", escuchador)
    try:
        conexion.connect(args.usuario, args.clave, wait=True)
        conexion.subscribe(
            destination=DESTINO,
            id="lector-pedidos",
            ack="client-individual",          # confirmo mensaje por mensaje
            headers={"prefetch-count": "1"},  # de a uno a la vez
        )
        print(f"Escuchando {DESTINO}. Presiona Ctrl+C para salir.")
        while conexion.is_connected():
            time.sleep(0.5)
    except stomp.exception.ConnectFailedException:
        raise SystemExit(f"No me pude conectar a {args.host}:{args.port}. ¿Está corriendo RabbitMQ? (docker compose up -d)")
    except KeyboardInterrupt:
        print(f"\nDeteniendo consumidor... procesados={escuchador.procesados} rechazados={escuchador.rechazados}")
    finally:
        if conexion.is_connected():
            conexion.disconnect()


if __name__ == "__main__":
    main()
