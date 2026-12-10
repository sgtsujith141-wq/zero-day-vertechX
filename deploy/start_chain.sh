#!/usr/bin/env bash
# GhostLedger development chain (Hardhat, loopback only), run as its OWN process (D054).
# start_main.sh reuses a chain that is already running, so the central API and time service can be restarted
# without losing the GhostLedger contract or its anchors. Hardhat keeps state in memory only: stopping THIS
# process erases every anchor, and the next start_main.sh deploys a fresh contract and says so loudly.
# Usage: deploy/start_chain.sh [~/ghost-deploy/main.env]     (reads CHAIN_PORT, default 8545)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="${1:-$HOME/ghost-deploy/main.env}"
# shellcheck disable=SC1090
[ -f "$ENV_FILE" ] && { set -a; source "$ENV_FILE"; set +a; }
PORT="${CHAIN_PORT:-8545}"
if curl -sf -X POST -H 'Content-Type: application/json' \
     --data '{"jsonrpc":"2.0","id":1,"method":"eth_chainId","params":[]}' "http://127.0.0.1:$PORT" >/dev/null 2>&1; then
  echo "a chain already answers on 127.0.0.1:$PORT; not starting another"; exit 0
fi
echo "GhostLedger chain on http://127.0.0.1:$PORT (in-memory: do not stop this after anchoring)"
cd "$ROOT/blockchain" && exec npx hardhat node --hostname 127.0.0.1 --port "$PORT"
