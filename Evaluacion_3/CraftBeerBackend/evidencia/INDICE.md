# Índice de evidencias — Evaluación 3

Todas las evidencias son originales de las ejecuciones; se depuraron JWT, credenciales de Vault y valores de `./secrets` (`scripts/depurar_evidencia.py`, 0 coincidencias). Hora: Chile, UTC−03:00.

## Versión final (sistema `0da91aa`)

| ID | Ruta | Qué contiene |
|---|---|---|
| E001 | `eval3/RUN01/registro.md` · `registro.json` | Ficha de la ejecución RUN01 (escritorio, 1366x768, 2026-12-08T14:15:20-03:00) y resultado por prueba |
| E002 | `eval3/RUN01/` `RUN01_escritorio_P01_pantalla.png`, `RUN01_escritorio_P01.json` | RUN01 P01 — F01 Consultar catálogo: red, logs por cid, datos SQL, consola y captura |
| E003 | `eval3/RUN01/` `RUN01_escritorio_P02_pantalla.png`, `RUN01_escritorio_P02.json` | RUN01 P02 — F02 Registro de cliente +18: red, logs por cid, datos SQL, consola y captura |
| E004 | `eval3/RUN01/` `RUN01_escritorio_P03_pantalla.png`, `RUN01_escritorio_P03.json` | RUN01 P03 — F02 Registro de menor de edad: red, logs por cid, datos SQL, consola y captura |
| E005 | `eval3/RUN01/` `RUN01_escritorio_P04_pantalla.png`, `RUN01_escritorio_P04.json` | RUN01 P04 — F03 Login con clave incorrecta: red, logs por cid, datos SQL, consola y captura |
| E006 | `eval3/RUN01/` `RUN01_escritorio_P05_pantalla.png`, `RUN01_escritorio_P05.json` | RUN01 P05 — F03 Login y acceso a Mis pedidos: red, logs por cid, datos SQL, consola y captura |
| E007 | `eval3/RUN01/` `RUN01_escritorio_P06_pantalla.png`, `RUN01_escritorio_P06.json` | RUN01 P06 — F05 Crear pedido desde el carrito: red, logs por cid, datos SQL, consola y captura |
| E008 | `eval3/RUN01/` `RUN01_escritorio_P07_pasarela.png`, `RUN01_escritorio_P07_pantalla.png`, `RUN01_escritorio_P07.json` | RUN01 P07 — F07 Pagar pedido (pasarela de prueba + webhook HMAC): red, logs por cid, datos SQL, consola y captura |
| E009 | `eval3/RUN01/` `RUN01_escritorio_P08_pantalla.png`, `RUN01_escritorio_P08.json` | RUN01 P08 — F07 Persistencia tras nueva sesión: red, logs por cid, datos SQL, consola y captura |
| E010 | `eval3/RUN01/` `RUN01_escritorio_P09_pantalla.png`, `RUN01_escritorio_P09.json` | RUN01 P09 — F07 Reintento del pago (webhook duplicado): red, logs por cid, datos SQL, consola y captura |
| E011 | `eval3/RUN01/` `RUN01_escritorio_P10_pantalla.png`, `RUN01_escritorio_P10.json` | RUN01 P10 — F05 Reintento de compra (doble clic): red, logs por cid, datos SQL, consola y captura |
| E012 | `eval3/RUN01/` `RUN01_escritorio_P11_pantalla.png`, `RUN01_escritorio_P11.json` | RUN01 P11 — F05 Cantidad fuera de límite: red, logs por cid, datos SQL, consola y captura |
| E013 | `eval3/RUN01/` `RUN01_escritorio_P12_pantalla.png`, `RUN01_escritorio_P12.json` | RUN01 P12 — Acceso sin sesión: red, logs por cid, datos SQL, consola y captura |
| E014 | `eval3/RUN01/` `RUN01_escritorio_P13_pantalla.png`, `RUN01_escritorio_P13.json` | RUN01 P13 — Sesión expirada: red, logs por cid, datos SQL, consola y captura |
| E015 | `eval3/RUN01/` `RUN01_escritorio_P14_pantalla.png`, `RUN01_escritorio_P14.json` | RUN01 P14 — Rol sin permiso: red, logs por cid, datos SQL, consola y captura |
| E016 | `eval3/RUN01/` `RUN01_escritorio_P15_pantalla.png`, `RUN01_escritorio_P15.json` | RUN01 P15 — Recurso ajeno (REST y GraphQL): red, logs por cid, datos SQL, consola y captura |
| E017 | `eval3/RUN01/` `RUN01_escritorio_P16_pantalla.png`, `RUN01_escritorio_P16.json` | RUN01 P16 — G01 Agregación GraphQL en pantalla: red, logs por cid, datos SQL, consola y captura |
| E018 | `eval3/RUN01/` `RUN01_escritorio_P17_pantalla.png`, `RUN01_escritorio_P17.json` | RUN01 P17 — GraphQL: consulta sobre el límite: red, logs por cid, datos SQL, consola y captura |
| E019 | `eval3/RUN01/` `RUN01_escritorio_P18_pantalla.png`, `RUN01_escritorio_P18.json` | RUN01 P18 — GraphQL con dependencia caída: red, logs por cid, datos SQL, consola y captura |
| E020 | `eval3/RUN01/` `RUN01_escritorio_P19_pantalla.png`, `RUN01_escritorio_P19.json` | RUN01 P19 — Compra con orders caído y recuperación: red, logs por cid, datos SQL, consola y captura |
| E021 | `eval3/RUN01/` `RUN01_escritorio_P20_pantalla.png`, `RUN01_escritorio_P20.json` | RUN01 P20 — Webhook con firma inválida: red, logs por cid, datos SQL, consola y captura |
| E022 | `eval3/RUN01/` `RUN01_escritorio_P21_pantalla.png`, `RUN01_escritorio_P21.json` | RUN01 P21 — Vault: mínimo privilegio por servicio: red, logs por cid, datos SQL, consola y captura |
| E023 | `eval3/RUN01/` `RUN01_escritorio_P22_pantalla.png`, `RUN01_escritorio_P22.json` | RUN01 P22 — F07 Pago rechazado por el proveedor: red, logs por cid, datos SQL, consola y captura |
| E024 | `eval3/RUN01/arranque_secretos.log` | Lecturas de Vault de cada servicio al arrancar y auditoría de Vault |
| E025 | `eval3/RUN01/logs_completos/*.log` | Logs completos de los contenedores al terminar RUN01 |
| E026 | `eval3/RUN02/registro.md` · `registro.json` | Ficha de la ejecución RUN02 (escritorio, 1366x768, 2026-12-08T14:19:12-03:00) y resultado por prueba |
| E027 | `eval3/RUN02/` `RUN02_escritorio_P01_pantalla.png`, `RUN02_escritorio_P01.json` | RUN02 P01 — F01 Consultar catálogo: red, logs por cid, datos SQL, consola y captura |
| E028 | `eval3/RUN02/` `RUN02_escritorio_P02_pantalla.png`, `RUN02_escritorio_P02.json` | RUN02 P02 — F02 Registro de cliente +18: red, logs por cid, datos SQL, consola y captura |
| E029 | `eval3/RUN02/` `RUN02_escritorio_P03_pantalla.png`, `RUN02_escritorio_P03.json` | RUN02 P03 — F02 Registro de menor de edad: red, logs por cid, datos SQL, consola y captura |
| E030 | `eval3/RUN02/` `RUN02_escritorio_P04_pantalla.png`, `RUN02_escritorio_P04.json` | RUN02 P04 — F03 Login con clave incorrecta: red, logs por cid, datos SQL, consola y captura |
| E031 | `eval3/RUN02/` `RUN02_escritorio_P05_pantalla.png`, `RUN02_escritorio_P05.json` | RUN02 P05 — F03 Login y acceso a Mis pedidos: red, logs por cid, datos SQL, consola y captura |
| E032 | `eval3/RUN02/` `RUN02_escritorio_P06_pantalla.png`, `RUN02_escritorio_P06.json` | RUN02 P06 — F05 Crear pedido desde el carrito: red, logs por cid, datos SQL, consola y captura |
| E033 | `eval3/RUN02/` `RUN02_escritorio_P07_pasarela.png`, `RUN02_escritorio_P07_pantalla.png`, `RUN02_escritorio_P07.json` | RUN02 P07 — F07 Pagar pedido (pasarela de prueba + webhook HMAC): red, logs por cid, datos SQL, consola y captura |
| E034 | `eval3/RUN02/` `RUN02_escritorio_P08_pantalla.png`, `RUN02_escritorio_P08.json` | RUN02 P08 — F07 Persistencia tras nueva sesión: red, logs por cid, datos SQL, consola y captura |
| E035 | `eval3/RUN02/` `RUN02_escritorio_P09_pantalla.png`, `RUN02_escritorio_P09.json` | RUN02 P09 — F07 Reintento del pago (webhook duplicado): red, logs por cid, datos SQL, consola y captura |
| E036 | `eval3/RUN02/` `RUN02_escritorio_P10_pantalla.png`, `RUN02_escritorio_P10.json` | RUN02 P10 — F05 Reintento de compra (doble clic): red, logs por cid, datos SQL, consola y captura |
| E037 | `eval3/RUN02/` `RUN02_escritorio_P11_pantalla.png`, `RUN02_escritorio_P11.json` | RUN02 P11 — F05 Cantidad fuera de límite: red, logs por cid, datos SQL, consola y captura |
| E038 | `eval3/RUN02/` `RUN02_escritorio_P12_pantalla.png`, `RUN02_escritorio_P12.json` | RUN02 P12 — Acceso sin sesión: red, logs por cid, datos SQL, consola y captura |
| E039 | `eval3/RUN02/` `RUN02_escritorio_P13_pantalla.png`, `RUN02_escritorio_P13.json` | RUN02 P13 — Sesión expirada: red, logs por cid, datos SQL, consola y captura |
| E040 | `eval3/RUN02/` `RUN02_escritorio_P14_pantalla.png`, `RUN02_escritorio_P14.json` | RUN02 P14 — Rol sin permiso: red, logs por cid, datos SQL, consola y captura |
| E041 | `eval3/RUN02/` `RUN02_escritorio_P15_pantalla.png`, `RUN02_escritorio_P15.json` | RUN02 P15 — Recurso ajeno (REST y GraphQL): red, logs por cid, datos SQL, consola y captura |
| E042 | `eval3/RUN02/` `RUN02_escritorio_P16_pantalla.png`, `RUN02_escritorio_P16.json` | RUN02 P16 — G01 Agregación GraphQL en pantalla: red, logs por cid, datos SQL, consola y captura |
| E043 | `eval3/RUN02/` `RUN02_escritorio_P17_pantalla.png`, `RUN02_escritorio_P17.json` | RUN02 P17 — GraphQL: consulta sobre el límite: red, logs por cid, datos SQL, consola y captura |
| E044 | `eval3/RUN02/` `RUN02_escritorio_P18_pantalla.png`, `RUN02_escritorio_P18.json` | RUN02 P18 — GraphQL con dependencia caída: red, logs por cid, datos SQL, consola y captura |
| E045 | `eval3/RUN02/` `RUN02_escritorio_P19_pantalla.png`, `RUN02_escritorio_P19.json` | RUN02 P19 — Compra con orders caído y recuperación: red, logs por cid, datos SQL, consola y captura |
| E046 | `eval3/RUN02/` `RUN02_escritorio_P20_pantalla.png`, `RUN02_escritorio_P20.json` | RUN02 P20 — Webhook con firma inválida: red, logs por cid, datos SQL, consola y captura |
| E047 | `eval3/RUN02/` `RUN02_escritorio_P21_pantalla.png`, `RUN02_escritorio_P21.json` | RUN02 P21 — Vault: mínimo privilegio por servicio: red, logs por cid, datos SQL, consola y captura |
| E048 | `eval3/RUN02/` `RUN02_escritorio_P22_pantalla.png`, `RUN02_escritorio_P22.json` | RUN02 P22 — F07 Pago rechazado por el proveedor: red, logs por cid, datos SQL, consola y captura |
| E049 | `eval3/RUN02/arranque_secretos.log` | Lecturas de Vault de cada servicio al arrancar y auditoría de Vault |
| E050 | `eval3/RUN02/logs_completos/*.log` | Logs completos de los contenedores al terminar RUN02 |
| E051 | `eval3/RUN03/registro.md` · `registro.json` | Ficha de la ejecución RUN03 (movil, 412x839, 2026-12-08T14:22:49-03:00) y resultado por prueba |
| E052 | `eval3/RUN03/` `RUN03_movil_P01_pantalla.png`, `RUN03_movil_P01.json` | RUN03 P01 — F01 Consultar catálogo: red, logs por cid, datos SQL, consola y captura |
| E053 | `eval3/RUN03/` `RUN03_movil_P02_pantalla.png`, `RUN03_movil_P02.json` | RUN03 P02 — F02 Registro de cliente +18: red, logs por cid, datos SQL, consola y captura |
| E054 | `eval3/RUN03/` `RUN03_movil_P03_pantalla.png`, `RUN03_movil_P03.json` | RUN03 P03 — F02 Registro de menor de edad: red, logs por cid, datos SQL, consola y captura |
| E055 | `eval3/RUN03/` `RUN03_movil_P04_pantalla.png`, `RUN03_movil_P04.json` | RUN03 P04 — F03 Login con clave incorrecta: red, logs por cid, datos SQL, consola y captura |
| E056 | `eval3/RUN03/` `RUN03_movil_P05_pantalla.png`, `RUN03_movil_P05.json` | RUN03 P05 — F03 Login y acceso a Mis pedidos: red, logs por cid, datos SQL, consola y captura |
| E057 | `eval3/RUN03/` `RUN03_movil_P06_pantalla.png`, `RUN03_movil_P06.json` | RUN03 P06 — F05 Crear pedido desde el carrito: red, logs por cid, datos SQL, consola y captura |
| E058 | `eval3/RUN03/` `RUN03_movil_P07_pasarela.png`, `RUN03_movil_P07_pantalla.png`, `RUN03_movil_P07.json` | RUN03 P07 — F07 Pagar pedido (pasarela de prueba + webhook HMAC): red, logs por cid, datos SQL, consola y captura |
| E059 | `eval3/RUN03/` `RUN03_movil_P08_pantalla.png`, `RUN03_movil_P08.json` | RUN03 P08 — F07 Persistencia tras nueva sesión: red, logs por cid, datos SQL, consola y captura |
| E060 | `eval3/RUN03/` `RUN03_movil_P09_pantalla.png`, `RUN03_movil_P09.json` | RUN03 P09 — F07 Reintento del pago (webhook duplicado): red, logs por cid, datos SQL, consola y captura |
| E061 | `eval3/RUN03/` `RUN03_movil_P10_pantalla.png`, `RUN03_movil_P10.json` | RUN03 P10 — F05 Reintento de compra (doble clic): red, logs por cid, datos SQL, consola y captura |
| E062 | `eval3/RUN03/` `RUN03_movil_P11_pantalla.png`, `RUN03_movil_P11.json` | RUN03 P11 — F05 Cantidad fuera de límite: red, logs por cid, datos SQL, consola y captura |
| E063 | `eval3/RUN03/` `RUN03_movil_P12_pantalla.png`, `RUN03_movil_P12.json` | RUN03 P12 — Acceso sin sesión: red, logs por cid, datos SQL, consola y captura |
| E064 | `eval3/RUN03/` `RUN03_movil_P13_pantalla.png`, `RUN03_movil_P13.json` | RUN03 P13 — Sesión expirada: red, logs por cid, datos SQL, consola y captura |
| E065 | `eval3/RUN03/` `RUN03_movil_P14_pantalla.png`, `RUN03_movil_P14.json` | RUN03 P14 — Rol sin permiso: red, logs por cid, datos SQL, consola y captura |
| E066 | `eval3/RUN03/` `RUN03_movil_P15_pantalla.png`, `RUN03_movil_P15.json` | RUN03 P15 — Recurso ajeno (REST y GraphQL): red, logs por cid, datos SQL, consola y captura |
| E067 | `eval3/RUN03/` `RUN03_movil_P16_pantalla.png`, `RUN03_movil_P16.json` | RUN03 P16 — G01 Agregación GraphQL en pantalla: red, logs por cid, datos SQL, consola y captura |
| E068 | `eval3/RUN03/` `RUN03_movil_P17_pantalla.png`, `RUN03_movil_P17.json` | RUN03 P17 — GraphQL: consulta sobre el límite: red, logs por cid, datos SQL, consola y captura |
| E069 | `eval3/RUN03/` `RUN03_movil_P20_pantalla.png`, `RUN03_movil_P20.json` | RUN03 P20 — Webhook con firma inválida: red, logs por cid, datos SQL, consola y captura |
| E070 | `eval3/RUN03/` `RUN03_movil_P22_pantalla.png`, `RUN03_movil_P22.json` | RUN03 P22 — F07 Pago rechazado por el proveedor: red, logs por cid, datos SQL, consola y captura |
| E071 | `eval3/RUN03/arranque_secretos.log` | Lecturas de Vault de cada servicio al arrancar y auditoría de Vault |
| E072 | `eval3/RUN03/logs_completos/*.log` | Logs completos de los contenedores al terminar RUN03 |
| E073 | `smoke_20261208_143329_resiliencia.txt` | Regresión por API: 85/85 |
| E074 | `identidades.txt` | Identidades técnicas entre servicios: 22/22 |
| E075 | `secretos.txt` | Secretos por servicio en Vault: 67/67 |
| E076 | `outbox.txt` | Pago con delivery y notifications caídos: 10/10 |

## Versiones anteriores (conservadas; no se suman a los resultados finales)

| Ruta | Versión | Resultado | Uso |
|---|---|---|---|
| `eval3/ENSAYO01/` | `fa87230` | 7/22 aprobadas | Origen de las incidencias (ver docs/eval3/04) |
| `eval3/ENSAYO02/` | `1be8878` | 20/22 aprobadas | Origen de las incidencias (ver docs/eval3/04) |
| `eval3/ENSAYO03/` | `499f956` | 21/22 aprobadas | Origen de las incidencias (ver docs/eval3/04) |
| `_eval3_up.log`, `_logs_*/` | varias | — | Bitácora y logs de cada arranque |
