# Resultados consolidados (generado por `scripts/e2e/consolidar.py`)

Versión evaluada: **rama evaluacion-3, commit 0da91aa304d39ab3c16037687c572d56076e0784**. Corridas oficiales: RUN01, RUN02, RUN03.

## Ejecuciones

| Corrida | Vista | Viewport | Emulación | Inicio | Fin | Aprobadas | Fallidas | Bloqueadas | No ejecutadas |
|---|---|---|---|---|---|---|---|---|---|
| RUN01 | escritorio | 1366x768 | No | 2026-12-08T14:15:20-03:00 | 2026-12-08T14:17:32-03:00 | 22 | 0 | 0 | 0 |
| RUN02 | escritorio | 1366x768 | No | 2026-12-08T14:19:12-03:00 | 2026-12-08T14:21:19-03:00 | 22 | 0 | 0 | 0 |
| RUN03 | movil | 412x839 | Sí: emulación de Pixel 7 (no es un dispositivo físico) | 2026-12-08T14:22:49-03:00 | 2026-12-08T14:24:20-03:00 | 19 | 0 | 0 | 3 |

Total de **ejecuciones** (repeticiones incluidas): 66 — APROBADA 63, NO_EJECUTADA 3

## Resultado por prueba distinta (consolidación de repeticiones)

Regla definida antes de resumir (protocolo §1): una prueba es *aprobada consistente* si está APROBADA en todas las corridas en que se ejecutó; si falla en alguna, es *intermitente* y cuenta como no aprobada.

| Prueba | Flujo | Crítica | RUN01 | RUN02 | RUN03 | Consolidado |
|---|---|---|---|---|---|---|
| P01 | F01 Consultar catálogo | sí | APROBADA | APROBADA | APROBADA | APROBADA (consistente) |
| P02 | F02 Registro de cliente +18 | sí | APROBADA | APROBADA | APROBADA | APROBADA (consistente) |
| P03 | F02 Registro de menor de edad |  | APROBADA | APROBADA | APROBADA | APROBADA (consistente) |
| P04 | F03 Login con clave incorrecta |  | APROBADA | APROBADA | APROBADA | APROBADA (consistente) |
| P05 | F03 Login y acceso a Mis pedidos | sí | APROBADA | APROBADA | APROBADA | APROBADA (consistente) |
| P06 | F05 Crear pedido desde el carrito | sí | APROBADA | APROBADA | APROBADA | APROBADA (consistente) |
| P07 | F07 Pagar pedido (pasarela de prueba + webhook HMAC) | sí | APROBADA | APROBADA | APROBADA | APROBADA (consistente) |
| P08 | F07 Persistencia tras nueva sesión | sí | APROBADA | APROBADA | APROBADA | APROBADA (consistente) |
| P09 | F07 Reintento del pago (webhook duplicado) | sí | APROBADA | APROBADA | APROBADA | APROBADA (consistente) |
| P10 | F05 Reintento de compra (doble clic) |  | APROBADA | APROBADA | APROBADA | APROBADA (consistente) |
| P11 | F05 Cantidad fuera de límite |  | APROBADA | APROBADA | APROBADA | APROBADA (consistente) |
| P12 | Acceso sin sesión | sí | APROBADA | APROBADA | APROBADA | APROBADA (consistente) |
| P13 | Sesión expirada | sí | APROBADA | APROBADA | APROBADA | APROBADA (consistente) |
| P14 | Rol sin permiso | sí | APROBADA | APROBADA | APROBADA | APROBADA (consistente) |
| P15 | Recurso ajeno (REST y GraphQL) | sí | APROBADA | APROBADA | APROBADA | APROBADA (consistente) |
| P16 | G01 Agregación GraphQL en pantalla | sí | APROBADA | APROBADA | APROBADA | APROBADA (consistente) |
| P17 | GraphQL: consulta sobre el límite |  | APROBADA | APROBADA | APROBADA | APROBADA (consistente) |
| P18 | GraphQL con dependencia caída |  | APROBADA | APROBADA | NO_EJECUTADA | APROBADA (consistente) |
| P19 | Compra con orders caído y recuperación |  | APROBADA | APROBADA | NO_EJECUTADA | APROBADA (consistente) |
| P20 | Webhook con firma inválida | sí | APROBADA | APROBADA | APROBADA | APROBADA (consistente) |
| P21 | Vault: mínimo privilegio por servicio |  | APROBADA | APROBADA | NO_EJECUTADA | APROBADA (consistente) |
| P22 | F07 Pago rechazado por el proveedor |  | APROBADA | APROBADA | APROBADA | APROBADA (consistente) |
| P23 | F14 Expiración de pedidos impagos (manual, espera de 16 min) |  | — | — | — | NO EJECUTADA |

## Indicadores de ejecución

- Pruebas distintas planificadas (E2E): **23** (P01–P22 automatizadas + P23 manual).
- **Ejecución del plan** = distintas con resultado aprobado o fallido / planificadas = 22/23 = **95.7 %**. No ejecutadas: 1 (P23). Bloqueadas: 0.
- **Aprobación observada** = distintas aprobadas de forma consistente / distintas ejecutadas = 22/22 = **100.0 %**. Intermitentes: 0.
- Recorridos críticos repetidos en ≥ 2 corridas independientes: 13 de 13 pruebas críticas.
- Pruebas aprobadas en la vista móvil (RUN03): 19.

