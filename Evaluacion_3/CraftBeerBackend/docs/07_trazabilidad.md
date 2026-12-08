# Módulo 10 — Matriz de trazabilidad requisito → pantalla → servicio → prueba → evidencia

La columna **Resultado** se llena con la última ejecución de `python scripts/smoke_test.py --resiliencia`, que guarda `evidencia/smoke_<fecha>_resiliencia.txt` con el commit y PASS/FAIL por ID de prueba. Las capturas del navegador van en `evidencia/capturas/` con el nombre de la columna «Captura».

| Req. | Pantalla | Servicio(s) | Prueba(s) automatizada(s) | Resultado | Captura sugerida |
|---|---|---|---|---|---|
| R01 Catálogo | P00, P01 | S01, S20, G02 | T15 | ver evidencia | `01_catalogo.png` |
| R02 Registro +18 | P03 | S04 | T07, T08, T09 | ver evidencia | `02_registro.png` |
| R03 Login seguro | P03 | S02 | T10, T11, T14 | ver evidencia | `03_login.png` |
| R04 Perfil | P03, P02 | S03, S11, S21 | T70, T71 | ver evidencia | `04_perfil.png` |
| R05 Pedido con precio oficial y reserva | P02 | S05, I01, I02, I03 | T16, T17, T22, T23, T24, T38, **T61** (concurrencia), **T73–T77** (Idempotency-Key) | ver evidencia | `05_checkout.png` |
| R06 Costo de despacho | P02 | S05 (`SP_CREAR_PEDIDO`) | T16 (gratis ≤ 3 km), T18 (tarifa $2.990) | ver evidencia | `06_total_envio.png` |
| R07 Pago confirmado por el proveedor | P02, P05, P03 | S08, S10, S22 | T25–T35, **T78–T80, T82** (outbox), `prueba_outbox.py` (pago con Delivery y Notifications caídos) | ver evidencia | `07_pasarela.png`, `08_pago_ok.png` |
| R08 Boleta y reenvío | P03, P04 | S09, S16, I08 | T36, T37 | ver evidencia | `09_boleta.png` |
| R09 Historial y seguimiento | P03 | S06, S07, G01 | T19, T21, T43, T45, T60 | ver evidencia | `10_detalle_graphql.png` |
| R10 Anulación con liberación de stock | P03 | S12, I03 | T39, T40, T41, T42, **T81** (no se anula un pedido pagado) | ver evidencia | `11_anulacion.png` |
| R11 Administración de productos | P04 | S13, S14, S15, G02 | T52, T56, T61 (creación por ADMIN) | ver evidencia | `12_admin_productos.png` |
| R12 Despacho con verificación de edad | P04 | S18, S19, I07 | T51, T57, T58, T59, T60 | ver evidencia | `13_despacho.png` |
| R13 Reporte de ventas | P04 | S17 | T54, T55 | ver evidencia | `14_reporte.png` |
| R14 Expiración de impagos | — (job) | `JOB_EXPIRAR_PEDIDOS`, `JOB_LIBERAR_RESERVAS` | Manual: crear un pedido, esperar 16 min y comprobar `ANULADO` y el stock restituido | ver evidencia | `15_expiracion.png` |
| Seguridad transversal | — | Gateway, todos | T01–T06, T12–T14, T20, T44, T46–T50, T62, T72, T83 |
| Identidades técnicas entre servicios | — | I01–I08 | `docker compose --profile test run --rm tester` (22 casos) |
| Secretos por contenedor | — | todos | `python scripts/verificar_secretos.py` |
| Contratos de error | — | S05, S08, S11, S13 | T76, T77, T79, T84, T85 | ver evidencia | — |
| Resiliencia y persistencia | — | orders, inventory, payments, graphql | T63–T69 (`--resiliencia`), `prueba_persistencia.py` (down/up completo), `prueba_outbox.py` | ver evidencia | — |

## Cómo producir la evidencia de la entrega

```bash
python scripts/gen_secrets.py
docker compose up -d --build                 # esperar a que `docker compose ps` muestre todo healthy
python scripts/smoke_test.py --resiliencia   # → evidencia/smoke_*_resiliencia.txt
docker compose --profile test run --rm tester > evidencia/identidades.txt
python scripts/verificar_secretos.py         # → evidencia/secretos.txt
python scripts/prueba_outbox.py              # → evidencia/outbox.txt
python scripts/prueba_persistencia.py        # → evidencia/persistencia.txt
python scripts/load_test.py                  # → evidencia/carga_*.md (pegar en el ADR-001)
docker compose ps > evidencia/compose_ps.txt
```
Después se hace el recorrido manual en <http://localhost:8080>: registro → catálogo → carrito → confirmar → pagar en la pasarela → detalle y boleta → login `despacho@craftbeer.cl` → entregar con cédula verificada. Se guardan las capturas de la tabla.
