# Módulo 8 — Separación privada y agregaciones GraphQL

## Clasificación de servicios por naturaleza

| Servicio | Naturaleza | Responsabilidad | Datos propios | Contrato | Dependencias | Por qué está separado |
|---|---|---|---|---|---|---|
| clients | Transaccional (identidad) | Registro, login, perfil | USUARIO, CLIENTE | REST S02–S04, S11, S21, I01 | Oracle | Datos personales y credenciales aislados |
| inventory | Transaccional de alta lectura | Catálogo y reservas | PRODUCTO, RESERVA_STOCK | REST S01, S13–S15, S20, I02–I05 | Oracle | Lectura masiva y bloqueo de stock |
| orders | Transaccional | Ciclo de vida del pedido | PEDIDO, DETALLE | REST S05–S07, S12, I06 | clients, inventory | Autoridad sobre el estado del pedido |
| payments | Transaccional + reporte | Pago, venta, boleta, reporte | PAGO, VENTA, BOLETA | REST S08–S10, S16, S17 | orders, inventory, delivery, notifications | Integración externa y secreto HMAC aislados |
| delivery | Transaccional | Despacho | ORDEN_DESPACHO | REST S18, S19, I07 | orders | Rol y regla legal propios |
| notifications | Asíncrono | Correo | NOTIFICACION_COLA | REST I08 + worker | proveedor de correo | Fallos sin impacto en el pago |
| graphql | **Agregación** | Composición de lecturas | Ninguno | GraphQL G01, G02 | orders, inventory (REST) | No tiene base de datos ni reglas transaccionales |
| Analítica | Ver ADR-001 | El reporte de ventas es una consulta agregada en payments | — | S17 | — | No se justifica un servicio aparte con la carga actual |

El GraphQL Gateway y el administrador de secretos **no tienen acceso público directo**: graphql solo está en la red `backend` y se alcanza por la ruta R21 del API Gateway con un JWT. Los secretos son archivos montados por contenedor.

## Schema (SDL equivalente al generado por HotChocolate)

```graphql
type Query {
  catalogo(categoria: String, first: Int, after: String, last: Int, before: String): CatalogoConnection   # @authorize
  resumenPedido(id: Long!): Pedido                                                                        # @authorize
}
type Pedido {
  id: Long!  referencia: String!  estado: String!
  idCliente: Long!          # @authorize(roles: [ADMIN, CAJERO, DUENO])
  subtotal: Long!  costoEnvio: Long!  total: Long!  direccion: String!
  items: [ItemPedido]
}
type ItemPedido { idProducto: Long!  nombre: String!  precioUnitario: Long!  cantidad: Int!
  producto: Producto!       # resolver ItemPedidoExt → ProductoByIdDataLoader (batch)
}
type Producto { id: Long!  nombre: String!  categoria: String!  precio: Long!  stock: Long!  disponible: Boolean!
  stockInterno: Long!       # @authorize(roles: [ADMIN, CAJERO, DUENO])
}
type CatalogoConnection { nodes: [Producto!]  edges: [...]  pageInfo: PageInfo!  totalCount: Int! }
```

| Resolver | Archivo | Qué hace |
|---|---|---|
| `Query.Catalogo` | `GraphQLGateway/Schema.cs` | `GET inventory /products` con la identidad del usuario; paginación de máximo 20 |
| `Query.ResumenPedido` | ídem | `GET orders /orders/{id}` reenviando `X-User-Id` y `X-User-Role`. **orders** aplica la propiedad; si responde 404, el resolver devuelve `null` sin revelar que el pedido existe |
| `ItemPedidoExt.Producto` | ídem | `ProductoByIdDataLoader` → **una sola** llamada `POST inventory /products/batch` para N ítems (evita N+1) |
| `ProductoExt.StockInterno` | ídem | Autorización por campo |

## Controles aplicados

| Control | Valor | Prueba |
|---|---|---|
| Identidad verificada | JWT validado en el Gateway, identidad reenviada a los servicios | T46 (sin token → 401) |
| Autorización por recurso | Propiedad del pedido la valida orders | T45 |
| Autorización por campo | `idCliente` y `stockInterno` solo para staff | T44, T47, T56 |
| Paginación | `MaxPageSize = 20` | T49 |
| Profundidad | `AddMaxExecutionDepthRule(5)` | — |
| Costo | Complejidad máxima de 150 (`catalogo` = 2, `resumenPedido` = 10, `producto` = 5) | T48 |
| Plazo | `ExecutionTimeout = 10 s`; además, timeout de 8 s en el Gateway | — |
| Introspección | Solo en Development | T50 |
| Errores parciales | Si inventory cae, la respuesta trae `errors` sin stack trace | T64 |
| Batching | DataLoader → `/products/batch` (de 1 a 50 ids) | — |

## Consulta de prueba y respuesta (datos ficticios)

```graphql
query Resumen($id: Long!) {
  resumenPedido(id: $id) {
    referencia estado total
    items { nombre cantidad precioUnitario producto { categoria disponible precio } }
  }
}
```
```json
{ "data": { "resumenPedido": { "referencia": "PED-9F2C1A7B3D10", "estado": "PAGADO", "total": 20960,
  "items": [ { "nombre": "IPA Tropical 355ml", "cantidad": 2, "precioUnitario": 3990,
               "producto": { "categoria": "Botellas", "disponible": true, "precio": 3990 } } ] } } }
```

## Integración con una pantalla real del frontend

- **P03 Mis pedidos → «Ver»** (`frontend/js/cuenta.js`, `Q_RESUMEN`): muestra el detalle con el precio que se pagó (orders) junto al precio y la disponibilidad actuales (inventory). Si inventory no responde, avisa que «algunos datos del catálogo no están disponibles».
- **P04 Gestión → Productos e inventario** (`frontend/js/admin.js`, `Q_CATALOGO`): pide `stockInterno`, que solo resuelve para el personal.

El navegador llama a `POST /api/v1/graphql` (mismo origen, a través de nginx y del Gateway). No conoce la dirección del GraphQL Gateway ni de los subsistemas, que viven en la red interna.
