# Matriz de mejoras — Recuperación Evaluación 2

**Caso de negocio:** Craft & Beer (Caso 10) · **Equipo:** _completar_ · **Sección:** _completar_ · **Nota original:** _completar_
**Versión evaluada:** rama `main` del repositorio `IsraelArriagada/DesarrolloWebMovil`, carpeta `Evaluacion_2/CraftBeerBackend` (indicar el hash del commit al entregar).

## 1. Diagnóstico inicial

No contamos con la retroalimentación escrita de la evaluación, así que el diagnóstico sale de una **auditoría del código entregado** contra los criterios C1–C9. Cada brecha indica dónde estaba en la versión original.

| # | Criterio | Brecha detectada en la entrega original | Dónde | Impacto en el negocio |
|---|---|---|---|---|
| D1 | C9, C5 | El README pide `cp .env.example .env`, pero **`.env.example` no existe**. El proyecto no se puede levantar desde cero. | `README.md`, raíz del repo | Despliegue no reproducible |
| D2 | C5 | `env_file: .env` común: **los 9 contenedores reciben los 20 secretos** (Notifications conoce `JWT_SECRET` y `WEBHOOK_SECRET`). | `docker-compose.yml` | Un servicio comprometido permite fabricar tokens ADMIN o simular pagos |
| D3 | C5, C4 | Las identidades técnicas no se diferencian: los endpoints internos solo verifican "es interno". **GraphQL podía marcar pedidos como PAGADO** y reservar stock; Delivery podía leer correos y teléfonos. Las claves se comparaban con `==`. | `Shared/Middleware.cs`, `OrdersService`, `InventoryService` | Escalada de privilegios entre servicios |
| D4 | C8 | Los efectos del pago se hacían "fire-and-forget". El código mencionaba un outbox que no existía. Con Orders caído, **el job de expiración anulaba pedidos ya pagados**; con Delivery caído, **nunca se despachaba**. | `PaymentsService/Program.cs` (webhook) | Cobros sin despacho, pedidos pagados anulados |
| D5 | C8 | Crear un pedido no era atómico: la cabecera y cada ítem del detalle iban en conexiones separadas (autocommit). | `OrdersService` POST /orders | Pedidos sin detalle |
| D6 | C8 | Sin idempotencia en `POST /orders` (doble clic = 2 pedidos y doble reserva) ni en `POST /payments` (una fila PAGO pendiente por intento). | Orders, Payments | Stock bloqueado, datos basura |
| D7 | C8 | **Un cliente podía anular un pedido ya PAGADO**: quedaba cobrado y anulado, sin reembolso ni devolución de stock. | `SP_ANULAR_PEDIDO`, Orders cancel | Inconsistencia de dinero y stock |
| D8 | C1 | Errores no controlados: producto duplicado → 500, método de pago largo → 500, editar cliente inexistente → 204, cliente sin ficha → 500 al entrar, webhook firmado con JSON inválido → 500, reenvío de boleta con Clients caído → excepción. | Inventory, Payments, Clients | Contratos de error inconsistentes |
| D9 | C4 | El login revela por tiempo de respuesta si un correo existe (BCrypt solo se ejecuta si el usuario existe). | `ClientsService` /auth/login | Enumeración de usuarios |
| D10 | C9 | `HttpClient` sin timeout entre servicios (100 s por defecto). | Todos | Un servicio colgado bloquea a los demás |
| D11 | C3, C9 | Las pruebas solo cubren el camino feliz y rechazos. **No prueban persistencia tras reinicio, caídas de servicios ni identidades internas.** El script exige bash (`set -a`) y no corre en Windows. | `scripts/smoke_test.py` | Mejoras no verificables |
| D12 | C2, C7.1 | No hay diagramas ni ADR versionados junto al código. | — | Diseño no trazable |

### Priorización
1. **Integridad del dinero y del stock (D4, D7, D5, D6):** afectan directamente al negocio, porque son cobros sin despacho o pedidos pagados anulados.
2. **Seguridad entre servicios (D3, D2):** hoy un servicio comprometido controla todo.
3. **Reproducibilidad y pruebas (D1, D11):** sin esto, ninguna mejora se puede acreditar.
4. Contratos de error, enumeración y timeouts (D8, D9, D10).
5. Documentación (D12).

## 2. Matriz de mejoras y evidencias

La columna **Minuto** se completa después de grabar; los valores son los del guion (`docs/GUION_VIDEO.md`).

| Criterio | Brecha original | Mejora implementada | Evidencia | Resultado esperado | Minuto |
|---|---|---|---|---|---|
| C9 / C5 | D1 sin `.env.example` | `.env.example` + `scripts/generar_env.py` (secretos aleatorios) + `${VAR:?}` en Compose | `python scripts/generar_env.py` y `docker compose up --build` desde un clon limpio | Levanta sin editar nada; si falta un secreto, error claro | 05:30 |
| C5 | D2 todos los secretos en todos los contenedores | Secretos por servicio en `docker-compose.yml`; `Secrets.Get` acepta `_FILE` | `python scripts/verificar_secretos.py` | 8/8 servicios con exactamente sus secretos; Orders sin `WEBHOOK_SECRET`, Notifications sin `JWT_SECRET` | 06:00 |
| C5 / C4 | D3 cualquier servicio hace cualquier cosa | Identidad por servicio (`Callers`, `CalledBy`), permiso por endpoint y estado, comparación en tiempo constante | `docker compose --profile test run --rm tester` | 22/22: GraphQL → PAGADO = 403; Payments → PAGADO = autorizado | 06:45 |
| C8 | D4 efectos del pago se pierden | Outbox transaccional (`OUTBOX_EVENTO`) + worker con espera exponencial + `/admin/outbox` | `python scripts/prueba_outbox.py` (detiene Delivery y Notifications) | Pago confirmado, pedido PAGADO, despacho y boleta PENDIENTES → ENVIADOS al volver | 08:00 |
| C3 | D11 persistencia no demostrada | Prueba automatizada `down` / `up` conservando el volumen | `python scripts/prueba_persistencia.py` | Cliente, pedido PAGADO y boleta iguales tras recrear los contenedores | 10:00 |
| C8 | D6 doble clic = doble pedido | `Idempotency-Key` en `POST /orders` (tabla `PEDIDO_IDEMPOTENCIA`, insertada en la misma transacción) | `smoke_test.py` sección 10 | 201 y luego 200 con el mismo id; stock descontado una sola vez | 11:15 |
| C8 | D5 pedido no atómico | `Db.InTransactionAsync`: cabecera + detalle + clave en una transacción | Revisión de código + `smoke_test.py` (pedido con total correcto) | Todo o nada | 04:15 |
| C8 | D6 pagos pendientes duplicados | `POST /payments` reutiliza el PAGO pendiente; `SP_CONFIRMAR_PAGO` lo aprueba en vez de crear otro | `smoke_test.py` sección 5 | Segundo intento: `reutilizado: true` | 11:15 |
| C8 | D7 cliente anula pedido pagado | Cliente solo anula PENDIENTE_PAGO; el pagado lo gestiona el staff | `smoke_test.py` sección 10 | 409 para pagado, 200 para pendiente | 11:15 |
| C1 | D8 errores 500 / 204 incorrectos | Validaciones y códigos: 409 duplicado, 400 método o datos inválidos, 404 inexistente, 400 JSON inválido | `smoke_test.py` sección 10 | 409 / 400 / 404 en vez de 500 / 204 | 11:15 |
| C4 | D9 enumeración por tiempo | BCrypt contra un hash ficticio cuando el correo no existe; mismo mensaje | `smoke_test.py` sección 10 | 401 con "Credenciales inválidas" | 11:15 |
| C9 | D10 sin timeouts | Timeout de 5 s en todo `HttpClient` (`ConfigureHttpClientDefaults`) | Revisión de código (`Shared/Bootstrap.cs`) | Ninguna llamada espera más de 5 s | 02:30 |
| C9 | D11 pruebas no portables | `scripts/comun.py`: lee `.env` solo, funciona en Windows, reintenta ante 429; evidencia en archivos `.txt` | `python scripts/smoke_test.py` | 33 pruebas originales + nuevas, todas PASS | 11:15 |
| C2 / C7.1 | D12 sin diagramas ni ADR | `docs/ARQUITECTURA.md` (componentes, secuencia con outbox, estados, identidades, secretos) y 3 ADR | Mostrar en GitHub | Diagramas coherentes con el código mostrado | 05:00 |

## 3. Limitaciones pendientes (siguiente iteración)
- Las claves de servicio son secretos compartidos. El siguiente paso es **mTLS** o JWT de servicio emitidos por un componente central (ADR-002).
- El outbox entrega **al menos una vez**: en un caso extremo, el correo de la boleta puede llegar duplicado.
- Si Orders está caído más de 15 minutos, el job de expiración puede anular un pedido pagado. Queda registrado como FALLIDO en `/admin/outbox` para devolver el dinero a mano. Falta un flujo de reembolso automático.
- No hay pruebas unitarias .NET (xUnit). La cobertura actual son pruebas de integración contra el sistema real.
- gRPC no se implementó: con la demanda estimada no se justifica (ADR-003).
