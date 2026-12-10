# Question Setter API Contract (`/api/v1/exams/{exam_id}/setter/*`)

**Status**: Proposed (`awaiting M1 implementation` — frontend authoring pages are functional with mock store fixtures; live mode fails closed with HTTP `501`).

**Ownership**: Endpoint implementation owned by **Member 1 (M1)**; authoring UI owned by **Member 4 (M4)**.

## Ownership, Isolation & Lifecycle Rules
- Caller must authenticate with role `paper_setter` (`assignedSetterId: S01..S40`).
- **Strict isolation**: Setter endpoints MUST filter exclusively by caller's authenticated `setter_id`. Never return other setters' questions, bank aggregates outside caller topics, generated final papers, or centre assignments.
- **Authoritative quota**: Default target scale is `75` questions per setter (`40 × 75 = 3,000`), but the quota returned by `/setter/portfolio` is authoritative.
- **Draft lock rules**: Questions may be edited only while `status === "draft"` and portfolio is not finalized, and only while exam state is `DRAFT`.

---

## 1. Retrieve Setter Portfolio & Quota (`GET /api/v1/exams/{exam_id}/setter/portfolio`)
- **Query Params**: `topic_id?`, `status?` (`draft | submitted | approved | rejected`), `page=1`, `page_size=50`
- **Authorization**: Bearer `paper_setter` bound to `{exam_id}`
- **Response JSON Schema (`200 OK`)**:
```json
{
  "exam_id": "EX-DEMO2026",
  "setter_id": "S01",
  "exam_state": "DRAFT",
  "quota_required": 75,
  "submitted_count": 15,
  "approved_count": 12,
  "portfolio_finalized": false,
  "assigned_topics": [
    { "topic_id": "T01", "topic_name": "Algorithms & Complexity", "target_count": 8 },
    { "topic_id": "T05", "topic_name": "Computer Networks", "target_count": 8 }
  ],
  "pagination": { "page": 1, "page_size": 50, "total_items": 15 },
  "items": [
    {
      "question_id": "Q0001",
      "exam_id": "EX-DEMO2026",
      "topic_id": "T01",
      "setter_id": "S01",
      "stem": "In a balanced binary search tree storing n distinct keys...",
      "options": ["O(1)", "O(log n)", "O(k)", "O(n)"],
      "correct_option_index": 1,
      "difficulty_b": -1.08,
      "status": "submitted",
      "fingerprint_hash": "a9c2e1...77b1",
      "created_at": "2026-12-10T09:10:00Z",
      "updated_at": "2026-12-10T09:15:00Z"
    }
  ]
}
```
- **Errors**: `401`, `403` (not assigned setter or wrong exam), `404` (exam missing).
- **Frontend Consumer**: `src/features/ghostforge/PaperSetterPage.tsx` (`section: 'overview' | 'questions'`).

---

## 2. Create Draft Question (`POST /api/v1/exams/{exam_id}/setter/questions`)
- **Request Schema**:
```json
{
  "topic_id": "T01",
  "stem": "Minimum 15 characters synthetic technical stem.",
  "options": ["Option A", "Option B", "Option C", "Option D"],
  "correct_option_index": 0,
  "difficulty_b": 0.0
}
```
*(Proposal note requiring M1 review: confirm whether `difficulty_b` on setter input is stored as advisory `setter_difficulty_estimate` separate from GhostForge calibrated Rasch `difficulty_b`.)*
- **Response (`201 Created`)**: Created question item (`status: "draft"`).
- **Errors**: `403` (topic not assigned to caller), `409` (exam no longer `DRAFT` or portfolio finalized), `422` (incomplete stem/options or invalid range).
- **Frontend Consumer**: `PaperSetterPage.tsx` (`onSubmit` create path) → `ServiceRegistry.generation.createQuestion`.

---

## 3. Edit Permitted Draft (`PUT /api/v1/exams/{exam_id}/setter/questions/{question_id}`)
- **Request Schema**: Same fields as `Create Draft Question` (all updatable while `status === "draft"`).
- **Response (`200 OK`)**: Updated question object with new `updated_at` and `fingerprint_hash`.
- **Errors**: `403` (belongs to another setter), `404`, `409` (`question_locked`: status is `submitted`/`approved` or portfolio finalized).
- **Frontend Consumer**: `PaperSetterPage.tsx` (`loadDraftForEdit` + `onSubmit` edit path).

---

## 4. Submit Individual Question (`POST /api/v1/exams/{exam_id}/setter/questions/{question_id}:submit`)
- **Request Schema**: `{}`
- **Response (`200 OK`)**: `{ "question_id": "Q0045", "status": "submitted", "updated_at": "2026-12-10T10:02:00Z" }`
- **Errors**: `403`, `404`, `409` (already submitted/locked), `422` (validation failure: duplicate stem or missing options).
- **Frontend Consumer**: `PaperSetterPage.tsx` (`handleSendForReview`) → `ServiceRegistry.generation.submitQuestionForReview`.

---

## 5. Portfolio Validation & Submission Review (`GET /api/v1/exams/{exam_id}/setter/review`)
- **Response (`200 OK`)**:
```json
{
  "exam_id": "EX-DEMO2026",
  "setter_id": "S01",
  "quota_required": 75,
  "submitted_count": 75,
  "remaining_quota": 0,
  "topics_covered": 10,
  "duplicate_question_ids": [],
  "validation_warnings": [],
  "ready_to_finalize": true,
  "portfolio_finalized": false
}
```
- **Frontend Consumer**: `PaperSetterPage.tsx` (`section: 'review'`).

---

## 6. Finalize & Lock Setter Portfolio (`POST /api/v1/exams/{exam_id}/setter:finalize`)
- **Request Schema**: `{ "confirm": true }`
- **Response (`200 OK`)**: `{ "exam_id": "EX-DEMO2026", "setter_id": "S01", "portfolio_finalized": true, "finalized_at": "2026-12-10T11:00:00Z" }`
- **Errors**: `409` (already finalized or exam not in `DRAFT`), `422` (unmet quota or validation errors).
- **Frontend Consumer**: `PaperSetterPage.tsx` (`ConfirmationDialog` finalization).
