# VerteX AEGIS / Ghost Paper — Feature & Architecture Status

Audited against `m4/aegis-frontend`, `origin/m1/phase5-m3-integration` (`3711c36`), `origin/m1/schema-v1.2.0` (`28aac11`), and `origin/m3/ghostbrain` (`8acabde`).

## Final Six Visible User Types (Ordinary Portal)
1. **Central Authority** (`exam_authority`): Overview, Examination Management (`/examinations`), GhostForge (`/ghostforge`), Fairness (`/fairness`), Centres (`/centres`), Secure Release (`/release`), GhostLedger (`/ghostledger`), Redacted Incidents & Early Forensic Grants (`/incidents`), Compliance R01–R28 (`/compliance`).
2. **Exam Trustee** (`trustee`): Overview (`/trustee`), Release Authorization (`/trustee/authorize`), Trustee Status (`/trustee/status`), Approval History (`/trustee/history`). All 5 independent trustee accounts preserved.
3. **Centre Superintendent** (`centre_admin`): Overview (`/centres`), Blind Paper Selection A/B/C (`/centre/selection`), Encrypted Packages (`/centre/packages`), Paper Release (`/release`), Candidate Roster (`/centre/candidates`), Offline Server Operations (`/centre/offline`), Centre Audit (`/audit`).
4. **Question Setter** (`paper_setter`): Overview (`/setter`, quota 75 / target 40×75=3,000), Create Question (`/setter/new`), My Questions (`/setter/questions`), Submission Review (`/setter/review`).
5. **Investigator** (`security_ops`): Overview (`/investigator`), Evidence Vault (`/investigator/evidence`), GhostTrace (`/ghosttrace`), GhostBrain (`/incidents`), GhostResponse Advisory (`/investigator/response`), Integrity (`/ghostledger`), plus contextual Audit Trail, System Health, GhostMark, and GhostOptics Lab.
6. **Candidate** (`candidate`): Restored isolated local examination delivery under `/candidate/instructions`, `/candidate/exam`, `/candidate/submit`, and `/candidate/complete` using `ExamLayout`, `AnswerOperationQueue`, `ExamConsoleAdapter`, and `GhostOpticsSurface` — zero administrative controls, zero answer keys, zero biometrics/webcam/GhostEye.

## Maintenance & Removed Scope
- **Super Administrator** (`super_admin`): Removed from the ordinary 6-card login portal (`SELECT YOUR USER TYPE`); preserved under an independently accessible maintenance interface (`/maintenance/login` -> `/maintenance/admin`).
- **Removed permanently**: Legacy `/student/*`, `/invigilator/*`, separate Forensics/Auditor/Tech Ops login options, biometric face/fingerprint screens, webcam surveillance, and GhostEye ML packages.

## Missing Backend Endpoints Requested from M1
1. **Authentication Portal (`/api/v1/auth/resolve`, `/login`, `/otp`, `/logout`)**: Multi-step credential verification, role-mismatch rejection, and token expiry. Currently functional mock only.
2. **Question Setter (`/api/v1/exams/{id}/setter/portfolio`, `POST /questions`, `PUT /questions/{qid}`, `POST /setter:finalize`)**: Authoring, isolated topic quotas, draft editing, and lock enforcement. Currently functional mock only.
3. **Central Candidate Roster Management (`/api/v1/exams/{id}/centres/{c}/candidates`)**: Centralized candidate registration/admit-card provisioning prior to local `offline_client/server.py` `/local/v1/sessions` runtime.
