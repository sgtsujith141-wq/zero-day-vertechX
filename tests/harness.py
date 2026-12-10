"""End-to-end harness: real GhostPaperSystem, real crypto, real trustees, in-process time
service on a ControlledClock (test-only), centre-generated credentials, SYNTHETIC papers."""

from __future__ import annotations

import functools
from dataclasses import dataclass, field
from pathlib import Path

from fastapi.testclient import TestClient

from backend.core.database import connect, init_db
from backend.core.system import GhostPaperSystem
from backend.integrity import selection as sel
from backend.integrity.paper_gate import synthetic_fairness_report
from backend.integrity.synthetic import synthetic_bank, synthetic_papers
from backend.security.primitives import b64e, ed25519_sign
from offline_client.edge import CentreCredential, create_credential
from time_service.app import create_app as create_ts
from time_service.client import TimeServiceClient
from time_service.clock import ControlledClock, parse_utc

EXAM = "EX-TEST2027"
T = "2027-03-01T09:00:00Z"


@functools.lru_cache(maxsize=1)
def bank():
    return synthetic_bank()


@dataclass
class Env:
    tmp: Path
    system: GhostPaperSystem
    clock: ControlledClock
    ts_app: object
    creds: dict[str, Path] = field(default_factory=dict)
    offline: set[str] = field(default_factory=set)

    def cred(self, cid: str) -> CentreCredential:
        return CentreCredential.load(self.creds[cid])

    def bundle_path(self, cid: str) -> Path:
        return self.tmp / "data" / "distribution" / EXAM / f"{cid}.bundle.json"

    def after_T(self, seconds: float = 1):
        self.clock.set(parse_utc(T) + seconds)

    def sign_selection(self, cid: str, label: str) -> str:
        lc = self.system.selection_options(EXAM, cid)["label_commitment"]
        return b64e(ed25519_sign(self.cred(cid).ed25519_private, sel.SELECTION_LABEL,
                                 sel.selection_message(EXAM, cid, label, lc)))


def build(tmp: Path, n_centres: int = 6, n_offline: int = 2, chain=None) -> Env:
    clock = ControlledClock(parse_utc(T) - 7200)
    conn = connect(tmp / "data" / "central.sqlite3")
    init_db(conn)
    from backend.security.keystore import load_or_create_signing
    authority = load_or_create_signing(tmp / "data" / "central" / "authority.json", "authority")
    ts_app = create_ts(tmp / "ts", authority.public, clock=clock)
    tclient = TimeServiceClient(ts_app.state.identity_public, client=TestClient(ts_app))
    system = GhostPaperSystem(conn, tmp / "data", tclient, chain=chain)
    env = Env(tmp, system, clock, ts_app)
    for i in range(1, n_centres + 1):
        cid = f"C{i:03d}"
        off = i > n_centres - n_offline
        path = tmp / "centres" / cid / "credential.json"
        system.register_centre(create_credential(cid, path, offline=off))
        env.creds[cid] = path
        if off:
            env.offline.add(cid)
    return env


def to_state(env: Env, target: str, *, approvals=(1, 2, 3), superintendents: int | None = None) -> Env:
    s = env.system
    order = ["DRAFT", "GENERATED", "SELECTED", "FROZEN", "DISTRIBUTED", "RELEASE_READY"]
    s.create_exam(EXAM, T, synthetic=True)
    if order.index(target) >= 1:
        n = 3 * len(s.centres())
        papers = synthetic_papers(bank(), EXAM, count=n)
        report = synthetic_fairness_report(papers, bank(), EXAM, "2027-02-01T00:00:00Z")
        s.ingest(EXAM, bank(), papers, report, expected_papers=n)
        s.allocate(EXAM)
    if order.index(target) >= 2:
        cids = sorted(env.creds)
        k = len(cids) // 2 if superintendents is None else superintendents
        for cid in cids[:k]:
            s.submit_selection(EXAM, cid, "B", env.sign_selection(cid, "B"))
        s.finalize_selection(EXAM)
    if order.index(target) >= 3:
        s.freeze(EXAM)
    if order.index(target) >= 4:
        s.distribute(EXAM)
    if order.index(target) >= 5:
        for i in approvals:
            s.submit_approval(s.trustee_sign(EXAM, i))
    return env
