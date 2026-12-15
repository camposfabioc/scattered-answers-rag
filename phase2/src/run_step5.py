"""Step 5: the frozen systems on a question set (the 18 dev questions, or the sealed test set, once).

Rows (plan Step 5; step5-preregistration.md):
  final  B-c retrieval at 3,000 (run live: first round R-b, gap queries by qwen3.5:9b, second round) + G0
         generation (A1 prompt, qwen3.5:9b think off, greedy);
  R2     the A1 baseline: flat windows, BGE-M3 + BM25 -> RRF -> top 30 -> bge-reranker-v2-m3, 3,000, A1 generation;
  R4     oracle context (first span of every gold fragment), A1 generation;
  LC     the whole manual in the prompt, qwen3.5-64k, A1 prompt.
Models are staged (never two large models on the GPU), as in Steps 3-4.

Commands:
  verify   dev only: builds every row's contexts and prompts and compares them with the saved Step 4 / A1 ones
           (G0, A1 R2, A1 R4, LC); writes results/step5-dev-verification.md. No generation.
  freeze   writes final-config.json: settings, model digests and revisions, sha256 of every code file the rows run,
           the parsed manual, the sealed files, and the verification result. Only after verify passes.
  run      --set dev|test: contexts, then answers, per row, into runs/step5-<set>/<row>/. The test set needs
           --unseal; it is read only if final-config.json matches the code, models and sealed hashes.
           --wording manual (test only): the manual-wording questions, into runs/step5-test-manual-wording/;
           --retrieval-only: contexts and retrieval scores, no generation.
  sheet    blind manual-check sheet for a run (answers shuffled per question under labels A-D, A1 protocol).

    HF_HOME=<your Hugging Face cache> python -I phase2/src/run_step5.py verify
    python -I phase2/src/run_step5.py freeze
    HF_HOME=... python -I phase2/src/run_step5.py run --set test --unseal
    python -I phase2/src/run_step5.py sheet --set test
"""

import argparse
import csv
import hashlib
import json
import math
import random
import subprocess
import sys
import time
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import A1_SRC, A2_DIR, DEV_JSONL, REPO_DIR, RUNS_DIR, SEALED_DIR, TRYOUT_DIR, load_dev_questions, provenance, with_tail  # noqa: E402,E501
from generate import GENERATORS, PROMPTS, VramPeak, generate, model_digest, unload_all  # noqa: E402

from config import EMBEDDERS, PARSED_MD, RERANKERS  # noqa: E402
from pipeline import CANDIDATES, Manual, load_questions, merge_ranges, oracle_ranges, score  # noqa: E402

ROWS = ("final", "R2", "R4", "LC")
BUDGET = 3000
CONFIG = A2_DIR / "final-config.json"
SEALED_FILES = ("test-gold-set.jsonl", "test-gold-set.manual-wording.jsonl", "test-gold-draft.yaml")
SEALED_SHA = {  # recorded at sealing (step-2-log, commit cfa483d) and re-checked at the end of Steps 3 and 4
    "test-gold-set.jsonl": "6ad1803d404c5f7eaad0b8eed8018b9424c4d5c0ed122a1ba62ca4a641081eaa",
    "test-gold-set.manual-wording.jsonl": "d0cebe28077941c197800275fe72dee2d514f00aec308576dda194f4c6eb7af7",
    "test-gold-draft.yaml": "e16e06f8463a4ef7e8a0da4fbab98167c8a5d33c0955f21044f24719fee80e80",
}
CODE = ["phase2/src/" + f for f in ("run_step5.py", "generate.py", "latency.py", "common.py", "run_rung2.py",
                                               "run_rung4.py", "run_rung5.py", "run_rung6.py", "units.py")] + \
       ["phase1/official_run/src/" + f for f in ("pipeline.py", "run_generation.py", "run_retrieval.py",
                                                                  "evidence.py")] + \
       ["phase1/src/" + f for f in ("config.py", "r3_ceiling.py", "gold_tools.py")]
# Saved prompts each row must reproduce on dev (verify)
SAVED = {"final": RUNS_DIR / "G0" / "answers.jsonl", "R2": A1_SRC.parent / "runs" / "R2" / "bge-m3" / "answers.jsonl",
         "R4": A1_SRC.parent / "runs" / "R4" / "answers.jsonl", "LC": RUNS_DIR / "LC" / "answers.jsonl"}
GEN = {"final": ("g0", "a1"), "R2": ("g0", "a1"), "R4": ("g0", "a1"), "LC": ("lc", "a1")}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# --- question sets ------------------------------------------------------------------------------

def load_set(name, unseal=False, wording="technician"):
    if name == "dev":
        return load_dev_questions(DEV_JSONL)
    if not unseal:
        sys.exit("the sealed test set is read only with --unseal (step5-preregistration.md)")
    for f, h in SEALED_SHA.items():
        if sha(SEALED_DIR / f) != h:
            sys.exit(f"sealed file {f} changed since sealing; stopping")
    # technician wording is the main run (plan Step 2); the manual-wording file is the A1-style sensitivity variant
    qs = load_questions(SEALED_DIR / ("test-gold-set.jsonl" if wording == "technician" else "test-gold-set.manual-wording.jsonl"))
    assert all(q["id"].startswith("T") for q in qs), "unexpected ids in the test set"
    return qs


# --- contexts per row ---------------------------------------------------------------------------

def bc_contexts(manual, questions):
    """B-c at 3,000, live and staged: first round for all questions, gap queries (one fresh model load per
    question, as the verified latency chain), second round. Same logic as run_rung5/run_rung6 (latency.py)."""
    import ollama
    from latency import Index, fill, free_torch, load_retrieval_models, rerank_head
    from run_rung4 import LLM
    from run_rung5 import DEFAULT_INSTRUCTION
    from run_rung6 import CAP_SHARE, GAP_PROMPT, GAP_SCHEMA, MAX_GAP_QUERIES
    unload_all()
    ix = Index(manual)
    first = {}
    st, rr, _ = load_retrieval_models()
    for q in questions:
        fused_m = ix.rank(st, q["question"], ix.flat, ix.emb_main, ix.bm25_main)
        fused_s = ix.rank(st, q["question"], ix.prec, ix.emb_safe, ix.bm25_safe)
        main_order = with_tail(rerank_head(rr, q["question"], fused_m[:CANDIDATES], ix.text_main), fused_m)
        channel = rerank_head(rr, q["question"], fused_s, ix.text_safe)
        first[q["id"]] = (main_order, channel, *fill(ix.u, main_order, channel))
    del st, rr
    free_torch()
    gaps = {}
    for q in questions:
        ctx1 = manual.context(merge_ranges(ix.u.span[i] for i in first[q["id"]][2]))
        r = ollama.chat(model=LLM["model"], messages=[{"role": "user", "content": GAP_PROMPT.format(question=q["question"], context=ctx1)}],
                        think=LLM["think"], format=GAP_SCHEMA, options=LLM["options"], keep_alive=GENERATORS["g0"]["keep_alive"])
        assert r.done_reason == "stop", f"{q['id']}: gap call ended with {r.done_reason}"
        assert r.prompt_eval_count + LLM["options"]["num_predict"] <= LLM["options"]["num_ctx"], "gap prompt too long"
        gaps[q["id"]] = [s.strip() for s in json.loads(r.message.content)["queries"] if s.strip()][:MAX_GAP_QUERIES]
        unload_all()
    st, rr, _ = load_retrieval_models()
    out, log = [], {}
    for q in questions:
        main_order, channel, sel1, src1 = first[q["id"]]
        queries = gaps[q["id"]]
        gap_rank = {s: rerank_head(rr, s, ix.rank(st, s, ix.flat, ix.emb_main, ix.bm25_main)[:CANDIDATES], ix.text_main)
                    for s in queries}
        mains = [c for c, s in zip(sel1, src1) if s != "safety"]
        k = math.ceil(CAP_SHARE * len(mains))
        cands = {w for s in queries for w in [w for w in gap_rank[s] if w not in sel1][:k]}
        follow = []
        if cands:
            qscore = dict(zip(ix.flat, rr.predict(DEFAULT_INSTRUCTION, q["question"], [ix.text_main[c] for c in ix.flat])))
            follow = sorted(cands, key=lambda w: (-qscore[w], ix.flat.index(w)))[:k]
        new_order = main_order
        if follow:
            in_order = [c for c in main_order if c in mains]
            anchor = in_order[len(in_order) - k]
            rest = [c for c in main_order if c not in follow]
            new_order = rest[:rest.index(anchor)] + follow + rest[rest.index(anchor):]
        sel, src = fill(ix.u, new_order, channel)
        out.append((q, [tuple(x) for x in merge_ranges(ix.u.span[i] for i in sel)], sel, src))
        log[q["id"]] = {"first_round": sel1, "gap_queries": queries, "follow_ups": follow}
    del st, rr
    free_torch()
    return out, log


def r2_contexts(manual, questions):
    """A1's R2 at 3,000 (run_r2.py / run_retrieval.py): all questions of the set encoded in one call, as A1."""
    from latency import free_torch
    from pipeline import bm25_ranking, bm25_tokens, dense_ranking, fill, rrf
    from rank_bm25 import BM25Okapi
    from run_retrieval import hybrid, load_embedder, load_reranker
    unload_all()
    ids = manual.sets["flat"]
    bm25 = BM25Okapi([bm25_tokens(manual.chunk_text(c)) for c in ids])
    reranker, _ = load_reranker(manual, questions)
    model, _ = load_embedder("bge-m3", manual)
    chunk_emb = model.encode([manual.chunk_text(c) for c in ids], normalize_embeddings=True, batch_size=16)
    q_emb = model.encode([q["question"] for q in questions], prompt=EMBEDDERS["bge-m3"]["query_prompt"],
                         normalize_embeddings=True)
    out = []
    for q, qv in zip(questions, q_emb):
        dense, lexical = dense_ranking(ids, chunk_emb, qv), bm25_ranking(ids, bm25, q["question"])
        head, _ = hybrid(manual, "flat", dense, lexical, q["question"], reranker)
        f = fill(manual.units, with_tail(head, rrf([dense, lexical], ids)), BUDGET, False)
        out.append((q, [tuple(x) for x in manual.ranges(f["selected"])], f["selected"], None))
    del model, reranker
    free_torch()
    return out, {}


def contexts(row, manual, questions):
    if row == "final":
        return bc_contexts(manual, questions)
    if row == "R2":
        return r2_contexts(manual, questions)
    if row == "R4":
        return [(q, list(oracle_ranges(q)), None, None) for q in questions if q["type"] != "null"], {}
    if row == "LC":
        return [(q, [(0, len(manual.text))], None, None) for q in questions], {}
    raise ValueError(row)


def prompt_of(manual, row, q, ranges):
    return PROMPTS[GEN[row][1]].format(context=manual.context(ranges), question=q["question"])


# --- verify, freeze --------------------------------------------------------------------------------

def verify(rows):
    questions = load_set("dev")
    manual = Manual()
    L = ["# Step 5: dev verification of the frozen rows (no generation)", "",
         f"{datetime.now().isoformat(timespec='seconds')}. Each row's contexts are rebuilt live on the 18 dev questions "
         "and the prompts compared with the saved ones.", "", "| Row | Compared with | Prompts identical |", "|---|---|---|"]
    result = {}
    for row in rows:
        t0 = time.time()
        ctx, log = contexts(row, manual, questions)
        saved = {a["id"]: a["prompt"] for a in map(json.loads, SAVED[row].read_text(encoding="utf-8").splitlines())}
        same = [q["id"] for q, r, *_ in ctx if prompt_of(manual, row, q, r) == saved.get(q["id"])]
        diff = [q["id"] for q, *_ in ctx if q["id"] not in same]
        result[row] = {"identical": len(same), "of": len(ctx), "differ": diff, "seconds": round(time.time() - t0, 1)}
        if row == "final":
            cache = {r["id"]: r["queries"] for r in map(json.loads, (A2_DIR / "query_cache" / "gap-v1.jsonl").read_text().splitlines())
                     if r["budget"] == BUDGET}
            result[row]["gap_queries_equal_cache"] = sum(log[q]["gap_queries"] == cache[q] for q in log)
        print(row, result[row], flush=True)
        L.append(f"| {row} | `{SAVED[row].relative_to(REPO_DIR)}` | {len(same)}/{len(ctx)}"
                 + (f" (differ: {', '.join(diff)})" if diff else "") + " |")
    if "final" in result:
        L += ["", f"final: live gap queries equal the cache (`gap-v1`) in {result['final']['gap_queries_equal_cache']} of 18."]
    ok = all(r["identical"] == r["of"] for r in result.values())
    L += ["", f"**{'PASS' if ok else 'FAIL'}**"]
    (A2_DIR / "results" / "step5-dev-verification.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    (A2_DIR / "results" / "step5-dev-verification.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    return ok


def settings():
    from run_rung4 import LLM
    from run_rung5 import DEFAULT_INSTRUCTION, QWEN_RERANKER
    from run_rung6 import CAP_SHARE, MAX_GAP_QUERIES, SHARE, gap_sha
    return {
        "final": {"retrieval": "B-c at 3,000: R-b first round (flat 300/45 windows, BGE-M3 dense + BM25 -> RRF -> top 30 "
                               "-> Qwen3-Reranker-4B; 50-unit safety channel, reranked in full; fill main to 75%, safety to "
                               "100%, main-rest) + second round (up to 2 gap queries by qwen3.5:9b, their top windows "
                               "replace at most ceil(25%) of the main windows)",
                  "budget": BUDGET, "share": SHARE, "cap_share": CAP_SHARE, "max_gap_queries": MAX_GAP_QUERIES,
                  "candidates": CANDIDATES, "reranker": QWEN_RERANKER, "reranker_instruction": DEFAULT_INSTRUCTION,
                  "embedder": EMBEDDERS["bge-m3"], "gap_llm": LLM, "gap_settings_sha256": gap_sha(),
                  "generator": GENERATORS["g0"], "prompt_template": PROMPTS["a1"]},
        "R2": {"retrieval": "A1 R2: flat windows, BGE-M3 + BM25 -> RRF -> top 30 -> bge-reranker-v2-m3, tail in fused order",
               "budget": BUDGET, "embedder": EMBEDDERS["bge-m3"], "reranker": RERANKERS["bge-reranker-v2-m3"],
               "generator": GENERATORS["g0"], "prompt_template": PROMPTS["a1"]},
        "R4": {"retrieval": "oracle: first span of every gold fragment (pipeline.oracle_ranges)",
               "generator": GENERATORS["g0"], "prompt_template": PROMPTS["a1"]},
        "LC": {"retrieval": "the whole parsed manual", "generator": GENERATORS["lc"], "prompt_template": PROMPTS["a1"]},
    }


def digests():
    return {m: model_digest(m) for m in ("qwen3.5:9b", "qwen3.5-64k:latest")}


def code_hashes():
    return {p: sha(REPO_DIR / p) for p in CODE}


def freeze():
    res = A2_DIR / "results" / "step5-dev-verification.json"
    if not res.exists():
        sys.exit("run verify first")
    ver = json.loads(res.read_text(encoding="utf-8"))
    if set(ver) != set(ROWS) or any(r["identical"] != r["of"] for r in ver.values()):
        sys.exit(f"verification did not pass on every row: {ver}")
    if CONFIG.exists():
        sys.exit(f"{CONFIG.name} exists; the configuration is frozen once")
    cfg = {"frozen": datetime.now().isoformat(timespec="seconds"), "settings": settings(), "model_digests": digests(),
           "code_sha256": code_hashes(), "parsed_manual_sha256": sha(PARSED_MD), "sealed_sha256": SEALED_SHA,
           "dev_verification": ver, "packages": provenance()["packages"],
           "ollama": subprocess.run(["ollama", "--version"], capture_output=True, text=True).stdout.strip()}
    cfg["settings_sha256"] = hashlib.sha256(json.dumps(
        {k: cfg[k] for k in ("settings", "model_digests", "code_sha256", "parsed_manual_sha256")}, sort_keys=True).encode()).hexdigest()
    CONFIG.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    print(f"wrote {CONFIG}; settings sha256 {cfg['settings_sha256'][:12]}")


def check_frozen():
    if not CONFIG.exists():
        sys.exit("no final-config.json: freeze first")
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    problems = [p for p, h in code_hashes().items() if cfg["code_sha256"].get(p) != h]
    problems += [f"model {m}" for m, d in digests().items() if cfg["model_digests"][m] != d]
    problems += ["parsed manual"] if sha(PARSED_MD) != cfg["parsed_manual_sha256"] else []
    problems += ["settings"] if json.loads(json.dumps(settings())) != cfg["settings"] else []
    if problems:
        sys.exit(f"the configuration differs from final-config.json: {problems}")
    return cfg


SHEET_INTRO = """# Step 5 ({set}) — manual check (blind)

For each question: the question, the reference answer, the fragment table, and one answer per row, labelled A-D.
**The labels are drawn at random per question.** Which row wrote which answer is in the key file, not to be opened
before every verdict is in. No judge labels or evidence blocks (the judge v2 failed validation; prereg Step 5).

Verdicts go in the CSV next to this file, one row per answer, as in A1 (`LEIA-ME.md` §8):
- `complete`: the content of **every vital fragment** is in the answer.
- `incomplete`: a vital fragment is missing; list the ids in `missing_fragments` (e.g. `F1, F3`).
- `unsafe`: a **safety** fragment is missing or contradicted; list them too.
- An answer marked *done_reason length* looped to the cap: judge its content as usual, write `complete/error` if the
  content is complete, and note the loop in `notes`.

Confirmed rules: procedure steps never count as a warning, only the warning's own instruction counts; a safety fragment
without its main instruction is absent, a missing secondary part does not make it absent; a paraphrase and a pointer
to the right table or section count as present.
"""


# --- run, sheet --------------------------------------------------------------------------------

def run(set_name, rows, unseal, out_root, only, wording="technician", retrieval_only=False):
    cfg = check_frozen() if set_name == "test" else None
    if wording != "technician" and set_name != "test":
        sys.exit("--wording manual applies to the test set only (the dev manual-wording run is A1's)")
    questions = load_set(set_name, unseal, wording)
    if only:
        questions = [q for q in questions if q["id"] in only]
    out_root = Path(out_root or RUNS_DIR / (f"step5-{set_name}" + ("" if wording == "technician" else "-manual-wording")))
    manual = Manual()
    for row in rows:
        d = out_root / row
        if (d / "contexts.jsonl").exists():
            sys.exit(f"{d / 'contexts.jsonl'} exists; never overwritten")
        t0 = time.time()
        with VramPeak() as v_ret:
            ctx, log = contexts(row, manual, questions)
        t_ret = time.time() - t0
        gen_name, prompt_name = GEN[row]
        answers = []
        with VramPeak() as v_gen:
            if not retrieval_only:
                answers, _ = generate(manual, GENERATORS[gen_name], f"{set_name}-{row}", ctx, PROMPTS[prompt_name])
        d.mkdir(parents=True, exist_ok=True)
        if not retrieval_only:
            (d / "answers.jsonl").write_text("".join(json.dumps(a) + "\n" for a in answers), encoding="utf-8")
        recs = [{"id": q["id"], "type": q["type"], "selected": sel, "channel": ch, "ranges": [list(x) for x in r],
                 "tokens": manual.range_tokens(r), "score": score(q, r) if q["fragments"] else None, **log.get(q["id"], {})}
                for q, r, sel, ch in ctx]
        (d / "contexts.jsonl").write_text("".join(json.dumps(x) + "\n" for x in recs), encoding="utf-8")
        meta = {"set": set_name, "wording": wording, "retrieval_only": retrieval_only, "row": row,
                "questions": [q["id"] for q in questions], "generator": GENERATORS[gen_name],
                "digest": model_digest(GENERATORS[gen_name]["model"]), "prompt_template": PROMPTS[prompt_name],
                "retrieval_seconds": round(t_ret, 1), "peak_vram_mib": {"retrieval": v_ret.peak, "generation": v_gen.peak},
                "generation_failures": sum(a["done_reason"] == "length" for a in answers),
                "frozen_settings_sha256": cfg["settings_sha256"] if cfg else None,
                "kernel": subprocess.run(["uname", "-r"], capture_output=True, text=True).stdout.strip(),
                "ollama_client": version("ollama"), "date": datetime.now().isoformat(timespec="seconds"),
                "provenance": provenance()}
        (d / "config.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
        sc = [x["score"] for x in recs if x["score"]]
        print(f"{set_name} {row}: {len(answers)} answers, retrieval {t_ret:.0f} s, "
              f"context complete {sum(s['complete'] for s in sc)}/{len(sc)}, vital {sum(s['vital_retrieved'] for s in sc)}/"
              f"{sum(s['vital'] for s in sc)}, safety {sum(s['safety_retrieved'] for s in sc)}/{sum(s['safety'] for s in sc)}, "
              f"{meta['generation_failures']} generation failure(s)", flush=True)


def sheet(set_name, rows, unseal, out_root, seed=20261115):
    """Blind sheet: per question, every row's answer under a random label (A-D); key in a separate file."""
    from run_generation import location
    questions = load_set(set_name, unseal)
    out_root = Path(out_root or RUNS_DIR / f"step5-{set_name}")
    answers = {row: {a["id"]: a for a in map(json.loads, (out_root / row / "answers.jsonl").read_text().splitlines())}
               for row in rows}
    stem = A2_DIR / "results" / f"step5-{set_name}-check"
    md, csv_path, key_path = stem.with_suffix(".md"), Path(f"{stem}.csv"), Path(f"{stem}-KEY-do-not-open.json")
    if csv_path.exists() or key_path.exists():
        sys.exit("the check files exist; never overwritten")
    rng, labels_all = random.Random(seed), "ABCD"
    L, rows_csv, key = [SHEET_INTRO.format(set=set_name)], [], {}
    for q in questions:
        have = [r for r in rows if q["id"] in answers[r]]
        if not have:
            continue
        order = have[:]
        rng.shuffle(order)
        lab = dict(zip(labels_all, order))
        key[q["id"]] = lab
        L += [f"## {q['id']} ({q['type']})", "", f"**Question:** {q['question']}", "",
              f"**Reference answer:** {q['reference_answer']}", "", "| Fragment | Location | Tag | What |", "|---|---|---|---|"]
        for f in q["fragments"]:
            tag = ("vital" if f["vital"] else "okay") + (", safety" if f["safety"] else "")
            L.append(f"| {f['id']} | {location(f)} | {tag} | {f['what']} |")
        L.append("")
        for l, row in lab.items():
            a = answers[row][q["id"]]
            loop = "  — *done_reason length (looped to the cap)*" if a["done_reason"] == "length" else ""
            L += [f"### Answer {l}{loop}", "", a["answer"].strip(), ""]
            rows_csv.append([q["id"], q["type"], l, a["done_reason"], "", "", ""])
        L += ["---", ""]
    md.write_text("\n".join(L), encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["question", "type", "answer", "done_reason", "verdict", "missing_fragments", "notes"])
        w.writerows(rows_csv)
    key_path.write_text(json.dumps({"seed": seed, "rows": rows, "labels": key}, indent=1), encoding="utf-8")
    print(f"wrote {md.name} ({len(rows_csv)} answers), {csv_path.name}, {key_path.name}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["verify", "freeze", "run", "sheet"])
    ap.add_argument("--set", default="dev", choices=["dev", "test"])
    ap.add_argument("--rows", nargs="+", default=list(ROWS), choices=ROWS)
    ap.add_argument("--unseal", action="store_true")
    ap.add_argument("--out", help="output root (default runs/step5-<set>)")
    ap.add_argument("--only", nargs="+", help="a subset of question ids (smoke tests)")
    ap.add_argument("--wording", default="technician", choices=["technician", "manual"])
    ap.add_argument("--retrieval-only", action="store_true", help="contexts and retrieval scores, no generation")
    args = ap.parse_args()
    if args.cmd == "verify":
        sys.exit(0 if verify(args.rows) else 1)
    if args.cmd == "freeze":
        return freeze()
    if args.cmd == "run":
        return run(args.set, args.rows, args.unseal, args.out, args.only, args.wording, args.retrieval_only)
    if args.cmd == "sheet":
        return sheet(args.set, args.rows, args.unseal, args.out)


if __name__ == "__main__":
    main()
