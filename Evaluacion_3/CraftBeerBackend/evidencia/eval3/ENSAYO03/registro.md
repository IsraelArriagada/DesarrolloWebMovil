# Registro de ejecución ENSAYO03 (escritorio)

| Campo | Valor |
|---|---|
| run | ENSAYO03 |
| vista | escritorio |
| version | rama evaluacion-3, commit 499f956bd1d15776e2e5dfe8319c970c1180034e |
| inicio | 2026-12-08T14:07:48-03:00 |
| fin | 2026-12-08T14:09:57-03:00 |
| ejecutor | israe (suite automatizada Playwright) |
| entorno | local Docker Compose en Windows 11 |
| docker | 29.9.3 |
| navegador | Chromium 159.0.8154.6 (Playwright) |
| viewport | 1366x768 |
| emulacion | No |
| estado_inicial | Sin reinicio (continúa sobre los datos existentes) |

| Prueba | Flujo | Crít. | Estado | Observado / motivo | Evidencias |
|---|---|---|---|---|---|
| P01 | F01 Consultar catálogo | sí | APROBADA | 7 tarjetas = 7 filas en INVENTORY.PRODUCTO; GET /api/v1/products -> 200 (cid web-bda4908f25f1) | ENSAYO03_escritorio_P01_pantalla.png, ENSAYO03_escritorio_P01.json |
| P02 | F02 Registro de cliente +18 | sí | APROBADA | 201 en POST /clients, login 200 y fila CLIENTE id=4 en CLIENTS | ENSAYO03_escritorio_P02_pantalla.png, ENSAYO03_escritorio_P02.json |
| P03 | F02 Registro de menor de edad |  | APROBADA | 422 y mensaje 'Debes ser mayor de 18 años (Ley 19.925)'; 0 filas en USUARIO | ENSAYO03_escritorio_P03_pantalla.png, ENSAYO03_escritorio_P03.json |
| P04 | F03 Login con clave incorrecta |  | APROBADA | 401 y mensaje 'Credenciales inválidas'; sin token | ENSAYO03_escritorio_P04_pantalla.png, ENSAYO03_escritorio_P04.json |
| P05 | F03 Login y acceso a Mis pedidos | sí | FALLIDA |  **Motivo:** GET /orders/me tras login: None | ENSAYO03_escritorio_P05_pantalla.png, ENSAYO03_escritorio_P05.json |
| P06 | F05 Crear pedido desde el carrito | sí | APROBADA | Pedido PED-5B8817068FEE total 3990 PENDIENTE_PAGO en pantalla y en ORDERS.PEDIDO; stock 56->55 | ENSAYO03_escritorio_P06_pantalla.png, ENSAYO03_escritorio_P06.json |
| P07 | F07 Pagar pedido (pasarela de prueba + webhook HMAC) | sí | APROBADA | Pantalla PAGADO; PAGO APROBADO monto 3990; 1 VENTA; boleta B-00001001; outbox 4 ENVIADO | ENSAYO03_escritorio_P07_pasarela.png, ENSAYO03_escritorio_P07_pantalla.png, ENSAYO03_escritorio_P07.json |
| P08 | F07 Persistencia tras nueva sesión | sí | APROBADA | Nueva sesión: Mis pedidos muestra PAGADO; detalle por GraphQL y boleta visibles | ENSAYO03_escritorio_P08_pantalla.png, ENSAYO03_escritorio_P08.json |
| P09 | F07 Reintento del pago (webhook duplicado) | sí | APROBADA | Segunda aprobación del mismo checkout: 1 PAGO aprobado y 1 VENTA (sin doble cobro) | ENSAYO03_escritorio_P09_pantalla.png, ENSAYO03_escritorio_P09.json |
| P10 | F05 Reintento de compra (doble clic) |  | APROBADA | Misma Idempotency-Key: 201 y luego 200 con el mismo pedido 6; stock -1 una sola vez | ENSAYO03_escritorio_P10_pantalla.png, ENSAYO03_escritorio_P10.json |
| P11 | F05 Cantidad fuera de límite |  | APROBADA | Cantidad 51 (> límite 50): 400 'Items inválidos' | ENSAYO03_escritorio_P11_pantalla.png, ENSAYO03_escritorio_P11.json |
| P12 | Acceso sin sesión | sí | APROBADA | GET /orders/me sin token -> 401; el Gateway no enruta (sin líneas en orders) | ENSAYO03_escritorio_P12_pantalla.png, ENSAYO03_escritorio_P12.json |
| P13 | Sesión expirada | sí | APROBADA | JWT con firma válida pero vencido -> Auth Service 'token expirado' -> 401; el frontend borra la sesión | ENSAYO03_escritorio_P13_pantalla.png, ENSAYO03_escritorio_P13.json |
| P14 | Rol sin permiso | sí | APROBADA | CLIENTE intenta crear producto -> Auth Service DENEGADO -> 403 sin enrutar; PRODUCTO sin cambios | ENSAYO03_escritorio_P14_pantalla.png, ENSAYO03_escritorio_P14.json |
| P15 | Recurso ajeno (REST y GraphQL) | sí | APROBADA | Cliente B pide el pedido de A: REST 404 y GraphQL resumenPedido=null; no se revela la referencia | ENSAYO03_escritorio_P15_pantalla.png, ENSAYO03_escritorio_P15.json |
| P16 | G01 Agregación GraphQL en pantalla | sí | APROBADA | Detalle del pedido: GraphQL agrega orders (estado/montos) + inventory (precio y categoría de hoy) con el mismo cid | ENSAYO03_escritorio_P16_pantalla.png, ENSAYO03_escritorio_P16.json |
| P17 | GraphQL: consulta sobre el límite |  | APROBADA | Consulta de 31 catálogos rechazada: The maximum allowed operation complexity was exceeded. | ENSAYO03_escritorio_P17_pantalla.png, ENSAYO03_escritorio_P17.json |
| P18 | GraphQL con dependencia caída |  | APROBADA | Con inventory detenido el detalle muestra el pedido con aviso de datos de catálogo no disponibles (no como completo); al reiniciar se recupera | ENSAYO03_escritorio_P18_pantalla.png, ENSAYO03_escritorio_P18.json |
| P19 | Compra con orders caído y recuperación |  | APROBADA | orders detenido: 502 y mensaje 'No se pudo crear el pedido'; tras reiniciarlo el mismo botón crea el pedido (201) | ENSAYO03_escritorio_P19_pantalla.png, ENSAYO03_escritorio_P19.json |
| P20 | Webhook con firma inválida | sí | APROBADA | Webhook con firma falsa -> payments verifica HMAC con WEBHOOK_SECRET (Vault) -> 401; nada se registra | ENSAYO03_escritorio_P20_pantalla.png, ENSAYO03_escritorio_P20.json |
| P21 | Vault: mínimo privilegio por servicio |  | APROBADA | Token de orders: DB_ORDERS_PWD permitido; WEBHOOK_SECRET -> Vault 403 permission denied | ENSAYO03_escritorio_P21_pantalla.png, ENSAYO03_escritorio_P21.json |
| P22 | F07 Pago rechazado por el proveedor |  | APROBADA | Pago rechazado en la pasarela: aviso en pantalla, pedido PED-26E9C47C5C38 sigue PENDIENTE_PAGO y sin pago aprobado | ENSAYO03_escritorio_P22_pantalla.png, ENSAYO03_escritorio_P22.json |

Conteo: APROBADA 21, FALLIDA 1