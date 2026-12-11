# Live walkthrough report: EX-DEMO01 (2026-12-11)

**Deployment:** LIVE single-Mac (central 8443, C001 8444 online, C002 8445 offline, time 8100, chain 8545), build 154ced4.
The existing exam EX-MM was left untouched. Existing accounts, the authority key, the PKI and the chain contract were not changed.
Trustee approvals used the existing live keystores (`~/ghost-verify/demo-trustees`, enrolled during this run, none regenerated).
No lockout tests on live accounts (1 wrong-password attempt on setter.s01 only).

**Result:** 17/17 tests, **129/129 checks PASS**, 17.3 min, no unexpected HTTP error or console error. Each row was observed in the
browser; screenshots in `~/ghost-verify/walk-live-062658/` (0700, outside the repo). The candidate PIN file was deleted afterwards.

**One earlier attempt** (walk-live-062609) stopped at step 1 before creating anything. Cause: a test expectation. The page-error
detector matched the genuine audit value `checkpoint_unavailable`; it now matches only a standalone word "unavailable".

**Offline:** C002's "offline" state is the simulated central-link disconnection ("Operate offline"). A physical network disconnection
was not tested. The camera path used Chromium's fake camera fed with the displayed QR; a physical camera scan is still
unverified.

**State after the run:** EX-DEMO01 is RELEASED: C001 online, C002 by offline QR token. Submissions have receipts and all audit
chains are verified. It is ready to show the judges as a completed exam (see `docs/JUDGE_DEMO.md`).

Exam `EX-DEMO01` · mode `live` · T = 2026-12-11T06:43 local = 2026-12-11T01:13:00Z

| Step | Role | URL | Action | Expected | Actual | Result | ms | Screenshot |
|---|---|---|---|---|---|---|---|---|
| 0 | runner | about:blank | T sanity | T 2026-12-11T06:43 local (2026-12-11T01:13:00Z) leaves enough lead (live: >= 15 min) | 16.0 min ahead | **PASS** | 1 | `00-runner-t-sanity.png` |
| 1 | authority | https://127.0.0.1:8443/command | sign in (8443) | lands on the authority workspace | https://127.0.0.1:8443/command | **PASS** | 667 | `01-authority-sign-in-8443.png` |
| 1 | authority | https://127.0.0.1:8443/command | open "Overview" | page loads with real data or an honest empty / planned state | Command Centre (737 chars) | **PASS** | 1562 | `01-authority-open-overview.png` |
| 1 | authority | https://127.0.0.1:8443/examinations | open "Examinations" | page loads with real data or an honest empty / planned state | Examination Management (591 chars) | **PASS** | 1541 | `01-authority-open-examinations.png` |
| 1 | authority | https://127.0.0.1:8443/ghostforge | open "GhostForge" | page loads with real data or an honest empty / planned state | GhostForge (744 chars) | **PASS** | 1549 | `01-authority-open-ghostforge.png` |
| 1 | authority | https://127.0.0.1:8443/fairness | open "Fairness" | page loads with real data or an honest empty / planned state | Fairness Analytics (528 chars) | **PASS** | 1547 | `01-authority-open-fairness.png` |
| 1 | authority | https://127.0.0.1:8443/centres | open "Centres" | page loads with real data or an honest empty / planned state | Centres (520 chars) | **PASS** | 1549 | `01-authority-open-centres.png` |
| 1 | authority | https://127.0.0.1:8443/release | open "Secure Release" | page loads with real data or an honest empty / planned state | Secure Release (994 chars) | **PASS** | 1549 | `01-authority-open-secure-release.png` |
| 1 | authority | https://127.0.0.1:8443/ghostledger | open "GhostLedger" | page loads with real data or an honest empty / planned state | GhostLedger (740 chars) | **PASS** | 1561 | `01-authority-open-ghostledger.png` |
| 1 | authority | https://127.0.0.1:8443/incidents | open "Incidents" | page loads with real data or an honest empty / planned state | Incidents (179 chars) | **PASS** | 1543 | `01-authority-open-incidents.png` |
| 1 | authority | https://127.0.0.1:8443/compliance | open "Compliance" | page loads with real data or an honest empty / planned state | Compliance (9970 chars) | **PASS** | 1556 | `01-authority-open-compliance.png` |
| 1 | authority | https://127.0.0.1:8443/identity | unbuilt module GhostID | labelled "planned" or not reachable; never fake data | not in any nav; direct URL shows "Access Denied — Least-Privilege Boundary" (no module content) | **PASS** | 11 | `01-authority-unbuilt-module-ghostid.png` |
| 1 | authority | https://127.0.0.1:8443/ghostoptics | unbuilt module GhostOptics | labelled "planned" or not reachable; never fake data | shows "Live · planned" / "Planned (not implemented)" | **PASS** | 12 | `01-authority-unbuilt-module-ghostoptics.png` |
| 1 | authority | https://127.0.0.1:8443/ghostmark | unbuilt module GhostMark | labelled "planned" or not reachable; never fake data | shows "Live · planned" / "Planned (not implemented)" | **PASS** | 8 | `01-authority-unbuilt-module-ghostmark.png` |
| 1 | authority | https://127.0.0.1:8443/diagnostics | unbuilt module Diagnostics | labelled "planned" or not reachable; never fake data | not in any nav; direct URL shows "Access Denied — Least-Privilege Boundary" (no module content) | **PASS** | 9 | `01-authority-unbuilt-module-diagnostics.png` |
| 1 | setter | https://127.0.0.1:8443/setter | sign in (8443) | lands on the setter workspace | https://127.0.0.1:8443/setter | **PASS** | 639 | `01-setter-sign-in-8443.png` |
| 1 | setter | https://127.0.0.1:8443/setter | open "Overview" | page loads with real data or an honest empty / planned state | Paper Setter (251 chars) | **PASS** | 1558 | `01-setter-open-overview.png` |
| 1 | setter | https://127.0.0.1:8443/setter/new | open "Create Question" | page loads with real data or an honest empty / planned state | Paper Setter (251 chars) | **PASS** | 1574 | `01-setter-open-create-question.png` |
| 1 | setter | https://127.0.0.1:8443/setter/questions | open "My Questions" | page loads with real data or an honest empty / planned state | Paper Setter (251 chars) | **PASS** | 1556 | `01-setter-open-my-questions.png` |
| 1 | setter | https://127.0.0.1:8443/setter/review | open "Submission Review" | page loads with real data or an honest empty / planned state | Paper Setter (251 chars) | **PASS** | 1528 | `01-setter-open-submission-review.png` |
| 1 | investigator | https://127.0.0.1:8443/investigator | sign in (8443) | lands on the investigator workspace | https://127.0.0.1:8443/investigator | **PASS** | 639 | `01-investigator-sign-in-8443.png` |
| 1 | investigator | https://127.0.0.1:8443/investigator | open "Overview" | page loads with real data or an honest empty / planned state | Security Operations (319 chars) | **PASS** | 1553 | `01-investigator-open-overview.png` |
| 1 | investigator | https://127.0.0.1:8443/investigator/evidence | open "Evidence Vault" | page loads with real data or an honest empty / planned state | GhostEvidence (325 chars) | **PASS** | 1552 | `01-investigator-open-evidence-vault.png` |
| 1 | investigator | https://127.0.0.1:8443/ghosttrace | open "GhostTrace" | page loads with real data or an honest empty / planned state | GhostTrace (226 chars) | **PASS** | 1552 | `01-investigator-open-ghosttrace.png` |
| 1 | investigator | https://127.0.0.1:8443/incidents | open "GhostBrain" | page loads with real data or an honest empty / planned state | Incidents (211 chars) | **PASS** | 1551 | `01-investigator-open-ghostbrain.png` |
| 1 | investigator | https://127.0.0.1:8443/investigator/response | open "GhostResponse" | page loads with real data or an honest empty / planned state | GhostResponse (251 chars) | **PASS** | 1562 | `01-investigator-open-ghostresponse.png` |
| 1 | investigator | https://127.0.0.1:8443/ghostledger | open "Integrity" | page loads with real data or an honest empty / planned state | GhostLedger (591 chars) | **PASS** | 1553 | `01-investigator-open-integrity.png` |
| 1 | trustee1 | https://127.0.0.1:8443/trustee | sign in (8443) | lands on the trustee workspace | https://127.0.0.1:8443/trustee | **PASS** | 619 | `01-trustee1-sign-in-8443.png` |
| 1 | trustee1 | https://127.0.0.1:8443/trustee | open "Overview" | page loads with real data or an honest empty / planned state | Exam Trustee T1 (588 chars) | **PASS** | 1583 | `01-trustee1-open-overview.png` |
| 1 | trustee1 | https://127.0.0.1:8443/trustee/authorize | open "Release Authorization" | page loads with real data or an honest empty / planned state | Exam Trustee T1 (224 chars) | **PASS** | 1551 | `01-trustee1-open-release-authorization.png` |
| 1 | trustee1 | https://127.0.0.1:8443/trustee/status | open "Trustee Status" | page loads with real data or an honest empty / planned state | Exam Trustee T1 (497 chars) | **PASS** | 1556 | `01-trustee1-open-trustee-status.png` |
| 1 | trustee1 | https://127.0.0.1:8443/trustee/history | open "Approval History" | page loads with real data or an honest empty / planned state | Exam Trustee T1 (617 chars) | **PASS** | 1543 | `01-trustee1-open-approval-history.png` |
| 1 | trustee2 | https://127.0.0.1:8443/trustee | sign in (8443) | lands on the trustee workspace | https://127.0.0.1:8443/trustee | **PASS** | 297 | `01-trustee2-sign-in-8443.png` |
| 1 | trustee3 | https://127.0.0.1:8443/trustee | sign in (8443) | lands on the trustee workspace | https://127.0.0.1:8443/trustee | **PASS** | 279 | `01-trustee3-sign-in-8443.png` |
| 1 | trustee4 | https://127.0.0.1:8443/trustee | sign in (8443) | lands on the trustee workspace | https://127.0.0.1:8443/trustee | **PASS** | 278 | `01-trustee4-sign-in-8443.png` |
| 1 | trustee5 | https://127.0.0.1:8443/trustee | sign in (8443) | lands on the trustee workspace | https://127.0.0.1:8443/trustee | **PASS** | 279 | `01-trustee5-sign-in-8443.png` |
| 1 | supt-C001 | https://127.0.0.1:8444/centres | sign in on the centre host (https://127.0.0.1:8444) | one sign-in (D055), centre workspace | https://127.0.0.1:8444/centres | **PASS** | 620 | `01-supt-C001-sign-in-on-the-centre-host-https-127-0-0-1-8444.png` |
| 1 | supt-C001 | https://127.0.0.1:8444/centres | open "Overview" | page loads with real data or an honest empty / planned state | Centre C001 (350 chars) | **PASS** | 1555 | `01-supt-C001-open-overview.png` |
| 1 | supt-C001 | https://127.0.0.1:8444/centre/selection | open "Paper Selection" | page loads with real data or an honest empty / planned state | Blind Paper Selection (333 chars) | **PASS** | 1554 | `01-supt-C001-open-paper-selection.png` |
| 1 | supt-C001 | https://127.0.0.1:8444/centre/packages | open "Packages" | page loads with real data or an honest empty / planned state | Encrypted Package (593 chars) | **PASS** | 1525 | `01-supt-C001-open-packages.png` |
| 1 | supt-C001 | https://127.0.0.1:8444/release | open "Secure Release" | page loads with real data or an honest empty / planned state | Paper Release (174 chars) | **PASS** | 1550 | `01-supt-C001-open-secure-release.png` |
| 1 | supt-C001 | https://127.0.0.1:8444/centre/candidates | open "Candidates" | page loads with real data or an honest empty / planned state | Candidate Roster (292 chars) | **PASS** | 1546 | `01-supt-C001-open-candidates.png` |
| 1 | supt-C001 | https://127.0.0.1:8444/centre/offline | open "Offline Operations" | page loads with real data or an honest empty / planned state | Release & Offline Operation (1312 chars) | **PASS** | 1553 | `01-supt-C001-open-offline-operations.png` |
| 1 | supt-C001 | https://127.0.0.1:8444/audit | open "Audit" | page loads with real data or an honest empty / planned state | Audit Trail (879 chars) | **PASS** | 1567 | `01-supt-C001-open-audit.png` |
| 1 | supt-C002 | https://127.0.0.1:8445/centres | sign in on the centre host (https://127.0.0.1:8445) | one sign-in (D055), centre workspace | https://127.0.0.1:8445/centres | **PASS** | 609 | `01-supt-C002-sign-in-on-the-centre-host-https-127-0-0-1-8445.png` |
| 1 | supt-C002 | https://127.0.0.1:8445/centres | open "Overview" | page loads with real data or an honest empty / planned state | Centre C002 (351 chars) | **PASS** | 1552 | `01-supt-C002-open-overview.png` |
| 1 | supt-C002 | https://127.0.0.1:8445/centre/selection | open "Paper Selection" | page loads with real data or an honest empty / planned state | Blind Paper Selection (333 chars) | **PASS** | 1552 | `01-supt-C002-open-paper-selection.png` |
| 1 | supt-C002 | https://127.0.0.1:8445/centre/packages | open "Packages" | page loads with real data or an honest empty / planned state | Encrypted Package (594 chars) | **PASS** | 1547 | `01-supt-C002-open-packages.png` |
| 1 | supt-C002 | https://127.0.0.1:8445/release | open "Secure Release" | page loads with real data or an honest empty / planned state | Paper Release (174 chars) | **PASS** | 1549 | `01-supt-C002-open-secure-release.png` |
| 1 | supt-C002 | https://127.0.0.1:8445/centre/candidates | open "Candidates" | page loads with real data or an honest empty / planned state | Candidate Roster (292 chars) | **PASS** | 1554 | `01-supt-C002-open-candidates.png` |
| 1 | supt-C002 | https://127.0.0.1:8445/centre/offline | open "Offline Operations" | page loads with real data or an honest empty / planned state | Release & Offline Operation (1721 chars) | **PASS** | 1550 | `01-supt-C002-open-offline-operations.png` |
| 1 | supt-C002 | https://127.0.0.1:8445/audit | open "Audit" | page loads with real data or an honest empty / planned state | Audit Trail (1585 chars) | **PASS** | 1545 | `01-supt-C002-open-audit.png` |
| 2 | authority | https://127.0.0.1:8443/examinations | create exam form shows local and UTC T | Local 2026-12-11 06:43 and UTC 2026-12-11T01:13:00Z | Local: Dec 11, 2026, 6:43 AM (Asia/Calcutta) UTC (sent): 2026-12-11 01:13 UTC · in 14 min | **PASS** | 118 | `02-authority-create-exam-form-shows-local-and-utc-t.png` |
| 2 | authority | https://127.0.0.1:8443/examinations | Create on backend | EX-DEMO01 created, T stored as 2026-12-11T01:13:00Z | EX-DEMO01 listed | **PASS** | 177 | `02-authority-create-on-backend.png` |
| 2 | authority | https://127.0.0.1:8443/centres | register C001 | C001 registered from its public file | C001 registered | **PASS** | 151 | `02-authority-register-c001.png` |
| 2 | authority | https://127.0.0.1:8443/centres | register C002 | C002 registered from its public file | C002 registered | **PASS** | 52 | `02-authority-register-c002.png` |
| 3 | setter | https://127.0.0.1:8443/setter/new | save draft | draft saved | draft saved | **PASS** | 9433 | `03-setter-save-draft.png` |
| 3 | setter | https://127.0.0.1:8443/setter/questions | submit question | submitted | submitted | **PASS** | 114 | `03-setter-submit-question.png` |
| 3 | setter | https://127.0.0.1:8443/setter/review | finalise portfolio | portfolio finalised and locked | finalised | **PASS** | 329 | `03-setter-finalise-portfolio.png` |
| 4 | supt-C001 | https://127.0.0.1:8444/centre/candidates | register CAND-C0011 | admit card with PIN shown once, then cleared | registered; PIN stored in the 0600 file, screen cleared | **PASS** | 185 | `04-supt-C001-register-cand-c0011.png` |
| 4 | supt-C001 | https://127.0.0.1:8444/centre/candidates | register CAND-C0012 | admit card with PIN shown once, then cleared | registered; PIN stored in the 0600 file, screen cleared | **PASS** | 145 | `04-supt-C001-register-cand-c0012.png` |
| 4 | supt-C002 | https://127.0.0.1:8445/centre/candidates | register CAND-C0021 | admit card with PIN shown once, then cleared | registered; PIN stored in the 0600 file, screen cleared | **PASS** | 173 | `04-supt-C002-register-cand-c0021.png` |
| 5 | authority | https://127.0.0.1:8443/ghostforge | generate (registered centres) | papers generated and gated | generated | **PASS** | 1388 | `05-authority-generate-registered-centres.png` |
| 5 | authority | https://127.0.0.1:8443/examinations | allocate candidate groups | allocated | allocated | **PASS** | 337 | `05-authority-allocate-candidate-groups.png` |
| 5 | authority | https://127.0.0.1:8443/fairness | fairness: Rasch spreads | each spread <= 0.50, verdict PASS | θ=-1.0: 0.168, θ=0.0: 0.243, θ=1.0: 0.251 | **PASS** | 45 | `05-authority-fairness-rasch-spreads.png` |
| 5 | authority | https://127.0.0.1:8443/fairness | max questions per setter per paper | <= 6 | 6 WITHIN CAP 6 | **PASS** | 3 | `05-authority-max-questions-per-setter-per-paper.png` |
| 5 | authority | https://127.0.0.1:8443/fairness | intra-centre overlap | zero shared questions among A/B/C at each centre | max 0 · mean 0 shared questions over 6 pairs ZERO OVERLAP | **PASS** | 184 | `05-authority-intra-centre-overlap.png` |
| 6 | supt-C001 | https://127.0.0.1:8444/centre/selection | blind-select Paper A | selection signed by the centre key and confirmed | confirmed | **PASS** | 189 | `06-supt-C001-blind-select-paper-a.png` |
| 6 | supt-C002 | https://127.0.0.1:8445/centre/selection | blind-select Paper B | selection signed by the centre key and confirmed | confirmed | **PASS** | 193 | `06-supt-C002-blind-select-paper-b.png` |
| 6 | authority | https://127.0.0.1:8443/examinations | Finalize selection | accepted by the backend | done | **PASS** | 341 | `06-authority-finalize-selection.png` |
| 6 | authority | https://127.0.0.1:8443/examinations | Freeze assignments | accepted by the backend | done | **PASS** | 389 | `06-authority-freeze-assignments.png` |
| 6 | authority | https://127.0.0.1:8443/examinations | Anchor root on blockchain | accepted by the backend | done | **PASS** | 577 | `06-authority-anchor-root-on-blockchain.png` |
| 6 | authority | https://127.0.0.1:8443/examinations | Distribute encrypted packages | accepted by the backend | done | **PASS** | 312 | `06-authority-distribute-encrypted-packages.png` |
| 6 | authority | https://127.0.0.1:8443/ghostledger | on-chain root vs signed root | on-chain root matches signed root | matches | **PASS** | 94 | `06-authority-on-chain-root-vs-signed-root.png` |
| 7 | supt-C001 | https://127.0.0.1:8444/centre/packages | fetch from central | bundle staged and verified | stage=staged, paper_in_memory=false | **PASS** | 139 | `07-supt-C001-fetch-from-central.png` |
| 7 | supt-C002 | https://127.0.0.1:8445/centre/packages | fetch from central | bundle staged and verified | stage=staged, paper_in_memory=false | **PASS** | 124 | `07-supt-C002-fetch-from-central.png` |
| 7 | candidate | https://127.0.0.1:8444/candidate/instructions | candidate signs in before T | may sign in and wait; the paper is NOT readable (409 not released) | The paper is not available yet: HTTP 409: paper not released at this centre yet. This page checks again every 5 seconds. | **PASS** | 588 | `07-candidate-candidate-signs-in-before-t.png` |
| 8 | authority | https://127.0.0.1:8443/release | enrol trustee 1 public key | key enrolled | key 8e381f22fadb9e40 | **PASS** | 1059 | `08-authority-enrol-trustee-1-public-key.png` |
| 8 | authority | https://127.0.0.1:8443/release | enrol trustee 2 public key | key enrolled | key 8cd1e9312810f9a8 | **PASS** | 876 | `08-authority-enrol-trustee-2-public-key.png` |
| 8 | authority | https://127.0.0.1:8443/release | enrol trustee 3 public key | key enrolled | key ded7a7857dd7ebd4 | **PASS** | 867 | `08-authority-enrol-trustee-3-public-key.png` |
| 8 | authority | https://127.0.0.1:8443/release | enrol trustee 4 public key | key enrolled | key cde8326983026719 | **PASS** | 864 | `08-authority-enrol-trustee-4-public-key.png` |
| 8 | authority | https://127.0.0.1:8443/release | enrol trustee 5 public key | key enrolled | key fd23d0d4e3fab7f4 | **PASS** | 912 | `08-authority-enrol-trustee-5-public-key.png` |
| 8 | trustee1 | https://127.0.0.1:8443/release | trustee 1 signs approval on their device (trustee_signer) | approval accepted | accepted | **PASS** | 1073 | `08-trustee1-trustee-1-signs-approval-on-their-device-trustee-signer.png` |
| 8 | trustee2 | https://127.0.0.1:8443/release | trustee 2 signs approval on their device (trustee_signer) | approval accepted | accepted | **PASS** | 1067 | `08-trustee2-trustee-2-signs-approval-on-their-device-trustee-signer.png` |
| 8 | supt-C001 | https://127.0.0.1:8444/centre/offline | request online release with 2 approvals | refused: no_quorum | Online release rejected HTTP 409 no_quorum: only 2 of the required 3 trustee approvals | **PASS** | 139 | `08-supt-C001-request-online-release-with-2-approvals.png` |
| 8 | trustee3 | https://127.0.0.1:8443/release | trustee 3 signs approval on their device | approval accepted (quorum 3 of 5) | accepted | **PASS** | 1071 | `08-trustee3-trustee-3-signs-approval-on-their-device.png` |
| 8 | supt-C001 | https://127.0.0.1:8444/centre/offline | request online release with 3 approvals before T | refused: before_release_time | Online release rejected HTTP 409 before_release_time: release time not reached (independent time service) | **PASS** | 94 | `08-supt-C001-request-online-release-with-3-approvals-before-t.png` |
| 8 | trustee1 | https://127.0.0.1:8443/trustee | trustee sees the quorum | 3 verified approvals | VERIFIED APPROVALS | **PASS** | 312 | `08-trustee1-trustee-sees-the-quorum.png` |
| 9 | supt-C001 | https://127.0.0.1:8444/centre/offline | online release at T | released after T (time service authoritative) | released 2026-12-11T01:13:16.015Z | **PASS** | 875636 | `09-supt-C001-online-release-at-t.png` |
| 9 | candidate-C0011 | https://127.0.0.1:8444/candidate/exam | sign in, begin | 90 questions shown | Question 1 / 90 | **PASS** | 462 | `09-candidate-C0011-sign-in-begin.png` |
| 9 | candidate-C0012 | https://127.0.0.1:8444/candidate/exam | second candidate signs in on C001 | 90 questions shown | Question 1 / 90 | **PASS** | 691 | `09-candidate-C0012-second-candidate-signs-in-on-c001.png` |
| 9 | supt-C001 | https://127.0.0.1:8444/centre/candidates | delivery view | same 90 question ids, different per-candidate order, no text | 2 candidates; first ids Q0065[DACB] vs Q0237[DBCA] | **PASS** | 59 | `09-supt-C001-delivery-view.png` |
| 10 | candidate-C0011 | https://127.0.0.1:8444/candidate/exam | answer Q1, mark for review, answer Q2 | saved on centre server | all answers saved | **PASS** | 157 | `10-candidate-C0011-answer-q1-mark-for-review-answer-q2.png` |
| 10 | candidate-C0011 | https://127.0.0.1:8444/candidate/exam | reload the page | same session restored; answers and mark persist | Q1 answer and review mark restored after reload | **PASS** | 3548 | `10-candidate-C0011-reload-the-page.png` |
| 10 | candidate-C0011 | https://127.0.0.1:8444/candidate/exam | lose the connection to the centre server | banner shows pending answers; they flush on reconnect | banner: "Connection to the centre server lost. 1 answer(s) are kept on this terminal and will be saved automatically when the connection returns (ret" → flushed | **PASS** | 2943 | `10-candidate-C0011-lose-the-connection-to-the-centre-server.png` |
| 10 | candidate-C0011 | https://127.0.0.1:8444/candidate/exam | terminal swap: sign in on another terminal | new terminal resumes; old tab is invalidated | old tab shows terminal-superseded; new terminal has Q3 answer | **PASS** | 776 | `10-candidate-C0011-terminal-swap-sign-in-on-another-terminal.png` |
| 10 | candidate-C0011 | https://127.0.0.1:8444/candidate/complete | submit | signed receipt; then locked | receipt shown; change after submit refused (409) | **PASS** | 417 | `10-candidate-C0011-submit.png` |
| 10 | candidate-C0012 | https://127.0.0.1:8444/candidate/complete | answer and submit | signed receipt | receipt | **PASS** | 428 | `10-candidate-C0012-answer-and-submit.png` |
| 11 | supt-C002 | https://127.0.0.1:8445/centre/offline | go offline | central link disabled | offline | **PASS** | 83 | `11-supt-C002-go-offline.png` |
| 13 | authority | https://127.0.0.1:8443/release | emergency token for ONLINE C001 without a reason | refused (Issue disabled until a >= 10-char reason) | Issue token disabled; emergency notice shown | **PASS** | 24 | `13-authority-emergency-token-for-online-c001-without-a-reason.png` |
| 13 | authority | https://127.0.0.1:8443/release | emergency token for C001 with a reason | issued; flagged emergency | issued (kept in memory only, used below as the wrong-centre token) | **PASS** | 181 | `13-authority-emergency-token-for-c001-with-a-reason.png` |
| 13 | authority | https://127.0.0.1:8443/audit | reason in the signed audit chain | release_offline_token_issued for C001 with emergency=True and the reason | 56 2026-12-11T01:13:27.291992Z central-authority release_offline_token_issued token_raw_bytes=99 · trustees=1,2,3 · emergency=true · reason=WALKTHROUGH: simulated C001 central link failure (no token u | **PASS** | 97 | `13-authority-reason-in-the-signed-audit-chain.png` |
| 11 | authority | https://127.0.0.1:8443/release | issue offline token for C002 (QR + 132 chars) | token <= 200 bytes, QR shown | 132 chars; QR captured for the upload/camera paths (0600 temp file) | **PASS** | 382 | `11-authority-issue-offline-token-for-c002-qr-132-chars.png` |
| 11 | supt-C002 | https://127.0.0.1:8445/centre/offline | QR path 1: upload a photo of the QR | decoded into the token field (132 chars) | decoded by native BarcodeDetector. | **PASS** | 1344 | `11-supt-C002-qr-path-1-upload-a-photo-of-the-qr.png` |
| 11 | supt-C002 | https://127.0.0.1:8445/centre/offline | QR path 2: webcam scan | decoded from the camera stream | decoded from a camera stream (Chromium fake camera fed with the displayed QR; no physical webcam on this run) | **PASS** | 848 | `11-supt-C002-qr-path-2-webcam-scan.png` |
| 11 | supt-C002 | https://127.0.0.1:8445/centre/offline | tampered token (one character changed) | refused by the centre server | Token refused by this centre server: HTTP 403 token_rejected: release rejected: share from trustee 1 does not match signed commitment. A token is valid only for | **PASS** | 107 | `11-supt-C002-tampered-token-one-character-changed.png` |
| 11 | supt-C002 | https://127.0.0.1:8445/centre/offline | token for the wrong centre (C001 emergency token) | refused by the centre server | Token refused by this centre server: HTTP 403 token_rejected: release rejected: token is for a different centre. A token is valid only for this centre and this  | **PASS** | 2906 | `11-supt-C002-token-for-the-wrong-centre-c001-emergency-token.png` |
| 11 | supt-C002 | https://127.0.0.1:8445/centre/offline | QR path 3: typed token, correct | released offline | released | **PASS** | 2933 | `11-supt-C002-qr-path-3-typed-token-correct.png` |
| 11 | candidate-C0021 | https://127.0.0.1:8445/candidate/complete | sits the exam offline and submits | signed receipt while C002 is offline | receipt | **PASS** | 1022 | `11-candidate-C0021-sits-the-exam-offline-and-submits.png` |
| 12 | supt-C002 | https://127.0.0.1:8445/centre/offline | reconnect + synchronize | unsynced events drop to 0 | unsynced_audit_events = 0 | **PASS** | 160 | `12-supt-C002-reconnect-synchronize.png` |
| 12 | supt-C001 | https://127.0.0.1:8444/centre/offline | synchronize | unsynced events 0 | synced | **PASS** | 136 | `12-supt-C001-synchronize.png` |
| 12 | authority | https://127.0.0.1:8443/ghostledger | audit chains on central | all chains verified (central + C001 + C002) | ALL 3 CHAINS VERIFIED SNAPSHOT ADED37BB2DE02651… | **PASS** | 107 | `12-authority-audit-chains-on-central.png` |
| 14 | investigator | https://127.0.0.1:8443/ghosttrace | build rehearsal leak from a released paper; investigate | report ranks the released paper and its centre first | LR-LEAK-MXIALJMX: top P0001 C001 29 29 1.000 heuristic · uncalibrated · source single_paper | **PASS** | 3315 | `14-investigator-build-rehearsal-leak-from-a-released-paper-investigate.png` |
| 14 | investigator | https://127.0.0.1:8443/incidents | GhostBrain incident, timeline, hypotheses | incident listed with timeline and ranked hypotheses | incident with timeline and hypotheses | **PASS** | 119 | `14-investigator-ghostbrain-incident-timeline-hypotheses.png` |
| 14 | investigator | https://127.0.0.1:8443/investigator/evidence | verify evidence hash | stored bytes re-hash to the recorded SHA-256 | toast "intact: stored bytes match the recorded SHA-256"; INTEGRITY STATUS intact | **PASS** | 192 | `14-investigator-verify-evidence-hash.png` |
| 14 | investigator | https://127.0.0.1:8443/ghosttrace | fabricated leak (25 invented items) | no definitive attribution to any paper or centre | LR-LEAK-MXIALN2W: source class fabricated, decoy fraction 1.00, attributions: none | **PASS** | 1442 | `14-investigator-fabricated-leak-25-invented-items.png` |
| 14 | investigator | https://127.0.0.1:8443/ghosttrace | setter-memory leak (one setter's own questions) | no definitive attribution to a single centre; setter-memory caveat | setter S01, 40 items → LR-LEAK-MXIALO2Q: source setter_memory; top P0001 C001 1 1 0.000 heuristic · uncalibrated / P0004 C002 1 1 0.000 heuristic · uncalibrated / P0002 — 1 1 0.000 heuristic · uncalibrated; caveat:  · Se | **PASS** | 2324 | `14-investigator-setter-memory-leak-one-setter-s-own-questions.png` |
| 15 | authority | https://127.0.0.1:8443/ghostledger | recompute & verify assignment root | recomputed root matches the signed root | matches | **PASS** | 93 | `15-authority-recompute-verify-assignment-root.png` |
| 15 | authority | https://127.0.0.1:8443/ghostledger | anchor + audit chains | on-chain root matches; all chains verified | ALL 3 CHAINS VERIFIED SNAPSHOT BEE048F1620C497D… | **PASS** | 9 | `15-authority-anchor-audit-chains.png` |
| 15 | supt-C001 | https://127.0.0.1:8444/centre/candidates | submission manifest signatures | every manifest signature verified | 2 MANIFEST(S), ALL SIGNATURES VERIFIED | **PASS** | 61 | `15-supt-C001-submission-manifest-signatures.png` |
| 15 | supt-C002 | https://127.0.0.1:8445/centre/candidates | submission manifest signatures | every manifest signature verified | 1 MANIFEST(S), ALL SIGNATURES VERIFIED | **PASS** | 114 | `15-supt-C002-submission-manifest-signatures.png` |
| 16 | authority | https://127.0.0.1:8443/compliance | compliance table | 28 requirements, live values; R01/R02/R07/R10 may fail at 2-centre scale | 28 rows; failing: R01, R02, R07, R10 | **PASS** | 830 | `16-authority-compliance-table.png` |
| 17 | negative | https://127.0.0.1:8443/login | wrong password (1 attempt on setter.s01) | Invalid credentials | Invalid credentials. | **PASS** | 656 | `17-negative-wrong-password-1-attempt-on-setter-s01.png` |
| 17 | negative | https://127.0.0.1:8443/login | wrong role (setter credential as Central Authority) | role mismatch rejected | Role mismatch rejected: this credential does not belong to the selected user type or centre. | **PASS** | 309 | `17-negative-wrong-role-setter-credential-as-central-authority.png` |
| 17 | setter | https://127.0.0.1:8443/examinations | setter opens the authority's Examinations page | denied | redirected/denied (/examinations) | **PASS** | 21510 | `17-setter-setter-opens-the-authority-s-examinations-page.png` |
| 17 | setter | https://127.0.0.1:8443/examinations | setter calls the authority's and investigator's APIs | 401/403 | close → 403, forensic bank → 403 | **PASS** | 57 | `17-setter-setter-calls-the-authority-s-and-investigator-s-apis.png` |
| 17 | investigator | https://127.0.0.1:8443/ghosttrace | investigator reads another exam | 403 | 403 | **PASS** | 53 | `17-investigator-investigator-reads-another-exam.png` |
| 17 | candidate-C0012 | https://127.0.0.1:8444/candidate/complete | candidate reads another candidate's session | 401 | 401 candidate session not authenticated on this terminal | **PASS** | 14 | `17-candidate-C0012-candidate-reads-another-candidate-s-session.png` |
| 17 | setter | https://127.0.0.1:8443/login | logout revokes the session | old token refused after logout | old bearer → 401; browser back at /login | **PASS** | 237 | `17-setter-logout-revokes-the-session.png` |

| Step | PASS | FAIL |
|---|---|---|
| 0 | 1 | 0 |
| 1 | 51 | 0 |
| 2 | 4 | 0 |
| 3 | 3 | 0 |
| 4 | 3 | 0 |
| 5 | 5 | 0 |
| 6 | 7 | 0 |
| 7 | 3 | 0 |
| 8 | 11 | 0 |
| 9 | 4 | 0 |
| 10 | 6 | 0 |
| 11 | 8 | 0 |
| 12 | 3 | 0 |
| 13 | 3 | 0 |
| 14 | 5 | 0 |
| 15 | 4 | 0 |
| 16 | 1 | 0 |
| 17 | 7 | 0 |

HTTP >= 400 / console errors recorded: 231 (231 declared as expected by their step, 0 unexpected).

| Step | Expected refusal (method + path prefix) | Count |
|---|---|---|
| 1 | `404 GET 404 GET /api/v1/exams/EX-DEMO01` | 30 |
| 1 | `404 GET 404 GET /api/v1/exams/EX-MM` | 7 |
| 1 | `404 GET 404 GET /local/v1/roster` | 2 |
| 1 | `404 GET 404 GET /local/v1/selection` | 2 |
| 2 | `404 GET 404 GET /api/v1/exams/EX-DEMO01` | 1 |
| 3 | `404 GET 404 GET /api/v1/exams/EX-DEMO01` | 3 |
| 5 | `404 GET 404 GET /api/v1/exams/EX-DEMO01` | 1 |
| 6 | `404 GET 404 GET /api/v1/exams/EX-DEMO01` | 1 |
| 7 | `409 GET 409 GET /local/v1/sessions/e_k1qrJtnw8ZUEsOpqfD3Q` | 1 |
| 8 | `409 GET 409 GET /local/v1/sessions/e_k1qrJtnw8ZUEsOpqfD3Q` | 2 |
| 8 | `409 POST 409 POST /local/v1/release/online` | 2 |
| 9 | `409 GET 409 GET /local/v1/sessions/e_k1qrJtnw8ZUEsOpqfD3Q` | 174 |
| 10 | `401 PUT 401 PUT /local/v1/sessions/e_k1qrJtnw8ZUEsOpqfD3Q` | 1 |
| 11 | `403 POST 403 POST /local/v1/release` | 2 |
| 17 | `401 POST 401 POST /api/v1/auth/login` | 1 |
| 17 | `403 POST 403 POST /api/v1/auth/login` | 1 |
