"""Tests for secure evidence ingestion (raw text, PDFs, path traversal, limits)."""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.leak_intelligence.ingestion import (
    EvidenceFormat,
    EvidenceIngestionError,
    EvidenceIngestor,
    IngestConfig,
    OcrRequiredError,
    PdfExtractionResult,
    PdfParserUnavailableError,
)
from backend.leak_intelligence.normalization import extract_questions_from_text


class _MockPdfParser:
    def __init__(self, text: str, pages: int = 1, image_only: bool = False) -> None:
        self._text = text
        self._pages = pages
        self._image_only = image_only

    def extract_text(self, pdf_bytes: bytes, *, max_pages: int, timeout_seconds: float) -> PdfExtractionResult:
        return PdfExtractionResult(text=self._text, page_count=self._pages, is_image_only=self._image_only)


def test_raw_text_ingestion_hashes_before_normalization() -> None:
    ingestor = EvidenceIngestor()
    rec1 = ingestor.ingest_raw_text("1. What is 2+2?\n2. What is 3+3?", evidence_id="EV-1")
    rec2 = ingestor.ingest_raw_text("1. What is 2+2?\n2. What is 3+3?", evidence_id="EV-2")
    assert rec1.evidence_format == EvidenceFormat.RAW_TEXT
    assert len(rec1.evidence_sha256) == 64
    assert rec1.deduplicated_from is None
    assert rec2.deduplicated_from == "EV-1"


def test_empty_input_rejected() -> None:
    ingestor = EvidenceIngestor()
    with pytest.raises(EvidenceIngestionError, match="Empty"):
        ingestor.ingest_raw_text("   \n ", evidence_id="EV-EMPTY")
    with pytest.raises(EvidenceIngestionError, match="Empty"):
        ingestor.ingest_structured_items([], evidence_id="EV-EMPTY2")


def test_oversized_evidence_rejected() -> None:
    ingestor = EvidenceIngestor(config=IngestConfig(max_bytes=128))
    with pytest.raises(EvidenceIngestionError, match="size limits"):
        ingestor.ingest_raw_text("x" * 200, evidence_id="EV-BIG")


def test_invalid_question_counts_not_silently_truncated() -> None:
    ingestor = EvidenceIngestor(config=IngestConfig(min_items=20, max_items=90, strict_item_bounds=True))
    with pytest.raises(EvidenceIngestionError, match="refusing to truncate"):
        ingestor.ingest_structured_items(["q"] * 95, evidence_id="EV-95")
    with pytest.raises(EvidenceIngestionError, match="Invalid question count"):
        ingestor.ingest_structured_items(["q"] * 5, evidence_id="EV-5")


def test_malformed_pdf_rejected_even_with_pdf_extension(tmp_path: Path) -> None:
    bad_pdf = tmp_path / "fake.pdf"
    bad_pdf.write_bytes(b"NOT A REAL PDF FILE")
    ingestor = EvidenceIngestor(config=IngestConfig(allowed_base_dir=tmp_path))
    with pytest.raises(EvidenceIngestionError, match="Malformed PDF"):
        ingestor.ingest_pdf_file(bad_pdf, evidence_id="EV-BADPDF")


def test_unconfigured_pdf_parser_fails_closed() -> None:
    ingestor = EvidenceIngestor()
    valid_header_pdf = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF"
    with pytest.raises(PdfParserUnavailableError):
        ingestor.ingest_pdf_bytes(valid_header_pdf, evidence_id="EV-NOPARSER")


def test_image_only_pdf_requires_ocr() -> None:
    ingestor = EvidenceIngestor(pdf_parser=_MockPdfParser("", pages=2, image_only=True))
    valid_header_pdf = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF"
    with pytest.raises(OcrRequiredError, match="OCR required"):
        ingestor.ingest_pdf_bytes(valid_header_pdf, evidence_id="EV-SCAN")


def test_path_traversal_rejected(tmp_path: Path) -> None:
    safe_dir = tmp_path / "safe"
    safe_dir.mkdir()
    outside = tmp_path / "secret.pdf"
    outside.write_bytes(b"%PDF-1.4\n%%EOF")

    ingestor = EvidenceIngestor(config=IngestConfig(allowed_base_dir=safe_dir))
    with pytest.raises(EvidenceIngestionError, match="Path"):
        ingestor.ingest_pdf_file(safe_dir / ".." / "secret.pdf", evidence_id="EV-TRAV")
    with pytest.raises(EvidenceIngestionError, match="outside allowed_base_dir"):
        ingestor.ingest_pdf_file(outside, evidence_id="EV-OUT")


def test_extract_questions_preserves_multiline_and_order() -> None:
    raw = (
        "1. First question line 1\n"
        "   continued on line 2\n"
        "   (A) opt1 (B) opt2\n"
        "Q2) Second question: x + y <= 10?\n"
        "3. Third question is not equal to zero.\n"
    )
    qs = extract_questions_from_text(raw)
    assert len(qs) == 3
    assert "continued on line 2" in qs[0]
    assert "x + y <= 10" in qs[1]
    assert "is not equal" in qs[2]
