#!/usr/bin/env bash
# Prepare a SEPARATE physical-LAN deployment on the main Mac (D063). The single-Mac live deployment is untouched.
#   deploy/lan_prepare.sh MAC_IP C001_PC_IP C002_PC_IP [EXAM_ID] [OUT_DIR]
# Creates OUT_DIR (default ~/ghost-lan), 0700:
#   ca/            LAN CA (ca.key NEVER leaves the Mac) + issued certificates
#   pki-main/      ca.crt, main.crt/key for MAC_IP and 127.0.0.1 (central on the LAN, time service on loopback)
#   main-data/     fresh central data; ONLY the existing authority key is copied (not regenerated), so the trustee
#                  keystores' pinned authority key still verifies; the existing GhostLedger contract is reused
#   main.env       central 7443 on MAC_IP, time 7100 on 127.0.0.1, chain = the running loopback Hardhat (8545)
#   bundle-C001/   for PC2: ca.crt, centre.crt/key (PC2 IP + 127.0.0.1), centre.env   (no CA key, no other centre's key)
#   bundle-C002/   for PC3: same for PC3; OFFLINE_AT_RELEASE=1; listens on 0.0.0.0 so it stays reachable on
#                  https://127.0.0.1:7445 when PC3's network is disconnected
#   ca-for-devices.crt   the CA CERTIFICATE (public) to install on phones and PCs
# Accounts: run the printed `provision accounts` command (fresh accounts for EX_ID, credential sheet 0600).
set -euo pipefail
MAC_IP=${1:?MAC_IP}; C1_IP=${2:?C001 PC IP}; C2_IP=${3:?C002 PC IP}; EXAM=${4:-EX-JUDGE01}; OUT=${5:-$HOME/ghost-lan}
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; PY="$ROOT/.venv/bin/python"
LIVE_DATA=${LIVE_DATA:-$HOME/ghost-verify/demo/main-data}
private() { case "$1" in 10.*|192.168.*|172.1[6-9].*|172.2[0-9].*|172.3[01].*|127.*) return 0;; *) return 1;; esac; }
for ip in "$MAC_IP" "$C1_IP" "$C2_IP"; do
  private "$ip" || { echo "refusing: $ip is not a private (RFC 1918) address; use the private router/hotspot network" >&2; exit 2; }
done
[ -e "$OUT" ] && { echo "refusing: $OUT exists (never overwrite a deployment)" >&2; exit 2; }
[ -f "$LIVE_DATA/central/authority.json" ] || { echo "missing authority key in $LIVE_DATA" >&2; exit 2; }
umask 077; mkdir -p "$OUT/main-data/central" "$OUT/main-data/chain" "$OUT/pki-main" "$OUT/bundle-C001" "$OUT/bundle-C002"
cp -p "$LIVE_DATA/central/authority.json" "$OUT/main-data/central/authority.json"
[ -f "$LIVE_DATA/chain/deployment.json" ] && cp -p "$LIVE_DATA/chain/deployment.json" "$OUT/main-data/chain/deployment.json"

cd "$ROOT"
"$PY" -m deploy.lan_pki init --dir "$OUT/ca" --days 30
"$PY" -m deploy.lan_pki issue --dir "$OUT/ca" --name main --ip "$MAC_IP" --ip 127.0.0.1 --days 30
cp "$OUT/ca/ca.crt" "$OUT/ca/main.crt" "$OUT/ca/main.key" "$OUT/pki-main/"
cp "$OUT/ca/ca.crt" "$OUT/ca-for-devices.crt"; chmod 644 "$OUT/ca-for-devices.crt"
AUTH_PUB="$("$PY" -m deploy.bootstrap authority-pub --data-dir "$OUT/main-data")"
(cd "$ROOT/frontend" && npx vite build --outDir "$OUT/dist" --emptyOutDir >/dev/null)  # never touches frontend/dist (live)
n=0
for spec in "C001:$C1_IP:7444:0" "C002:$C2_IP:7445:1"; do
  IFS=: read -r CID IP PORT OFF <<<"$spec"
  "$PY" -m deploy.lan_pki issue --dir "$OUT/ca" --name centre --ip "$IP" --ip 127.0.0.1 --days 30
  B="$OUT/bundle-$CID"; mkdir -p "$B/pki"; mv "$OUT/ca/centre.crt" "$OUT/ca/centre.key" "$B/pki/"; cp "$OUT/ca/ca.crt" "$B/pki/"
  cp -R "$OUT/dist" "$B/dist"
  cat > "$B/centre.env" <<EOF
CENTRE_ID=$CID
CENTRE_IP=0.0.0.0
CENTRE_PORT=$PORT
EXAM_ID=$EXAM
CENTRAL_URL=https://$MAC_IP:7443
AUTHORITY_PUB=$AUTH_PUB
DATA_DIR=\${GHOST_CENTRE_HOME:-\$HOME/ghost-centre}/$CID-data
PKI_DIR=\${GHOST_CENTRE_HOME:-\$HOME/ghost-centre}/pki
FRONTEND_DIST=\${GHOST_CENTRE_HOME:-\$HOME/ghost-centre}/dist
DURATION_MIN=180
SYNC_INTERVAL=30
OFFLINE_AT_RELEASE=$OFF
EOF
  n=$((n+1))
done
cat > "$OUT/main.env" <<EOF
MAIN_IP=$MAC_IP
TIME_IP=127.0.0.1
CENTRE_ORIGINS="https://$C1_IP:7444 https://$C2_IP:7445"
CENTRAL_PORT=7443
TIME_PORT=7100
CHAIN_PORT=8545
DATA_DIR=$OUT/main-data
PKI_DIR=$OUT/pki-main
TIME_SERVICE=local
CHAIN=1
SETTER_MIN_SUBMISSIONS=1
FRONTEND_DIST=$OUT/dist
EOF
cat <<EOF

LAN deployment prepared in $OUT  (exam $EXAM, authority key reused: $AUTH_PUB)
1. Accounts (fresh, credential sheet 0600, outside the repo):
   GHOST_DATA_DIR=$OUT/main-data GHOST_DATABASE_PATH=$OUT/main-data/ghost_paper.sqlite3 \\
     $PY -m backend.core.provision accounts --exam $EXAM --centres C001,C002 --setters S01 --out $OUT/credentials.json
2. Start central:   bash $ROOT/deploy/start_main.sh $OUT/main.env
3. Copy bundle-C001 to PC2 and bundle-C002 to PC3 (USB stick); see docs/LAN_DEPLOYMENT.md.
4. Install $OUT/ca-for-devices.crt on every phone, tablet and PC.
EOF
