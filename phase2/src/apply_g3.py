"""Rung 3 G3: the verbatim complement, applied to saved answers (no LLM; step-4-log.md, approved 2026-11-10).

    python -I phase2/src/apply_g3.py SRC NEW --warnings approved|context

SRC is a generation run (runs/SRC/answers.jsonl). With --warnings approved, the list is the
warnings G1 approved for each question (runs/SRC/g1.jsonl: G1G3-a = G1-b + G3); with
--warnings context, it is every precaution unit in the question's context (G3-c = G0 + G3).
A warning is present when >= 60% of its content words occur in the answer; missing ones are
appended under a marked heading. Writes runs/NEW/answers.jsonl (the answer the judge reads,
the answer before G3, the appended warnings) and runs/NEW/generation-config.json (SRC's,
plus the G3 settings).
"""

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RUNS_DIR, provenance  # noqa: E402

from pipeline import Manual  # noqa: E402
from safety_blocks import G3_HEAD, g3, precaution_units, units_in_context, warning_text  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("new")
    ap.add_argument("--warnings", choices=["approved", "context"], required=True)
    args = ap.parse_args()
    src, new = RUNS_DIR / args.src, RUNS_DIR / args.new
    if (new / "answers.jsonl").exists():
        sys.exit(f"{new / 'answers.jsonl'} exists; use a new row name")
    answers = [json.loads(x) for x in (src / "answers.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    if args.warnings == "approved":
        checks = [json.loads(x) for x in (src / "g1.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        lists = {a["id"]: [c["warning"] for c in checks if c["id"] == a["id"] and c["approved"]] for a in answers}
    else:
        manual = Manual()
        units = precaution_units(manual)
        lists = {a["id"]: [warning_text(manual.text[slice(*units[p])]) for p in units_in_context(units, a["ranges"])]
                 for a in answers}
    out = []
    for a in answers:
        answer, added = g3(a["answer"], lists[a["id"]])
        out.append({**a, "answer_before_g3": a["answer"], "answer": answer,
                    "answer_sha256": hashlib.sha256(answer.encode()).hexdigest(),
                    "g3_checked": len(lists[a["id"]]), "g3_appended": added})
        print(f"{args.new} {a['id']}: {len(added)} of {len(lists[a['id']])} warnings appended")
    new.mkdir(parents=True, exist_ok=True)
    (new / "answers.jsonl").write_text("".join(json.dumps(a) + "\n" for a in out), encoding="utf-8")
    cfg = json.loads((src / "generation-config.json").read_text(encoding="utf-8"))
    cfg.update({"row": args.new, "g3": {"source_row": args.src, "warnings": args.warnings, "head": G3_HEAD,
                                         "rule": "present if >= 60% of content words in the answer (A1 copy rule)",
                                         "applied": datetime.now().isoformat(timespec="seconds"),
                                         "provenance": provenance()}})
    (new / "generation-config.json").write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    print(f"wrote {new / 'answers.jsonl'}; {sum(len(a['g3_appended']) for a in out)} warnings appended in all")


if __name__ == "__main__":
    main()
