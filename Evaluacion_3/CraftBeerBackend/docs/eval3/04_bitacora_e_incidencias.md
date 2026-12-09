# Etapas 3 y 5 — Bitácora de integración, incidencias y revalidación

Todas las fechas son del 8-dic-2026, hora de Chile (UTC−03:00). Los commits están en la rama `evaluacion-3`. Las ejecuciones de ensayo se conservan sin modificar en `evidencia/eval3/ENSAYO01…03` y **no se suman** a los resultados de la versión final.

## 1. Bitácora de integración

| Inc. | Hora | Versión | Flujo | Diferencia de contrato / problema encontrado | Cambio realizado | Prueba asociada | Estado | Siguiente acción |
|---|---|---|---|---|---|---|---|---|
| I1 | 13:17 | `6394a73` | F03 y todas las rutas protegidas | No existía Auth Service; `clients` emitía el JWT y el Gateway lo validaba con una clave compartida | Nuevo contenedor `auth` (`/auth/login`, `/auth/authorize`); `clients` expone `POST /internal/credentials/verify` solo para la identidad `auth`; el Gateway delega la autenticación (`AuthServiceHandler`); la política de roles pasa al Auth Service y Ocelot exige `authz=PERMITIDO` | P04, P05, P12–P15 | Integrado | Compilar en el equipo (no posible en el entorno de desarrollo) |
| I2 | 13:17 | `6394a73` | Todos | Secretos como archivos Docker, sin *secret manager* | `vault` + `vault-init`: 15 secretos, 9 políticas, 9 tokens; `Shared/Secrets.cs` y `auth_service.py` leen de Vault; auditoría a stdout | P21, `verificar_secretos.py` | Integrado | — |
| I3 | 13:17 | `6394a73` | Todos | Sin trazabilidad entre la pantalla y los logs | `X-Correlation-Id` creado en el navegador (`api.js`) y propagado; logs de verificación de secretos (`GatewayTrustMiddleware`) y de persistencia (`Db.cs`) | todas | Integrado | — |
| I4 | 13:24 | `7253bd5` | — | — | Suite E2E (Playwright) con evidencias en 4 fuentes; protocolo v1 | P01–P22 | Lista | Ensayo |
| I5 | 13:48 | `6394a73` | — | — | **Primer arranque en Docker**: compiló sin errores; 13/13 servicios *healthy*; cada servicio leyó sus secretos de Vault | `evidencia/_eval3_up.log` | OK | Ensayo de la suite |
| I6 | 13:50 | `fa87230` | F03, F05, F07, F09 | **ENSAYO01: 7/22.** Toda ruta protegida respondía 401 → **INC-01** | ver INC-01 | P05, P06–P16 | Falla detectada | Corregir |
| I7 | 13:57 | `f4193c7` | — | Logs con ruido (SpanId/TraceId) y el Gateway decía "ENRUTADO" en un 401 | Formato de log de una línea con `cid`; "NO enrutado" cuando Ocelot registra errores | — | Corregido | Ensayo |
| I8 | 14:01 | `1be8878` | F09, C3 | **ENSAYO02: 20/22.** P15 → **INC-02**; P18 → **INC-03** | ver incidencias | P15, P18 | Falla detectada | Corregir |
| I9 | 14:06 | `499f956` | — | — | Correcciones INC-02 e INC-03; logs completos por corrida | — | Corregido | Ensayo |
| I10 | 14:07 | `499f956` | — | **ENSAYO03: 21/22.** P05 falló por una carrera del script (evaluaba la red antes de recibir la respuesta); `GW AUTH … 401` para `/health` y rutas públicas (ruido) | Script: espera de la respuesta de red; Gateway: sin consulta ni log de autenticación cuando no hay token | P05 | Corregido | Corridas oficiales |
| I11 | 14:11 | `0da91aa` | — | — | **Versión final del sistema.** Protocolo v1.1 | — | — | RUN01–RUN03 |
| I12 | 14:15–14:24 | `0da91aa` | Todos | **RUN01 22/22, RUN02 22/22, RUN03 19/19 (+3 no ejecutadas por diseño)** | — | P01–P22 | Aprobado | Regresión |
| I13 | 14:29 | `dd306e3` | — | La evidencia de arranque (`_logs_*/vault.log`) contenía el **token raíz de Vault** que imprime el modo dev → **INC-04** | Depuración obligatoria de logs; `depurar_evidencia.py` | revisión de secretos | Corregido | Regresión |
| I14 | 14:32–14:34 | `dd306e3` (sistema = `0da91aa`) | Todos | Regresión por API | — | smoke 85/85, identidades 22/22, secretos 67/67, outbox 10/10 | Aprobado | Informe |

`dd306e3` solo cambia archivos de `scripts/` y `REGRESION.cmd` respecto de `0da91aa` (`git diff --stat 0da91aa dd306e3`): el sistema evaluado por la regresión es el mismo de las corridas oficiales.

## 2. Registro de incidencias

### INC-01 — Toda ruta protegida respondía 401 después de un login correcto
| Campo | Contenido |
|---|---|
| Origen | ENSAYO01 (`fa87230`), P05 · evidencia `evidencia/eval3/ENSAYO01/ENSAYO01_escritorio_P05.json` |
| Síntoma | Login 200 con JWT, pero `GET /clients/me` y `GET /orders/me` → 401. La sesión se cerraba |
| Impacto | **Crítico**: ningún flujo autenticado funcionaba (compra, pago, historial) |
| Pasos para reproducir | Iniciar sesión y abrir "Mis pedidos" |
| Evidencia | Log de `auth`: `VALIDACIÓN:   -> NO AUTENTICADO (token mal formado) -> 401` — **método y ruta vacíos**, es decir, el cuerpo llegó vacío. El mismo token sí era válido |
| Causa | **Confirmada:** `JsonContent` de .NET envía el cuerpo con `Transfer-Encoding: chunked` (sin `Content-Length`); el Auth Service (`http.server` de Python) leía `Content-Length = 0`. No era un problema del token ni de la clave |
| Corrección | `f4193c7`: el Gateway serializa a `StringContent` (con `Content-Length`); el Auth Service además acepta cuerpos *chunked* |
| Revalidación | ENSAYO02 (`1be8878`): P05, P06–P14, P16 aprobadas; RUN01–RUN03 aprobadas |
| Estado | **Cerrada** |

### INC-02 — 401 intermitente con dos peticiones simultáneas
| Campo | Contenido |
|---|---|
| Origen | ENSAYO02 (`1be8878`), P15 · `ENSAYO02_escritorio_P15.json` |
| Síntoma | Tras el registro del cliente B, `GET /clients/me` → 200 pero `GET /orders/me`, emitido en el mismo milisegundo → 401; el frontend cerró la sesión y las siguientes llamadas salieron sin token |
| Impacto | **Alto**: un usuario con sesión válida podía ser expulsado al azar |
| Evidencia | Gateway: `Bearer was not authenticated. Failure message: Auth Service no disponible` en 0 ms, mientras el Auth Service seguía respondiendo la otra petición |
| Causa | **Confirmada por el comportamiento y el código:** el Auth Service respondía con HTTP/1.0 y cerraba la conexión; el pool de `HttpClient` del Gateway reutilizaba a veces una conexión ya cerrada y la petición fallaba antes de enviarse. *Hipótesis descartada:* saturación del Auth Service (respondió la otra petición en 1 ms) |
| Corrección | `499f956`: Auth Service con HTTP/1.1 *keep-alive*; el Gateway reintenta **una vez** solo ante un error de transporte (nunca ante una respuesta 401/403 del Auth Service) |
| Revalidación | ENSAYO03 y RUN01–RUN03: P15 aprobada |
| Estado | **Cerrada.** Riesgo residual: no se hicieron pruebas de concurrencia masiva contra el Auth Service |

### INC-03 — Detalle del pedido quedaba en "Cargando…" si inventory estaba caído
| Campo | Contenido |
|---|---|
| Origen | ENSAYO02, P18 · `ENSAYO02_escritorio_P18.json` |
| Síntoma | Con inventory detenido, la pantalla quedaba indefinidamente en "Cargando…" |
| Impacto | Medio: el usuario no veía su pedido ni un mensaje comprensible |
| Evidencia | Respuesta GraphQL 200: `errors` en `resumenPedido.items[0].producto` y `"items":[null]` |
| Causa | **Confirmada:** el campo `producto` era no anulable; HotChocolate propagó el `null` al ítem completo. El frontend asumía ítems no nulos y lanzaba una excepción |
| Corrección | `499f956`: `producto` anulable (el ítem se conserva con `producto = null` y el error parcial); el frontend filtra ítems nulos y muestra el aviso "Algunos datos del catálogo no están disponibles" |
| Revalidación | ENSAYO03, RUN01 y RUN02: P18 aprobada (aviso visible y recuperación al reiniciar inventory) |
| Estado | **Cerrada** |

### INC-04 — Token raíz de Vault en la evidencia de arranque
| Campo | Contenido |
|---|---|
| Origen | Revisión de credenciales previa a la entrega (14:27) |
| Síntoma | `VAULT_ROOT_TOKEN` aparecía en 6 archivos `evidencia/_logs_*/vault.log` |
| Impacto | Alto para la entrega (exposición de credencial); nulo para el sistema en ejecución |
| Causa | **Confirmada:** Vault en modo dev imprime *Root Token* y *Unseal Key* al arrancar y `eval3.py logs` copiaba el log sin depurar |
| Corrección | `dd306e3`: `limpiar()` reemplaza credenciales de Vault y cualquier valor de `./secrets` en todos los logs guardados; `depurar_evidencia.py` revisa la carpeta completa (texto y binarios) |
| Revalidación | `depurar_evidencia.py` y búsqueda de los 26 valores de `./secrets` en toda `evidencia/`: **0 coincidencias**. Los registros RUN01–RUN03 no contenían secretos |
| Estado | **Cerrada** |

### INC-05 — Textos inexactos en el log del Gateway (abierta, baja)
| Campo | Contenido |
|---|---|
| Origen | Revisión de la evidencia de RUN01 (P07) |
| Síntoma | Para el webhook, el Gateway escribe `desde … (frontend vía nginx)` aunque llega de la pasarela por la red interna, y `X-User-Id/X-User-Role del Auth Service` también en rutas públicas (donde no hay usuario) |
| Impacto | Bajo: solo el texto del log; el enrutamiento y los controles son correctos (el webhook se valida con HMAC en payments) |
| Decisión | No se corrige en la versión evaluada para no cambiar el sistema después de las corridas oficiales. Se declara en las limitaciones y se corrige en la próxima versión |
| Estado | **Abierta** |

### INC-06 — La consulta del Gateway al Auth Service se registra sin cid (abierta, baja)
| Campo | Contenido |
|---|---|
| Origen | Preparación del video (8-dic, 23:19): `ver_cadena.py pedido` no mostraba la línea `GW AUTH` |
| Síntoma | La línea `GW AUTH: consulta a Auth Service …` aparece en el log del Gateway pero sin `cid=…`, por lo que un filtro por cid no la encuentra |
| Impacto | Bajo: la consulta sí ocurre en cada ruta protegida (la línea existe y el Auth Service registra la misma validación **con** el cid); solo dificulta la correlación en el log del Gateway |
| Causa | **Confirmada en los logs:** al registrar un esquema de autenticación, ASP.NET Core agrega la autenticación al inicio del pipeline, antes del middleware que fija el cid. Por eso la línea `GW AUTH` aparece inmediatamente **antes** de `GW <-` de la misma petición |
| Mitigación | `scripts/ver_cadena.py` agrega la línea `GW AUTH` sin cid más cercana anterior a cada `GW <-` de la petición y la marca como tal (50 de 57 casos en RUN01 son contiguos; el resto con 1–3 líneas intercaladas por peticiones simultáneas) |
| Corrección pendiente | Fijar el cid antes de la autenticación (middleware de correlación como primer componente) y escribirlo en la línea `GW AUTH`. No se aplica a la versión evaluada para no cambiar el sistema después de las corridas oficiales |
| Estado | **Abierta** |

## 3. Comprobación posterior y regresión

| Control | Versión | Resultado | Evidencia |
|---|---|---|---|
| Suite E2E completa, 2 corridas de escritorio + 1 móvil, desde estado inicial | `0da91aa` | 63/63 ejecuciones aprobadas | `evidencia/eval3/RUN0*/registro.md` |
| Regresión por API (85 casos: frontera, registro, autorización, pedidos, pagos, anulación, GraphQL, roles de personal, concurrencia, rate limit, integridad y resiliencia) | `dd306e3` (sistema `0da91aa`) | 85/85 | `evidencia/smoke_20261208_143329_resiliencia.txt` |
| Identidades técnicas entre servicios (red privada) | ídem | 22/22 | `evidencia/identidades.txt` |
| Secretos: cada contenedor monta solo su token; Vault entrega lo propio y niega lo ajeno | ídem | 67/67 | `evidencia/secretos.txt` |
| Outbox: pago con delivery y notifications caídos | ídem | 10/10 | `evidencia/outbox.txt` |
