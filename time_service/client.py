"""Client for the independent time-release service. Fails CLOSED.

Every response is verified against the PINNED time-service public key, and a
revealed private key is checked against the previously published public key.
Implements backend.core.interfaces.TimeReleaseService.
"""

from __future__ import annotations

import httpx

from backend.security.package import time_commitment
from backend.security.primitives import (
    CryptoError,
    b64d,
    ct_equal,
    ed25519_sign,
    ed25519_verify,
    b64e,
    x25519_is_canonical,
    x25519_public_from_private,
)

from .app import EPOCH_LABEL, REGISTER_LABEL, REVEAL_LABEL, epoch_message, register_message, reveal_message


class TimeServiceError(Exception):
    def __init__(self, message: str, *, status: int | None = None, detail: str | None = None):
        super().__init__(message)
        self.status = status  # HTTP status from the time service, when it answered
        self.detail = detail


class TimeServiceUnavailable(TimeServiceError):
    pass


class TimeNotReached(TimeServiceError):
    def __init__(self, seconds_remaining: float | None):
        super().__init__("release time not reached")
        self.seconds_remaining = seconds_remaining


class TimeServiceClient:
    def __init__(self, service_public: bytes, *, base_url: str | None = None, client: httpx.Client | None = None,
                 timeout: float = 5.0):
        if client is None and base_url is None:
            raise ValueError("base_url or client required")
        self._pub = service_public
        self._http = client or httpx.Client(base_url=base_url, timeout=timeout)

    def _get(self, path: str) -> httpx.Response:
        try:
            return self._http.get(path)
        except httpx.HTTPError as exc:
            raise TimeServiceUnavailable(f"time service unreachable: {type(exc).__name__}") from exc

    def register(self, exam_id: str, release_at: str, authority_private: bytes) -> bytes:
        sig = ed25519_sign(authority_private, REGISTER_LABEL, register_message(exam_id, release_at))
        try:
            r = self._http.post("/v1/epochs", json={"exam_id": exam_id, "release_at": release_at,
                                                    "authority_signature_b64": b64e(sig)})
        except httpx.HTTPError as exc:
            raise TimeServiceUnavailable(f"time service unreachable: {type(exc).__name__}") from exc
        if r.status_code != 200:
            try:
                detail = r.json().get("detail")
            except ValueError:
                detail = r.text[:200]
            raise TimeServiceError(f"epoch registration refused ({r.status_code}): {detail}",
                                   status=r.status_code, detail=str(detail))
        return self._verify_epoch(r.json(), exam_id, release_at)

    def _verify_epoch(self, d: dict, exam_id: str, release_at: str) -> bytes:
        if d.get("exam_id") != exam_id or d.get("release_at") != release_at:
            raise CryptoError("time service returned a different release context")
        ed25519_verify(self._pub, EPOCH_LABEL,
                       epoch_message(d["exam_id"], d["release_at"], d["epoch_public_key_b64"], d["commitment"]),
                       b64d(d["signature_b64"], expected_len=64, what="epoch signature"))
        pub = b64d(d["epoch_public_key_b64"], expected_len=32, what="epoch public key")
        if not ct_equal(time_commitment(exam_id, release_at, pub), d["commitment"]):
            raise CryptoError("epoch commitment mismatch")
        return pub

    def epoch_public(self, exam_id: str, release_at: str) -> bytes:
        r = self._get(f"/v1/epochs/{exam_id}")
        if r.status_code != 200:
            raise TimeServiceError(f"epoch lookup failed ({r.status_code})")
        return self._verify_epoch(r.json(), exam_id, release_at)

    # --- TimeReleaseService protocol -------------------------------------
    def commitment(self, exam_id: str, release_at: str) -> str:
        return time_commitment(exam_id, release_at, self.epoch_public(exam_id, release_at))

    def reveal(self, exam_id: str, release_at: str) -> bytes:
        expected_pub = self.epoch_public(exam_id, release_at)
        r = self._get(f"/v1/epochs/{exam_id}/reveal")
        if r.status_code == 403:
            raise TimeNotReached(r.json().get("seconds_remaining"))
        if r.status_code != 200:
            raise TimeServiceError(f"reveal failed ({r.status_code})")
        d = r.json()
        if d.get("exam_id") != exam_id or d.get("release_at") != release_at:
            raise CryptoError("reveal for a different release context")
        ed25519_verify(self._pub, REVEAL_LABEL, reveal_message(exam_id, release_at, d["epoch_private_key_b64"]),
                       b64d(d["signature_b64"], expected_len=64, what="reveal signature"))
        priv = b64d(d["epoch_private_key_b64"], expected_len=32, what="time factor")
        if not x25519_is_canonical(priv):
            raise CryptoError("time factor not canonically encoded")
        if not ct_equal(x25519_public_from_private(priv), expected_pub):
            raise CryptoError("revealed time factor does not match published epoch key")
        return priv
