#!/usr/bin/env bash
# Main PC: Hardhat (loopback) -> GhostLedger deploy -> time service (TLS) -> central API + frontend (TLS).
# Usage: deploy/start_main.sh [~/ghost-deploy/main.env]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="${1:-$HOME/ghost-deploy/main.env}"
[ -f "$ENV_FILE" ] || { echo "missing $ENV_FILE (copy deploy/main.env.example)"; exit 2; }
# shellcheck disable=SC1090
set -a; source "$ENV_FILE"; set +a
PY="$ROOT/.venv/bin/python"
for f in main.crt main.key ca.crt; do [ -f "$PKI_DIR/$f" ] || { echo "missing $PKI_DIR/$f"; exit 2; }; done
mkdir -p "$DATA_DIR/logs"; chmod 700 "$DATA_DIR"
[ -f "$ROOT/frontend/dist/index.html" ] || (cd "$ROOT/frontend" && npm run build)

PIDS=()
cleanup() { for p in "${PIDS[@]:-}"; do kill "$p" 2>/dev/null || true; done; }
trap cleanup EXIT INT TERM
wait_http() { for _ in $(seq 1 60); do curl -sf --cacert "$PKI_DIR/ca.crt" "$1" >/dev/null 2>&1 && return 0; sleep 1; done; echo "timeout waiting for $1"; return 1; }

CHAIN_ENV=false
if [ "${CHAIN:-0}" = "1" ]; then
  (cd "$ROOT/blockchain" && npx hardhat node --hostname 127.0.0.1 --port 8545 >"$DATA_DIR/logs/hardhat.log" 2>&1) &
  PIDS+=($!)
  for _ in $(seq 1 60); do curl -sf -X POST -H 'Content-Type: application/json' \
    --data '{"jsonrpc":"2.0","id":1,"method":"eth_chainId","params":[]}' http://127.0.0.1:8545 >/dev/null && break; sleep 1; done
  # A Hardhat node is ephemeral: a fresh node needs a fresh deployment.
  rm -f "$DATA_DIR/chain/deployment.json"
  "$PY" -m deploy.bootstrap chain --rpc http://127.0.0.1:8545 --out "$DATA_DIR/chain/deployment.json"
  CHAIN_ENV=true
fi

AUTH_PUB="$(cd "$ROOT" && "$PY" -m deploy.bootstrap authority-pub --data-dir "$DATA_DIR")"
if [ "${TIME_SERVICE:-local}" = "local" ]; then
  (cd "$ROOT" && "$PY" -m time_service --host "$MAIN_IP" --port "$TIME_PORT" --data-dir "$DATA_DIR/time_service" \
     --authority-public-b64 "$AUTH_PUB" --tls-cert "$PKI_DIR/main.crt" --tls-key "$PKI_DIR/main.key" \
     >"$DATA_DIR/logs/time.log" 2>&1) &
  PIDS+=($!)
  TIME_URL="https://$MAIN_IP:$TIME_PORT"
  wait_http "$TIME_URL/v1/health"
else
  TIME_URL="$TIME_SERVICE"
fi

ORIGINS="\"https://$MAIN_IP:$CENTRAL_PORT\""
for o in ${CENTRE_ORIGINS:-}; do ORIGINS="$ORIGINS,\"$o\""; done
export GHOST_ENV=production GHOST_DATA_DIR="$DATA_DIR" GHOST_DATABASE_PATH="$DATA_DIR/ghost_paper.sqlite3" \
  GHOST_KEY_DIR="$DATA_DIR/keys" GHOST_CORS_ORIGINS="[$ORIGINS]" GHOST_TIME_SERVICE_URL="$TIME_URL" \
  GHOST_TIME_SERVICE_CA="$PKI_DIR/ca.crt" GHOST_TIME_SERVICE_PUBLIC_B64="${TIME_SERVICE_PUBLIC_B64:-}" \
  GHOST_CHAIN_ENABLED="$CHAIN_ENV" GHOST_CHAIN_DEPLOYMENT_FILE="$DATA_DIR/chain/deployment.json" \
  GHOST_BLOCKCHAIN_RPC_URL=http://127.0.0.1:8545 GHOST_ALLOW_SYNTHETIC=false GHOST_STATIC_ROLE_TOKENS=false \
  GHOST_TRUSTEE_KEY_MODE=external GHOST_SETTER_MIN_SUBMISSIONS="${SETTER_MIN_SUBMISSIONS:-1}" \
  GHOST_FRONTEND_DIST="$ROOT/frontend/dist"
(cd "$ROOT" && "$ROOT/.venv/bin/uvicorn" backend.api.main:app --host "$MAIN_IP" --port "$CENTRAL_PORT" \
   --ssl-certfile "$PKI_DIR/main.crt" --ssl-keyfile "$PKI_DIR/main.key" --log-level warning \
   >"$DATA_DIR/logs/central.log" 2>&1) &
PIDS+=($!)
wait_http "https://$MAIN_IP:$CENTRAL_PORT/health"
echo "Central authority:   https://$MAIN_IP:$CENTRAL_PORT   (logs: $DATA_DIR/logs)"
echo "Time service:        $TIME_URL"
echo "Authority public key (give to centres for --authority-pub): $AUTH_PUB"
echo "Ctrl-C stops all services."
wait
