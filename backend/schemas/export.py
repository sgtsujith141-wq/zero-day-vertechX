"""Export JSON Schemas and example fixtures.

    python -m backend.schemas.export           # write files
    python -m backend.schemas.export --check   # exit 1 if files are stale
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from .common import SCHEMA_VERSION
from .examples import build_examples
from .models import CONTRACT_MODELS

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_DIR = ROOT / "backend" / "schemas" / "json"
FIXTURE_DIR = ROOT / "tests" / "fixtures"
MAJOR = SCHEMA_VERSION.split(".")[0]


def _dump(obj: object) -> str:
    return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def rendered_files() -> dict[Path, str]:
    files: dict[Path, str] = {}
    for name, model in CONTRACT_MODELS.items():
        schema = model.model_json_schema()
        schema["$id"] = f"ghost-paper/{name}.v{MAJOR}.json"
        schema["x-schema-version"] = SCHEMA_VERSION
        files[SCHEMA_DIR / f"{name}.v{MAJOR}.json"] = _dump(schema)
    for fname, inst in build_examples().items():
        files[FIXTURE_DIR / f"{fname}.json"] = _dump(inst.model_dump(mode="json"))
    return files


def main(argv: list[str]) -> int:
    check = "--check" in argv
    stale = []
    for path, text in rendered_files().items():
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                stale.append(path.relative_to(ROOT))
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    if check and stale:
        print("Stale generated files (run `python -m backend.schemas.export`):")
        for p in stale:
            print(f"  {p}")
        return 1
    print("schemas and fixtures " + ("up to date" if check else "written"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
