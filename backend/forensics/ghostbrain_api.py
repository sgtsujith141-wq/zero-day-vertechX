"""GhostBrain HTTP routes (M1-owned wiring of M3's ProductionGhostBrainService). D047.

Security model (enforced HERE, in addition to the service's own checks):
* Identity: Actor / CallerContext come only from the authenticated bearer role. Request bodies never carry
  identity, provenance or roles (extra fields are rejected).
* Evidence binding: analysis takes ONLY an ``evidence_id``. The leak submission is parsed from the exact bytes
  stored in the vault for THIS exam (vault verifies AES-GCM integrity; sha256 is re-checked), so the analysed
  submission cannot differ from the stored evidence, and evidence of another exam is "not found".
* Incident binding: the path incident must be the one opened for that leak (dedup ``leak:<leak_id>``).
* Pre-release: forensic inputs go through ForensicContext (release gate); an ``X-Forensic-Grant`` must have been
  issued for THIS incident.
* Redaction: hypotheses, assessments, timeline and full incident entries are investigator-only; admin sees
  incident metadata, entry counts, recommendations and human reviews.
* Fail closed: if the production service is unavailable the routes return 501/503; no synthetic provider.
* GhostResponse is not exposed: recommendations are advisory records; nothing is executed.
"""

from __future__ import annotations

import hashlib
from typing import Callable

from fastapi import Depends, FastAPI, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.forensics.vault import Actor, EvidenceInvalid
from backend.schemas.models import LeakSubmission

PREFIX = "/api/v1/exams/{exam_id}/incidents"
_REVIEW_DECISIONS = ("accepted", "rejected", "needs_more_evidence")  # = M1 IncidentStore rule
_ADMIN_VISIBLE = {"recommendation", "human_review"}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class IncidentIn(_Strict):
    dedup_key: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9:._-]+$")
    summary: str = Field(min_length=1, max_length=500)


class AnalyzeIn(_Strict):
    evidence_id: str = Field(min_length=1, max_length=64)


class ReviewIn(_Strict):
    decision: str = Field(pattern="^(" + "|".join(_REVIEW_DECISIONS) + ")$")
    idempotency_key: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9:._-]+$")
    comment: str = Field(default="", max_length=1000)


class EventIn(_Strict):
    """Security event body. Provenance/caller are NOT accepted from the client."""
    event_id: str = Field(min_length=1, max_length=64)
    category: str = Field(min_length=1, max_length=64)
    source_event_id: str = Field(min_length=1, max_length=64)
    observed_at: str
    incident_id: str | None = Field(default=None, max_length=64)
    actor_ref: str | None = Field(default=None, max_length=64)
    centre_id: str | None = Field(default=None, max_length=16)
    paper_id: str | None = Field(default=None, max_length=16)
    session_id: str | None = Field(default=None, max_length=64)
    device_ref: str | None = Field(default=None, max_length=64)
    payload: dict = Field(default_factory=dict)


class GhostBrainHTTPError(Exception):
    def __init__(self, status: int, code: str, detail: str):
        super().__init__(detail)
        self.status, self.code, self.detail = status, code, detail


def _fail(status: int, code: str, detail: str):
    raise GhostBrainHTTPError(status, code, detail)


def load_production_ghostbrain(context) -> tuple[object | None, str]:
    """Returns (service, status). Only M3's ProductionGhostBrainService bound to this context is accepted."""
    from backend.forensics.integration import IntegrationPending, load_ghostbrain
    try:
        svc = load_ghostbrain(context)
    except IntegrationPending as exc:
        return None, f"unavailable: {exc}"
    except Exception as exc:  # dependency failure -> fail closed
        return None, f"unavailable: {type(exc).__name__}"
    if svc is None:
        return None, "not_integrated"
    if type(svc).__name__ != "ProductionGhostBrainService":
        return None, f"unavailable: refusing non-production service {type(svc).__name__}"
    return svc, "available"


def register(app: FastAPI, role: Callable, fctx: Callable) -> None:
    from backend.forensics.response_auth import authenticated_caller

    @app.exception_handler(GhostBrainHTTPError)
    async def _gb_error(_: Request, exc: GhostBrainHTTPError):
        return JSONResponse(status_code=exc.status, content={"detail": exc.detail, "code": exc.code},
                            headers={"Cache-Control": "no-store"})

    def gb(request: Request):
        svc = getattr(request.app.state, "ghostbrain", None)
        status = getattr(request.app.state, "ghostbrain_status", "not_integrated")
        if svc is None:
            if status == "not_integrated":
                _fail(501, "ghostbrain_not_integrated", "GhostBrain (M3) is not installed in this build")
            _fail(503, "ghostbrain_unavailable", status)
        return svc

    def actor(r: str) -> Actor:
        return Actor(r, f"api-{r}")

    def guard(fn):
        """Map M3 service/gateway errors to HTTP without leaking internals."""
        try:
            return fn()
        except ValidationError as exc:
            _fail(422, "invalid_request", f"{exc.error_count()} validation error(s)")
        except Exception as exc:
            name = type(exc).__name__
            if name == "ProductionGhostBrainIntegrationError":
                _fail(503, "ghostbrain_unavailable", "production dependency unavailable")
            if name == "UnauthorizedSourceError":
                _fail(403, "event_source_not_authorized", "caller may not submit this event category")
            if name == "EventConflictError":
                _fail(409, "event_conflict", "event id reused with different content")
            if name in ("EventGatewayError", "QueueBackpressureError", "EventFloodError", "EvidenceIngestionError"):
                _fail(422 if name in ("EventGatewayError", "EvidenceIngestionError") else 429, "event_rejected", str(exc)[:200])
            raise

    @app.post(PREFIX)
    def create_incident(exam_id: str, body: IncidentIn, request: Request, r: str = Depends(role("investigator")),
                        svc=Depends(gb)) -> dict:
        return guard(lambda: svc.create_incident(exam_id, dedup_key=body.dedup_key, summary=body.summary,
                                                 actor=actor(r)))

    @app.get(PREFIX)
    def list_incidents(exam_id: str, r: str = Depends(role("investigator", "admin")), svc=Depends(gb)) -> dict:
        return {"exam_id": exam_id, "incidents": guard(lambda: svc.list_incidents(exam_id, actor=actor(r)))}

    @app.get(PREFIX + "/{incident_id}")
    def get_incident(exam_id: str, incident_id: str, r: str = Depends(role("investigator", "admin")),
                     svc=Depends(gb)) -> dict:
        inc = guard(lambda: svc.get_incident(exam_id, incident_id, actor=actor(r)))
        if r == "investigator":
            return inc
        counts: dict[str, int] = {}
        for e in inc.get("entries", []):
            counts[e["entry_type"]] = counts.get(e["entry_type"], 0) + 1
        return {**{k: v for k, v in inc.items() if k != "entries"}, "redacted": True, "entry_counts": counts,
                "entries": [e for e in inc.get("entries", []) if e["entry_type"] in _ADMIN_VISIBLE]}

    @app.post(PREFIX + "/{incident_id}/correlate")
    def correlate(exam_id: str, incident_id: str, body: AnalyzeIn, request: Request,
                  r: str = Depends(role("investigator")), svc=Depends(gb),
                  x_forensic_grant: str | None = Header(default=None, max_length=64)) -> dict:
        ctx = fctx(request)
        a = actor(r)
        inc = ctx.incidents.get(exam_id, incident_id, a)                     # 404 if not this exam's incident
        rec = ctx.vault.metadata(exam_id, body.evidence_id, a)              # 404 cross-exam / unknown
        if rec.kind != "original":
            raise EvidenceInvalid("analysis requires an ORIGINAL evidence item, not a derived artefact")
        if x_forensic_grant:
            ctx.verify_grant_incident(exam_id, x_forensic_grant, incident_id)
        raw = ctx.vault.retrieve(exam_id, body.evidence_id, a, purpose=f"ghostbrain_analysis:{incident_id}")
        if hashlib.sha256(raw).hexdigest() != rec.sha256:
            raise EvidenceInvalid("stored evidence bytes do not match their recorded hash")
        try:
            submission = LeakSubmission.model_validate_json(raw)            # exactly the stored bytes
        except ValidationError:
            raise EvidenceInvalid("evidence is not a valid LeakSubmission JSON document")
        if submission.exam_id != exam_id:
            raise EvidenceInvalid("leak submission belongs to a different exam")
        if inc["dedup_key"] != f"leak:{submission.leak_id}":
            _fail(409, "incident_leak_mismatch",
                  f"incident {incident_id} is not the incident for leak {submission.leak_id} "
                  f"(create it with dedup_key 'leak:{submission.leak_id}')")
        caller = authenticated_caller(r, a.actor_id)
        res = guard(lambda: svc.analyze_leak(submission, source_evidence_id=body.evidence_id, caller=caller,
                                             actor=a, grant_id=x_forensic_grant))
        if res.incident_id != incident_id:  # defence in depth: service must land in the bound incident
            _fail(409, "incident_leak_mismatch", "analysis was not bound to the requested incident")
        return {**res.to_dict(), "executed": False,
                "interpretation": "Evidence-based hypotheses, not findings of guilt. Recommendations are advisory "
                                  "and require separately authorised human action."}

    @app.post("/api/v1/exams/{exam_id}/security-events")
    def submit_event(exam_id: str, body: EventIn, r: str = Depends(role("investigator")), svc=Depends(gb)) -> dict:
        a = actor(r)
        raw = {**body.model_dump(exclude_none=True), "exam_id": exam_id, "source_component": a.actor_id}
        return guard(lambda: svc.submit_event(raw, caller=authenticated_caller(r, a.actor_id), actor=a))

    @app.get(PREFIX + "/{incident_id}/timeline")
    def timeline(exam_id: str, incident_id: str, r: str = Depends(role("investigator")), svc=Depends(gb)) -> dict:
        return {"incident_id": incident_id,
                "timeline": guard(lambda: svc.get_timeline(exam_id, incident_id, actor=actor(r)))}

    @app.get(PREFIX + "/{incident_id}/assessments")
    def assessments(exam_id: str, incident_id: str, r: str = Depends(role("investigator")), svc=Depends(gb)) -> dict:
        return {"incident_id": incident_id,
                "assessments": guard(lambda: svc.get_assessments(exam_id, incident_id, actor=actor(r)))}

    @app.get(PREFIX + "/{incident_id}/hypotheses")
    def hypotheses(exam_id: str, incident_id: str, r: str = Depends(role("investigator")), svc=Depends(gb)) -> dict:
        return {"incident_id": incident_id, "score_note": "heuristic ranking scores; not calibrated probabilities",
                "ranked_hypotheses": guard(lambda: svc.get_ranked_hypotheses(exam_id, incident_id, actor=actor(r)))}

    @app.get(PREFIX + "/{incident_id}/recommendations")
    def recommendations(exam_id: str, incident_id: str, r: str = Depends(role("investigator", "admin")),
                        svc=Depends(gb)) -> dict:
        return {"incident_id": incident_id, "executed": False,
                "recommendations": guard(lambda: svc.get_recommendations(exam_id, incident_id, actor=actor(r)))}

    @app.post(PREFIX + "/{incident_id}/reviews")
    def review(exam_id: str, incident_id: str, body: ReviewIn, r: str = Depends(role("investigator", "admin")),
               svc=Depends(gb)) -> dict:
        seq, created = guard(lambda: svc.record_human_review(exam_id, incident_id, decision=body.decision,
                                                            idempotency_key=body.idempotency_key,
                                                            reviewer=actor(r), comment=body.comment))
        return {"incident_id": incident_id, "sequence": seq, "created": created, "executed": False}


__all__ = ["register", "load_production_ghostbrain", "GhostBrainHTTPError"]
