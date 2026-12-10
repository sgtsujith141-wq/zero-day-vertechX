# Frontend control inventory (live mode)

Page → control → API call → status. "Verified (E2E)" means exercised through the browser by
`frontend/e2e-live/pipeline.spec.ts` against a running isolated deployment (central 9443, C001 9444, C002 9445,
time 9100, chain 9545). That spec covers the full chain: create exam, setter, generate, allocate, select, freeze,
anchor, distribute, fetch, approve, online release, offline token release, candidate exam, submit, sync and
investigate. "Unit" means covered by vitest or pytest only. Changed controls are marked with the item/decision
that changed them.

| Page (route) | Control | API call | Status |
|---|---|---|---|
| Login (`/login`) | User-type card → Continue → identifier + password → Verify Credential (staff) | `POST /api/v1/auth/login` (central) | Verified (E2E) for authority, setter, investigator, trustee |
| Login on a centre host | Centre Superintendent → username + password (no centre field; centre shown from this host) | `POST /local/v1/operator/login` (centre) | Verified (E2E), D055 single sign-in |
| Login on a centre host | Candidate → candidate ID + PIN | `POST /local/v1/sessions` (centre) | Verified (E2E) |
| Examinations (`/examinations`) | Create Examination → ID, T (local; local + UTC preview, inline validation) → Create on backend | `POST /api/v1/exams` | Verified (E2E), D053 (IST fix, `release_in_past`) |
| Examinations | Allocate candidate groups (confirm) | `POST …/allocation` | Verified (E2E) |
| Examinations | Finalize selection (confirm) | `POST …/selection:finalize` | Verified (E2E) |
| Examinations | Freeze assignments (confirm) | `POST …/assignments:freeze` | Verified (E2E) |
| Examinations | Anchor root on blockchain (confirm) | `POST …/chain:anchor` | Verified (E2E) |
| Examinations | Distribute encrypted packages (confirm) | `POST …/distribute` | Verified (E2E) |
| Examinations | Close examination | `POST …/close` | Not exercised by the pipeline spec |
| Centres (`/centres`, authority) | Choose `<centre>.public.json` → Register Cxxx | `POST /api/v1/centres` | Verified (E2E) |
| GhostForge (`/ghostforge`) | Seed, Scale (registered centres / official) → Generate | `POST …/papers:generate` | Verified (E2E), registered-centres scale |
| Fairness (`/fairness`) | Fairness panel (read) | `GET …/analytics/papers` | Verified (E2E): PASS shown |
| GhostLedger (`/ghostledger`) | On-chain root check (read) | `GET …/chain` | Verified (E2E): "on-chain root matches signed root" |
| Secure Release (`/release`, authority) | Trustee key: T1–T5 select + public key → Enrol | `POST /api/v1/trustees/{n}/key` | Verified (E2E) for T1–T4 |
| Secure Release | Offline release token: centre select → Issue token (QR + 132 chars, Clear from screen) | `POST …/release/{c}/offline-token?qr=true` | Verified (E2E) for C002 (offline) |
| Secure Release | Online centre in the list → emergency reason → Issue token | `POST …/offline-token?qr=true&reason=…` | Unit (pytest `test_emergency_token.py`), Phase 2 item 6 |
| Trustee (`/trustee`) | Approval status (read) | `GET …/approvals/status` | Verified (E2E) |
| Setter Create Question (`/setter/new`) | Stem, 4 options, correct radio, difficulty → Save draft | `POST …/setter/questions` | Verified (E2E) |
| Setter My Questions | Submit (per draft) | `POST …/setter/questions/{id}:submit` | Verified (E2E) |
| Setter Submission Review | Finalise portfolio (confirm) | `POST …/setter:finalize` | Verified (E2E) |
| Centre Candidates (`/centre/candidates`) | Candidate ID + Hall → Register (admit card shown once → Clear from screen) | `POST /local/v1/roster` → centre-signed `POST …/roster:centre` | Verified (E2E), D055 |
| Centre Candidates | Roster table (read) | `GET /local/v1/roster` → `GET …/roster:centre` | Verified (E2E), D055 |
| Centre Candidates | Paper delivery panel (ids and order only) | `GET /local/v1/delivery` | Unit (pytest `test_delivery.py`), Phase 2 item 1 |
| Paper Selection (`/centre/selection`) | Paper A/B/C → Sign & submit selection | `GET/POST /local/v1/selection` | Verified (E2E), no second sign-in (D055) |
| Packages (`/centre/packages`) | Fetch from central | `POST /local/v1/bundle:fetch` | Verified (E2E) |
| Packages | Choose bundle file → Import file | `POST /local/v1/bundle:import` | Not exercised by the pipeline spec |
| Offline Operations (`/centre/offline`) | Request online release | `POST /local/v1/release/online` | Verified (E2E): refused before T, released after T |
| Offline Operations | Token: camera scan / upload photo of QR / type 132 chars (length + shape hint) → Release with token | `POST /local/v1/release` | Verified (E2E) by typed token; QR decode via bundled jsQR: see Phase 2 notes |
| Offline Operations | Go offline / Reconnect / Synchronize | `POST /local/v1/connectivity`, `POST /local/v1/sync` | Verified (E2E): Reconnect + Synchronize |
| Audit (`/audit`, superintendent on centre host) | Centre's own signed chain (read) | `GET /local/v1/audit` | D055 (no central session needed) |
| Candidate (`/candidate/*`) | Begin examination; option radios; Next/Previous; Mark for review; Clear answer | `GET …/paper`, `PUT …/responses` | Verified (E2E) |
| Candidate | Submit examination → confirm Submit → receipt (manifest SHA-256, centre key) | `POST …/submit`, `GET …/receipt` | Verified (E2E) |
| Candidate | Connection-lost banner (pending count, last contact), terminal superseded banner, persisted queue | heartbeat `GET /local/v1/status`; queue in localStorage (ids, labels, seq only) | Unit (vitest `pendingQueue.test.ts`), Phase 2 item 4 |
| GhostTrace (`/ghosttrace`) | Build rehearsal leak from a released paper → Store evidence & investigate | `POST …/forensics/leaks` (evidence + GhostTrace) | Verified (E2E) |
| GhostBrain (`/incidents`) | Incident list (read) | `GET …/forensics/incidents` | Verified (E2E): INC- shown |
| GhostID / GhostOptics / GhostMark / Diagnostics / Users | Explicit "not implemented" panels | none | Labelled honestly (D050) |
