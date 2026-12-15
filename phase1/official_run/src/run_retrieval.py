"""Step 4.1 retrieval runs (and the 4.2 manual-wording sensitivity run).

For each embedding model (BGE-M3, Qwen3-Embedding-0.6B) and question, it computes:
  R1                   dense ranking of the 61 flat windows
  R2                   dense + BM25 full rankings -> RRF (k = 60) -> top 30 -> reranker
  R3-before-expansion  the R2 pipeline on the 83 section-bounded chunks
  R3                   the same ranking, filled with Auto-Merge
and fills the 900 / 1,500 / 3,000-token budgets (skip rule, chunks never cut).
Every ranking, the selection, skipped chunks, merges, tokens and scores are logged to
<root>/runs/<row>/<embedding model>/retrieval.jsonl, with config.json beside it.
Then <root>/results/results-table.md is written (results.py).

Main run (technician wording):   python -I phase1/official_run/src/run_retrieval.py
Sensitivity run (manual wording): python -I phase1/official_run/src/run_retrieval.py --wording manual
"""

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

import torch
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder, SentenceTransformer

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "src"))  # phase1/src: config, gold_tools, ceilings
from config import EMBEDDERS, PARSED_MD, RERANKERS, TOKENIZER, TRYOUT_DIR
from gold_tools import FROZEN_SHA_PREFIX, GOLD_JSONL, MANUAL_JSONL
from pipeline import (BUDGETS, CANDIDATES, ROWS, RRF_K, Manual, bm25_ranking, bm25_tokens, dense_ranking,
                      fill, load_questions, order, rrf, score)
from results import write_results

OFFICIAL_DIR = Path(__file__).resolve().parents[1]  # phase1/official_run: code, runs and results of this run
SENSITIVITY_ROOT = OFFICIAL_DIR / "sensitivity-manual-wording"


def provenance():
    git = lambda *a: subprocess.run(["git", *a], cwd=TRYOUT_DIR, capture_output=True, text=True).stdout.strip()
    return {
        "date": datetime.now().isoformat(timespec="seconds"),
        "git_commit": git("rev-parse", "HEAD"),
        "git_dirty": bool(git("status", "--porcelain", "--", "src", "gold", "data", "official_run/src")),  # inputs only
        "parsed_manual_sha256": hashlib.sha256(PARSED_MD.read_bytes()).hexdigest(),
        "packages": {p: version(p) for p in ("torch", "transformers", "sentence-transformers", "rank-bm25", "numpy")},
    }


def load_reranker(manual, questions):
    rr = RERANKERS["bge-reranker-v2-m3"]
    model = CrossEncoder(rr["repo"], revision=rr["revision"], device="cuda",
                         model_kwargs={"torch_dtype": torch.float16})
    # No (question, chunk) pair may be truncated by the cross-encoder.
    limit = model.max_seq_length or model.tokenizer.model_max_length
    longest = max(len(model.tokenizer(q["question"], manual.chunk_text(c))["input_ids"])
                  for q in questions for s in manual.sets.values() for c in s)
    assert longest <= limit, f"reranker would truncate: {longest} > {limit}"
    return model, {"repo": rr["repo"], "revision": rr["revision"], "max_length": limit, "longest_pair": longest}


def load_embedder(name, manual):
    cfg = EMBEDDERS[name]
    model = SentenceTransformer(cfg["repo"], revision=cfg["revision"], device="cuda",
                                model_kwargs={"torch_dtype": torch.float16})
    longest = max(len(model.tokenizer(manual.chunk_text(c))["input_ids"]) for s in manual.sets.values() for c in s)
    assert longest <= model.max_seq_length, f"{name} would truncate: {longest} > {model.max_seq_length}"
    return model, {"repo": cfg["repo"], "revision": cfg["revision"], "query_prompt": cfg["query_prompt"],
                   "max_seq_length": model.max_seq_length, "longest_chunk": longest}


def hybrid(manual, chunk_set, dense, bm25, question, reranker):
    """RRF over the full dense and BM25 rankings, cut at CANDIDATES, then reranked."""
    ids = manual.sets[chunk_set]
    fused = rrf([dense, bm25], ids)[:CANDIDATES]
    scores = reranker.predict([(question, manual.chunk_text(c)) for c in fused], batch_size=16)
    ranked = order(fused, scores)
    log = {"dense": dense, "bm25": bm25, "fused_top": fused,
           "reranked": [[c, round(float(s), 4)] for c, s in sorted(zip(fused, scores), key=lambda x: -x[1])]}
    return ranked, log


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wording", choices=["technician", "manual"], default="technician")
    args = ap.parse_args()
    main_run = args.wording == "technician"
    root = OFFICIAL_DIR if main_run else SENSITIVITY_ROOT
    questions = load_questions(GOLD_JSONL if main_run else MANUAL_JSONL)

    prov = provenance()
    assert prov["parsed_manual_sha256"].startswith(FROZEN_SHA_PREFIX), "parsed manual changed"
    manual = Manual()
    bm25 = {s: BM25Okapi([bm25_tokens(manual.chunk_text(c)) for c in ids]) for s, ids in manual.sets.items()}
    reranker, rr_info = load_reranker(manual, questions)

    for emb in EMBEDDERS:
        model, emb_info = load_embedder(emb, manual)
        chunk_emb = {s: model.encode([manual.chunk_text(c) for c in ids], normalize_embeddings=True, batch_size=16)
                     for s, ids in manual.sets.items()}
        q_emb = model.encode([q["question"] for q in questions], prompt=EMBEDDERS[emb]["query_prompt"],
                             normalize_embeddings=True)
        out = {row: [] for row in ROWS}
        for q, qv in zip(questions, q_emb):
            dense = {s: dense_ranking(ids, chunk_emb[s], qv) for s, ids in manual.sets.items()}
            lexical = {s: bm25_ranking(ids, bm25[s], q["question"]) for s, ids in manual.sets.items()}
            cache = {}
            for row, (chunk_set, retrieval, merge) in ROWS.items():
                if retrieval == "dense":
                    ranked, log = dense[chunk_set], {"dense": dense[chunk_set]}
                else:
                    if chunk_set not in cache:
                        cache[chunk_set] = hybrid(manual, chunk_set, dense[chunk_set], lexical[chunk_set],
                                                  q["question"], reranker)
                    ranked, log = cache[chunk_set]
                rec = {"id": q["id"], "type": q["type"], "question": q["question"], "rankings": log, "budgets": {}}
                for b in BUDGETS:
                    f = fill(manual.units, ranked, b, merge)
                    ranges = manual.ranges(f["selected"])
                    rec["budgets"][str(b)] = {**f, "ranges": ranges, "tokens": manual.tokens(f["selected"]),
                                              "score": score(q, ranges),
                                              "score_full_containment": score(q, ranges, 1.0)}
                out[row].append(rec)
        for row, recs in out.items():
            d = root / "runs" / row / emb
            d.mkdir(parents=True, exist_ok=True)
            (d / "retrieval.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs), encoding="utf-8")
            chunk_set, retrieval, merge = ROWS[row]
            cfg = {"row": row, "wording": args.wording, "chunks": chunk_set,
                   "n_chunks": len(manual.sets[chunk_set]), "chunk_tokens": 300, "overlap": 45,
                   "retrieval": retrieval, "auto_merge": merge, "budgets": BUDGETS, "embedding_model": emb_info,
                   "bm25": "rank_bm25.BM25Okapi, lowercase \\w+ tokens" if retrieval == "hybrid" else None,
                   "rrf_k": RRF_K if retrieval == "hybrid" else None,
                   "candidates": CANDIDATES if retrieval == "hybrid" else None,
                   "reranker": rr_info if retrieval == "hybrid" else None,
                   "token_ruler": TOKENIZER, "provenance": prov}
            (d / "config.json").write_text(json.dumps(cfg, indent=1), encoding="utf-8")
        del model
        torch.cuda.empty_cache()
        print(f"{emb}: {len(questions)} questions × {len(ROWS)} rows × {len(BUDGETS)} budgets written")

    if main_run:
        title, compare = "Results — retrieval, main run (technician wording)", None
    else:
        title = "Results — retrieval, sensitivity run (manual-vocabulary wording)"
        compare = OFFICIAL_DIR / "results" / "results.json"
        compare = compare if compare.exists() else None
        (root / "README.md").write_text(README, encoding="utf-8")
    print("wrote", write_results(manual, root, questions, title, prov, compare))


README = """# Sensitivity run: manual-vocabulary wording (plan Step 4.2)

Same retrieval as the main run (rows R1, R2, R3 before expansion and R3; both
embedding models; budgets 900 / 1,500 / 3,000 tokens; same chunks, fusion,
reranker and fill rule). Only the question file differs:
`gold/goulds-gold-set.manual-wording.jsonl`, the same 18 questions and fragments
worded in the manual's own vocabulary instead of a technician's.

No answers are generated and none are checked by hand. `results/results-table.md`
reports the same metrics as the main run plus the difference from it.
Kept apart from the main results; the main run is what is presented. Produced by
`official_run/src/run_retrieval.py --wording manual`.
"""


if __name__ == "__main__":
    main()
