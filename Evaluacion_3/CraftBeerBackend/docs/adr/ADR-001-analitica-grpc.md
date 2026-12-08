# ADR-001 — Servicio de analítica y comunicación gRPC

- **Estado:** Aceptado (se revisa con los resultados de `scripts/load_test.py`)
- **Fecha:** diciembre 2026
- **Módulo:** 9 · Criterio C7

## 1. Contexto: caracterización de la carga

Craft & Beer es una cervecería artesanal con venta online y despacho local. Las cifras siguientes son una **proyección**: hipótesis del equipo basadas en el tamaño del negocio, no datos históricos. La **medición** está en la sección 5.

| Variable | Valor proyectado | Supuesto |
|---|---|---|
| Productos en el catálogo | 7 hoy, hasta 60 | Línea propia + temporadas |
| Clientes registrados | 2.000 el primer año | Comuna y alrededores |
| Pedidos por día (normal / peak) | 40 / 150 | Peak: Fiestas Patrias, fin de año y Black Friday (×4) |
| Concentración en la hora peak | 25 % del día (viernes 19–22 h) | ≈ 38 pedidos/h en un día peak |
| Solicitudes HTTP por pedido | ≈ 25 (navegación, catálogo, checkout, pago, seguimiento) | Medido en el frontend: P01 + P02 + P03 |
| Tasa en hora peak | 38 × 25 / 3600 ≈ **0,26 req/s** promedio; ×10 de ráfaga = **2,6 req/s** | Ráfagas por campañas en redes sociales |
| Usuarios concurrentes en el peak | 20–30 | |
| Tamaño de los mensajes | Pedido < 2 KB, página de catálogo de 20 ítems ≈ 3 KB, resumen GraphQL < 2 KB | JSON medido |
| Volumen para analítica | 150 ventas/día × 365 ≈ **55.000 filas/año** en VENTA | Agregación diaria por fecha |
| Latencia esperada | Catálogo < 300 ms; checkout < 800 ms (p95) | Experiencia de compra móvil |
| Necesidad de streaming | **No.** Un pedido cambia de estado unas 4 veces en horas; el cliente consulta «Mis pedidos». El despacho lo operan 1–3 personas desde la cola | No hay seguimiento GPS en tiempo real en el caso |

## 2. Opciones evaluadas

### Analítica
| Opción | Ventajas | Desventajas |
|---|---|---|
| **A1. Consulta agregada en payments (dueño de VENTA)** con índice `IX_VENTA_FECHA` | Sin infraestructura extra; datos consistentes al instante; 55.000 filas/año es trivial para Oracle | Comparte CPU con las transacciones de pago |
| A2. Servicio de analítica separado alimentado por eventos (outbox → cola) | Aísla la carga de lectura pesada; permite cubos e histórico | Agrega cola, consumidor, réplica de datos y consistencia eventual, para un reporte de pocas consultas al día |
| A3. Data warehouse o big data | Escala a millones de filas | Desproporcionado: costo y operación sin beneficio con este volumen |

### Comunicación interna
| Opción | Ventajas | Desventajas |
|---|---|---|
| **B1. REST/JSON interno (actual)** | Mismo stack que el Gateway; fácil de depurar; JSON < 2 KB | Mensajes sin tipado estricto (mitigado con records de C# y validación) |
| B2. gRPC unary entre orders e inventory | Contrato `.proto` tipado; HTTP/2 y binario | Con mensajes < 2 KB y ~3 req/s, el ahorro de serialización es de microsegundos; agrega certificados (HTTP/2 + TLS), otra herramienta y otro contrato |
| B3. gRPC server-streaming para el seguimiento del pedido | Entrega eventos al instante | No hay requisito de tiempo real; el navegador no habla gRPC nativo (necesitaría gRPC-Web o SSE y otro adaptador) |

## 3. Decisión

1. **No se implementa un servicio de analítica separado (A1).** El reporte de ventas (S17) es una consulta `GROUP BY TRUNC(FECHA)` en payments, el dueño de los datos de venta, con el índice `IX_VENTA_FECHA`. Solo acceden ADMIN y DUENO, con un rango máximo de 366 días. No usa datos personales: agrega montos y cantidades.
2. **No se implementa gRPC (B1).** La comunicación interna sigue en REST/JSON con identidad de servicio (`X-Service-Key`), timeouts y manejo de errores. El costo real de un salto interno se **mide** (sección 5) en vez de suponerlo.
3. **No se usa streaming.** El seguimiento se resuelve consultando el pedido (S06/G01).

## 4. Objetivos (umbrales de aceptación)

La alternativa elegida tiene que cumplir esto con **al menos 3 veces la ráfaga proyectada** (2,6 → ≥ 8 req/s en total). La prueba usa 6 req/s **por escenario**, con 5 escenarios en paralelo, es decir **30 req/s: unas 11 veces la ráfaga**.

| Escenario | p95 máximo | Error máximo |
|---|---|---|
| E1 Catálogo `GET /products` | 300 ms | 1 % |
| E2 Crear pedido `POST /orders` (3 servicios, bloqueo de fila sobre **el mismo** producto: peor caso) | 800 ms | 1 % |
| E3 Resumen GraphQL (orders + inventory) | 500 ms | 1 % |
| E4 Pedido REST `GET /orders/{id}` (línea base de 1 salto) | 300 ms | 1 % |
| E5 Reporte de ventas, 365 días | 1.500 ms | 1 % |

Las respuestas 429 del rate limit se informan aparte: muestran que la protección funciona, no son una falla de capacidad.

## 5. Evidencia (medición)

Procedimiento reproducible:
```bash
docker compose up -d --build
python scripts/load_test.py --duracion 60 --rps 6
```
El script registra el entorno (commit, CPU, sistema operativo), los datos usados, la concurrencia, la duración, p50/p95/p99, el throughput, los errores y la CPU y memoria por contenedor (`docker stats`). Deja `evidencia/carga_<fecha>.md` y `.json`, y estima el **costo de un salto REST interno** como p50(E3) − p50(E4).

### Resultados (medición original, 7-dic-2026)
Despliegue completo con `docker compose` en el PC del equipo (Windows 11, 12 CPU lógicas, Docker Desktop), 60 s a 6 req/s por escenario, con los 5 escenarios en paralelo (30 req/s en total), sobre la versión entregada:

| Escenario | Solicitudes | OK | Error % | Throughput (req/s) | p50 ms | p95 ms | p99 ms | Umbral p95 | Cumple |
|---|---|---|---|---|---|---|---|---|---|
| E1 Catálogo (GET /products) | 361 | 361 | 0.0 | 6.01 | 12.0 | 24.4 | 28.8 | 300 | Sí |
| E2 Crear pedido (POST /orders) | 361 | 361 | 0.0 | 6.01 | 20.1 | 30.8 | 39.7 | 800 | Sí |
| E3 Resumen pedido (GraphQL) | 361 | 361 | 0.0 | 6.01 | 15.3 | 28.4 | 31.9 | 500 | Sí |
| E4 Pedido (GET /orders/{id}) | 361 | 361 | 0.0 | 6.01 | 13.7 | 26.8 | 29.8 | 300 | Sí |
| E5 Reporte ventas 365 d | 361 | 361 | 0.0 | 6.01 | 14.0 | 27.6 | 29.0 | 1500 | Sí |

- **Costo medido de un salto REST interno adicional (p50 E3 − p50 E4): 1,6 ms.** Es el ahorro máximo que podría aportar gRPC por salto, y es despreciable frente a los umbrales. Esto **confirma la decisión de no implementar gRPC** (sección 3).
- Recursos en el pico: Oracle ≈ 2,1 GB de memoria (el mayor consumidor); Gateway hasta 59 % de un núcleo; el resto de los servicios por debajo de 140 MiB.
- Si algún escenario **no** cumple en una ejecución futura, se informa igual y se aplica la sección 7 antes de cambiar de protocolo. Para la entrega se repite la medición desde el repositorio clonado, de modo que la evidencia incluya el hash del commit.

## 6. Consecuencias

- (+) Menos piezas: no hay `.proto`, certificados HTTP/2 internos, broker ni réplica de datos de ventas.
- (+) El reporte siempre está al día (no hay consistencia eventual).
- (−) El reporte comparte la base y la CPU de payments. Con el límite de 366 días, el índice y el acceso limitado a 2 roles, el impacto medido debe ser bajo (E5 y CPU de oracle/payments en la sección 5).
- (−) Si en el futuro se necesitan tableros en tiempo real o seguimiento GPS, habrá que agregar componentes (sección 7).

## 7. Criterios de revisión (cuándo cambiar la decisión)

| Señal medida | Acción |
|---|---|
| Más de 2.000 pedidos/día sostenidos, o p95 de E5 > 1,5 s con más de 1 millón de filas | Servicio de analítica (A2) alimentado por un **outbox** desde payments, con su propio esquema y datos anonimizados |
| Requisito de seguimiento en tiempo real (< 5 s) o GPS del repartidor | gRPC **server-streaming** delivery → servicio de seguimiento, con deadlines, reconexión por último evento recibido y adaptador **SSE** hacia el navegador |
| Costo del salto interno (E3 − E4) > 20 % del presupuesto de p95 o > 50 ms | Primero optimizar (pool de conexiones, `HttpClientFactory`, caché de catálogo). Solo si persiste, gRPC unary orders ↔ inventory |
| E2 no cumple por contención en el bloqueo de fila | Reservas por lote o un contador de stock particionado; el protocolo no es el cuello de botella |

## Referencias
- gRPC core concepts y deadlines: <https://grpc.io/docs/what-is-grpc/core-concepts/>, <https://grpc.io/docs/guides/deadlines/>
- Guía de la evaluación, módulo 9: «no supongan que toda consulta de reporte necesita big data».
