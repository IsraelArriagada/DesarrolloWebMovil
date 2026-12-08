# Guion del video — Evaluación 3: módulo Pedidos + Pagos (≈ 10–12 min)

**Qué pide el profesor:** demostrar un módulo del software integrado "como si se lo vendieras a un jefe de proyecto y a su equipo", mostrando la evidencia en cada contenedor:
1. **Frontend:** en el navegador, la pestaña **Red** muestra que el frontend llamó al API Gateway.
2. **API Gateway:** su log muestra que pidió validación al **Auth Service** o al **Secret Manager** y cómo enrutó la llamada al backend.
3. **Auth Service:** su log muestra que validó la autenticación o autorización **antes** del enrutamiento.
4. **Backend:** su log muestra que permitió o impidió la llamada verificando sus secretos.
5. **Persistencia:** el log muestra que se consultó o modificó la base de datos.

Módulo elegido: **Pedidos (orders) y Pagos (payments)**, que el profesor sugirió como los más relevantes.

> **Reglas:** no mostrar la carpeta `secrets/`, contraseñas ni tokens. Si te equivocas, no borres nada: los cambios hechos durante la defensa son una versión nueva.

---

## Preparación (no se graba)

1. Docker Desktop con **Engine running**, y doble clic en `LEVANTAR_SISTEMA.cmd` hasta que diga TODO HEALTHY.
2. Abre **dos ventanas de PowerShell** en `Descargas\Evaluacion3_CraftBeer`, con letra grande (Ctrl + rueda del mouse):
   - **Ventana A (logs en vivo):**
     ```powershell
     docker compose logs -f --since 1s gateway auth orders payments
     ```
     *(Cada línea empieza con el nombre del contenedor: `gateway-1 |`, `auth-1 |`, …).*
   - **Ventana B (comandos):** déjala lista para los comandos de abajo.
3. Chrome en `http://localhost:8080/cuenta.html` → **F12** → pestaña **Red (Network)** → filtro **Fetch/XHR** → marca **"Conservar registro" (Preserve log)**.
4. Crea antes una cuenta de cliente para la demo (por ejemplo `demo@prueba.cl`), o regístrala en cámara en la Parte 2.

---

## Parte 1 — Presentación (0:00 – 1:30)

- "Craft & Beer es una tienda de cerveza artesanal. Hoy les muestro el módulo de **pedidos y pagos** funcionando de punta a punta: desde el navegador hasta la base de datos, pasando por el API Gateway, el Auth Service, el administrador de secretos y los microservicios."
- Muestra el diagrama de `docs/eval3/03_recorrido_solicitudes.md` (abierto en GitHub o VS Code): "Cada acción del usuario lleva un identificador, el **cid**, que aparece en todos los contenedores. Así se sigue una compra completa."
- En la Ventana B:
  ```powershell
  docker compose ps
  ```
  "Estos son los 13 contenedores: web, gateway, auth, vault, graphql, los servicios y Oracle, todos *healthy*. Las versiones y el commit están en el informe."

## Parte 2 — Crear un pedido: los 5 puntos (1:30 – 5:00)

1. En Chrome, **inicia sesión** con la cuenta de demo → **Productos** → **+ Agregar** → carrito → marca "mayor de 18" → **Confirmar pedido**.
2. **Punto 1 — Frontend → Gateway:** en la pestaña Red, haz clic en la petición **`orders`** (POST).
   - **Encabezados:** URL `http://localhost:8080/api/v1/orders`, estado **201**, y en *Encabezados de solicitud* **`X-Correlation-Id: web-…`**. "El navegador llamó al API Gateway a través de `/api/v1`; nunca habla directo con un microservicio."
   - **Respuesta:** "La referencia, el subtotal, el despacho y el **total los calculó el servidor**; el navegador solo envía el producto y la cantidad."
   - Copia el valor de `X-Correlation-Id`.
3. En la Ventana B, pega el cid:
   ```powershell
   python scripts\ver_cadena.py web-XXXXXXXXXXXX
   ```
   Recorre la salida de arriba hacia abajo:
   - **Punto 2 — API GATEWAY:** `GW <- POST /api/v1/orders … con JWT` → `GW AUTH: consulta a Auth Service POST /auth/authorize -> autenticado sub=… rol=CLIENTE, autorización PERMITIDA` → `GW -> ENRUTADO a POST http://orders:8080/orders … respuesta 201`. "El Gateway no valida el token por su cuenta: **le pregunta al Auth Service** y solo entonces enruta a orders."
   - **Punto 3 — AUTH SERVICE:** `VALIDACIÓN: token válido (firma, emisor, audiencia, expiración) … AUTORIZACIÓN POST /api/v1/orders -> PERMITIDO (… requiere CLIENTE)`. Fíjate en la hora: "Ocurre **antes** de la línea ENRUTADO del Gateway."
   - **Punto 4 — ORDERS (backend + secretos):** `SECRETOS: PERMITIDO POST /orders: X-Gateway-Token = GATEWAY_INTERNAL_TOKEN (Vault) -> viene del API Gateway`. "Orders comprobó que la llamada trae el secreto del Gateway, que **obtuvo de Vault**." Luego orders llama a clients e inventory con **su propia clave** (`X-Service-Key = SVC_ORDERS_KEY`).
   - **Punto 5 — PERSISTENCIA:** `BD ORDERS [tx] BEGIN TRANSACTION` → `PROCEDIMIENTO: SP_CREAR_PEDIDO -> OK o_id=…` → `MODIFICACIÓN: INSERT INTO DETALLE_PEDIDO … 1 fila(s)` → `COMMIT`, más `BD INVENTORY PROCEDIMIENTO: SP_RESERVAR_STOCK`. "Cabecera, detalle y reserva en una transacción."
4. **Persistencia vista desde la base, no desde la pantalla.** Copia la referencia `PED-…`:
   ```powershell
   python scripts\ver_bd.py PED-XXXXXXXXXXXX
   ```
   "Esto es una consulta SQL directa a Oracle: el pedido está en `PENDIENTE_PAGO`, con su detalle y la reserva de stock."
5. **Secret Manager:**
   ```powershell
   docker compose logs orders | findstr SecretManager
   ```
   "Al arrancar, orders pidió a Vault **solo** sus secretos, con su propio token; los valores nunca se escriben en el log."

## Parte 3 — Pagar el pedido (5:00 – 8:00)

1. En el carrito, **Pagar** → se abre la **pasarela de prueba** (aclara: "es un doble del proveedor real, con el mismo contrato") → **Aprobar pago** → vuelves a "Mis pedidos" con el estado **PAGADO**.
2. **Punto 1:** en la pestaña Red, `POST /api/v1/payments` → 200 con `checkoutUrl`. Copia su cid y ejecuta `python scripts\ver_cadena.py web-…`:
   - Gateway → Auth (`… /api/v1/payments -> PERMITIDO`) → `ENRUTADO a http://payments:8080/payments`.
   - payments: `SECRETOS: PERMITIDO …` → `BD PAYMENTS MODIFICACIÓN: INSERT INTO PAGO … 1 fila(s)` → `PAGO iniciado: … monto 3990 (definido por el servidor)`.
3. **La confirmación del pago no viene del navegador sino del proveedor (webhook).** Usa el número de pedido (`id`):
   ```powershell
   python scripts\ver_cadena.py pasarela-ID-
   ```
   - Gateway: `POST /api/v1/payments/webhook … sin JWT` → "Ruta pública: no la protege el Auth Service, la protege la **firma**."
   - **Punto 4 — payments:** `SECRETOS: webhook ACEPTADO: firma HMAC-SHA256 verificada con WEBHOOK_SECRET (Vault)`.
   - **Punto 5:** `BD PAYMENTS [tx] BEGIN` → `SP_CONFIRMAR_PAGO` → 4 × `INSERT INTO OUTBOX_EVENTO` → `COMMIT`.
   - **orders:** `SECRETOS: PERMITIDO PATCH /orders/ID/status: X-Service-Key = SVC_PAYMENTS_KEY (Vault) -> llamada del servicio 'payments'` → `UPDATE PEDIDO SET ESTADO=… 1 fila(s)` → `PEDIDO ID: PENDIENTE_PAGO -> PAGADO (fijado por el servicio 'payments')`. "Solo payments puede marcar un pedido como pagado."
4. `python scripts\ver_bd.py PED-…` → PEDIDO **PAGADO**, PAGO **APROBADO**, 1 VENTA, BOLETA, OUTBOX **ENVIADO** ×4.
5. En Chrome, **F5** (recargar): el pedido sigue PAGADO → **Ver boleta**.

## Parte 4 — Cuando algo debe fallar (8:00 – 10:30)

Muestra que el sistema **impide** lo indebido. La Ventana A con logs en vivo sirve aquí.
1. **Sin sesión:** en Chrome, **Salir**. En la Ventana B:
   ```powershell
   curl.exe -i http://localhost:8080/api/v1/orders/me
   ```
   → **401**. Ventana A, gateway: `GW -> 401 NO enrutado … la petición no trae JWT`. "orders nunca la recibió."
2. **Rol sin permiso:** inicia sesión como cliente y, en la **Consola** de F12, pega:
   ```js
   api('/products', {method:'POST', body:{nombre:'x', categoria:'Botellas', precio:1, stock:1}})
   ```
   → **403**. Auth: `AUTORIZACIÓN POST /api/v1/products -> DENEGADO (… requiere ADMIN)`. Gateway: `GW -> 403 NO enrutado … Auth Service: rol no autorizado`.
3. **Webhook falso (alguien intenta marcar un pedido como pagado):**
   ```powershell
   curl.exe -i -X POST http://localhost:8080/api/v1/payments/webhook -H "Content-Type: application/json" -H "X-Signature: 0000" -d "{\"orderId\":1,\"txId\":\"FALSO\",\"amount\":1,\"status\":\"APPROVED\"}"
   ```
   → **401**. payments: `SECRETOS: webhook RECHAZADO: la firma X-Signature no coincide con HMAC-SHA256(WEBHOOK_SECRET de Vault) -> 401`.
4. **Secret Manager con mínimo privilegio:**
   ```powershell
   python scripts\verificar_secretos.py
   ```
   Señala `orders: Vault entrega DB_ORDERS_PWD` y `orders: Vault NIEGA WEBHOOK_SECRET`. "Si alguien compromete orders, Vault no le entrega el secreto de pagos."

## Parte 5 — Cómo sabemos que funciona (10:30 – 12:00)

- Abre `evidencia/eval3/RUN01/registro.md`: "No es solo esta demo. La suite automatizada repitió **22 pruebas desde el navegador** dos veces en escritorio y una en móvil, cada vez desde la base limpia: **63 de 63 ejecuciones aprobadas**. Cada prueba guarda la captura, la red, los logs por cid y la consulta a la base."
- Abre `docs/eval3/04_bitacora_e_incidencias.md`: "Los ensayos encontraron 3 defectos reales. Por ejemplo, **INC-01**: toda ruta protegida daba 401 porque el Gateway enviaba la consulta al Auth Service sin `Content-Length`. Se corrigió y se revalidó. Los registros con fallas se conservan."
- **Límites, dichos con honestidad:** la pasarela y el correo son dobles de prueba, el móvil es emulado, Vault está en modo de laboratorio, R14 no se probó y no hay pruebas de rendimiento. "Por eso **no** decimos que está listo para producción; decimos que el módulo de pedidos y pagos **cumple su objetivo en el entorno evaluado**, con estas evidencias."

---
**Después de grabar:** sube el video junto con el enlace al commit de la rama `evaluacion-3` y el informe `docs/eval3/INFORME_EVALUACION_3.md`.
