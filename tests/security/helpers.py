"""Test harness: real keys, real crypto, in-process time service on a ControlledClock.

ControlledClock is used ONLY here (test-only path); operational code uses SystemClock.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from fastapi.testclient import TestClient

from backend.integrity.merkle import MerkleTree
from backend.schemas.examples import example_distributed_paper
from backend.schemas.models import AssignmentLeaf, Centre, DistributedPaper, EncryptedPackage, ReleaseContext
from backend.security.keystore import new_agreement, new_signing
from backend.security.package import centre_credential_commitment, package_sha256, provision_package
from backend.security.primitives import b64e
from backend.release.trustee import Trustee, seal_share_for
from time_service.app import create_app
from time_service.client import TimeServiceClient
from time_service.clock import ControlledClock, parse_utc

EXAM = "EX-DEMO2026"
T = "2027-01-15T09:00:00Z"


def make_paper(paper_id: str = "P0001", exam_id: str = EXAM) -> DistributedPaper:
    d = example_distributed_paper().model_dump(mode="json")
    d["paper_id"], d["exam_id"] = paper_id, exam_id
    return DistributedPaper.model_validate(d)


@dataclass
class CentreKeys:
    centre: Centre
    x_priv: bytes
    ed_priv: bytes


def make_centre(centre_id: str = "C001", offline: bool = False) -> CentreKeys:
    x = new_agreement(centre_id)
    ed = new_signing(centre_id)
    c = Centre(centre_id=centre_id, name=f"Synthetic {centre_id}", region="R",
               connectivity_at_release="offline" if offline else "online",
               x25519_public_key_b64=b64e(x.public), ed25519_verify_key_b64=b64e(ed.public),
               credential_commitment=centre_credential_commitment(centre_id, x.public, ed.public))
    return CentreKeys(c, x.private, ed.private)


@dataclass
class World:
    tmp: Path
    authority: object = None
    coordinator: object = None
    trustees: dict = field(default_factory=dict)
    clock: ControlledClock = None
    ts_app: object = None
    ts: TimeServiceClient = None

    @classmethod
    def build(cls, tmp: Path) -> "World":
        w = cls(tmp)
        w.authority = new_signing("authority")
        w.coordinator = new_signing("coordinator")
        w.trustees = {i: Trustee(i, tmp / f"trustee{i}", authority_public=w.authority.public,
                                 coordinator_public=w.coordinator.public) for i in range(1, 6)}
        w.clock = ControlledClock(parse_utc(T) - 3600)
        w.ts_app = create_app(tmp / "ts", w.authority.public, clock=w.clock)
        w.ts = TimeServiceClient(w.ts_app.state.identity_public, client=TestClient(w.ts_app))
        return w

    def time_public(self, exam_id: str = EXAM, release_at: str = T) -> bytes:
        return self.ts.register(exam_id, release_at, self.authority.private)

    def provision(self, ck: CentreKeys, paper: DistributedPaper | None = None, *, exam_id: str = EXAM,
                  release_at: str = T, package_id: str | None = None, deposit: bool = True):
        paper = paper or make_paper(exam_id=exam_id)
        ctx = ReleaseContext(exam_id=exam_id, centre_id=ck.centre.centre_id, paper_id=paper.paper_id,
                             release_at=release_at, package_id=package_id or f"PKG-{ck.centre.centre_id}")
        res = provision_package(paper, ctx, ck.centre, self.time_public(exam_id, release_at),
                                self.authority.private, self.authority.public)
        if deposit:
            for i, s in res.shares:
                t = self.trustees[i]
                t.deposit(res.package, seal_share_for(t.sealing.public, ctx.package_id, s))
        return res


def leaf_for(pkg: EncryptedPackage, paper_sha: str = "ab" * 32) -> AssignmentLeaf:
    c = pkg.context
    return AssignmentLeaf(exam_id=c.exam_id, centre_id=c.centre_id, paper_sha256=paper_sha,
                          package_sha256=package_sha256(pkg), release_at=c.release_at)


def tree_for(pkgs: list[EncryptedPackage]) -> MerkleTree:
    return MerkleTree([leaf_for(p) for p in pkgs])
