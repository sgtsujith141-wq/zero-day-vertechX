#!/usr/bin/env bash
# ONE trustee approves ONE exam, on the trustee's own terminal, with their own keystore.
#   deploy/trustee_approve.sh <trustee-number 1-5> [EXAM_ID]
# Prompts for that trustee's keystore passphrase and account password (never echoed, never stored).
# It approves for this single trustee only; run it once per trustee, by that trustee.
set -euo pipefail
N=${1:?usage: trustee_approve.sh <1-5> [EXAM]}; EXAM=${2:-EX-DEMO01}
KS=${TRUSTEE_KEYDIR:-$HOME/ghost-verify/demo-trustees}/T$N.keystore.json
CENTRAL=${CENTRAL_URL:-https://127.0.0.1:8443}; CA=${CA:-$HOME/ghost-verify/pki/ca.crt}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
[ -f "$KS" ] || { echo "no keystore $KS"; exit 1; }
echo "Trustee $N approving $EXAM at $CENTRAL (keystore $(basename "$KS"))"
exec "$ROOT/.venv/bin/python" -m trustee_signer approve --keystore "$KS" --exam "$EXAM" \
  --central-url "$CENTRAL" --ca "$CA" --username "trustee.0$N"
