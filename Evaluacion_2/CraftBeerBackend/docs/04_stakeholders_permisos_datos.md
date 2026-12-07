# Módulos 4 y 7 — Stakeholders, permisos HTTP y datos sensibles

## Registro de stakeholders

| Stakeholder | Interés | Rol asociado | Uso de la información |
|---|---|---|---|
| Visitante | Ver el catálogo y los precios | (anónimo) | Lee el catálogo público |
| Cliente mayor de edad | Comprar, pagar, seguir y anular pedidos | CLIENTE | Opera sobre **sus propios** recursos |
| Administrador | Catálogo, stock, despacho y ventas | ADMIN | Opera sobre todos los recursos de negocio |
| Cajero / atención | Consultar pedidos y boletas, reenviar boletas | CAJERO | Lectura de pedidos y reenvío |
| Despachador | Preparar y entregar, verificar la edad | DESPACHO | Cola de despacho y sus estados |
| Dueño | Resultados del negocio | DUENO | Reporte de ventas y consulta de pedidos (sin modificar) |
| Proveedor de pagos | Notificar el resultado de los cobros | Identidad técnica (HMAC) | Solo `POST /payments/webhook` |
| Microservicios internos | Colaborar entre sí | Identidades técnicas `SVC_*_KEY`, `GATEWAY_INTERNAL_TOKEN` | Rutas internas I01–I08 |
| SII / fiscalización | Respaldo tributario de las ventas | **Sin permisos operativos** | Recibe las boletas a través del proceso contable del dueño (exportando el reporte S17) |
| Autoridad (Ley 19.925) | Que no se venda alcohol a menores | **Sin permisos operativos** | Evidencia: `FECHA_NACIMIENTO` al registrarse y `EDAD_VERIFICADA` al entregar |
| Proveedor de cerveza o insumos | Reposición | **Sin permisos operativos** | El administrador le comunica el stock fuera del sistema |

## Matriz de permisos (ruta, verbo y condición)

Dónde se verifica: **GW** = Gateway (JWT válido + `RouteClaimsRequirement`); **SVC** = microservicio (`InRole` + propiedad). Ninguna regla depende de ocultar botones en el frontend.

| Rol / identidad | ID | Ruta | Verbo | Decisión | Alcance y condición | Lugar |
|---|---|---|---|---|---|---|
| Anónimo | S01, S20 | /products, /products/{id} | GET | Permitido | Campos de catálogo | GW (ruta pública) |
| Anónimo | S02, S04 | /auth/login, /clients | POST | Permitido | 10/min por IP; registro solo +18 | GW + SVC |
| Anónimo | S05… | rutas protegidas | * | Denegado | 401 | GW |
| CLIENTE | S03, S11 | /clients/me, /clients/{id} | GET, PUT | Permitido | Solo si `id == sub` | SVC |
| CLIENTE | S05 | /orders | POST | Permitido | Cliente elegible (edad y activo) | SVC |
| CLIENTE | S06, S07 | /orders/me, /orders/{id} | GET | Permitido | Solo pedidos propios; el ajeno da 404 | SVC |
| CLIENTE | S12 | /orders/{id}/cancel | PATCH | Permitido | Propio y estado anulable | SVC |
| CLIENTE | S08 | /payments | POST | Permitido | Pedido propio en `PENDIENTE_PAGO` | SVC |
| CLIENTE | S09 | /receipts/{id} | GET | Permitido | Boleta propia | SVC |
| CLIENTE | S13–S15 | /products… | POST, PUT, PATCH | **Denegado** | 403 | SVC |
| CLIENTE | S17, S18, S19 | reportes, despacho | GET, PATCH | **Denegado** | 403 | SVC |
| ADMIN | S13–S15 | /products… | POST, PUT, PATCH | Permitido | — | GW (rol) + SVC |
| ADMIN | S07, S09, S16, S17, S18, S19, S21 | — | GET, POST, PATCH | Permitido | Todos los recursos | SVC |
| CAJERO | S07, S09, S16, S21 | — | GET, POST | Permitido | Lectura de pedidos y clientes; reenvío de boleta | SVC |
| CAJERO | S17, S13–S15, S19 | — | — | Denegado | 403 | SVC |
| DESPACHO | S18, S19 | /dispatch-orders… | GET, PATCH | Permitido | Transiciones válidas; `ENTREGADO` exige `edadVerificada` | SVC |
| DUENO | S17, S07, S09 | — | GET | Permitido | Solo lectura | SVC |
| Proveedor de pago | S10 | /payments/webhook | POST | Permitido | Firma HMAC válida y monto igual al total | SVC |
| Servicios internos | I01–I08 | rutas internas | varios | Permitido | Solo con su `X-Service-Key` | SVC (`GatewayTrustMiddleware` + `IsInternal`) |
| Navegador → ruta interna | I0x | p. ej. /stock/reservations | * | **Denegado** | No hay ruta en el Gateway (404); si se alcanzara, `IsInternal` responde 403 | GW + SVC |

**Anular frente a eliminar:** no se expone `DELETE` de pedidos ni de productos. Una anulación cambia el estado a `ANULADO` y guarda el motivo; el registro, el detalle y la boleta, si existe, se conservan.

## Módulo 7 — Clasificación y protección de datos

Las retenciones de la última columna son la **política propuesta**. La eliminación o anonimización automática todavía no está implementada (queda como trabajo futuro).

| Dato o credencial | Finalidad | Clasificación | Custodio | Roles autorizados | En el frontend | Protección | Retención |
|---|---|---|---|---|---|---|---|
| Nombre, precio y stock del producto | Catálogo | Público | inventory | Todos | Visible | — | Indefinida |
| Correo | Login y envío de boletas | Personal | clients | El dueño (login); servicios vía I01 | Solo lo escribe | Nunca se devuelve en PerfilDTO ni en el log | Mientras la cuenta esté activa |
| Contraseña | Autenticación | **Credencial** | clients | Nadie | Campo `password` | **BCrypt costo 12 con sal**; nunca se devuelve ni se registra | Hash hasta el cambio |
| Fecha de nacimiento | Cumplir la Ley 19.925 | Personal sensible por contexto | clients | Nadie la consulta; solo se usa para `elegible` | Solo al registrarse | No sale en ningún DTO; I01 entrega solo `elegible` | Mientras la cuenta esté activa |
| Teléfono y dirección | Entrega | Personal | clients, orders, delivery | El dueño, staff y DESPACHO (su orden) | Perfil y checkout | Propiedad verificada; no aparece en el catálogo ni en GraphQL público | Dirección del pedido: 6 años (respaldo tributario) |
| Historial de pedidos | Seguimiento | Personal | orders | El dueño y staff | Mis pedidos | `GET /orders/{id}` ajeno → 404 | 6 años |
| JWT de sesión | Sesión | Credencial del usuario | Navegador (sessionStorage) | El usuario | No es visible | 30 min, HS256, se valida firma, iss, aud y expiración; se borra al salir | 30 min |
| `WEBHOOK_SECRET`, `JWT_SECRET`, `SVC_*`, `DB_*` | Integración | **Secretos de integración** | Docker secrets por contenedor | Solo el contenedor que lo usa | **Nunca** | Ver `05_rutas_y_secretos.md` | Hasta la rotación |
| Datos de la tarjeta | Cobro | — | **Proveedor de pago** | — | Solo en la página del proveedor | No pasan por el backend | — |

**Decisión sobre secretos del cliente: NO.** El sistema no guarda secretos asociados al cliente: no hay tarjetas ni tokens de pago reutilizables, porque el cobro ocurre en el proveedor. El backend solo guarda el hash de la contraseña (es una credencial, no un secreto recuperable) y el `txId` del proveedor, que no permite operar la cuenta del comercio.

**Recorrido de un dato restringido (dirección de entrega):** se escribe en el registro o el checkout (P03/P02) → viaja por HTTPS en producción (en local, HTTP dentro de la máquina; ver la limitación de TLS en `05_rutas_y_secretos.md`) → el Gateway verifica el JWT → orders lo guarda en `PEDIDO.DIRECCION_ENTREGA` → al pagarse, payments lo copia a `ORDEN_DESPACHO` (delivery) → solo lo ven el dueño, ADMIN, CAJERO y DESPACHO → según la política propuesta, se conserva 6 años como respaldo de la venta y luego se anonimiza (aún no automatizado). Los logs solo registran el método, la ruta y el correlation-id, nunca el cuerpo.

## Casos de validación (se ejecutan en `scripts/smoke_test.py`)

| Caso | Entrada / identidad | Esperado | Verifica | Prueba |
|---|---|---|---|---|
| Acceso anónimo al catálogo | sin token | 200 | GW | T15 |
| Operación protegida sin sesión | POST /orders sin token | 401 | GW | T12 |
| JWT falsificado | firma inválida | 401 | GW | T14 |
| Administración desde un rol sin permiso | CLIENTE: POST /products | 403 | SVC | T52 |
| Pedido ajeno | token B → pedido de A | 404 sin datos | orders | T19 |
| Suplantar rol con cabeceras | `X-User-Role: ADMIN` | 403 | GW descarta + SVC | T13, T20 |
| Acceso directo al backend | puertos 5000/1521; ruta interna vía GW | cerrado / 404 / 403 | red + GW + SVC | T02, T03, T05, T06 |
| Confirmar pago con datos alterados | webhook con otro monto; webhook sin firma | 422 / 401 | payments | T29, T31 |
| Precio alterado desde el frontend | `precioUnitario: 1` en el body | se ignora (total 3990) | orders | T17 |
