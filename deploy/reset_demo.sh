#!/usr/bin/env bash
# Fresh demo: stop the services first (Ctrl-C), then run on each host with its env file.
# Runtime data is MOVED aside (timestamped), never deleted; LAN certificates (PKI_DIR) are kept.
# On the main PC this also clears accounts, so re-run provisioning. On a centre laptop the centre
# credential is kept (KEEP_CREDENTIAL=1, default) so the registered public record stays valid.
set -euo pipefail
ENV_FILE="${1:?usage: deploy/reset_demo.sh ~/ghost-deploy/main.env|centre.env}"
set -a; source "$ENV_FILE"; set +a
[ -d "$DATA_DIR" ] || { echo "nothing to reset ($DATA_DIR absent)"; exit 0; }
BK="$DATA_DIR.bak-$(date +%Y%m%d-%H%M%S)"
mv "$DATA_DIR" "$BK"; mkdir -p "$DATA_DIR"; chmod 700 "$DATA_DIR"
if [ -n "${CENTRE_ID:-}" ] && [ "${KEEP_CREDENTIAL:-1}" = "1" ] && [ -f "$BK/credential.json" ]; then
  cp -p "$BK/credential.json" "$DATA_DIR/"; cp -p "$BK/$CENTRE_ID.public.json" "$DATA_DIR/" 2>/dev/null || true
fi
echo "previous data moved to $BK (delete it yourself when no longer needed)"
