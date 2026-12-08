# ADR-004 — Auth Service separado y HashiCorp Vault como administrador de secretos

- **Estado:** Aceptado (Unidad 3)
- **Fecha:** 8-dic-2026
- **Reemplaza en parte:** la validación local del JWT en el Gateway y los Docker secrets como mecanismo de entrega de secretos (Unidad 2)

## Contexto

La Unidad 3 exige integrar el frontend con API Gateway, **Auth Service**, **administrador de secretos**, GraphQL Gateway y los subsistemas privados, y demostrar con evidencias en cada contenedor:
1. que el frontend llama al Gateway;
2. que el Gateway pide validación al Auth Service y luego enruta;
3. que el Auth Service valida autenticación/autorización **antes** del enrutamiento;
4. que el backend permite o impide la llamada verificando sus secretos;
5. que el backend consulta o modifica la base de datos.

En la línea base (Unidad 2) el Gateway validaba el JWT por su cuenta con una clave compartida con `clients`, que además emitía los tokens. Los secretos se entregaban como archivos (Docker secrets): mínimo privilegio por contenedor, pero sin un servicio que los administre, los entregue bajo política ni deje auditoría.

## Decisión

### Auth Service (`AuthService/auth_service.py`, contenedor `auth`)
- `POST /auth/login`: pide a `clients` que verifique las credenciales (`POST /internal/credentials/verify`, solo con la identidad técnica `auth`) y, si son válidas, **emite** el JWT HS256 (30 min) firmado con `JWT_SECRET`.
- `POST /auth/authorize`: el Gateway lo llama en **cada ruta protegida, antes de enrutar**, con `{token, method, path}`. Valida firma, algoritmo, emisor, audiencia y expiración (±10 s) y aplica la **política de roles por ruta** (`POLITICA`). Responde 401 (no autenticado) o 200 con `authorized: true|false`, `sub` y `role`.
- Solo acepta llamadas con `X-Gateway-Token` (comparación en tiempo constante).
- Implementado con la biblioteca estándar de Python: sin dependencias, imagen pequeña y fácil de auditar.

### Gateway
- El esquema de autenticación `Bearer` de Ocelot pasa a ser `AuthServiceHandler`, que consulta al Auth Service. Ocelot exige el claim `authz=PERMITIDO`; si el Auth Service deniega, responde 403 **sin enrutar**; si no autentica (o si el Auth Service no responde), responde 401 **sin enrutar** (falla cerrado).
- `sub` y `role` siguen viajando a los servicios como `X-User-Id`/`X-User-Role`, junto con `X-Gateway-Token`.

### Vault (`vault`, `vault-init`)
- `vault-init` carga 15 secretos en `secret/craftbeer/<NOMBRE>` (KV v2), crea **9 políticas** (una por servicio, solo `read` sobre sus secretos, la misma matriz del ADR-003) y un **token por servicio** con esa única política.
- Cada servicio recibe **solo su token de Vault** (`/run/secrets/VAULT_TOKEN`, el *secret zero*) y pide sus secretos al arrancar (`Shared/Secrets.cs`, `auth_service.py`). Si pide uno ajeno, Vault responde 403 y el servicio no arranca.
- Se activa la **auditoría** de Vault (dispositivo `file` → stdout): cada lectura queda registrada con ruta, política y servicio; los valores aparecen como HMAC.
- Los logs de los servicios registran qué secreto se pidió y su versión, **nunca el valor**.

## Alternativas consideradas

| Alternativa | Por qué no |
|---|---|
| Mantener la validación del JWT en el Gateway y agregar un Auth Service solo para el login | El Gateway seguiría necesitando `JWT_SECRET` y no habría una decisión de autorización del Auth Service antes de enrutar (requisito 3) |
| Introspección con caché en el Gateway | Menos latencia, pero un token revocado seguiría siendo aceptado mientras dure la caché; con ~3 req/s en peak (ADR-001) la llamada por petición no es un problema. Queda como mejora si la carga crece |
| OAuth2/OIDC con Keycloak | Cumple y es estándar, pero agrega un servidor Java, base propia y configuración considerable para 4 roles fijos. Desproporcionado para el caso |
| Seguir con Docker secrets | No hay administrador que entregue y audite; no se puede demostrar el punto 4 con un *secret manager* |
| Vault con AppRole y almacenamiento persistente (raft) + unseal | Es la configuración de producción, pero exige custodiar claves de unseal y un proceso de arranque manual; en el laboratorio se priorizó la reproducibilidad con un comando |

## Consecuencias

- **Positivas:** un único dueño de `JWT_SECRET` (el Auth Service); la autorización por ruta está en un solo lugar; el Gateway ya no tiene secretos de firma; mínimo privilegio **verificable** (prueba P21: Vault responde 403); trazabilidad completa con el cid (frontend → Gateway → Auth → servicio → BD).
- **Negativas / límites declarados:**
  - Vault corre en **modo dev**: almacenamiento en memoria y token raíz conocido por `vault-init`. Si el contenedor `vault` se reinicia, hay que volver a ejecutar `vault-init` (`docker compose up -d vault-init`). Los servicios ya arrancados conservan los secretos en memoria. **No apto para producción** tal cual: en producción, almacenamiento raft, TLS, unseal con KMS y AppRole/Kubernetes auth en lugar de tokens fijos.
  - El *secret zero* (token de Vault de cada servicio) sigue entregándose como archivo de Docker secrets.
  - Oracle (que crea los usuarios de BD), la pasarela de prueba (que simula al proveedor y tiene su propia copia de `WEBHOOK_SECRET`) y el contenedor `tester` siguen usando archivos.
  - Cada petición protegida suma una llamada HTTP interna al Auth Service. No se midió su efecto en esta unidad (no hay conclusiones de rendimiento).
  - Rotar `JWT_SECRET` invalida todas las sesiones (igual que antes).
