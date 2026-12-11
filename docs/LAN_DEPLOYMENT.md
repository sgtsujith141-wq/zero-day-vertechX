# Physical LAN deployment (Mac + PC1/PC2/PC3 + trustee phones)

The single-Mac deployment (8443/8444/8445, exam EX-DEMO01) stays running as the fallback. The LAN deployment is
**separate**: its own directory `~/ghost-lan`, ports 7443 (central), 7444 (C001), 7445 (C002), its own LAN CA, fresh
accounts and a fresh exam. Only two things are shared, both deliberately:
* the existing authority key, copied and never regenerated, so the trustee keystores' pinned authority key verifies;
* the running loopback GhostLedger chain (8545). Its contract is reused and nothing is reset.

| Device | Role | URL |
|---|---|---|
| Mac | central, time service (loopback only), chain (loopback only), Authority, Setter, Investigator | `https://MAC_IP:7443` |
| PC1 | Superintendent browser | C001 `https://PC2_IP:7444` · C002 `https://PC3_IP:7445` (while PC3 is connected) |
| PC2 | C001 online centre server + candidate browser | `https://PC2_IP:7444` (or `https://127.0.0.1:7444` on PC2) |
| PC3 | C002 offline centre server + candidate browser + superintendent | `https://127.0.0.1:7445` on PC3 (works with the network unplugged) |
| iPhone / Android / Android / Xiaomi | Trustees 1 / 2 / 3 / 4 | `https://MAC_IP:7443` → Exam Trustee |

**Network:** all devices on ONE private router or hotspot (10.x, 172.16–31.x or 192.168.x). `lan_prepare.sh` refuses
non-private addresses. The Mac's wired address on 2026-12-11 was 50.50.49.83, which is a public range: do not use it. Join the Mac to the demo
hotspot first and read its address with `ipconfig getifaddr en0` (or `en1` for Wi-Fi). Do not use 127.0.0.1 for other devices.

## 1. Mac: prepare (once)
```
cd ~/Projects/vertex && git pull --ff-only origin main
deploy/lan_prepare.sh MAC_IP PC2_IP PC3_IP EX-JUDGE01          # -> ~/ghost-lan (0700)
GHOST_DATA_DIR=~/ghost-lan/main-data GHOST_DATABASE_PATH=~/ghost-lan/main-data/ghost_paper.sqlite3 \
  .venv/bin/python -m backend.core.provision accounts --exam EX-JUDGE01 --centres C001,C002 --setters S01 \
  --out ~/ghost-lan/credentials.json                                 # fresh accounts, sheet 0600; hand each line to its holder
bash deploy/start_main.sh ~/ghost-lan/main.env                       # keep this terminal open
```
The CA private key stays in `~/ghost-lan/ca/` on the Mac. Each PC bundle contains only `ca.crt`, that centre's own
certificate and key, the built frontend and `centre.env`.

## 2. PC2 (C001) and PC3 (C002): start the centre server
Copy `~/ghost-lan/bundle-C001` to PC2 as `~/ghost-centre` and `bundle-C002` to PC3 as `~/ghost-centre` (USB stick). Each PC needs this repository
and its Python venv (`python3.12 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt`).
```
cd ~/Projects/vertex
bash deploy/start_centre.sh ~/ghost-centre/centre.env    # FIRST run: creates this centre's own credential and stops
#   -> give ~/ghost-centre/C00N-data/C00N.public.json to the Authority (USB) to register on the Centres page
.venv/bin/python -m offline_client operator-add --data-dir ~/ghost-centre/C00N-data --username supt.c00N.local
bash deploy/start_centre.sh ~/ghost-centre/centre.env    # serve (listens on all interfaces, port 7444 / 7445)
```
Each centre generates its OWN credential on its own PC. Never copy one centre's credential to another machine.
Windows PCs: use WSL (Ubuntu) and run the same commands. A browser on Windows reaches WSL at `https://127.0.0.1:744N`.

## 3. Install the LAN CA certificate (`~/ghost-lan/ca-for-devices.crt`, public)
* **iPhone (Safari):** AirDrop or e-mail the `.crt` → open it → *Profile Downloaded* → Settings → General → VPN & Device
  Management → install. Then **Settings → General → About → Certificate Trust Settings → enable full trust** for "Ghost Paper LAN CA".
* **Android / Xiaomi:** copy the `.crt` to the device → Settings → Security (Xiaomi: Passwords & security → Privacy)
  → Encryption & credentials → Install a certificate → **CA certificate** → pick the file. Chrome then trusts it.
* **macOS (PC or Mac browser):** double-click → Keychain *System* → open the certificate → Trust → *Always Trust*.
* **Windows:** double-click → Install Certificate → Local Machine → *Trusted Root Certification Authorities*.
  Firefox: Settings → Certificates → Import (or set `security.enterprise_roots.enabled`).
* **Linux:** `sudo cp ca-for-devices.crt /usr/local/share/ca-certificates/ghost-lan.crt && sudo update-ca-certificates`.
Check: open `https://MAC_IP:7443` and look for **no certificate warning**. Never click through a warning; install the CA instead.

## 4. Trustee keystores onto the phones
Trustee *N* receives ONLY `~/ghost-verify/demo-trustees/TN.keystore.json` (encrypted) by AirDrop, USB or a cable to their own
device, and their passphrase (`TN.passphrase`) separately by a trusted channel (read aloud or on paper). Never send both through the
same channel. Then, on the phone:
1. Open `https://MAC_IP:7443` → **Exam Trustee** → sign in as `trustee.0N` (password from the LAN credential sheet).
2. **Authorize** → *Sign in this browser* → choose the keystore file. The page shows "keystore belongs to TN · key … ·
   matches the enrolled key" and "assignment commitment signature valid (pinned authority key)".
3. Enter the passphrase, type the exam id, then **Sign approval in this browser**. Central verifies the signature, and the page
   shows the valid approvals and quorum.
The keystore, the passphrase and the decrypted key stay in the browser's memory only. They are never uploaded or stored. Fallback:
`deploy/trustee_approve.sh N EX-JUDGE01` (terminal signer; set `CENTRAL_URL=https://MAC_IP:7443 CA=~/ghost-lan/ca-for-devices.crt`).
**Disclosure:** these keystores were generated before the demo on the Mac and transferred, so the demo does not prove the
Mac never held the keys. Keys generated on each device, and independent decryption-share custody, are planned.

Before the first trustee signs, the Authority enrols the five public keys on **Secure Release** (each keystore's
`public_b64`; `python3 -c "import json;print(json.load(open('TN.keystore.json'))['public_b64'])"`).

## 5. Demonstration order
1. Authority (Mac): Examinations → create EX-JUDGE01 (T in IST, leave about 25 min) → Centres → register C001 (online) and
   C002 (offline) with the two `.public.json` files.
2. Setter: draft, submit, finalise. Superintendents (PC1 / PC3): register candidates; each PIN is shown once.
3. Authority: GhostForge → generate → Fairness → selection → finalize → freeze → anchor → distribute.
4. PC2 and PC3: Packages → fetch and verify. **Check the candidate portal on PC3 at https://127.0.0.1:7445.**
5. Trustee 1 (iPhone), Trustee 2 (Android) sign. Superintendent C001 → Request online release → **refused: no_quorum**.
6. Trustee 3 (Android 2) signs → Authority Secure Release shows 3 verified approvals. Release still **refused before T**.
7. **Unplug PC3** (Wi-Fi off or cable out). PC3 keeps working on https://127.0.0.1:7445.
8. At T: PC2 → Request online release → the paper unlocks. Candidate on PC2 sits and submits.
9. Authority → Secure Release → issue offline token for C002 → the QR shows on the Mac. Photograph it with a phone → on
   PC3 → **Scan QR with camera** (hold the phone to the webcam) or **Upload photo of QR** → Release. The paper decrypts locally,
   and the candidate on PC3 sits and submits **while disconnected**.
10. Reconnect PC3 → Offline Operations → Reconnect → Synchronize audit now → Authority GhostLedger: all chains verified.
11. Investigator: GhostTrace → Build rehearsal leak → investigate; GhostBrain; Evidence Vault → Verify integrity.

## 6. Stop / fall back
`Ctrl-C` in the `start_main.sh` terminal stops the LAN central. The single-Mac deployment on 8443–8445 keeps running. See
`docs/JUDGE_DEMO.md` (Recovery) to restart it.
