# Guion del video — Recuperación Evaluación 2 (≈ 15 min)

> Reglas de la pauta: **todos los integrantes hablan**. **No mostrar** la carpeta `secrets/`, contraseñas, tokens ni datos personales reales. Los scripts solo imprimen nombres y datos de prueba. Para entrar como staff, escribe la clave fuera de cámara.

## Preparación (no se graba)
```bash
cd Evaluacion_2/CraftBeerBackend
docker compose down -v                   # SOLO la primera vez: el esquema SQL cambió
python scripts/gen_secrets.py            # crea ./secrets y .env si no existen
docker compose up -d --build             # la primera vez Oracle tarda 2-3 min
docker compose ps                        # todo "healthy"
python scripts/smoke_test.py             # ensayo: todo PASS (espera 1 min antes de volver a correrlo: rate limit de login)
python scripts/load_test.py              # pega la tabla resultante en docs/adr/ADR-001 §5
```
Deja abiertos: una terminal con letra grande, VS Code con el repo, el navegador en http://localhost:8080 y GitHub en `docs/`.

---

## Parte 1 — Diagnóstico (00:00 – 01:45) · Integrante 1
- "Somos el equipo XPL2 de la sección 1, caso **Craft & Beer**: backend .NET 8 con Oracle, Ocelot y GraphQL. Nuestra nota fue **5,1** (68,25 puntos)."
- Mostrar la tabla de niveles de `docs/MATRIZ_MEJORAS.md` §1.1: "Los más bajos fueron **C8 = 2**, porque el frontend estaba estático; **C7.1 = 1**, porque el ADR no tenía datos; y **C2 = 2**, porque el UML no tenía fuentes editables."
- "Además auditamos el código y encontramos defectos que la evaluación no detectó: si un servicio se caía al pagar, **un pedido pagado podía terminar anulado**; **cualquier servicio interno podía marcar un pedido como pagado**; y faltaba el `.env.example`, así que no se podía levantar desde cero."
- Priorización: C8 primero (integración e integridad del dinero), luego C7.1 y C2, y luego seguridad y reproducibilidad.

## Parte 2 — Decisiones y mejoras (01:45 – 05:15) · Integrante 2
- **01:45 · `docker-compose.yml`**: red `backend` interna, única entrada :8080, Docker secrets por contenedor y el healthcheck de Oracle que espera `SCHEMAS_READY` (C9, C5).
- **02:30 · `Shared/Middleware.cs`** (`Callers`, `CalledBy`, `FixedTimeEquals`) y `OrdersService` → diccionario `setBy`: "PAGADO solo lo fija payments" (C5, ADR-003).
- **03:10 · `PaymentsService`**: webhook con `InTransactionAsync` → pago + 4 eventos en una transacción; clase `OutboxProcessor`. Mostrar `docs/uml/secuencia_compra.svg` (C8, ADR-002).
- **03:50 · `Shared/Db.cs` + `POST /orders`**: transacción del pedido, `Idempotency-Key` (y dónde la envía `frontend/js/productos.js`), regla de anulación.
- **04:20 · `docs/`**: `uml/*.mmd` editables (C2), `07_trazabilidad.md`, ADR-001 con umbrales (C7.1).

## Parte 3 — Demostración (05:15 – 11:15) · Integrante 3 (y 1)
1. **05:15 Arranque**: `docker compose ps` → todo healthy. "Oracle solo queda healthy cuando existen los 6 esquemas."
2. **05:30 Secretos**: `python scripts/verificar_secretos.py` → señalar "orders: NO tiene WEBHOOK_SECRET".
3. **06:00 Recorrido de compra en el navegador (C8)**: registrarse (+18) → catálogo → carrito → confirmar ("el total lo calcula el servidor") → **Pagar** → pasarela :5100 → Aprobar → vuelve a "Mis pedidos": **PAGADO** → detalle (GraphQL: precio pagado frente a precio actual) → **Ver boleta**. Mostrar que el botón Anular ya no aparece.
4. **08:15 Staff**: entrar como `despacho@craftbeer.cl` → cola → En preparación → En ruta → Entregar **sin** marcar la cédula (rechazado) → marcarla (entregado). En la cuenta del cliente, el pedido aparece ENTREGADO.
5. **09:00 Identidades**: `docker compose --profile test run --rm tester` → "GraphQL NO puede marcar PAGADO … 403", "Payments SÍ … 404 (autorizado)".
6. **09:45 Resiliencia del pago**: `python scripts/prueba_outbox.py` → "Detenemos Delivery y Notifications… el pago se confirma igual… el pedido queda PAGADO… despacho y boleta PENDIENTES… los levantamos… ENVIADOS". *(Cortar la espera en la edición.)*
7. **10:45 Persistencia**: `python scripts/prueba_persistencia.py` → destruye y recrea los contenedores; los datos siguen ahí. *(Cortar la espera de Oracle.)*

## Parte 4 — Pruebas y mediciones (11:15 – 13:30) · Integrante 2
- **11:15** `python scripts/smoke_test.py --resiliencia` (ya ejecutado; mostrar `evidencia/smoke_*_resiliencia.txt`). Recorrer: commit de git en la cabecera → T61 (sin sobreventa) → T62 (429) → **T72–T85** (idempotencia, outbox, anulación, contratos de error) → T63–T69 (resiliencia). Por cada uno: qué verifica, qué se esperaba, qué se obtuvo y a qué criterio corresponde.
- **12:45** ADR-001 §5: la tabla de `load_test.py` con p50/p95/p99, throughput y errores frente a los umbrales. "Con estos números, gRPC no se justifica" (C7.1, C7.2).

## Parte 5 — Conclusiones (13:30 – 14:30) · Integrante 1
- Avances: frontend integrado con compra y pago reales, pagos que no pierden efectos, servicios con permisos mínimos, despliegue reproducible desde cero y decisiones respaldadas con mediciones.
- Limitaciones (`MATRIZ_MEJORAS.md` §3): falta mTLS/TLS, la entrega es al menos una vez, no hay reembolso automático ni pruebas unitarias.
- Siguiente iteración: publicar los eventos del outbox en RabbitMQ/STOMP (como en el PR 10) y agregar pruebas xUnit.

---
**Después de grabar:** completa la columna *Minuto* y el hash del commit en `docs/MATRIZ_MEJORAS.md`, y sube a Canvas el video, el enlace al commit en GitHub y la matriz.
