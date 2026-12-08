# Etapa 1 — Línea base y alcance (Evaluación 3)

**Caso:** Craft & Beer (Caso 10) · **Integrante:** Israel Arriagada (trabajo individual) · **Sección/equipo:** S1 – XPL2
**Repositorio:** `IsraelArriagada/DesarrolloWebMovil`, rama `evaluacion-3`, carpeta `Evaluacion_3/CraftBeerBackend`.
**Versión inicial (línea base):** carpeta `Evaluacion_2/CraftBeerBackend`, commit `9b8a981` (rama `main`, 8-dic-2026).
**Versión evaluada:** la que indica cada registro de ejecución (`evidencia/eval3/RUNxx/registro.md`, campo *version*).

## 1. Estado inicial (lo que había al empezar la Unidad 3)

| Componente | Estado en la línea base | Problema para la Unidad 3 |
|---|---|---|
| Frontend responsivo (`frontend/`) | Conectado a la API real por `/api/v1` (catálogo, registro, login, carrito, pedido, pago, mis pedidos, detalle por GraphQL, boleta, gestión) | No enviaba identificador de correlación: no se podía unir una acción de la pantalla con los logs |
| API Gateway (Ocelot) | 21 rutas explícitas, rate limit, JWT validado **localmente** con la clave compartida | No existía un **Auth Service** separado: el Gateway y `clients` compartían `JWT_SECRET` |
| Autenticación | `clients` verificaba credenciales **y** emitía el JWT | Responsabilidades mezcladas; no había log de validación/autorización previo al enrutamiento |
| Administrador de secretos | **Docker secrets** (un archivo por secreto y contenedor) | No había un *secret manager* que entregue y audite los secretos, ni política por servicio |
| inventory, orders, clients, payments, delivery, notifications | .NET 8 + Oracle 21c, un esquema por servicio, identidades técnicas (ADR-003), outbox de pagos (ADR-002) | Logs sin el detalle de qué secreto se verificó ni qué se consultó/modificó en la BD |
| GraphQL Gateway | Agrega orders + inventory; límites de costo y página | Sin cambios de fondo |
| Analítica y gRPC | ADR-001: no aplican (reporte agregado en payments; REST interno) | Se mantiene la decisión (ver §4) |
| Pruebas | `smoke_test.py` (85 casos por API), identidades, outbox, persistencia, carga | Probaban la API directamente: **no partían del frontend** |

Problemas conocidos al inicio: los listados en la tabla; además el job de expiración (R14) solo se prueba manualmente (espera de 16 min) y la anonimización por retención no está implementada (limitación de la E2).

## 2. Cambios de arquitectura de la Unidad 3 y su motivo

| Cambio | Motivo | Dónde |
|---|---|---|
| **Auth Service** propio (contenedor `auth`) que emite el JWT y **valida + autoriza cada petición protegida antes de que el Gateway enrute** | La consigna exige Auth Service real; separa autenticación del dominio de clientes; un único dueño de `JWT_SECRET` | `AuthService/auth_service.py`, `ApiGateway/Program.cs` (`AuthServiceHandler`), ADR-004 |
| `clients` deja de emitir tokens; expone `POST /internal/credentials/verify` **solo** para la identidad técnica `auth` | `clients` sigue siendo dueño de USUARIO/BCrypt/bloqueo; el Auth Service no toca su esquema | `ClientsService/Program.cs` |
| **HashiCorp Vault** como administrador de secretos, con **una política y un token por servicio** y **auditoría** | La consigna exige secret manager; mínimo privilegio verificable (Vault responde 403 a un secreto ajeno); traza de quién leyó qué | `vault/init.sh`, `Shared/Secrets.cs`, `docker-compose.yml`, ADR-004 |
| Identificador de correlación de extremo a extremo (`X-Correlation-Id`, creado en el navegador) | Unir pantalla → red → Gateway → Auth → servicio → BD en una misma ejecución | `frontend/js/api.js`, `ApiGateway/Program.cs`, `Shared/Middleware.cs` |
| Logs de **verificación de secretos** en cada servicio y de **persistencia** (cada consulta/modificación con esquema, filas y tiempo) | Evidencia interna sin exponer valores | `Shared/Middleware.cs`, `Shared/Db.cs` |
| La política de roles por ruta pasa de Ocelot al Auth Service; Ocelot solo exige `authz=PERMITIDO` | Una sola fuente de verdad para la autorización | `ApiGateway/gen_routes.py`, `AuthService/auth_service.py` (`POLITICA`) |

Diagrama actualizado del recorrido: [`03_recorrido_solicitudes.md`](03_recorrido_solicitudes.md).

## 3. Inventario de flujos

Riesgo = efecto de un fallo sobre usuarios, datos y negocio. **A** alto (dinero, datos personales o acceso indebido), **M** medio (operación degradada recuperable), **B** bajo.

| ID | Requisito | Objetivo del usuario | Rol | Pantalla | Servicios y protocolos | Datos afectados | Riesgo y justificación | Estado inicial | Dependencia externa (tipo) | Criterio |
|---|---|---|---|---|---|---|---|---|---|---|
| **F01** | R01 | Ver catálogo y precios | Visitante | P01 | web → Gateway → inventory (REST) | INVENTORY.PRODUCTO (lectura) | **A**: precios/stock erróneos generan ventas que no se pueden cumplir | Integrado E2 | — | CA01 |
| F02 | R02 | Crear cuenta (+18) | Visitante | P03 | Gateway → clients (REST) → Auth (login) | CLIENTS.USUARIO, CLIENTE | **A**: dato personal y obligación legal (Ley 19.925) | Integrado E2 | — | CA02, CA03 |
| F03 | R03 | Iniciar sesión | Cliente/staff | P03 | Gateway → **auth** → clients | CLIENTS.USUARIO (intentos, bloqueo) | **A**: acceso indebido | Integrado E2 (sin Auth Service) | — | CA04, CA05 |
| F04 | R04 | Ver/editar perfil | Cliente | P03 | Gateway → auth → clients | CLIENTS.CLIENTE | M | Integrado E2 | — | (smoke T70–T71) |
| **F05** | R05, R06 | Comprar: carrito → pedido con total del servidor y reserva | Cliente | P01/P02 | Gateway → auth → orders → clients + inventory (REST, identidades técnicas) | ORDERS.PEDIDO, DETALLE_PEDIDO, PEDIDO_IDEMPOTENCIA; INVENTORY.PRODUCTO, RESERVA_STOCK | **A**: dinero, sobreventa, pedidos duplicados | Integrado E2 | — | CA06, CA10, CA11, CA19 |
| **F07** | R07, R08 | Pagar y recibir boleta | Cliente | P02/P03/P05 | Gateway → auth → payments → orders; pasarela → webhook HMAC → payments → outbox → orders/inventory/delivery/notifications | PAYMENTS.PAGO, VENTA, BOLETA, OUTBOX_EVENTO; ORDERS.PEDIDO | **A**: cobro sin pedido pagado o doble cobro | Integrado E2 | Proveedor de pago: **doble de prueba** (`PasarelaPrueba`, mismo contrato HMAC). Correo: **doble** (`MAIL_PROVIDER=fake`) | CA07–CA09, CA20, CA22 |
| **F09** | R09 | Ver historial y detalle | Cliente | P03 | Gateway → auth → orders; **GraphQL** → orders + inventory | lectura | **A** (acceso a datos ajenos) | Integrado E2 | — | CA08, CA15–CA18 |
| F10 | R10 | Anular pedido impago | Cliente | P03 | Gateway → auth → orders → inventory | PEDIDO, RESERVA_STOCK | M | Integrado E2 | — | (smoke T39–T42, T81) |
| F11 | R11 | Administrar productos | ADMIN | P04 | Gateway → auth → inventory | PRODUCTO | M | Integrado E2 | — | CA14 (negativo) |
| F12 | R12 | Despachar con verificación de edad | DESPACHO | P04 | Gateway → auth → delivery → orders | DESPACHO, PEDIDO | M | Integrado E2 | — | (smoke T57–T60) |
| F13 | R13 | Reporte de ventas | ADMIN/DUEÑO | P04 | Gateway → auth → payments | lectura VENTA | B | Integrado E2 | — | (smoke T54–T55) |
| F14 | R14 | Expirar impagos | — (job) | — | Oracle Scheduler | PEDIDO, RESERVA_STOCK | M | Integrado E2 | — | Manual (fuera de la suite E2E) |
| RS1–RS4 | Seguridad transversal | Sin sesión, sesión expirada, rol sin permiso, recurso ajeno, secretos por servicio | — | — | Gateway, auth, Vault, servicios | ninguna modificación indebida | **A** | Parcial E2 | — | CA12–CA15, CA21 |

**Responsable de todos los flujos:** Israel Arriagada (trabajo individual).

### Recorridos críticos seleccionados para validación profunda

| Recorrido | Cubre | Subsistemas |
|---|---|---|
| **C1 — Lectura:** F01 catálogo | lectura | inventory |
| **C2 — Cambio persistente de estado:** F05 compra + F07 pago + persistencia en nueva sesión | cambio de estado, dinero, efectos asíncronos | orders, inventory, clients, payments (+ delivery y notifications por outbox) |
| **C3 — Acceso protegido:** F03 + F09 + RS1–RS3 (sin sesión, expirada, rol sin permiso, recurso ajeno, GraphQL) | identidad y permisos | auth, clients, orders, GraphQL |

Los demás flujos siguen en alcance y se cubren con `scripts/smoke_test.py` (regresión por API).

## 4. Clasificación de componentes y dependencias

| Componente | Tipo | Comentario |
|---|---|---|
| web (nginx), API Gateway, **Auth Service**, **Vault**, GraphQL Gateway, clients, inventory, orders, payments, delivery, notifications, Oracle 21c XE | **Real** (se ejecuta en Docker) | Subsistemas propios |
| Pasarela de pago (`PasarelaPrueba`) | **Doble de prueba** | Simula Servipag/Webpay con el mismo contrato (redirección + webhook HMAC). Las conclusiones de pago se limitan a ese contrato: **no demuestran interoperabilidad con el proveedor real** |
| Envío de correo (`MAIL_PROVIDER=fake`) | **Doble de prueba** | Registra el envío en el log de notifications |
| Vault en modo *dev* | Real, configuración de laboratorio | Almacenamiento en memoria; ver ADR-004 |
| **Analítica** | No aplica (se mantiene ADR-001) | El reporte de ventas (R13) es una consulta agregada en payments; con ~55.000 filas/año no se justifica un servicio aparte |
| **gRPC** | No aplica (se mantiene ADR-001) | Mensajes < 2 KB y ~3 req/s en peak; no hay requisito de streaming ni el navegador habla gRPC nativo |

## 5. Entorno reproducible (ficha)

| Elemento | Valor |
|---|---|
| Requisitos | Docker Desktop (Compose v2) y Python 3.10+. Para la suite E2E: `pip install playwright` + `python -m playwright install chromium` (lo hace `EJECUTAR_PRUEBAS.cmd`) |
| Imágenes | `gvenzl/oracle-xe:21-slim`, `hashicorp/vault:1.17`, `nginx:1.27-alpine`, `mcr.microsoft.com/dotnet/sdk:8.0`/`aspnet:8.0`, `python:3.12-slim` |
| Dependencias .NET | Ocelot 23.3.4, HotChocolate 13.9, Oracle.ManagedDataAccess.Core 23.5.1, BCrypt.Net-Next 4.0.3 |
| Configuración sin secretos | `.env` (lo crea `scripts/gen_secrets.py`; copia en `.env.example`) |
| Secretos | `python scripts/gen_secrets.py` crea `./secrets/*` (no versionado). Vault los recibe al arrancar (`vault-init`) |
| Migraciones | `db/init/01_users.sh` crea 6 usuarios/esquemas y ejecuta `db/schemas/*.sql` (tablas, SP, jobs y **datos ficticios** de productos) sobre un volumen vacío |
| Cuentas por rol | Staff: `admin@`, `cajero@`, `despacho@`, `dueno@craftbeer.cl` (clave en `secrets/SEED_ADMIN_PWD`). Clientes: la suite crea cuentas ficticias nuevas en cada corrida (`*@prueba.cl`) |
| Inicio | `LEVANTAR_SISTEMA.cmd` (Windows) o `python scripts/eval3.py up` |
| Restauración del estado inicial | `python scripts/eval3.py reset` y luego `up` (equivale a `docker compose down -v` + `up`: la base se recrea desde los scripts) |
| Puertos | 8080 (tienda + API) y 5100 (pasarela de prueba). Nada más se publica |

**Criterio para avanzar:** cualquier persona con Docker puede ejecutar `LEVANTAR_SISTEMA.cmd`, ver todos los servicios *healthy* y volver al estado inicial con `reset`, sin configuraciones conocidas solo por el autor.
