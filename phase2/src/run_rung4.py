"""Rung 4 [Q]: facet decomposition + per-facet rerank in the main channel, on top of S-25.

Variants (step-3-log 2026-11-09; plan "Degrau 4 [Q]"):
  Q-a (default): 3 fixed facets (procedure, parts_tools, values) + the original question, round-robin merge;
  Q-b: the same sub-queries, RRF merge (k = 60) of the per-query rankings;
  Q-c: up to 4 free sub-queries + the original question, round-robin merge.
Each query (sub-query or original) runs R2's method on its own: BGE-M3 dense + BM25 over the 61 flat
windows -> RRF -> top 30 -> bge-reranker-v2-m3 scoring against *that query*, then the tail in RRF order.
The original question's list is R2's (asserted). The merged order replaces R2's in the main channel;
the safety channel is S-25's, unchanged. Fill as rung 2: main to floor(0.75 B), safety to B, main to B.

The LLM (qwen3.5:9b, thinking off, the generator's deterministic options) sees only the question:
no table of contents (wording B, chosen by the author 2026-11-09), never the gold. Its outputs are cached in phase2/query_cache/.

    python -I phase2/src/run_rung4.py show             # print both prompts (for the author to read)
    python -I phase2/src/run_rung4.py smoke "<text>"   # one call on a non-dev question (plumbing)
    python -I phase2/src/run_rung4.py decompose v1     # 18 dev questions x 2 prompts (no overwrite)
    python -I phase2/src/run_rung4.py run v1           # retrieval, merge, fill -> runs/Q-a, Q-b, Q-c
"""

import hashlib
import json
import math
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import A2_DIR, BUDGETS, RUNS_DIR, load_dev_questions, with_tail, write_run  # noqa: E402

from config import EMBEDDERS, GENERATOR, TOC_JSON, TOKENIZER  # noqa: E402
from pipeline import (CANDIDATES, RRF_K, Manual, bm25_tokens, merge_ranges, order, rrf,  # noqa: E402
                      score)

CACHE = A2_DIR / "query_cache"
SHARE = 0.25
LLM = {"model": GENERATOR["model"], "digest": "6488c96fa5fa", "think": GENERATOR["think"],
       "options": GENERATOR["options"]}
FACETS = ("procedure", "parts_tools", "values")
MAX_FREE = 4
VARIANTS = {"Q-a": ("facets", "round-robin"), "Q-b": ("facets", "rrf"), "Q-c": ("free", "round-robin")}
DEFAULT = "Q-a"

FACET_PROMPT = """You are helping a search engine find every passage of an industrial pump's installation, operation and maintenance manual that a technician needs to answer a question. The search works best with short, specific queries, so rewrite the question as one search query for each of these aspects:

- procedure: the steps of the work the technician has to do;
- parts_tools: the parts, tools and materials the work involves;
- values: the numbers the work needs, such as clearances, settings, torques, temperatures, quantities or tables of values.

Each query describes what the manual must contain to answer the question, in 5 to 20 words, using the terms a pump manual would use. If an aspect does not apply to the question, write "none". Safety warnings are searched separately: do not write queries about them. Do not answer the question.

Question:
{question}

Answer in JSON: {{"procedure": "...", "parts_tools": "...", "values": "..."}}"""

FREE_PROMPT = """You are helping a search engine find every passage of an industrial pump's installation, operation and maintenance manual that a technician needs to answer a question. The search works best with short, specific queries, so rewrite the question as up to four search queries. Each query looks for a different piece of information that a complete answer needs; the queries are keyword-rich and independent of each other.

Each query describes what the manual must contain to answer the question, in 5 to 20 words, using the terms a pump manual would use. Write fewer than four queries if fewer are needed. Safety warnings are searched separately: do not write queries about them. Do not answer the question.

Question:
{question}

Answer in JSON: {{"queries": ["...", "..."]}}"""

SCHEMAS = {
    "facets": {"type": "object", "properties": {f: {"type": "string"} for f in FACETS}, "required": list(FACETS)},
    "free": {"type": "object", "properties": {"queries": {"type": "array", "items": {"type": "string"}}},
             "required": ["queries"]},
}
PROMPTS = {"facets": FACET_PROMPT, "free": FREE_PROMPT}


def settings_sha():
    blob = json.dumps({"llm": LLM, "facet": FACET_PROMPT, "free": FREE_PROMPT, "max_free": MAX_FREE},
                      sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def subqueries(kind, answer):
    """Sub-queries from the parsed answer: facets in fixed order without 'none'; free ones capped at MAX_FREE."""
    if kind == "facets":
        return [answer[f].strip() for f in FACETS if answer[f].strip().strip(".").lower() not in ("none", "")]
    return [q.strip() for q in answer["queries"] if q.strip()][:MAX_FREE]


class GpuPeak:
    """Peak `nvidia-smi` memory.used (MiB) while the block runs (prereg §5.3)."""

    def __enter__(self):
        self.peak, self._stop = 0, threading.Event()
        self._t = threading.Thread(target=self._poll, daemon=True)
        self._t.start()
        return self

    def _poll(self):
        while not self._stop.is_set():
            out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True).stdout.split()
            if out:
                self.peak = max(self.peak, int(out[0]))
            self._stop.wait(0.2)

    def __exit__(self, *exc):
        self._stop.set()
        self._t.join()


def call(prompt, schema):
    import ollama
    t = time.perf_counter()
    r = ollama.chat(model=LLM["model"], messages=[{"role": "user", "content": prompt}], think=LLM["think"],
                    format=schema, options=LLM["options"], keep_alive=GENERATOR["keep_alive"])
    if r.done_reason != "stop":
        raise RuntimeError(f"LLM call ended with done_reason={r.done_reason}")
    return json.loads(r.message.content), {"prompt_eval_count": r.prompt_eval_count, "eval_count": r.eval_count,
                                           "seconds": round(time.perf_counter() - t, 2)}


def check_model():
    import ollama
    digest = next(m.digest for m in ollama.list().models if m.model == LLM["model"])
    assert digest.startswith(LLM["digest"]), f"{LLM['model']} digest {digest[:12]} != {LLM['digest']}"
    ollama.generate(model=LLM["model"], keep_alive=0)  # start from a freshly loaded model
    return digest


def decompose(tag):
    CACHE.mkdir(exist_ok=True)
    out = CACHE / f"decomp-{tag}.jsonl"
    if out.exists():
        sys.exit(f"{tag}: cache exists; use a new tag")
    digest = check_model()
    rows = []
    with GpuPeak() as gpu:
        for q in load_dev_questions():
            rec = {"id": q["id"], "type": q["type"], "question": q["question"]}
            for kind in ("facets", "free"):
                ans, meta = call(PROMPTS[kind].format(question=q["question"]), SCHEMAS[kind])
                rec[kind] = {"answer": ans, "subqueries": subqueries(kind, ans), **meta}
            rows.append(rec)
            print(q["id"], rec["facets"]["subqueries"], "|", rec["free"]["subqueries"], flush=True)
    import ollama
    ollama.generate(model=LLM["model"], keep_alive=0)  # unload before retrieval (staged, §5.3)
    out.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    meta = {"tag": tag, "settings_sha256": settings_sha(), "model_digest": digest, "llm": LLM,
            "nvidia_smi_peak_mib": gpu.peak}
    (CACHE / f"settings-{tag}.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print("wrote", out, "| GPU peak", gpu.peak, "MiB")


def round_robin(lists):
    merged, seen = [], set()
    for i in range(max(len(x) for x in lists)):
        for lst in lists:
            if i < len(lst) and lst[i] not in seen:
                merged.append(lst[i])
                seen.add(lst[i])
    return merged


def run(tag):
    import numpy as np
    import torch
    from rank_bm25 import BM25Okapi
    from run_retrieval import load_embedder, load_reranker
    from run_rung2 import combined_units, extend
    from r3_ceiling import Units  # noqa: F401  (combined_units builds on it)

    settings = json.loads((CACHE / f"settings-{tag}.json").read_text())
    assert settings["settings_sha256"] == settings_sha(), "prompts or LLM settings changed since decomposition"
    decomp = {r["id"]: r for r in map(json.loads, (CACHE / f"decomp-{tag}.jsonl").read_text().splitlines())}
    questions = load_dev_questions()
    manual = Manual()
    toc = json.loads(TOC_JSON.read_text(encoding="utf-8"))
    offsets = manual.tok(manual.text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
    u, _, _ = combined_units(manual, offsets, toc)
    ids = manual.sets["flat"]
    r2 = {r["id"]: r for r in map(json.loads, (RUNS_DIR / "R2" / "retrieval.jsonl").read_text().splitlines())}
    s25 = {r["id"]: r for r in map(json.loads, (RUNS_DIR / "S-25" / "retrieval.jsonl").read_text().splitlines())}

    # Every sub-query of every question, ranked once.
    subs = sorted({s for r in decomp.values() for k in ("facets", "free") for s in r[k]["subqueries"]})
    with GpuPeak() as gpu:
        reranker, rr_info = load_reranker(manual, questions)
        limit = rr_info["max_length"]
        longest = max(len(reranker.tokenizer(s, manual.chunk_text(c))["input_ids"]) for s in subs for c in ids)
        assert longest <= limit, f"reranker would truncate a sub-query pair: {longest} > {limit}"
        model, emb_info = load_embedder("bge-m3", manual)
        chunk_emb = model.encode([manual.chunk_text(c) for c in ids], normalize_embeddings=True, batch_size=16)
        bm25 = BM25Okapi([bm25_tokens(manual.chunk_text(c)) for c in ids])
        # Original questions: same encode call as R2, so their lists must equal R2's (asserted below).
        q_emb = model.encode([q["question"] for q in questions], prompt=EMBEDDERS["bge-m3"]["query_prompt"],
                             normalize_embeddings=True)
        s_emb = model.encode(subs, prompt=EMBEDDERS["bge-m3"]["query_prompt"], normalize_embeddings=True)

        def ranking(text, vec):
            dense = order(ids, chunk_emb @ vec)
            lexical = order(ids, bm25.get_scores(bm25_tokens(text)))
            fused = rrf([dense, lexical], ids)
            head = fused[:CANDIDATES]
            scores = reranker.predict([(text, manual.chunk_text(c)) for c in head], batch_size=16)
            reranked = [[c, round(float(s), 4)] for c, s in sorted(zip(head, scores), key=lambda x: -x[1])]
            return [c for c, _ in reranked], with_tail([c for c, _ in reranked], fused), reranked

        orig = {}
        for q, qv in zip(questions, q_emb):
            head, full, _ = ranking(q["question"], qv)
            assert full == [c for c, _ in r2[q["id"]]["rankings"]["reranked"]] + r2[q["id"]]["rankings"]["tail"], \
                f"{q['id']}: original-question list differs from R2"
            orig[q["id"]] = full
        sub_rank, latency = {}, []
        for s, sv in zip(subs, s_emb):
            t0 = time.perf_counter()
            model.encode([s], normalize_embeddings=True)  # timed only; rankings use the batch encode
            _, full, reranked = ranking(s, sv)
            latency.append(time.perf_counter() - t0)
            sub_rank[s] = {"full": full, "reranked": reranked}
        torch_peak = round(torch.cuda.max_memory_reserved() / 2**30, 2)
        del model, reranker
        torch.cuda.empty_cache()

    # Sanity: S-25's main channel order reproduces S-25's selection at every budget.
    for q in questions:
        for b in BUDGETS:
            src = {}
            sel = extend(u, [], orig[q["id"]], math.floor(b * (1 - SHARE)), "main", src)
            sel = extend(u, sel, [c for c, _ in s25[q["id"]]["rankings"]["safety_channel"]["reranked"]], b, "safety", src)
            sel = extend(u, sel, orig[q["id"]], b, "main-rest", src)
            assert sel == s25[q["id"]]["budgets"][str(b)]["selected"], f"{q['id']} {b}: fill differs from S-25"

    for row, (kind, merge) in VARIANTS.items():
        records = []
        for q in questions:
            d = decomp[q["id"]][kind]
            lists = [orig[q["id"]]] + [sub_rank[s]["full"] for s in d["subqueries"]]
            main_ranked = round_robin(lists) if merge == "round-robin" else rrf(lists, ids)
            assert sorted(main_ranked) == sorted(ids)
            channel = [c for c, _ in s25[q["id"]]["rankings"]["safety_channel"]["reranked"]]
            rec = {"id": q["id"], "type": q["type"], "question": q["question"],
                   "rankings": {"subqueries": d["subqueries"], "llm_seconds": d["seconds"],
                                "per_query": {s: sub_rank[s]["reranked"] for s in d["subqueries"]},
                                "main": main_ranked, "safety_channel": s25[q["id"]]["rankings"]["safety_channel"]},
                   "budgets": {}}
            for b in BUDGETS:
                source = {}
                main_limit = math.floor(b * (1 - SHARE))
                sel = extend(u, [], main_ranked, main_limit, "main", source)
                main_tokens = u.tokens(sel)
                sel = extend(u, sel, channel, b, "safety", source)
                sel = extend(u, sel, main_ranked, b, "main-rest", source)
                ranges = merge_ranges(u.span[i] for i in sel)
                rec["budgets"][str(b)] = {
                    "selected": sel, "source": [source[i] for i in sel], "main_limit": main_limit,
                    "main_tokens": main_tokens, "safety_units": sum(source[i] == "safety" for i in sel),
                    "ranges": [list(r) for r in ranges], "tokens": u.tokens(sel),
                    "score": score(q, ranges), "score_full_containment": score(q, ranges, 1.0)}
            records.append(rec)
        llm_s = [decomp[q["id"]][kind]["seconds"] for q in questions]
        cfg = {"row": row, "rung": 4, "default": row == DEFAULT, "subqueries": kind, "merge": merge,
               "share": SHARE, "query_cache": tag, "query_settings_sha256": settings["settings_sha256"],
               "llm": LLM, "llm_model_digest": settings["model_digest"], "facets": FACETS, "max_free": MAX_FREE,
               "main_channel": "per-query R2 method (top 30 reranked against the query, tail in RRF order); "
                               "original question list = R2's (asserted)",
               "safety_channel": "S-25's, read from runs/S-25/retrieval.jsonl",
               "fill": "main to floor(B(1-s)), safety to B, main to B; A1 skip rule",
               "rrf_k": RRF_K, "candidates": CANDIDATES, "budgets": BUDGETS, "embedding_model": emb_info,
               "reranker": {**rr_info, "longest_subquery_pair": longest}, "token_ruler": TOKENIZER,
               "timing": {"llm_seconds_mean": round(float(np.mean(llm_s)), 2), "llm_seconds_max": max(llm_s),
                          "subquery_rank_seconds_mean": round(float(np.mean(latency)), 3),
                          "query_seconds_mean": round(float(np.mean(llm_s)) + float(np.mean(latency))
                                                      * (1 + np.mean([len(decomp[q["id"]][kind]["subqueries"])
                                                                      for q in questions])), 2),
                          "query_seconds_note": "LLM call + (1 + n sub-queries) x mean per-query ranking time",
                          "torch_peak_gib": torch_peak, "nvidia_smi_peak_mib_retrieval": gpu.peak,
                          "nvidia_smi_peak_mib_llm": settings["nvidia_smi_peak_mib"]}}
        print("wrote", write_run(row, records, cfg))


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "show"
    if cmd == "show":
        print(f"settings sha {settings_sha()[:12]}\n")
        for kind in ("facets", "free"):
            print("=" * 30, f"{kind.upper()} PROMPT ({'Q-a, Q-b' if kind == 'facets' else 'Q-c'})", "=" * 30)
            print(PROMPTS[kind], "\n")
    elif cmd == "smoke":
        check_model()
        for kind in ("facets", "free"):
            ans, meta = call(PROMPTS[kind].format(question=sys.argv[2]), SCHEMAS[kind])
            print(kind, json.dumps(ans), "->", subqueries(kind, ans), meta)
    elif cmd == "decompose":
        decompose(sys.argv[2] if len(sys.argv) > 2 else "v1")
    elif cmd == "run":
        sys.path.insert(0, str(A2_DIR.parent / "phase1" / "official_run" / "src"))
        run(sys.argv[2] if len(sys.argv) > 2 else "v1")


if __name__ == "__main__":
    main()
