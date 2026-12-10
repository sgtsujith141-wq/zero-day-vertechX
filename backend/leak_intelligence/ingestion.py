"""Secure evidence ingestion for GhostTrace (Member 3).

Handles raw text, structured items, PDF bytes, and authorized local PDF paths
with strict format validation, SHA-256 hashing before transformation, size/page
limits, path-traversal prevention, and content-hash deduplication.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Protocol, Sequence, runtime_checkable

from backend.schemas.common import LEAK_MAX_ITEMS, LEAK_MIN_ITEMS
from backend.schemas.models import LeakSubmission


class EvidenceFormat(str, Enum):
    RAW_TEXT = "raw_text"
    PDF_BYTES = "pdf_bytes"
    PDF_FILE = "pdf_file"
    STRUCTURED_ITEMS = "structured_items"


class EvidenceIngestionError(ValueError):
    """Raised when evidence fails security, format, or resource validation."""


class PdfParserUnavailableError(EvidenceIngestionError):
    """Raised when PDF bytes are valid but no approved PDF parser is installed."""


class OcrRequiredError(EvidenceIngestionError):
    """Raised when a PDF appears to be scanned/image-only without extractable text."""


@dataclass(frozen=True)
class IngestConfig:
    max_bytes: int = 5 * 1024 * 1024  # 5 MiB
    max_pages: int = 100
    max_text_chars: int = 500_000
    min_items: int = LEAK_MIN_ITEMS
    max_items: int = LEAK_MAX_ITEMS
    strict_item_bounds: bool = True
    processing_timeout_seconds: float = 10.0
    allowed_base_dir: Path | None = None


@dataclass(frozen=True)
class PdfExtractionResult:
    text: str
    page_count: int
    is_image_only: bool = False
    warnings: tuple[str, ...] = ()


@runtime_checkable
class PdfParserAdapter(Protocol):
    """Adapter interface for isolated PDF text extraction."""

    def extract_text(self, pdf_bytes: bytes, *, max_pages: int, timeout_seconds: float) -> PdfExtractionResult:
        ...


class UnconfiguredPdfParserAdapter:
    """Default fail-closed PDF adapter when no approved PDF library is installed."""

    def extract_text(self, pdf_bytes: bytes, *, max_pages: int, timeout_seconds: float) -> PdfExtractionResult:
        raise PdfParserUnavailableError(
            "PDF parsing requires an approved PDF dependency (e.g., pypdf) not present in "
            "backend/requirements.txt; refusing to fabricate extracted text."
        )


class M1IsolatedPdfParserAdapter:
    """Uses M1's resource-limited subprocess parser; never parses PDF bytes in-process."""

    def __init__(self, *, max_text_chars: int = 500_000) -> None:
        self.max_text_chars = max_text_chars

    def extract_text(self, pdf_bytes: bytes, *, max_pages: int, timeout_seconds: float) -> PdfExtractionResult:
        from backend.forensics.pdf_intake import PdfLimits, extract_pdf_text

        result = extract_pdf_text(
            pdf_bytes,
            PdfLimits(
                max_bytes=len(pdf_bytes),
                max_pages=max_pages,
                max_chars=self.max_text_chars,
                timeout_s=timeout_seconds,
            ),
        )
        warnings = tuple(result.flags)
        if result.reason:
            warnings += (f"pdf_parser_reason:{result.reason}",)
        if result.parser_version:
            warnings += (f"pdf_parser_version:{result.parser_version}",)
        if result.status == "ocr_required":
            return PdfExtractionResult("", result.pages or 0, is_image_only=True, warnings=warnings)
        if result.status != "ok":
            raise EvidenceIngestionError(f"Isolated PDF parser rejected evidence: {result.reason or result.status}.")
        if result.text_truncated:
            raise EvidenceIngestionError(
                "Isolated PDF parser returned truncated text; incomplete extraction cannot be treated as complete."
            )
        return PdfExtractionResult(result.text, result.pages or 0, warnings=warnings)


@dataclass(frozen=True)
class EvidenceRecord:
    evidence_id: str
    evidence_sha256: str
    evidence_format: EvidenceFormat
    source_classification: str
    ingested_at: str
    raw_text: str | None
    items: tuple[str, ...]
    deduplicated_from: str | None = None
    warnings: tuple[str, ...] = field(default_factory=tuple)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate_pdf_bytes(data: bytes, max_bytes: int) -> None:
    """Validate PDF magic header and size without trusting file extensions."""
    if not data:
        raise EvidenceIngestionError("Empty PDF input.")
    if len(data) > max_bytes:
        raise EvidenceIngestionError(f"PDF exceeds maximum allowed size ({len(data)} > {max_bytes} bytes).")
    if not data.lstrip().startswith(b"%PDF-"):
        raise EvidenceIngestionError("Malformed PDF: missing %PDF- magic header.")
    if b"%%EOF" not in data[-2048:] and b"%%EOF" not in data:
        raise EvidenceIngestionError("Malformed PDF: missing %%EOF trailer.")


class EvidenceIngestor:
    """Validates, hashes, deduplicates, and records untrusted leak evidence."""

    def __init__(
        self,
        config: IngestConfig | None = None,
        pdf_parser: PdfParserAdapter | None = None,
    ) -> None:
        self.config = config or IngestConfig()
        self.pdf_parser = pdf_parser or M1IsolatedPdfParserAdapter(
            max_text_chars=self.config.max_text_chars
        )
        self._seen_hashes: dict[str, str] = {}

    def ingest_submission(self, submission: LeakSubmission, *, source_classification: str = "untrusted_submission") -> EvidenceRecord:
        """Ingest a validated shared LeakSubmission contract."""
        joined = "\n".join(submission.items).encode("utf-8")
        digest = _sha256_bytes(joined)
        if len(joined) > self.config.max_bytes:
            raise EvidenceIngestionError("Submission text exceeds max_bytes limit.")
        dedup = self._register_hash(digest, submission.leak_id)
        return EvidenceRecord(
            evidence_id=submission.leak_id,
            evidence_sha256=digest,
            evidence_format=EvidenceFormat.STRUCTURED_ITEMS,
            source_classification=source_classification,
            ingested_at=submission.received_at,
            raw_text=None,
            items=tuple(submission.items),
            deduplicated_from=dedup,
        )

    def ingest_raw_text(
        self,
        text: str,
        *,
        evidence_id: str,
        source_classification: str = "untrusted_text",
        ingested_at: str | None = None,
    ) -> EvidenceRecord:
        if not isinstance(text, str) or not text.strip():
            raise EvidenceIngestionError("Empty text evidence.")
        raw_bytes = text.encode("utf-8")
        if len(raw_bytes) > self.config.max_bytes or len(text) > self.config.max_text_chars:
            raise EvidenceIngestionError("Text evidence exceeds configured size limits.")
        digest = _sha256_bytes(raw_bytes)
        dedup = self._register_hash(digest, evidence_id)
        return EvidenceRecord(
            evidence_id=evidence_id,
            evidence_sha256=digest,
            evidence_format=EvidenceFormat.RAW_TEXT,
            source_classification=source_classification,
            ingested_at=ingested_at or _utc_now_iso(),
            raw_text=text,
            items=(),
            deduplicated_from=dedup,
        )

    def ingest_structured_items(
        self,
        items: Sequence[str],
        *,
        evidence_id: str,
        source_classification: str = "untrusted_structured",
        ingested_at: str | None = None,
    ) -> EvidenceRecord:
        if not items:
            raise EvidenceIngestionError("Empty structured items.")
        if self.config.strict_item_bounds and not (self.config.min_items <= len(items) <= self.config.max_items):
            raise EvidenceIngestionError(
                f"Invalid question count {len(items)}: expected {self.config.min_items}..{self.config.max_items} "
                "(refusing to truncate)."
            )
        cleaned = [str(item) for item in items if str(item).strip()]
        if len(cleaned) != len(items):
            raise EvidenceIngestionError("Structured items contain empty entries.")
        raw_bytes = "\n".join(cleaned).encode("utf-8")
        if len(raw_bytes) > self.config.max_bytes:
            raise EvidenceIngestionError("Structured items exceed max_bytes limit.")
        digest = _sha256_bytes(raw_bytes)
        dedup = self._register_hash(digest, evidence_id)
        return EvidenceRecord(
            evidence_id=evidence_id,
            evidence_sha256=digest,
            evidence_format=EvidenceFormat.STRUCTURED_ITEMS,
            source_classification=source_classification,
            ingested_at=ingested_at or _utc_now_iso(),
            raw_text=None,
            items=tuple(cleaned),
            deduplicated_from=dedup,
        )

    def ingest_pdf_bytes(
        self,
        data: bytes,
        *,
        evidence_id: str,
        source_classification: str = "untrusted_pdf",
        ingested_at: str | None = None,
    ) -> EvidenceRecord:
        validate_pdf_bytes(data, self.config.max_bytes)
        digest = _sha256_bytes(data)
        result = self.pdf_parser.extract_text(
            data,
            max_pages=self.config.max_pages,
            timeout_seconds=self.config.processing_timeout_seconds,
        )
        if result.page_count > self.config.max_pages:
            raise EvidenceIngestionError(
                f"PDF page count {result.page_count} exceeds limit {self.config.max_pages}."
            )
        if result.is_image_only or not result.text.strip():
            raise OcrRequiredError("PDF contains no extractable text (scanned/image-only; OCR required).")
        if len(result.text) > self.config.max_text_chars:
            raise EvidenceIngestionError("Extracted PDF text exceeds max_text_chars limit.")
        dedup = self._register_hash(digest, evidence_id)
        return EvidenceRecord(
            evidence_id=evidence_id,
            evidence_sha256=digest,
            evidence_format=EvidenceFormat.PDF_BYTES,
            source_classification=source_classification,
            ingested_at=ingested_at or _utc_now_iso(),
            raw_text=result.text,
            items=(),
            deduplicated_from=dedup,
            warnings=result.warnings,
        )

    def ingest_pdf_file(
        self,
        path: str | Path,
        *,
        evidence_id: str,
        source_classification: str = "authorized_local_pdf",
        ingested_at: str | None = None,
    ) -> EvidenceRecord:
        if self.config.allowed_base_dir is None:
            raise EvidenceIngestionError("Local PDF file ingestion requires configured allowed_base_dir.")
        base = self.config.allowed_base_dir.resolve()
        candidate = Path(path)
        if ".." in candidate.parts:
            raise EvidenceIngestionError("Path traversal rejected.")
        resolved = candidate.resolve()
        try:
            resolved.relative_to(base)
        except ValueError as exc:
            raise EvidenceIngestionError("Path outside allowed_base_dir rejected.") from exc
        if not resolved.is_file():
            raise EvidenceIngestionError("PDF path does not refer to a regular file.")
        if resolved.stat().st_size > self.config.max_bytes:
            raise EvidenceIngestionError("PDF file exceeds max_bytes limit.")
        return self.ingest_pdf_bytes(
            resolved.read_bytes(),
            evidence_id=evidence_id,
            source_classification=source_classification,
            ingested_at=ingested_at,
        )

    def _register_hash(self, digest: str, evidence_id: str) -> str | None:
        existing = self._seen_hashes.get(digest)
        if existing is None:
            self._seen_hashes[digest] = evidence_id
            return None
        return existing
