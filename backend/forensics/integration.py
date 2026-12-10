"""M1 → M3 integration layer (dependency injection; no M3 algorithms live here).

    from backend.forensics.integration import build_forensic_context, load_investigator, GhostTraceAdapter
    ctx = build_forensic_context(system)          # done once by backend/api/main.py
    inv = load_investigator()                     # backend.leak_intelligence.make_investigator() or None
    result = GhostTraceAdapter(inv, ctx).investigate("EX-...", leak, Actor("investigator", "api"))

GhostTrace keeps the shared ForensicInvestigator.investigate(leak, bank, papers, assignments)
signature (contract v1.1.0). An investigator MAY additionally implement the OPTIONAL, proposed
``investigate_with_evidence(leak, inputs: ForensicInputs) -> LeakReport``; the adapter detects
and prefers it. Nothing about GhostBrain's method signatures is assumed here: ``load_ghostbrain``
only constructs it and hands it the ForensicContext.

Python in-process isolation is not a security boundary: M3 code running in the same process
could reach private attributes. The guarantees here are API-level (read-only DB handle, bound
roles, audited access); a hostile module would need process isolation (Phase 5 option).
"""

from __future__ import annotations

import importlib
import inspect
import json
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from backend.core.lifecycle import ExamState, at_least
from backend.forensics.incidents import IncidentStore
from backend.forensics.models import AuditSnapshot, ChainVerification, ReleaseEvidenceReport
from backend.forensics.reader import ForensicReader
from backend.forensics.vault import (
    INCIDENT_ID_RE,
    Actor,
    EvidenceForbidden,
    EvidenceInvalid,
    EvidenceRecord,
    EvidenceVault,
)
from backend.integrity.audit import utc_now
from backend.schemas.models import AuditAction, CentreAssignment, LeakReport, LeakSubmission, Paper, Question

EARLY_ACCESS_SCOPES = frozenset({"forensic_inputs"})
GHOSTBRAIN = Actor("ghostbrain", "ghostbrain-service")


class ForensicAccessDenied(EvidenceForbidden):
    code = "pre_release_restricted"


class IntegrationPending(Exception):
    """The M3 implementation is not present in this checkout."""


@dataclass(frozen=True)
class ForensicInputs:
    """Everything an investigator may read for ONE exam. Central-only — never expose publicly."""
    exam_id: str
    exam_state: str
    access_basis: str                                  # "post_release" | "early_access:<grant_id>"
    bank: tuple[Question, ...]
    papers: tuple[Paper, ...]
    assignments: tuple[CentreAssignment, ...]
    paper_membership: dict[str, tuple[str, ...]]       # paper_id -> ordered question ids
    paper_fingerprints: dict[str, str]                 # paper_id -> paper_sha256
    setter_portfolios: dict[str, tuple[str, ...]]      # setter_id -> question ids
    release_evidence: ReleaseEvidenceReport
    audit: AuditSnapshot
    taken_at: str = field(default_factory=utc_now)
    # Signed-assignment verification (M1, D044): authority Ed25519 signature over the frozen Merkle root,
    # recomputed root from stored records, and per-centre inclusion proofs against the SIGNED root.
    # None before the exam is frozen. Advisory evidence of what was assigned, not of disclosure.
    assignment_verification: dict | None = None


class EvidencePort:
    """GhostBrain's view of the vault: store derived artefacts, read metadata, link to incidents.
    No access to original bytes (investigator-only) and no key material."""

    def __init__(self, vault: EvidenceVault, actor: Actor = GHOSTBRAIN):
        self.__vault = vault
        self.__actor = actor

    def store_derived(self, exam_id: str, parent_evidence_id: str, data: bytes, *, kind: str = "derived:artifact",
                      incident_id: str | None = None) -> EvidenceRecord:
        if kind == "original":
            raise EvidenceInvalid("GhostBrain may only store derived artefacts")
        return self.__vault.store(exam_id, data, self.__actor, kind=kind, parent_evidence_id=parent_evidence_id,
                                  incident_id=incident_id)

    def metadata(self, exam_id: str, evidence_id: str) -> EvidenceRecord:
        return self.__vault.metadata(exam_id, evidence_id, self.__actor)

    def list(self, exam_id: str) -> list[EvidenceRecord]:
        return self.__vault.list(exam_id, self.__actor)

    def verify(self, exam_id: str, evidence_id: str) -> dict:
        return self.__vault.verify(exam_id, evidence_id, self.__actor)

    def link_incident(self, exam_id: str, evidence_id: str, incident_id: str) -> None:
        self.__vault.link_incident(exam_id, evidence_id, incident_id, self.__actor)


class ForensicContext:
    """Dependency-injection container handed to GhostTrace/GhostBrain. Read-only except for the
    evidence vault (derived artefacts) and the append-only incident store."""

    def __init__(self, system, reader: ForensicReader, vault: EvidenceVault, incidents: IncidentStore):
        self.__system = system  # private: M3 must not call mutating system methods
        self.reader = reader
        self.vault = vault
        self.incidents = incidents
        self.evidence = EvidencePort(vault)

    # ---------------------------------------------------------------- read-only views
    def exam_state(self, exam_id: str) -> str:
        return self.__system.state(exam_id).value

    def release_evidence(self, exam_id: str) -> ReleaseEvidenceReport:
        return self.reader.release_evidence(exam_id)

    def audit_snapshot(self, exam_id: str, *, actions: set[str] | None = None) -> AuditSnapshot:
        return self.reader.audit_snapshot(exam_id, actions=actions)

    def checkpoint_verification(self, exam_id: str) -> list[ChainVerification]:
        return self.reader.checkpoint_verification(exam_id)

    # ---------------------------------------------------------------- audit helper (M1 internal)
    def _audit(self, exam_id: str, details: dict):
        return self.__system.log.append(exam_id, AuditAction.FORENSIC_EVIDENCE, details=details)

    # ---------------------------------------------------------------- pre-release access control
    def grant_early_access(self, exam_id: str, *, incident_id: str, reason: str, minutes: int, actor: Actor,
                           max_minutes: int = 240, scopes: frozenset = EARLY_ACCESS_SCOPES) -> dict:
        """Admin-only, scoped, expiring, audited pre-release access for a specific incident."""
        if actor.role != "admin":
            raise EvidenceForbidden("only an admin may grant pre-release forensic access")
        self.__system.state(exam_id)  # raises NotFound
        if not INCIDENT_ID_RE.match(incident_id or ""):
            raise EvidenceInvalid("invalid incident id")
        if not scopes or not set(scopes) <= EARLY_ACCESS_SCOPES:
            raise EvidenceInvalid("unknown scope")
        if not (1 <= minutes <= max_minutes):
            raise EvidenceInvalid(f"minutes must be within 1..{max_minutes}")
        if len((reason or "").strip()) < 10:
            raise EvidenceInvalid("a reason (>= 10 chars) is required")
        gid = "GRT-" + secrets.token_hex(12)
        now = datetime.now(timezone.utc)
        exp = (now + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")
        conn = self.__system.conn
        conn.execute("INSERT INTO forensic_early_access VALUES (?,?,?,?,?,?,?,?)",
                     (gid, exam_id, incident_id, ",".join(sorted(scopes)), reason.strip()[:500], str(actor),
                      now.strftime("%Y-%m-%dT%H:%M:%SZ"), exp))
        conn.commit()
        self._audit(exam_id, {"access_op": "early_access_granted", "grant_id": gid, "incident_id": incident_id,
                              "expires_at": exp, "actor_role": actor.role})
        return {"grant_id": gid, "exam_id": exam_id, "incident_id": incident_id, "scopes": sorted(scopes),
                "expires_at": exp}

    def _access_basis(self, exam_id: str, actor: Actor, grant_id: str | None, scope: str) -> str:
        if actor.role != "investigator":
            raise EvidenceForbidden("forensic inputs are investigator-only")
        state = self.__system.state(exam_id)
        if at_least(state, ExamState.RELEASED):
            return "post_release"
        if grant_id:
            r = self.__system.conn.execute("SELECT * FROM forensic_early_access WHERE grant_id=? AND exam_id=?",
                                           (grant_id, exam_id)).fetchone()
            now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            if r and scope in r["scopes"].split(",") and r["expires_at"] > now:
                self._audit(exam_id, {"access_op": "early_access_used", "grant_id": grant_id, "scope": scope,
                                      "actor_role": actor.role})
                return f"early_access:{grant_id}"
        self._audit(exam_id, {"access_op": "pre_release_access_denied", "scope": scope, "actor_role": actor.role})
        raise ForensicAccessDenied("question content is restricted before release; an admin-granted, "
                                   "incident-scoped early-access grant is required")

    def verify_grant_incident(self, exam_id: str, grant_id: str, incident_id: str) -> None:
        """An early-access grant is usable only for the incident it was issued for (same exam)."""
        r = self.__system.conn.execute("SELECT incident_id FROM forensic_early_access WHERE grant_id=? AND exam_id=?",
                                       (grant_id, exam_id)).fetchone()
        if r is None or r["incident_id"] != incident_id:
            self._audit(exam_id, {"access_op": "early_access_incident_mismatch", "grant_id": grant_id[:64]})
            raise ForensicAccessDenied("early-access grant is not scoped to this incident")

    def check_access(self, exam_id: str, actor: Actor, grant_id: str | None = None,
                     scope: str = "forensic_inputs") -> str:
        return self._access_basis(exam_id, actor, grant_id, scope)

    def forensic_inputs(self, exam_id: str, actor: Actor, *, grant_id: str | None = None) -> ForensicInputs:
        basis = self._access_basis(exam_id, actor, grant_id, "forensic_inputs")
        s = self.__system
        bank = s._bank(exam_id)
        papers = s._papers(exam_id)
        assigns = s._assignments(exam_id)
        setters: dict[str, list[str]] = {}
        for qid, q in sorted(bank.items()):
            setters.setdefault(q.protected.setter_id, []).append(qid)
        self._audit(exam_id, {"access_op": "forensic_inputs_read", "basis": basis.split(":")[0],
                              "questions": len(bank), "papers": len(papers), "actor_role": actor.role})
        return ForensicInputs(
            exam_id=exam_id, exam_state=s.state(exam_id).value, access_basis=basis,
            bank=tuple(bank[k] for k in sorted(bank)), papers=tuple(papers[k] for k in sorted(papers)),
            assignments=tuple(assigns[k] for k in sorted(assigns)),
            paper_membership={pid: tuple(p.question_ids) for pid, p in papers.items()},
            paper_fingerprints={pid: p.paper_sha256 for pid, p in papers.items()},
            setter_portfolios={k: tuple(v) for k, v in setters.items()},
            release_evidence=self.reader.release_evidence(exam_id),
            audit=self.reader.audit_snapshot(exam_id, check_anchors=False),
            assignment_verification=self._assignment_verification(exam_id, assigns))

    def _assignment_verification(self, exam_id: str, assigns: dict) -> dict | None:
        s = self.__system
        if not s.conn.execute("SELECT 1 FROM assignment_roots WHERE exam_id=?", (exam_id,)).fetchone():
            return None
        root = s.verify_assignments(exam_id)
        per_centre = {cid: s.verify_proof(exam_id, s.proof(exam_id, cid))["valid"] for cid in sorted(assigns)}
        return {"signed_root_sha256": root["original_root"], "signature_valid": root["signature_valid"],
                "recomputed_root_matches": root["ok"], "proofs_valid": per_centre,
                "all_valid": root["ok"] and all(per_centre.values())}


def build_forensic_context(system, *, max_upload_bytes: int = 10 * 1024 * 1024) -> ForensicContext:
    ctx_holder: dict = {}
    vault = EvidenceVault(system.conn, system.data_dir / "evidence",
                          audit=lambda exam, d: ctx_holder["ctx"]._audit(exam, d), max_bytes=max_upload_bytes)
    incidents = IncidentStore(system.conn, audit=lambda exam, d: ctx_holder["ctx"]._audit(exam, d))
    ctx = ForensicContext(system, ForensicReader.from_system(system), vault, incidents)
    ctx_holder["ctx"] = ctx
    return ctx


# ---------------------------------------------------------------------------- M3 factories
_FACTORY_MODULES = ("backend.leak_intelligence", "backend.leak_intelligence.brain", "backend.leak_intelligence.response")


def _factory(name: str):
    """Find M3's factory by name in the package or its brain/response subpackages (M3 exports there)."""
    for modname in _FACTORY_MODULES:
        try:
            mod = importlib.import_module(modname)
        except ImportError:
            continue
        f = getattr(mod, name, None)
        if f is not None:
            return f
    return None


def load_investigator():
    """Return make_investigator() from M3's package, or None if not integrated yet."""
    f = _factory("make_investigator")
    if f is None:
        return None
    from backend.core.interfaces import ForensicInvestigator
    inv = f()
    if not isinstance(inv, ForensicInvestigator):
        raise TypeError("make_investigator() does not satisfy ForensicInvestigator")
    return inv


class GatedExamDataProvider:
    """M1's ExamDataProvider for GhostBrain: exam data only through ForensicContext.forensic_inputs,
    i.e. the same release-state gate, grant rules and access audit as GhostTrace."""

    def __init__(self, context: ForensicContext, actor: Actor = GHOSTBRAIN):
        self.__context = context
        self.__actor = actor

    def get_exam_data(self, exam_id: str):
        inputs = self.__context.forensic_inputs(exam_id, self.__actor)
        return list(inputs.bank), list(inputs.papers), list(inputs.assignments)


def load_ghostbrain(context: ForensicContext, *, db_path=None):
    """Construct GhostBrain via make_ghostbrain() WITHOUT silent synthetic fallbacks.

    * factory accepts ``context`` -> ``f(context=context)``
    * factory accepts ``data_provider`` (M3 actual, feb2664) -> gated M1 provider, persistent ``db_path``
      (required) and ``synthetic_mode=False`` when that parameter exists
    * otherwise -> IntegrationPending (never a brain wired to synthetic data or an in-memory store)."""
    f = _factory("make_ghostbrain")
    if f is None:
        return None
    params = inspect.signature(f).parameters
    if "context" in params:
        try:
            return f(context=context)
        except RuntimeError as exc:  # M3 d107e5a: ProductionGhostBrainIntegrationPending (fails closed on purpose)
            if type(exc).__name__.endswith("IntegrationPending"):
                raise IntegrationPending(f"GhostBrain refused production context: {exc}") from exc
            raise
    if "data_provider" in params:
        if db_path is None and "db_path" in params:
            raise IntegrationPending("GhostBrain needs a persistent db_path; refusing the in-memory default")
        kw = {"data_provider": GatedExamDataProvider(context)}
        if "db_path" in params:
            kw["db_path"] = db_path
        if "synthetic_mode" in params:
            kw["synthetic_mode"] = False
        return f(**kw)
    raise IntegrationPending("make_ghostbrain() accepts neither context nor data_provider; "
                             "refusing to construct GhostBrain on its synthetic defaults")



def _positional(fn) -> int | None:
    try:
        return len([p for p in inspect.signature(fn).parameters.values()
                    if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)])
    except (TypeError, ValueError):
        return None


def _evidence_mode(investigator) -> str:
    """Dispatch on the ACTUAL signature, never on the method name alone. Preference order:
    investigate_forensic_details(leak, inputs) > investigate_with_evidence(leak, inputs)
    > investigate_with_evidence(leak, bank, papers, assignments) > investigate(...) (shared protocol)."""
    fn = getattr(investigator, "investigate_forensic_details", None)
    if fn is not None and _positional(fn) == 2:
        return "investigate_forensic_details(leak, inputs)"
    fn = getattr(investigator, "investigate_with_evidence", None)
    n = _positional(fn) if fn is not None else None
    if n == 2:
        return "investigate_with_evidence(leak, inputs)"
    if n == 4:
        return "investigate_with_evidence(leak, bank, papers, assignments)"
    return "investigate"


def _validate_report_scope(report, bundle, exam_id: str, leak: LeakSubmission, inputs: ForensicInputs) -> None:
    """Every identifier in an M3 report must belong to the AUTHORISED exam's inputs; reject otherwise."""
    if not isinstance(report, LeakReport) or report.exam_id != exam_id or report.leak_id != leak.leak_id:
        raise TypeError("investigator returned an invalid LeakReport for this leak")
    papers = {p.paper_id for p in inputs.papers}
    centres = {a.centre_id for a in inputs.assignments}
    questions = {q.content.question_id for q in inputs.bank}
    setters = set(inputs.setter_portfolios)
    bad = [f"paper {a.paper_id}" for a in report.paper_attributions if a.paper_id not in papers]
    bad += [f"centre {c}" for a in report.paper_attributions for c in a.centre_ids if c not in centres]
    bad += [f"question {m.question_id}" for m in report.item_matches if m.question_id and m.question_id not in questions]
    bad += [f"setter {s.setter_id}" for s in report.setter_attributions if s.setter_id not in setters]
    if bad:
        raise TypeError(f"LeakReport references identifiers outside exam {exam_id}: {bad[:5]}")
    if bundle is not None:
        if not hasattr(bundle, "to_dict"):
            raise TypeError("evidence bundle is not serialisable")
        for f, want in (("exam_id", exam_id), ("leak_id", leak.leak_id), ("report_id", report.report_id)):
            if getattr(bundle, f, want) != want:
                raise TypeError(f"evidence bundle {f} does not match the report")

class GhostTraceAdapter:
    """Runs M3's investigator on authorised, exam-scoped inputs. Does not alter its algorithm or output."""

    def __init__(self, investigator, context: ForensicContext):
        if investigator is None:
            raise IntegrationPending("GhostTrace (backend.leak_intelligence.make_investigator) is not integrated")
        self.investigator = investigator
        self.context = context

    def investigate(self, exam_id: str, leak: LeakSubmission, actor: Actor, *, grant_id: str | None = None) -> dict:
        if leak.exam_id != exam_id:
            raise EvidenceInvalid("leak submission belongs to a different exam")
        inputs = self.context.forensic_inputs(exam_id, actor, grant_id=grant_id)
        submission = json.dumps(leak.model_dump(mode="json"), sort_keys=True).encode()
        stored = self.context.vault.store(exam_id, submission, actor, declared_media_type="application/json",
                                          original_name="leak_submission.json")
        bank, papers, assignments = list(inputs.bank), list(inputs.papers), list(inputs.assignments)
        bundle = None
        mode = _evidence_mode(self.investigator)
        if mode == "investigate_forensic_details(leak, inputs)":   # M3 d107e5a: preferred, report + bundle
            report, bundle = self.investigator.investigate_forensic_details(leak, inputs)
        elif mode == "investigate_with_evidence(leak, inputs)":
            report = self.investigator.investigate_with_evidence(leak, inputs)
        elif mode == "investigate_with_evidence(leak, bank, papers, assignments)":  # M3 feb2664 form
            report, bundle = self.investigator.investigate_with_evidence(leak, bank, papers, assignments)
        else:                                                       # shared ForensicInvestigator protocol
            report = self.investigator.investigate(leak, bank, papers, assignments)
        _validate_report_scope(report, bundle, exam_id, leak, inputs)
        bundle_id = None
        if bundle is not None:  # central-only artefact (may hold matched content): vault only, never HTTP
            raw = json.dumps(bundle.to_dict(), sort_keys=True, default=str).encode()
            bundle_id = self.context.vault.store(exam_id, raw, actor, declared_media_type="application/json",
                                                 original_name="ghosttrace_evidence_bundle.json").evidence_id
        self.context._audit(exam_id, {"access_op": "leak_investigated", "leak_id": leak.leak_id,
                                      "report_id": report.report_id, "source_class": report.source_class.value,
                                      "evidence_id": stored.evidence_id, "evidence_bundle_id": bundle_id,
                                      "adapter_mode": mode.split("(")[0], "actor_role": actor.role})
        return {"report": report.model_dump(mode="json"), "adapter_mode": mode.split("(")[0],
                "adapter_signature": mode,
                "submission_evidence_id": stored.evidence_id, "evidence_bundle_id": bundle_id,
                "evidence_context": {"release_evidence_sha256": inputs.release_evidence.snapshot_sha256,
                                     "audit_snapshot_sha256": inputs.audit.snapshot_sha256,
                                     "access_basis": inputs.access_basis},
                "interpretation": "Evidence-based hypotheses with stated uncertainty, not findings of guilt. "
                                  "No operational action is taken automatically."}
