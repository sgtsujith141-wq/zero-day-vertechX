"""Byte-level codec for ReleaseToken (layout only — no cryptography here).

This verifies the *size budget* of the offline payload. It does not generate,
combine or verify shares; that is the release/security module's job.
"""

from __future__ import annotations

import base64
import struct

from .common import MAX_OFFLINE_PAYLOAD_BYTES, TRUSTEE_THRESHOLD
from .models import ReleaseToken, TokenShare

HEADER_FMT = ">BBHHHI4s"  # 1+1+2+2+2+4+4 = 16
HEADER_LEN = struct.calcsize(HEADER_FMT)
SHARE_LEN = 1 + 16
TIME_FACTOR_LEN = 32
TOKEN_RAW_LEN = HEADER_LEN + TRUSTEE_THRESHOLD * SHARE_LEN + TIME_FACTOR_LEN  # 99
TOKEN_B64_LEN = 4 * ((TOKEN_RAW_LEN + 2) // 3)  # 132

assert HEADER_LEN == 16
assert TOKEN_B64_LEN <= MAX_OFFLINE_PAYLOAD_BYTES


def encode_token(token: ReleaseToken) -> bytes:
    out = struct.pack(
        HEADER_FMT,
        token.version,
        token.flags,
        token.exam_short_id,
        token.centre_index,
        token.paper_index,
        token.release_epoch,
        bytes.fromhex(token.context_tag_hex),
    )
    for share in token.shares:
        out += bytes([share.trustee_id]) + bytes.fromhex(share.share_hex)
    out += bytes.fromhex(token.time_factor_hex)
    assert len(out) == TOKEN_RAW_LEN
    return out


def decode_token(raw: bytes) -> ReleaseToken:
    if len(raw) != TOKEN_RAW_LEN:
        raise ValueError(f"token must be {TOKEN_RAW_LEN} bytes, got {len(raw)}")
    version, flags, exam_short, centre_idx, paper_idx, epoch, tag = struct.unpack_from(HEADER_FMT, raw, 0)
    shares = []
    off = HEADER_LEN
    for _ in range(TRUSTEE_THRESHOLD):
        shares.append(TokenShare(trustee_id=raw[off], share_hex=raw[off + 1 : off + SHARE_LEN].hex()))
        off += SHARE_LEN
    return ReleaseToken(
        version=version,
        flags=flags,
        exam_short_id=exam_short,
        centre_index=centre_idx,
        paper_index=paper_idx,
        release_epoch=epoch,
        context_tag_hex=tag.hex(),
        shares=shares,
        time_factor_hex=raw[off : off + TIME_FACTOR_LEN].hex(),
    )


def to_base64(token: ReleaseToken) -> str:
    return base64.b64encode(encode_token(token)).decode("ascii")


def from_base64(text: str) -> ReleaseToken:
    return decode_token(base64.b64decode(text, validate=True))
