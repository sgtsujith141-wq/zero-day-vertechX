# Ghost Paper — live multi-device deployment and demo runbook

**Verification status, stated plainly**

| What | Status |
|---|---|
| macOS (x86_64), Python 3.12, Node 22, all hosts on one machine over TLS loopback | **verified** 2026-12-10 (single-machine emulation of the two hosts, see §9) |
| Main PC + candidate laptop on a physical private LAN | **not yet verified.** Run the rehearsal in §7 on the real devices |
| Linux hosts | expected to work (same POSIX scripts); not tested |
| Windows hosts | **unverified.** The `.sh` scripts need WSL or manual commands. PDF limits fail closed (D043) |
| Docker (`docker-compose.yml`) | **unverified** for this topology; not used here |

## 1. Topology

```
                 private LAN (no internet), TLS on every credential-bearing link
┌──────────── Host A: main PC ────────────┐            ┌────── Host B: candidate laptop ──────┐
│ central FastAPI + SQLite  :8443 (TLS)   │◄──────────►│ centre server C001 :8443 (TLS)       │
│ frontend (same origin as central)       │  centre-   │  · centre private credential (0600)  │
│ GhostForge · GhostTrace · GhostBrain ·  │  signed    │  · staged encrypted bundle           │
│ GhostEvidence (in-process)              │  requests  │  · local sessions + responses DB     │
│ time service :8100 (TLS) [or own device]│            │  · candidate + superintendent portal │
│ Hardhat 127.0.0.1:8545 (loopback only)  │            │ optional 2nd centre C002 :8444       │
└──────────────────────────────────────────┘            └──────────────────────────────────────┘
        ▲  HTTPS: trustee devices submit signatures made with keys held on those devices
┌───────┴─────── trustee devices (1 to 5) ──────┐
│ python -m trustee_signer (keystore encrypted   │
│ with a passphrase; private key never leaves)   │
└────────────────────────────────────────────────┘
```

* Central listens only on `MAIN_IP`. The centre server listens only on `CENTRE_IP`. Both refuse a non-loopback
  interface without TLS. Hardhat is loopback-only.
* Each host serves the frontend build itself and publishes `/runtime-config.json` (`data_mode: live`, API
  addresses for that host). A host-served build cannot fall back to mock data. Demo panels, account directories
  and simulated modules are disabled or labelled "not implemented".
* Static role tokens are **off** (`GHOST_STATIC_ROLE_TOKENS=false`). Every staff action uses a password session
  (8 h absolute, 30 min idle, lockout after 5 failures). Candidates authenticate with candidate ID + admit-card PIN
  on the centre server, which works with the central link physically disconnected.
* Trustee keys are **external** (`GHOST_TRUSTEE_KEY_MODE=external`): approvals verify only against public keys
  enrolled from the trustees' own devices.

## 2. One-time setup (every device)

```bash
git clone <repo> && cd vertex && git switch main && git pull --ff-only   # main is the only deployment branch (D052)
python3.12 -m venv .venv && .venv/bin/pip install --prefer-binary -r backend/requirements-dev.txt
cd frontend && npm ci && npm run build && cd ..
cd blockchain && npm ci && cd ..           # main PC only (Hardhat)
```

## 3. Network and TLS

1. Put all devices on one private network (a switch, or a Wi-Fi router with no WAN uplink). Give the main PC
   and the laptop fixed addresses, for example `192.168.50.10` and `192.168.50.20`. Allow inbound TCP 8443 and
   8100 on the main PC and 8443 (and 8444) on the laptop in the OS firewall.
2. Create the LAN CA and the server certificates **on the main PC, outside the repository** (the tool refuses
   paths inside it):
   ```bash
   .venv/bin/python -m deploy.lan_pki init  --dir ~/ghost-deploy/pki
   .venv/bin/python -m deploy.lan_pki issue --dir ~/ghost-deploy/pki --name main   --ip 192.168.50.10
   .venv/bin/python -m deploy.lan_pki issue --dir ~/ghost-deploy/pki --name centre --ip 192.168.50.20
   ```
3. Copy to the laptop, by USB stick: `ca.crt`, `centre.crt`, `centre.key` → `~/ghost-deploy/pki/`.
   **Never copy `ca.key`.** `start_centre.sh` refuses to run if it is present.
4. Install `ca.crt` as a trusted root on every device and browser that opens a portal (macOS Keychain → System →
   "Always Trust"; Windows `certmgr.msc`; Firefox has its own store). Trustee devices pass it with `--ca`.

## 4. Start the main PC

```bash
cp deploy/main.env.example ~/ghost-deploy/main.env     # edit MAIN_IP and CENTRE_ORIGINS
deploy/start_main.sh ~/ghost-deploy/main.env
```

The script starts Hardhat on loopback, deploys GhostLedger, starts the time service (TLS) and central with the
frontend (TLS), then prints the URLs and the **authority public key**. Write that key down for the centres.
Logs are in `$DATA_DIR/logs`. Ctrl-C stops everything.

**Independent time device** (optional): on that device, issue a cert with `--name time`, then run
`python -m time_service --host <ip> --tls-cert time.crt --tls-key time.key --authority-public-b64 <key>`.
On the main PC set `TIME_SERVICE=https://<ip>:8100`, plus `TIME_SERVICE_PUBLIC_B64` read from that device's
`/v1/identity` (pinning).

## 5. Provision demo identities (main PC)

```bash
set -a; source ~/ghost-deploy/main.env; set +a
GHOST_DATA_DIR=$DATA_DIR GHOST_DATABASE_PATH=$DATA_DIR/ghost_paper.sqlite3 \
  .venv/bin/python -m backend.core.provision accounts --exam EX-LIVE01 --centres C001,C002 --setters S01 \
  --out ~/ghost-deploy/credentials.json
```

* This creates `authority.01`, `investigator.01`, `trustee.01`–`05`, `supt.c001`, `supt.c002` and `setter.s01`.
* Passwords are random, stored as scrypt hashes, and written once to a **0600 sheet outside the repository**.
  The command refuses to overwrite it.
* Every account is flagged SYNTHETIC.
* Hand each line to its holder, then delete the sheet. Rotate a password with `provision set-password --username …`.

## 6. Start the candidate laptop (centre server)

```bash
cp deploy/centre.env.example ~/ghost-deploy/centre.env   # CENTRE_ID, CENTRE_IP, CENTRAL_URL, EXAM_ID, AUTHORITY_PUB
deploy/start_centre.sh ~/ghost-deploy/centre.env          # 1st run: creates the centre credential and stops
```

1. The first run creates the centre's private credential in `DATA_DIR` (0600) and a public record
   `C001.public.json`.
2. Carry that public record to the authority. They register it from **Centres → Register a centre**; the page
   refuses any file that contains private keys.
3. Start the script again; the server keeps running.
4. A second centre on the same laptop needs its own env file, with a different port, `DATA_DIR` and
   `CENTRE_ID`, and `OFFLINE_AT_RELEASE=1`.
5. Add its origin to `CENTRE_ORIGINS` on the main PC.

The centre server runs **before distribution**, so blind selection is signed by this laptop before the freeze.

* **Superintendent sign-in (centre-local, D051):** before the exam, create the local superintendent account on the
  centre laptop: `python -m offline_client operator-add --data-dir "$DATA_DIR" --username supt.c001` (password
  prompted, ≥ 12 chars; re-running resets it and revokes its sessions). The Centre pages then show a sign-in form;
  the session is an HttpOnly cookie checked by the centre server itself, so it keeps working while the central link
  is down (8 h absolute, 30 min idle, lockout after 5 failures for 15 min). The static `DATA_DIR/operator_token`
  (0600) remains only for scripts and the CLI; nobody pastes it into a browser any more.
* **Candidates:** admit-card PIN, 5 failures lock that candidate for 15 min (the superintendent can clear it). Each
  login issues a fresh HttpOnly session secret and invalidates the previous terminal's; the session id alone never
  authorizes anything.
* **Exam window (D051):** fixed at the FIRST release on this centre server: `start = release time`,
  `end = start + DURATION_MIN`, persisted. Re-release, reloads and server restarts cannot move it; the server's clock
  never goes backwards (persisted high-water mark). After `end`, saves are refused and each session is finalised with
  its last saved answers.
* **Restart recovery:** after release the token is kept in `DATA_DIR/release_token.json` (0600), so a restarted
  centre server re-decrypts the paper by itself. Plaintext questions are still never written to disk. Disk access
  plus the centre credential would therefore reveal the paper after T; protect the laptop accordingly.
* **Receipts:** submitting (or the deadline) writes one centre-signed response manifest (no answer key) and shows
  the candidate a receipt (submission id + manifest SHA-256). Superintendents export them from `/local/v1/manifests`.

## 7. Trustee devices

```bash
python -m trustee_signer init --trustee-id 1 --keystore ~/ghost-trustee/t1.json \
       --central-url https://192.168.50.10:8443 --ca ~/ghost-trustee/ca.crt      # prints public_key_b64
# the Central Authority enrols it: Secure Release → Trustee approval keys (permanent for this deployment)
python -m trustee_signer approve --keystore ~/ghost-trustee/t1.json --exam EX-LIVE01 --username trustee.01 \
       --central-url https://192.168.50.10:8443 --ca ~/ghost-trustee/ca.crt [--chain-rpc … --chain-deployment …]
```

* `approve` independently checks the statement against the authority-signed commitment, shows it, and makes you
  type the exam id. It then signs with the passphrase-protected local key.
* Air-gapped trustees use `sign-file` and upload the approval JSON on the Trustee page.
* **Limitation:** the decryption *shares* are still held in per-trustee custody stores on the main PC. Trustee
  devices hold the approval-signing keys, and a share is released only after a valid device signature.

## 8. Physical two-device rehearsal (the acceptance demo)

Run every step with the real devices. Use the dashboards unless a step names a command.

1. Each role signs in on the portal: authority and investigator on the main PC; superintendent and candidate
   on the laptop's own address.
2. A wrong password is rejected; the 6th attempt locks the account for 15 min.
3. The setter drafts, submits and finalises a question.
4. Authority: **Examinations → Create** (T ≈ 20–30 min ahead).
5. Register both centres. The superintendent registers candidates; each PIN is shown once.
6. **GhostForge → Generate** (scale "registered centres"). The setter's question appears in "setter-authored
   questions used". Check the **Fairness** verdict.
7. Authority: **Allocate**.
8. Superintendent: **Paper Selection → A/B/C** (signed on the laptop).
9. Authority: **Finalize → Freeze → Anchor → Distribute**. Then GhostLedger shows "on-chain root matches signed root".
10. Superintendent: **Packages → Fetch from central**. The bundle is verified and stays encrypted.
11. A candidate signs in. The instructions page says the paper is not available (it is not decrypted).
12. **Rejections.** Each must show a real error:
    - online release now → `no_quorum`;
    - after 3 approvals and before T → `before_release_time`;
    - a request with a non-registered centre key (`scripts/live_rehearsal.py` does this) → rejected.
13. Three trustees approve from their devices. **Secure Release** shows each signature `verified`, the quorum
    reached, and the time-lock countdown.
14. At T, the superintendent clicks **Request online release**; the paper is decrypted on the laptop.
15. The candidate answers, marks questions for review, sees the timer, and submits. Answers persist across a
    browser reload (sign in again; the session resumes).
16. **Pull the laptop's network cable / turn off Wi-Fi.** The candidate portal keeps working, served by the
    laptop. The indicator shows the central link offline.
17. Authority: **Secure Release → Offline release token** for the offline centre. The QR or 132-character text
    is shown once.
18. Superintendent: scan the QR (camera), or type the token, then **Release with token**.
19. The candidate on the offline centre takes and submits the exam with no network.
20. Reconnect the cable. Click **Reconnect → Synchronize** (also automatic). Unsynced events drop to 0, and the
    Audit Trail on the main PC shows the centre chain verified.
21. Investigator: **GhostTrace → Build rehearsal leak from a released paper** (labelled SYNTHETIC), then
    **Store evidence & investigate**. The report ranks papers by an uncalibrated heuristic score, never a
    probability.
22. Under **GhostBrain**, review the hypotheses, risk and timeline.
23. Under **GhostResponse**, review the advisory recommendations (`executed: false`) and record a human review.
24. Authority: **Compliance**. Expect 28 rows with live measured values. With 2 centres, R01/R02/R07/R10
    correctly show `fail` because those are 500-centre scale requirements; see §10.

Record the outcome of every step (screenshots plus `$DATA_DIR/logs`). Only this run establishes physical
multi-device operation.

## 9. Health checks

```bash
deploy/health_check.sh ~/ghost-deploy/pki/ca.crt https://192.168.50.10:8443 https://192.168.50.10:8100 https://192.168.50.20:8443
```

These check central `/health` (DB migration 5), `/runtime-config.json` (`data_mode: live`), the trust anchors,
the time service `/v1/health` and the centre `/local/v1/status`. The top bar of every portal shows live Central
and Centre-server indicators, polled every 4 s.

**Automated API rehearsal**, for any running deployment: `scripts/live_rehearsal.py` (see its docstring). It
runs the whole workflow over HTTPS and writes `rehearsal_report.json`. Its "offline" step uses the centre
server's connectivity switch, not an unplugged cable.

**Live UI acceptance** (R28): see `frontend/playwright.live.config.ts`:

```bash
LIVE_CENTRAL_URL=https://… LIVE_EXAM=EX-LIVE01 LIVE_CREDENTIALS=~/ghost-deploy/credentials.json \
LIVE_CA=~/ghost-deploy/pki/ca.crt npx playwright test -c playwright.live.config.ts
```

## 10. Scale simulation (separate from the devices)

`.venv/bin/python scripts/simulate_release.py --workdir <dir> [--chain-rpc http://127.0.0.1:8545]` runs
500 centres (100 offline) in one process. Its results are reported separately from the physical rehearsal and are
never presented as browser or device actions.

## 11. Reset / fresh demo

Stop the services (Ctrl-C), then on each host:

```bash
deploy/reset_demo.sh ~/ghost-deploy/main.env      # main PC: DB, keys, chain, time-service data moved aside
deploy/reset_demo.sh ~/ghost-deploy/centre.env    # laptop: local DB/bundle moved aside, credential kept
```

* Data is **moved** to a timestamped `*.bak-*` directory, never deleted. Delete the backups yourself.
* On the main PC, re-run provisioning (§5), re-register the centres and re-enrol the trustee keys. A new
  authority key means centres need the new `AUTHORITY_PUB`.
* Hardhat is ephemeral: every `start_main.sh` deploys a fresh GhostLedger.

## 12. Never commit

`~/ghost-deploy/**` (PKI, credential sheet, data dirs), `data/`, `*.sqlite3`, `*.env` (examples excepted),
`*.crt`, `*.pem`, `*.key`, operator tokens, admit cards, keystores. `.gitignore` covers these patterns.
Run `git status` before every commit.
