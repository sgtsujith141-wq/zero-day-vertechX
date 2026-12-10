"""Untrusted-PDF text extraction worker. Run ONLY via pdf_intake.extract_pdf_text().

Executed as ``python -I _pdf_worker.py`` (isolated mode: no PYTHONPATH, no user site, script dir
not on sys.path). Reads PDF bytes from stdin, writes one JSON object to stdout. Imports nothing
from the project. Hardening (before pypdf is imported):
  * rlimits: CPU seconds, address space (where the OS supports it), file size 0, no core dumps;
  * audit hook: blocks sockets, process creation, os.system/exec, ctypes/dlopen-free paths and
    any file open for writing — so no network, no subprocess, no disk writes from the parser;
  * pypdf's built-in decompression/size limits are left at their defaults (never disabled).
pypdf does not execute JavaScript, follow actions, open attachments or fetch URLs; we only read
the catalog keys to REPORT their presence.
"""
import io
import json
import os
import sys

LIMITS = json.loads(sys.argv[1])


APPLIED: list[str] = []  # which OS-level limits were actually set (reported, never assumed)


def _harden():
    try:
        import resource
    except ImportError:  # Windows: no rlimits; only the audit hook + parent wall-clock timeout apply
        resource = None
    if resource is not None:
        cpu = int(LIMITS["cpu_s"])
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
        resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        APPLIED.extend(["rlimit_cpu", "rlimit_fsize", "rlimit_core"])
        mem = int(LIMITS["mem_mb"]) * 1024 * 1024
        try:
            resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
            APPLIED.append("rlimit_as")
        except (ValueError, OSError):
            pass  # macOS does not enforce RLIMIT_AS; CPU limit + parent timeout still apply

    blocked_prefix = ("socket.", "subprocess.", "os.exec", "os.posix_spawn", "os.spawn", "os.fork",
                      "os.system", "os.kill", "ctypes.", "urllib.", "http.client.", "ftplib.", "smtplib.",
                      "webbrowser.", "shutil.", "os.remove", "os.rename", "os.mkdir", "os.chmod")

    def hook(event, args):
        if event.startswith(blocked_prefix) and event != "socket.__new__":
            raise RuntimeError("blocked in PDF sandbox: " + event)
        if event == "open" and len(args) > 1 and args[1] is not None:
            mode = args[1]
            if isinstance(mode, str) and any(c in mode for c in "wax+"):
                raise RuntimeError("blocked in PDF sandbox: write")
            if isinstance(mode, int) and mode & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND):
                raise RuntimeError("blocked in PDF sandbox: write")

    sys.addaudithook(hook)


def main():
    data = sys.stdin.buffer.read(int(LIMITS["max_bytes"]) + 1)
    _harden()
    if "rlimit_cpu" not in APPLIED and not LIMITS.get("allow_without_os_limits"):
        return {"status": "rejected", "reason": "sandbox_unavailable", "os_limits": APPLIED}  # fail closed
    import pypdf  # noqa: E402  (imported after hardening on purpose)
    from pypdf.errors import PdfReadError

    out = {"pypdf_version": pypdf.__version__, "os_limits": list(APPLIED)}
    try:
        reader = pypdf.PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted:
            out.update(status="rejected", reason="encrypted_pdf_unsupported")
            return out
        pages = len(reader.pages)
        out["pages"] = pages
        if pages == 0:
            out.update(status="rejected", reason="no_pages")
            return out
        if pages > int(LIMITS["max_pages"]):
            out.update(status="rejected", reason="too_many_pages")
            return out
        flags = []
        try:
            root = reader.trailer["/Root"]
            if "/OpenAction" in root or "/AA" in root:
                flags.append("has_actions_not_executed")
            names = root.get("/Names")
            if names is not None:
                names = names.get_object()
                if "/JavaScript" in names:
                    flags.append("has_javascript_not_executed")
                if "/EmbeddedFiles" in names:
                    flags.append("has_attachments_not_opened")
        except Exception:
            flags.append("catalog_unreadable")
        out["flags"] = flags
        cap = int(LIMITS["max_chars"])
        parts, total, truncated, empty_pages = [], 0, False, 0
        for page in reader.pages:
            t = page.extract_text() or ""
            if not t.strip():
                empty_pages += 1
            if total + len(t) > cap:
                t = t[: cap - total]
                truncated = True
            parts.append(t)
            total += len(t)
            if truncated:
                break
        text = "\n\f\n".join(parts)
        out.update(text=text, text_chars=len(text), text_truncated=truncated, empty_pages=empty_pages)
        meaningful = sum(ch.isalnum() for ch in text)
        if meaningful < int(LIMITS["min_chars_per_page"]) * pages:
            # No usable text layer (e.g. scanned images). Never fabricate content.
            out.update(status="ocr_required", reason="no_usable_text_layer", text="", text_chars=0)
        else:
            out["status"] = "ok"
    except PdfReadError as exc:
        out.update(status="rejected", reason="malformed_pdf", detail=type(exc).__name__)
    except MemoryError:
        out.update(status="rejected", reason="resource_limit")
    except RecursionError:
        out.update(status="rejected", reason="malformed_pdf", detail="RecursionError")
    except Exception as exc:  # any parser failure is a safe rejection, never a crash of the API
        out.update(status="rejected", reason="malformed_pdf", detail=type(exc).__name__)
    return out


if __name__ == "__main__":
    res = main()
    sys.stdout.write(json.dumps(res))
    sys.stdout.flush()
