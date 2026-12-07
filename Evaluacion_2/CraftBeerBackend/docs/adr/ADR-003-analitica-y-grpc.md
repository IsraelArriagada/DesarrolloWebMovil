# ADR-003 — Analítica de ventas y aplicabilidad de gRPC

**Estado:** aceptado · **Criterios:** C7.1 (C7.2 no aplica: se justifica no implementar gRPC)

## Caracterización de la demanda
Craft & Beer es una cervecería artesanal con venta online local y despacho propio. **Supuestos de dimensionamiento** (no son mediciones de producción):

| Variable | Valor supuesto | Razonamiento |
|---|---|---|
| Pedidos al día | 50 – 300 (picos en fin de semana y fechas como Fiestas Patrias) | tienda local con 7 productos y un chofer |
| Llamadas internas por pedido | ~8 (elegibilidad, reserva, consulta del pedido, 4 efectos del pago, sincronización de despacho) | se obtiene del código |
| Peticiones internas en el peor minuto | menos de 50 | 300 pedidos concentrados en 1 hora ≈ 5 pedidos/min × 8 llamadas |
| Tamaño de un mensaje | menos de 2 KB en JSON | un pedido tiene pocos ítems |
| Reportes | el dueño revisa las ventas del día o del mes | `GET /reports/sales` con rango de hasta 366 días |

## Decisión sobre gRPC: no aplicarlo por ahora
gRPC conviene cuando hay **mucho tráfico interno**, mensajes grandes, *streaming* o necesidad de contratos fuertemente tipados entre muchos equipos. Con menos de 1 petición interna por segundo y mensajes de menos de 2 KB, el ahorro de serializar en binario (unos milisegundos por llamada) no se nota frente al tiempo de Oracle. Además:
- Ocelot y HotChocolate ya hablan HTTP/JSON. gRPC obligaría a configurar HTTP/2 entre contenedores y a mantener archivos `.proto` y su generación de código.
- JSON se puede revisar con curl, logs y Postman, lo que hoy ayuda más que el rendimiento.

**Cuándo reconsiderarlo:** si se miden más de 50 peticiones internas por segundo sostenidas, latencias p95 de más de 100 ms atribuibles a la serialización, o si aparece una necesidad de *streaming*, como el seguimiento del chofer en tiempo real. La medición se haría con el `X-Correlation-Id` que ya existe y con tiempos por llamada en los logs.

## Decisión sobre analítica
- Las ventas se registran en la tabla `VENTA` (esquema PAYMENTS) **en la misma transacción que el pago**: el reporte nunca cuenta un pago que no existe.
- El reporte agrega con SQL (`GROUP BY TRUNC(FECHA)`) sobre un rango limitado a 366 días y solo lo ven ADMIN y DUEÑO.
- Si el volumen crece, el siguiente paso es una **vista materializada diaria**. Un *data warehouse* aparte no se justifica para este volumen.
