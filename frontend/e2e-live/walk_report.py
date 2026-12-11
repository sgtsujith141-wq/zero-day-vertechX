"""Render a walkthrough run ($LIVE_SHOTS/results.json from walkthrough.spec.ts) as a Markdown step table.

  python walk_report.py RESULTS_JSON > table.md

Only what the browser run recorded is printed: every row's PASS/FAIL comes from the spec's own assertions.
Results contain no secrets (the spec never records passwords, PINs or tokens).
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict


def esc(s: str) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def main(path: str) -> None:
    d = json.load(open(path))
    rows = d["rows"]
    print(f"Exam `{d['exam']}` · mode `{d['mode']}` · T = {d['t_local']} local = {d['t_utc']}\n")
    print("| Step | Role | URL | Action | Expected | Actual | Result | ms | Screenshot |")
    print("|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['step']} | {esc(r['role'])} | {esc(r['url'])} | {esc(r['action'])} | {esc(r['expected'])} | "
              f"{esc(r['actual'])[:220]} | **{r['status']}** | {r['ms']} | `{r['shot'].rsplit('/', 1)[-1]}` |")
    by = defaultdict(lambda: [0, 0])
    for r in rows:
        by[r["step"]][0 if r["status"] == "PASS" else 1] += 1
    print("\n| Step | PASS | FAIL |\n|---|---|---|")
    for k in sorted(by, key=lambda x: int(x)):
        print(f"| {k} | {by[k][0]} | {by[k][1]} |")
    net = d.get("net", [])
    exp = [n for n in net if n["expected"]]
    bad = [n for n in net if not n["expected"]]
    print(f"\nHTTP >= 400 / console errors recorded: {len(net)} ({len(exp)} declared as expected by their step, "
          f"{len(bad)} unexpected).")
    kinds = defaultdict(int)
    for n in exp:
        kinds[(n["step"], n["what"].split(" /")[0] + " " + "/".join(n["what"].split("/")[:5]))] += 1
    if kinds:
        print("\n| Step | Expected refusal (method + path prefix) | Count |\n|---|---|---|")
        for (st, w), c in sorted(kinds.items(), key=lambda x: (int(x[0][0]), x[0][1])):
            print(f"| {st} | `{esc(w)}` | {c} |")
    if bad:
        print("\nUnexpected:\n")
        for n in bad:
            print(f"- step {n['step']} [{n['role']}] `{esc(n['what'])}`")


if __name__ == "__main__":
    main(sys.argv[1])
