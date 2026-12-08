# ADR-003 — Identidades técnicas por servicio y permisos por endpoint interno

**Estado:** aceptado (recuperación Evaluación 2) · **Criterios:** C4, C5, C9 · **Relacionado:** `docs/05_rutas_y_secretos.md`, ADR-002

## Contexto
`docs/01_servicios_y_contratos.md` ya definía qué servicio debía llamar a cada ruta interna (I01–I08). Por ejemplo, `PATCH /orders/{id}/status` solo desde payments y delivery. Sin embargo, el código **no lo hacía cumplir**:
- `GatewayTrustMiddleware` aceptaba cualquier clave de una lista y los endpoints solo preguntaban "¿es interno?" (`ctx.IsInternal()`).
- Por eso **GraphQL podía marcar un pedido como PAGADO o reservar stock**, Delivery podía leer correos y teléfonos de clientes y enviar correos, y cualquier servicio interno podía leer cualquier pedido sin usuario.
- Las claves se comparaban con `==`, que no es en tiempo constante.
- Algunos contenedores montaban claves de servicios que nunca los llaman: clients tenía `SVC_DELIVERY_KEY`, notifications tenía `SVC_ORDERS_KEY` y `SVC_DELIVERY_KEY`, y payments tenía `SVC_GRAPHQL_KEY`.

## Decisión
1. Cada servicio declara **qué servicios pueden llamarlo**: `b.AddCommon(db, "orders", "payments")`. El middleware resuelve el **nombre** del llamador a partir de su clave (`SVC_<NOMBRE>_KEY`, leída de `/run/secrets`).
2. Cada endpoint interno exige su llamador con `ctx.CalledBy("payments")`. En `PATCH /orders/{id}/status` el permiso es **por estado**: PAGADO solo payments; EN_PREPARACION, EN_DESPACHO y ENTREGADO solo delivery.
3. Las claves se comparan con `CryptographicOperations.FixedTimeEquals`.
4. Cada contenedor monta solo su propia clave y las de quienes pueden llamarlo (ver `docker-compose.yml`).
5. Todas las llamadas entre servicios tienen un timeout de 5 s (`ConfigureHttpClientDefaults`); antes era de 100 s.

| Ruta interna | Antes | Ahora |
|---|---|---|
| `PATCH /orders/{id}/status` → PAGADO | cualquier servicio (incluido graphql) | solo payments |
| `PATCH /orders/{id}/status` → despacho | cualquier servicio | solo delivery |
| `GET /orders/{id}` sin usuario | cualquier servicio | payments, delivery |
| `POST`/`DELETE /stock/reservations` | orders, payments, graphql | solo orders |
| `POST /stock/reservations/{ref}/confirm` | orders, payments, graphql | solo payments |
| `GET /clients/{id}/eligibility` | orders, payments, delivery | orders, payments |
| `POST /notifications` | orders, payments, delivery | solo payments |

## Alternativas consideradas
- **mTLS entre servicios.** Da identidad criptográfica, pero exige una CA, certificados y su rotación. Queda como siguiente iteración, junto con TLS en `web` (`docs/05`).
- **JWT de servicio emitidos por un componente central.** Elimina los secretos compartidos, pero agrega un servicio más. La estructura actual (nombre del llamador más permiso por endpoint) permite migrar sin tocar los endpoints.

## Consecuencias
- Una clave filtrada solo otorga los permisos de **ese** servicio, no los de todo el backend.
- Siguen siendo secretos compartidos: el servicio receptor conoce la clave de quien lo llama.
- Evidencia: `docker compose --profile test run --rm tester` (22 casos dentro de la red privada) y `python scripts/verificar_secretos.py`.
