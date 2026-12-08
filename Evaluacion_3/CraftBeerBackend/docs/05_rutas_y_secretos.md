# Módulos 5 y 6 — API Gateway, fronteras de confianza, rutas y secretos de integración

## Decisión: un único API Gateway

Se usa **un solo** API Gateway (Ocelot) con políticas por ruta: anónima, autenticada o con rol. El tráfico del navegador es de un solo tipo (la tienda y el panel de gestión usan el mismo dominio y los mismos JWT), así que un segundo gateway (por ejemplo, uno solo para administración) duplicaría la configuración y no agregaría aislamiento: las rutas administrativas ya exigen rol en el Gateway **y** en el servicio. El **GraphQL Gateway** es un componente aparte y **privado**: solo se alcanza por la ruta R21 del API Gateway.

## Fronteras de confianza

```
Internet ──► [web :8080] ──► [API Gateway] ══► red "backend" (internal) ══► servicios, GraphQL, Oracle
          └► [pasarela :5100] ─(webhook HMAC)─┘
```
1. **Navegador → web (nginx):** no es confiable. Recibe CSP, `X-Frame-Options: DENY` y `nosniff`; solo hay archivos estáticos y `/api/v1`.
2. **web → Gateway:** nginx **sobrescribe** `X-Real-IP` con la IP real; el Gateway la usa como id del rate limit. El Gateway **no publica puerto** (T02).
3. **Gateway → servicios:** el Gateway elimina `X-User-Id`, `X-User-Role`, `X-Gateway-Token`, `X-Service-Key` y `X-RateLimit-Client` que vengan del cliente (T13, T20). Valida el JWT (firma, `iss`, `aud`, expiración) y recién entonces inyecta `X-User-Id` y `X-User-Role` desde los claims, junto con `X-Gateway-Token`.
4. **Servicio ↔ servicio:** cada llamada interna lleva `X-Service-Key` del emisor. Cada servicio acepta **solo** las claves de quienes lo consumen (lista explícita en `AddCommon`). Las rutas internas además exigen `IsInternal()`, así que el token del Gateway no basta para usarlas (T06).
5. **Servicios → Oracle:** cada servicio entra con su propio usuario y esquema. Oracle no tiene puerto publicado (T03) y la red `backend` es `internal: true` (sin salida a Internet).

**Qué valida el Gateway y qué valida cada servicio:** el Gateway valida identidad (JWT), rol grueso por ruta, verbos permitidos, tasa y tiempo de espera. Cada servicio vuelve a validar el rol, la **propiedad del recurso**, el estado y las reglas de negocio. Si alguien saltara el Gateway, el servicio igual exige `X-Gateway-Token` o una `X-Service-Key` válida (403).

### Solicitud autorizada
`GET /api/v1/orders/15` con el JWT del cliente 42 → nginx → Gateway: la firma del JWT es válida y la ruta R13 exige autenticación → se descartan las cabeceras del cliente y se inyecta `X-User-Id: 42`, `X-User-Role: CLIENTE` y `X-Gateway-Token` → orders: `GatewayTrustMiddleware` acepta el token y arma el principal; `Owns(42)` se cumple → 200.

### Solicitud denegada
El mismo JWT, pero sobre el pedido 16 (del cliente 7) y agregando `X-User-Role: ADMIN` a mano → el Gateway elimina esa cabecera e inyecta `CLIENTE` → orders: `Owns` no se cumple → **404 sin datos**, para no revelar que el pedido existe (T19, T20).

## Matriz de rutas (generada desde `ApiGateway/ocelot.json`)

Solo existen estas 21 rutas. Cualquier otra ruta o verbo responde 404 en el Gateway: nada se publica por omisión.

| ID | Servicio | Verbo | Ruta externa | Acceso | Sistema: ruta destino | Controles | Referencia de credencial |
|---|---|---|---|---|---|---|---|
| R01 | S01 | GET | `/api/v1/products` | anónimo | inventory: `/products` | límite 10/1s, timeout 8 s, cabeceras saneadas | `GATEWAY_INTERNAL_TOKEN` |
| R02 | S20 | GET | `/api/v1/products/{id}` | anónimo | inventory: `/products/{id}` | límite 10/1s, timeout 8 s, cabeceras saneadas | `GATEWAY_INTERNAL_TOKEN` |
| R03 | S02 | POST | `/api/v1/auth/login` | anónimo | clients: `/auth/login` | límite 10/1m, timeout 8 s, cabeceras saneadas | `GATEWAY_INTERNAL_TOKEN` |
| R04 | S04 | POST | `/api/v1/clients` | anónimo | clients: `/clients` | límite 10/1m, timeout 8 s, cabeceras saneadas | `GATEWAY_INTERNAL_TOKEN` |
| R05 | S10 | POST | `/api/v1/payments/webhook` | anónimo | payments: `/payments/webhook` | límite 10/1s, timeout 8 s, cabeceras saneadas | `GATEWAY_INTERNAL_TOKEN`, `WEBHOOK_SECRET` (HMAC, lo verifica payments) |
| R06 | S13 | POST | `/api/v1/products` | JWT + rol ADMIN | inventory: `/products` | límite 10/1s, timeout 8 s, cabeceras saneadas, identidad inyectada | `GATEWAY_INTERNAL_TOKEN`, `JWT_SECRET` |
| R07 | S14 | PUT | `/api/v1/products/{id}` | JWT + rol ADMIN | inventory: `/products/{id}` | límite 10/1s, timeout 8 s, cabeceras saneadas, identidad inyectada | `GATEWAY_INTERNAL_TOKEN`, `JWT_SECRET` |
| R08 | S15 | PATCH | `/api/v1/products/{id}/availability` | JWT + rol ADMIN | inventory: `/products/{id}/availability` | límite 10/1s, timeout 8 s, cabeceras saneadas, identidad inyectada | `GATEWAY_INTERNAL_TOKEN`, `JWT_SECRET` |
| R09 | S03 | GET | `/api/v1/clients/me` | JWT | clients: `/clients/me` | límite 10/1s, timeout 8 s, cabeceras saneadas, identidad inyectada | `GATEWAY_INTERNAL_TOKEN`, `JWT_SECRET` |
| R10 | S21/S11 | GET,PUT | `/api/v1/clients/{id}` | JWT | clients: `/clients/{id}` | límite 10/1s, timeout 8 s, cabeceras saneadas, identidad inyectada | `GATEWAY_INTERNAL_TOKEN`, `JWT_SECRET` |
| R11 | S05 | POST | `/api/v1/orders` | JWT | orders: `/orders` | límite 10/1s, timeout 8 s, cabeceras saneadas, identidad inyectada | `GATEWAY_INTERNAL_TOKEN`, `JWT_SECRET` |
| R12 | S06 | GET | `/api/v1/orders/me` | JWT | orders: `/orders/me` | límite 10/1s, timeout 8 s, cabeceras saneadas, identidad inyectada | `GATEWAY_INTERNAL_TOKEN`, `JWT_SECRET` |
| R13 | S07 | GET | `/api/v1/orders/{id}` | JWT | orders: `/orders/{id}` | límite 10/1s, timeout 8 s, cabeceras saneadas, identidad inyectada | `GATEWAY_INTERNAL_TOKEN`, `JWT_SECRET` |
| R14 | S12 | PATCH | `/api/v1/orders/{id}/cancel` | JWT | orders: `/orders/{id}/cancel` | límite 10/1s, timeout 8 s, cabeceras saneadas, identidad inyectada | `GATEWAY_INTERNAL_TOKEN`, `JWT_SECRET` |
| R15 | S08 | POST | `/api/v1/payments` | JWT | payments: `/payments` | límite 10/1s, timeout 8 s, cabeceras saneadas, identidad inyectada | `GATEWAY_INTERNAL_TOKEN`, `JWT_SECRET` |
| R16 | S09 | GET | `/api/v1/receipts/{orderId}` | JWT | payments: `/receipts/{orderId}` | límite 10/1s, timeout 8 s, cabeceras saneadas, identidad inyectada | `GATEWAY_INTERNAL_TOKEN`, `JWT_SECRET` |
| R17 | S16 | POST | `/api/v1/receipts/{orderId}/resend` | JWT | payments: `/receipts/{orderId}/resend` | límite 10/1s, timeout 8 s, cabeceras saneadas, identidad inyectada | `GATEWAY_INTERNAL_TOKEN`, `JWT_SECRET` |
| R18 | S17 | GET | `/api/v1/reports/sales` | JWT | payments: `/reports/sales` | límite 10/1s, timeout 8 s, cabeceras saneadas, identidad inyectada | `GATEWAY_INTERNAL_TOKEN`, `JWT_SECRET` |
| R19 | S18 | GET | `/api/v1/dispatch-orders` | JWT | delivery: `/dispatch-orders` | límite 10/1s, timeout 8 s, cabeceras saneadas, identidad inyectada | `GATEWAY_INTERNAL_TOKEN`, `JWT_SECRET` |
| R20 | S19 | PATCH | `/api/v1/dispatch-orders/{id}/status` | JWT | delivery: `/dispatch-orders/{id}/status` | límite 10/1s, timeout 8 s, cabeceras saneadas, identidad inyectada | `GATEWAY_INTERNAL_TOKEN`, `JWT_SECRET` |
| R21 | G01/G02 | POST | `/api/v1/graphql` | JWT | graphql: `/graphql` | límite 10/1s, timeout 8 s, cabeceras saneadas, identidad inyectada | `GATEWAY_INTERNAL_TOKEN`, `JWT_SECRET` |

Para `/auth/login` y `/clients` (POST) el límite es 10 por minuto y por IP, como protección contra fuerza bruta y registros masivos. Todas las rutas propagan el `X-Correlation-Id`.

### Operaciones GraphQL (detalle en `06_graphql.md`)

| Operación | Tipo | Campos autorizados | Resolver | Subsistemas |
|---|---|---|---|---|
| `catalogo(categoria, first, after)` | Query | `id nombre categoria precio stock disponible`; `stockInterno` solo para ADMIN, CAJERO y DUENO | `Query.Catalogo` | inventory |
| `resumenPedido(id)` | Query | Todo el pedido si es el dueño o staff; `idCliente` solo para staff | `Query.ResumenPedido` + `ItemPedidoExt.Producto` (DataLoader) | orders + inventory |

No hay mutations: las escrituras van por REST a los servicios dueños de cada regla.

### gRPC
No se implementa. La justificación con la carga medida está en `adr/ADR-001-analitica-grpc.md`.

## Inventario de secretos (referencias simbólicas, nunca valores)

Los genera `scripts/gen_secrets.py` (aleatorios, de 16 a 64 caracteres) en `./secrets/<NOMBRE>`, que está en `.gitignore`. Docker los monta como archivos en `/run/secrets/<NOMBRE>` **solo** en los contenedores que aparecen en "Consumidor". No van en variables de entorno, imágenes, logs ni el repositorio.

| Referencia | Tipo | Emisor | Consumidor(es) | Finalidad | Alcance | Rotación y revocación |
|---|---|---|---|---|---|---|
| `ORACLE_PWD` | Contraseña de administración | gen_secrets | oracle | SYS/SYSTEM | Solo administración de la base de datos | Manual con `ALTER USER`; no la usa ningún servicio |
| `DB_<SERVICIO>_PWD` (×6) | Credencial de base de datos | gen_secrets | oracle (init) + **solo** su servicio | Conectarse a su esquema | Permisos `CREATE SESSION/TABLE/…` sobre **su** esquema | `--rotate DB_X_PWD` + `ALTER USER x IDENTIFIED BY …` + reiniciar el servicio |
| `JWT_SECRET` | Clave HMAC (HS256) | gen_secrets | clients (firma), gateway (valida) | Sesiones de usuario | Solo firmar y validar | Rotar invalida **todas** las sesiones (revocación masiva); se reinician clients y gateway |
| `GATEWAY_INTERNAL_TOKEN` | Identidad de servicio | gen_secrets | gateway, todos los servicios y graphql | Probar que la llamada viene del Gateway | Rutas públicas de cada servicio; **no** abre las internas | Rotar y reiniciar todo el stack |
| `SVC_ORDERS_KEY` | Identidad de servicio | gen_secrets | orders (emite); clients e inventory (aceptan) | orders → I01, I02, I03 | Solo las rutas internas que orders necesita | Rotar y reiniciar el emisor y sus receptores |
| `SVC_PAYMENTS_KEY` | Identidad de servicio | gen_secrets | payments (emite, también desde su worker de outbox); orders, inventory, clients, delivery y notifications | payments → I01, I04, I06, I07, I08 | Ídem | Ídem |
| `SVC_DELIVERY_KEY` | Identidad de servicio | gen_secrets | delivery (emite); orders (acepta) | delivery → I06 | Ídem | Ídem |
| `SVC_GRAPHQL_KEY` | Identidad de servicio | gen_secrets | graphql (emite); inventory y orders (aceptan) | graphql → I05, consultas con identidad de usuario | Lectura | Ídem |
| `WEBHOOK_SECRET` | Secreto HMAC compartido con el proveedor | Proveedor de pago (en local, gen_secrets) | payments, pasarela | Autenticar avisos de pago | Solo el webhook | Rotar en el panel del proveedor y luego `--rotate` + reiniciar payments |
| `SEED_ADMIN_PWD` | Contraseña inicial del personal | gen_secrets | clients (seed) | Crear usuarios de prueba | Solo en la primera carga | Cambiar después del primer ingreso |

**Si se filtra una clave:** se rota con `python scripts/gen_secrets.py --rotate <NOMBRE>` y se reinician sus consumidores (`docker compose up -d --force-recreate <servicios>`). Como cada contenedor tiene solo sus propios secretos, una filtración desde un servicio no expone los demás: el Gateway no conoce ninguna contraseña de base de datos y el navegador no conoce ningún secreto.

**Si el gestor de secretos no responde:** `Secrets.Get` lanza una excepción al arrancar y el servicio **no inicia** (falla de forma segura). Los valores se cachean en memoria, así que un secreto que se cae con el servicio ya corriendo no lo interrumpe.

## Limitaciones conocidas (declaradas)

- **TLS:** en el entorno local el tráfico va por HTTP. En la red `backend` (interna, sin puertos publicados) viajan los tokens internos; en `edge`, el JWT. Para producción se propone terminar TLS en `web` (certificado del dominio, HSTS) y usar mTLS o la malla de red del orquestador entre servicios. No se implementó en local para no distribuir certificados autofirmados.
- **Docker secrets en modo Compose** se montan como archivos desde el host. En un despliegue real se reemplazan por un gestor (Vault, AWS Secrets Manager) manteniendo la misma interfaz: archivo en `/run/secrets` o variable de entorno.

### Recuperación: mínimo privilegio también en las claves de servicio
Se retiraron las claves que un contenedor montaba sin necesitarlas: `SVC_DELIVERY_KEY` en clients, `SVC_ORDERS_KEY` y `SVC_DELIVERY_KEY` en notifications, `SVC_GRAPHQL_KEY` en payments. Cada servicio monta su propia clave (para identificarse) y **solo** las de quienes tienen permiso para llamarlo. Las claves se comparan en tiempo constante. Verificación: `python scripts/verificar_secretos.py` (solo muestra nombres) y `docker compose --profile test run --rm tester`.
