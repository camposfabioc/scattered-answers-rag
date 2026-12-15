"""Step 4 (D1/D3): oracle ceilings for fixed-size chunking on the gold set.

For each chunk size and overlap, an exact integer program (scipy.milp) finds the
smallest set of chunks that makes each question complete (every vital fragment
retrieved under the >= 50% rule of ANNOTATION-PROTOCOL.md §5), and the best
fragment / safety recall reachable at k = 3, 5, 10. No retriever is run, so the
choice of chunk size is not tuned on the evaluation questions.

Also counts fragments with no span inside a single chunk ("cut" fragments).
Tokens are counted with the generator's tokenizer (config.TOKENIZER, plan D7).
`--ruler bge-m3` counts with the BGE-M3 tokenizer instead, as the first D3/D4
analysis did.

Run:  python -I phase1/src/chunk_ceiling.py [--ruler bge-m3]
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from transformers import AutoTokenizer

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import EMBEDDERS, PARSED_MD, TOKENIZER
from gold_tools import GOLD_JSONL

CONFIGS = [(256, 0), (300, 0), (384, 0), (512, 0), (256, 38), (300, 45), (512, 77)]
KS = (3, 5, 10)


def make_chunks(offsets, size, overlap):
    """[start, end) character ranges of token windows; the last window may be short."""
    out, i, n = [], 0, len(offsets)
    while True:
        j = min(i + size, n)
        out.append((offsets[i][0], offsets[j - 1][1]))
        if j == n:
            return out
        i += size - overlap


def covered(span, chosen):
    """True if the union of the chosen chunks covers >= 50% of the span's characters."""
    s, e = span["start"], span["end"]
    got, cur = 0, s
    for a, b in sorted((max(s, a), min(e, b)) for a, b in chosen if min(e, b) > max(s, a)):
        a = max(a, cur)
        if b > a:
            got, cur = got + b - a, b
    return got / (e - s) >= 0.5


def solve(chunks, frags, k=None, cost=None):
    """Variables x (chunks), z (spans), y (fragments). Returns (chosen chunk indices, fragments retrieved).

    k=None: cheapest set of chunks with every fragment retrieved; each chunk costs 1,
            or cost[i] if given (e.g. its size in tokens).
    k given: most fragments retrieved with at most k chunks.
    Coverage is summed per chunk, which overcounts when chunks overlap, so the
    returned fragment count is re-checked against the true union.
    """
    spans = [(fi, s) for fi, f in enumerate(frags) for s in f["spans"]]
    C, S, F = len(chunks), len(spans), len(frags)
    nv = C + S + F
    rows, lo, hi = [], [], []
    for si, (_, s) in enumerate(spans):
        row = np.zeros(nv)
        for ci, (a, b) in enumerate(chunks):
            row[ci] = max(0, min(s["end"], b) - max(s["start"], a))
        row[C + si] = -0.5 * (s["end"] - s["start"])
        rows.append(row); lo.append(0); hi.append(np.inf)
    for fi in range(F):  # a fragment counts if any of its spans does
        row = np.zeros(nv)
        row[C + S + fi] = 1
        for si, (fj, _) in enumerate(spans):
            if fj == fi:
                row[C + si] = -1
        rows.append(row); lo.append(-np.inf); hi.append(0)
    weights, cost = cost, np.zeros(nv)
    if k is None:
        cost[:C] = 1 if weights is None else weights
        lower = np.r_[np.zeros(C + S), np.ones(F)]
    else:
        row = np.zeros(nv)
        row[:C] = 1
        rows.append(row); lo.append(0); hi.append(k)
        cost[C + S:] = -1
        lower = np.zeros(nv)
    res = milp(cost, constraints=LinearConstraint(np.array(rows), lo, hi),
               integrality=np.ones(nv), bounds=Bounds(lower, np.ones(nv)))
    idx = [i for i in range(C) if res.x[i] > 0.5]
    chosen = [chunks[i] for i in idx]
    return idx, sum(any(covered(s, chosen) for s in f["spans"]) for f in frags)


def load_ruler(argv=None):
    """Tokenizer used to count tokens: the generator's (default) or BGE-M3's."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--ruler", choices=["generator", "bge-m3"], default="generator")
    m = TOKENIZER if ap.parse_args(argv).ruler == "generator" else EMBEDDERS["bge-m3"]
    return AutoTokenizer.from_pretrained(m["repo"], revision=m["revision"])


def main():
    text = PARSED_MD.read_text(encoding="utf-8")
    gold = [json.loads(line) for line in GOLD_JSONL.read_text(encoding="utf-8").splitlines()]
    tok = load_ruler()
    offsets = tok(text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]

    scat = [q for q in gold if q["type"] == "scattered"]
    ctrl = [q for q in gold if q["type"] == "control"]
    frags = [f for q in scat + ctrl for f in q["fragments"]]
    n_frag = len(frags)
    n_vital = sum(f["vital"] for f in frags)
    n_safe = sum(f["safety"] for f in frags)

    for size, ov in CONFIGS:
        chunks = make_chunks(offsets, size, ov)
        cut = [f for f in frags
               if not any(any(a <= s["start"] and s["end"] <= b for a, b in chunks) for s in f["spans"])]
        need = {q["id"]: len(solve(chunks, [f for f in q["fragments"] if f["vital"]])[0]) for q in scat + ctrl}
        print(f"\n== {size} tokens, overlap {ov}: {len(chunks)} chunks; fragments cut: "
              f"{len(cut)}/{n_frag} (vital {sum(f['vital'] for f in cut)}/{n_vital}, "
              f"safety {sum(f['safety'] for f in cut)}/{n_safe})")
        print("   chunks needed for complete: " + " ".join(f"{q}:{n}" for q, n in need.items()))
        for k in KS:
            fr = sum(solve(chunks, q["fragments"], k)[1] for q in scat + ctrl)
            sf = sum(solve(chunks, [f for f in q["fragments"] if f["safety"]], k)[1]
                     for q in scat + ctrl if any(f["safety"] for f in q["fragments"]))
            print(f"   k={k:>2}: complete scattered {sum(need[q['id']] <= k for q in scat)}/{len(scat)}, "
                  f"control {sum(need[q['id']] <= k for q in ctrl)}/{len(ctrl)} | "
                  f"fragment recall {fr / n_frag:.0%} | safety recall {sf / n_safe:.0%} | "
                  f"context {size * k} tokens ({size * k / len(offsets):.0%} of manual)")


if __name__ == "__main__":
    main()
