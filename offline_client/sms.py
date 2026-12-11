"""Simulated SMS gateway and QR rendering for the compact release token.

The SMS gateway is a local file outbox: one message per line, no network.
Real SMS delivery is out of scope (proposed clarification in the speaker notes).
"""

from __future__ import annotations

import io

import json
from datetime import datetime, timezone
from pathlib import Path

import segno

SMS_MAX_CHARS = 160  # single GSM-7 segment; the 132-char Base64 token fits


class SimulatedSmsGateway:
    def __init__(self, outbox: Path):
        self.outbox = Path(outbox)
        self.outbox.parent.mkdir(parents=True, exist_ok=True)

    def send(self, centre_id: str, token_b64: str) -> dict:
        if len(token_b64) > SMS_MAX_CHARS:
            raise ValueError("token does not fit in one SMS segment")
        msg = {"to": f"centre:{centre_id}", "body": token_b64, "chars": len(token_b64),
               "sent_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
        with self.outbox.open("a") as fh:
            fh.write(json.dumps(msg) + "\n")
        return {k: v for k, v in msg.items() if k != "body"}

    def receive(self, centre_id: str) -> str | None:
        if not self.outbox.exists():
            return None
        last = None
        for line in self.outbox.read_text().splitlines():
            m = json.loads(line)
            if m["to"] == f"centre:{centre_id}":
                last = m["body"]
        return last


def token_qr_svg(token_b64: str) -> str:
    qr = segno.make(token_b64, error="m", micro=False)
    # Standalone SVG WITH the SVG namespace: browsers render an <img src="data:image/svg+xml;..."> only when the
    # document declares xmlns (svg_inline omits it, which showed a broken image instead of the QR).
    buf = io.BytesIO()
    qr.save(buf, kind="svg", scale=4, xmldecl=False, svgns=True, nl=False, border=4)
    return buf.getvalue().decode("ascii")


def token_qr_png(token_b64: str, path: Path) -> dict:
    qr = segno.make(token_b64, error="m", micro=False)
    qr.save(str(path), scale=6)
    return {"path": str(path), "version": qr.version, "error": qr.error}
