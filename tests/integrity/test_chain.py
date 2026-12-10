"""R17 (blockchain part): real Hardhat node, real deployment, real transactions.

Skipped (NOT passed) when blockchain/node_modules is missing."""

import json
import socket
import subprocess
import time
from pathlib import Path

import pytest

from backend.integrity.chain import ChainError, GhostChain

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.chain


def _port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def node():
    if not (ROOT / "blockchain" / "node_modules" / ".bin" / "hardhat").exists():
        pytest.skip("Hardhat not installed (cd blockchain && npm install)")
    port = _port()
    proc = subprocess.Popen(["npx", "hardhat", "node", "--hostname", "127.0.0.1", "--port", str(port)],
                            cwd=ROOT / "blockchain", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    from web3 import Web3
    for _ in range(150):
        try:
            if Web3(Web3.HTTPProvider(url)).is_connected():
                break
        except Exception:
            pass
        time.sleep(0.2)
    else:
        proc.kill()
        pytest.fail("hardhat node did not start")
    yield {"url": url, "proc": proc}
    proc.terminate()
    proc.wait(timeout=10)


@pytest.fixture
def chain(node, tmp_path):
    return GhostChain.deploy(node["url"], tmp_path / "deployment.json")


def test_deploy_anchor_and_verify(chain, tmp_path):
    dep = json.loads((tmp_path / "deployment.json").read_text())
    assert dep["set_anchor_status"] == 1 and dep["address"].startswith("0x")
    r = chain.anchor_root("EX-CHAIN1", "ab" * 32, "cd" * 32, 1_800_000_000, 1)
    assert r["status"] == 1 and len(r["tx_hash"].removeprefix("0x")) == 64
    got = chain.get_root("EX-CHAIN1")
    assert got["exists"] and got["root"] == "ab" * 32 and got["release_epoch"] == 1_800_000_000
    assert got["anchored_by"] == chain.anchor_account
    assert chain.verify_root("EX-CHAIN1", "ab" * 32) and not chain.verify_root("EX-CHAIN1", "ac" * 32)
    assert not chain.get_root("EX-NONE")["exists"]


def test_unauthorized_anchoring_rejected(chain):
    mallory = chain.w3.eth.accounts[5]
    with pytest.raises(ChainError, match="NotAnchor"):
        chain.anchor_root("EX-CHAIN2", "ab" * 32, "cd" * 32, 1, 1, sender=mallory)
    with pytest.raises(ChainError, match="NotOwner"):
        chain.set_anchor(mallory, True, sender=mallory)
    with pytest.raises(ChainError, match="NotAnchor"):
        chain.anchor_checkpoint("central-authority", 1, "ee" * 32, sender=mallory)


def test_frozen_root_cannot_be_replaced(chain):
    chain.anchor_root("EX-CHAIN3", "11" * 32, "22" * 32, 1, 1)
    with pytest.raises(ChainError, match="AlreadyAnchored"):
        chain.anchor_root("EX-CHAIN3", "33" * 32, "22" * 32, 1, 2)
    assert chain.get_root("EX-CHAIN3")["root"] == "11" * 32
    with pytest.raises(ChainError, match="ZeroValue"):
        chain.anchor_root("EX-CHAIN4", "00" * 32, "22" * 32, 1, 1)


def test_checkpoints_write_once(chain):
    chain.anchor_checkpoint("C001", 10, "aa" * 32)
    assert chain.get_checkpoint("C001", 10) == "aa" * 32
    with pytest.raises(ChainError, match="AlreadyAnchored"):
        chain.anchor_checkpoint("C001", 10, "bb" * 32)


def test_onchain_data_is_only_commitments(chain):
    r = chain.anchor_root("EX-CHAIN5", "12" * 32, "34" * 32, 7, 1)
    tx = chain.w3.eth.get_transaction(r["tx_hash"])
    assert len(bytes(tx["input"])) == 4 + 5 * 32  # selector + five 32-byte words; nothing else


def test_system_anchors_root_and_checkpoints(chain, tmp_path):
    from tests.harness import EXAM, build, to_state
    from offline_client.edge import release_locally, verify_bundle
    env = to_state(build(tmp_path, 6, 2, chain=chain), "RELEASE_READY")
    s = env.system
    v = s.chain_verification(EXAM)
    assert v["anchored"] and v["verified"] and v["onchain"]["root"] == s.assignment_commitment(EXAM).merkle_root_sha256
    cp = s.anchor_checkpoint(EXAM, "central-authority")
    assert cp["anchored"] and cp["tx_hash"]
    assert s.verify_checkpoints(EXAM)["ok"]
    from backend.core.compliance import evaluate
    assert {c.requirement_id: c for c in evaluate(s, EXAM).checks}["R17"].measured_value.endswith("verified=True")
    # chain outage: online + offline release keep working (chain is not a release dependency)
    s.chain = GhostChain.from_deployment(tmp_path / "deployment.json", "http://127.0.0.1:9")
    env.after_T()
    assert s.release_online(EXAM, "C001")
    tok = s.issue_offline_token(EXAM, "C006")["token_b64"]
    vb = verify_bundle(json.loads(env.bundle_path("C006").read_text()))
    assert release_locally(vb, env.cred("C006"), tok).questions
    assert s.chain_verification(EXAM)["verified"] is False  # reported honestly as unavailable


def test_inconsistent_checkpoint_detected(chain, tmp_path):
    from tests.harness import EXAM, build, to_state
    env = to_state(build(tmp_path, 6, 2, chain=chain), "FROZEN")
    s = env.system
    head = s.audit.head("central-authority")
    chain.anchor_checkpoint("central-authority", head[0], "ff" * 32)  # a conflicting digest got anchored
    s.audit.checkpoint("central-authority", tx_hash="0xdeadbeef", at=head)
    res = s.verify_checkpoints(EXAM)
    assert res["ok"] is False and any(c.get("onchain_matches") is False for c in res["checkpoints"])
