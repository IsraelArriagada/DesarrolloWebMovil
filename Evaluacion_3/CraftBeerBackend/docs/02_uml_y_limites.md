# Módulos 2 y 5 — UML de clases, cardinalidades y límites de microservicios

Fuentes editables en Mermaid, en `docs/uml/*.mmd`; GitHub las muestra como diagrama y se pueden abrir en <https://mermaid.live>. Las imágenes `*.svg` se generan con:
```bash
npx -y @mermaid-js/mermaid-cli -i docs/uml/dominio.mmd -o docs/uml/dominio.svg
```

| Diagrama | Fuente | Imagen |
|---|---|---|
| Dominio y servicios públicos (M2) | `uml/dominio.mmd` | `uml/dominio.svg` |
| API Gateway, políticas y GraphQL (M5) | `uml/gateway.mmd` | `uml/gateway.svg` |
| Componentes, redes y despliegue (M3/M8) | `uml/componentes.mmd` | `uml/componentes.svg` |
| Secuencia de compra, pago y despacho (M3) | `uml/secuencia_compra.mmd` | `uml/secuencia_compra.svg` |

**Notación:** `--` asociación; `-->` asociación navegable; `*--` composición (la parte no existe sin el todo); `..>` dependencia de uso (un «service» usa una clase o un contrato; **no** es una relación entre registros); `<|--` especialización. Los `namespace` agrupan las clases por microservicio, es decir, por propiedad de datos. `-` es un atributo interno que no sale en ningún DTO.

## Relaciones del dominio y la regla que justifica cada cardinalidad

| Origen | Destino | Mult. origen | Mult. destino | Regla de negocio y dónde se aplica |
|---|---|---|---|---|
| Usuario | Cliente | 1 | 0..1 | El personal (ADMIN, CAJERO, DESPACHO, DUENO) no tiene ficha de cliente; cada cliente tiene exactamente un usuario (`CLIENTE.ID_USUARIO UNIQUE NOT NULL`) |
| Cliente | Pedido | 1 | 0..* | Un cliente registrado puede no haber comprado. Cada pedido pertenece a un cliente (`PEDIDO.ID_CLIENTE NOT NULL`). Como la referencia cruza esquemas, no hay FK: Orders valida al cliente con I01 al crear el pedido |
| Pedido | DetallePedido | 1 | 1..* | Composición: un pedido confirmado tiene al menos un ítem (`POST /orders` rechaza `items` vacío con 400). No hay borradores vacíos: el **carrito vive en el navegador** y no es una clase del backend |
| DetallePedido | Producto | 0..* | 1 | Cada línea apunta a un producto. Un producto sin ventas tiene 0 líneas. Se guarda una **copia** de `nombreProducto` y `precioUnitario`, de modo que si el producto cambia de precio o deja de estar disponible, el historial y la boleta no cambian |
| Producto | ReservaStock | 1 | 0..* | Cada reserva descuenta un producto; un producto puede tener muchas reservas activas o pasadas |
| Pedido | ReservaStock | 1 | 1..* | Una reserva por ítem, enlazada por `referencia` (`ID_PEDIDO_REF`). Se crea antes que el pedido; si el pedido falla, se libera (compensación) |
| Pedido | ZonaDespacho | 0..* | 1 | Todo pedido calcula el envío con una zona; hoy existe una sola zona base |
| Pedido | Pago | 1 | 0..* | Se permiten varios intentos de pago (rechazos), pero **solo uno APROBADO** por pedido (índice único funcional `UX_PAGO_APROBADO`) |
| Pago | Venta | 1 | 0..1 | Solo un pago aprobado genera venta (`VENTA.ID_PEDIDO UNIQUE`) |
| Venta | Boleta | 1 | 1 | Cada venta emite exactamente una boleta en la misma transacción (`SP_CONFIRMAR_PAGO`) |
| Pedido | OrdenDespacho | 1 | 0..1 | La orden de despacho nace al confirmarse el pago; es idempotente por pedido (`ID_PEDIDO UNIQUE`). Los pedidos impagos o anulados no tienen orden |
| OrdenDespacho | Chofer | 0..* | 0..1 | Una orden puede no tener chofer asignado aún; un chofer atiende varias |

### Respuesta a las decisiones del módulo 2

- **¿Carrito y pedido son clases distintas?** Sí. El carrito solo existe en el navegador (`localStorage`: id y cantidad) y nunca es confiable. El `Pedido` se crea en el servidor con los precios oficiales y su reserva de stock.
- **¿Qué pasa con el historial si un producto deja de estar disponible?** El producto se oculta (`DISPONIBLE=0`, S15) y no se borra. `DetallePedido` y `Boleta.detalle` conservan nombre y precio del momento de la compra.
- **¿Qué atributos quedan internos?** `passwordHash`, `intentosFallidos`, `bloqueadoHasta` y `fechaNacimiento` no salen en ningún DTO. `idCliente` de un pedido solo lo ve el personal (autorización por campo en GraphQL). `stockInterno` solo lo ve el personal en GraphQL.

### Correspondencia entre operación UML e ID de servicio

| «service» | Operación | ID |
|---|---|---|
| CatalogService | consultarCatalogo / consultarProducto / crearProducto / actualizarProducto / cambiarDisponibilidad | S01 / S20 / S13 / S14 / S15 |
| AuthService | iniciarSesion | S02 |
| ClientService | registrarCliente / consultarMiPerfil / consultarCliente / actualizarPerfil | S04 / S03 / S21 / S11 |
| OrderService | crearPedido / listarMisPedidos / consultarPedido / anularPedido | S05 / S06 / S07 / S12 |
| PaymentService | iniciarPago / recibirNotificacion / consultarBoleta / reenviarBoleta / reporteVentas | S08 / S10 / S09 / S16 / S17 |
| DispatchService | listarOrdenes / cambiarEstado | S18 / S19 |

### Modelo interno frente a DTO

| DTO (sale al frontend) | Campos | Se omite del modelo interno |
|---|---|---|
| ProductoDTO | id, nombre, categoria, precio, stock, disponible | — (todo es catálogo público) |
| PerfilDTO | ID_CLIENTE, NOMBRE, TELEFONO, DIRECCION | correo, fecha de nacimiento, hash, intentos |
| PedidoCreadoDTO | id, referencia, subtotal, costoEnvio, total, estado | idCliente, expira, distancia |
| PedidoDTO | id, referencia, idCliente, estado, montos, direccion, creado, items | motivo de anulación, expira |
| BoletaDTO | numero, total, emitida, detalle | idVenta, idCliente |
| TokenDTO | token, rol, expiraEnMin | — |

## Límites de los microservicios (cohesión, acoplamiento y propiedad de datos)

| Servicio | Naturaleza | Datos que posee (esquema) | Por qué es un servicio separado |
|---|---|---|---|
| clients (+Auth) | Transaccional, identidad | USUARIO, CLIENTE | Datos personales y credenciales con el acceso más restringido. Emite los JWT. Cambia poco |
| inventory | Transaccional, alta lectura | PRODUCTO, RESERVA_STOCK | Es lo más leído (catálogo) y concentra la regla de no sobreventa (bloqueo de fila) |
| orders | Transaccional | PEDIDO, DETALLE_PEDIDO, ZONA_DESPACHO | Dueño del ciclo de vida y las transiciones del pedido |
| payments | Transaccional y reporte | PAGO, VENTA, BOLETA | Integra al proveedor externo (secreto HMAC aislado). Es dueño de las ventas, base del reporte (ver ADR-001) |
| delivery | Transaccional | ORDEN_DESPACHO, CHOFER | Lo opera otro rol (DESPACHO) con su propia regla legal de verificación de edad |
| notifications | Asíncrono (worker) | NOTIFICACION_COLA | Desacopla el envío de correo del pago: si el correo falla, el pago no se revierte (3 reintentos) |
| graphql | Agregación | Ninguno | Compone orders e inventory sin acceder a sus bases |
| gateway | Borde | Ninguno | Autenticación, rutas explícitas, rate limit, timeouts y cabeceras |

**Por qué no se dividió más:** `ZonaDespacho` se queda en orders porque solo se usa para calcular el total del pedido. Boleta y Venta se quedan en payments porque nacen en la misma transacción atómica que el pago aprobado. Separarlas obligaría a una transacción distribuida sin ganar nada.

Cada servicio modifica únicamente su esquema Oracle, con su propio usuario de base de datos. Las colaboraciones usan los contratos I01–I08.
