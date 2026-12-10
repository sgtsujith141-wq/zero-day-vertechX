"""Central authority HTTP API (/api/v1). See docs/API_CONTRACTS.md.

Roles (enforced here, never only in the frontend):
  public       read-only, no CENTRAL-ONLY data
  admin        exam lifecycle         Authorization: Bearer <admin token>
  operator     offline token issuance Authorization: Bearer <operator token>
  investigator forensic views (M3)    Authorization: Bearer <investigator token>
  centre       Ed25519-signed headers X-Centre-Id / -Nonce / -Issued-At / -Signature
  trustee      approvals carry their own Ed25519 signature
Role tokens are generated into <data_dir>/central/api_tokens.json (0600) on first start.

Run:  uvicorn backend.api.main:app --port 8000
"""

from __future__ import annotations

import asyncio
import json
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Callable

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from backend.core.compliance import evaluate
from backend.core.config import Settings, get_settings
from backend.core.database import connect, init_db
from backend.core.system import GhostPaperSystem, ServiceError
from backend.core.lifecycle import ExamState
from backend.schemas.common import CANDIDATES_PER_CENTRE as NUM_CANDIDATES_PER_CENTRE
from backend.schemas.common import NUM_CANDIDATE_PAPERS
from backend.core.accounts import AccountService, AuthError, Principal
from backend.core.workspaces import RosterService, SetterService, WorkspaceError, apply_contributions
from backend.forensics.integration import (
    ForensicContext,
    GhostTraceAdapter,
    build_forensic_context,
    load_investigator,
)
from backend.forensics.pdf_intake import PdfLimits, extract_pdf_text
from backend.forensics.vault import Actor, EvidenceError, EvidenceTooLarge
from backend.schemas.common import SCHEMA_VERSION
from backend.schemas.models import (
    CONTRACT_MODELS,
    AssignmentProof,
    AuditEvent,
    Centre,
    FairnessReport,
    LeakSubmission,
    Paper,
    Question,
    TrusteeApproval,
)
from backend.schemas.token_codec import encode_token
from backend.security.primitives import b64d
from backend.security.secure_files import write_secret
from backend.forensics import ghostbrain_api
from backend.api import workspace_routes
from time_service.client import TimeServiceClient, TimeServiceUnavailable

API_VERSION = "0.4.0"
ROLES = ("admin", "operator", "investigator")


# ------------------------------------------------------------------ wiring helpers


class PinnedTimeClient:
    """Pins the time-service key on first contact (TOFU) or from config; fails closed if unreachable."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._client: TimeServiceClient | None = None
        self._pin_file = settings.data_dir / "central" / "time_service_pin.json"

    def _get(self) -> TimeServiceClient:
        if self._client is not None:
            return self._client
        pub_b64 = self.settings.time_service_public_b64
        if not pub_b64 and self._pin_file.exists():
            pub_b64 = json.loads(self._pin_file.read_text())["service_public_key_b64"]
        if not pub_b64:
            import httpx
            try:
                pub_b64 = httpx.get(self.settings.time_service_url + "/v1/identity", timeout=3,
                                    verify=self.settings.time_service_ca or True).json()["service_public_key_b64"]
            except Exception as exc:
                raise TimeServiceUnavailable(f"cannot pin time service: {type(exc).__name__}") from exc
            self._pin_file.parent.mkdir(parents=True, exist_ok=True)
            self._pin_file.write_text(json.dumps({"service_public_key_b64": pub_b64, "pinned": "trust-on-first-use"}))
        import httpx
        http = httpx.Client(base_url=self.settings.time_service_url, timeout=5.0,
                            verify=self.settings.time_service_ca or True)
        self._client = TimeServiceClient(b64d(pub_b64, expected_len=32), client=http)
        return self._client

    def __getattr__(self, name):
        return getattr(self._get(), name)


def _load_tokens(data_dir: Path) -> dict[str, str]:
    path = data_dir / "central" / "api_tokens.json"
    if path.exists():
        return json.loads(path.read_text())
    tokens = {r: secrets.token_urlsafe(24) for r in ROLES}
    write_secret(path, tokens, exclusive=True)
    return tokens


def _build_chain(settings: Settings):
    if not settings.chain_enabled:
        return None
    from backend.integrity.chain import GhostChain
    try:
        return GhostChain.from_deployment(settings.chain_deployment_file, settings.blockchain_rpc_url)
    except Exception:
        return None


# ------------------------------------------------------------------ request bodies


class ExamIn(BaseModel):
    exam_id: str = Field(pattern=r"^EX-[A-Z0-9]{2,12}$")
    release_at: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


class CandidateGroupIn(BaseModel):
    """GhostForge `reports/candidate_groups.json` entry shape."""
    group_id: str = Field(max_length=32)
    paper_ids: list[str]


class GenerateIn(BaseModel):
    seed: int = Field(default=2026, ge=0, le=2**31 - 1)
    # full: the official 1,500-paper / 500-centre scale. registered_centres: 3 papers per centre registered
    # right now (live small-scale demonstrations); the response states which scale was used.
    scale: str = Field(default="full", pattern=r"^(full|registered_centres)$")


class LoginIn(BaseModel):
    model_config = {"extra": "forbid"}
    identifier: str = Field(min_length=2, max_length=128)
    password: str = Field(min_length=1, max_length=256)
    selected_role_hint: str | None = Field(default=None, pattern=r"^(exam_authority|trustee|centre_admin|"
                                                                  r"paper_setter|security_ops|super_admin)$")
    centre_id_hint: str | None = Field(default=None, pattern=r"^C[0-9]{3,4}$")


class ReauthIn(BaseModel):
    password: str = Field(min_length=1, max_length=256)
    action_scope: str = Field(max_length=40)


class SetterQuestionIn(BaseModel):
    model_config = {"extra": "forbid"}
    topic_id: str = Field(pattern=r"^T\d{2}$")
    stem: str = Field(min_length=1, max_length=4000)
    options: list[str] = Field(min_length=4, max_length=4)
    correct_option_index: int = Field(ge=0, le=3)
    difficulty_b: float = Field(default=0.0)


class FinalizeIn(BaseModel):
    confirm: bool


class CandidateIn(BaseModel):
    model_config = {"extra": "forbid"}
    candidate_id: str = Field(min_length=4, max_length=41)
    hall_id: str | None = Field(default=None, max_length=32)
    terminal_id: str | None = Field(default=None, max_length=32)


class TrusteeKeyIn(BaseModel):
    model_config = {"extra": "forbid"}
    public_key_b64: str = Field(min_length=40, max_length=64)


class IngestIn(BaseModel):
    bank: list[Question]
    papers: list[Paper]
    fairness_report: FairnessReport
    candidate_groups: list[list[str]] | list[CandidateGroupIn] | None = Field(
        default=None, description="Optional (D036): triples of paper ids, each delivered to one centre. "
                                  "Plain lists or GhostForge {group_id, paper_ids} objects.")

    def group_lists(self) -> list[list[str]] | None:
        if self.candidate_groups is None:
            return None
        return [g.paper_ids if isinstance(g, CandidateGroupIn) else list(g) for g in self.candidate_groups]


class SelectionIn(BaseModel):
    label: str = Field(pattern=r"^[ABC]$")
    signature_b64: str


class SyncIn(BaseModel):
    events: list[AuditEvent] = Field(max_length=10_000)


class CheckpointIn(BaseModel):
    chain_id: str = Field(max_length=64)


class EarlyAccessIn(BaseModel):
    incident_id: str = Field(pattern=r"^INC-[0-9A-Za-z_-]{4,60}$")
    reason: str = Field(min_length=10, max_length=500)
    minutes: int = Field(ge=1, le=240)


# ------------------------------------------------------------------ app factory


def create_app(*, time_client=None, chain=None, settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        s = settings or get_settings()
        conn = connect(s.database_path)
        app.state.db_migration = init_db(conn)
        app.state.db = conn
        app.state.tokens = _load_tokens(s.data_dir) if s.static_role_tokens else {}
        tc = time_client or PinnedTimeClient(s)
        app.state.system = GhostPaperSystem(conn, s.data_dir, tc, chain if chain is not None else _build_chain(s),
                                            trustee_key_mode=s.trustee_key_mode)
        app.state.accounts = AccountService(conn)
        app.state.setters = SetterService(conn, app.state.system.state, min_submissions=s.setter_min_submissions)
        app.state.roster = RosterService(conn, app.state.system.state, app.state.system.centre)
        app.state.system.roster_provider = app.state.roster.bundle_roster
        app.state.settings = s
        app.state.forensics = build_forensic_context(app.state.system, max_upload_bytes=s.evidence_max_upload_bytes)
        app.state.investigator = load_investigator()
        app.state.ghostbrain, app.state.ghostbrain_status = ghostbrain_api.load_production_ghostbrain(
            app.state.forensics)
        try:
            yield
        finally:
            conn.close()

    app = FastAPI(title="Ghost Paper API", version=API_VERSION, lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=(settings or get_settings()).cors_origins,
                       allow_methods=["GET", "POST", "PUT"], allow_headers=["*"])

    @app.exception_handler(ServiceError)
    async def service_error(_: Request, exc: ServiceError):
        return JSONResponse(status_code=exc.status, content={"detail": str(exc), "code": exc.code})

    @app.exception_handler(AuthError)
    async def auth_error(_: Request, exc: AuthError):
        return JSONResponse(status_code=exc.status, content={"detail": exc.detail, "code": exc.code},
                            headers={"Cache-Control": "no-store"})

    @app.exception_handler(WorkspaceError)
    async def workspace_error(_: Request, exc: WorkspaceError):
        return JSONResponse(status_code=exc.status, content={"detail": exc.detail, "code": exc.code})

    @app.exception_handler(EvidenceError)
    async def evidence_error(_: Request, exc: EvidenceError):
        return JSONResponse(status_code=exc.status, content={"detail": str(exc), "code": exc.code},
                            headers={"Cache-Control": "no-store"})

    def sysd(request: Request) -> GhostPaperSystem:
        return request.app.state.system

    def role(*allowed: str) -> Callable:
        """Route guard. Accepts an institutional session (capabilities derived server-side from the account
        role, see backend/core/accounts.CAPABILITIES) or, unless disabled, a static role token."""
        def dep(request: Request, authorization: str | None = Header(default=None)) -> str:
            if not authorization or not authorization.startswith("Bearer "):
                raise HTTPException(401, "authentication required")
            tok = authorization[7:]
            if tok.startswith("gps_"):
                p = request.app.state.accounts.resolve(tok)
                if p is None:
                    raise HTTPException(401, "session missing, expired or revoked")
                request.state.principal = p
                path_exam = request.path_params.get("exam_id")
                if path_exam and p.exam_id and p.exam_id != path_exam:  # exam isolation (D051)
                    raise HTTPException(403, "account is bound to another examination")
                for r in allowed:
                    if r in p.capabilities:
                        return r
                raise HTTPException(403, "role not permitted for this operation")
            static = request.app.state.tokens
            for r in allowed:
                if r in static and secrets.compare_digest(tok, static[r]):
                    return r
            raise HTTPException(403, "role not permitted for this operation")
        return dep

    def staff_read(request: Request, authorization: str | None = Header(default=None)) -> None:
        """Operational dashboards: open in development/tests; in a live deployment (static role tokens
        disabled) any signed-in staff session, bound to this exam if the account is exam-bound (D051)."""
        if request.app.state.settings.static_role_tokens:
            return None
        tok = authorization[7:] if authorization and authorization.startswith("Bearer ") else ""
        p = request.app.state.accounts.resolve(tok) if tok else None
        if p is None:
            raise HTTPException(401, "authentication required")
        ex = request.path_params.get("exam_id")
        if ex and p.exam_id and p.exam_id != ex:
            raise HTTPException(403, "account is bound to another examination")
        return None

    def principal(*roles: str) -> Callable:
        """Institutional session of one of `roles` (trustee, centre_admin, paper_setter, ...)."""
        def dep(request: Request, authorization: str | None = Header(default=None)) -> Principal:
            if not authorization or not authorization.startswith("Bearer "):
                raise AuthError(401, "unauthorized", "authentication required")
            p = request.app.state.accounts.resolve(authorization[7:])
            if p is None:
                raise AuthError(401, "session_expired", "session missing, expired or revoked")
            if p.role not in roles:
                raise AuthError(403, "forbidden", "role not permitted for this operation")
            return p
        return dep

    def bound_exam(p: Principal, exam_id: str) -> None:
        if p.exam_id and p.exam_id != exam_id:
            raise AuthError(403, "wrong_exam", "account is bound to another examination")

    def centre_auth(action: str) -> Callable:
        def dep(exam_id: str, request: Request, x_centre_id: str = Header(), x_centre_nonce: str = Header(),
                x_centre_issued_at: str = Header(), x_centre_signature: str = Header()) -> str:
            centre_id = request.path_params.get("centre_id", x_centre_id)
            if centre_id != x_centre_id:
                raise HTTPException(403, "centre may only act for itself")
            sysd(request).authenticate_centre(action, exam_id, x_centre_id, x_centre_nonce, x_centre_issued_at,
                                              x_centre_signature)
            return x_centre_id
        return dep

    # -------------------------------------------------------------- public
    @app.get("/health")
    def health(request: Request) -> dict:
        db_ok = True
        try:
            request.app.state.db.execute("SELECT 1").fetchone()
        except Exception:  # pragma: no cover
            db_ok = False
        return {"status": "ok" if db_ok else "degraded", "api_version": API_VERSION, "schema_version": SCHEMA_VERSION,
                "database": "ok" if db_ok else "error", "db_migration": getattr(request.app.state, "db_migration", None)}

    @app.get("/api/v1/schemas")
    def list_schemas() -> dict:
        return {"schema_version": SCHEMA_VERSION, "schemas": sorted(CONTRACT_MODELS)}

    @app.get("/api/v1/schemas/{name}")
    def get_schema(name: str) -> dict:
        model = CONTRACT_MODELS.get(name)
        if model is None:
            raise HTTPException(status_code=404, detail=f"unknown schema {name!r}")
        return model.model_json_schema()

    @app.get("/api/v1/trust-anchors")
    def trust_anchors(s: GhostPaperSystem = Depends(sysd)) -> dict:
        return s.trust_anchors()

    @app.get("/api/v1/centres")
    def centres(s: GhostPaperSystem = Depends(sysd)) -> list[dict]:
        return [c.model_dump(mode="json") for c in s.centres()]

    @app.get("/api/v1/exams/{exam_id}")
    def exam(exam_id: str, s: GhostPaperSystem = Depends(sysd)) -> dict:
        return {**s.exam_summary(exam_id), "centre_status": s.centre_statuses(exam_id)}

    @app.get("/api/v1/exams/{exam_id}/readiness")
    def readiness(exam_id: str, s: GhostPaperSystem = Depends(sysd), _r: None = Depends(staff_read)) -> dict:
        return s.readiness(exam_id)

    @app.get("/api/v1/exams/{exam_id}/assignments/commitment")
    def commitment(exam_id: str, s: GhostPaperSystem = Depends(sysd)) -> dict:
        return s.assignment_commitment(exam_id).model_dump(mode="json")

    @app.post("/api/v1/exams/{exam_id}/assignments:verify-proof")
    def verify_proof(exam_id: str, proof: AssignmentProof, s: GhostPaperSystem = Depends(sysd)) -> dict:
        return s.verify_proof(exam_id, proof)

    @app.get("/api/v1/exams/{exam_id}/chain")
    def chain_status(exam_id: str, s: GhostPaperSystem = Depends(sysd)) -> dict:
        return s.chain_verification(exam_id)

    @app.get("/api/v1/exams/{exam_id}/approvals/statement")
    def approval_statement(exam_id: str, s: GhostPaperSystem = Depends(sysd)) -> dict:
        return s.approval_statement(exam_id)

    @app.get("/api/v1/exams/{exam_id}/approvals")
    def approvals(exam_id: str, s: GhostPaperSystem = Depends(sysd)) -> dict:
        valid = s._valid_approvers(exam_id)
        return {"approvals": [a.model_dump(mode="json") for a in s.approvals(exam_id)],
                "valid_trustees": sorted(valid), "quorum_reached": len(valid) >= 3, "required": 3}

    @app.post("/api/v1/exams/{exam_id}/approvals")
    def submit_approval(exam_id: str, approval: TrusteeApproval, request: Request,
                        authorization: str | None = Header(default=None),
                        s: GhostPaperSystem = Depends(sysd)) -> dict:
        if approval.exam_id != exam_id:
            raise HTTPException(422, "approval exam_id does not match path")
        # Identity binding (D051): with static tokens disabled (live deployments) the submitter must be the
        # signed-in trustee whose number is in the approval; the signature is still verified independently.
        if not request.app.state.settings.static_role_tokens or (authorization or "").startswith("Bearer gps_"):
            tok = (authorization or "")[7:] if (authorization or "").startswith("Bearer ") else ""
            p = request.app.state.accounts.resolve(tok) if tok else None
            if p is None:
                raise HTTPException(401, "trustee session required")
            if p.role != "trustee" or p.trustee_number != approval.trustee_id:
                raise HTTPException(403, "approval must be submitted by the trustee who signed it")
        return s.submit_approval(approval)

    @app.post("/api/v1/exams/{exam_id}/papers:generate")
    def generate(exam_id: str, request: Request, body: GenerateIn = GenerateIn(), _: str = Depends(role("admin")),
                 s: GhostPaperSystem = Depends(sysd)) -> dict:
        """Run M2 GhostForge (real factories) and ingest through the SAME gate as papers:ingest.
        No fixture fallback: if GhostForge is unavailable -> 501; if generation or the gate fails -> error."""
        try:
            import backend.paper_engine as gf
        except ImportError:
            return JSONResponse(status_code=501, content={"detail": "GhostForge (backend.paper_engine) not installed",
                                                          "code": "ghostforge_not_integrated"})
        s._require(exam_id, ExamState.DRAFT)
        t0 = time.perf_counter()
        bank = gf.build_bank(body.seed)
        bank, contrib = apply_contributions(bank, request.app.state.setters.contributions(exam_id))
        n_papers = NUM_CANDIDATE_PAPERS
        if body.scale == "registered_centres":
            n_centres = len(s.centres())
            if n_centres < 1:
                raise HTTPException(409, "register at least one centre before registered_centres generation")
            n_papers = NUM_CANDIDATES_PER_CENTRE * n_centres
        gen = gf.make_paper_generator()
        if hasattr(gen, "exam_id"):  # M2 factory takes no exam_id; the gate re-checks every paper's exam_id
            gen.exam_id = exam_id
        papers = gen.generate(bank, n_papers, body.seed)
        report = gf.make_fairness_verifier().verify(papers, bank, f"FR-{exam_id}-{body.seed}")
        groups = list(getattr(gen, "last_groups", None) or []) or None
        perf = {k: v for k, v in getattr(gen, "last_run", {}).items() if isinstance(v, (int, float))}
        perf.update(seed=body.seed, total_seconds=round(time.perf_counter() - t0, 3))
        stats = s.ingest(exam_id, bank, papers, report, candidate_groups=groups, generation=perf,
                         expected_papers=n_papers)
        return {**stats, "source": "GhostForge (M2) " + ",".join(stats["generator_versions"]),
                "candidate_groups_supplied": groups is not None, "performance": perf,
                "scale": {"mode": body.scale, "papers": n_papers, "centres": n_papers // NUM_CANDIDATES_PER_CENTRE,
                          "official_scale": n_papers == NUM_CANDIDATE_PAPERS},
                "question_sources": contrib}

    @app.get("/api/v1/exams/{exam_id}/analytics/papers")
    def paper_analytics(exam_id: str, s: GhostPaperSystem = Depends(sysd), _r: None = Depends(staff_read)) -> dict:
        """Aggregates only (no question text, answers, membership or setter-question mapping)."""
        return s.paper_analytics(exam_id)

    @app.get("/api/v1/exams/{exam_id}/dashboard")
    def dashboard(exam_id: str, s: GhostPaperSystem = Depends(sysd), _r: None = Depends(staff_read)) -> dict:
        return s.dashboard(exam_id)

    @app.get("/api/v1/exams/{exam_id}/compliance")
    def compliance(exam_id: str, s: GhostPaperSystem = Depends(sysd), _r: None = Depends(staff_read)) -> dict:
        s._exam(exam_id)
        return evaluate(s, exam_id).model_dump(mode="json")

    # -------------------------------------------------------------- admin
    @app.post("/api/v1/exams")
    def create_exam(body: ExamIn, _: str = Depends(role("admin")), s: GhostPaperSystem = Depends(sysd)) -> dict:
        return s.create_exam(body.exam_id, body.release_at)

    @app.post("/api/v1/centres")
    def register_centre(centre: Centre, _: str = Depends(role("admin")), s: GhostPaperSystem = Depends(sysd)) -> dict:
        return s.register_centre(centre).model_dump(mode="json")

    @app.post("/api/v1/exams/{exam_id}/papers:ingest")
    def ingest(exam_id: str, body: IngestIn, _: str = Depends(role("admin")),
               s: GhostPaperSystem = Depends(sysd)) -> dict:
        return s.ingest(exam_id, body.bank, body.papers, body.fairness_report,
                        candidate_groups=body.group_lists())

    @app.post("/api/v1/exams/{exam_id}/papers:synthetic")
    def synthetic(exam_id: str, request: Request, _: str = Depends(role("admin")),
                  s: GhostPaperSystem = Depends(sysd)) -> dict:
        if not request.app.state.settings.allow_synthetic:
            raise HTTPException(403, "synthetic fixtures disabled")
        from backend.integrity.audit import utc_now
        from backend.integrity.paper_gate import synthetic_fairness_report
        from backend.integrity.synthetic import synthetic_bank, synthetic_papers
        bank = synthetic_bank()
        n = 3 * len(s.centres())
        papers = synthetic_papers(bank, exam_id, count=n)
        report = synthetic_fairness_report(papers, bank, exam_id, utc_now()[:19] + "Z")
        s.conn.execute("UPDATE exams SET synthetic=1 WHERE exam_id=?", (exam_id,))
        s.conn.commit()
        return {"data_source": "SYNTHETIC-FIXTURE", **s.ingest(exam_id, bank, papers, report, expected_papers=n)}

    @app.post("/api/v1/exams/{exam_id}/allocation")
    def allocate(exam_id: str, _: str = Depends(role("admin")), s: GhostPaperSystem = Depends(sysd)) -> dict:
        return s.allocate(exam_id)

    @app.post("/api/v1/exams/{exam_id}/selection:finalize")
    def finalize(exam_id: str, _: str = Depends(role("admin")), s: GhostPaperSystem = Depends(sysd)) -> dict:
        return s.finalize_selection(exam_id)

    @app.post("/api/v1/exams/{exam_id}/assignments:freeze")
    def freeze(exam_id: str, _: str = Depends(role("admin")), s: GhostPaperSystem = Depends(sysd)) -> dict:
        return s.freeze(exam_id).model_dump(mode="json")

    @app.get("/api/v1/exams/{exam_id}/assignments:verify")
    def verify_assignments(exam_id: str, _: str = Depends(role("admin", "investigator")),
                           s: GhostPaperSystem = Depends(sysd)) -> dict:
        return s.verify_assignments(exam_id)

    @app.post("/api/v1/exams/{exam_id}/distribute")
    def distribute(exam_id: str, _: str = Depends(role("admin")), s: GhostPaperSystem = Depends(sysd)) -> dict:
        return s.distribute(exam_id)

    @app.post("/api/v1/exams/{exam_id}/chain:anchor")
    def anchor(exam_id: str, _: str = Depends(role("admin")), s: GhostPaperSystem = Depends(sysd)) -> dict:
        return s.anchor_root(exam_id)

    @app.post("/api/v1/exams/{exam_id}/audit:checkpoint")
    def checkpoint(exam_id: str, body: CheckpointIn, _: str = Depends(role("admin")),
                   s: GhostPaperSystem = Depends(sysd)) -> dict:
        return s.anchor_checkpoint(exam_id, body.chain_id)

    @app.post("/api/v1/exams/{exam_id}/close")
    def close(exam_id: str, _: str = Depends(role("admin")), s: GhostPaperSystem = Depends(sysd)) -> dict:
        s.close(exam_id)
        return s.exam_summary(exam_id)

    # -------------------------------------------------------------- operator
    @app.post("/api/v1/exams/{exam_id}/release/{centre_id}/offline-token")
    def offline_token(exam_id: str, centre_id: str, qr: bool = False,
                      reason: str | None = Query(default=None, max_length=200),
                      _: str = Depends(role("operator", "admin")), s: GhostPaperSystem = Depends(sysd)) -> dict:
        out = s.issue_offline_token(exam_id, centre_id, emergency_reason=reason)
        if qr:
            from offline_client.sms import token_qr_svg
            out["qr_svg"] = token_qr_svg(out["token_b64"])
        return out

    # -------------------------------------------------------------- centre (signed)
    @app.get("/api/v1/exams/{exam_id}/selection/{centre_id}")
    def selection_view(exam_id: str, centre_id: str, _: str = Depends(centre_auth("selection_view")),
                       s: GhostPaperSystem = Depends(sysd)) -> dict:
        return s.selection_options(exam_id, centre_id)

    @app.post("/api/v1/exams/{exam_id}/selection/{centre_id}")
    def selection_submit(exam_id: str, centre_id: str, body: SelectionIn, s: GhostPaperSystem = Depends(sysd)) -> dict:
        return s.submit_selection(exam_id, centre_id, body.label, body.signature_b64)  # body signature = auth

    @app.get("/api/v1/exams/{exam_id}/packages/{centre_id}")
    def package_bundle(exam_id: str, centre_id: str, _: str = Depends(centre_auth("package")),
                       s: GhostPaperSystem = Depends(sysd)) -> dict:
        return s.bundle(exam_id, centre_id)

    @app.get("/api/v1/exams/{exam_id}/assignments/{centre_id}/proof")
    def proof(exam_id: str, centre_id: str, _: str = Depends(centre_auth("proof")),
              s: GhostPaperSystem = Depends(sysd)) -> dict:
        return s.proof(exam_id, centre_id).model_dump(mode="json")

    @app.post("/api/v1/exams/{exam_id}/release/{centre_id}")
    def release(exam_id: str, centre_id: str, _: str = Depends(centre_auth("release")),
                s: GhostPaperSystem = Depends(sysd)) -> dict:
        token = s.release_online(exam_id, centre_id)
        return {"token": token.model_dump(mode="json"), "raw_bytes": len(encode_token(token))}

    @app.post("/api/v1/exams/{exam_id}/audit/sync")
    def audit_sync(exam_id: str, body: SyncIn, request: Request, centre: str = Depends(centre_auth("audit_sync")),
                   s: GhostPaperSystem = Depends(sysd)) -> dict:
        if any(e.actor_id != centre or e.exam_id != exam_id for e in body.events):
            raise HTTPException(403, "a centre may only sync its own chain for this exam")
        return s.sync_audit(body.events)

    # -------------------------------------------------------------- investigator (M3) / admin
    @app.get("/api/v1/exams/{exam_id}/audit")
    def audit(exam_id: str, chain_id: str | None = None, _: str = Depends(role("admin", "investigator")),
              s: GhostPaperSystem = Depends(sysd)) -> dict:
        chains = [chain_id] if chain_id else s.audit.chains()
        return {"events": [e.model_dump(mode="json") for e in s.audit.events(chain_id, exam_id)],
                "verification": {c: s.audit.verify(c).__dict__ for c in chains},
                "checkpoints": s.audit.checkpoints(chain_id)}

    @app.get("/api/v1/exams/{exam_id}/releases")
    def releases(exam_id: str, _: str = Depends(role("admin", "investigator")),
                 s: GhostPaperSystem = Depends(sysd)) -> list[dict]:
        return s.releases(exam_id)

    # -------------------------------------------------------------- forensic access (M1 for M3)
    def fctx(request: Request) -> ForensicContext:
        return request.app.state.forensics

    def gated(request: Request, exam_id: str, role_name: str, grant: str | None) -> str:
        """Question content / paper membership: post-release, or an admin-granted early-access grant."""
        return fctx(request).check_access(exam_id, Actor(role_name, role_name), grant)

    @app.get("/api/v1/exams/{exam_id}/forensics/papers")
    def forensic_papers(exam_id: str, request: Request, r: str = Depends(role("investigator")),
                        x_forensic_grant: str | None = Header(default=None),
                        s: GhostPaperSystem = Depends(sysd)) -> dict:
        basis = gated(request, exam_id, r, x_forensic_grant)
        view = s.forensic_view(exam_id)
        ev = {e.paper_id: e for e in fctx(request).reader.release_evidence(exam_id).records}
        for p in view["papers"]:
            e = ev.get(p["paper_id"]) if p["status"] != "unselected" else None
            p["token_issued"] = bool(e and e.token_issued)
            p["decryption_confirmation"] = e.confirmation_status.value if e else None
        view["status_note"] = ("'released' means a release token was issued (legacy field); see "
                               "decryption_confirmation for centre-signed decryption evidence")
        view["access_basis"] = basis
        return view

    @app.get("/api/v1/exams/{exam_id}/forensics/bank")
    def forensic_bank(exam_id: str, request: Request, r: str = Depends(role("investigator")),
                      x_forensic_grant: str | None = Header(default=None), s: GhostPaperSystem = Depends(sysd)) -> dict:
        basis = gated(request, exam_id, r, x_forensic_grant)
        return {"exam_id": exam_id, "access_basis": basis,
                "questions": [q.model_dump(mode="json") for q in s._bank(exam_id).values()]}

    @app.get("/api/v1/exams/{exam_id}/forensics/assignments")
    def forensic_assignments(exam_id: str, request: Request, r: str = Depends(role("investigator")),
                             x_forensic_grant: str | None = Header(default=None),
                             s: GhostPaperSystem = Depends(sysd)) -> list[dict]:
        gated(request, exam_id, r, x_forensic_grant)
        return [a.model_dump(mode="json") for a in s._assignments(exam_id).values()]

    @app.post("/api/v1/exams/{exam_id}/forensics/early-access")
    def early_access(exam_id: str, body: EarlyAccessIn, request: Request, r: str = Depends(role("admin"))) -> dict:
        return fctx(request).grant_early_access(exam_id, incident_id=body.incident_id, reason=body.reason,
                                                minutes=body.minutes, actor=Actor(r, r),
                                                max_minutes=request.app.state.settings.early_access_max_minutes)

    @app.get("/api/v1/exams/{exam_id}/forensics/release-evidence")
    def release_evidence(exam_id: str, request: Request, _: str = Depends(role("admin", "investigator")),
                         s: GhostPaperSystem = Depends(sysd)) -> dict:
        s.state(exam_id)
        return fctx(request).release_evidence(exam_id).model_dump(mode="json")

    @app.get("/api/v1/exams/{exam_id}/forensics/audit-snapshot")
    def audit_snapshot(exam_id: str, request: Request, actions: str | None = None,
                       _: str = Depends(role("admin", "investigator")), s: GhostPaperSystem = Depends(sysd)) -> dict:
        s.state(exam_id)
        acts = {a for a in actions.split(",") if a} if actions else None
        return fctx(request).audit_snapshot(exam_id, actions=acts).model_dump(mode="json")

    @app.get("/api/v1/exams/{exam_id}/forensics/checkpoints")
    def forensic_checkpoints(exam_id: str, request: Request, _: str = Depends(role("admin", "investigator")),
                             s: GhostPaperSystem = Depends(sysd)) -> dict:
        s.state(exam_id)
        return {"exam_id": exam_id,
                "chains": [c.model_dump(mode="json") for c in fctx(request).checkpoint_verification(exam_id)]}

    # -------------------------------------------------------------- GhostEvidence vault
    async def _read_capped(request: Request, limit: int) -> bytes:
        cl = request.headers.get("content-length")
        if cl is not None and (not cl.isdigit() or int(cl) > limit):
            raise EvidenceTooLarge(f"evidence exceeds {limit} bytes")
        buf = bytearray()
        async for chunk in request.stream():
            buf.extend(chunk)
            if len(buf) > limit:
                raise EvidenceTooLarge(f"evidence exceeds {limit} bytes")
        return bytes(buf)

    @app.post("/api/v1/exams/{exam_id}/evidence")
    async def evidence_upload(exam_id: str, request: Request, incident_id: str | None = None,
                              r: str = Depends(role("investigator")),
                              x_original_name: str | None = Header(default=None),
                              x_declared_media_type: str | None = Header(default=None, max_length=100)) -> dict:
        settings_ = request.app.state.settings
        sysd(request).state(exam_id)
        data = await _read_capped(request, settings_.evidence_max_upload_bytes)
        actor = Actor(r, r)
        ctx = fctx(request)
        rec = await asyncio.to_thread(ctx.vault.store, exam_id, data, actor, declared_media_type=x_declared_media_type,
                                      original_name=x_original_name, incident_id=incident_id)
        out = {"evidence": rec.as_dict(), "extraction": None}
        if rec.media_type == "application/pdf":
            res = await asyncio.to_thread(extract_pdf_text, data, PdfLimits.from_settings(settings_))
            out["extraction"] = res.summary()
            if res.status == "ok":
                derived = await asyncio.to_thread(ctx.vault.store, exam_id, res.text.encode("utf-8"), actor,
                                                  kind="derived:text", parent_evidence_id=rec.evidence_id,
                                                  incident_id=incident_id)
                out["extraction"]["text_evidence_id"] = derived.evidence_id
        del data
        return out

    @app.get("/api/v1/exams/{exam_id}/evidence")
    def evidence_list(exam_id: str, request: Request, r: str = Depends(role("investigator", "admin"))) -> dict:
        return {"exam_id": exam_id, "items": [x.as_dict() for x in fctx(request).vault.list(exam_id, Actor(r, r))]}

    @app.get("/api/v1/exams/{exam_id}/evidence/{evidence_id}")
    def evidence_meta(exam_id: str, evidence_id: str, request: Request,
                      r: str = Depends(role("investigator", "admin"))) -> dict:
        return fctx(request).vault.metadata(exam_id, evidence_id, Actor(r, r)).as_dict()

    @app.get("/api/v1/exams/{exam_id}/evidence/{evidence_id}/content")
    def evidence_content(exam_id: str, evidence_id: str, purpose: str, request: Request,
                         r: str = Depends(role("investigator"))) -> Response:
        v = fctx(request).vault
        meta = v.metadata(exam_id, evidence_id, Actor(r, r), _log=False)
        data = v.retrieve(exam_id, evidence_id, Actor(r, r), purpose=purpose)
        return Response(content=data, media_type="application/octet-stream", headers={
            "Cache-Control": "no-store", "Content-Disposition": f'attachment; filename="{evidence_id}.bin"',
            "X-Content-Type-Options": "nosniff", "X-Evidence-SHA256": meta.sha256,
            "X-Evidence-Media-Type": meta.media_type})

    @app.post("/api/v1/exams/{exam_id}/evidence/{evidence_id}:verify")
    def evidence_verify(exam_id: str, evidence_id: str, request: Request,
                        r: str = Depends(role("investigator", "admin"))) -> dict:
        return fctx(request).vault.verify(exam_id, evidence_id, Actor(r, r))

    @app.get("/api/v1/exams/{exam_id}/evidence/{evidence_id}/custody")
    def evidence_custody(exam_id: str, evidence_id: str, request: Request,
                         r: str = Depends(role("investigator", "admin"))) -> dict:
        return {"evidence_id": evidence_id, "custody": fctx(request).vault.custody(exam_id, evidence_id, Actor(r, r))}

    # -------------------------------------------------------------- GhostTrace (M3) — wired when present
    @app.post("/api/v1/exams/{exam_id}/leaks")
    def leaks(exam_id: str, leak: LeakSubmission, request: Request, r: str = Depends(role("investigator")),
              x_forensic_grant: str | None = Header(default=None), s: GhostPaperSystem = Depends(sysd)) -> dict:
        s.state(exam_id)
        inv = request.app.state.investigator
        if inv is None:
            return JSONResponse(status_code=501, content={
                "detail": "GhostTrace is not integrated in this build (backend.leak_intelligence.make_investigator "
                          "not found)", "code": "ghosttrace_not_integrated"})
        return GhostTraceAdapter(inv, fctx(request)).investigate(exam_id, leak, Actor(r, r), grant_id=x_forensic_grant)

    # -------------------------------------------------------------- six-workspace routes (final integration)
    workspace_routes.register(app, role=role, principal=principal, bound_exam=bound_exam, sysd=sysd,
                              models={"LoginIn": LoginIn, "ReauthIn": ReauthIn, "SetterQuestionIn": SetterQuestionIn,
                                      "FinalizeIn": FinalizeIn, "CandidateIn": CandidateIn,
                                      "TrusteeKeyIn": TrusteeKeyIn})

    # -------------------------------------------------------------- GhostBrain (M3 service, M1 routes; D047)
    ghostbrain_api.register(app, role, fctx)

    dist = (settings or get_settings()).frontend_dist
    if dist:  # registered last: never shadows an API route
        from backend.api.spa import mount_spa
        mount_spa(app, dist, api_prefixes=("/api/",), runtime_config={
            "central_api_url": "", "local_api_url": None, "host_role": "central", "centre_id": None})

    return app


app = create_app()
