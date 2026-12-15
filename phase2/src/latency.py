"""Step 4: end-to-end latency of the final configuration, measured once (Step 3 closing note;
step4-preregistration.md §3 diagnostics: latency per question).

Final configuration = B-c retrieval at 3,000 tokens + G0 generation (A1 prompt, qwen3.5:9b, think off).
One question at a time, as a user would ask it, on the 16 GB GPU where the reranker (about 10 GB) and
the generator (about 9 GB) cannot be loaded together. Per question, the chain is:

  1. load BGE-M3 + Qwen3-Reranker-4B; first round (R-b): dense + BM25 -> RRF -> rerank the top 30 main
     windows and all 50 safety units -> S-25 fill at 3,000;
  2. unload them; load qwen3.5:9b; the gap prompt reads the first-round context and writes up to 2 queries;
  3. unload it; load BGE-M3 + the reranker again; each gap query runs the main channel; the original
     question scores all 61 windows (orders the candidates, as run_rung6 does); follow-ups; second S-25 fill;
  4. unload them; load qwen3.5:9b; generate the answer (D6d token checks as generate.py).

The index (embeddings of the 61 windows and 50 units, BM25) is built once and kept in memory; its build
time is reported separately (offline). Models are loaded and unloaded for real in every question, so the
swap cost is in the time. The first question of the process pays a cold page cache and CUDA start-up;
it is reported apart from questions 2-18.

The retrieval code is run_rung5 / run_rung6 logic for one question at a time. It is checked against the
saved runs/B-c at 3,000: the selected units must be equal (reported, not asserted: a single-query encode in
fp16 can differ from the batch encode the ladder used). Gap queries are checked against the cache.

    HF_HOME=<your Hugging Face cache> python -I phase2/src/latency.py [--only S01 ...] [--out PREFIX]

Writes PREFIX.jsonl (one record per question) and PREFIX.md (the summary); default results/step4-latency.
"""

import argparse
import gc
import json
import math
import statistics
import subprocess
import sys
import time
from importlib.metadata import version
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import A2_DIR, DEV_JSONL, RUNS_DIR, load_dev_questions, provenance, with_tail  # noqa: E402
from generate import GENERATORS, PROMPTS, VramPeak, chat, local_tokens, model_digest, unload_all  # noqa: E402
from run_rung2 import channel_units, combined_units, extend  # noqa: E402
from run_rung4 import CACHE, LLM  # noqa: E402
from run_rung5 import DEFAULT_INSTRUCTION, QwenReranker, load_st  # noqa: E402
from run_rung6 import CAP_SHARE, GAP_PROMPT, GAP_SCHEMA, MAX_GAP_QUERIES, SHARE, gap_sha  # noqa: E402

import ollama  # noqa: E402
import torch  # noqa: E402
from rank_bm25 import BM25Okapi  # noqa: E402

from config import TOC_JSON  # noqa: E402
from pipeline import CANDIDATES, Manual, bm25_tokens, merge_ranges, order, rrf  # noqa: E402

BUDGET = 3000
now = time.perf_counter


def free_torch():
    """Return the GPU memory of models the caller has just deleted (`del st, rr` in the caller's scope)."""
    gc.collect()
    torch.cuda.empty_cache()
    torch.cuda.synchronize()


class Index:
    """Offline part: units, embeddings and BM25 of the 61 main windows and the 50 safety units."""

    def __init__(self, manual):
        toc = json.loads(TOC_JSON.read_text(encoding="utf-8"))
        offsets = manual.tok(manual.text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
        self.u, all_prec, _ = combined_units(manual, offsets, toc)
        self.prec = channel_units(manual, self.u, all_prec, toc)
        self.flat = manual.sets["flat"]
        self.text_main = {c: manual.chunk_text(c) for c in self.flat}
        self.text_safe = {p: manual.text[slice(*self.u.span[p])] for p in self.prec}
        t0 = now()
        st = load_st("bge-m3")
        t_load = now() - t0
        t0 = now()
        self.emb_main = st.encode([self.text_main[c] for c in self.flat], normalize_embeddings=True, batch_size=16)
        self.emb_safe = st.encode([self.text_safe[p] for p in self.prec], normalize_embeddings=True, batch_size=16)
        self.bm25_main = BM25Okapi([bm25_tokens(self.text_main[c]) for c in self.flat])
        self.bm25_safe = BM25Okapi([bm25_tokens(self.text_safe[p]) for p in self.prec])
        self.build_seconds = {"model_load": round(t_load, 2), "encode_and_bm25": round(now() - t0, 2)}
        del st
        free_torch()

    def rank(self, st, query, ids, emb, bm25):
        qv = st.encode([query], normalize_embeddings=True)[0]
        return rrf([order(ids, emb @ qv), order(ids, bm25.get_scores(bm25_tokens(query)))], ids)


def load_retrieval_models():
    t0 = now()
    st = load_st("bge-m3")
    rr = QwenReranker()
    torch.cuda.synchronize()
    return st, rr, now() - t0


def rerank_head(rr, query, head, text):
    scores = rr.predict(DEFAULT_INSTRUCTION, query, [text[c] for c in head])
    return [c for c, _ in sorted(zip(head, scores), key=lambda x: -x[1])]


def fill(u, main_order, channel):
    source = {}
    sel = extend(u, [], main_order, math.floor(BUDGET * (1 - SHARE)), "main", source)
    sel = extend(u, sel, channel, BUDGET, "safety", source)
    sel = extend(u, sel, main_order, BUDGET, "main-rest", source)
    return sel, [source[i] for i in sel]


def ollama_stage(call):
    """Run one Ollama call; returns (response, wall seconds, load seconds reported by Ollama, share of the
    model in GPU memory right after the call: 1.0 = fully on the GPU)."""
    t0 = now()
    r = call()
    wall = now() - t0
    m = ollama.ps().models[0]
    return r, wall, (r.load_duration or 0) / 1e9, round(m.size_vram / m.size, 3)


def one_question(q, ix, manual, saved, cached_gap, g0, gen, template, first):
    rec = {"id": q["id"], "type": q["type"], "first_in_process": first}
    t_start = now()
    # --- stage 1: first round (R-b) --------------------------------------------------------
    with VramPeak() as v1:
        st, rr, rec["load_retrieval_1"] = load_retrieval_models()
        t0 = now()
        fused_m = ix.rank(st, q["question"], ix.flat, ix.emb_main, ix.bm25_main)
        fused_s = ix.rank(st, q["question"], ix.prec, ix.emb_safe, ix.bm25_safe)
        main_order = with_tail(rerank_head(rr, q["question"], fused_m[:CANDIDATES], ix.text_main), fused_m)
        channel = rerank_head(rr, q["question"], fused_s, ix.text_safe)
        sel1, src1 = fill(ix.u, main_order, channel)
        rec["retrieval_1"] = now() - t0
        t0 = now()
        del st, rr
        free_torch()
        rec["unload_retrieval_1"] = now() - t0
    rec["vram_stage1_mib"] = v1.peak
    ctx1 = manual.context(merge_ranges(ix.u.span[i] for i in sel1))
    # --- stage 2: gap queries (qwen3.5:9b) ---------------------------------------------------
    prompt = GAP_PROMPT.format(question=q["question"], context=ctx1)
    with VramPeak() as v2:
        r, wall, load, on_gpu = ollama_stage(lambda: ollama.chat(
            model=LLM["model"], messages=[{"role": "user", "content": prompt}], think=LLM["think"], format=GAP_SCHEMA,
            options=LLM["options"], keep_alive=gen["keep_alive"]))
        assert r.done_reason == "stop" and r.prompt_eval_count + LLM["options"]["num_predict"] <= LLM["options"]["num_ctx"]
        rec.update(gap_wall=wall, gap_load=load, gap_compute=wall - load, gap_output_tokens=r.eval_count,
                   gap_on_gpu=on_gpu)
        queries = [s.strip() for s in json.loads(r.message.content)["queries"] if s.strip()][:MAX_GAP_QUERIES]
        t0 = now()
        unload_all()
        rec["unload_llm_1"] = now() - t0
    rec["vram_stage2_mib"] = v2.peak
    rec["gap_queries_equal_cache"] = queries == cached_gap
    # --- stage 3: second round -------------------------------------------------------------
    with VramPeak() as v3:
        st, rr, rec["load_retrieval_2"] = load_retrieval_models()
        t0 = now()
        gap_rank = {s: rerank_head(rr, s, ix.rank(st, s, ix.flat, ix.emb_main, ix.bm25_main)[:CANDIDATES], ix.text_main)
                    for s in queries}
        mains = [c for c, s in zip(sel1, src1) if s != "safety"]
        k = math.ceil(CAP_SHARE * len(mains))
        cands = {w for s in queries for w in [w for w in gap_rank[s] if w not in sel1][:k]}
        if cands:   # run_rung6 scores every window against the question (manual order) to order the candidates
            qscore = dict(zip(ix.flat, rr.predict(DEFAULT_INSTRUCTION, q["question"], [ix.text_main[c] for c in ix.flat])))
            follow = sorted(cands, key=lambda w: (-qscore[w], ix.flat.index(w)))[:k]
        else:
            follow = []
        if follow:
            in_order = [c for c in main_order if c in mains]
            anchor = in_order[len(in_order) - k]
            rest = [c for c in main_order if c not in follow]
            new_order = rest[:rest.index(anchor)] + follow + rest[rest.index(anchor):]
        else:
            new_order = main_order
        sel, _ = fill(ix.u, new_order, channel)
        rec["retrieval_2"] = now() - t0
        t0 = now()
        del st, rr
        free_torch()
        rec["unload_retrieval_2"] = now() - t0
    rec["vram_stage3_mib"] = v3.peak
    ranges = merge_ranges(ix.u.span[i] for i in sel)
    rec["selection_equals_saved_B_c"] = sel == saved["selected"]
    rec["context_tokens"] = saved["tokens"] if rec["selection_equals_saved_B_c"] else manual.range_tokens(ranges)
    # --- stage 4: generation (G0) -----------------------------------------------------------
    gprompt = template.format(context=manual.context(ranges), question=q["question"])
    n = local_tokens(manual, gen, gprompt)
    assert n + gen["options"]["num_predict"] <= gen["options"]["num_ctx"], f"{q['id']}: prompt {n} too long (D6d)"
    with VramPeak() as v4:
        r, wall, load, on_gpu = ollama_stage(lambda: chat(gen, gprompt, gen["options"]))
        assert r.prompt_eval_count == n, f"{q['id']}: Ollama counted {r.prompt_eval_count}, local {n} (D6d)"
    rec["vram_stage4_mib"] = v4.peak
    rec.update(gen_wall=wall, gen_load=load, gen_compute=wall - load, gen_prompt_tokens=n, gen_on_gpu=on_gpu,
               gen_output_tokens=r.eval_count, gen_done_reason=r.done_reason,
               gen_prompt_eval=(r.prompt_eval_duration or 0) / 1e9, gen_decode=(r.eval_duration or 0) / 1e9)
    rec["answer_equals_G0"] = r.message.content == g0["answer"]
    rec["critical_path"] = now() - t_start          # the user's wait: question in, answer complete
    t0 = now()
    unload_all()                                    # frees the GPU for the next question; not on the user's wait
    rec["unload_llm_2"] = now() - t0
    rec["compute"] = rec["retrieval_1"] + rec["gap_compute"] + rec["retrieval_2"] + rec["gen_compute"]
    rec["swap"] = rec["critical_path"] - rec["compute"]
    return rec


def stats(vals):
    return {"mean": statistics.mean(vals), "median": statistics.median(vals), "min": min(vals), "max": max(vals)}


def summary(recs, index_build, meta):
    rest = [r for r in recs if not r["first_in_process"]]
    f = lambda x: f"{x:.2f}"
    row = lambda name, key, rs: (lambda s: f"| {name} | {f(s['mean'])} | {f(s['median'])} | {f(s['min'])} | {f(s['max'])} |")(
        stats([r[key] if isinstance(key, str) else key(r) for r in rs]))
    L = [f"# Step 4: end-to-end latency of the final configuration (B-c at {BUDGET} + G0)", "",
         f"{len(recs)} questions, one at a time, models loaded and unloaded for real. "
         f"GPU {meta['gpu']}, driver {meta['nvidia_driver']}, Ollama {meta['ollama_server']}, kernel {meta['kernel']}.", "",
         f"Offline index (built once, kept in memory): BGE-M3 load {index_build['model_load']} s, "
         f"encode 61 windows + 50 units and BM25 {index_build['encode_and_bm25']} s.", "",
         "## Where the time goes (seconds per question)", "",
         "| Stage | mean | median | min | max |", "|---|---|---|---|---|"]
    stages = [("1a. load BGE-M3 + reranker", "load_retrieval_1"), ("1b. first round (rank, rerank 30 + 50, fill)", "retrieval_1"),
              ("1c. unload them", "unload_retrieval_1"), ("2a. load qwen3.5:9b (Ollama)", "gap_load"),
              ("2b. gap queries (generate)", "gap_compute"), ("2c. unload it", "unload_llm_1"),
              ("3a. load BGE-M3 + reranker again", "load_retrieval_2"),
              ("3b. second round (gap queries, score 61 windows, fill)", "retrieval_2"), ("3c. unload them", "unload_retrieval_2"),
              ("4a. load qwen3.5:9b (Ollama)", "gen_load"), ("4b. answer (prompt + decode)", "gen_compute")]
    L += [row(n, k, recs) for n, k in stages]
    L += [row("**Total, the user's wait**", "critical_path", recs),
          row("of which model compute", "compute", recs), row("of which load, unload and swap", "swap", recs)]
    L += ["", f"First question of the process (cold page cache, CUDA start-up): {recs[0]['critical_path']:.1f} s "
          f"(loads: reranker stage {recs[0]['load_retrieval_1']:.1f} s, Ollama {recs[0]['gap_load']:.1f} s). "
          f"Questions 2-{len(recs)}: mean {statistics.mean(r['critical_path'] for r in rest):.1f} s, "
          f"median {statistics.median(r['critical_path'] for r in rest):.1f} s.", ""]
    loads = {k: statistics.mean(r[k] for r in rest) for k in ("load_retrieval_1", "load_retrieval_2", "gap_load", "gen_load")}
    comp = statistics.mean(r["compute"] for r in recs)
    stage_load_total = sum(loads.values())
    L += ["## Three ways to count it (questions 2-%d for the loads)" % len(recs), "",
          "| Way | seconds per question | Meaning |", "|---|---|---|",
          f"| One question at a time (measured) | {statistics.mean(r['critical_path'] for r in rest):.1f} | what one user waits, "
          "with the four model swaps |",
          f"| Compute only | {comp:.1f} | if every model stayed loaded (does not fit in 16 GB: the reranker takes about "
          f"{statistics.mean(r['vram_stage3_mib'] for r in recs) / 1024:.0f} GB and qwen3.5:9b about "
          f"{statistics.mean(r['vram_stage4_mib'] for r in recs) / 1024:.0f} GB) |",
          f"| Staged over a batch of 18 | {comp + stage_load_total / len(recs):.1f} | compute plus the four loads shared "
          "by 18 questions (derived from the measured means) |", "",
          "## Peak GPU memory (nvidia-smi, whole GPU, MiB; sampled every 0.5 s)", "",
          "| Stage | max over questions |", "|---|---|"]
    L += [f"| {n} | {max(r[k] for r in recs)} |" for n, k in
          [("1 retrieval models", "vram_stage1_mib"), ("2 gap LLM", "vram_stage2_mib"),
           ("3 retrieval models", "vram_stage3_mib"), ("4 generator", "vram_stage4_mib")]]
    L += ["", "## Answer length and checks", "",
          f"- Generation: median {statistics.median(r['gen_output_tokens'] for r in recs):.0f} output tokens, "
          f"prompts {min(r['gen_prompt_tokens'] for r in recs)}-{max(r['gen_prompt_tokens'] for r in recs)} tokens, "
          f"{sum(r['gen_done_reason'] != 'stop' for r in recs)} generation failure(s) (done_reason length).",
          f"- Ollama model fully in GPU memory: gap stage {sum(r['gap_on_gpu'] == 1.0 for r in recs)} of {len(recs)}, "
          f"generation stage {sum(r['gen_on_gpu'] == 1.0 for r in recs)} of {len(recs)}.",
          f"- Live selection equals the saved B-c at {BUDGET}: {sum(r['selection_equals_saved_B_c'] for r in recs)} of {len(recs)}.",
          f"- Live gap queries equal the cache (`gap-v1`): {sum(r['gap_queries_equal_cache'] for r in recs)} of {len(recs)}.",
          f"- Answer byte-identical to G0's: {sum(r['answer_equals_G0'] for r in recs)} of {len(recs)}.",
          f"- Reference: G0's generation alone took {meta['g0_seconds_mean']:.1f} s per question (the model already loaded)."]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="+")
    ap.add_argument("--out", default=str(A2_DIR / "results" / "step4-latency"))
    args = ap.parse_args()
    out = Path(args.out)
    if out.with_suffix(".jsonl").exists():
        sys.exit(f"{out.with_suffix('.jsonl')} exists; use another --out")
    assert json.loads((CACHE / "gap-settings-v1.json").read_text())["settings_sha256"] == gap_sha(), "gap settings changed"
    questions = [q for q in load_dev_questions(DEV_JSONL) if not args.only or q["id"] in args.only]
    saved = {r["id"]: r["budgets"][str(BUDGET)] for r in map(json.loads, (RUNS_DIR / "B-c" / "retrieval.jsonl").read_text().splitlines())}
    cached = {r["id"]: r["queries"] for r in map(json.loads, (CACHE / "gap-v1.jsonl").read_text().splitlines()) if r["budget"] == BUDGET}
    g0 = {a["id"]: a for a in map(json.loads, (RUNS_DIR / "G0" / "answers.jsonl").read_text().splitlines())}
    gen, template = GENERATORS["g0"], PROMPTS["a1"]
    manual = Manual()
    unload_all()
    ix = Index(manual)
    print("index built", ix.build_seconds, flush=True)
    recs = []
    for n, q in enumerate(questions):
        rec = one_question(q, ix, manual, saved[q["id"]], cached[q["id"]], g0[q["id"]], gen, template, first=(n == 0))
        recs.append(rec)
        print(f"{q['id']}: {rec['critical_path']:.1f} s (compute {rec['compute']:.1f}, swap {rec['swap']:.1f}); "
              f"selection==B-c {rec['selection_equals_saved_B_c']}, gap==cache {rec['gap_queries_equal_cache']}, "
              f"answer==G0 {rec['answer_equals_G0']}", flush=True)
    meta = {"gpu": subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                                  capture_output=True, text=True).stdout.strip(),
            "nvidia_driver": subprocess.run(["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
                                            capture_output=True, text=True).stdout.strip(),
            "ollama_server": subprocess.run(["ollama", "--version"], capture_output=True, text=True).stdout.strip(),
            "kernel": subprocess.run(["uname", "-r"], capture_output=True, text=True).stdout.strip(),
            "g0_seconds_mean": statistics.mean(a["seconds"] for a in g0.values())}
    out.with_suffix(".jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs), encoding="utf-8")
    md = summary(recs, ix.build_seconds, meta)
    md += (f"\n*Run:* generator `{gen['model']}` digest {model_digest(gen['model'])[:12]}, torch {version('torch')}, "
           f"ollama client {version('ollama')}, git `{provenance()['git_commit'][:7]}`.\n")
    out.with_suffix(".md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
