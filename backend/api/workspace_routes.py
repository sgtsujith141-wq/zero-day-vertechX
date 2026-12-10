"""Routes for the six-workspace frontend: institutional auth, exam listing, question setters, the central
candidate roster, trustee key enrolment and approval/time-lock status. Registered by backend.api.main."""


import re
import time
from datetime import datetime, timezone
from typing import Callable

from fastapi import Depends, FastAPI, Header, Request
from fastapi.responses import JSONResponse

from backend.core.accounts import AuthError, Principal
from backend.release.trustee import verify_approval
from backend.core.system import roster_action
from backend.security.primitives import CryptoError, key_id


OPERATOR_RE = re.compile(r"^[a-z0-9._-]{2,64}$")


def _bearer(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise AuthError(401, "unauthorized", "authentication required")
    return authorization[7:]


def register(app: FastAPI, *, role: Callable, principal: Callable, bound_exam: Callable, sysd: Callable,
             models: dict) -> None:
    LoginIn, ReauthIn = models["LoginIn"], models["ReauthIn"]
    SetterQuestionIn, FinalizeIn = models["SetterQuestionIn"], models["FinalizeIn"]
    CandidateIn, TrusteeKeyIn = models["CandidateIn"], models["TrusteeKeyIn"]
    no_store = {"Cache-Control": "no-store"}

    def acc(request: Request):
        return request.app.state.accounts

    # ------------------------------------------------------------------ authentication
    @app.post("/api/v1/auth/login")
    def login(body: LoginIn, request: Request) -> JSONResponse:
        if body.selected_role_hint == "super_admin":
            raise AuthError(403, "role_mismatch", "maintenance accounts are not provisioned in this deployment")
        p, token = acc(request).login(body.identifier, body.password, role_hint=body.selected_role_hint,
                                      centre_hint=body.centre_id_hint)
        return JSONResponse({"status": "authenticated", "challenge_id": None, **p.profile(),
                             "required_factors": ["password"],
                             "session": {"session_id": p.session_id, "access_token": token,
                                         "issued_at": acc(request).iso(time.time()),
                                         "expires_at": acc(request).iso(p.expires_at)}}, headers=no_store)

    @app.post("/api/v1/auth/otp/challenge")
    @app.post("/api/v1/auth/otp/verify")
    def otp_disabled() -> JSONResponse:
        return JSONResponse(status_code=501, content={
            "detail": "A second factor is not enabled in this deployment (no SMS/e-mail channel). Login is "
                      "password-only; see docs/DEPLOYMENT.md.", "code": "otp_not_enabled"})

    @app.get("/api/v1/auth/session")
    def session(request: Request, authorization: str | None = Header(default=None)) -> JSONResponse:
        p = acc(request).resolve(_bearer(authorization))
        if p is None:
            raise AuthError(401, "session_expired", "session missing, expired or revoked")
        return JSONResponse({"active": True, **p.profile(), "session_id": p.session_id,
                             "expires_at": acc(request).iso(p.expires_at)}, headers=no_store)

    @app.post("/api/v1/auth/refresh")
    def refresh(request: Request, authorization: str | None = Header(default=None)) -> JSONResponse:
        p, token = acc(request).refresh(_bearer(authorization))
        return JSONResponse({"session_id": p.session_id, "access_token": token,
                             "expires_at": acc(request).iso(p.expires_at)}, headers=no_store)

    @app.post("/api/v1/auth/logout")
    def logout(request: Request, authorization: str | None = Header(default=None)) -> dict:
        acc(request).logout(_bearer(authorization))
        return {"logged_out": True}

    @app.post("/api/v1/auth/reauthenticate")
    def reauthenticate(body: ReauthIn, request: Request,
                       p: Principal = Depends(principal("exam_authority", "trustee", "centre_admin",
                                                        "paper_setter", "security_ops"))) -> JSONResponse:
        token, until = acc(request).reauthenticate(p, body.password, body.action_scope)
        return JSONResponse({"reauthenticated": True, "reauth_token": token, "valid_until": acc(request).iso(until)},
                            headers=no_store)

    # ------------------------------------------------------------------ exams
    @app.get("/api/v1/exams")
    def list_exams(request: Request) -> dict:
        s = sysd(request)
        rows = s.conn.execute("SELECT exam_id FROM exams ORDER BY created_at DESC").fetchall()
        return {"exams": [s.exam_summary(r[0]) for r in rows]}

    # ------------------------------------------------------------------ question setter
    def setter_ctx(exam_id: str, p: Principal):
        bound_exam(p, exam_id)
        return p.setter_id

    setter = principal("paper_setter")

    @app.get("/api/v1/exams/{exam_id}/setter/portfolio")
    def portfolio(exam_id: str, request: Request, status: str | None = None, p: Principal = Depends(setter)) -> dict:
        return request.app.state.setters.portfolio(exam_id, setter_ctx(exam_id, p), status)

    @app.post("/api/v1/exams/{exam_id}/setter/questions", status_code=201)
    def create_question(exam_id: str, body: SetterQuestionIn, request: Request, p: Principal = Depends(setter)) -> dict:
        return request.app.state.setters.create(exam_id, setter_ctx(exam_id, p), body.model_dump())

    @app.get("/api/v1/exams/{exam_id}/setter/questions/{qid}")
    def get_question(exam_id: str, qid: str, request: Request, p: Principal = Depends(setter)) -> dict:
        return request.app.state.setters.get(exam_id, setter_ctx(exam_id, p), qid)

    @app.put("/api/v1/exams/{exam_id}/setter/questions/{qid}")
    def update_question(exam_id: str, qid: str, body: SetterQuestionIn, request: Request,
                        p: Principal = Depends(setter)) -> dict:
        return request.app.state.setters.update(exam_id, setter_ctx(exam_id, p), qid, body.model_dump())

    @app.post("/api/v1/exams/{exam_id}/setter/questions/{qid}:submit")
    def submit_question(exam_id: str, qid: str, request: Request, p: Principal = Depends(setter)) -> dict:
        return request.app.state.setters.submit(exam_id, setter_ctx(exam_id, p), qid)

    @app.get("/api/v1/exams/{exam_id}/setter/review")
    def setter_review(exam_id: str, request: Request, p: Principal = Depends(setter)) -> dict:
        return request.app.state.setters.review(exam_id, setter_ctx(exam_id, p))

    @app.post("/api/v1/exams/{exam_id}/setter:finalize")
    def setter_finalize(exam_id: str, body: FinalizeIn, request: Request, p: Principal = Depends(setter)) -> dict:
        if not body.confirm:
            raise AuthError(422, "confirmation_required", "confirm must be true")
        return request.app.state.setters.finalize(exam_id, setter_ctx(exam_id, p))

    # ------------------------------------------------------------------ candidate roster
    roster_roles = principal("centre_admin", "exam_authority")

    def roster_scope(exam_id: str, centre_id: str, p: Principal) -> None:
        bound_exam(p, exam_id)
        if p.role == "centre_admin" and p.centre_id != centre_id:
            raise AuthError(403, "cross_centre_forbidden", "superintendents may manage only their own centre")

    @app.get("/api/v1/exams/{exam_id}/centres/{centre_id}/candidates")
    def list_roster(exam_id: str, centre_id: str, request: Request, p: Principal = Depends(roster_roles)) -> dict:
        roster_scope(exam_id, centre_id, p)
        return request.app.state.roster.list(exam_id, centre_id)

    @app.post("/api/v1/exams/{exam_id}/centres/{centre_id}/candidates", status_code=201)
    def register_candidate(exam_id: str, centre_id: str, body: CandidateIn, request: Request,
                           p: Principal = Depends(roster_roles)) -> JSONResponse:
        roster_scope(exam_id, centre_id, p)
        out = request.app.state.roster.register(exam_id, centre_id, body.candidate_id, body.hall_id, body.terminal_id)
        return JSONResponse(out, status_code=201, headers=no_store)

    # D055: the superintendent signs in ONCE, on the centre server. The centre server proxies roster calls here
    # as centre-signed requests (D027 headers) whose action carries the operator name and the body digest.
    def centre_operator(request: Request, exam_id: str, centre_id: str, action: str, x_centre_id: str,
                        x_centre_nonce: str, x_centre_issued_at: str, x_centre_signature: str) -> None:
        if centre_id != x_centre_id:
            raise AuthError(403, "cross_centre_forbidden", "a centre may manage only its own roster")
        sysd(request).authenticate_centre(action, exam_id, x_centre_id, x_centre_nonce, x_centre_issued_at,
                                          x_centre_signature)

    def _op(x_centre_operator: str) -> str:
        if not OPERATOR_RE.match(x_centre_operator):
            raise AuthError(422, "invalid_operator", "X-Centre-Operator must be a centre-local username")
        return x_centre_operator

    @app.get("/api/v1/exams/{exam_id}/centres/{centre_id}/roster:centre")
    def list_roster_centre(exam_id: str, centre_id: str, request: Request, x_centre_id: str = Header(),
                           x_centre_nonce: str = Header(), x_centre_issued_at: str = Header(),
                           x_centre_signature: str = Header(), x_centre_operator: str = Header()) -> dict:
        op = _op(x_centre_operator)
        centre_operator(request, exam_id, centre_id, roster_action("list", op), x_centre_id, x_centre_nonce,
                        x_centre_issued_at, x_centre_signature)
        return request.app.state.roster.list(exam_id, centre_id)

    @app.post("/api/v1/exams/{exam_id}/centres/{centre_id}/roster:centre", status_code=201)
    def register_candidate_centre(exam_id: str, centre_id: str, body: CandidateIn, request: Request,
                                  x_centre_id: str = Header(), x_centre_nonce: str = Header(),
                                  x_centre_issued_at: str = Header(), x_centre_signature: str = Header(),
                                  x_centre_operator: str = Header()) -> JSONResponse:
        op = _op(x_centre_operator)
        centre_operator(request, exam_id, centre_id, roster_action("register", op, body.model_dump()),
                        x_centre_id, x_centre_nonce, x_centre_issued_at, x_centre_signature)
        out = request.app.state.roster.register(exam_id, centre_id, body.candidate_id, body.hall_id, body.terminal_id)
        return JSONResponse(out, status_code=201, headers=no_store)

    # ------------------------------------------------------------------ trustees
    @app.post("/api/v1/trustees/{trustee_id}/key")
    def enrol_trustee_key(trustee_id: int, body: TrusteeKeyIn, request: Request, _: str = Depends(role("admin"))) -> dict:
        who = getattr(request.state, "principal", None)
        return sysd(request).enrol_trustee_key(trustee_id, body.public_key_b64,
                                               who.username if who else "static-admin-token")

    @app.get("/api/v1/trustees")
    def trustees(request: Request) -> dict:
        s = sysd(request)
        enrolled = s.enrolled_trustee_keys()
        pubs = s.trustee_publics()
        return {"key_mode": s.trustee_key_mode, "trustees": [
            {"trustee_id": i, "key_id": key_id(pubs[i]) if i in pubs else None,
             "key_source": "trustee_device" if i in enrolled else ("central_store" if i in pubs else "not_enrolled")}
            for i in range(1, 6)]}

    @app.get("/api/v1/exams/{exam_id}/approvals/status")
    def approval_status(exam_id: str, request: Request) -> dict:
        """Per-trustee signature verification, quorum and time-lock status (public, no secrets)."""
        s = sysd(request)
        state = s.state(exam_id).value
        release_at = s._exam(exam_id)["release_at"]
        rel = datetime.strptime(release_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
        out = {"exam_id": exam_id, "state": state, "required": 3,
               "time_lock": {"release_at": release_at, "server_time": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                                                      time.gmtime()),
                             "seconds_remaining": max(0, int(rel - time.time())),
                             "enforced_by": "independent time service (key revealed only at or after release_at)"}}
        try:
            st = s.approval_statement(exam_id)
        except Exception:
            return {**out, "statement": None, "trustees": [], "valid_trustees": [], "quorum_reached": False,
                    "note": "no frozen assignment commitment yet; approvals open after distribution"}
        pubs = s.trustee_publics()
        by_id = {a.trustee_id: a for a in s.approvals(exam_id)}
        rows, valid = [], []
        for i in range(1, 6):
            a = by_id.get(i)
            row = {"trustee_id": i, "key_id": key_id(pubs[i]) if i in pubs else None, "decision": None,
                   "signed_at": None, "signature": "absent"}
            if a is not None:
                row.update(decision=a.decision.value, signed_at=a.signed_at)
                try:
                    if i not in pubs:
                        raise CryptoError("no enrolled key")
                    verify_approval(a, pubs[i], exam_id=exam_id, merkle_root=st["merkle_root_sha256"],
                                    release_at=st["release_at"], num_assignments=st["num_assignments"])
                    row["signature"] = "verified"
                    if a.decision.value == "approve":
                        valid.append(i)
                except CryptoError as exc:
                    row["signature"] = f"invalid: {exc}"
            rows.append(row)
        return {**out, "statement": st, "trustees": rows, "valid_trustees": valid, "quorum_reached": len(valid) >= 3,
                "key_mode": s.trustee_key_mode}
