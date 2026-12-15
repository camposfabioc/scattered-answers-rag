"""Rung 6 [B]: a bounded second round on top of R-b (step-3-log 2026-11-09; plan "Degrau 6 [B]").

First round = R-b at each budget (runs/R-b). The second round makes follow-up windows (flat 300-token
windows of the main channel), not yet selected, ranked by the Qwen3-Reranker-4B score against the original
question (R-b's main instruction = model card default). The top k = ceil(25% of the first-round main
windows) are inserted in R-b's main order just before the last k first-round main windows, and the S-25
fill runs again (main to floor(0.75 B), R-b's safety channel to B, main to B). Variants:
  B-a (default): explicit cross-references in the first-round main windows, 1 hop;
  B-b: B-a + numbered-list continuation (next window holds step n + 1);
  B-c: up to 2 gap queries by qwen3.5:9b reading R-b's context at that budget; each query runs R-b's main
       channel (BGE-M3 dense + BM25 -> RRF -> top 30 -> Qwen3-Reranker against the query) and gives its
       top k windows not yet selected.
With no follow-up the fill equals R-b's selection (asserted). Run with HF_HOME=<your Hugging Face cache>.

    python -I phase2/src/run_rung6.py show      # print the B-c prompt
    python -I phase2/src/run_rung6.py gap v1    # B-c LLM calls, cached (no overwrite)
    python -I phase2/src/run_rung6.py run v1    # writes runs/B-a, B-b, B-c
"""

import gc
import hashlib
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BUDGETS, RUNS_DIR, load_dev_questions, write_run  # noqa: E402
from run_rung2 import combined_units, extend  # noqa: E402
from run_rung4 import CACHE, LLM, GpuPeak, call, check_model, settings_sha as rung4_sha  # noqa: E402,F401
from run_rung5 import DEFAULT_INSTRUCTION, QWEN_RERANKER, QwenReranker, load_st  # noqa: E402

import torch  # noqa: E402
from rank_bm25 import BM25Okapi  # noqa: E402

from config import TOC_JSON, TOKENIZER  # noqa: E402
from pipeline import CANDIDATES, RRF_K, Manual, bm25_tokens, merge_ranges, order, rrf, score  # noqa: E402

SHARE, CAP_SHARE, MAX_GAP_QUERIES = 0.25, 0.25, 2
VARIANTS = {"B-a": ("refs",), "B-b": ("refs", "continuation"), "B-c": ("gap",)}
DEFAULT = "B-a"
SECTION_REF = re.compile(r"\b(\d\.\d{1,2}) [A-Z][^.\n]{2,80}? on page \d+|\bSection (\d\.\d{1,2})\b")
TABLE_REF = re.compile(r"\bTable (\d+)\b(?!:)")
STEP = re.compile(r"(?m)^\s*(\d{1,2})\.\s")

GAP_PROMPT = """You are helping a search engine find every passage of an industrial pump's installation, operation and maintenance manual that a technician needs to answer a question. Below are the question and the manual excerpts already found.

Decide what information a complete answer still needs that the excerpts do not contain, and write up to two search queries to find it, each in 5 to 20 words, using the terms a pump manual would use. If the excerpts already contain everything the answer needs, return an empty list. Safety warnings are searched separately: do not write queries about them. Do not answer the question.

Question:
{question}

Excerpts:
{context}

Answer in JSON: {{"queries": ["...", "..."]}}"""
GAP_SCHEMA = {"type": "object", "properties": {"queries": {"type": "array", "items": {"type": "string"}}},
              "required": ["queries"]}


def gap_sha():
    return hashlib.sha256(json.dumps({"llm": LLM, "prompt": GAP_PROMPT, "max": MAX_GAP_QUERIES},
                                     sort_keys=True).encode()).hexdigest()


def load_rb():
    return {r["id"]: r for r in map(json.loads, (RUNS_DIR / "R-b" / "retrieval.jsonl").read_text().splitlines())}


def gap(tag):
    out = CACHE / f"gap-{tag}.jsonl"
    if out.exists():
        sys.exit(f"{tag}: cache exists; use a new tag")
    manual, rb = Manual(), load_rb()
    digest = check_model()
    rows = []
    with GpuPeak() as gpu:
        for q in load_dev_questions():
            for b in BUDGETS:
                ctx = manual.context([tuple(r) for r in rb[q["id"]]["budgets"][str(b)]["ranges"]])
                ans, meta = call(GAP_PROMPT.format(question=q["question"], context=ctx), GAP_SCHEMA)
                qs = [s.strip() for s in ans["queries"] if s.strip()][:MAX_GAP_QUERIES]
                rows.append({"id": q["id"], "budget": b, "queries": qs, "raw": ans, **meta})
                print(q["id"], b, qs, meta["seconds"], flush=True)
    import ollama
    ollama.generate(model=LLM["model"], keep_alive=0)
    out.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    (CACHE / f"gap-settings-{tag}.json").write_text(json.dumps(
        {"tag": tag, "settings_sha256": gap_sha(), "model_digest": digest, "llm": LLM, "prompt": GAP_PROMPT,
         "nvidia_smi_peak_mib": gpu.peak}, indent=1), encoding="utf-8")
    print("wrote", out, "| GPU peak", gpu.peak, "MiB")


def table_spans(text):
    """Table N -> (start, end): from its caption line to the last '|' line of the table that follows."""
    spans = {}
    lines, pos = text.split("\n"), 0
    starts = []
    for ln in lines:
        starts.append(pos)
        pos += len(ln) + 1
    for i, ln in enumerate(lines):
        m = re.match(r"\*\*Table (\d+):", ln.strip())
        if not m:
            continue
        j = i + 1
        while j < len(lines) and not lines[j].startswith("|"):
            j += 1
        k = j
        while k < len(lines) and lines[k].startswith("|"):
            k += 1
        spans[m.group(1)] = (starts[i], starts[k - 1] + len(lines[k - 1]))
    return spans


def run(tag):
    questions = load_dev_questions()
    manual = Manual()
    toc = json.loads(TOC_JSON.read_text(encoding="utf-8"))
    offsets = manual.tok(manual.text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
    u, _, _ = combined_units(manual, offsets, toc)
    flat = manual.sets["flat"]
    assert all(u.span[a][0] < u.span[b][0] for a, b in zip(flat, flat[1:])), "flat windows not in manual order"
    text = {c: manual.chunk_text(c) for c in flat}
    sections = {e["title"].split()[0]: (e["start"], e["end"]) for e in toc if e["level"] == 2}
    tables = table_spans(manual.text)
    assert {"3", "4"} <= set(tables), tables
    overlap = lambda c, a, b: max(0, min(b, u.span[c][1]) - max(a, u.span[c][0]))
    sec_windows = {s: [c for c in flat if overlap(c, a, b) >= min(200, b - a)] for s, (a, b) in sections.items()}
    tab_windows = {t: [c for c in flat if overlap(c, a, b) > 0] for t, (a, b) in tables.items()}
    rb = load_rb()
    gaps = {}
    if (CACHE / f"gap-{tag}.jsonl").exists():
        assert json.loads((CACHE / f"gap-settings-{tag}.json").read_text())["settings_sha256"] == gap_sha()
        gaps = {(r["id"], r["budget"]): r for r in map(json.loads, (CACHE / f"gap-{tag}.jsonl").read_text().splitlines())}
    all_gap_q = sorted({s for r in gaps.values() for s in r["queries"]})

    with GpuPeak() as gpu:
        # B-c first stage for every gap query (R-b's main channel: BGE-M3 dense + BM25 -> RRF), then unload.
        st = load_st("bge-m3")
        emb = st.encode([text[c] for c in flat], normalize_embeddings=True, batch_size=16)
        q_emb = st.encode(all_gap_q, normalize_embeddings=True) if all_gap_q else []
        bm25 = BM25Okapi([bm25_tokens(text[c]) for c in flat])
        fused = {s: rrf([order(flat, emb @ v), order(flat, bm25.get_scores(bm25_tokens(s)))], flat)
                 for s, v in zip(all_gap_q, q_emb)}
        del st
        gc.collect()
        torch.cuda.empty_cache()
        rr = QwenReranker()
        # Score of every window against each question (fixed batches in manual order), for ordering candidates.
        qscore = {q["id"]: dict(zip(flat, rr.predict(DEFAULT_INSTRUCTION, q["question"], [text[c] for c in flat])))
                  for q in questions}
        gap_rank = {}
        for s in all_gap_q:
            head = fused[s][:CANDIDATES]
            sc = rr.predict(DEFAULT_INSTRUCTION, s, [text[c] for c in head])
            gap_rank[s] = [c for c, _ in sorted(zip(head, sc), key=lambda x: -x[1])]
        longest = rr.longest
        del rr
        gc.collect()
        torch.cuda.empty_cache()

    for row, kinds in VARIANTS.items():
        if "gap" in kinds and not gaps:
            continue
        records = []
        for q in questions:
            r = rb[q["id"]]
            main_order = [c for c, _ in r["rankings"]["main"]["reranked"]] + r["rankings"]["main"]["tail"]
            channel = [c for c, _ in r["rankings"]["safety_channel"]["reranked"]]
            rec = {"id": q["id"], "type": q["type"], "question": q["question"], "rankings": {"second_round": {}},
                   "budgets": {}}
            for b in BUDGETS:
                first = r["budgets"][str(b)]
                sel1 = first["selected"]
                mains = [c for c, s in zip(sel1, first["source"]) if s != "safety"]
                k = math.ceil(CAP_SHARE * len(mains))
                found, cands = [], set()
                if "refs" in kinds:
                    for c in mains:
                        for m in SECTION_REF.finditer(text[c]):
                            sid = m.group(1) or m.group(2)
                            if sid in sec_windows:
                                found.append((c, f"§{sid}"))
                                pool = [w for w in sec_windows[sid] if w not in sel1]
                                if pool:
                                    cands.add(max(pool, key=lambda w: qscore[q["id"]][w]))
                        for m in TABLE_REF.finditer(text[c]):
                            if m.group(1) in tab_windows:
                                found.append((c, f"Table {m.group(1)}"))
                                cands.update(w for w in tab_windows[m.group(1)] if w not in sel1)
                if "continuation" in kinds:
                    for c in mains:
                        steps = [int(x) for x in STEP.findall(text[c])]
                        i = flat.index(c)
                        if steps and i + 1 < len(flat):
                            nxt = flat[i + 1]
                            if nxt not in sel1 and (steps[-1] + 1) in {int(x) for x in STEP.findall(text[nxt])}:
                                found.append((c, f"step {steps[-1] + 1} -> {nxt}"))
                                cands.add(nxt)
                gq = []
                if "gap" in kinds:
                    gq = gaps[(q["id"], b)]["queries"]
                    for s in gq:
                        new = [w for w in gap_rank[s] if w not in sel1][:k]
                        found += [(s, w) for w in new]
                        cands.update(new)
                follow = sorted(cands, key=lambda w: (-qscore[q["id"]][w], flat.index(w)))[:k]
                # Insert the follow-ups just before the last k first-round main windows (in R-b's main order).
                in_order = [c for c in main_order if c in mains]
                anchor = in_order[len(in_order) - k] if follow else None
                rest = [c for c in main_order if c not in follow]
                new_order = (rest[:rest.index(anchor)] + follow + rest[rest.index(anchor):]) if follow else main_order
                source = {}
                main_limit = math.floor(b * (1 - SHARE))
                sel = extend(u, [], new_order, main_limit, "main", source)
                main_tokens = u.tokens(sel)
                sel = extend(u, sel, channel, b, "safety", source)
                sel = extend(u, sel, new_order, b, "main-rest", source)
                if not follow:
                    assert sel == sel1, f"{row} {q['id']} {b}: no follow-up but selection differs from R-b"
                ranges = merge_ranges(u.span[i] for i in sel)
                rec["rankings"]["second_round"][str(b)] = {
                    "k": k, "found": [list(x) for x in found], "candidates": sorted(cands, key=flat.index),
                    "follow_ups": follow, "follow_ups_selected": [w for w in follow if w in sel],
                    "displaced": [c for c in sel1 if c not in sel], "gap_queries": gq}
                rec["budgets"][str(b)] = {
                    "selected": sel, "source": [source[i] for i in sel], "main_limit": main_limit,
                    "main_tokens": main_tokens, "safety_units": sum(source[i] == "safety" for i in sel),
                    "ranges": [list(x) for x in ranges], "tokens": u.tokens(sel),
                    "score": score(q, ranges), "score_full_containment": score(q, ranges, 1.0)}
            records.append(rec)
        cfg = {"row": row, "rung": 6, "default": row == DEFAULT, "second_round": list(kinds),
               "first_round": "runs/R-b", "cap": f"ceil({CAP_SHARE} x first-round main windows)",
               "insert": "just before the last k first-round main windows in R-b's main order; S-25 fill rerun",
               "candidate_order": "Qwen3-Reranker-4B score against the original question (default instruction)",
               "reranker": QWEN_RERANKER, "section_ref": SECTION_REF.pattern, "table_ref": TABLE_REF.pattern,
               "tables": tables, "gap_cache": tag if "gap" in kinds else None,
               "gap_settings_sha256": gap_sha() if "gap" in kinds else None, "share": SHARE,
               "rrf_k": RRF_K, "candidates": CANDIDATES, "budgets": BUDGETS, "token_ruler": TOKENIZER,
               "timing": {"nvidia_smi_peak_mib": gpu.peak, "longest_reranker_input": longest}}
        print("wrote", write_run(row, records, cfg))


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "show"
    if cmd == "show":
        print(f"settings sha {gap_sha()[:12]}\n{GAP_PROMPT}")
    elif cmd == "gap":
        gap(sys.argv[2] if len(sys.argv) > 2 else "v1")
    elif cmd == "run":
        run(sys.argv[2] if len(sys.argv) > 2 else "v1")


if __name__ == "__main__":
    main()
