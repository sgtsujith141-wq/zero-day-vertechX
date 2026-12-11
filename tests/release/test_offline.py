"""R14, R15: compact offline release, strict parsing, and genuinely disconnected local decryption."""

import base64
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from backend.schemas.token_codec import decode_token, encode_token
from offline_client.edge import EdgeError, parse_token_text, release_locally, verify_bundle
from offline_client.sms import SMS_MAX_CHARS, SimulatedSmsGateway, token_qr_png, token_qr_svg
from tests.harness import EXAM, build, to_state

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def released(tmp_path):
    env = to_state(build(tmp_path, 6, 2), "RELEASE_READY")
    env.after_T()
    env.tokens = {cid: env.system.issue_offline_token(EXAM, cid) for cid in sorted(env.offline)}
    return env


def _vb(env, cid):
    return verify_bundle(json.loads(env.bundle_path(cid).read_text()))


def test_actual_token_sizes(released):
    for cid, t in released.tokens.items():
        assert t["raw_bytes"] == 99
        assert t["encoded_bytes"] == 132 == len(t["token_b64"].encode("ascii"))
        assert t["encoded_bytes"] <= 200
        assert len(t["token_b64"]) <= SMS_MAX_CHARS
        tok = decode_token(base64.b64decode(t["token_b64"]))
        assert tok.flags == 1  # offline channel flag


def test_online_token_not_accepted_on_offline_path(released):
    from backend.schemas.token_codec import to_base64
    cid = sorted(released.creds)[0]
    online = to_base64(released.system.release_online(EXAM, cid))
    with pytest.raises(EdgeError, match="flags"):
        release_locally(_vb(released, cid), released.cred(cid), online)
    assert release_locally(_vb(released, cid), released.cred(cid), online, channel="online").questions


def test_all_offline_centres_release_locally(released):
    for cid, t in released.tokens.items():
        p = release_locally(_vb(released, cid), released.cred(cid), t["token_b64"])
        assert p.paper_id == released.system._assignments(EXAM)[cid].selected_paper_id


def test_sms_and_qr_transport(released, tmp_path):
    gw = SimulatedSmsGateway(tmp_path / "sms.jsonl")
    cid, t = next(iter(released.tokens.items()))
    meta = gw.send(cid, t["token_b64"])
    assert meta["chars"] == 132 and "body" not in meta
    assert gw.receive(cid) == t["token_b64"]
    svg = token_qr_svg(t["token_b64"])
    assert svg.startswith("<svg") and 'xmlns="http://www.w3.org/2000/svg"' in svg  # renders inside <img> data URIs
    info = token_qr_png(t["token_b64"], tmp_path / "t.png")
    assert Path(info["path"]).stat().st_size > 0
    # QR decode round trip is not tested (no decoder dependency); the QR encodes exactly the 132-char string.


def test_wrong_centre_token_rejected(released):
    a, b = sorted(released.tokens)
    with pytest.raises(EdgeError):
        release_locally(_vb(released, b), released.cred(b), released.tokens[a]["token_b64"])


def test_every_single_byte_modification_rejected(released):
    cid, t = next(iter(released.tokens.items()))
    raw = base64.b64decode(t["token_b64"])
    vb, cred = _vb(released, cid), released.cred(cid)
    for i in range(len(raw)):
        bad = bytearray(raw)
        bad[i] ^= 0x01
        with pytest.raises(EdgeError):
            release_locally(vb, cred, base64.b64encode(bytes(bad)).decode())


@pytest.mark.parametrize("bad", [
    "", "A" * 131, "A" * 133, "!" * 132, " " * 132, "A" * 300,
])
def test_malformed_encodings_rejected(bad):
    with pytest.raises(EdgeError):
        parse_token_text(bad)


def test_unknown_version_and_flags_rejected(released):
    cid, t = next(iter(released.tokens.items()))
    tok = decode_token(base64.b64decode(t["token_b64"]))
    vb, cred = _vb(released, cid), released.cred(cid)
    for upd in ({"version": 2}, {"flags": 0x80}, {"exam_short_id": (tok.exam_short_id + 1) % 65536},
                {"release_epoch": tok.release_epoch - 3600}, {"context_tag_hex": "00000000"}):
        bad = base64.b64encode(encode_token(tok.model_copy(update=upd))).decode()
        with pytest.raises(EdgeError):
            release_locally(vb, cred, bad)


def test_wrong_credential_rejected(released, tmp_path):
    from offline_client.edge import CentreCredential, create_credential
    cid, t = next(iter(released.tokens.items()))
    create_credential(cid, tmp_path / "impostor.json")
    with pytest.raises(EdgeError):
        release_locally(_vb(released, cid), CentreCredential.load(tmp_path / "impostor.json"), t["token_b64"])


BLOCK_NETWORK = r"""
import socket, sys
def hook(event, args):
    if event.startswith("socket.") and event not in ("socket.__new__",):
        raise RuntimeError("NETWORK BLOCKED: " + event)
sys.addaudithook(hook)
import runpy
sys.argv = ["offline_client"] + sys.argv[1:]
runpy.run_module("offline_client", run_name="__main__")
"""


def test_genuinely_disconnected_subprocess(released, tmp_path):
    """Separate process with every socket operation blocked by an audit hook. No central backend,
    blockchain or time service is reachable (none is running), and none is needed."""
    runner = tmp_path / "blocked.py"
    runner.write_text(BLOCK_NETWORK)
    manifest = [{"centre_id": cid, "bundle": str(released.bundle_path(cid)), "credential": str(released.creds[cid]),
                 "token": t["token_b64"]} for cid, t in released.tokens.items()]
    (tmp_path / "m.json").write_text(json.dumps(manifest))
    env = {k: v for k, v in os.environ.items() if not k.startswith("GHOST_")}
    env["PYTHONPATH"] = str(ROOT)
    proc = subprocess.run([sys.executable, str(runner), "batch-release", "--manifest", str(tmp_path / "m.json")],
                          capture_output=True, text=True, cwd=tmp_path, env=env, timeout=120)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    out = json.loads(proc.stdout)
    assert len(out["results"]) == len(released.tokens) and all(r["ok"] for r in out["results"])
    # sanity: the hook really blocks networking in that interpreter
    probe = tmp_path / "probe.py"
    probe.write_text(BLOCK_NETWORK.split("import runpy")[0] + "import httpx\nhttpx.get('http://127.0.0.1:8000')\n")
    p2 = subprocess.run([sys.executable, str(probe)], capture_output=True, text=True, env=env, timeout=60)
    assert p2.returncode != 0 and "NETWORK BLOCKED" in p2.stderr


def test_offline_release_without_blockchain(released):
    assert released.system.chain is None
    cid, t = next(iter(released.tokens.items()))
    assert release_locally(_vb(released, cid), released.cred(cid), t["token_b64"]).questions
