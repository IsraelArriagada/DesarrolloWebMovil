# CraftBeerBackend – Craft & Beer (Caso 10)

Backend de microservicios .NET 8 + Oracle 21c XE, con API Gateway (Ocelot) y GraphQL Gateway privado.
**Versión mejorada (recuperación Evaluación 2):** ver [`docs/MATRIZ_MEJORAS.md`](docs/MATRIZ_MEJORAS.md).

## Requisitos
Docker Desktop y Python 3 (solo para los scripts de prueba). No hace falta instalar .NET ni Oracle.

## Ejecutar
```bash
python scripts/generar_env.py   # crea .env con secretos aleatorios (no se sube a git)
docker compose up --build       # primera vez: Oracle tarda ~2-3 min en inicializar
```
Gateway: http://localhost:5000/api/v1 · Health: http://localhost:5000/health

> **Si ya lo habías levantado antes de esta versión**, recrea la base una vez: `docker compose down -v`. El esquema SQL cambió (tablas `OUTBOX_EVENTO` y `PEDIDO_IDEMPOTENCIA`) y Oracle solo ejecuta los scripts de inicio sobre un volumen vacío. Haz lo mismo si regeneras el `.env`, porque las claves de BD se fijan al crear el volumen.

## Pruebas (cada una guarda su evidencia en un .txt)
Funcionan igual en Windows, Mac y Linux: leen el `.env` solas.

| Comando | Qué demuestra | Criterio |
|---|---|---|
| `python scripts/smoke_test.py` | 33 pruebas originales + las de las mejoras (idempotencia, anulación, errores, outbox) | C1, C4, C6, C8 |
| `docker compose --profile test run --rm tester` | Identidades técnicas: cada servicio solo puede hacer lo suyo (22 casos, dentro de la red interna) | C5 |
| `python scripts/verificar_secretos.py` | Cada contenedor recibe solo sus secretos (muestra nombres, nunca valores) | C5 |
| `python scripts/prueba_outbox.py` | Pagar con Delivery y Notifications caídos: nada se pierde y se entrega al volver | C8, C9 |
| `python scripts/prueba_persistencia.py` | Datos intactos tras `docker compose down` + `up` | C3 |

## Servicios
| Servicio | Puerto interno | Esquema Oracle | Lo pueden llamar (servicio a servicio) |
|---|---|---|---|
| ApiGateway (Ocelot) | 8080 → **5000** publicado | – | – |
| GraphQLGateway (privado) | 8080 | – | solo el Gateway |
| Clients (+Auth/JWT) | 8080 | CLIENTS | orders, payments |
| Inventory | 8080 | INVENTORY | orders (reservar), payments (confirmar), graphql (leer) |
| Orders | 8080 | ORDERS | payments (PAGADO), delivery (despacho), graphql (lectura con usuario) |
| Payments (+worker outbox) | 8080 | PAYMENTS | solo el Gateway |
| Delivery | 8080 | DELIVERY | payments |
| Notifications | 8080 | NOTIFICATIONS | payments |

Diagramas, flujo de pago, estados y matriz de permisos: [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md). Decisiones: [`docs/adr/`](docs/adr).

## Seguridad
- **Usuarios:** JWT HS256 de 30 min, BCrypt costo 12, bloqueo tras 5 intentos y login sin enumeración por tiempo.
- **Gateway:** elimina las cabeceras X-User-* y X-Service-Key que mande el cliente e inyecta la identidad real.
- **Entre servicios:** cada servicio tiene su **propia identidad técnica** y permisos por endpoint (comparación en tiempo constante). Los servicios rechazan el acceso directo (403).
- **Pagos:** webhook con HMAC, idempotencia y **outbox transaccional** para los efectos del pago.
- **Negocio:** precios y totales calculados en el servidor; `Idempotency-Key` en pedidos; mayoría de edad (Ley 19.925) en registro, pedido y entrega.
- **Secretos:** solo por variables de entorno (o `NOMBRE_FILE` para Docker secrets), **cada contenedor recibe solo los suyos**.

## Usuarios de prueba (staff)
admin@craftbeer.cl, cajero@craftbeer.cl, despacho@craftbeer.cl, dueno@craftbeer.cl. La clave es `SEED_ADMIN_PWD` de tu `.env`.

## Estado de verificación
- Versión original: compilada y ejecutada con Docker Desktop (Windows) el 9-nov-2026, `smoke_test.py` 33/33 OK.
- Versión mejorada: hay que volver a ejecutar las pruebas de la tabla y guardar los `evidencia_*.txt` generados.
- Pagos y correo funcionan con adaptadores de prueba (`PAYMENT_PROVIDER=fake`, `MAIL_PROVIDER=fake`).
