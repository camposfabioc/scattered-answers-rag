"""Shared pieces for the A2 Step 3 retrieval ladder.

Reuses the A1 code (phase1/official_run/src and phase1/src) instead
of rewriting it; only what Step 3 adds lives here:
  - the budget curve of the pre-registration (§9),
  - a question loader that refuses the sealed test set (§11),
  - the tail rule that lets a cut candidate list fill large budgets,
  - provenance that also covers this folder.
"""

import hashlib
import json
import subprocess
import sys
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

A2_DIR = Path(__file__).resolve().parents[1]                     # phase2/
REPO_DIR = A2_DIR.parent
TRYOUT_DIR = REPO_DIR / "phase1"
A1_SRC = TRYOUT_DIR / "official_run" / "src"
SEALED_DIR = A2_DIR / "gold"

sys.path.insert(0, str(A1_SRC))
sys.path.insert(1, str(TRYOUT_DIR / "src"))

from config import PARSED_MD                       # noqa: E402
from gold_tools import FROZEN_SHA_PREFIX, GOLD_JSONL  # noqa: E402
from pipeline import load_questions               # noqa: E402

DEV_JSONL = GOLD_JSONL                              # the 18 A1 questions, technician wording
BUDGETS = (900, 1500, 3000, 4500, 6000, 9000)       # prereg §9; 3,000 decides, 1,500 checks
DECIDING, CHECK = 3000, 1500
RUNS_DIR = A2_DIR / "runs"


def load_dev_questions(path=DEV_JSONL):
    """Load questions; the sealed test set is never read in Step 3 (prereg §11)."""
    p = Path(path).resolve()
    if p.is_relative_to(SEALED_DIR.resolve()):
        raise PermissionError(f"sealed test set: {p} may not be read in Step 3")
    return load_questions(p)


def with_tail(head, full_order):
    """A cut candidate list followed by every other chunk in `full_order` (step-3-log, tail rule)."""
    seen = set(head)
    return list(head) + [c for c in full_order if c not in seen]


def provenance():
    git = lambda *a: subprocess.run(["git", *a], cwd=REPO_DIR, capture_output=True, text=True).stdout.strip()
    inputs = ["phase2/src", "phase1/src", "phase1/gold",
              "phase1/data", "phase1/official_run/src"]
    sha = hashlib.sha256(PARSED_MD.read_bytes()).hexdigest()
    assert sha.startswith(FROZEN_SHA_PREFIX), "parsed manual changed"
    return {
        "git_commit": git("rev-parse", "HEAD"),
        "git_dirty": bool(git("status", "--porcelain", "--", *inputs)),
        "parsed_manual_sha256": sha,
        "packages": {p: version(p) for p in ("torch", "transformers", "sentence-transformers", "rank-bm25", "numpy")},
    }


def write_run(row, records, config):
    """runs/<row>/retrieval.jsonl (deterministic content) and config.json (with date and provenance)."""
    d = RUNS_DIR / row
    d.mkdir(parents=True, exist_ok=True)
    (d / "retrieval.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    config = {**config, "date": datetime.now().isoformat(timespec="seconds"), "provenance": provenance()}
    (d / "config.json").write_text(json.dumps(config, indent=1), encoding="utf-8")
    return d
