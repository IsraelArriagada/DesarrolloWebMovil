# Módulo 1 — Servicios derivados del frontend y contratos

Fuente de verdad: el código en `*/Program.cs` y la lista de rutas en `ApiGateway/gen_routes.py`. Cada servicio público tiene un ID (S..), una pantalla (P..) y un requisito (R..) que se siguen en `07_trazabilidad.md`.

## Pantallas

| ID | Pantalla (frontend/) | Variación móvil |
|---|---|---|
| P00 | `index.html` Inicio y destacados | Misma operación; el menú se compacta |
| P01 | `productos.html` Catálogo y filtros | Grilla de 1 columna |
| P02 | Panel del carrito y checkout (en P01) | Panel a pantalla completa |
| P03 | `cuenta.html` Login, registro, perfil, mis pedidos, detalle y boleta | Las tablas se desplazan horizontalmente |
| P04 | `admin.html` Gestión: productos, pedidos y boletas, reporte y despacho (según rol) | Igual |
| P05 | Pasarela de pago (proveedor externo, `PasarelaPrueba/`) | Igual |

En móvil la presentación cambia, pero los servicios son los mismos.

## Requisitos del caso

> **Nota:** los IDs R01–R14 se tomaron de las reglas implementadas. Si el enunciado oficial del Caso 10 usa otra numeración, solo hay que cambiar esta tabla.

| ID | Requisito |
|---|---|
| R01 | Catálogo por categoría (botellas, growlers, packs, suscripción) con precio y disponibilidad |
| R02 | Registro de clientes con aceptación de términos y mayoría de edad (Ley 19.925) |
| R03 | Inicio de sesión seguro con bloqueo por intentos fallidos |
| R04 | El cliente consulta y edita su perfil |
| R05 | Carrito y pedido con precios oficiales y reserva de stock sin sobreventa |
| R06 | Despacho gratis a menos de 3 km o desde $25.000; si no, tarifa de $2.990 |
| R07 | Pago en línea confirmado por el proveedor (Servipag/Webpay) |
| R08 | Boleta electrónica enviada por correo, con reenvío por caja |
| R09 | Historial y seguimiento de pedidos |
| R10 | Anulación de pedidos aún no despachados, con liberación de stock |
| R11 | Administración de productos y de su disponibilidad |
| R12 | Despacho con verificación de edad al entregar |
| R13 | Reporte de ventas para administración y dueño |
| R14 | Los pedidos impagos expiran a los 15 min y su stock se libera |

## Catálogo de servicios públicos (vía API Gateway `/api/v1`)

Clasificación de datos: **Púb** = público, **Per** = personal o restringido, **Cred** = credencial. Acceso: **An** = anónimo, **Aut** = autenticado (rol).

| ID | Req. | Pantalla → acción | Verbo y ruta | Entrada | Salida | Reglas y errores | Datos | Acceso |
|---|---|---|---|---|---|---|---|---|
| S01 | R01 | P00/P01 → cargar catálogo | `GET /products?categoria&page&size` | query opcional; `size` de 1 a 50 | 200 `[ProductoDTO]` | Paginación forzada en el servidor | Púb | An |
| S20 | R01 | P01 → ver producto | `GET /products/{id}` | id:long | 200 `ProductoDTO` · 404 | — | Púb | An |
| S04 | R02 | P03 → crear cuenta | `POST /clients` | `RegistroReq` | 201 `{idCliente}` | 400 datos o clave débil · 409 correo duplicado · 422 menor de edad | Per+Cred | An |
| S02 | R03 | P03 → iniciar sesión | `POST /auth/login` | `{correo, password}` | 200 `{token, rol, expiraEnMin:30}` | 401 genérico (no revela si el correo existe) · 423 bloqueo tras 5 fallos · 429 sobre 10/min | Cred | An |
| S03 | R04 | P03/P02 → mis datos | `GET /clients/me` | JWT | 200 `PerfilDTO` | 401 | Per | CLIENTE |
| S21 | R04 | P04 → ver cliente | `GET /clients/{id}` | id | 200 `PerfilDTO` | 403 si no es el dueño ni staff | Per | Aut |
| S11 | R04 | P03 → guardar perfil | `PUT /clients/{id}` | `{nombre, telefono, direccion}` | 204 | 403 si no es el dueño ni ADMIN | Per | Aut |
| S05 | R05, R06 | P02 → confirmar pedido | `POST /orders` | `{items:[{idProducto,cantidad}], direccion, distanciaKm, confirmaMayorEdad}` + cabecera opcional **`Idempotency-Key`** (8–64 car.) | 201 `PedidoCreadoDTO` · **200 con el mismo pedido y `reutilizado:true` si se repite la clave** | 400 ítems inválidos (cantidad de 1 a 50, máx. 20 ítems, sin productos repetidos) o clave mal formada · 409 `SIN_STOCK:id` · 422 sin +18 o no elegible · 503 dependencia caída. **Precio, envío y total los calcula el servidor**; los campos de precio del navegador se ignoran | Per | CLIENTE |
| S06 | R09 | P03 → mis pedidos | `GET /orders/me?page&size` | JWT | 200 `[PedidoResumenDTO]` | Filtra por el `sub` del token | Per | CLIENTE |
| S07 | R09 | P04 → buscar pedido | `GET /orders/{id}` | id | 200 `PedidoDTO` | 404 si no es suyo (no revela que existe) | Per | Aut |
| S12 | R10 | P03 → anular | `PATCH /orders/{id}/cancel` | `{motivo}` | 200 `{estado:ANULADO}` | 400 sin motivo · 404 ajeno · 409 si está en despacho, entregado o ya anulado · **409 si un CLIENTE intenta anular un pedido ya pagado** (lo gestiona el staff). Conserva el registro (no se borra) | Per | Aut |
| S08 | R07 | P02/P03 → pagar | `POST /payments` | `{idPedido, metodo}` | 200 `{monto, checkoutId, checkoutUrl, reutilizado}` | 400 método distinto de SERVIPAG/WEBPAY · 404 ajeno · 409 si no está pendiente. El monto sale del pedido; reintentar no crea otro PAGO pendiente | Per | CLIENTE |
| S10 | R07 | P05 → webhook del proveedor | `POST /payments/webhook` | JSON + `X-Signature` HMAC | 200 `{confirmado, boleta}` · `{duplicado}` | 401 firma inválida · 422 monto distinto · 409 anulado. Idempotente por `txId` y pedido | Per | Proveedor (HMAC) |
| S09 | R08 | P03/P04 → ver boleta | `GET /receipts/{orderId}` | id | 200 `BoletaDTO` | 404 ajena o inexistente | Per | Aut |
| S16 | R08 | P04 → reenviar boleta | `POST /receipts/{orderId}/resend` | — | 202 | 403 si no es ADMIN ni CAJERO | Per | ADMIN, CAJERO |
| S13 | R11 | P04 → crear producto | `POST /products` | `ProductoReq` | 201 | 400 precio ≤ 0 o stock < 0 · 403 | Púb | ADMIN |
| S14 | R11 | P04 → editar producto | `PUT /products/{id}` | `ProductoReq` | 204 · 404 | Igual que S13 | Púb | ADMIN |
| S15 | R11 | P04 → ocultar o activar | `PATCH /products/{id}/availability` | `{disponible}` | 204 · 404 | — | Púb | ADMIN |
| S17 | R13 | P04 → reporte | `GET /reports/sales?desde&hasta` | fechas | 200 `[{dia,cantidad,total}]` | 400 rango inválido o mayor a 366 días · 403 | Interno | ADMIN, DUENO |
| S18 | R12 | P04 → cola de despacho | `GET /dispatch-orders?estado&page&size` | — | 200 `[OrdenDespachoDTO]` | 403 | Per | ADMIN, DESPACHO |
| S22 | R07 | P04 → efectos del pago | `GET /admin/outbox?pedido&estado` | — | 200 `[{tipo, estado, intentos, ultimoError}]` | 403 si no es ADMIN | Interno | ADMIN |
| S19 | R12 | P04 → cambiar estado | `PATCH /dispatch-orders/{id}/status` | `{estado, edadVerificada}` | 200 | 409 transición inválida · 422 entrega sin verificar edad | Per | ADMIN, DESPACHO |
| G01 | R09 | P03 → detalle del pedido | `POST /graphql` `resumenPedido` | id | `Pedido` + `producto` | Ver `06_graphql.md` | Per | Aut |
| G02 | R11 | P04 → inventario | `POST /graphql` `catalogo` | first/after | `Producto` + `stockInterno` | `stockInterno` solo para staff | Púb/Int | Aut |

Para el cliente, `DELETE` no aplica: un pedido se **anula** (S12) y un producto se **oculta** (S15). Así se conserva el historial de ventas y boletas.

### Servicios internos (no publicados en el Gateway)

> **Desde la recuperación** la columna "Identidad requerida" **se hace cumplir en el código**: el servicio receptor identifica al llamador por su clave (`ctx.CalledBy(...)`) y responde 403 a cualquier otro. Antes cualquier clave válida abría cualquier ruta interna. Ver ADR-003 y `docker compose --profile test run --rm tester`.

| ID | Proveedor → consumidor | Ruta | Identidad requerida |
|---|---|---|---|
| I01 | clients → orders, payments | `GET /clients/{id}/eligibility` | `SVC_ORDERS_KEY` o `SVC_PAYMENTS_KEY` |
| I02 | inventory → orders | `POST /stock/reservations` | `SVC_ORDERS_KEY` |
| I03 | inventory → orders | `DELETE /stock/reservations/{ref}` | `SVC_ORDERS_KEY` |
| I04 | inventory → payments | `POST /stock/reservations/{ref}/confirm` | `SVC_PAYMENTS_KEY` |
| I05 | inventory → graphql | `POST /products/batch` | `SVC_GRAPHQL_KEY` |
| I06 | orders → payments, delivery | `PATCH /orders/{id}/status` | PAGADO solo `SVC_PAYMENTS_KEY`; EN_PREPARACION/EN_DESPACHO/ENTREGADO solo `SVC_DELIVERY_KEY` |
| I07 | delivery → payments | `POST /dispatch-orders` | `SVC_PAYMENTS_KEY` |
| I08 | notifications → payments | `POST /notifications` | `SVC_PAYMENTS_KEY` |

## Ejemplos JSON (datos ficticios)

**S01** `GET /api/v1/products?categoria=Growlers`
```json
[{ "id": 4, "nombre": "Growler 1L (llenado)", "categoria": "Growlers", "precio": 9990, "stock": 30, "disponible": true }]
```
**S04** `POST /api/v1/clients`
```json
{ "nombre": "Ana Pérez", "correo": "ana@ejemplo.cl", "password": "Clave1234", "telefono": "+56911112222",
  "direccion": "Av. Ejemplo 123, Ñuñoa", "fechaNacimiento": "1995-04-10", "aceptaTerminos": true }
```
→ `201 { "idCliente": 42 }` · menor de edad → `422 { "error": "Debes ser mayor de 18 años (Ley 19.925)" }`

**S02** → `200 { "token": "eyJ…", "rol": "CLIENTE", "expiraEnMin": 30 }`

**S05** `POST /api/v1/orders`
```json
{ "items": [{ "idProducto": 1, "cantidad": 2 }, { "idProducto": 4, "cantidad": 1 }],
  "direccion": "Av. Ejemplo 123", "distanciaKm": 5, "confirmaMayorEdad": true }
```
→ `201 { "id": 15, "referencia": "PED-9F2C1A7B3D10", "subtotal": 17970, "costoEnvio": 2990, "total": 20960, "estado": "PENDIENTE_PAGO" }`
· sin stock → `409 { "error": "SIN_STOCK:4" }`

**S08** → `200 { "idPedido": 15, "monto": 20960, "checkoutId": "fake-checkout-15-20960", "checkoutUrl": "http://localhost:5100/checkout?id=fake-checkout-15-20960" }`

**S10** (lo envía el proveedor; `X-Signature = hex(HMAC_SHA256(WEBHOOK_SECRET, body))`)
```json
{ "orderId": 15, "txId": "TX-8A1F03C2", "amount": 20960, "status": "APPROVED" }
```
→ `200 { "confirmado": true, "boleta": "B-00001003" }` · repetido → `200 { "duplicado": true, "boleta": "B-00001003" }`

**S09** → `200 { "numero": "B-00001003", "total": 20960, "emitida": "2026-12-05T14:02:11", "detalle": { "Referencia": "PED-9F2C1A7B3D10", "Items": [ … ], "Subtotal": 17970, "CostoEnvio": 2990, "Total": 20960 } }`

**S19** `PATCH /api/v1/dispatch-orders/7/status` `{ "estado": "ENTREGADO", "edadVerificada": true }` → `200`; sin `edadVerificada` → `422`.

**S17** → `200 [{ "dia": "2026-12-05T00:00:00", "cantidad": 12, "total": 241380 }]`

## Lo que envía el navegador frente a lo que decide el servidor

| Dato | Navegador | Servidor |
|---|---|---|
| Precio unitario, subtotal, envío, total | No los envía; muestra un valor referencial | Inventory (precio) y `SP_CREAR_PEDIDO` (envío y total) |
| Estado del pedido o del pago | Nunca | Orders (transiciones) y Payments (solo vía webhook HMAC) |
| Identidad (`X-User-Id`, rol) | Solo el JWT | El Gateway descarta las cabeceras del cliente e inyecta las verificadas |
| Edad | Declara (+18) | Clients calcula la edad con la fecha de nacimiento; delivery exige verificarla en la entrega |
