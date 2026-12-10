"""R11: five independent trustees, three cryptographically authenticated approvals."""

import itertools

import pytest

from backend.release.trustee import sign_share_request, valid_approvers, verify_approval
from backend.schemas.models import TrusteeApproval
from backend.security.keystore import new_signing
from backend.security.package import build_token, decrypt_with_token
from backend.security.primitives import CryptoError
from tests.security.helpers import EXAM, T, make_centre, make_paper, tree_for

NOW = "2027-01-15T08:00:00Z"


@pytest.fixture
def frozen(world):
    cks = [make_centre(f"C00{i}") for i in range(1, 4)]
    results = [world.provision(ck, make_paper(f"P000{i}"), package_id=f"PKG-C00{i}") for i, ck in enumerate(cks, 1)]
    tree = tree_for([r.package for r in results])
    return world, cks, results, tree


def _approve(world, tree, ids, exam=EXAM, approve=True):
    return [world.trustees[i].approve(exam, tree.root, T, len(tree.leaves), approve=approve, signed_at=NOW) for i in ids]


def _pubs(world):
    return {i: t.public for i, t in world.trustees.items()}


def _shares(world, res, tree, ids):
    pkg = res.package
    proof = tree.proof(pkg.context.centre_id)
    out = []
    for i in ids:
        req = sign_share_request(world.coordinator.private, EXAM, pkg.context.centre_id, pkg.context.package_id, i,
                                 nonce=f"n{i}")
        out.append((i, world.trustees[i].release_share(req, pkg, proof)))
    return out


def test_trustee_identities_are_independent(world):
    keys = {t.public for t in world.trustees.values()}
    assert len(keys) == 5
    dirs = {t.dir for t in world.trustees.values()}
    assert len(dirs) == 5


def test_quorum_requires_three_distinct_valid_signatures(frozen):
    world, _, _, tree = frozen
    kw = dict(exam_id=EXAM, merkle_root=tree.root, release_at=T, num_assignments=3)
    assert valid_approvers(_approve(world, tree, [1, 2]), _pubs(world), **kw) == {1, 2}
    a = _approve(world, tree, [1, 2, 3])
    assert valid_approvers(a, _pubs(world), **kw) == {1, 2, 3}
    # duplicates count once
    assert valid_approvers(a[:2] + a[:2], _pubs(world), **kw) == {1, 2}
    # rejections don't count
    assert valid_approvers(_approve(world, tree, [4, 5], approve=False), _pubs(world), **kw) == set()


def test_forged_and_reused_approvals_rejected(frozen):
    world, _, _, tree = frozen
    good = _approve(world, tree, [1])[0]
    kw = dict(exam_id=EXAM, merkle_root=tree.root, release_at=T, num_assignments=3)
    # forged: trustee 2's id with trustee 1's signature
    forged = TrusteeApproval.model_validate({**good.model_dump(mode="json"), "trustee_id": 2})
    with pytest.raises(CryptoError):
        verify_approval(forged, world.trustees[2].public, **kw)
    # signature by a non-trustee key
    mallory = new_signing("m")
    with pytest.raises(CryptoError):
        verify_approval(good, mallory.public, **kw)
    # reuse across exams / roots / release times
    for bad in (dict(kw, exam_id="EX-OTHER"), dict(kw, merkle_root="00" * 32), dict(kw, release_at=NOW)):
        with pytest.raises(CryptoError):
            if bad["exam_id"] != EXAM:
                reused = TrusteeApproval.model_validate({**good.model_dump(mode="json"), "exam_id": "EX-OTHER"})
                verify_approval(reused, world.trustees[1].public, **bad)
            else:
                verify_approval(good, world.trustees[1].public, **bad)


def test_trustee_cannot_sign_conflicting_statements(frozen):
    world, _, _, tree = frozen
    _approve(world, tree, [1])
    with pytest.raises(CryptoError):
        world.trustees[1].approve(EXAM, "00" * 32, T, 3, signed_at=NOW)


def test_all_ten_combinations_via_trustee_release(frozen):
    world, cks, results, tree = frozen
    _approve(world, tree, [1, 2, 3, 4, 5])
    world.clock.set(world.clock.now() + 7200)
    tpriv = world.ts.reveal(EXAM, T)
    combos = list(itertools.combinations(range(1, 6), 3))
    assert len(combos) == 10
    for combo in combos:
        shares = _shares(world, results[0], tree, combo)
        tok = build_token(results[0].package, shares, tpriv)
        assert decrypt_with_token(results[0].package, tok, world.authority.public, cks[0].x_priv).paper_id == "P0001"


def test_share_release_requires_approval(frozen):
    world, _, results, tree = frozen
    with pytest.raises(CryptoError, match="not approved"):
        _shares(world, results[0], tree, [1])
    _approve(world, tree, [2], approve=False)
    with pytest.raises(CryptoError, match="not approved"):
        _shares(world, results[0], tree, [2])


def test_unauthorized_share_retrieval_rejected(frozen):
    world, _, results, tree = frozen
    _approve(world, tree, [1])
    pkg = results[0].package
    mallory = new_signing("m")
    req = sign_share_request(mallory.private, EXAM, pkg.context.centre_id, pkg.context.package_id, 1, "n")
    with pytest.raises(CryptoError):
        world.trustees[1].release_share(req, pkg, tree.proof(pkg.context.centre_id))
    # request for trustee 2 sent to trustee 1
    req = sign_share_request(world.coordinator.private, EXAM, pkg.context.centre_id, pkg.context.package_id, 2, "n")
    with pytest.raises(CryptoError):
        world.trustees[1].release_share(req, pkg, tree.proof(pkg.context.centre_id))


def test_share_release_rejects_wrong_package_or_proof(frozen):
    world, _, results, tree = frozen
    _approve(world, tree, [1])
    p1, p2 = results[0].package, results[1].package
    req = sign_share_request(world.coordinator.private, EXAM, p1.context.centre_id, p1.context.package_id, 1, "n")
    with pytest.raises(CryptoError):  # proof for another centre
        world.trustees[1].release_share(req, p1, tree.proof(p2.context.centre_id))
    with pytest.raises(CryptoError):  # request/package context mismatch
        world.trustees[1].release_share(req, p2, tree.proof(p2.context.centre_id))
    # package not in approved root
    ck = make_centre("C009")
    stray = world.provision(ck, package_id="PKG-C009")
    other_tree = tree_for([stray.package])
    req = sign_share_request(world.coordinator.private, EXAM, "C009", "PKG-C009", 1, "n")
    with pytest.raises(CryptoError, match="approved frozen"):
        world.trustees[1].release_share(req, stray.package, other_tree.proof("C009"))


def test_deposit_rejects_corrupted_or_replacement_share(frozen):
    world, cks, results, tree = frozen
    from backend.release.trustee import seal_share_for
    t1 = world.trustees[1]
    pkg = results[0].package
    with pytest.raises(CryptoError):  # replacement with a different package for the same id
        other = world.provision(cks[0], make_paper("P0007"), package_id=pkg.context.package_id, deposit=False)
        t1.deposit(other.package, seal_share_for(t1.sealing.public, pkg.context.package_id, other.shares[0][1]))
    ck = make_centre("C005")
    fresh = world.provision(ck, package_id="PKG-C005", deposit=False)
    with pytest.raises(CryptoError):  # share 2 given to trustee 1
        t1.deposit(fresh.package, seal_share_for(t1.sealing.public, "PKG-C005", fresh.shares[1][1]))


def test_central_db_never_holds_plain_shares(frozen):
    world, _, results, _ = frozen
    import sqlite3
    db = sqlite3.connect(str(world.trustees[1].dir / "shares.sqlite3"))
    blobs = " ".join(r[0] for r in db.execute("SELECT sealed_json FROM shares"))
    for res in results:
        for _, s in res.shares:
            assert s.hex() not in blobs
