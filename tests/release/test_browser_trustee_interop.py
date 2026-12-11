"""D062: the approval the BROWSER signer produces (byte-identical to the CLI's, asserted in
frontend/src/tests/trusteeSign.test.ts) passes central's existing verification, and only for its own context."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.release.trustee import verify_approval
from backend.schemas.models import TrusteeApproval
from backend.security.primitives import CryptoError, b64d

F = json.loads((Path(__file__).parent / "fixtures" / "trustee_interop.json").read_text())
CTX = dict(exam_id=F["statement"]["exam_id"], merkle_root=F["statement"]["merkle_root_sha256"],
           release_at=F["statement"]["release_at"], num_assignments=F["statement"]["num_assignments"])


def test_browser_signed_approval_verifies_on_central():
    a = TrusteeApproval.model_validate(F["cli_approval_t4"])
    verify_approval(a, b64d(F["keystore_t4"]["public_b64"]), **CTX)


@pytest.mark.parametrize("change", [dict(release_at="2026-12-11T06:44:00Z"), dict(merkle_root="cd" * 32),
                                    dict(num_assignments=4)])
def test_it_is_refused_for_any_other_release_context(change):
    a = TrusteeApproval.model_validate(F["cli_approval_t4"])
    with pytest.raises(CryptoError):
        verify_approval(a, b64d(F["keystore_t4"]["public_b64"]), **{**CTX, **change})


def test_it_is_refused_under_another_trustees_key():
    a = TrusteeApproval.model_validate(F["cli_approval_t4"])
    with pytest.raises(CryptoError):
        verify_approval(a, b64d(F["keystore_t2"]["public_b64"]), **CTX)
