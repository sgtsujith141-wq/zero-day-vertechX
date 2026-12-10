"""Secure intake of untrusted PDF evidence (M1). M3 owns question extraction/interpretation;
M1 owns authorization, resource limits and isolation (D032).

    from backend.forensics.pdf_intake import PdfLimits, extract_pdf_text
    result = extract_pdf_text(pdf_bytes, PdfLimits())
    if result.status == "ok": use(result.text)
    elif result.status == "ocr_required": ...   # no usable text layer — nothing is fabricated
    else: result.reason  # too_large | not_a_pdf | encrypted_pdf_unsupported | too_many_pages |
                         # malformed_pdf | timeout | resource_limit | no_pages | parser_failure
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

WORKER = Path(__file__).with_name("_pdf_worker.py")


@dataclass(frozen=True)
class PdfLimits:
    max_bytes: int = 10 * 1024 * 1024
    max_pages: int = 100
    max_chars: int = 2_000_000
    timeout_s: float = 20.0
    memory_mb: int = 768
    min_chars_per_page: int = 16
    # Platforms without OS resource limits (Windows) are REJECTED ("sandbox_unavailable") unless an operator
    # explicitly opts in; then the result carries flag "os_limits_unavailable" (audit hook + timeout only).
    allow_without_os_limits: bool = False

    @classmethod
    def from_settings(cls, s) -> "PdfLimits":
        return cls(max_bytes=s.evidence_max_upload_bytes, max_pages=s.pdf_max_pages, max_chars=s.pdf_max_text_chars,
                   timeout_s=s.pdf_parse_timeout_s, memory_mb=s.pdf_parse_memory_mb,
                   allow_without_os_limits=s.pdf_allow_without_os_limits)


@dataclass(frozen=True)
class PdfExtraction:
    status: str                       # ok | ocr_required | rejected
    reason: str | None
    input_sha256: str
    input_bytes: int
    pages: int | None = None
    text: str = ""
    text_chars: int = 0
    text_truncated: bool = False
    text_sha256: str | None = None
    flags: list[str] = field(default_factory=list)
    parser: str = "pypdf"
    parser_version: str | None = None
    elapsed_ms: float = 0.0

    def summary(self) -> dict:
        d = asdict(self)
        d.pop("text")
        return d


def _worker_env() -> dict:
    env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
    if sys.platform == "win32":  # Windows Python cannot start without SYSTEMROOT
        env = {k: os.environ[k] for k in ("SYSTEMROOT", "PATH") if k in os.environ}
    return env


def extract_pdf_text(data: bytes, limits: PdfLimits = PdfLimits()) -> PdfExtraction:
    sha = hashlib.sha256(data).hexdigest()
    base = {"input_sha256": sha, "input_bytes": len(data)}
    if len(data) > limits.max_bytes:
        return PdfExtraction("rejected", "too_large", **base)
    if not data[:1024].lstrip(b"\x00\t\n\r ").startswith(b"%PDF-"):
        return PdfExtraction("rejected", "not_a_pdf", **base)
    args = json.dumps({"max_bytes": limits.max_bytes, "max_pages": limits.max_pages, "max_chars": limits.max_chars,
                       "cpu_s": max(1, int(limits.timeout_s)), "mem_mb": limits.memory_mb,
                       "min_chars_per_page": limits.min_chars_per_page,
                       "allow_without_os_limits": limits.allow_without_os_limits})
    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="ghost-pdf-") as cwd:
        try:
            proc = subprocess.run([sys.executable, "-I", str(WORKER), args], input=data, capture_output=True,
                                  timeout=limits.timeout_s, cwd=cwd, env=_worker_env())
        except subprocess.TimeoutExpired:
            return PdfExtraction("rejected", "timeout", elapsed_ms=(time.perf_counter() - t0) * 1000, **base)
    ms = (time.perf_counter() - t0) * 1000
    try:
        out = json.loads(proc.stdout.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        reason = "resource_limit" if proc.returncode and proc.returncode < 0 else "parser_failure"
        return PdfExtraction("rejected", reason, elapsed_ms=ms, **base)
    text = out.get("text", "") if out.get("status") == "ok" else ""
    flags = list(out.get("flags", []))
    if "rlimit_cpu" not in out.get("os_limits", []) and out.get("status") != "rejected":
        flags.append("os_limits_unavailable")  # explicit opt-in run without OS limits: recorded, not hidden
    return PdfExtraction(out.get("status", "rejected"), out.get("reason"), pages=out.get("pages"), text=text,
                         text_chars=len(text), text_truncated=bool(out.get("text_truncated")),
                         text_sha256=hashlib.sha256(text.encode()).hexdigest() if text else None,
                         flags=flags, parser_version=out.get("pypdf_version"),
                         elapsed_ms=round(ms, 1), **base)
