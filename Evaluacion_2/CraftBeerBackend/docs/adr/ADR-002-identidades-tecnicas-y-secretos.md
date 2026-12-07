# ADR-002 — Identidades técnicas por servicio y secretos mínimos por contenedor

**Estado:** aceptado (recuperación Evaluación 2) · **Criterios:** C4, C5, C9

## Contexto
- `GatewayTrustMiddleware` aceptaba cualquier clave de una lista y los endpoints internos solo preguntaban "¿es interno?". Por eso **GraphQL podía marcar un pedido como PAGADO o reservar stock**, y Delivery podía leer correos y teléfonos de clientes y enviar correos.
- Los secretos se comparaban con `==`, que no es en tiempo constante.
- `docker-compose.yml` usaba `env_file: .env` en un ancla común: **los 9 contenedores recibían los 20 secretos**. Si comprometían Notifications, tenían el `JWT_SECRET` para fabricar tokens de ADMIN y el `WEBHOOK_SECRET` para simular pagos.
- El README pedía copiar `.env.example`, pero **ese archivo no estaba en el repositorio**: el proyecto no se podía levantar desde cero.

## Decisión
1. Cada servicio declara **qué servicios pueden llamarlo**: `b.AddCommon(db, "orders", "payments")`. El middleware resuelve el **nombre** del servicio a partir de su clave (`SVC_<NOMBRE>_KEY`) y cada endpoint exige el suyo con `ctx.CalledBy("payments")`.
2. Las claves se comparan con `CryptographicOperations.FixedTimeEquals`.
3. En Compose, cada servicio recibe solo los secretos que usa, interpolados desde `.env`. `${VAR:?mensaje}` detiene el arranque si falta alguno.
4. `Secrets.Get` también acepta `NOMBRE_FILE`, lo que deja el sistema listo para Docker secrets o Vault Agent sin cambiar el código.
5. Se agregó `.env.example` y `scripts/generar_env.py`, que crea un `.env` con secretos aleatorios de 64 caracteres.

## Alternativas consideradas
- **mTLS entre servicios.** Identidad criptográfica fuerte, pero necesita una CA, certificados y su rotación. Es excesivo para este alcance; queda como siguiente iteración.
- **JWT de servicio firmado por un emisor central.** Mejor que claves compartidas, pero agrega un componente más. La estructura actual (nombre del llamador más permiso por endpoint) permite migrar a eso sin tocar los endpoints.
- **Vault, como en el PR 8 y el PR 9.** Compatible gracias a `_FILE`; no se incluyó para no sumar otro contenedor obligatorio.

## Consecuencias
- Las claves siguen siendo secretos compartidos: el servicio que recibe conoce la clave de quien lo llama. Eso sí, una clave filtrada solo da los permisos de **ese** servicio.
- Evidencia: `docker compose --profile test run --rm tester` (22 casos) y `python scripts/verificar_secretos.py`.
