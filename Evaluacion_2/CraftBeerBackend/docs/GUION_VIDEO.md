# Guion del video — Recuperación Evaluación 2 (≈ 14 min)

> Reglas de la pauta: **todos los integrantes hablan**. **No mostrar** el archivo `.env`, contraseñas, tokens ni datos personales reales. Los scripts solo imprimen nombres de variables y datos de prueba.
> Antes de grabar, haz un ensayo completo (sección "Preparación").

## Preparación (no se graba)
```bash
cd Evaluacion_2/CraftBeerBackend
docker compose down -v                 # SOLO la primera vez: el esquema SQL cambió
python scripts/generar_env.py          # si no tienes .env
docker compose up --build -d           # la primera vez Oracle tarda 2-3 min
docker compose ps                      # todos "running"; oracle "healthy"
python scripts/smoke_test.py           # ensayo: debe terminar con todas PASS
```
Deja abiertas: una terminal grande (letra 16+), VS Code con el repo y GitHub en `docs/ARQUITECTURA.md`.

---

## Parte 1 — Diagnóstico (00:00 – 01:45) · Integrante 1
- "Somos el equipo ___, sección ___, caso **Craft & Beer**. Nuestra nota en la Evaluación 2 fue ___."
- Estado inicial: backend .NET 8 con 6 microservicios, Oracle con un esquema por servicio, Gateway Ocelot y GraphQL. Funcionaba en el camino feliz (33 pruebas), **pero**:
  1. Si un servicio se caía al pagar, **el pedido pagado podía terminar anulado** o nunca despacharse (D4).
  2. Cualquier servicio interno podía hacer cualquier cosa: **GraphQL podía marcar un pedido como pagado** (D3), y todos los contenedores tenían todos los secretos (D2).
  3. **No se podía levantar desde cero**: faltaba `.env.example` (D1).
- Priorización: primero dinero y stock, luego seguridad entre servicios, luego reproducibilidad y pruebas. Mostrar la tabla de `docs/MATRIZ_MEJORAS.md` §1.

## Parte 2 — Decisiones y mejoras (01:45 – 05:30) · Integrante 2
Mostrar cada archivo en VS Code (o el commit "Evaluación 2: mejora del backend" en GitHub):
- **01:45 · `docker-compose.yml`**: antes `env_file: .env` para todos; ahora cada servicio con sus secretos y `${VAR:?}`. "Notifications ya no conoce el JWT_SECRET".
- **02:30 · `Shared/Middleware.cs` + `Shared/Bootstrap.cs`**: `Callers`, `CalledBy`, `FixedTimeEquals`, timeout de 5 s. Luego `OrdersService/Program.cs` → diccionario `setBy`: "PAGADO solo lo fija payments".
- **03:15 · `PaymentsService/Program.cs`**: webhook con `InTransactionAsync` → PAGO + 4 eventos en la misma transacción; clase `OutboxProcessor` con reintentos exponenciales. Mostrar el diagrama de secuencia de `docs/ARQUITECTURA.md` §2.
- **04:15 · `Shared/Db.cs` + `POST /orders`**: transacción de pedido + detalle; `Idempotency-Key`; el cliente ya no anula pedidos pagados.
- **05:00 · `docs/`**: diagramas y ADR-001/002/003. "No implementamos gRPC y lo justificamos con la demanda (ADR-003)".

## Parte 3 — Demostración (05:30 – 11:00) · Integrante 3 (y 1)
1. **05:30 Reproducibilidad**: `docker compose ps` (todo arriba). Explicar que se levantó con `generar_env.py` + `docker compose up --build`.
2. **06:00 Secretos mínimos**: `python scripts/verificar_secretos.py` → señalar "orders: NO conoce WEBHOOK_SECRET".
3. **06:45 Identidades técnicas**: `docker compose --profile test run --rm tester` → señalar "GraphQL NO puede marcar PAGADO … 403" y "Payments SÍ … 404 (autorizado)".
4. **08:00 Resiliencia del pago**: `python scripts/prueba_outbox.py`. Narrar mientras corre:
   - "Detenemos Delivery y Notifications… llega el pago… se confirma igual."
   - "El pedido queda PAGADO y el despacho y la boleta quedan PENDIENTES, no se pierden."
   - "Volvemos a levantar los servicios… el worker reintenta… todo ENVIADO." *(Si la espera es larga, se puede cortar en la edición diciendo "adelantamos 40 segundos".)*
5. **10:00 Persistencia**: `python scripts/prueba_persistencia.py`. Destruye y recrea los contenedores y comprueba que el cliente, el pedido pagado y la boleta siguen ahí. *(Cortar la espera de Oracle en la edición.)*

## Parte 4 — Pruebas (11:00 – 13:00) · Integrante 2
- `python scripts/smoke_test.py` → se desplaza hasta la **sección 10**. Por cada prueba nueva: qué verifica, qué se esperaba y qué se obtuvo. Ejemplo: "Misma Idempotency-Key → mismo pedido: esperado 201 y luego 200 con el mismo id → PASS → criterio C8".
- Mostrar los archivos de evidencia: `evidencia_pruebas.txt`, `evidencia_outbox.txt`, `evidencia_persistencia.txt`, `evidencia_secretos.txt`.
- Mencionar los escenarios de rechazo: 403, 409, 400, 401.

## Parte 5 — Conclusiones (13:00 – 14:00) · Integrante 1
- Avances: el pago ya no pierde efectos, cada servicio tiene solo sus permisos y sus secretos, el proyecto se levanta desde cero, y la persistencia y la resiliencia están demostradas con pruebas.
- Limitaciones (de `MATRIZ_MEJORAS.md` §3): claves compartidas (siguiente paso: mTLS), entrega al menos una vez, falta un flujo de reembolso automático y faltan pruebas unitarias.
- Siguiente iteración: publicar los eventos del outbox en un broker (RabbitMQ/STOMP, como el PR 10) y agregar pruebas xUnit.

---
**Después de grabar:** completar la columna *Minuto* de `docs/MATRIZ_MEJORAS.md` con los tiempos reales y subir a Canvas el video, el enlace al repositorio (rama + commit) y la matriz.
