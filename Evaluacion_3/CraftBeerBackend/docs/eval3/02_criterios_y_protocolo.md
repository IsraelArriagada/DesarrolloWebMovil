# Etapa 2 — Criterios de aceptación y protocolo de pruebas

**Versión del protocolo:** v1 (8-dic-2026, antes de la primera ejecución). Todo cambio posterior se anota en §5 con su motivo y las pruebas que deben repetirse.
**Implementación:** `scripts/e2e/suite.py` (cada prueba tiene escrito su resultado esperado antes de ejecutar) y `scripts/e2e/run_all.py`.

## 1. Reglas comunes a todas las pruebas

- **Inicio desde el frontend:** cada prueba abre un navegador Chromium nuevo (Playwright) en `http://localhost:8080`. Las pocas llamadas que la interfaz no permite hacer (por ejemplo, una cantidad de 51 o un producto creado por un cliente) se envían **desde la misma página** con el cliente `api()` del frontend, así que pasan por la misma red, Gateway, Auth Service y cid.
- **Precondiciones comunes:** versión registrada en `registro.md`; entorno local Docker Compose con todos los servicios *healthy*; base recreada con `down -v` + `up` antes de cada corrida (datos ficticios de `db/schemas`); cuentas de cliente ficticias nuevas por corrida (`a.<run>.<vista>.<id>@prueba.cl`, `b.…`), clave de prueba `Prueba2026x`.
- **Fuentes de evidencia por prueba** (archivo `RUNxx_<vista>_Pxx.json` + capturas):
  1. **Interfaz:** captura al terminar y texto observado.
  2. **Red:** cada solicitud del navegador a `/api/v1` con método, ruta, estado, `X-Correlation-Id` enviado y recibido, `Idempotency-Key` y un extracto de la respuesta. `Authorization` se guarda como `Bearer <depurado>` y todo JWT se reemplaza.
  3. **Backend:** líneas de `docker compose logs` de gateway, auth, clients, inventory, orders, payments, delivery, notifications, graphql y pasarela que contienen el cid (o la referencia del pedido / el cid del webhook `pasarela-<pedido>-…`).
  4. **Datos:** consulta SQL directa en Oracle con el usuario del esquema, **independiente de la pantalla** que ejecutó la acción.
- **Estados:** APROBADA (el observado cumple todo el esperado), FALLIDA (alguna condición no se cumple; se anota cuál), BLOQUEADA (no se pudo ejecutar por una precondición: se anota el motivo), NO_EJECUTADA (fuera del alcance de esa vista: se anota el motivo). Un **rechazo previsto** cuenta como APROBADA si el sistema rechaza correctamente.
- **Repeticiones:** RUN01 y RUN02 (escritorio 1366×768) y RUN03 (móvil emulado Pixel 7, 412×915). Cada corrida parte del estado inicial controlado.
- **Tratamiento de intermitencias (definido antes de resumir):** una prueba se considera *aprobada de forma consistente* solo si está APROBADA en todas las corridas en que se ejecutó. Si en alguna corrida falla, se informa como **intermitente** y para el indicador "aprobación observada" cuenta como **no aprobada**. Pruebas distintas y repeticiones se cuentan por separado.
- **Rendimiento:** esta unidad **no mide rendimiento**; los tiempos que aparecen en los logs son informativos y no se sacan conclusiones de rendimiento. La caracterización de carga sigue siendo la del ADR-001 (Unidad 2).

## 2. Criterios de aceptación (observables)

| CA | Flujo / req. | Interfaz | Contrato | Efecto permitido sobre los datos |
|---|---|---|---|---|
| CA01 | F01 / R01 | La grilla muestra una tarjeta por producto | `GET /api/v1/products?size=50` → 200, arreglo JSON | Ninguno. Nº de tarjetas = filas de `INVENTORY.PRODUCTO` |
| CA02 | F02 / R02 | Tras registrarse aparece "Mis pedidos" (sesión iniciada) | `POST /clients` → 201; `POST /auth/login` → 200 con token | 1 fila `USUARIO` (rol CLIENTE) + 1 `CLIENTE` |
| CA03 | F02 / R02 | Mensaje de mayoría de edad | `POST /clients` → 422 | 0 filas para ese correo |
| CA04 | F03 / R03 | Mensaje "Credenciales inválidas" | `POST /auth/login` → 401, sin token | Solo se registra el intento (bloqueo tras 5) |
| CA05 | F03 / R03 | Vista de cliente | login 200; `GET /orders/me` → 200 tras la validación del Auth Service | Ninguno |
| CA06 | F05 / R05-R06 | El carrito muestra la referencia, el total del servidor y el botón Pagar | `POST /orders` → 201 `{id, referencia, total, estado:PENDIENTE_PAGO}` | 1 `PEDIDO` PENDIENTE_PAGO del cliente con ese total, 1 `DETALLE_PEDIDO`, reserva activa y `STOCK` −1 |
| CA07 | F07 / R07-R08 | Tras aprobar en la pasarela, el detalle muestra PAGADO | `POST /payments` → 200 con `checkoutUrl`; webhook firmado → 200 | `PEDIDO`=PAGADO; `PAGO` APROBADO por el total del pedido; 1 `VENTA`; 1 `BOLETA`; 4 `OUTBOX_EVENTO` ENVIADO |
| CA08 | F07-F09 | En un navegador nuevo, tras login, el pedido sigue PAGADO y se ve la boleta | `/orders/me` 200; GraphQL 200; `/receipts/{id}` 200 | Ninguno |
| CA09 | F07 / R07 | Volver a aprobar el mismo checkout no muestra error | webhook repetido → 200 `{duplicado:true}` | Sigue 1 PAGO APROBADO y 1 VENTA |
| CA10 | F05 / R05 | — (reintento) | 2 × `POST /orders` con la misma `Idempotency-Key` → 201 y 200 con el **mismo** id | 1 fila en `PEDIDO_IDEMPOTENCIA`; `STOCK` −1 una sola vez |
| CA11 | F05 / R05 | — | cantidad 51 → 400 | Ningún pedido |
| CA12 | RS1 | — | `GET /orders/me` sin token → 401 | La petición **no llega** a orders |
| CA13 | RS1 | La sesión vencida se cierra en el navegador | JWT bien firmado pero vencido → 401 (motivo "token expirado" en auth) | Ninguno |
| CA14 | RS2 | — | CLIENTE `POST /products` → 403 decidido por el Auth Service, sin enrutar | `PRODUCTO` sin cambios |
| CA15 | RS3 / R09 | — | Cliente B pide el pedido de A: REST 404 y GraphQL `resumenPedido=null` | No se revela la referencia de A |
| CA16 | F09 / R09 | El detalle combina estado/montos (orders) y precio/categoría actuales (inventory) | GraphQL → 200 sin `errors`; orders e inventory registran el mismo cid | Ninguno |
| CA17 | F09 | — | consulta con 31 catálogos → rechazada (costo > 150) | Ninguno |
| CA18 | F09 | Con inventory detenido, el detalle muestra el pedido **con aviso** de datos de catálogo no disponibles; al volver inventory, el aviso desaparece | GraphQL 200 con `errors` parciales | Ninguno |
| CA19 | F05 | Con orders detenido, mensaje de error comprensible; al volver orders, el mismo botón crea el pedido | 502/503 y luego 201 | Ningún pedido durante la caída |
| CA20 | F07 / R07 | — | webhook con firma falsa → 401 | Ningún pago |
| CA21 | RS4 | — | Token de Vault de orders: `DB_ORDERS_PWD` permitido; `WEBHOOK_SECRET` → 403 *permission denied* | Ninguno |
| CA22 | F07 | Aviso "El pago fue rechazado" | webhook `REJECTED` → ignorado | Pedido sigue PENDIENTE_PAGO; 0 pagos aprobados |
| CA23 | F14 / R14 | Tras 16 min el pedido impago aparece ANULADO | — (job de Oracle) | `PEDIDO`=ANULADO y `STOCK` restituido |

## 3. Escenarios de los recorridos críticos (éxito / rechazo / límite o recuperación)

| Recorrido | Éxito | Rechazo o fallo | Límite o recuperación | Por qué representan el riesgo del caso |
|---|---|---|---|---|
| C1 Catálogo | P01 | P18 (inventory caído en el detalle) | — (lectura sin estado) | Un precio o stock mal mostrado genera ventas imposibles |
| C2 Compra + pago | P06, P07, P08 | P19 (orders caído), P20 (firma falsa), P22 (pago rechazado), P11 (cantidad inválida) | P09 (webhook duplicado), P10 (doble clic), P19 (recuperación) | Es donde se mueve dinero: doble cobro, cobro sin pedido pagado o sobreventa |
| C3 Acceso protegido | P05, P16 | P12, P13, P14, P15, P04 | P17 (límite GraphQL), P21 (Vault) | Acceso a datos personales o pedidos de otro cliente |

## 4. Fichas de prueba

Formato: **Precondiciones · Procedimiento (entradas) · Resultado esperado · Verificación · Restauración.** Todas comparten las reglas de §1.

| ID | Flujo · Req · CA | Precondiciones | Procedimiento y entradas | Resultado esperado | Verificación (fuentes) | Restauración |
|---|---|---|---|---|---|---|
| P01 | F01 · R01 · CA01 | Visitante sin sesión | Abrir `productos.html` y esperar la grilla | CA01 | UI (nº tarjetas) · red (GET /products 200 + cid) · logs gateway/inventory con el cid · SQL `COUNT(*) FROM PRODUCTO` | No modifica datos |
| P02 | F02 · R02 · CA02 | Correo A nuevo | Pestaña "Crear cuenta": nombre, correo A, clave `Prueba2026x`, tel., fecha 1990-05-10, dirección, términos → enviar | CA02 | UI · red (POST /clients 201, POST /auth/login 200) · logs clients/auth · SQL USUARIO⋈CLIENTE | Reset de la corrida |
| P03 | F02 · R02 · CA03 | Correo nuevo | Igual que P02 con fecha de hace 16 años | CA03 | UI (mensaje) · red 422 · SQL 0 filas | — |
| P04 | F03 · R03 · CA04 | Cliente A existe | Login con clave `ClaveIncorrecta1` | CA04 | UI · red 401 sin token · log auth "AUTENTICACIÓN FALLIDA" | El intento fallido se cuenta para el bloqueo (1 de 5) |
| P05 | F03 · R03 · CA05 | Cliente A | Login correcto | CA05 | red · logs auth (JWT emitido) y gateway (consulta a auth → enrutado a orders) | — |
| P06 | F05 · R05-R06 · CA06 | Sesión A; producto disponible con stock > 5 (el primero por id) | Catálogo → "+ Agregar" de ese producto → carrito → distancia 1 km, confirmar +18 → "Confirmar pedido" | CA06 | UI · red (POST /orders 201, Idempotency-Key) · logs gateway/auth/orders/clients/inventory + BD · SQL PEDIDO, DETALLE_PEDIDO, STOCK antes/después, RESERVA_STOCK | Reset |
| P07 | F07 · R07-R08 · CA07 | Pedido de P06 pendiente | Mis pedidos → Ver → Pagar → pasarela → "Aprobar pago" → regreso a la tienda | CA07 | UI (chip PAGADO, captura de la pasarela) · red (POST /payments) · logs con el cid del navegador y el del webhook `pasarela-<id>-…` (gateway, payments, orders, inventory, delivery, notifications) · SQL PEDIDO, PAGO, VENTA, BOLETA, OUTBOX_EVENTO | Reset |
| P08 | F07/F09 · CA08 | P07 aprobado | **Navegador nuevo** → login A → fila del pedido → Ver → "Ver boleta" | CA08 | UI · red (orders/me, graphql, receipts) | — |
| P09 | F07 · R07 · CA09 | P07 aprobado | Abrir de nuevo el mismo checkout en la pasarela y aprobar | CA09 | logs payments "PAGO duplicado ignorado" · SQL conteos PAGO/VENTA | — |
| P10 | F05 · R05 · CA10 | Sesión A | Desde la página: 2 × POST /orders con la misma `Idempotency-Key` | CA10 | red (201 y 200, mismo id) · SQL PEDIDO_IDEMPOTENCIA y STOCK | Reset |
| P11 | F05 · R05 · CA11 | Sesión A | POST /orders con cantidad 51 | CA11 | red 400 | — |
| P12 | RS1 · CA12 | Sin sesión | GET /orders/me | CA12 | red 401 · log gateway "NO enrutado" y **ausencia** de líneas en orders | — |
| P13 | RS1 · CA13 | Sesión con JWT vencido (firmado con la clave real por la suite) | Abrir cuenta.html | CA13 | red 401 · log auth "token expirado" · sessionStorage vacío | — |
| P14 | RS2 · CA14 | Sesión A (CLIENTE) | POST /products | CA14 | red 403 · log auth "DENEGADO" + gateway "NO enrutado" · SQL conteo PRODUCTO igual | — |
| P15 | RS3 · CA15 | Pedido de A; cliente B nuevo | B: GET /orders/{idA} y GraphQL resumenPedido(idA) | CA15 | red · logs orders (404) | — |
| P16 | F09 · R09 · CA16 | P07 | Mis pedidos → Ver | CA16 | UI · red graphql 200 · logs graphql, orders e inventory con el mismo cid | — |
| P17 | F09 · CA17 | Sesión A | GraphQL con 31 alias de `catalogo(first:20)` | CA17 | red · respuesta con `errors` | — |
| P18 | F09 · CA18 (solo escritorio) | P07; inventory healthy | `docker compose stop inventory` → Ver detalle → `start inventory` → Ver detalle | CA18 | UI (aviso) · red graphql · logs graphql | inventory vuelve a healthy (la prueba lo espera) |
| P19 | F05 · CA19 (solo escritorio) | Sesión A, carrito con 1 producto | `stop orders` → Confirmar → `start orders` → Confirmar | CA19 | UI (toast) · red 502/503 y 201 · logs | orders vuelve a healthy |
| P20 | F07 · CA20 | — | POST /api/v1/payments/webhook con `X-Signature` = 64 ceros | CA20 | red 401 · log payments "webhook RECHAZADO" | — |
| P21 | RS4 · CA21 (solo escritorio) | Vault cargado | `vault kv get` con el token de orders: DB_ORDERS_PWD y WEBHOOK_SECRET | CA21 | salida de Vault (sin valores) · auditoría de Vault | — |
| P22 | F07 · CA22 | Sesión A | Comprar 1 producto → Pagar → "Rechazar" | CA22 | UI banner · SQL PEDIDO y PAGO | Reset |
| P23 | F14 · R14 · CA23 (**manual**) | Cliente con pedido PENDIENTE_PAGO | Crear un pedido, no pagarlo, esperar 16 min (jobs `JOB_EXPIRAR_PEDIDOS` y `JOB_LIBERAR_RESERVAS`) y recargar Mis pedidos | CA23: el pedido aparece ANULADO y el stock vuelve a su valor | UI · SQL PEDIDO.ESTADO y PRODUCTO.STOCK antes/después | Reset |

Las pruebas solo de escritorio (P18, P19, P21) manipulan contenedores o Vault, no la interfaz responsiva: en la vista móvil quedan NO_EJECUTADA con ese motivo.

## 5. Control de cambios del protocolo

| Versión | Fecha | Cambio | Motivo | Pruebas a repetir |
|---|---|---|---|---|
| v1 | 2026-12-08 13:20 | Versión inicial | — | — |
| v1.1 | 2026-12-08 14:15 | Correcciones de la **implementación** de la suite detectadas en ENSAYO01–03: lectura completa de la respuesta (P01), espera sin `eval` compatible con la CSP de la tienda (P04, P18), espera de la respuesta de red antes de evaluarla (todas). **P17 se endurece:** ahora exige que la consulta llegue al GraphQL (no 401/403) y sea rechazada por costo; en ENSAYO01 había "aprobado" por un 401, lo que no demostraba el límite. **Ningún criterio de aceptación se relajó.** | Los ensayos mostraron fallas del script que no eran del sistema y un falso positivo | Todas: las corridas oficiales RUN01–RUN03 se ejecutan con v1.1 |
