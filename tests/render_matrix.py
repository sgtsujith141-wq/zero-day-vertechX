"""Render the R01-R28 table into docs/TESTING.md between the MATRIX markers.

    python -m tests.render_matrix          # rewrite
    python -m tests.render_matrix --check  # exit 1 if stale
"""

import sys
from pathlib import Path

from tests.requirements_matrix import REQUIREMENTS

DOC = Path(__file__).resolve().parents[1] / "docs" / "TESTING.md"
BEGIN, END = "<!-- MATRIX:BEGIN -->", "<!-- MATRIX:END -->"


def render() -> str:
    rows = ["| ID | Requirement | Owner | Acceptance test | Status | Evidence |", "|---|---|---|---|---|---|"]
    for rid in sorted(REQUIREMENTS):
        r = REQUIREMENTS[rid]
        rows.append(f"| {rid} | {r['text']} | {r['owner']} | {r['test']} | **{r['status']}** | {r['evidence']} |")
    return "\n".join(rows)


def main(argv):
    text = DOC.read_text(encoding="utf-8")
    head, _, rest = text.partition(BEGIN)
    _, _, tail = rest.partition(END)
    new = f"{head}{BEGIN}\n{render()}\n{END}{tail}"
    if "--check" in argv:
        return 0 if new == text else 1
    DOC.write_text(new, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
