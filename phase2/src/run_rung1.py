"""Rung 1 [I]: main index by element (variants I-a, I-b, I-c) and the diagnostic R2 reranking all 61 windows.

Every row: dense (BGE-M3) + BM25 full rankings over the retrieval texts -> RRF (k = 60)
-> bge-reranker-v2-m3 over every unit -> fill the budget curve with the A1 fill rule.
Writes runs/<row>/retrieval.jsonl (deterministic) and config.json (ceilings, latency,
provenance). See step-3-log.md, 2026-11-08.

    python -I phase2/src/run_rung1.py
"""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BUDGETS, load_dev_questions, write_run  # noqa: E402
from units import build_element_units  # noqa: E402

import numpy as np  # noqa: E402
import torch  # noqa: E402
from rank_bm25 import BM25Okapi  # noqa: E402
from sentence_transformers import CrossEncoder, SentenceTransformer  # noqa: E402

from chunk_ceiling import solve  # noqa: E402
from config import EMBEDDERS, RERANKERS, TOC_JSON, TOKENIZER  # noqa: E402
from pipeline import RRF_K, Manual, bm25_tokens, fill, merge_ranges, order, rrf, score  # noqa: E402

VARIANTS = {  # row -> (group size, section-path prefix); I-a is the default
    "I-a": (300, True),
    "I-b": (300, False),
    "I-c": (150, True),
}


class Index:
    """One row's units: the Units object (spans, token ruler), unit ids and retrieval texts."""

    def __init__(self, units, ids, rtext):
        self.units, self.ids, self.rtext = units, ids, rtext

    def ranges(self, sel):
        return merge_ranges(self.units.span[i] for i in sel)


def load_models(indexes, questions):
    emb, rr = EMBEDDERS["bge-m3"], RERANKERS["bge-reranker-v2-m3"]
    model = SentenceTransformer(emb["repo"], revision=emb["revision"], device="cuda",
                                model_kwargs={"torch_dtype": torch.float16})
    reranker = CrossEncoder(rr["repo"], revision=rr["revision"], device="cuda",
                            model_kwargs={"torch_dtype": torch.float16})
    texts = [t for ix in indexes for t in ix.rtext.values()]
    longest = max(len(model.tokenizer(t)["input_ids"]) for t in texts)
    assert longest <= model.max_seq_length, f"embedder would truncate: {longest}"
    limit = reranker.max_seq_length or reranker.tokenizer.model_max_length
    longest_pair = max(len(reranker.tokenizer(q["question"], t)["input_ids"]) for q in questions for t in texts)
    assert longest_pair <= limit, f"reranker would truncate: {longest_pair}"
    info = {"embedding_model": {"repo": emb["repo"], "revision": emb["revision"], "longest_text": longest},
            "reranker": {"repo": rr["repo"], "revision": rr["revision"], "max_length": limit,
                         "longest_pair": longest_pair}}
    return model, reranker, info


def ceiling(ix, q):
    """Perfect retriever (A1 rule): the cheapest unit set holding every vital fragment first, then the rest."""
    vital = [f for f in q["fragments"] if f["vital"]]
    need_i, _ = solve([ix.units.span[i] for i in ix.ids], vital, cost=[ix.units.tokens([i]) for i in ix.ids])
    need = [ix.ids[i] for i in need_i]
    ranked = need + [i for i in ix.ids if i not in need]
    return {"min_tokens": ix.units.tokens(need),
            "complete": {str(b): score(q, ix.ranges(fill(ix.units, ranked, b, False)["selected"]))["complete"]
                         for b in BUDGETS}}


def run_row(row, ix, questions, model, reranker):
    t0 = time.perf_counter()
    unit_emb = model.encode([ix.rtext[i] for i in ix.ids], normalize_embeddings=True, batch_size=16)
    bm25 = BM25Okapi([bm25_tokens(ix.rtext[i]) for i in ix.ids])
    index_seconds = time.perf_counter() - t0
    records, latency = [], []
    # Rankings use one encode call for all questions, as A1 did (fp16 padding can move scores);
    # latency still times a single-question encode.
    q_emb = model.encode([q["question"] for q in questions], normalize_embeddings=True)
    for q, qv in zip(questions, q_emb):
        t0 = time.perf_counter()
        model.encode([q["question"]], normalize_embeddings=True)
        dense = order(ix.ids, unit_emb @ qv)
        lexical = order(ix.ids, bm25.get_scores(bm25_tokens(q["question"])))
        fused = rrf([dense, lexical], ix.ids)
        scores = reranker.predict([(q["question"], ix.rtext[i]) for i in fused], batch_size=16)
        ranked = order(fused, scores)
        latency.append(time.perf_counter() - t0)
        log = {"dense": dense, "bm25": lexical, "fused": fused,
               "reranked": [[c, round(float(s), 4)] for c, s in sorted(zip(fused, scores), key=lambda x: -x[1])]}
        rec = {"id": q["id"], "type": q["type"], "question": q["question"], "rankings": log, "budgets": {}}
        for b in BUDGETS:
            f = fill(ix.units, ranked, b, False)
            ranges = ix.ranges(f["selected"])
            rec["budgets"][str(b)] = {**f, "ranges": [list(r) for r in ranges], "tokens": ix.units.tokens(f["selected"]),
                                      "score": score(q, ranges), "score_full_containment": score(q, ranges, 1.0)}
        records.append(rec)
    ceilings = {q["id"]: ceiling(ix, q) for q in questions if q["type"] != "null"}
    timing = {"index_seconds": round(index_seconds, 2), "query_seconds_mean": round(float(np.mean(latency)), 3),
              "query_seconds_max": round(max(latency), 3),
              "torch_peak_gib": round(torch.cuda.max_memory_reserved() / 2**30, 2)}
    return records, ceilings, timing


def main():
    questions = load_dev_questions()
    manual = Manual()
    toc = json.loads(TOC_JSON.read_text(encoding="utf-8"))
    offsets = manual.tok(manual.text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
    rows = {}
    for row, (size, prefix) in VARIANTS.items():
        u, ids, rtext, kind = build_element_units(manual.text, offsets, toc, size=size, prefix=prefix)
        rows[row] = (Index(u, ids, rtext), {"group_size": size, "prefix": prefix, "n_units": len(ids),
                                             "units_by_kind": {k: list(kind.values()).count(k) for k in sorted(set(kind.values()))},
                                             "units": {i: {"span": u.span[i], "kind": kind[i]} for i in ids}})
    flat = manual.sets["flat"]
    rows["R2-rerankall"] = (Index(manual.units, flat, {c: manual.chunk_text(c) for c in flat}),
                            {"chunks": "flat 300/45 windows", "n_units": len(flat), "diagnostic": True})

    model, reranker, info = load_models([ix for ix, _ in rows.values()], questions)
    for row, (ix, desc) in rows.items():
        records, ceilings, timing = run_row(row, ix, questions, model, reranker)
        cfg = {"row": row, "rung": 1, **desc, "retrieval": "dense + BM25 -> RRF -> rerank every unit",
               "rrf_k": RRF_K, "budgets": BUDGETS, **info, "token_ruler": TOKENIZER,
               "ceiling": ceilings, "timing": timing}
        print("wrote", write_run(row, records, cfg), timing)


if __name__ == "__main__":
    main()
