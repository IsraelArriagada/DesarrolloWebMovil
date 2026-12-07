# ADR-002 — Outbox transaccional para los efectos del pago

**Estado:** aceptado (recuperación Evaluación 2) · **Criterios:** C8, C9 · **Relacionado:** ADR-003, `docs/08_integridad_e_identidades.md`

## Contexto
Cuando la pasarela confirma un pago, hay que: marcar el pedido PAGADO (Orders), confirmar la reserva de stock (Inventory), crear la orden de despacho (Delivery) y enviar la boleta (Notifications). En la versión original, Payments hacía esas 4 llamadas HTTP **después** de guardar el pago. Si alguna fallaba, solo quedaba un mensaje en el log. El código decía *"se reintentan por cola/outbox"*, pero ese outbox no existía.

Consecuencias reales:
- Con Orders caído, el pedido quedaba PENDIENTE_PAGO y a los 15 minutos `SP_EXPIRAR_PEDIDOS` lo **anulaba aunque estaba pagado**.
- Con Delivery caído, el pedido pagado **nunca se despachaba**.

## Decisión
1. Guardar los 4 efectos como filas de `OUTBOX_EVENTO`, **en la misma transacción Oracle** que PAGO, VENTA y BOLETA. Para eso `SP_CONFIRMAR_PAGO` ya no hace COMMIT y lo hace PaymentsService.
2. Intentar entregarlos de inmediato, en la misma petición del webhook.
3. Si falla, un `BackgroundService` reintenta con espera exponencial (5 s, 10 s, 20 s … hasta 5 min). Tras 10 intentos, o ante un error definitivo 4xx, el evento queda FALLIDO.
4. Exponer `GET /api/v1/admin/outbox` (solo ADMIN) para ver el estado de cada efecto.

## Alternativas consideradas
- **Broker de mensajes (RabbitMQ/STOMP, como el PR 10).** Es más desacoplado, pero obliga a coordinar Oracle con el broker: ¿qué pasa si el pago se guarda y el broker no recibe el mensaje? Habría que hacer un outbox igual. Queda como siguiente paso: el worker publicaría al broker en vez de llamar por HTTP.
- **Transacción distribuida (2PC).** Los servicios tienen esquemas separados y se hablan por HTTP. Es complejo y frágil.
- **Reintentos en memoria.** Se pierden si Payments se reinicia.

## Consecuencias
- Entrega **al menos una vez**. Los destinos ya eran idempotentes: estado igual = OK, un despacho por pedido, confirmar una reserva dos veces no hace nada. La excepción es el correo, que en un caso extremo puede llegar duplicado.
- Si Orders está caído más de 15 minutos, el job de expiración puede anular el pedido igual. El evento PEDIDO_PAGADO queda entonces FALLIDO (409) y visible en `/admin/outbox` para devolver el dinero a mano. Es una limitación conocida.
- Evidencia: `scripts/prueba_outbox.py` detiene Delivery y Notifications, paga y muestra la recuperación automática.
