# Arquitectura — CraftBeerBackend (versión mejorada)

Los diagramas están en Mermaid: GitHub los muestra como imagen al abrir este archivo.

## 1. Componentes y límites de microservicios

```mermaid
flowchart LR
    U[Cliente web / móvil] -->|HTTPS + JWT| GW
    PSP[Pasarela de pago] -->|webhook firmado HMAC| GW

    subgraph Red interna Docker
      GW[API Gateway<br/>Ocelot · JWT · rate limit<br/>elimina X-User-*/X-Service-Key]
      GQL[GraphQL Gateway<br/>HotChocolate · DataLoader]
      CLI[Clients + Auth]
      INV[Inventory]
      ORD[Orders]
      PAY[Payments<br/>+ worker Outbox]
      DEL[Delivery]
      NOT[Notifications<br/>+ worker de correo]
      subgraph Oracle 21c XE · un esquema por servicio
        DCLI[(CLIENTS)]
        DINV[(INVENTORY)]
        DORD[(ORDERS)]
        DPAY[(PAYMENTS)]
        DDEL[(DELIVERY)]
        DNOT[(NOTIFICATIONS)]
      end
    end

    GW -->|X-Gateway-Token| CLI & INV & ORD & PAY & DEL & GQL
    GQL -->|clave graphql| ORD & INV
    ORD -->|clave orders| CLI & INV
    PAY -->|clave payments| ORD & INV & CLI & DEL & NOT
    DEL -->|clave delivery| ORD
    CLI --- DCLI
    INV --- DINV
    ORD --- DORD
    PAY --- DPAY
    DEL --- DDEL
    NOT --- DNOT
```

Cada flecha interna lleva la **clave del servicio que llama**. El servicio que recibe sabe quién lo llama y cada endpoint interno decide si ese servicio tiene permiso (ver §4).

## 2. Flujo de compra y pago con outbox

```mermaid
sequenceDiagram
    autonumber
    actor C as Cliente
    participant GW as Gateway
    participant O as Orders
    participant I as Inventory
    participant P as Payments
    participant DB as Oracle (PAYMENTS)
    participant D as Delivery / Notifications

    C->>GW: POST /orders (Idempotency-Key)
    GW->>O: + identidad del usuario
    O->>I: reservar stock (clave orders)
    I-->>O: ítems con precio oficial
    O->>O: TRANSACCIÓN: pedido + detalle + clave idempotencia
    O-->>C: 201 PENDIENTE_PAGO (total calculado en servidor)
    Note over C,O: Reintento con la misma clave → 200 con el mismo pedido

    C->>GW: POST /payments
    GW->>P: inicia pago (monto = total del pedido)
    Note right of P: la pasarela cobra
    P->>P: webhook: verifica firma HMAC y monto
    P->>DB: TRANSACCIÓN: PAGO + VENTA + BOLETA + 4 eventos OUTBOX
    P->>O: PEDIDO_PAGADO
    P->>I: RESERVA_CONFIRMAR
    P-xD: DESPACHO_CREAR / BOLETA_NOTIFICAR (servicio caído)
    Note over P,D: el evento queda PENDIENTE; el worker reintenta 5 s, 10 s, 20 s… (máx. 5 min)
    P->>D: reintento exitoso → ENVIADO
```

## 3. Estados del pedido y quién puede cambiarlos

```mermaid
stateDiagram-v2
    [*] --> PENDIENTE_PAGO: Orders (cliente)
    PENDIENTE_PAGO --> PAGADO: solo Payments
    PENDIENTE_PAGO --> ANULADO: cliente/staff o job de expiración (15 min)
    PAGADO --> EN_PREPARACION: solo Delivery
    PAGADO --> EN_DESPACHO: solo Delivery
    EN_PREPARACION --> EN_DESPACHO: solo Delivery
    EN_DESPACHO --> ENTREGADO: solo Delivery (con edad verificada)
    PAGADO --> ANULADO: solo staff (antes también el cliente)
    EN_PREPARACION --> ANULADO: solo staff
```

## 4. Identidades técnicas: quién puede llamar a qué

| Endpoint interno | Antes | Ahora |
|---|---|---|
| `PATCH /orders/{id}/status` → PAGADO | cualquier servicio con clave (incluido GraphQL) | solo **payments** |
| `PATCH /orders/{id}/status` → EN_DESPACHO / ENTREGADO | cualquier servicio | solo **delivery** |
| `GET /orders/{id}` sin usuario | cualquier servicio | solo **payments**, **delivery** |
| `POST/DELETE /stock/reservations` | orders, payments, graphql | solo **orders** |
| `POST /stock/reservations/{ref}/confirm` | orders, payments, graphql | solo **payments** |
| `GET /clients/{id}/eligibility` (correo, teléfono) | orders, payments, delivery | **orders**, **payments** |
| `POST /dispatch-orders` | payments | **payments** |
| `POST /notifications` | orders, payments, delivery | solo **payments** |

Las claves se comparan en tiempo constante (`CryptographicOperations.FixedTimeEquals`). La prueba es `scripts/prueba_identidades.py`.

## 5. Secretos por contenedor (mínimo privilegio)

| Contenedor | Secretos que recibe |
|---|---|
| gateway | `JWT_SECRET`, `GATEWAY_INTERNAL_TOKEN` |
| graphql | `GATEWAY_INTERNAL_TOKEN`, `SVC_GRAPHQL_KEY` |
| clients | su clave de BD, `JWT_SECRET`, `SEED_ADMIN_PWD`, claves de orders y payments |
| inventory | su clave de BD, claves de orders, payments y graphql |
| orders | su clave de BD, su propia clave y las de payments, delivery y graphql |
| payments | su clave de BD, su propia clave, `WEBHOOK_SECRET` |
| delivery | su clave de BD, su propia clave, clave de payments |
| notifications | su clave de BD, clave de payments |

Antes, los 9 contenedores recibían el `.env` completo. Por ejemplo, Notifications conocía el `JWT_SECRET` y podía fabricar tokens de administrador. La prueba es `scripts/verificar_secretos.py`.
