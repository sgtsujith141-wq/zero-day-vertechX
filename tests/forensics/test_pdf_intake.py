"""Untrusted PDF parsing in a restricted subprocess."""

import io
import json
import subprocess
import sys

import pytest
from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, TextStringObject

from backend.forensics.pdf_intake import WORKER, PdfLimits, extract_pdf_text


def text_pdf(lines, pages=1, js=False) -> bytes:
    w = PdfWriter()
    font = w._add_object(DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                           NameObject("/Subtype"): NameObject("/Type1"),
                                           NameObject("/BaseFont"): NameObject("/Helvetica")}))
    for _ in range(pages):
        p = w.add_blank_page(612, 792)
        p[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
        s = DecodedStreamObject()
        s.set_data(("BT /F1 12 Tf 72 720 Td 14 TL " + " ".join(f"({x}) '" for x in lines) + " ET").encode())
        p[NameObject("/Contents")] = w._add_object(s)
    if js:
        js_action = w._add_object(DictionaryObject({NameObject("/S"): NameObject("/JavaScript"),
                                                    NameObject("/JS"): TextStringObject("app.alert('x');")}))
        w._root_object[NameObject("/Names")] = DictionaryObject({NameObject("/JavaScript"): DictionaryObject({
            NameObject("/Names"): ArrayObject([TextStringObject("x"), js_action])})})
        w._root_object[NameObject("/OpenAction")] = w._add_object(DictionaryObject({
            NameObject("/S"): NameObject("/URI"), NameObject("/URI"): TextStringObject("http://example.invalid/")}))
    b = io.BytesIO()
    w.write(b)
    return b.getvalue()


LINES = ["Q1. A particle moves with constant acceleration of two metres per second squared.",
         "Q2. Which of the following is the correct expression for kinetic energy?"]


def test_normal_text_pdf():
    data = text_pdf(LINES)
    r = extract_pdf_text(data)
    assert r.status == "ok" and r.pages == 1 and "constant acceleration" in r.text
    assert r.parser_version == "7.3.1" and r.text_sha256 and r.input_sha256 and r.input_bytes == len(data)
    assert "text" not in r.summary()


def test_scanned_pdf_requires_ocr_and_fabricates_nothing():
    w = PdfWriter()
    w.add_blank_page(612, 792)
    b = io.BytesIO()
    w.write(b)
    r = extract_pdf_text(b.getvalue())
    assert r.status == "ocr_required" and r.reason == "no_usable_text_layer" and r.text == "" and r.text_chars == 0


def test_encrypted_pdf_rejected():
    w = PdfWriter(clone_from=io.BytesIO(text_pdf(LINES)))
    w.encrypt(user_password="", owner_password="owner", algorithm="AES-128")
    b = io.BytesIO()
    w.write(b)
    r = extract_pdf_text(b.getvalue())
    assert r.status == "rejected" and r.reason == "encrypted_pdf_unsupported"


@pytest.mark.parametrize("data", [b"%PDF-1.7\n" + bytes(range(256)) * 40, b"%PDF-1.4\n1 0 obj << /Type /Catalog",
                                  b"%PDF-" + b"\xff" * 10])
def test_malformed_rejected_safely(data):
    r = extract_pdf_text(data)
    assert r.status == "rejected" and r.reason in ("malformed_pdf", "no_pages")
    assert r.text == ""


def test_not_a_pdf_regardless_of_name_or_type():
    r = extract_pdf_text(b"PK\x03\x04 zip pretending to be report.pdf")
    assert r.status == "rejected" and r.reason == "not_a_pdf"


def test_oversized_rejected_before_parsing():
    r = extract_pdf_text(b"%PDF-1.7\n" + b"0" * 2048, PdfLimits(max_bytes=1024))
    assert r.status == "rejected" and r.reason == "too_large" and r.pages is None


def test_page_limit():
    r = extract_pdf_text(text_pdf(LINES, pages=6), PdfLimits(max_pages=5))
    assert r.status == "rejected" and r.reason == "too_many_pages" and r.pages == 6


def test_text_bounded():
    r = extract_pdf_text(text_pdf(LINES, pages=3), PdfLimits(max_chars=100))
    assert r.status == "ok" and r.text_truncated and r.text_chars <= 100


def test_timeout():
    r = extract_pdf_text(text_pdf(LINES), PdfLimits(timeout_s=0.01))
    assert r.status == "rejected" and r.reason == "timeout"


def test_javascript_and_actions_reported_not_executed():
    r = extract_pdf_text(text_pdf(LINES, js=True))
    assert r.status == "ok"
    assert "has_javascript_not_executed" in r.flags and "has_actions_not_executed" in r.flags


def test_worker_sandbox_blocks_network_subprocess_and_writes(tmp_path):
    probe = f"""
import sys, json, runpy
sys.argv = ["w", json.dumps({{"cpu_s": 5, "mem_mb": 768, "max_bytes": 10, "max_pages": 1, "max_chars": 1,
                               "min_chars_per_page": 1}})]
ns = runpy.run_path({str(WORKER)!r}, run_name="sandbox_probe")
ns["_harden"]()
out = {{}}
for name, fn in [("socket", lambda: __import__("socket").create_connection(("127.0.0.1", 9), 1)),
                 ("subprocess", lambda: __import__("subprocess").run(["true"])),
                 ("write", lambda: open({str(tmp_path / 'x.txt')!r}, "w")),
                 ("system", lambda: __import__("os").system("true"))]:
    try:
        fn(); out[name] = "ALLOWED"
    except Exception as e:
        out[name] = type(e).__name__ + ":" + str(e)[:40]
print(json.dumps(out))
"""
    p = subprocess.run([sys.executable, "-I", "-c", probe], capture_output=True, text=True, timeout=30)
    out = json.loads(p.stdout)
    assert all("blocked in PDF sandbox" in v for v in out.values()), out
    assert not (tmp_path / "x.txt").exists()


# --- D043: platforms without OS resource limits (Windows) ---------------------------------------------

def _run_worker_without_resource(tmp_path, allow: bool) -> dict:
    """Run the REAL worker with `resource` made unimportable (as on Windows)."""
    import json as _json
    import subprocess
    import sys
    from backend.forensics.pdf_intake import WORKER
    args = _json.dumps({"max_bytes": 10_000_000, "max_pages": 10, "max_chars": 100_000, "cpu_s": 5, "mem_mb": 512,
                        "min_chars_per_page": 1, "allow_without_os_limits": allow})
    boot = ("import sys, runpy; sys.modules['resource'] = None; "  # import resource -> ImportError
            f"sys.argv = [{str(WORKER)!r}, {args!r}]; runpy.run_path({str(WORKER)!r}, run_name='__main__')")
    proc = subprocess.run([sys.executable, "-c", boot], input=text_pdf(["hello sandbox text layer"]),
                          capture_output=True, timeout=30, cwd=tmp_path)
    return _json.loads(proc.stdout)


def test_no_os_limits_fails_closed_by_default(tmp_path):
    out = _run_worker_without_resource(tmp_path, allow=False)
    assert out["status"] == "rejected" and out["reason"] == "sandbox_unavailable" and out["os_limits"] == []
    assert "text" not in out  # nothing was parsed


def test_no_os_limits_explicit_opt_in_is_recorded(tmp_path, monkeypatch):
    out = _run_worker_without_resource(tmp_path, allow=True)
    assert out["status"] == "ok" and out["os_limits"] == []
    import subprocess
    import json as _json
    from backend.forensics import pdf_intake
    monkeypatch.setattr(pdf_intake.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=_json.dumps(out).encode(), stderr=b""))
    res = pdf_intake.extract_pdf_text(text_pdf(["hello sandbox text layer"]), pdf_intake.PdfLimits(allow_without_os_limits=True))
    assert res.status == "ok" and "os_limits_unavailable" in res.flags


def test_posix_run_reports_applied_limits():
    import sys
    if sys.platform == "win32":
        pytest.skip("UNSUPPORTED on Windows: no POSIX rlimits (see D043)")
    from backend.forensics import pdf_intake
    res = pdf_intake.extract_pdf_text(text_pdf(["hello sandbox text layer"]))
    assert res.status == "ok" and "os_limits_unavailable" not in res.flags
