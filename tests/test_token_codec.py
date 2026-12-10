"""Byte-layout tests for the compact release token.

Verifies size only. Does NOT verify any cryptographic property (pending R13/R16).
"""

import pytest

from backend.schemas.common import MAX_OFFLINE_PAYLOAD_BYTES
from backend.schemas.examples import example_release_token
from backend.schemas.token_codec import (
    TOKEN_B64_LEN,
    TOKEN_RAW_LEN,
    decode_token,
    encode_token,
    from_base64,
    to_base64,
)


def test_layout_size_matches_design_target():
    assert TOKEN_RAW_LEN == 99
    assert TOKEN_B64_LEN == 132
    assert TOKEN_B64_LEN <= MAX_OFFLINE_PAYLOAD_BYTES


def test_round_trip():
    tok = example_release_token()
    raw = encode_token(tok)
    assert len(raw) == 99
    text = to_base64(tok)
    assert len(text) == 132
    assert decode_token(raw) == tok
    assert from_base64(text) == tok


def test_wrong_length_rejected():
    with pytest.raises(ValueError):
        decode_token(b"\x00" * 98)
