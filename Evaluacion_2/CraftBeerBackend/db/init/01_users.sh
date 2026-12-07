#!/bin/bash
# Crea un usuario/esquema Oracle por servicio (propiedad de datos separada) y ejecuta su script.
# Corre dentro del contenedor Oracle SOLO en la primera inicialización del volumen.
# Las contraseñas se leen de Docker secrets (/run/secrets/DB_<SERVICIO>_PWD); nunca están en el repo.
# Al terminar sin errores deja el marcador SCHEMAS_READY, que el healthcheck exige: así ningún
# microservicio arranca antes de que existan sus tablas y procedimientos.
# La imagen gvenzl puede ejecutar este archivo con `source`: todo corre en un subshell para que
# `set -e`/`exit` no alteren el entrypoint. Si algo falla, no se escribe el marcador y Oracle
# queda "unhealthy", de modo que el fallo es visible en `docker compose ps` en vez de silencioso.
(
set -euo pipefail
SECRETS_DIR="${SECRETS_DIR:-/run/secrets}"
MARKER=/opt/oracle/oradata/SCHEMAS_READY

for u in clients inventory orders payments delivery notifications; do
  var="DB_${u^^}_PWD"
  file="$SECRETS_DIR/$var"
  if [ -f "$file" ]; then p="$(tr -d '\r\n' < "$file")"; else p="${!var:-}"; fi
  if [ -z "$p" ]; then echo "ERROR: falta el secreto $var" >&2; exit 1; fi

  echo ">> Creando esquema $u"
  sqlplus -s / as sysdba <<SQL
WHENEVER SQLERROR EXIT FAILURE
ALTER SESSION SET CONTAINER=XEPDB1;
CREATE USER $u IDENTIFIED BY "$p" QUOTA UNLIMITED ON USERS;
GRANT CREATE SESSION, CREATE TABLE, CREATE SEQUENCE, CREATE PROCEDURE, CREATE VIEW, CREATE JOB TO $u;
EXIT;
SQL
  # Las claves generadas por scripts/gen_secrets.py son alfanuméricas (sin comillas ni @ que rompan la cadena)
  sqlplus -s "$u/$p@//localhost:1521/XEPDB1" @/opt/oracle/schemas/$u.sql
done

date -u +"%Y-%m-%dT%H:%M:%SZ" > "$MARKER"
echo ">> Esquemas creados. Marcador: $MARKER"
)
