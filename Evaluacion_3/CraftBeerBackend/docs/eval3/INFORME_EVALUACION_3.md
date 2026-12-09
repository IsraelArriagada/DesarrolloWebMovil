# Informe — Evaluación de la Unidad 3: integración frontend–backend y validación basada en evidencias

**Caso:** Craft & Beer (Caso 10) · **Autor:** Israel Arriagada (trabajo individual, equipo S1 – XPL2)
**Repositorio:** `IsraelArriagada/DesarrolloWebMovil`, rama `evaluacion-3`, carpeta `Evaluacion_3/CraftBeerBackend`
**Versión final evaluada (sistema):** commit `0da91aa` · **Fecha de las ejecuciones:** 8-dic-2026, UTC−03:00
**Entorno:** Docker Desktop 29.9.3 (WSL2, 6 CPU / 7 GB) en Windows 11; navegador Chromium 159 (Playwright)

> Regla seguida en todo el informe: **requisito → criterio → prueba → ejecución → evidencia → conclusión.** Cada afirmación remite a un archivo de `evidencia/`. Lo que no se probó se declara como no demostrado.

---

## 1. Caso, alcance y línea base

Craft & Beer vende cerveza artesanal en línea con despacho local, venta solo a mayores de 18 años y pago por pasarela. La Unidad 2 dejó un backend de microservicios .NET 8 con Oracle, API Gateway (Ocelot), GraphQL Gateway, identidades técnicas entre servicios y un outbox de pagos, más un frontend responsivo ya conectado a la API.

**Lo que faltaba para la Unidad 3** (línea base `9b8a981`, detalle en [`01_linea_base_y_alcance.md`](01_linea_base_y_alcance.md)):
- No había un **Auth Service** separado: `clients` emitía el JWT y el Gateway lo validaba con una clave compartida.
- No había un **administrador de secretos**: los secretos se entregaban como archivos de Docker.
- No había forma de unir una acción de la pantalla con lo que ocurría en cada contenedor.
- Las pruebas atacaban la API directamente y **no partían del frontend**.

**Alcance:** los 14 requisitos del caso (R01–R14) y 4 requisitos transversales de seguridad (RS1–RS4), con 13 flujos inventariados y riesgo clasificado. Se eligieron tres **recorridos críticos** para la validación profunda:

| Recorrido | Qué cubre | Subsistemas |
|---|---|---|
| **C1 Catálogo** | Lectura | inventory |
| **C2 Compra + pago + persistencia** | Cambio persistente de estado y dinero | orders, inventory, clients, payments (+ delivery y notifications por outbox) |
| **C3 Acceso protegido** | Sin sesión, sesión expirada, rol sin permiso, recurso ajeno, GraphQL | auth, clients, orders, GraphQL |

**Componentes reales y dobles de prueba.** Son reales los 13 contenedores propios: web, Gateway, Auth, Vault, GraphQL, 6 servicios y Oracle. Hay dos dobles declarados: la **pasarela de pago** (`PasarelaPrueba`, mismo contrato de redirección y webhook HMAC que Servipag/Webpay) y el **correo** (`MAIL_PROVIDER=fake`). En consecuencia, las conclusiones de pago se limitan al contrato simulado y no demuestran interoperabilidad con el proveedor real.

**Analítica y gRPC:** se mantiene la decisión del ADR-001 de no usarlos. El reporte de ventas es una consulta agregada sobre ~55.000 filas al año; no hay requisito de *streaming* y los mensajes son de menos de 2 KB a ~3 req/s en el peak.

## 2. Cambios de arquitectura y su motivo

| Cambio | Motivo | Evidencia de que opera |
|---|---|---|
| **Auth Service** (`auth`): emite el JWT y, **antes de que el Gateway enrute** cualquier ruta protegida, valida el token (firma, emisor, audiencia, expiración) y aplica la política de roles | La consigna exige un Auth Service real; un solo dueño de `JWT_SECRET`; la autorización queda en un solo lugar | Log de `auth`: `VALIDACIÓN: token válido … AUTORIZACIÓN POST /api/v1/orders -> PERMITIDO` (RUN01 P06/P07) |
| **Gateway** con `AuthServiceHandler`: falla cerrado (401/403 **sin enrutar**) | El Gateway ya no tiene la clave de firma | Gateway: `GW -> 401 NO enrutado …` (P12–P14) |
| **HashiCorp Vault**: 15 secretos, **9 políticas y 9 tokens** (uno por servicio), auditoría | La consigna exige un *secret manager*; el mínimo privilegio se puede verificar | `arranque_secretos.log`; P21; `secretos.txt` 67/67 |
| **Identificador de correlación** (`X-Correlation-Id`) creado en el navegador y presente en cada línea de log | Unir pantalla → red → Gateway → Auth → servicio → BD | Todos los `RUNxx_*_Pxx.json` |
| **Logs de verificación de secretos y de persistencia** en cada servicio | Demostrar internamente qué se permitió, qué se rechazó y qué se leyó o escribió en Oracle, sin mostrar valores | `logs_completos/*.log` |

Decisión documentada en [`../adr/ADR-004-auth-service-y-vault.md`](../adr/ADR-004-auth-service-y-vault.md). Diagramas en [`03_recorrido_solicitudes.md`](03_recorrido_solicitudes.md).

## 3. Criterios y protocolos

Antes de ejecutar se definieron **23 criterios de aceptación observables** (CA01–CA23) y **23 fichas de prueba** (P01–P23), con precondiciones, entradas, resultado esperado, fuentes de verificación y restauración ([`02_criterios_y_protocolo.md`](02_criterios_y_protocolo.md)). Cada recorrido crítico tiene escenarios de éxito, de rechazo o fallo y de límite o recuperación.

La verificación de datos es **independiente de la pantalla**: consulta SQL directa en Oracle con el usuario de cada esquema.

**No se miden objetivos de rendimiento** en esta unidad, por lo que no hay conclusiones de rendimiento.

**Control de cambios del protocolo:** v1 → v1.1. Se corrigió solo la implementación de la suite y se **endureció** P17, que en el primer ensayo había "aprobado" por un 401 que no demostraba el límite de GraphQL. Ningún criterio se relajó.

## 4. Estrategia incremental

Se integró por incrementos (bitácora en [`04_bitacora_e_incidencias.md`](04_bitacora_e_incidencias.md)): Auth Service, Vault y correlación (I1–I3) → suite E2E (I4) → primer arranque (I5) → tres ensayos que detectaron defectos (I6–I10) → versión final y corridas oficiales (I11–I12) → revisión de credenciales (I13) → regresión (I14).

Toda prueba E2E **parte del frontend** en un navegador real. Las pocas entradas que la interfaz no permite (por ejemplo, cantidad 51 o un producto creado por un cliente) se envían desde la misma página con el cliente `api()` del frontend, así que recorren la misma cadena.

## 5. Resultados

### 5.1 Ejecuciones oficiales (versión `0da91aa`, cada una desde un estado inicial controlado: `down -v` + `up`)

| Corrida | Vista | Viewport | Aprobadas | Fallidas | Bloqueadas | No ejecutadas |
|---|---|---|---|---|---|---|
| RUN01 | Escritorio | 1366×768 | 22 | 0 | 0 | 0 |
| RUN02 | Escritorio | 1366×768 | 22 | 0 | 0 | 0 |
| RUN03 | Móvil **emulado** (Pixel 7) | 412×839 | 19 | 0 | 0 | 3 (P18, P19, P21: manipulan contenedores o Vault, no la interfaz) |

En total hubo **66 ejecuciones: 63 aprobadas y 3 no ejecutadas por diseño.** Las 22 pruebas distintas automatizadas se aprobaron de forma consistente en todas las corridas en que se ejecutaron, sin resultados intermitentes. Detalle por prueba en [`05_resultados_generados.md`](05_resultados_generados.md); fichas de ejecución en `evidencia/eval3/RUN0x/registro.md`.

**Regresión por API sobre el mismo sistema:** smoke 85/85, identidades técnicas 22/22, secretos en Vault 67/67 y outbox con servicios caídos 10/10.

### 5.2 Ejemplo de cadena probatoria completa (RUN01, P07: pagar un pedido)

| Eslabón | Evidencia (archivo `evidencia/eval3/RUN01/RUN01_escritorio_P07.json` y capturas) |
|---|---|
| Interfaz | Captura de la pasarela (`…_P07_pasarela.png`) y del detalle con el estado **PAGADO** (`…_P07_pantalla.png`) |
| Red | `POST /api/v1/payments → 200`, `X-Correlation-Id: web-a1953218019f` |
| Gateway → Auth | `GW AUTH: consulta a Auth Service … autorización PERMITIDA` · `GW -> ENRUTADO a POST http://payments:8080/payments` |
| Auth Service | `VALIDACIÓN: token válido … AUTORIZACIÓN POST /api/v1/payments -> PERMITIDO (… requiere CLIENTE)` |
| Backend + secretos | payments: `SECRETOS: PERMITIDO POST /payments: X-Gateway-Token = GATEWAY_INTERNAL_TOKEN (Vault)`; webhook `cid=pasarela-1-289196C8`: `SECRETOS: webhook ACEPTADO: firma HMAC-SHA256 verificada con WEBHOOK_SECRET (Vault)`; orders: `SECRETOS: PERMITIDO PATCH /orders/1/status: X-Service-Key = SVC_PAYMENTS_KEY` |
| Persistencia (log) | `BD PAYMENTS MODIFICACIÓN: INSERT INTO PAGO … 1 fila(s)` · `BD PAYMENTS [tx] PROCEDIMIENTO: SP_CONFIRMAR_PAGO` · `BD ORDERS MODIFICACIÓN: UPDATE PEDIDO SET ESTADO=… 1 fila(s), COMMIT` · `PEDIDO 1: PENDIENTE_PAGO -> PAGADO (fijado por el servicio 'payments')` |
| Persistencia (SQL independiente) | `PEDIDO.ESTADO=PAGADO`, `PAGO` APROBADO por 3.990, 1 `VENTA`, `BOLETA B-00001000` y 4 efectos de `OUTBOX_EVENTO` en ENVIADO |
| Conclusión | CA07 cumplido en RUN01, RUN02 y RUN03. **No demuestra** interoperabilidad con el proveedor real (pasarela = doble de prueba) |

### 5.3 Indicadores (definidos en la pauta)

| Indicador | Cálculo | Valor | Cuidado de interpretación |
|---|---|---|---|
| Cobertura del diseño | Requisitos con criterios y pruebas definidos / requisitos en alcance | 18/18 = **100 %** | Mide planificación. R04, R10, R12 y R13 heredan sus criterios de las aserciones de la regresión de la Unidad 2 |
| Ejecución del plan | Pruebas distintas con resultado aprobado o fallido / pruebas planificadas | 22/23 = **95,7 %** | No ejecutada: P23 (expiración, manual, 16 min). Bloqueadas: 0 |
| Aprobación observada | Distintas aprobadas de forma consistente / distintas ejecutadas | 22/22 = **100 %** | 66 ejecuciones (63 aprobadas, 3 no ejecutadas por diseño en móvil). Intermitentes: 0 |
| Logro demostrado | Requisitos con criterios cumplidos y evidencia suficiente / requisitos en alcance | 10/18 = **55,6 %** | 7 requisitos están **parcialmente** demostrados (solo por API o con dobles de prueba) y 1 **no demostrado** (R14). Un requisito parcial no cuenta |

Los porcentajes **no equivalen a probabilidad de éxito en producción**.

### 5.4 Matriz de conclusiones por requisito

Matriz editable completa (requisito, flujo, pantalla, rol, servicio, criterio, prueba, ejecución, evidencia, conclusión, límite, riesgo y próxima acción): [`matriz_trazabilidad.csv`](matriz_trazabilidad.csv).

| Conclusión | Requisitos |
|---|---|
| **Demostrada en el entorno evaluado** | R01, R02, R03, R05, R07 (contra el contrato simulado), R09, RS1, RS2, RS3, RS4 (Vault en modo dev) |
| **Parcialmente demostrada** | R04, R06, R08, R10, R11, R12, R13: comprobadas por API en la regresión, pero sin un recorrido iniciado desde la interfaz en esta unidad, o con un doble de prueba (correo) |
| **No demostrada** | R14 (expiración de impagos): P23 planificada y no ejecutada |

## 6. Incidencias y correcciones

Los ensayos encontraron **tres defectos reales de integración**; los tres se corrigieron y se revalidaron en las corridas oficiales:

| ID | Defecto | Causa confirmada | Corrección | Revalidación |
|---|---|---|---|---|
| INC-01 | Toda ruta protegida respondía 401 | El Gateway enviaba la consulta al Auth Service *chunked* y el Auth Service leía el cuerpo vacío | Cuerpo con `Content-Length` y soporte *chunked* | ENSAYO02 y RUN01–03 |
| INC-02 | 401 intermitente con peticiones simultáneas (expulsaba a usuarios válidos) | HTTP/1.0 del Auth Service y reutilización de una conexión cerrada | Keep-alive y un reintento solo ante errores de transporte | ENSAYO03 y RUN01–03 (P15) |
| INC-03 | Detalle eternamente en "Cargando…" con inventory caído | Campo GraphQL no anulable que propagaba el `null`, y una pantalla que no lo toleraba | `producto` anulable y aviso de datos parciales | ENSAYO03 y RUN01–02 (P18) |
| INC-04 | Token raíz de Vault en logs de evidencia | Vault en modo dev lo imprime al arrancar | Depuración obligatoria y revisión de toda la carpeta | 0 valores secretos en `evidencia/` |
| INC-05 | Textos inexactos en el log del Gateway (webhook "vía nginx") | Texto fijo | **Abierta** (baja): no se cambió el sistema después de las corridas oficiales | — |
| INC-06 | La línea `GW AUTH` del Gateway no lleva cid | La autenticación corre antes del middleware que fija el cid | **Abierta** (baja): `ver_cadena.py` la asocia por posición; corrección pendiente | — |

Los registros originales con fallas (ENSAYO01: 7/22, ENSAYO02: 20/22, ENSAYO03: 21/22) se conservan sin modificar y **no se suman** a los resultados de la versión final.

## 7. Amenazas a la validez

- **Datos pequeños y sintéticos:** 7 productos y cuentas ficticias creadas por la suite.
- **Móvil emulado** (Pixel 7 en Chromium): no se probaron dispositivos físicos ni Safari/WebKit.
- **Dobles de prueba:** la pasarela de pago y el correo.
- **Entorno local:** sin TLS, una sola máquina, Vault en modo dev.
- **Observador que implementó el flujo:** la misma persona construyó y probó. Se mitiga con criterios escritos antes de ejecutar, una suite automatizada que decide por sí misma, verificación SQL independiente y registros originales conservados.
- **Pruebas no ejecutadas o fuera de la interfaz:** P23 no se ejecutó; R04, R10–R13 se probaron solo por API.
- **Sin pruebas de rendimiento ni de concurrencia masiva** contra el Auth Service (la llamada adicional por petición no se midió).

## 8. Conclusiones

**Por recorrido crítico:**
- **C1 Catálogo:** en las tres corridas, la pantalla mostró exactamente los productos de `INVENTORY.PRODUCTO` (7 = 7) a través del Gateway. Con inventory caído, el detalle del pedido advierte los datos faltantes en vez de presentarlos como completos, y se recupera cuando inventory vuelve.
- **C2 Compra y pago:** se verificó en RUN01–RUN03 que un pedido creado desde el carrito queda en ORDERS con el total calculado por el servidor y el stock reservado. Al aprobar en la pasarela de prueba, el pedido pasa a PAGADO con un pago aprobado, una venta, una boleta y los cuatro efectos del outbox entregados, y el estado persiste en una sesión nueva. Reintentar la compra o el webhook no duplica pedidos, pagos ni ventas, y una firma falsa se rechaza. **No se probó** el proveedor real ni concurrencia masiva.
- **C3 Acceso protegido:** el Gateway no enrutó ninguna petición sin sesión, con sesión vencida o con un rol no autorizado: lo decidió el Auth Service antes del enrutamiento. Un cliente no puede leer el pedido de otro ni por REST ni por GraphQL. Cada servicio lee de Vault solo sus secretos y uno ajeno es denegado. Esto respalda los controles probados; **no** permite concluir que el sistema sea "totalmente seguro".

**Conclusión global:** en el entorno local evaluado (versión `0da91aa`), la aplicación integra realmente frontend, API Gateway, Auth Service, Vault, GraphQL Gateway y los subsistemas inventory, orders, clients y payments (además de delivery y notifications), con persistencia en Oracle verificada de forma independiente. Los 10 requisitos demostrados tienen cadena completa de evidencias. Quedan 7 requisitos parcialmente demostrados y uno no demostrado, por lo que el sistema **no se declara listo para producción**.

**Acciones pendientes, por riesgo:**
1. Probar el pago contra el *sandbox* del proveedor real (R07): riesgo medio.
2. Ejecutar P23 (R14): riesgo medio.
3. Llevar Vault a producción (raft, TLS, AppRole) y TLS/mTLS entre servicios (ADR-004).
4. Agregar recorridos E2E para R04, R06 (tarifa), R10, R11, R12 y R13.
5. Medir el costo de la validación por petición en el Auth Service.
6. Corregir INC-05.

## 9. Reproducción

```text
LEVANTAR_SISTEMA.cmd      (o: python scripts/eval3.py up)          → 13 servicios healthy en http://localhost:8080
EJECUTAR_PRUEBAS.cmd      (o: python scripts/e2e/run_all.py)       → RUN escritorio ×2 + móvil, cada uno desde estado inicial
REGRESION.cmd             → smoke 85, identidades 22, secretos 67, outbox 10 y depuración de evidencia
python scripts/e2e/consolidar.py                                   → conteos e indicadores
python scripts/eval3.py reset                                       → volver al estado inicial (borra la base)
```
Requisitos: Docker Desktop y Python 3.10+. Para las pruebas E2E: `pip install playwright` y `python -m playwright install chromium`. No hay credenciales reales en el repositorio; `scripts/gen_secrets.py` las genera localmente.

**Índice de evidencias:** [`../../evidencia/INDICE.md`](../../evidencia/INDICE.md).
