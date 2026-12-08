#!/bin/sh
# vault-init (Evaluación 3): carga los secretos en HashiCorp Vault y crea una política y un token por servicio.
# Se ejecuta UNA vez por arranque (Vault corre en modo dev: guarda en memoria, ver docs/adr/ADR-004).
#   1) Activa la auditoría de Vault a stdout: cada lectura de un secreto queda en `docker compose logs vault`
#      (Vault registra la ruta y el solicitante; los valores aparecen como HMAC, nunca en claro).
#   2) secret/craftbeer/<NOMBRE>  {value=...}   <- desde /run/secrets (archivos generados por gen_secrets.py)
#   3) Política <servicio>: read SOLO sobre sus secretos (mínimo privilegio, misma matriz que ADR-003).
#   4) Token del servicio con id = /run/secrets/VAULT_TOKEN_<SERVICIO> y esa única política.
set -eu
export VAULT_ADDR="${VAULT_ADDR:-http://vault:8200}"
VAULT_TOKEN="$(cat /run/secrets/VAULT_ROOT_TOKEN)"; export VAULT_TOKEN

echo "[vault-init] esperando a Vault en $VAULT_ADDR ..."
i=0; until vault status >/dev/null 2>&1; do i=$((i+1)); [ $i -gt 60 ] && { echo "Vault no responde"; exit 1; }; sleep 1; done

vault audit list 2>/dev/null | grep -q '^stdout/' || vault audit enable -path=stdout file file_path=stdout >/dev/null
echo "[vault-init] auditoría activada (dispositivo file -> stdout del contenedor vault)"

# ---- secretos de aplicación (los DB_* también: los servicios piden su clave de BD a Vault)
for n in DB_CLIENTS_PWD DB_INVENTORY_PWD DB_ORDERS_PWD DB_PAYMENTS_PWD DB_DELIVERY_PWD DB_NOTIFICATIONS_PWD \
         JWT_SECRET GATEWAY_INTERNAL_TOKEN SVC_ORDERS_KEY SVC_PAYMENTS_KEY SVC_DELIVERY_KEY SVC_GRAPHQL_KEY SVC_AUTH_KEY \
         WEBHOOK_SECRET SEED_ADMIN_PWD; do
  vault kv put -mount=secret "craftbeer/$n" value="$(cat /run/secrets/$n)" >/dev/null
  echo "[vault-init] secreto cargado: secret/craftbeer/$n"
done

# ---- políticas: servicio -> secretos que puede leer
politica() {  # politica <servicio> <SECRETO...>
  svc=$1; shift
  {
    for n in "$@"; do printf 'path "secret/data/craftbeer/%s" {\n  capabilities = ["read"]\n}\n' "$n"; done
  } | vault policy write "$svc" - >/dev/null
  # Token con id conocido por el servicio (archivo VAULT_TOKEN_<SVC>), sin la política "default" y renovable.
  vault token revoke "$(cat /run/secrets/VAULT_TOKEN_$(echo "$svc" | tr a-z A-Z))" >/dev/null 2>&1 || true
  vault token create -id="$(cat /run/secrets/VAULT_TOKEN_$(echo "$svc" | tr a-z A-Z))" -policy="$svc" \
      -no-default-policy -orphan -period=24h -display-name="$svc" >/dev/null 2>&1
  echo "[vault-init] política '$svc' -> $*"
}

politica gateway       GATEWAY_INTERNAL_TOKEN
politica auth          JWT_SECRET GATEWAY_INTERNAL_TOKEN SVC_AUTH_KEY
politica clients       DB_CLIENTS_PWD SEED_ADMIN_PWD GATEWAY_INTERNAL_TOKEN SVC_ORDERS_KEY SVC_PAYMENTS_KEY SVC_AUTH_KEY
politica inventory     DB_INVENTORY_PWD GATEWAY_INTERNAL_TOKEN SVC_ORDERS_KEY SVC_PAYMENTS_KEY SVC_GRAPHQL_KEY
politica orders        DB_ORDERS_PWD GATEWAY_INTERNAL_TOKEN SVC_ORDERS_KEY SVC_PAYMENTS_KEY SVC_DELIVERY_KEY SVC_GRAPHQL_KEY
politica payments      DB_PAYMENTS_PWD GATEWAY_INTERNAL_TOKEN SVC_PAYMENTS_KEY WEBHOOK_SECRET
politica delivery      DB_DELIVERY_PWD GATEWAY_INTERNAL_TOKEN SVC_DELIVERY_KEY SVC_PAYMENTS_KEY
politica notifications DB_NOTIFICATIONS_PWD GATEWAY_INTERNAL_TOKEN SVC_PAYMENTS_KEY
politica graphql       GATEWAY_INTERNAL_TOKEN SVC_GRAPHQL_KEY

echo "[vault-init] listo: 15 secretos, 9 políticas, 9 tokens de servicio"
