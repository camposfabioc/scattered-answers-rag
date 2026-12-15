"""Step 3 reproduction gate: R2 rebuilt from the A1 pieces, scored on the budget curve.

R2 = dense (BGE-M3) + BM25 full rankings -> RRF (k = 60) -> top 30 -> bge-reranker-v2-m3,
on the 61 flat 300/45 windows. For the curve, the 30 reranked chunks are followed by the
other 31 in fused order (tail rule, step-3-log 2026-11-08).

    python -I phase2/src/run_r2.py            # writes runs/R2/
    python -I phase2/src/run_r2.py --check    # also compares 900-3,000 with the A1 log
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import A1_SRC, BUDGETS, load_dev_questions, with_tail, write_run  # noqa: E402

import torch                                                                   # noqa: E402
from rank_bm25 import BM25Okapi                                                # noqa: E402

from config import EMBEDDERS, TOKENIZER                                        # noqa: E402
from pipeline import (CANDIDATES, RRF_K, Manual, bm25_ranking, bm25_tokens,    # noqa: E402
                      dense_ranking, fill, rrf, score)
from run_retrieval import hybrid, load_embedder, load_reranker                 # noqa: E402

A1_LOG = A1_SRC.parent / "runs" / "R2" / "bge-m3" / "retrieval.jsonl"
A1_BUDGETS = ("900", "1500", "3000")
EXACT = ("selected", "added", "merges", "ranges", "tokens", "score", "score_full_containment")


def run():
    questions = load_dev_questions()
    manual = Manual()
    ids = manual.sets["flat"]
    bm25 = BM25Okapi([bm25_tokens(manual.chunk_text(c)) for c in ids])
    reranker, rr_info = load_reranker(manual, questions)
    model, emb_info = load_embedder("bge-m3", manual)
    # Same encode calls as A1 (one call per chunk set, batch 16; all questions in one call).
    chunk_emb = model.encode([manual.chunk_text(c) for c in ids], normalize_embeddings=True, batch_size=16)
    q_emb = model.encode([q["question"] for q in questions], prompt=EMBEDDERS["bge-m3"]["query_prompt"],
                         normalize_embeddings=True)

    records = []
    for q, qv in zip(questions, q_emb):
        dense = dense_ranking(ids, chunk_emb, qv)
        lexical = bm25_ranking(ids, bm25, q["question"])
        head, log = hybrid(manual, "flat", dense, lexical, q["question"], reranker)
        ranked = with_tail(head, rrf([dense, lexical], ids))
        log["tail"] = ranked[len(head):]
        rec = {"id": q["id"], "type": q["type"], "question": q["question"], "rankings": log, "budgets": {}}
        for b in BUDGETS:
            f = fill(manual.units, ranked, b, False)
            ranges = manual.ranges(f["selected"])
            rec["budgets"][str(b)] = {**f, "ranges": [list(r) for r in ranges], "tokens": manual.tokens(f["selected"]),
                                      "score": score(q, ranges), "score_full_containment": score(q, ranges, 1.0)}
        records.append(rec)
    peak = round(torch.cuda.max_memory_reserved() / 2**30, 2)
    del model, reranker
    torch.cuda.empty_cache()

    cfg = {"row": "R2", "wording": "technician", "chunks": "flat", "n_chunks": len(ids), "chunk_tokens": 300,
           "overlap": 45, "retrieval": "hybrid", "budgets": BUDGETS, "embedding_model": emb_info,
           "bm25": "rank_bm25.BM25Okapi, lowercase \\w+ tokens", "rrf_k": RRF_K, "candidates": CANDIDATES,
           "tail": "after the reranked candidates, the rest in fused (RRF) order", "reranker": rr_info,
           "token_ruler": TOKENIZER, "timing": {"torch_peak_gib": peak}}
    return records, write_run("R2", records, cfg)


def check_a1(records):
    """Gate: per question, 900-3,000 identical to the A1 R2 log. Returns a list of differences."""
    # JSON round trip so tuples and lists compare alike.
    new = {r["id"]: r for r in json.loads(json.dumps(records))}
    old = [json.loads(line) for line in A1_LOG.read_text(encoding="utf-8").splitlines() if line.strip()]
    diffs = []
    if sorted(new) != sorted(r["id"] for r in old):
        diffs.append("question ids differ")
    for o in old:
        n = new.get(o["id"])
        if n is None:
            continue
        for k in ("dense", "bm25", "fused_top", "reranked"):
            if n["rankings"][k] != o["rankings"][k]:
                diffs.append(f"{o['id']} rankings.{k}")
        for b in A1_BUDGETS:
            nb, ob = n["budgets"][b], o["budgets"][b]
            diffs += [f"{o['id']} {b} {k}" for k in EXACT if nb[k] != ob[k]]
            if nb["skipped"][:len(ob["skipped"])] != ob["skipped"]:
                diffs.append(f"{o['id']} {b} skipped (prefix)")
    return diffs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="compare 900-3,000 with the A1 R2 log")
    args = ap.parse_args()
    records, out = run()
    print("wrote", out)
    if args.check:
        diffs = check_a1(records)
        print("GATE PASS: identical to A1 at 900/1,500/3,000 on all questions" if not diffs
              else f"GATE FAIL: {len(diffs)} differences\n" + "\n".join(diffs))
        sys.exit(1 if diffs else 0)


if __name__ == "__main__":
    main()
