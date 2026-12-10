"""GhostChain adapter: deploy and talk to GhostLedger on a local Ethereum-compatible node (Hardhat).

Only 32-byte commitments are written on-chain (roots, exam commitments, checkpoint digests,
release epochs). The chain is an ONLINE integrity anchor; offline decryption never touches it.
A single local node run by one party demonstrates the mechanism, not independent governance.

    GhostChain.deploy("http://127.0.0.1:8545", Path("data/chain/deployment.json"))
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from web3 import Web3
from web3.exceptions import ContractCustomError, ContractLogicError

ARTIFACT = Path(__file__).resolve().parents[2] / "blockchain" / "build" / "GhostLedger.json"


class ChainError(Exception):
    pass


def exam_key(exam_id: str) -> bytes:
    return hashlib.sha256(b"ghost-paper/v1/exam-key\x00" + exam_id.encode()).digest()


def chain_key(chain_id: str) -> bytes:
    return hashlib.sha256(b"ghost-paper/v1/audit-chain-key\x00" + chain_id.encode()).digest()


def _artifact() -> dict:
    return json.loads(ARTIFACT.read_text())


def _decode_revert(exc: Exception, abi: list) -> str:
    data = getattr(exc, "data", None) or (exc.args[1] if len(exc.args) > 1 else None)
    if isinstance(data, str) and data.startswith("0x") and len(data) >= 10:
        for item in abi:
            if item.get("type") == "error":
                sig = f"{item['name']}({','.join(i['type'] for i in item.get('inputs', []))})"
                if Web3.keccak(text=sig).hex().removeprefix("0x")[:8] == data[2:10]:
                    return item["name"]
    return str(exc)[:120]


class GhostChain:
    def __init__(self, w3: Web3, address: str, anchor_account: str, owner_account: str):
        art = _artifact()
        self.w3 = w3
        self.abi = art["abi"]
        self.contract = w3.eth.contract(address=Web3.to_checksum_address(address), abi=self.abi)
        self.anchor_account = anchor_account
        self.owner_account = owner_account

    # ------------------------------------------------------------------ setup
    @classmethod
    def deploy(cls, rpc_url: str, deployment_out: Path) -> "GhostChain":
        w3 = Web3(Web3.HTTPProvider(rpc_url, request_kwargs={"timeout": 10}))
        if not w3.is_connected():
            raise ChainError(f"no Ethereum node at {rpc_url}")
        art = _artifact()
        owner, anchor = w3.eth.accounts[0], w3.eth.accounts[1]
        factory = w3.eth.contract(abi=art["abi"], bytecode=art["bytecode"])
        tx = factory.constructor().transact({"from": owner})
        rcpt = w3.eth.wait_for_transaction_receipt(tx, timeout=30)
        chain = cls(w3, rcpt.contractAddress, anchor, owner)
        tx2 = chain.contract.functions.setAnchor(anchor, True).transact({"from": owner})
        r2 = w3.eth.wait_for_transaction_receipt(tx2, timeout=30)
        dep = {"address": rcpt.contractAddress, "owner": owner, "anchor": anchor, "chain_id": w3.eth.chain_id,
               "deploy_tx": tx.hex(), "deploy_block": rcpt.blockNumber, "set_anchor_tx": tx2.hex(),
               "set_anchor_status": r2.status, "artifact_sha256": hashlib.sha256(ARTIFACT.read_bytes()).hexdigest()}
        Path(deployment_out).parent.mkdir(parents=True, exist_ok=True)
        Path(deployment_out).write_text(json.dumps(dep, indent=2))
        chain.deployment = dep
        return chain

    @classmethod
    def from_deployment(cls, path: Path, rpc_url: str) -> "GhostChain":
        dep = json.loads(Path(path).read_text())
        w3 = Web3(Web3.HTTPProvider(rpc_url, request_kwargs={"timeout": 10}))
        chain = cls(w3, dep["address"], dep["anchor"], dep["owner"])
        chain.deployment = dep
        return chain

    # ------------------------------------------------------------------ writes
    def _send(self, fn, sender: str) -> dict:
        try:
            fn.call({"from": sender})  # surface custom-error reverts before spending a tx
            tx = fn.transact({"from": sender})
        except (ContractCustomError, ContractLogicError) as exc:
            raise ChainError(_decode_revert(exc, self.abi)) from exc
        r = self.w3.eth.wait_for_transaction_receipt(tx, timeout=30)
        if r.status != 1:
            raise ChainError("transaction reverted")
        return {"tx_hash": tx.hex(), "block_number": r.blockNumber, "status": r.status, "gas_used": r.gasUsed}

    def anchor_root(self, exam_id: str, root_hex: str, exam_commitment_hex: str, release_epoch: int, version: int,
                    *, sender: str | None = None) -> dict:
        fn = self.contract.functions.anchorRoot(exam_key(exam_id), bytes.fromhex(root_hex),
                                                bytes.fromhex(exam_commitment_hex), release_epoch, version)
        return self._send(fn, sender or self.anchor_account)

    def anchor_checkpoint(self, chain_id: str, sequence: int, digest_hex: str, *, sender: str | None = None) -> dict:
        fn = self.contract.functions.anchorCheckpoint(chain_key(chain_id), sequence, bytes.fromhex(digest_hex))
        return self._send(fn, sender or self.anchor_account)

    def record_verification(self, exam_id: str, subject_hex: str, ok: bool) -> dict:
        fn = self.contract.functions.recordVerification(exam_key(exam_id), bytes.fromhex(subject_hex), ok)
        return self._send(fn, self.anchor_account)

    def set_anchor(self, account: str, allowed: bool, *, sender: str | None = None) -> dict:
        return self._send(self.contract.functions.setAnchor(account, allowed), sender or self.owner_account)

    # ------------------------------------------------------------------ reads
    def get_root(self, exam_id: str) -> dict:
        r = self.contract.functions.getRoot(exam_key(exam_id)).call()
        root = r[0].hex().removeprefix("0x")
        return {"exists": int(root, 16) != 0, "root": root, "exam_commitment": r[1].hex().removeprefix("0x"),
                "release_epoch": r[2], "version": r[3], "anchored_by": r[4], "anchored_at": r[5]}

    def verify_root(self, exam_id: str, root_hex: str) -> bool:
        return self.contract.functions.verifyRoot(exam_key(exam_id), bytes.fromhex(root_hex)).call()

    def get_checkpoint(self, chain_id: str, sequence: int) -> str:
        return self.contract.functions.getCheckpoint(chain_key(chain_id), sequence).call().hex().removeprefix("0x")
