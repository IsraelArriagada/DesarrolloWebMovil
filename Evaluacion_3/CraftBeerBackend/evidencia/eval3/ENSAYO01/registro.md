# Registro de ejecución ENSAYO01 (escritorio)

| Campo | Valor |
|---|---|
| run | ENSAYO01 |
| vista | escritorio |
| version | rama evaluacion-3, commit fa87230a4dd54224d8bfa4037de7eb4339b8e248 |
| inicio | 2026-12-08T13:50:55-03:00 |
| fin | 2026-12-08T13:53:50-03:00 |
| ejecutor | israe (suite automatizada Playwright) |
| entorno | local Docker Compose en Windows 11 |
| docker | 29.9.3 |
| navegador | Chromium 159.0.8154.6 (Playwright) |
| viewport | 1366x768 |
| emulacion | No |
| estado_inicial | Sin reinicio (continúa sobre los datos existentes) |

| Prueba | Flujo | Crít. | Estado | Observado / motivo | Evidencias |
|---|---|---|---|---|---|
| P01 | F01 Consultar catálogo | sí | FALLIDA |  **Motivo:** Error de la prueba: JSONDecodeError: Unterminated string starting at: line 1 column 599 (char 598) | ENSAYO01_escritorio_P01_pantalla.png, ENSAYO01_escritorio_P01.json |
| P02 | F02 Registro de cliente +18 | sí | APROBADA | 201 en POST /clients, login 200 y fila CLIENTE id=1 en CLIENTS | ENSAYO01_escritorio_P02_pantalla.png, ENSAYO01_escritorio_P02.json |
| P03 | F02 Registro de menor de edad |  | APROBADA | 422 y mensaje 'Debes ser mayor de 18 años (Ley 19.925)'; 0 filas en USUARIO | ENSAYO01_escritorio_P03_pantalla.png, ENSAYO01_escritorio_P03.json |
| P04 | F03 Login con clave incorrecta |  | FALLIDA |  **Motivo:** Error de la prueba: Error: Page.wait_for_function: EvalError: Evaluating a string as JavaScript violates the following Content Security Policy directive because 'unsafe-eval' is not an allowed source of script: script-src 'self' https://unpkg.com".

    at eval (<anonymous>)
    at predicate (eval at evaluate (:370:30), <anonymous>:4:60)
    at next (eval at evaluate (:370:30), <anonymous>:29:33) | ENSAYO01_escritorio_P04_pantalla.png, ENSAYO01_escritorio_P04.json |
| P05 | F03 Login y acceso a Mis pedidos | sí | FALLIDA |  **Motivo:** GET /orders/me tras login: 401 | ENSAYO01_escritorio_P05_pantalla.png, ENSAYO01_escritorio_P05.json |
| P06 | F05 Crear pedido desde el carrito | sí | FALLIDA |  **Motivo:** Error de la prueba: TimeoutError: Page.wait_for_selector: Timeout 20000ms exceeded.
Call log:
  - waiting for locator("#btnPagar") to be visible
 | ENSAYO01_escritorio_P06_pantalla.png, ENSAYO01_escritorio_P06.json |
| P07 | F07 Pagar pedido (pasarela de prueba + webhook HMAC) | sí | FALLIDA |  **Motivo:** no hay pedido de P06 | ENSAYO01_escritorio_P07_pantalla.png, ENSAYO01_escritorio_P07.json |
| P08 | F07 Persistencia tras nueva sesión | sí | FALLIDA |  **Motivo:** no hay pedido pagado | ENSAYO01_escritorio_P08_pantalla.png, ENSAYO01_escritorio_P08.json |
| P09 | F07 Reintento del pago (webhook duplicado) | sí | FALLIDA |  **Motivo:** no hay pedido | ENSAYO01_escritorio_P09_pantalla.png, ENSAYO01_escritorio_P09.json |
| P10 | F05 Reintento de compra (doble clic) |  | FALLIDA |  **Motivo:** respuestas 401 / 401 | ENSAYO01_escritorio_P10_pantalla.png, ENSAYO01_escritorio_P10.json |
| P11 | F05 Cantidad fuera de límite |  | FALLIDA |  **Motivo:** esperado 400, obtenido 401 | ENSAYO01_escritorio_P11_pantalla.png, ENSAYO01_escritorio_P11.json |
| P12 | Acceso sin sesión | sí | APROBADA | GET /orders/me sin token -> 401; el Gateway no enruta (sin líneas en orders) | ENSAYO01_escritorio_P12_pantalla.png, ENSAYO01_escritorio_P12.json |
| P13 | Sesión expirada | sí | APROBADA | JWT con firma válida pero vencido -> Auth Service 'token expirado' -> 401; el frontend borra la sesión | ENSAYO01_escritorio_P13_pantalla.png, ENSAYO01_escritorio_P13.json |
| P14 | Rol sin permiso | sí | FALLIDA |  **Motivo:** 401, productos 7->7 | ENSAYO01_escritorio_P14_pantalla.png, ENSAYO01_escritorio_P14.json |
| P15 | Recurso ajeno (REST y GraphQL) | sí | FALLIDA |  **Motivo:** no hay pedido de A | ENSAYO01_escritorio_P15_pantalla.png, ENSAYO01_escritorio_P15.json |
| P16 | G01 Agregación GraphQL en pantalla | sí | FALLIDA |  **Motivo:** no hay pedido | ENSAYO01_escritorio_P16_pantalla.png, ENSAYO01_escritorio_P16.json |
| P17 | GraphQL: consulta sobre el límite |  | APROBADA | Consulta de 31 catálogos rechazada: Error 401 | ENSAYO01_escritorio_P17_pantalla.png, ENSAYO01_escritorio_P17.json |
| P18 | GraphQL con dependencia caída |  | FALLIDA |  **Motivo:** no hay pedido | ENSAYO01_escritorio_P18_pantalla.png, ENSAYO01_escritorio_P18.json |
| P19 | Compra con orders caído y recuperación |  | FALLIDA |  **Motivo:** Error de la prueba: TimeoutError: Page.wait_for_selector: Timeout 30000ms exceeded.
Call log:
  - waiting for locator(".toast.error") to be visible
 | ENSAYO01_escritorio_P19_pantalla.png, ENSAYO01_escritorio_P19.json |
| P20 | Webhook con firma inválida | sí | APROBADA | Webhook con firma falsa -> payments verifica HMAC con WEBHOOK_SECRET (Vault) -> 401; nada se registra | ENSAYO01_escritorio_P20_pantalla.png, ENSAYO01_escritorio_P20.json |
| P21 | Vault: mínimo privilegio por servicio |  | APROBADA | Token de orders: DB_ORDERS_PWD permitido; WEBHOOK_SECRET -> Vault 403 permission denied | ENSAYO01_escritorio_P21_pantalla.png, ENSAYO01_escritorio_P21.json |
| P22 | F07 Pago rechazado por el proveedor |  | FALLIDA |  **Motivo:** Error de la prueba: TimeoutError: Page.wait_for_selector: Timeout 20000ms exceeded.
Call log:
  - waiting for locator("#btnPagar") to be visible
 | ENSAYO01_escritorio_P22_pantalla.png, ENSAYO01_escritorio_P22.json |

Conteo: APROBADA 7, FALLIDA 15