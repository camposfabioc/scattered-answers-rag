"""Rung 2 [S]: safety channel with a reserved share of the budget, on top of R2 (step-3-log 2026-11-08).

Main channel: R2's ranking (30 reranked windows + tail), read from runs/R2/retrieval.jsonl.
Safety channel: 50 precaution units (42 Table 1 rows + 8 WARNING/CAUTION/NOTICE blocks; the 4 §1.3
'Definitions' blocks are excluded, step-3-log 2026-11-09),
ranked by BGE-M3 dense + BM25 -> RRF -> bge-reranker-v2-m3 over all of them.
Fill per budget B and share s, A1 skip rule throughout:
  1. main channel up to floor(B * (1 - s));
  2. safety channel up to B (text already selected costs nothing: the budget counts the union);
  3. main channel continues up to B.

    python -I phase2/src/run_rung2.py
"""

import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BUDGETS, RUNS_DIR, load_dev_questions, write_run  # noqa: E402
from units import build_element_units  # noqa: E402

import numpy as np  # noqa: E402
import torch  # noqa: E402
from rank_bm25 import BM25Okapi  # noqa: E402
from sentence_transformers import CrossEncoder, SentenceTransformer  # noqa: E402

from config import EMBEDDERS, RERANKERS, TOC_JSON, TOKENIZER  # noqa: E402
from pipeline import RRF_K, Manual, bm25_tokens, merge_ranges, order, rrf, score  # noqa: E402
from r3_ceiling import Units  # noqa: E402

SHARES = {"S-15": 0.15, "S-25": 0.25, "S-35": 0.35}  # S-25 is the default (prereg §7)
PRECAUTION_KINDS = ("row", "notice")


def extend(units, sel, ranked, limit, tag, source):
    """A1 fill rule from a starting selection: add each unit whose union stays within `limit`."""
    sel = list(sel)
    for c in ranked:
        if c in sel or units.tokens(sel + [c]) > limit:
            continue
        sel.append(c)
        source[c] = tag
    return sel


def combined_units(manual, offsets, toc):
    """One Units object holding R2's flat windows and the precaution units, on the same token ruler."""
    u = Units(offsets)
    for c in manual.sets["flat"]:
        u.add(c, *manual.units.span[c])
    eu, eids, _, kind = build_element_units(manual.text, offsets, toc, size=300, prefix=False)
    prec = []
    for i in eids:
        if kind[i] in PRECAUTION_KINDS:
            pid = "P" + i[1:]
            u.add(pid, *eu.span[i])
            prec.append(pid)
    return u, prec, {p: kind["E" + p[1:]] for p in prec}


def definition_units(manual, u, prec, toc):
    """Precaution units under the §1.3 "Definitions" heading: symbol definitions, not warnings (step-3-log 2026-11-09).

    Structural rule: from the "Definitions" heading to the end of the TOC subsection that holds it.
    """
    start = manual.text.index("#### **Definitions**")
    end = next(e["end"] for e in toc if e["level"] == 2 and e["start"] <= start < e["end"])
    out = [p for p in prec if start <= u.span[p][0] < end]
    assert len(out) == 4, out
    return out


def channel_units(manual, u, prec, toc):
    """The safety channel's units: the precaution units without the symbol definitions (50)."""
    drop = set(definition_units(manual, u, prec, toc))
    return [p for p in prec if p not in drop]


def rank_channel(manual, u, prec, questions):
    emb, rr = EMBEDDERS["bge-m3"], RERANKERS["bge-reranker-v2-m3"]
    model = SentenceTransformer(emb["repo"], revision=emb["revision"], device="cuda",
                                model_kwargs={"torch_dtype": torch.float16})
    reranker = CrossEncoder(rr["repo"], revision=rr["revision"], device="cuda",
                            model_kwargs={"torch_dtype": torch.float16})
    text = {p: manual.text[slice(*u.span[p])] for p in prec}
    limit = reranker.max_seq_length or reranker.tokenizer.model_max_length
    longest_pair = max(len(reranker.tokenizer(q["question"], t)["input_ids"]) for q in questions for t in text.values())
    assert longest_pair <= limit, f"reranker would truncate: {longest_pair}"
    assert max(len(model.tokenizer(t)["input_ids"]) for t in text.values()) <= model.max_seq_length

    t0 = time.perf_counter()
    unit_emb = model.encode([text[p] for p in prec], normalize_embeddings=True, batch_size=16)
    bm25 = BM25Okapi([bm25_tokens(text[p]) for p in prec])
    index_seconds = time.perf_counter() - t0
    q_emb = model.encode([q["question"] for q in questions], normalize_embeddings=True)
    rankings, latency = {}, []
    for q, qv in zip(questions, q_emb):
        t0 = time.perf_counter()
        model.encode([q["question"]], normalize_embeddings=True)  # timed only; rankings use the batch encode
        dense = order(prec, unit_emb @ qv)
        lexical = order(prec, bm25.get_scores(bm25_tokens(q["question"])))
        fused = rrf([dense, lexical], prec)
        scores = reranker.predict([(q["question"], text[p]) for p in fused], batch_size=16)
        latency.append(time.perf_counter() - t0)
        rankings[q["id"]] = {"dense": dense, "bm25": lexical, "fused": fused,
                             "reranked": [[c, round(float(s), 4)] for c, s in
                                          sorted(zip(fused, scores), key=lambda x: -x[1])]}
    peak = round(torch.cuda.max_memory_reserved() / 2**30, 2)
    del model, reranker
    torch.cuda.empty_cache()
    info = {"embedding_model": {"repo": emb["repo"], "revision": emb["revision"]},
            "reranker": {"repo": rr["repo"], "revision": rr["revision"], "max_length": limit,
                         "longest_pair": longest_pair}}
    timing = {"channel_index_seconds": round(index_seconds, 2),
              "channel_query_seconds_mean": round(float(np.mean(latency)), 3),
              "channel_query_seconds_max": round(max(latency), 3), "torch_peak_gib": peak}
    return rankings, info, timing


def main():
    questions = load_dev_questions()
    manual = Manual()
    toc = json.loads(TOC_JSON.read_text(encoding="utf-8"))
    offsets = manual.tok(manual.text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
    u, all_prec, pkind = combined_units(manual, offsets, toc)
    assert len(all_prec) == 54, len(all_prec)
    excluded = definition_units(manual, u, all_prec, toc)
    prec = channel_units(manual, u, all_prec, toc)
    assert len(prec) == 50, len(prec)

    r2 = {r["id"]: r for r in map(json.loads, (RUNS_DIR / "R2" / "retrieval.jsonl").read_text().splitlines())}
    r2_cfg = json.loads((RUNS_DIR / "R2" / "config.json").read_text())
    channel, info, timing = rank_channel(manual, u, prec, questions)

    for row, share in SHARES.items():
        records = []
        for q in questions:
            main_ranked = [c for c, _ in r2[q["id"]]["rankings"]["reranked"]] + r2[q["id"]]["rankings"]["tail"]
            safe_ranked = [c for c, _ in channel[q["id"]]["reranked"]]
            rec = {"id": q["id"], "type": q["type"], "question": q["question"],
                   "rankings": {"safety_channel": channel[q["id"]]}, "budgets": {}}
            for b in BUDGETS:
                source = {}
                main_limit = math.floor(b * (1 - share))
                sel = extend(u, [], main_ranked, main_limit, "main", source)
                main_tokens = u.tokens(sel)
                sel = extend(u, sel, safe_ranked, b, "safety", source)
                safety_free = [p for p in sel if source[p] == "safety" and
                               u.tokens([x for x in sel if x != p]) == u.tokens(sel)]
                sel = extend(u, sel, main_ranked, b, "main-rest", source)
                ranges = merge_ranges(u.span[i] for i in sel)
                rec["budgets"][str(b)] = {
                    "selected": sel, "source": [source[i] for i in sel], "main_limit": main_limit,
                    "main_tokens": main_tokens, "safety_units": sum(source[i] == "safety" for i in sel),
                    "safety_units_free": len(safety_free), "ranges": [list(r) for r in ranges],
                    "tokens": u.tokens(sel), "score": score(q, ranges), "score_full_containment": score(q, ranges, 1.0)}
            records.append(rec)
        cfg = {"row": row, "rung": 2, "share": share, "default": row == "S-25",
               "main_channel": "R2 ranking read from runs/R2/retrieval.jsonl (gate-checked)",
               "safety_channel": {"n_units": len(prec), "excluded_definitions": excluded, "by_kind": {k: sum(pkind[p] == k for p in prec) for k in PRECAUTION_KINDS},
                                  "units": {p: {"span": u.span[p], "kind": pkind[p]} for p in prec},
                                  "retrieval": "dense + BM25 -> RRF -> rerank all, manual text only"},
               "fill": "main to floor(B(1-s)), safety to B, main to B; A1 skip rule",
               "rrf_k": RRF_K, "budgets": BUDGETS, **info, "token_ruler": TOKENIZER,
               "timing": {**timing, "query_seconds_mean": timing["channel_query_seconds_mean"],
                          "query_seconds_max": timing["channel_query_seconds_max"],
                          "query_seconds_note": "safety channel only; the main channel adds R2's ranking time "
                                                "(not timed; R2-rerankall, which reranks 61 instead of 30, took 0.22 s)"},
               "r2_provenance": r2_cfg.get("provenance")}
        print("wrote", write_run(row, records, cfg))
    print(timing)


if __name__ == "__main__":
    main()
