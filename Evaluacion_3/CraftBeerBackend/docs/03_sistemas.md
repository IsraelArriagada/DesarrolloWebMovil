# Módulo 3 — Sistemas e integraciones

Diagramas: `uml/componentes.mmd` (mapa de componentes y redes) y `uml/secuencia_compra.mmd` (compra → pago → despacho).

| Sistema | Responsabilidad | Datos (autoridad oficial) | Servicios | Depende de | Contrato de integración | Credencial / identidad | Respuesta ante fallos |
|---|---|---|---|---|---|---|---|
| **inventory** | Catálogo, precio oficial, stock y reservas | PRODUCTO (precio y stock oficiales), RESERVA_STOCK | S01, S20, S13–S15, I02–I05 | Oracle | REST interno I02–I05 | `DB_INVENTORY_PWD`; acepta `SVC_ORDERS_KEY`, `SVC_PAYMENTS_KEY`, `SVC_GRAPHQL_KEY` | La reserva de todo el pedido es atómica (SP con `FOR UPDATE`, rollback completo). Las reservas vencidas se liberan con el job `JOB_LIBERAR_RESERVAS` (cada 1 min) |
| **orders** | Crear pedidos, calcular envío y total, ciclo de vida y transiciones | PEDIDO (**estado oficial del pedido**), DETALLE_PEDIDO | S05–S07, S12, I06 | clients (I01), inventory (I02/I03) | REST interno; transiciones permitidas `PENDIENTE_PAGO→PAGADO→(EN_PREPARACION)→EN_DESPACHO→ENTREGADO` | `DB_ORDERS_PWD`, `SVC_ORDERS_KEY` | clients o inventory caídos → 503 sin crear nada. Si falla al guardar el pedido, se **compensa** liberando la reserva (I03). Los impagos expiran a los 15 min (`JOB_EXPIRAR_PEDIDOS`) |
| **clients** | Registro, perfil, autenticación y emisión de JWT | USUARIO, CLIENTE (**identidad y edad**) | S02–S04, S11, S21, I01 | Oracle | JWT HS256 (`iss=craftbeer`, `aud=craftbeer-api`, 30 min) | `DB_CLIENTS_PWD`, `JWT_SECRET`, `SEED_ADMIN_PWD` | Bloquea 15 min tras 5 fallos. Sin Oracle, el health queda unhealthy y el Gateway no arranca |
| **payments** | Iniciar el pago, verificar el aviso del proveedor, venta, boleta y reporte | PAGO, VENTA, BOLETA (**estado oficial del pago**) | S08–S10, S16, S17 | orders, inventory, delivery, notifications, clients | Webhook HMAC-SHA256 del proveedor; REST interno hacia los demás | `DB_PAYMENTS_PWD`, `WEBHOOK_SECRET`, `SVC_PAYMENTS_KEY` | Pago y venta se confirman en una sola transacción idempotente (`txId` único + único APROBADO por pedido). Los efectos posteriores (estado, despacho, correo) se reintentan sin revertir el pago y se registran en el log con el correlation-id |
| **delivery** | Órdenes de despacho y verificación de edad en la entrega | ORDEN_DESPACHO | S18, S19, I07 | orders (I06) | REST interno | `DB_DELIVERY_PWD`, `SVC_DELIVERY_KEY` | Crear la orden es idempotente por pedido. Si orders no responde al sincronizar el estado, se registra y el despacho continúa |
| **notifications** | Cola y envío de correos (boletas) | NOTIFICACION_COLA | I08 | Proveedor de correo (adaptador `fake`) | REST interno + worker | `DB_NOTIFICATIONS_PWD` | Hasta 3 reintentos; luego queda `FALLIDA` |
| **graphql** | Agregaciones de lectura para el frontend | — | G01, G02 | orders, inventory | REST interno con la identidad del usuario | `SVC_GRAPHQL_KEY` | Si inventory falla, entrega error parcial sin stack trace |
| Proveedor de pago (externo) | Cobro | — | P05 | — | checkout + webhook firmado | `WEBHOOK_SECRET` (compartido) | Si el webhook falla, el pedido sigue `PENDIENTE_PAGO`: se puede reintentar y es idempotente |

**Externos frente a propios:** el proveedor de pago y el de correo son externos y se reemplazan por adaptadores de prueba con el mismo contrato (`PasarelaPrueba/`, `MAIL_PROVIDER=fake`). Para pasar a Webpay o Servipag reales solo cambian `CreateCheckout` en PaymentsService y la pasarela; el resto del flujo y sus verificaciones no se tocan.

## Respuestas del módulo

- **¿Hay que reservar stock?** Sí. Se reserva al crear el pedido (no al pagar), con un bloqueo de fila. La prueba T61 lanza 8 compras simultáneas contra 15 unidades: 7 se aceptan, 1 se rechaza y el stock final es 1.
- **¿Qué pasa si inventory no responde?** Orders devuelve 503 y no crea el pedido (T63).
- **¿Cómo se evita procesar dos veces la misma notificación?** Con `ID_TRANSACCION_EXT UNIQUE` y el índice de un único pago aprobado por pedido, más `SP_CONFIRMAR_PAGO` (T33, T34).
- **¿Quién autoriza el cambio a PAGADO?** Solo payments, después de verificar la firma, el monto contra orders y el estado. El navegador no puede hacerlo (T31).
