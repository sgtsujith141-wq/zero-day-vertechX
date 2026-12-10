#!/usr/bin/env bash
# Candidate laptop: centre examination server + local candidate/superintendent portal (TLS, same origin).
# Usage: deploy/start_centre.sh [~/ghost-deploy/centre.env]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="${1:-$HOME/ghost-deploy/centre.env}"
[ -f "$ENV_FILE" ] || { echo "missing $ENV_FILE (copy deploy/centre.env.example)"; exit 2; }
# shellcheck disable=SC1090
set -a; source "$ENV_FILE"; set +a
PY="$ROOT/.venv/bin/python"
for f in centre.crt centre.key ca.crt; do [ -f "$PKI_DIR/$f" ] || { echo "missing $PKI_DIR/$f"; exit 2; }; done
[ -f "$PKI_DIR/ca.key" ] && { echo "refusing: the LAN CA private key must not be on the centre laptop"; exit 2; }
[ -n "${AUTHORITY_PUB:-}" ] || { echo "AUTHORITY_PUB is required (pinned at provisioning)"; exit 2; }
mkdir -p "$DATA_DIR"; chmod 700 "$DATA_DIR"
CRED="$DATA_DIR/credential.json"
if [ ! -f "$CRED" ]; then
  OFFLINE_FLAG=(); [ "${OFFLINE_AT_RELEASE:-0}" = "1" ] && OFFLINE_FLAG=(--offline)
  "$PY" -m offline_client keygen --centre-id "$CENTRE_ID" --out "$CRED" --public-out "$DATA_DIR/$CENTRE_ID.public.json" ${OFFLINE_FLAG[@]+"${OFFLINE_FLAG[@]}"}
  echo "New centre credential created. Register $DATA_DIR/$CENTRE_ID.public.json with the Central Authority"
  echo "(Centres page), then start this script again."
  exit 0
fi
DIST="${FRONTEND_DIST:-$ROOT/frontend/dist}"  # override to test a build without changing what live serves
[ -f "$DIST/index.html" ] || (cd "$ROOT/frontend" && npm run build -- --outDir "$DIST" --emptyOutDir)
echo "Centre $CENTRE_ID portal: https://$CENTRE_IP:$CENTRE_PORT"
exec "$PY" -m offline_client serve --credential "$CRED" --data-dir "$DATA_DIR" \
  --exam "$EXAM_ID" --central-url "$CENTRAL_URL" --ca "$PKI_DIR/ca.crt" --authority-pub "$AUTHORITY_PUB" \
  --host "$CENTRE_IP" --port "$CENTRE_PORT" --tls-cert "$PKI_DIR/centre.crt" --tls-key "$PKI_DIR/centre.key" \
  --static-dir "$DIST" --sync-interval "${SYNC_INTERVAL:-30}" --duration-min "${DURATION_MIN:-180}"
