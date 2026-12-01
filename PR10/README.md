# PR 10 — Mensajería con STOMP (RabbitMQ)

Los pedidos de Craft & Beer ahora también viajan como **mensajes** por una cola.
El productor publica y el consumidor procesa **sin conocerse entre sí**: si el consumidor está caído, los pedidos esperan en la cola hasta que vuelva.

```
productor.py ──SEND──▶ RabbitMQ :61613 ── /queue/pedidos ──▶ consumidor.py
                                  │                               │ (mensaje malo)
                                  └── /queue/pedidos.invalidos ◀──┘
```

## Correr

```bash
docker compose up -d                 # levanta RabbitMQ con el plugin STOMP
pip install -r requirements.txt

python consumidor.py                 # terminal 1: queda escuchando
python productor.py --formato json   # terminal 2: envía un pedido
```

Panel de RabbitMQ en http://localhost:15672 (`craftbeer` / `craftbeer123`) para ver las colas y los mensajes.

## Ejemplos del productor

```bash
python productor.py --formato texto --mensaje "Hola desde Craft & Beer"
python productor.py --formato fijo  --id 1001 --cliente "Israel Arriagada" --cerveza "IPA Austral" --cantidad 6 --precio 2990
python productor.py --formato json  --id 1002 --cliente "Ana Pérez" --cerveza "Stout Patagonia" --cantidad 4 --precio 3490
python productor.py --formato xml   --id 1003 --cliente "Juan Soto" --cerveza "Golden Ale" --cantidad 12 --precio 2490
```

El total lo calcula el productor (`cantidad × precio`).

## Los 4 formatos

| Formato | content-type | Ejemplo del cuerpo |
|---|---|---|
| `texto` | `text/plain` | `Hola desde Craft & Beer` |
| `fijo` | `text/plain` | `001001Israel Arriagada    IPA Austral         0060000017940` |
| `json` | `application/json` | `{"id": 1002, "cliente": "Ana Pérez", ...}` |
| `xml` | `application/xml` | `<pedido><id>1003</id>...</pedido>` |

Cada mensaje lleva la cabecera `x-formato`. Si no viene, el consumidor se guía por el `content-type`.

### Contrato de ancho fijo (59 caracteres, solo ASCII)

| Campo | Largo | Relleno |
|---|---|---|
| ID | 6 | ceros a la izquierda |
| CLIENTE | 20 | espacios a la derecha |
| CERVEZA | 20 | espacios a la derecha |
| CANTIDAD | 3 | ceros a la izquierda |
| TOTAL | 10 | ceros a la izquierda (pesos) |

## Detalles importantes

- **`formatos.py`** es el contrato compartido: el productor lo usa para armar y el consumidor para leer, así nunca se desalinean.
- Los mensajes van con `persistent: true`, así que sobreviven a un reinicio del broker.
- El consumidor usa **`ack: client-individual`** y **`prefetch-count: 1`**: toma un mensaje a la vez y solo lo saca de la cola cuando lo procesó bien.
- Un mensaje inválido (largo incorrecto, campos faltantes, XML con otra raíz, cantidad fuera de 1–48…) no se pierde ni bloquea la cola: se copia a **`/queue/pedidos.invalidos`** con la cabecera `x-motivo` y se confirma.
- Usuario y clave se pueden cambiar con `STOMP_USUARIO` / `STOMP_CLAVE` (también `STOMP_HOST` y `STOMP_PORT`), sin tocar el código.
