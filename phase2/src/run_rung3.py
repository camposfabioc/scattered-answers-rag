"""Rung 3 [S]: hazard tags and section -> warning links on top of the incumbent R2 + safety channel at 25%.

Variants (step-3-log 2026-11-08): T (tags only), L (links only), T+L (default).
  T: the channel's retrieval text = warning text + "\nApplies to: " + tags (index_cache/tags-<tag>.jsonl).
  L: sections "in the context" = TOC subsections of which the main channel's first-pass selection
     covers >= 200 characters (or all, if shorter); warnings linked to them (index_cache/links-<tag>.jsonl)
     go first in the channel, in reranker order, then the rest.
Fill as rung 2: main to floor(B(1-s)), safety to B, main to B (A1 skip rule), s = 0.25.

Run only after the author's link audit (decision 4).

    python -I phase2/src/run_rung3.py [cache tag, default v1]
"""

import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BUDGETS, RUNS_DIR, A2_DIR, load_dev_questions, write_run  # noqa: E402
from run_rung2 import channel_units, combined_units, extend  # noqa: E402

import numpy as np  # noqa: E402
import torch  # noqa: E402
from rank_bm25 import BM25Okapi  # noqa: E402
from sentence_transformers import CrossEncoder, SentenceTransformer  # noqa: E402

from config import EMBEDDERS, RERANKERS, TOC_JSON, TOKENIZER  # noqa: E402
from pipeline import RRF_K, Manual, bm25_tokens, merge_ranges, order, rrf, score  # noqa: E402

SHARE = 0.25
MIN_SECTION_CHARS = 200
VARIANTS = {"T": (True, False), "L": (False, True), "T+L": (True, True)}  # row -> (tags, links); T+L default


def rank(texts, ids, questions):
    """Dense + BM25 -> RRF -> rerank all, as the rung 2 channel. Returns {qid: reranked [[id, score]]}, timing."""
    emb, rr = EMBEDDERS["bge-m3"], RERANKERS["bge-reranker-v2-m3"]
    model = SentenceTransformer(emb["repo"], revision=emb["revision"], device="cuda",
                                model_kwargs={"torch_dtype": torch.float16})
    reranker = CrossEncoder(rr["repo"], revision=rr["revision"], device="cuda",
                            model_kwargs={"torch_dtype": torch.float16})
    limit = reranker.max_seq_length or reranker.tokenizer.model_max_length
    assert max(len(reranker.tokenizer(q["question"], texts[i])["input_ids"]) for q in questions for i in ids) <= limit
    assert max(len(model.tokenizer(texts[i])["input_ids"]) for i in ids) <= model.max_seq_length
    unit_emb = model.encode([texts[i] for i in ids], normalize_embeddings=True, batch_size=16)
    bm25 = BM25Okapi([bm25_tokens(texts[i]) for i in ids])
    q_emb = model.encode([q["question"] for q in questions], normalize_embeddings=True)
    out, latency = {}, []
    for q, qv in zip(questions, q_emb):
        t0 = time.perf_counter()
        model.encode([q["question"]], normalize_embeddings=True)
        fused = rrf([order(ids, unit_emb @ qv), order(ids, bm25.get_scores(bm25_tokens(q["question"])))], ids)
        scores = reranker.predict([(q["question"], texts[i]) for i in fused], batch_size=16)
        latency.append(time.perf_counter() - t0)
        out[q["id"]] = [[c, round(float(s), 4)] for c, s in sorted(zip(fused, scores), key=lambda x: -x[1])]
    peak = round(torch.cuda.max_memory_reserved() / 2**30, 2)
    del model, reranker
    torch.cuda.empty_cache()
    return out, {"query_seconds_mean": round(float(np.mean(latency)), 3),
                 "query_seconds_max": round(max(latency), 3), "torch_peak_gib": peak}


def sections_in(ranges, sections):
    """TOC subsections of which the ranges cover >= MIN_SECTION_CHARS characters (or all of a shorter one)."""
    out = []
    for sid, (a, b) in sections.items():
        got = sum(max(0, min(b, y) - max(a, x)) for x, y in ranges)
        if got >= min(MIN_SECTION_CHARS, b - a):
            out.append(sid)
    return out


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("tag", nargs="?", default="v1")
    ap.add_argument("--drop-links-to", nargs="*", default=[],
                    help="diagnostic only: ignore links to these W IDs; rows get a '-no<W>' suffix and cannot be kept")
    args = ap.parse_args()
    tag, drop = args.tag, set(args.drop_links_to)
    cache = A2_DIR / "index_cache"
    questions = load_dev_questions()
    manual = Manual()
    toc = json.loads(TOC_JSON.read_text(encoding="utf-8"))
    offsets = manual.tok(manual.text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
    u, all_prec, _ = combined_units(manual, offsets, toc)
    # W IDs keep the 54-unit numbering of the LLM cache; the channel uses the 50 non-definition units.
    wid = {p: f"W{n:02d}" for n, p in enumerate(sorted(all_prec, key=lambda p: u.span[p][0]), 1)}
    pid = {w: p for p, w in wid.items()}
    prec = channel_units(manual, u, all_prec, toc)
    settings = json.loads((cache / f"settings-{tag}.json").read_text())
    tags = {r["id"]: r["tasks"] for r in map(json.loads, (cache / f"tags-{tag}.jsonl").read_text().splitlines())}
    links = {r["section"]: [pid[x["id"]] for x in r["links"] if pid[x["id"]] in prec and x["id"] not in drop]
             for r in map(json.loads, (cache / f"links-{tag}.jsonl").read_text().splitlines())}
    sections = {e["title"].split()[0]: (e["start"], e["end"]) for e in toc if e["level"] == 2}

    plain = {p: manual.text[slice(*u.span[p])] for p in prec}
    tagged = {p: plain[p] + "\nApplies to: " + "; ".join(tags[wid[p]]) for p in prec}
    ranked = {}
    ranked["plain"], t_plain = rank(plain, prec, questions)
    ranked["tagged"], t_tagged = rank(tagged, prec, questions)

    # Sanity: the plain channel ranking must equal the incumbent's (runs/S-25).
    s25 = {r["id"]: r for r in map(json.loads, (RUNS_DIR / "S-25" / "retrieval.jsonl").read_text().splitlines())}
    assert all(ranked["plain"][q] == s25[q]["rankings"]["safety_channel"]["reranked"] for q in s25), \
        "plain channel ranking differs from S-25"
    r2 = {r["id"]: r for r in map(json.loads, (RUNS_DIR / "R2" / "retrieval.jsonl").read_text().splitlines())}

    suffix = "".join(f"-no{w}" for w in sorted(drop))
    for row, (use_tags, use_links) in VARIANTS.items():
        if drop and not use_links:
            continue  # dropping links changes nothing without links
        row = row + suffix
        records = []
        for q in questions:
            main_ranked = [c for c, _ in r2[q["id"]]["rankings"]["reranked"]] + r2[q["id"]]["rankings"]["tail"]
            channel = [c for c, _ in ranked["tagged" if use_tags else "plain"][q["id"]]]
            rec = {"id": q["id"], "type": q["type"], "question": q["question"],
                   "rankings": {"safety_channel": ranked["tagged" if use_tags else "plain"][q["id"]]}, "budgets": {}}
            for b in BUDGETS:
                source = {}
                main_limit = math.floor(b * (1 - SHARE))
                sel = extend(u, [], main_ranked, main_limit, "main", source)
                in_ctx, linked = [], []
                order_b = channel
                if use_links:
                    in_ctx = sections_in(merge_ranges(u.span[i] for i in sel), sections)
                    linked = sorted({p for s in in_ctx for p in links.get(s, [])}, key=channel.index)
                    order_b = linked + [p for p in channel if p not in linked]
                sel = extend(u, sel, order_b, b, "safety", source)
                sel = extend(u, sel, main_ranked, b, "main-rest", source)
                ranges = merge_ranges(u.span[i] for i in sel)
                rec["budgets"][str(b)] = {
                    "selected": sel, "source": [source[i] for i in sel], "main_limit": main_limit,
                    "sections_in_context": in_ctx, "linked": [wid[p] for p in linked],
                    "safety_units": sum(source[i] == "safety" for i in sel), "ranges": [list(r) for r in ranges],
                    "tokens": u.tokens(sel), "score": score(q, ranges), "score_full_containment": score(q, ranges, 1.0)}
            records.append(rec)
        cfg = {"row": row, "rung": 3, "tags": use_tags, "links": use_links, "default": row == "T+L",
               "diagnostic": bool(drop), "dropped_links_to": sorted(drop),
               "share": SHARE, "min_section_chars": MIN_SECTION_CHARS, "index_cache": tag,
               "index_settings_sha256": settings["settings_sha256"], "index_model_digest": settings["model_digest"],
               "main_channel": "R2 ranking read from runs/R2/retrieval.jsonl",
               "fill": "main to floor(B(1-s)), safety (linked first if L) to B, main to B; A1 skip rule",
               "rrf_k": RRF_K, "budgets": BUDGETS, "token_ruler": TOKENIZER,
               "timing": t_tagged if use_tags else t_plain}
        print("wrote", write_run(row, records, cfg))


if __name__ == "__main__":
    main()
