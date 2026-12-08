# Registro de ejecución RUN03 (movil)

| Campo | Valor |
|---|---|
| run | RUN03 |
| vista | movil |
| version | rama evaluacion-3, commit 0da91aa304d39ab3c16037687c572d56076e0784 |
| inicio | 2026-12-08T14:22:49-03:00 |
| fin | 2026-12-08T14:24:20-03:00 |
| ejecutor | israe (suite automatizada Playwright) |
| entorno | local Docker Compose en Windows 11 |
| docker | 29.9.3 |
| navegador | Chromium 159.0.8154.6 (Playwright) |
| viewport | 412x839 |
| emulacion | Sí: emulación de Pixel 7 (no es un dispositivo físico) |
| estado_inicial | Reiniciado: docker compose down -v + up (base recreada con los datos ficticios de db/schemas) |

| Prueba | Flujo | Crít. | Estado | Observado / motivo | Evidencias |
|---|---|---|---|---|---|
| P01 | F01 Consultar catálogo | sí | APROBADA | 7 tarjetas = 7 filas en INVENTORY.PRODUCTO; GET /api/v1/products -> 200 (cid web-4196606b7f0b) | RUN03_movil_P01_pantalla.png, RUN03_movil_P01.json |
| P02 | F02 Registro de cliente +18 | sí | APROBADA | 201 en POST /clients, login 200 y fila CLIENTE id=1 en CLIENTS | RUN03_movil_P02_pantalla.png, RUN03_movil_P02.json |
| P03 | F02 Registro de menor de edad |  | APROBADA | 422 y mensaje 'Debes ser mayor de 18 años (Ley 19.925)'; 0 filas en USUARIO | RUN03_movil_P03_pantalla.png, RUN03_movil_P03.json |
| P04 | F03 Login con clave incorrecta |  | APROBADA | 401 y mensaje 'Credenciales inválidas'; sin token | RUN03_movil_P04_pantalla.png, RUN03_movil_P04.json |
| P05 | F03 Login y acceso a Mis pedidos | sí | APROBADA | Login 200 (JWT emitido por el Auth Service) y la ruta protegida /orders/me responde 200 | RUN03_movil_P05_pantalla.png, RUN03_movil_P05.json |
| P06 | F05 Crear pedido desde el carrito | sí | APROBADA | Pedido PED-63327A4FA4BE total 3990 PENDIENTE_PAGO en pantalla y en ORDERS.PEDIDO; stock 60->59 | RUN03_movil_P06_pantalla.png, RUN03_movil_P06.json |
| P07 | F07 Pagar pedido (pasarela de prueba + webhook HMAC) | sí | APROBADA | Pantalla PAGADO; PAGO APROBADO monto 3990; 1 VENTA; boleta B-00001000; outbox 4 ENVIADO | RUN03_movil_P07_pasarela.png, RUN03_movil_P07_pantalla.png, RUN03_movil_P07.json |
| P08 | F07 Persistencia tras nueva sesión | sí | APROBADA | Nueva sesión: Mis pedidos muestra PAGADO; detalle por GraphQL y boleta visibles | RUN03_movil_P08_pantalla.png, RUN03_movil_P08.json |
| P09 | F07 Reintento del pago (webhook duplicado) | sí | APROBADA | Segunda aprobación del mismo checkout: 1 PAGO aprobado y 1 VENTA (sin doble cobro) | RUN03_movil_P09_pantalla.png, RUN03_movil_P09.json |
| P10 | F05 Reintento de compra (doble clic) |  | APROBADA | Misma Idempotency-Key: 201 y luego 200 con el mismo pedido 2; stock -1 una sola vez | RUN03_movil_P10_pantalla.png, RUN03_movil_P10.json |
| P11 | F05 Cantidad fuera de límite |  | APROBADA | Cantidad 51 (> límite 50): 400 'Items inválidos' | RUN03_movil_P11_pantalla.png, RUN03_movil_P11.json |
| P12 | Acceso sin sesión | sí | APROBADA | GET /orders/me sin token -> 401; el Gateway no enruta (sin líneas en orders) | RUN03_movil_P12_pantalla.png, RUN03_movil_P12.json |
| P13 | Sesión expirada | sí | APROBADA | JWT con firma válida pero vencido -> Auth Service 'token expirado' -> 401; el frontend borra la sesión | RUN03_movil_P13_pantalla.png, RUN03_movil_P13.json |
| P14 | Rol sin permiso | sí | APROBADA | CLIENTE intenta crear producto -> Auth Service DENEGADO -> 403 sin enrutar; PRODUCTO sin cambios | RUN03_movil_P14_pantalla.png, RUN03_movil_P14.json |
| P15 | Recurso ajeno (REST y GraphQL) | sí | APROBADA | Cliente B pide el pedido de A: REST 404 y GraphQL resumenPedido=null; no se revela la referencia | RUN03_movil_P15_pantalla.png, RUN03_movil_P15.json |
| P16 | G01 Agregación GraphQL en pantalla | sí | APROBADA | Detalle del pedido: GraphQL agrega orders (estado/montos) + inventory (precio y categoría de hoy) con el mismo cid | RUN03_movil_P16_pantalla.png, RUN03_movil_P16.json |
| P17 | GraphQL: consulta sobre el límite |  | APROBADA | Consulta de 31 catálogos rechazada: The maximum allowed operation complexity was exceeded. | RUN03_movil_P17_pantalla.png, RUN03_movil_P17.json |
| P18 | GraphQL con dependencia caída |  | NO_EJECUTADA |  **Motivo:** Escenario de infraestructura: se ejecuta solo en la vista de escritorio |  |
| P19 | Compra con orders caído y recuperación |  | NO_EJECUTADA |  **Motivo:** Escenario de infraestructura: se ejecuta solo en la vista de escritorio |  |
| P20 | Webhook con firma inválida | sí | APROBADA | Webhook con firma falsa -> payments verifica HMAC con WEBHOOK_SECRET (Vault) -> 401; nada se registra | RUN03_movil_P20_pantalla.png, RUN03_movil_P20.json |
| P21 | Vault: mínimo privilegio por servicio |  | NO_EJECUTADA |  **Motivo:** Escenario de infraestructura: se ejecuta solo en la vista de escritorio |  |
| P22 | F07 Pago rechazado por el proveedor |  | APROBADA | Pago rechazado en la pasarela: aviso en pantalla, pedido PED-8216C9105FB3 sigue PENDIENTE_PAGO y sin pago aprobado | RUN03_movil_P22_pantalla.png, RUN03_movil_P22.json |

Conteo: APROBADA 19, NO_EJECUTADA 3