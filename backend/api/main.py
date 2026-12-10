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

import json
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Callable

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from backend.core.compliance import evaluate
from backend.core.config import Settings, get_settings
from backend.core.database import connect, init_db
from backend.core.system import GhostPaperSystem, ServiceError
from backend.schemas.common import SCHEMA_VERSION
from backend.schemas.models import (
    CONTRACT_MODELS,
    AssignmentProof,
    AuditEvent,
    Centre,
    FairnessReport,
    Paper,
    Question,
    TrusteeApproval,
)
from backend.schemas.token_codec import encode_token
from backend.security.primitives import b64d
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
                pub_b64 = httpx.get(self.settings.time_service_url + "/v1/identity", timeout=3).json()[
                    "service_public_key_b64"]
            except Exception as exc:
                raise TimeServiceUnavailable(f"cannot pin time service: {type(exc).__name__}") from exc
            self._pin_file.parent.mkdir(parents=True, exist_ok=True)
            self._pin_file.write_text(json.dumps({"service_public_key_b64": pub_b64, "pinned": "trust-on-first-use"}))
        self._client = TimeServiceClient(b64d(pub_b64, expected_len=32), base_url=self.settings.time_service_url)
        return self._client

    def __getattr__(self, name):
        return getattr(self._get(), name)


def _load_tokens(data_dir: Path) -> dict[str, str]:
    path = data_dir / "central" / "api_tokens.json"
    if path.exists():
        return json.loads(path.read_text())
    path.parent.mkdir(parents=True, exist_ok=True)
    tokens = {r: secrets.token_urlsafe(24) for r in ROLES}
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(tokens, fh)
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


class IngestIn(BaseModel):
    bank: list[Question]
    papers: list[Paper]
    fairness_report: FairnessReport


class SelectionIn(BaseModel):
    label: str = Field(pattern=r"^[ABC]$")
    signature_b64: str


class SyncIn(BaseModel):
    events: list[AuditEvent] = Field(max_length=10_000)


class CheckpointIn(BaseModel):
    chain_id: str = Field(max_length=64)


# ------------------------------------------------------------------ app factory


def create_app(*, time_client=None, chain=None, settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        s = settings or get_settings()
        conn = connect(s.database_path)
        app.state.db_migration = init_db(conn)
        app.state.db = conn
        app.state.tokens = _load_tokens(s.data_dir)
        tc = time_client or PinnedTimeClient(s)
        app.state.system = GhostPaperSystem(conn, s.data_dir, tc, chain if chain is not None else _build_chain(s))
        app.state.settings = s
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

    def sysd(request: Request) -> GhostPaperSystem:
        return request.app.state.system

    def role(*allowed: str) -> Callable:
        def dep(request: Request, authorization: str | None = Header(default=None)) -> str:
            if not authorization or not authorization.startswith("Bearer "):
                raise HTTPException(401, "authentication required")
            tok = authorization[7:]
            for r in allowed:
                if secrets.compare_digest(tok, request.app.state.tokens[r]):
                    return r
            raise HTTPException(403, "role not permitted for this operation")
        return dep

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
    def readiness(exam_id: str, s: GhostPaperSystem = Depends(sysd)) -> dict:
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
    def submit_approval(exam_id: str, approval: TrusteeApproval, s: GhostPaperSystem = Depends(sysd)) -> dict:
        if approval.exam_id != exam_id:
            raise HTTPException(422, "approval exam_id does not match path")
        return s.submit_approval(approval)

    @app.get("/api/v1/exams/{exam_id}/dashboard")
    def dashboard(exam_id: str, s: GhostPaperSystem = Depends(sysd)) -> dict:
        return s.dashboard(exam_id)

    @app.get("/api/v1/exams/{exam_id}/compliance")
    def compliance(exam_id: str, s: GhostPaperSystem = Depends(sysd)) -> dict:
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
        return s.ingest(exam_id, body.bank, body.papers, body.fairness_report)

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
    def offline_token(exam_id: str, centre_id: str, qr: bool = False, _: str = Depends(role("operator", "admin")),
                      s: GhostPaperSystem = Depends(sysd)) -> dict:
        out = s.issue_offline_token(exam_id, centre_id)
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

    @app.get("/api/v1/exams/{exam_id}/forensics/papers")
    def forensic_papers(exam_id: str, _: str = Depends(role("investigator")), s: GhostPaperSystem = Depends(sysd)) -> dict:
        return s.forensic_view(exam_id)

    @app.get("/api/v1/exams/{exam_id}/forensics/bank")
    def forensic_bank(exam_id: str, _: str = Depends(role("investigator")), s: GhostPaperSystem = Depends(sysd)) -> dict:
        return {"exam_id": exam_id, "questions": [q.model_dump(mode="json") for q in s._bank(exam_id).values()]}

    @app.get("/api/v1/exams/{exam_id}/forensics/assignments")
    def forensic_assignments(exam_id: str, _: str = Depends(role("investigator")),
                             s: GhostPaperSystem = Depends(sysd)) -> list[dict]:
        return [a.model_dump(mode="json") for a in s._assignments(exam_id).values()]

    return app


app = create_app()
