"""Rung 6 design diagnostic (prereg §10.5): explicit cross-references inside R-b's context at 3,000.

No model run: reads runs/R-b. A reference is "<x.y Title> on page N", "Section x.y" or "Table N" (a table
caption "Table N:" is not a reference). For each question: the references in the selected main windows,
their distinct target sections, and which targets are not yet in the context (>= 200 characters of the
section, or all of a shorter one, as in rung 3).

    python -I phase2/src/diag_rung6_refs.py   # writes results/rung6-diag-refs.md
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import A2_DIR, DECIDING  # noqa: E402

from config import TOC_JSON  # noqa: E402
from pipeline import Manual  # noqa: E402

REF = re.compile(r"\b(\d\.\d{1,2}) [A-Z][^.\n]{2,80}? on page \d+|Section (\d\.\d{1,2})|Table (\d)\b")


def refs_in(text):
    out = []
    for x in REF.finditer(text):
        if x.group(3) and text[x.end():x.end() + 1] == ":":
            continue  # caption
        out.append(x.group(1) or x.group(2) or f"Table {x.group(3)}")
    return out


def main():
    m = Manual()
    toc = json.loads(TOC_JSON.read_text(encoding="utf-8"))
    sec = {e["title"].split()[0]: (e["start"], e["end"]) for e in toc if e["level"] == 2}
    recs = [json.loads(x) for x in (A2_DIR / "runs" / "R-b" / "retrieval.jsonl").read_text().splitlines()]
    L = ["# Rung 6 design diagnostic: cross-references in R-b's context at 3,000", "",
         "No model run. References found in the selected main windows; a target is 'in context' when the "
         "context holds ≥ 200 characters of that section (or all of a shorter one).", "",
         "| Question | Main windows | References | Distinct targets | Targets not in context |", "|---|---|---|---|---|"]
    total, targets_all = 0, Counter()
    for r in recs:
        b = r["budgets"][str(DECIDING)]
        mains = [c for c, s in zip(b["selected"], b["source"]) if s != "safety"]
        refs = [t for c in mains for t in refs_in(m.chunk_text(c))]
        total += len(refs)
        targets_all.update(set(refs))
        ranges = b["ranges"]

        def in_ctx(t):
            if t.startswith("Table"):
                return None
            a, e = sec[t]
            got = sum(max(0, min(e, y) - max(a, x)) for x, y in ranges)
            return got >= min(200, e - a)
        missing = sorted(t for t in set(refs) if not in_ctx(t))
        L.append(f"| {r['id']} | {len(mains)} | {len(refs)} | {', '.join(sorted(set(refs))) or '–'} | "
                 f"{', '.join(missing) or '–'} |")
    L += ["", f"Total: {total} references in 18 questions. Questions citing each target: "
          + ", ".join(f"§{t} {n}" if not t.startswith("Table") else f"{t} {n}" for t, n in targets_all.most_common()) + ".",
          "", "The 'Refer to Table 3' (§7.6) and 'Refer to Table 4' (§7.7 step 25, §7.8) sentences are not in any "
          "selected window at 3,000."]
    path = A2_DIR / "results" / "rung6-diag-refs.md"
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
