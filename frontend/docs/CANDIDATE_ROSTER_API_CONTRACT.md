# Central Candidate Roster & Local Session API Contract

**Endpoints**:
- **Central Roster Management (Proposed / Pending M1)**: `/api/v1/exams/{exam_id}/centres/{centre_id}/candidates`
- **Local Examination Delivery Server (Implemented by M1 in `offline_client/server.py`)**: `/local/v1/sessions*`

---

## Architectural Separation: Central Roster vs Local Sessions
1. **Central Candidate Roster (`/api/v1/exams/{exam_id}/centres/{centre_id}/candidates`)**:
   - Owned by M1 Central API; accessed by `centre_admin` (strictly scoped to caller's `assignedCentreId`) and `exam_authority` (summary counts / registration only).
   - Stores pre-exam registration state (`registered |hall_assigned | suspended | withdrawn`) and links to the signed per-centre `admit_cards` bundle (`D029`, storing `scrypt(PIN)` hashes inside encrypted/centre bundles without plaintext PINs in DB).
   - **Never exposes candidate answers, question stems, or scoring keys.**
2. **Local Examination Sessions (`/local/v1/sessions*`)**:
   - Implemented in `offline_client/server.py` (port `8200` per centre).
   - Operates completely offline after the centre bundle and release token unlock the distributed paper in local memory.
   - Candidate authenticates directly against `POST /local/v1/sessions` using `{ candidate_id, pin }` verified via `scrypt` against the bundle roster (`D029`), returning `{ session_id, resumed }`.
   - Candidate examination console then interacts ONLY with:
     - `GET /local/v1/sessions/{sid}/paper`
     - `PUT /local/v1/sessions/{sid}/responses`
     - `POST /local/v1/sessions/{sid}/submit`

---

## 1. Retrieve Centre Candidate Roster (`GET /api/v1/exams/{exam_id}/centres/{centre_id}/candidates`) [Proposed]
- **Query Parameters**: `status?` (`registered | in_progress | submitted`), `search?`, `page=1`, `page_size=50`
- **Authorization**: Bearer `centre_admin` bound to `{centre_id}` (403 on any other `{centre_id}`), or `exam_authority` (redacted aggregates)
- **Response (`200 OK`)**:
```json
{
  "exam_id": "EX-DEMO2026",
  "centre_id": "C001",
  "pagination": { "page": 1, "page_size": 50, "total_items": 2 },
  "counts": { "total": 2, "not_started": 1, "in_progress": 0, "submitted": 1 },
  "candidates": [
    {
      "candidate_id": "CAND-2026-0042",
      "exam_id": "EX-DEMO2026",
      "centre_id": "C001",
      "hall_id": "HALL-A",
      "terminal_id": "TERM-C001-01",
      "registration_status": "registered",
      "local_session_id": null,
      "session_status": "not_started",
      "updated_at": "2026-12-10T08:00:00Z"
    }
  ]
}
```
- **Errors**: `401`, `403` (`cross_centre_forbidden`), `404` (exam or centre not found).
- **Frontend Consumer**: `src/features/centre/CentreCandidatesPage.tsx`.

---

## 2. Register / Provision Candidate (`POST /api/v1/exams/{exam_id}/centres/{centre_id}/candidates`) [Proposed]
- **Request Schema**:
```json
{
  "candidate_id": "CAND-2026-0199",
  "hall_id": "HALL-A",
  "terminal_id": "TERM-C001-09"
}
```
- **Response (`201 Created`)**: Same candidate entry shape above, plus optional out-of-band admit-card bundle update trigger (`admit_cards.SYNTHETIC.json` never returned as plaintext secret in production roster queries).
- **Errors**: `403` (wrong centre), `409` (duplicate candidate or exam already `RELEASED`/`CLOSED`), `422`.
- **Frontend Consumer**: `CentreCandidatesPage.tsx` (`handleProvisionCandidate`).

---

## 3. Existing Local Examination Server Session Contracts (`offline_client/server.py`) [Implemented in M1]
- **`POST /local/v1/sessions`**:
  - Request: `{ "candidate_id": "CAND-2026-0042", "pin": "<4_DIGIT_TEST_PIN>" }`
  - Response (`200`): `{ "session_id": "tok_...", "resumed": false }`
  - Errors: `403 invalid admit card credentials`
- **`GET /local/v1/sessions/{sid}/paper`**:
  - Response (`200`): `{ "candidate_id": "CAND-2026-0042", "marks_per_question": 1, "questions": [{ "question_id": "Q0001", "topic_id": "T01", "stem": "...", "answered": false, "options": [{ "display_label": "A", "text": "..." }] }] }`
  - *Invariant*: `_orig` answer option labels and correct keys are stripped server-side before returning to browser.
- **`PUT /local/v1/sessions/{sid}/responses`**:
  - Request: `{ "question_id": "Q0001", "display_label": "B" }` (or `null` to clear)
  - Response (`200`): `{ "saved": true }` (`409 already submitted` if finalized; `404` unknown session/question)
- **`POST /local/v1/sessions/{sid}/submit`**:
  - Response (`200`): `{ "submitted": true }`
- **Frontend Consumers**: `src/services/http/httpServices.ts` (`httpExamLifecycle.*Candidate*`), `src/features/candidate/CandidateExamPage.tsx`, `src/features/student/examConsoleAdapter.ts`, `src/features/student/answerQueue.ts`.
