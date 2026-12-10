#!/usr/bin/env bash
# Health checks over the LAN. Usage: deploy/health_check.sh CA_FILE CENTRAL_URL [TIME_URL] [CENTRE_URL]
set -uo pipefail
CA="$1"; C="$2"; T="${3:-}"; L="${4:-}"
chk() { printf '%-28s' "$1"; if out=$(curl -sf --max-time 5 --cacert "$CA" "$2"); then echo "OK  $(echo "$out" | head -c 160)"; else echo "FAIL ($2)"; fi; }
chk "central /health" "$C/health"
chk "central runtime-config" "$C/runtime-config.json"
chk "central trust anchors" "$C/api/v1/trust-anchors"
[ -n "$T" ] && chk "time service" "$T/v1/health"
[ -n "$L" ] && chk "centre /local/v1/status" "$L/local/v1/status"
