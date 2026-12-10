"""Run the independent R19-R24 GhostTrace acceptance benchmark and print/write measured metrics (JSON).

    .venv/bin/python scripts/ghosttrace_acceptance.py [--seed 2026] [--case-seed 7] [--reps 6] [--out FILE]

Synthetic only (GhostForge world + harness-built leaks with ground truth). Not real-world accuracy, not calibration.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.leak_intelligence import acceptance as A  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--case-seed", type=int, default=7)
    ap.add_argument("--reps", type=int, default=6)
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    t = time.perf_counter()
    w = A.build_world(a.seed)
    outcomes = A.run(w, A.make_cases(w, a.case_seed, a.reps))
    m = A.metrics(outcomes)
    result = {"synthetic": True, "world": {"questions": len(w.bank), "papers": len(w.papers),
                                           "centres": len(w.assignments), "generation_s": round(w.generation_s, 1),
                                           "seed": a.seed},
              "case_seed": a.case_seed, "reps": a.reps, "platform": platform.platform(),
              "python": platform.python_version(), "total_s": round(time.perf_counter() - t, 1), "metrics": m,
              "misclassified": [{"case": o.case.name, "expected": o.case.expected_class.value if o.case.expected_class else None,
                                 "got": o.source_class.value, "papers": o.papers[:3], "truth": list(o.case.source_papers)}
                                for o in outcomes if o.source_class != o.case.expected_class]}
    text = json.dumps(result, indent=2)
    print(text)
    if a.out:
        Path(a.out).write_text(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
