# Recorrido de las solicitudes (diagrama actualizado, Unidad 3)

## Componentes y fronteras

```mermaid
flowchart LR
  subgraph Host["Equipo del usuario"]
    B["Navegador<br/>frontend responsivo"]
  end
  subgraph edge["red edge"]
    W["web (nginx :8080)<br/>frontend + proxy /api/v1"]
    P["pasarela de prueba :5100<br/>(doble del proveedor)"]
    G["API Gateway (Ocelot)"]
  end
  subgraph backend["red backend (internal: sin Internet ni puertos)"]
    A["Auth Service<br/>emite y valida JWT, política de roles"]
    V["Vault<br/>KV v2 + políticas + auditoría"]
    GQ["GraphQL Gateway"]
    CL["clients"]
    INV["inventory"]
    ORD["orders"]
    PAY["payments<br/>(+ outbox)"]
    DEL["delivery"]
    NOT["notifications"]
    DB[("Oracle 21c<br/>1 esquema por servicio")]
  end
  B -- "HTTPS* /api/v1 + X-Correlation-Id" --> W --> G
  B -- "redirección checkout" --> P
  P -- "webhook HMAC" --> G
  G -- "1. /auth/authorize (cada ruta protegida)" --> A
  A -- "verificar credenciales (solo login)" --> CL
  G -- "2. enruta con X-Gateway-Token + X-User-*" --> CL & INV & ORD & PAY & DEL & GQ
  GQ --> ORD & INV
  ORD --> CL & INV
  PAY --> ORD & INV & DEL & NOT & CL
  CL & INV & ORD & PAY & DEL & NOT --> DB
  G & A & CL & INV & ORD & PAY & DEL & NOT & GQ -. "secretos al arrancar (token propio)" .-> V
```
\* En local no hay TLS (limitación declarada desde la Unidad 2).

## Secuencia de una compra con pago (recorrido crítico C2)

```mermaid
sequenceDiagram
  autonumber
  participant U as Navegador
  participant GW as API Gateway
  participant AU as Auth Service
  participant OR as orders
  participant CL as clients
  participant IN as inventory
  participant PA as payments
  participant PS as Pasarela (doble)
  participant DB as Oracle
  U->>GW: POST /api/v1/orders (JWT, cid=web-…, Idempotency-Key)
  GW->>AU: POST /auth/authorize {token, POST, /api/v1/orders}
  AU-->>GW: 200 authenticated, sub=5, role=CLIENTE, PERMITIDO
  GW->>OR: POST /orders (X-Gateway-Token, X-User-Id=5, cid)
  Note over OR: SECRETOS: X-Gateway-Token = GATEWAY_INTERNAL_TOKEN (Vault) → PERMITIDO
  OR->>CL: GET /clients/5/eligibility (X-Service-Key de orders)
  OR->>IN: POST /stock/reservations (X-Service-Key de orders)
  IN->>DB: SP_RESERVAR_STOCK
  OR->>DB: BEGIN · SP_CREAR_PEDIDO · INSERT DETALLE · INSERT IDEMPOTENCIA · COMMIT
  OR-->>U: 201 {referencia, total del servidor}
  U->>GW: POST /api/v1/payments {idPedido}
  GW->>AU: authorize → PERMITIDO
  GW->>PA: POST /payments
  PA->>OR: GET /orders/{id} (X-Service-Key de payments)
  PA->>DB: INSERT PAGO (PENDIENTE)
  PA-->>U: 200 {checkoutUrl}
  U->>PS: Aprobar pago
  PS->>GW: POST /api/v1/payments/webhook (X-Signature HMAC, cid=pasarela-…)
  GW->>PA: (ruta pública: sin Auth Service; la protege la firma)
  Note over PA: SECRETOS: HMAC-SHA256 con WEBHOOK_SECRET (Vault) → ACEPTADO
  PA->>DB: BEGIN · SP_CONFIRMAR_PAGO · 4 × INSERT OUTBOX_EVENTO · COMMIT
  PA->>OR: PATCH /orders/{id}/status PAGADO (X-Service-Key de payments)
  Note over OR: IDENTIDAD: solo payments puede fijar PAGADO
  OR->>DB: UPDATE PEDIDO SET ESTADO='PAGADO'
  PA->>IN: confirmar reserva · delivery: crear despacho · notifications: boleta
  PS-->>U: 303 → cuenta.html?pago=ok
```

## Dónde se ve cada eslabón (para la demostración)

| Eslabón | Evidencia | Texto que se busca en el log |
|---|---|---|
| Frontend → Gateway | Pestaña **Red** del navegador: `POST /api/v1/orders`, cabecera de solicitud `X-Correlation-Id: web-…`; consola `[api] POST /api/v1/orders -> 201 cid=…` | — |
| Gateway → Auth Service | `docker compose logs gateway` | `GW <- POST /api/v1/orders` · `GW AUTH: consulta a Auth Service POST /auth/authorize -> autenticado … PERMITIDA` · `GW -> ENRUTADO a POST http://orders:8080/orders` |
| Auth Service | `docker compose logs auth` | `VALIDACIÓN: token válido (firma, emisor, audiencia, expiración) … AUTORIZACIÓN POST /api/v1/orders -> PERMITIDO` |
| Secret Manager | `docker compose logs <servicio> \| findstr SecretManager` y `docker compose logs vault` (auditoría) | `Vault OK: GET secret/data/craftbeer/GATEWAY_INTERNAL_TOKEN (versión 1 …)` |
| Backend verifica secretos | `docker compose logs orders` / `payments` | `SECRETOS: PERMITIDO … X-Gateway-Token = GATEWAY_INTERNAL_TOKEN (Vault)` · `SECRETOS: webhook ACEPTADO: firma HMAC-SHA256 …` · `SECRETOS: RECHAZADO …` |
| Persistencia | `docker compose logs orders` / `payments` | `BD ORDERS [tx] PROCEDIMIENTO: SP_CREAR_PEDIDO -> OK o_id=…` · `BD ORDERS MODIFICACIÓN: UPDATE PEDIDO SET ESTADO=… -> 1 fila(s) afectada(s), COMMIT` |
