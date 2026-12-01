"""
Productor STOMP — Craft & Beer (PR 10)
Publica pedidos en la cola /queue/pedidos de RabbitMQ.

Ejemplos:
  python productor.py --formato texto --mensaje "Hola desde Craft & Beer"
  python productor.py --formato fijo  --id 1001 --cliente "Israel Arriagada" --cerveza "IPA Austral" --cantidad 6 --precio 2990
  python productor.py --formato json  --id 1002 --cliente "Ana Pérez" --cerveza "Stout Patagonia" --cantidad 4 --precio 3490
  python productor.py --formato xml   --id 1003 --cliente "Juan Soto" --cerveza "Golden Ale" --cantidad 12 --precio 2490
"""
import argparse
import os

import stomp

from formatos import FORMATOS, construir

DESTINO = "/queue/pedidos"


def main():
    parser = argparse.ArgumentParser(description="Productor STOMP de pedidos Craft & Beer")
    parser.add_argument("--formato", choices=FORMATOS, required=True)
    parser.add_argument("--mensaje", default="Hola desde el productor de Craft & Beer")
    parser.add_argument("--id", type=int, default=1001)
    parser.add_argument("--cliente", default="Israel Arriagada")
    parser.add_argument("--cerveza", default="IPA Austral")
    parser.add_argument("--cantidad", type=int, default=6)
    parser.add_argument("--precio", type=int, default=2990, help="precio unitario en pesos")
    parser.add_argument("--host", default=os.getenv("STOMP_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("STOMP_PORT", "61613")))
    parser.add_argument("--usuario", default=os.getenv("STOMP_USUARIO", "craftbeer"))
    parser.add_argument("--clave", default=os.getenv("STOMP_CLAVE", "craftbeer123"))
    args = parser.parse_args()

    pedido = {
        "id": args.id,
        "cliente": args.cliente,
        "cerveza": args.cerveza,
        "cantidad": args.cantidad,
        "total": args.cantidad * args.precio,
    }
    try:
        cuerpo, mime = construir(args.formato, pedido, args.mensaje)
    except ValueError as exc:
        parser.error(str(exc))

    conexion = stomp.Connection12([(args.host, args.port)], vhost="/")
    try:
        conexion.connect(args.usuario, args.clave, wait=True)
        conexion.send(
            destination=DESTINO,
            body=cuerpo,
            headers={
                "content-type": mime,
                "x-formato": args.formato,
                "persistent": "true",  # sobrevive a un reinicio del broker
            },
        )
        print(f"Mensaje enviado a {DESTINO} (formato={args.formato}):\n{cuerpo}")
    except stomp.exception.ConnectFailedException:
        raise SystemExit(f"No me pude conectar a {args.host}:{args.port}. ¿Está corriendo RabbitMQ? (docker compose up -d)")
    finally:
        if conexion.is_connected():
            conexion.disconnect()


if __name__ == "__main__":
    main()
