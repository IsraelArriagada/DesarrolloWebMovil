# Craft & Beer (Caso 10) — Evaluación 3: integración frontend–backend validada con evidencias

> **Entrega de la Unidad 3.** Informe: [`docs/eval3/INFORME_EVALUACION_3.md`](docs/eval3/INFORME_EVALUACION_3.md) ·
> Matriz de trazabilidad: [`docs/eval3/matriz_trazabilidad.csv`](docs/eval3/matriz_trazabilidad.csv) ·
> Evidencias: [`evidencia/INDICE.md`](evidencia/INDICE.md) · Guion del video: [`docs/eval3/GUION_VIDEO_EVAL3.md`](docs/eval3/GUION_VIDEO_EVAL3.md)

| Documento | Etapa |
|---|---|
| [`docs/eval3/01_linea_base_y_alcance.md`](docs/eval3/01_linea_base_y_alcance.md) | 1 · Línea base, inventario de flujos y riesgo, componentes reales/dobles, ficha del entorno |
| [`docs/eval3/02_criterios_y_protocolo.md`](docs/eval3/02_criterios_y_protocolo.md) | 2 · Criterios CA01–CA23 y fichas P01–P23 |
| [`docs/eval3/03_recorrido_solicitudes.md`](docs/eval3/03_recorrido_solicitudes.md) | Diagrama actualizado del recorrido de las solicitudes |
| [`docs/eval3/04_bitacora_e_incidencias.md`](docs/eval3/04_bitacora_e_incidencias.md) | 3 y 5 · Bitácora de integración, incidencias INC-01…05 y revalidación |
| [`docs/eval3/05_resultados_generados.md`](docs/eval3/05_resultados_generados.md) | 4 y 6 · Resultados por corrida y por prueba, indicadores |
| [`docs/adr/ADR-004-auth-service-y-vault.md`](docs/adr/ADR-004-auth-service-y-vault.md) | Decisión: Auth Service separado y HashiCorp Vault |

**Resultado (versión `0da91aa`):** 22 pruebas E2E desde el navegador × (2 corridas de escritorio + 1 móvil emulada) = 63/63 ejecuciones aprobadas (3 no ejecutadas por diseño en móvil); regresión por API 85/85; identidades 22/22; secretos en Vault 67/67; outbox 10/10. Logro demostrado: 10/18 requisitos (7 parciales, 1 no demostrado). Ver límites en el informe.

## Arranque rápido (Windows)
`LEVANTAR_SISTEMA.cmd` → `EJECUTAR_PRUEBAS.cmd` → `REGRESION.cmd` (Docker Desktop abierto). Equivalentes multiplataforma: `python scripts/eval3.py up`, `python scripts/e2e/run_all.py`.
Para la demostración: `python scripts/ver_cadena.py <cid>` (logs de una acción en todos los contenedores) y `python scripts/ver_bd.py <PED-…>` (estado en Oracle).

## Cambios de la Unidad 3 respecto de la Unidad 2
- **Auth Service** (`AuthService/`): emite el JWT y valida/autoriza cada ruta protegida **antes** de que el Gateway enrute.
- **HashiCorp Vault** (`vault/`): administrador de secretos con una política y un token por servicio, y auditoría.
- **Correlación de extremo a extremo** (`X-Correlation-Id` desde el navegador) y logs de verificación de secretos y de persistencia en cada servicio.
- Suite E2E con Playwright (`scripts/e2e/`) y verificación SQL independiente.

---

*Lo que sigue es el README heredado de la Unidad 2 (sigue vigente salvo lo indicado arriba: secretos vía Vault y login vía Auth Service).*

# Craft & Beer (Caso 10) — Backend seguro completo + frontend integrado

Microservicios .NET 8 con Oracle 21c XE, API Gateway (Ocelot), GraphQL Gateway privado (HotChocolate), frontend responsivo del caso 10 conectado a las APIs reales y una pasarela de pago de prueba.

## Requisitos
Docker Desktop (o Docker Engine con Compose v2) y Python 3.10 o superior (solo para los scripts; sin paquetes externos). No hace falta instalar .NET ni Oracle.

## Arranque (Windows, macOS o Linux)
```bash
python scripts/gen_secrets.py        # 1 vez: crea ./secrets/* (un archivo por secreto) y .env. No se versionan
docker compose up -d --build         # primera vez: Oracle tarda ~2–3 min en crear los 6 esquemas
docker compose ps                    # esperar a que todos los servicios estén "healthy"
```
| URL | Qué es |
|---|---|
| <http://localhost:8080> | Tienda (frontend) + API en `/api/v1` (única entrada pública) |
| <http://localhost:5100> | Pasarela de pago de **prueba** (simula a Servipag/Webpay) |

Usuarios de personal: `admin@`, `cajero@`, `despacho@` y `dueno@craftbeer.cl`. La clave está en el archivo `secrets/SEED_ADMIN_PWD`. Los clientes se registran desde la tienda (+18).

Detener: `docker compose down` (conserva los datos) · Borrar todo, incluida la base: `docker compose down -v`.

## Pruebas y evidencia
```bash
python scripts/smoke_test.py                 # 78 pruebas: funcionales, seguridad, concurrencia, rate limit e integridad
python scripts/smoke_test.py --resiliencia   # + 7 pruebas: caída de inventory, reinicios y persistencia
docker compose --profile test run --rm tester   # 22 casos: identidades técnicas entre servicios (red privada)
python scripts/verificar_secretos.py         # cada contenedor monta solo sus secretos (muestra nombres, no valores)
python scripts/prueba_outbox.py              # pagar con Delivery y Notifications caídos: nada se pierde
python scripts/prueba_persistencia.py        # docker compose down + up: datos intactos
python scripts/load_test.py                  # carga del ADR-001 (p95, throughput, errores, CPU/memoria)
```
> **Si ya habías levantado una versión anterior**, ejecuta una vez `docker compose down -v`: el esquema SQL cambió (`OUTBOX_EVENTO`, `PEDIDO_IDEMPOTENCIA`) y Oracle solo crea los esquemas sobre un volumen vacío.

Cada ejecución guarda `evidencia/<tipo>_<fecha>` con el commit de git y el resultado de cada caso; `evidencia_pruebas.txt` es la última. Entre dos ejecuciones seguidas de `smoke_test.py` hay que esperar 1 minuto: el registro y el login tienen un límite de 10 por minuto por IP, y ese límite también se prueba.

## Arquitectura
```
navegador ─► web (nginx :8080) ─► API Gateway (Ocelot) ═╦═► clients (+Auth JWT) ─┐
pasarela :5100 ─(webhook HMAC)──┘   JWT·roles·límite·    ╠═► inventory              │
                                    timeouts·cabeceras   ╠═► orders                 ├─► Oracle (1 esquema
                                                         ╠═► payments               │   y 1 usuario
                                                         ╠═► delivery               │   por servicio)
                                                         ╠═► notifications (worker) ┘
                                                         ╚═► GraphQL Gateway ─► orders + inventory
            red "edge"                                      red "backend" (internal: sin Internet ni puertos)
```
- **Secretos:** Docker secrets, uno por archivo, montados **solo** en los contenedores que los usan. No van en variables de entorno, imágenes ni el repositorio.
- **Arranque ordenado:** Oracle queda *healthy* solo cuando terminan de crearse **todos** los esquemas (marcador `SCHEMAS_READY`). Cada servicio queda *healthy* solo si su `/health` llega a Oracle. El Gateway espera a todos y `web` espera al Gateway.
- **Seguridad:** JWT HS256 de 30 min · BCrypt (costo 12) · bloqueo tras 5 intentos · login sin enumeración · el Gateway descarta las cabeceras de identidad del cliente · límite por IP real · los servicios rechazan el acceso directo · **cada servicio tiene su identidad técnica y solo puede invocar lo suyo** (ADR-003) · el servidor calcula precios y totales · reserva de stock atómica · mayoría de edad al registrarse, al comprar y al entregar (Ley 19.925).
- **Integridad:** pedido en una transacción · `Idempotency-Key` en pedidos · webhook HMAC idempotente · **outbox transaccional**: los efectos del pago (pedido PAGADO, stock, despacho y boleta) no se pierden si un servicio cae (ADR-002) · el cliente no puede anular un pedido ya pagado.

## Documentación (`docs/`)
| Archivo | Módulo / criterio |
|---|---|
| `01_servicios_y_contratos.md` | M1 · C1: pantallas, requisitos, catálogo de servicios y ejemplos JSON |
| `02_uml_y_limites.md` + `uml/*.mmd` (+ `.svg`) | M2/M5 · C2: UML editable, cardinalidades con su regla, límites de los servicios |
| `03_sistemas.md` | M3 · C3: matriz de sistemas, autoridad de datos y respuesta ante fallos |
| `04_stakeholders_permisos_datos.md` | M4/M7 · C4: stakeholders, matriz de permisos y clasificación de datos |
| `05_rutas_y_secretos.md` | M5/M6 · C5: fronteras de confianza, 21 rutas, inventario de secretos y rotación |
| `06_graphql.md` | M8 · C6: schema, resolvers, controles e integración con pantallas |
| `adr/ADR-001-analitica-grpc.md` | M9 · C7: carga caracterizada, alternativas, decisión y umbrales |
| `07_trazabilidad.md` | M10 · C8/C9: requisito → pantalla → servicio → prueba → evidencia |
| `08_integridad_e_identidades.md` + `adr/ADR-002`, `adr/ADR-003` | Recuperación · C5/C8: outbox de pagos, estados y quién los fija, matriz de identidades |
| `MATRIZ_MEJORAS.md` · `GUION_VIDEO.md` | Entregables de la actividad de recuperación (Canvas) |

## Estructura
```
ApiGateway/ GraphQLGateway/ ClientsService/ InventoryService/ OrdersService/
PaymentsService/ DeliveryService/ NotificationsService/ Shared/   → .NET 8
PasarelaPrueba/   pasarela de pago de prueba (Python, biblioteca estándar)
frontend/         tienda del caso 10 (HTML + Tailwind + JS), servida por web/default.conf
db/               init por esquema (01_users.sh) y scripts SQL con SP y jobs
scripts/          gen_secrets.py · smoke_test.py · load_test.py · prueba_identidades.py · prueba_outbox.py
                  prueba_persistencia.py · verificar_secretos.py · comun.py
docs/             documentación de arquitectura y ADR
```

## Limitaciones declaradas
- Pago y correo usan **adaptadores de prueba** (`PAYMENT_PROVIDER=fake`, `MAIL_PROVIDER=fake`) con el mismo contrato que el proveedor real. Para pasar a producción solo cambian `CreateCheckout` y `MailWorker.Send`.
- En local no hay TLS (ver `docs/05_rutas_y_secretos.md`): en producción se termina en `web` y se usa mTLS entre servicios.
- La anonimización automática de datos al cumplir el plazo de retención es una política propuesta y no está implementada.
