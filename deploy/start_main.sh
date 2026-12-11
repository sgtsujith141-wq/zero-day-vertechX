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
DIST="${FRONTEND_DIST:-$ROOT/frontend/dist}"  # override to test a build without changing what live serves
[ -f "$DIST/index.html" ] || (cd "$ROOT/frontend" && npm run build -- --outDir "$DIST" --emptyOutDir)

PIDS=()
cleanup() { for p in "${PIDS[@]:-}"; do kill "$p" 2>/dev/null || true; done; }
trap cleanup EXIT INT TERM
wait_http() { for _ in $(seq 1 60); do curl -sf --cacert "$PKI_DIR/ca.crt" "$1" >/dev/null 2>&1 && return 0; sleep 1; done; echo "timeout waiting for $1"; return 1; }

CHAIN_ENV=false
CHAIN_PORT="${CHAIN_PORT:-8545}"; RPC="http://127.0.0.1:$CHAIN_PORT"
rpc() { curl -sf -X POST -H 'Content-Type: application/json' --data "$1" "$RPC"; }
if [ "${CHAIN:-0}" = "1" ]; then
  DEPLOY="$DATA_DIR/chain/deployment.json"
  if rpc '{"jsonrpc":"2.0","id":1,"method":"eth_chainId","params":[]}' >/dev/null 2>&1; then
    # A chain is already running (deploy/start_chain.sh): reuse it and its contract if the contract is on it (D054).
    ADDR="$( [ -f "$DEPLOY" ] && "$PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["address"])' "$DEPLOY" || true)"
    CODE="$( [ -n "$ADDR" ] && rpc "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"eth_getCode\",\"params\":[\"$ADDR\",\"latest\"]}" || true)"
    if [ -n "$ADDR" ] && echo "$CODE" | grep -q '"result":"0x[0-9a-fA-F]\{8,\}'; then
      echo "GhostLedger: reusing the running chain at $RPC and contract $ADDR (anchors preserved)"
    else
      echo "!! GhostLedger: the running chain at $RPC does not hold this deployment's contract."
      echo "!! Deploying a NEW contract: any root anchored earlier is NOT on this chain (see docs/DEPLOYMENT.md)."
      rm -f "$DEPLOY"
      "$PY" -m deploy.bootstrap chain --rpc "$RPC" --out "$DEPLOY"
    fi
  else
    echo "!! No chain on $RPC: starting Hardhat as a child of this script. Stopping this script erases the chain."
    echo "!! Prefer: deploy/start_chain.sh in its own terminal first, so central can restart without losing anchors."
    (cd "$ROOT/blockchain" && npx hardhat node --hostname 127.0.0.1 --port "$CHAIN_PORT" >"$DATA_DIR/logs/hardhat.log" 2>&1) &
    PIDS+=($!)
    for _ in $(seq 1 60); do rpc '{"jsonrpc":"2.0","id":1,"method":"eth_chainId","params":[]}' >/dev/null 2>&1 && break; sleep 1; done
    rm -f "$DEPLOY"  # a fresh in-memory node needs a fresh deployment
    "$PY" -m deploy.bootstrap chain --rpc "$RPC" --out "$DEPLOY"
  fi
  CHAIN_ENV=true
fi

AUTH_PUB="$(cd "$ROOT" && "$PY" -m deploy.bootstrap authority-pub --data-dir "$DATA_DIR")"
if [ "${TIME_SERVICE:-local}" = "local" ]; then
  TIME_IP="${TIME_IP:-$MAIN_IP}"  # LAN deployments keep the time service on loopback (TIME_IP=127.0.0.1)
  (cd "$ROOT" && "$PY" -m time_service --host "$TIME_IP" --port "$TIME_PORT" --data-dir "$DATA_DIR/time_service" \
     --authority-public-b64 "$AUTH_PUB" --tls-cert "$PKI_DIR/main.crt" --tls-key "$PKI_DIR/main.key" \
     >"$DATA_DIR/logs/time.log" 2>&1) &
  PIDS+=($!)
  TIME_URL="https://$TIME_IP:$TIME_PORT"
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
  GHOST_BLOCKCHAIN_RPC_URL="$RPC" GHOST_ALLOW_SYNTHETIC=false GHOST_STATIC_ROLE_TOKENS=false \
  GHOST_TRUSTEE_KEY_MODE=external GHOST_SETTER_MIN_SUBMISSIONS="${SETTER_MIN_SUBMISSIONS:-1}" \
  GHOST_FRONTEND_DIST="$DIST"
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
