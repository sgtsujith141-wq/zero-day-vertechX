# GhostPaper: judge demonstration guide

Single-Mac deployment. Every role runs in its own browser window. The "offline" centre is a **simulated central-link
disconnection** ("Operate offline"), not a pulled cable.

## URLs

| Role | URL | Account (passwords in the protected local files below) |
|---|---|---|
| Central Authority | https://127.0.0.1:8443 | `authority.01` |
| Question Setter | https://127.0.0.1:8443 | `setter.s01` |
| Investigator | https://127.0.0.1:8443 | `investigator.01` |
| Trustees 1–5 | terminal: `deploy/trustee_approve.sh N` | `trustee.01` … `trustee.05` + keystore `~/ghost-verify/demo-trustees/TN.*` |
| Superintendent C001 (online) | https://127.0.0.1:8444 | `supt.c001.local` (centre sign-in) |
| Superintendent C002 (offline) | https://127.0.0.1:8445 | `supt.c002.local` (centre sign-in) |
| Candidates | https://127.0.0.1:8444 or :8445 → Candidate | candidate id + PIN (shown once at registration) |

Credentials: `~/ghost-verify/demo/credentials.json` (staff) and `~/ghost-verify/demo/centre_operators.json`
(centre sign-in), both mode 0600. They are never in the repository. A new candidate is registered by the superintendent on the
centre's **Candidates** page; the PIN appears once on the admit card.

## Trustee approval (one trustee, one terminal, their own key)

```
cd ~/Projects/vertex
deploy/trustee_approve.sh 1 EX-DEMO01   # asks trustee 1's keystore passphrase and account password
```
Passphrase for trustee N: `~/ghost-verify/demo-trustees/TN.passphrase` (0600). Each approval is signed on the trustee's
side with that trustee's Ed25519 key; central verifies it. With 2 approvals, release is refused with `no_quorum`. With 3, release is
still refused until T (`before_release_time`), which the independent time service enforces.

## Compressed walkthrough (about 8 minutes)

1. **Authority → Examinations**: EX-DEMO01, T shown in IST and UTC, state RELEASED.
2. **GhostForge / Fairness**: bank size, setters, topics, papers; Rasch spread at θ −1/0/+1; setter cap (max 6 per
   paper); intra-centre overlap; verdict.
3. **GhostLedger**: assignment Merkle root, on-chain anchor (root matches), all audit chains verified, release and
   submission events with details.
4. **Secure Release**: approvals 3/5 (quorum), release time, online and offline channel states, QR token
   (132 characters, 99 raw bytes, ≤ 200).
5. **Centre C001 → Offline Operations / Candidates**: released online; delivery view (same question ids, different
   order per candidate); manifests: all signatures verified.
6. **Centre C002**: released by QR token while offline; then reconnected and synced (0 unsynced events).
   **Live QR demo**: Authority issues a token for an offline centre → the QR renders → on the centre, use **Scan QR with
   camera** (phone photo held to the webcam) or **Upload photo of QR**; one changed character → refused; wrong
   centre → refused.
7. **Candidate**: register a new candidate (PIN shown once), sign in, 90 questions, options shuffled, countdown,
   answers saved, submit → signed receipt; answers locked afterwards.
8. **Investigator → GhostTrace**: "Build rehearsal leak from a released paper" → Store evidence & investigate →
   top source paper and centre, scores labelled **heuristic · uncalibrated**; **GhostBrain**: incident timeline,
   ranked hypotheses, supporting and conflicting evidence, limitations; **Evidence Vault**: SHA-256, Verify integrity →
   intact.
9. **Compliance**: 28 requirements with live values (see the two evidence sets below).

## Two separate evidence sets

### A. Live two-centre demonstration (this deployment)
The compliance page measures this exam. R01, R02, R07 and R10 correctly show **FAIL** here. They are production-scale
requirements (exactly 500 centres, 100 offline, 1,500 distinct papers, 500 allocations) that 2 centres cannot meet.

### B. Measured full-scale simulation (automated tests, not physical devices)
Recorded in `docs/TESTING.md`. **These are simulation measurements, not devices currently connected.**

| Measure | Result | Source test |
|---|---|---|
| Question bank | 3,000 questions, 40 setters × 75, 10 topics | tests/paper_engine (R03, R04) |
| Papers | 1,500 distinct, 90 questions each, exactly 9 per topic | test_r05_r06_r07_full_scale |
| Setter cap | max 6 from one setter in any paper | test_r05_r06_r07_full_scale |
| Fairness | Rasch spread 0.3989 / 0.3988 / 0.3987 at θ −1/0/+1 (< 0.5 marks) | test_fairness (R08) |
| Centres | 500 registered, 400 online / 100 offline, all frozen, packaged and released | tests/integration/test_simulation.py |
| Candidates | 1,500 (3 per centre), blind selection, 500 frozen before distribution | tests/integrity/test_selection.py |
| Offline token | 99 B raw, **132 B** Base64 (≤ 200; one SMS) | tests/release/test_offline.py |

## Limitations (honest)
* Single Mac, loopback addresses: "offline" means the simulated central-link disconnection. A physical cable pull has not been tested.
* Trustees approve from a terminal (the trustee-side signer). In-browser or mobile signing is planned.
* Scoring and publication (GhostScore), GhostReview and GhostVault are planned. Candidates get signed submission
  receipts, not scores.
* Physical camera scanning works only where a webcam is available. The automated test used Chromium's fake camera.

## Recovery
```
# live data/chain backup made before the restart:
ls ~/ghost-backups/prerestart-20261211-061647
# restart central + centres on the same data (chain process left running):
D=~/ghost-verify/demo; cd ~/Projects/vertex
for p in 8443 8444 8445 8100; do lsof -ti tcp:$p -sTCP:LISTEN | xargs -r kill; done
nohup bash deploy/start_main.sh $D/main.env >> $D/main.log 2>&1 &
sleep 15; nohup bash deploy/start_centre.sh $D/C001.env >> $D/C001.log 2>&1 &
nohup bash deploy/start_centre.sh $D/C002.env >> $D/C002.log 2>&1 &
# only if the chain (8545) itself died:  nohup bash deploy/start_chain.sh $D/main.env >> $D/chain.log 2>&1 &
#   (a NEW chain then has no earlier anchors; start_main.sh says so and redeploys the contract)
```
