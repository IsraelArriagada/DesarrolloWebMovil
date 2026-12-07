# Matriz de mejoras — Recuperación Evaluación 2

**Equipo:** S1 – XPL2 · **Caso:** Craft & Beer (Caso 10) · **Integrante:** Israel Arriagada (presentación individual)
**Nota original:** 5,1 (68,25/100) · **Base de revisión docente:** `Informe_Arquitectura_Backend_CraftBeer_BN.pdf`
**Versión evaluada:** repositorio `IsraelArriagada/DesarrolloWebMovil`, rama `main`, carpeta `Evaluacion_2/CraftBeerBackend`, commit _completar con el hash final_.

## 1. Diagnóstico inicial

### 1.1 Niveles obtenidos

| C1 | C2 | C3 | C4 | C5 | C6 | C7.1 | C7.2 | C8 | C9 |
|---|---|---|---|---|---|---|---|---|---|
| 3 | **2** | 3 | 3 | 3 | 3 | **1** | 4 | **2** | 3 |

### 1.2 Brechas señaladas en la retroalimentación
| # | Criterio | Brecha (retroalimentación docente) |
|---|---|---|
| F1 | C8 (2) | «La beta del frontend se declara estática y no integrada». Acción: «probar desde el frontend de referencia o mediante un cliente demostrativo que cubra compra y pagos». |
| F2 | C2 (2) | «El modelo UML y los límites deben reforzarse mediante fuentes editables y trazabilidad». |
| F3 | C7.1 (1) | «La decisión de analítica/gRPC requiere caracterización cuantitativa y alternativas explícitas». Acción: «completar el ADR con escenarios, umbrales y resultados originales». |
| F4 | C9 (3) | «Mejoras de arranque, como un healthcheck que espere los esquemas»; «automatizar la inicialización de Oracle»; «entregar los diagramas y el script de integración junto con la versión exacta del código». |

### 1.3 Defectos adicionales encontrados al auditar el código entregado
| # | Criterio | Defecto | Impacto en el negocio |
|---|---|---|---|
| A1 | C9, C5 | El README pedía `.env.example`, pero **no existía**; el proyecto no se levantaba desde cero. Además, `env_file` entregaba **todos los secretos a todos los contenedores**. | Despliegue no reproducible; un contenedor comprometido exponía todo |
| A2 | C8 | Los efectos del pago eran "fire-and-forget". Con Orders caído, **el job de expiración anulaba pedidos ya pagados**; con Delivery caído, **nunca se despachaba**. | Cobros sin despacho |
| A3 | C5, C4 | Los contratos internos (I01–I08) decían qué servicio llama a cada ruta, pero **el código aceptaba cualquier clave**: GraphQL podía marcar un pedido como PAGADO. | Escalada de privilegios entre servicios |
| A4 | C8 | Pedido no atómico (cabecera y detalle por separado); sin idempotencia (doble clic = 2 pedidos y doble reserva). | Pedidos sin detalle, stock bloqueado |
| A5 | C8 | **Un cliente podía anular un pedido ya PAGADO**: quedaba cobrado y anulado. | Inconsistencia de dinero y stock |
| A6 | C5 | El rate limit de Ocelot era un cupo **global** compartido entre todos los clientes. | Un cliente podía bloquear a todos |
| A7 | C1, C4 | Errores 500/204 en casos esperables (producto duplicado, método de pago largo, editar cliente inexistente); login que revelaba por tiempo si el correo existe; llamadas internas sin timeout (100 s). | Contratos de error inconsistentes |

### 1.4 Priorización
1. **C8** (nivel 2, 15 % de la nota original): integrar el frontend (F1) y asegurar la integridad del dinero y del stock (A2, A4, A5).
2. **C7.1** (nivel 1) y **C2** (nivel 2): son los niveles más bajos y se resuelven con artefactos verificables (F2, F3).
3. **C5 / C9**: seguridad entre servicios y reproducibilidad (A1, A3, A6, F4). Sin reproducibilidad, ninguna mejora se puede acreditar.
4. **C1 / C4**: contratos de error y enumeración (A7).

## 2. Matriz de mejoras y evidencias
Completa la columna **Minuto** después de grabar. Los valores sugeridos corresponden a `docs/GUION_VIDEO.md`.

| Criterio | Brecha | Mejora implementada | Evidencia | Resultado esperado | Minuto |
|---|---|---|---|---|---|
| C8 | F1 frontend estático | Frontend del caso 10 conectado al Gateway real (catálogo, registro, carrito, pedido, pago, GraphQL, boleta, panel por rol) + pasarela de prueba con webhook firmado | Recorrido en http://localhost:8080 | Compra pagada de punta a punta; pedido PAGADO con boleta | 06:00 |
| C8 | A2 pagos que pierden efectos | Outbox transaccional + worker con reintentos + `GET /admin/outbox` (ADR-002) | `python scripts/prueba_outbox.py`; T80, T82 | Con Delivery y Notifications caídos, el pago se confirma; despacho y boleta pasan de PENDIENTES a ENVIADOS al volver | 09:45 |
| C8 | A4 idempotencia / atomicidad | Transacción del pedido; `Idempotency-Key` (enviada por el frontend); pago pendiente reutilizado | T73–T78 | Mismo pedido con 201 y luego 200; stock descontado una vez | 12:00 |
| C8 | A5 anulación de pedido pagado | Solo se anula PENDIENTE_PAGO desde la cuenta del cliente | T81 + botón oculto en "Mis pedidos" | 409 con un pedido pagado | 12:00 |
| C2 | F2 UML sin fuentes editables | 4 diagramas Mermaid (+ SVG) en `docs/uml/`; la secuencia de compra se actualizó con el outbox; límites, cardinalidades y trazabilidad (`02`, `07`, `08`) | Mostrar `docs/uml/*.mmd` y su SVG | Diagramas coherentes con el código mostrado | 04:20 |
| C7.1 | F3 ADR sin datos | ADR-001 con demanda cuantificada, 3 + 3 alternativas, umbrales p95 y `scripts/load_test.py` | `python scripts/load_test.py` → tabla pegada en ADR-001 §5 | p50/p95/p99, throughput y errores medidos en el despliegue real | 12:45 |
| C9 | F4 arranque frágil | Oracle healthy solo con el marcador `SCHEMAS_READY`; healthcheck `/health` en cada servicio; `depends_on: service_healthy` en cadena | `docker compose ps` | Todo healthy, sin servicios arrancando antes que sus tablas | 05:15 |
| C9 / C5 | A1 sin `.env.example`, todos los secretos en todos los contenedores | `scripts/gen_secrets.py` + Docker secrets por contenedor + red `backend` interna + única entrada :8080 | `python scripts/verificar_secretos.py`; T02, T03 | Cada contenedor monta solo sus secretos; Gateway y Oracle no publicados | 05:30 |
| C5 / C4 | A3 cualquier servicio hace cualquier cosa | Identidad por servicio, permiso por endpoint y por estado, comparación en tiempo constante (ADR-003) | `docker compose --profile test run --rm tester` | 22/22: GraphQL → PAGADO = 403; Payments → PAGADO = autorizado | 09:00 |
| C5 | A6 rate limit global | Límite por IP real (nginx `X-Real-IP` → `ClientIdHeader`) | T62 | 429 al superar 10 req/s | 12:00 |
| C3 | Persistencia tras reinicio | T68/T69 (reinicio de servicios) + `docker compose down`/`up` completo | `python scripts/prueba_persistencia.py` | Cliente, pedido PAGADO y boleta intactos | 10:45 |
| C1 / C4 | A7 errores y enumeración | Validaciones y códigos correctos; login sin enumeración; timeout de 5 s | T72, T76, T77, T79, T84, T85 | 400/404/409 en vez de 500/204 | 12:00 |
| C1 | Contratos y trazabilidad | Catálogo S01–S22, G01–G02, I01–I08 con errores y ejemplos; matriz requisito → prueba | `docs/01`, `docs/07` | Cada requisito con su prueba | 04:20 |
| C6 / C9 | **Defecto encontrado al compilar:** el GraphQL Gateway no compilaba (`[GraphQLComplexity]` no existe en HotChocolate 13.9) | Se quitó el atributo; el límite global de complejidad se mantiene | `docker compose up --build`; T48 | Gateway GraphQL compila y rechaza consultas costosas | 12:00 |
| C9 | Pruebas de la versión exacta | `smoke_test.py --resiliencia`: **85 pruebas** con ID y commit de git en la evidencia | `evidencia/smoke_*_resiliencia.txt` | 85/85 PASS | 12:00 |

## 3. Limitaciones pendientes (siguiente iteración)
- Las claves de servicio siguen siendo secretos compartidos; falta **mTLS** entre servicios y TLS en `web` (ADR-003, `docs/05`).
- El outbox entrega **al menos una vez**: en un caso extremo, la boleta por correo puede duplicarse. Tampoco hay reembolso automático: un pedido pagado y luego anulado por el job (Orders caído más de 15 minutos) queda FALLIDO en `/admin/outbox` para gestión manual.
- No hay pruebas unitarias .NET (xUnit); la cobertura actual es de integración contra el sistema real.
- gRPC no se implementa porque la demanda medida no lo justifica (ADR-001).
