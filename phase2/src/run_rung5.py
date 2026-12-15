"""Rung 5 [R]: reranker and embedder variants, one model swapped at a time, in both channels of S-25.

Variants (step-3-log 2026-11-09; plan "Degrau 5 [R]"; 4 variants by a logged deviation from prereg §10.1):
  R-a (default): Qwen3-Reranker-4B with one instruction per channel (approved texts below);
  R-b: Qwen3-Reranker-4B with the model card's default instruction in both channels;
  R-c: BGE-M3 sparse (learned lexical weights) in place of BM25;
  R-d: Qwen3-Embedding-0.6B in place of BGE-M3 dense (A1 query instruction, config.py).
Everything else is S-25's: 61 flat windows (dense + lexical -> RRF -> top 30 -> rerank, tail in RRF order),
50-unit safety channel (dense + lexical -> RRF -> rerank all), share 25%, fill main -> safety -> main-rest.
A baseline built from the same code with S-25's models must equal runs/R2 and runs/S-25 (asserted).

Run with HF_HOME=<your Hugging Face cache> (the new models live there; step-3-log 2026-11-09).

    python -I phase2/src/run_rung5.py selftest   # BGE-M3 sparse against the model card values
    python -I phase2/src/run_rung5.py            # writes runs/R-a, R-b, R-c, R-d
"""

import gc
import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import A2_DIR, BUDGETS, RUNS_DIR, load_dev_questions, with_tail, write_run  # noqa: E402
from run_rung2 import channel_units, combined_units, extend  # noqa: E402
from run_rung4 import GpuPeak  # noqa: E402

import numpy as np  # noqa: E402
import torch  # noqa: E402
from rank_bm25 import BM25Okapi  # noqa: E402
from sentence_transformers import CrossEncoder, SentenceTransformer  # noqa: E402

from config import EMBEDDERS, RERANKERS, TOC_JSON, TOKENIZER  # noqa: E402
from pipeline import CANDIDATES, RRF_K, Manual, bm25_tokens, merge_ranges, order, rrf, score  # noqa: E402

SHARE = 0.25
QWEN_RERANKER = {"repo": "Qwen/Qwen3-Reranker-4B", "revision": "22e683669bc0f0bd69640a1354a6d0aebcfeede5",
                 "dtype": "float16", "max_length": 8192, "batch_size": 8}
BGE_SPARSE = {"repo": EMBEDDERS["bge-m3"]["repo"], "revision": EMBEDDERS["bge-m3"]["revision"],
              "file": "sparse_linear.pt"}
DEFAULT_INSTRUCTION = "Given a web search query, retrieve relevant passages that answer the query"  # model card
INSTRUCTIONS = {  # approved by the author 2026-11-09, before any rung 5 run
    "main": "Given a technician's question about an industrial pump, judge whether the manual passage is "
            "needed to answer it.",
    "safety": "Given a technician's question about work on an industrial pump, judge whether the safety warning "
              "applies to that work, including hazards that arise from how the work is done.",
}
VARIANTS = {
    "R-a": {"dense": "bge-m3", "lexical": "bm25", "reranker": "qwen3-reranker-4b", "instructions": INSTRUCTIONS},
    "R-b": {"dense": "bge-m3", "lexical": "bm25", "reranker": "qwen3-reranker-4b",
            "instructions": {"main": DEFAULT_INSTRUCTION, "safety": DEFAULT_INSTRUCTION}},
    "R-c": {"dense": "bge-m3", "lexical": "bge-m3-sparse", "reranker": "bge-reranker-v2-m3"},
    "R-d": {"dense": "qwen3-emb-0.6b", "lexical": "bm25", "reranker": "bge-reranker-v2-m3"},
}
DEFAULT = "R-a"
PREFIX = ("<|im_start|>system\nJudge whether the Document meets the requirements based on the Query and the Instruct "
          "provided. Note that the answer can only be \"yes\" or \"no\".<|im_end|>\n<|im_start|>user\n")
SUFFIX = "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"


def load_st(name):
    cfg = EMBEDDERS[name]
    return SentenceTransformer(cfg["repo"], revision=cfg["revision"], device="cuda",
                               model_kwargs={"torch_dtype": torch.float16})


class BgeSparse:
    """BGE-M3 lexical weights as in FlagEmbedding: relu(sparse_linear(last hidden state)), max per token id,
    special tokens dropped; score = sum over shared tokens of q_weight * d_weight (Chen et al., 2024)."""

    def __init__(self, st):
        from huggingface_hub import hf_hub_download
        self.tok, self.enc = st.tokenizer, st[0].auto_model
        path = hf_hub_download(BGE_SPARSE["repo"], BGE_SPARSE["file"], revision=BGE_SPARSE["revision"])
        self.lin = torch.nn.Linear(self.enc.config.hidden_size, 1)
        self.lin.load_state_dict(torch.load(path, map_location="cpu"))
        self.lin = self.lin.to("cuda", torch.float16).eval()
        t = self.tok
        self.skip = {t.cls_token_id, t.eos_token_id, t.pad_token_id, t.unk_token_id}

    @torch.no_grad()
    def weights(self, texts, batch_size=16):
        out = []
        for i in range(0, len(texts), batch_size):
            enc = self.tok(texts[i:i + batch_size], padding=True, truncation=False, return_tensors="pt").to("cuda")
            assert enc["input_ids"].shape[1] <= 8192
            h = self.enc(**enc).last_hidden_state
            w = torch.relu(self.lin(h)).squeeze(-1).float().cpu().numpy()
            for ids, ws, mask in zip(enc["input_ids"].cpu().numpy(), w, enc["attention_mask"].cpu().numpy()):
                d = {}
                for t, x, m in zip(ids, ws, mask):
                    if m and t not in self.skip and x > 0 and x > d.get(int(t), 0.0):
                        d[int(t)] = float(x)
                out.append(d)
        return out

    @staticmethod
    def score(q, d):
        return sum(w * d[t] for t, w in q.items() if t in d)


class QwenReranker:
    """Qwen3-Reranker-4B scored as in its model card (Transformers path): the yes - no logit difference at the
    last position, which orders exactly as P(yes). The transformer runs in fp16; the head is applied in float32
    to the last hidden state, as h . (W_yes - W_no). Applying the fp16 vocabulary head instead moved scores by
    up to 0.03 logit depending on the tensor shape (full logits vs logits_to_keep=1) and reordered near-ties
    (step-3-log 2026-11-09); the float32 two-row head does not depend on the shape."""

    def __init__(self):
        from transformers import AutoModelForCausalLM, AutoTokenizer
        c = QWEN_RERANKER
        self.tok = AutoTokenizer.from_pretrained(c["repo"], revision=c["revision"], padding_side="left")
        self.model = AutoModelForCausalLM.from_pretrained(c["repo"], revision=c["revision"],
                                                          dtype=torch.float16).to("cuda").eval()
        self.yes, self.no = self.tok.convert_tokens_to_ids("yes"), self.tok.convert_tokens_to_ids("no")
        w = self.model.lm_head.weight
        assert self.model.lm_head.bias is None
        self.head = (w[self.yes].float() - w[self.no].float())
        self.pre = self.tok.encode(PREFIX, add_special_tokens=False)
        self.suf = self.tok.encode(SUFFIX, add_special_tokens=False)
        self.longest = 0

    @torch.no_grad()
    def predict(self, instruction, query, docs):
        texts = [f"<Instruct>: {instruction}\n<Query>: {query}\n<Document>: {d}" for d in docs]
        out = []
        for i in range(0, len(texts), QWEN_RERANKER["batch_size"]):
            ids = [self.pre + self.tok(t, add_special_tokens=False)["input_ids"] + self.suf
                   for t in texts[i:i + QWEN_RERANKER["batch_size"]]]
            self.longest = max(self.longest, max(map(len, ids)))
            assert self.longest <= QWEN_RERANKER["max_length"], "Qwen reranker input too long"
            batch = self.tok.pad({"input_ids": ids}, padding=True, return_tensors="pt").to("cuda")
            h = self.model.model(**batch).last_hidden_state[:, -1, :].float()
            out += (h @ self.head).cpu().tolist()
        return out


def first_stage(name_dense, name_lexical, sets, questions):
    """Dense and lexical full rankings for every question on each unit set. sets: {key: (ids, texts)}."""
    st = load_st(name_dense)
    prompt = EMBEDDERS[name_dense]["query_prompt"]
    for ids, texts in sets.values():
        assert max(len(st.tokenizer(texts[i])["input_ids"]) for i in ids) <= st.max_seq_length
    sparse = BgeSparse(st) if name_lexical == "bge-m3-sparse" else None
    out = {}
    for key, (ids, texts) in sets.items():
        emb = st.encode([texts[i] for i in ids], normalize_embeddings=True, batch_size=16)
        # Same encode calls as R2 (main: with the query prompt) and the rung 2 channel (no prompt argument);
        # for BGE-M3 the prompt is None, so both are the same call.
        q_emb = st.encode([q["question"] for q in questions], prompt=prompt, normalize_embeddings=True)
        if sparse:
            dw, qw = sparse.weights([texts[i] for i in ids]), sparse.weights([q["question"] for q in questions])
        else:
            bm25 = BM25Okapi([bm25_tokens(texts[i]) for i in ids])
        out[key] = {}
        for n, q in enumerate(questions):
            dense = order(ids, emb @ q_emb[n])
            lex = (order(ids, [BgeSparse.score(qw[n], d) for d in dw]) if sparse
                   else order(ids, bm25.get_scores(bm25_tokens(q["question"]))))
            out[key][q["id"]] = {"dense": dense, "lexical": lex, "fused": rrf([dense, lex], ids)}
    del st, sparse
    gc.collect()
    torch.cuda.empty_cache()
    return out


def rerank(name, instructions, fused, sets, questions):
    """Reranked head per question: main = top CANDIDATES of the fused list, safety = all of it."""
    if name == "qwen3-reranker-4b":
        model = QwenReranker()
        predict = lambda key, q, docs: model.predict(instructions[key], q, docs)
    else:
        rr = RERANKERS[name]
        model = CrossEncoder(rr["repo"], revision=rr["revision"], device="cuda",
                             model_kwargs={"torch_dtype": torch.float16})
        predict = lambda key, q, docs: model.predict([(q, d) for d in docs], batch_size=16)
    out, latency = {k: {} for k in sets}, []
    for q in questions:
        t0 = time.perf_counter()
        for key, (ids, texts) in sets.items():
            head = fused[key][q["id"]]["fused"][:CANDIDATES if key == "main" else len(ids)]
            scores = predict(key, q["question"], [texts[c] for c in head])
            out[key][q["id"]] = [[c, round(float(s), 4)] for c, s in sorted(zip(head, scores), key=lambda x: -x[1])]
        latency.append(time.perf_counter() - t0)
    info = {"longest_input": model.longest} if name == "qwen3-reranker-4b" else {}
    del model, predict
    gc.collect()
    torch.cuda.empty_cache()
    return out, {"rerank_seconds_mean": round(float(np.mean(latency)), 3), "rerank_seconds_max": round(max(latency), 3),
                 **info}


def selftest():
    """Model card example (README of the pinned revision): weights and lexical matching score."""
    st = load_st("bge-m3")
    sp = BgeSparse(st)
    w = sp.weights(["What is BGE M3?", "Defination of BM25"])
    w2 = sp.weights(["BGE M3 is an embedding model supporting dense retrieval, lexical matching and multi-vector "
                     "interaction.", "BM25 is a bag-of-words retrieval function that ranks a set of documents based "
                     "on the query terms appearing in each document"])
    named = [{st.tokenizer.convert_ids_to_tokens(t).lstrip("▁"): round(x, 4) for t, x in d.items()} for d in w]
    ref = [{"What": 0.08356, "is": 0.0814, "B": 0.1296, "GE": 0.252, "M": 0.1702, "3": 0.2695, "?": 0.04092},
           {"De": 0.05005, "fin": 0.1368, "ation": 0.04498, "of": 0.0633, "BM": 0.2515, "25": 0.3335}]
    print(named)
    for got, exp in zip(named, ref):
        assert set(got) == set(exp), (got, exp)
        assert all(abs(got[k] - exp[k]) < 0.002 for k in exp), (got, exp)
    s = BgeSparse.score(w[0], w2[0])
    print("score", s, "(model card 0.19554901123046875); cross", BgeSparse.score(w[0], w[1]), "(0.0)")
    assert abs(s - 0.19554901123046875) < 0.002 and BgeSparse.score(w[0], w[1]) == 0.0
    print("SELFTEST PASS")


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        return selftest()
    questions = load_dev_questions()
    manual = Manual()
    toc = json.loads(TOC_JSON.read_text(encoding="utf-8"))
    offsets = manual.tok(manual.text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
    u, all_prec, _ = combined_units(manual, offsets, toc)
    prec = channel_units(manual, u, all_prec, toc)
    flat = manual.sets["flat"]
    sets = {"main": (flat, {c: manual.chunk_text(c) for c in flat}),
            "safety": (prec, {p: manual.text[slice(*u.span[p])] for p in prec})}
    r2 = {r["id"]: r for r in map(json.loads, (RUNS_DIR / "R2" / "retrieval.jsonl").read_text().splitlines())}
    s25 = {r["id"]: r for r in map(json.loads, (RUNS_DIR / "S-25" / "retrieval.jsonl").read_text().splitlines())}

    with GpuPeak() as gpu:
        stage1 = {cfg: first_stage(*cfg, sets, questions)
                  for cfg in [("bge-m3", "bm25"), ("bge-m3", "bge-m3-sparse"), ("qwen3-emb-0.6b", "bm25")]}
        heads, timing = {}, {}
        for cfg, rr in [(("bge-m3", "bm25"), "bge-reranker-v2-m3"), (("bge-m3", "bge-m3-sparse"), "bge-reranker-v2-m3"),
                        (("qwen3-emb-0.6b", "bm25"), "bge-reranker-v2-m3")]:
            heads[cfg, rr, None], timing[cfg, rr, None] = rerank(rr, None, stage1[cfg], sets, questions)
        for row in ("R-a", "R-b"):
            v = VARIANTS[row]
            key = (("bge-m3", "bm25"), v["reranker"], row)
            heads[key], timing[key] = rerank(v["reranker"], v["instructions"], stage1[("bge-m3", "bm25")], sets, questions)
        torch_peak = round(torch.cuda.max_memory_reserved() / 2**30, 2)

    def orders(stage, head, qid):
        main = with_tail([c for c, _ in head["main"][qid]], stage["main"][qid]["fused"])
        return main, [c for c, _ in head["safety"][qid]]

    # Baseline: S-25's models through this code must give R2's main ranking and S-25's channel ranking.
    base_stage, base_head = stage1[("bge-m3", "bm25")], heads[("bge-m3", "bm25"), "bge-reranker-v2-m3", None]
    for q in questions:
        main, chan = orders(base_stage, base_head, q["id"])
        assert main == [c for c, _ in r2[q["id"]]["rankings"]["reranked"]] + r2[q["id"]]["rankings"]["tail"], q["id"]
        assert chan == [c for c, _ in s25[q["id"]]["rankings"]["safety_channel"]["reranked"]], q["id"]
    print("baseline reproduces R2 (main) and S-25 (channel) on all questions")

    keys = {"R-a": (("bge-m3", "bm25"), "qwen3-reranker-4b", "R-a"),
            "R-b": (("bge-m3", "bm25"), "qwen3-reranker-4b", "R-b"),
            "R-c": (("bge-m3", "bge-m3-sparse"), "bge-reranker-v2-m3", None),
            "R-d": (("qwen3-emb-0.6b", "bm25"), "bge-reranker-v2-m3", None)}
    for row, key in keys.items():
        stage, head = stage1[key[0]], heads[key]
        records = []
        for q in questions:
            main, chan = orders(stage, head, q["id"])
            rec = {"id": q["id"], "type": q["type"], "question": q["question"],
                   "rankings": {"main": {"dense": stage["main"][q["id"]]["dense"], "lexical": stage["main"][q["id"]]["lexical"],
                                         "fused_top": stage["main"][q["id"]]["fused"][:CANDIDATES],
                                         "reranked": head["main"][q["id"]], "tail": main[CANDIDATES:]},
                                "safety_channel": {"fused": stage["safety"][q["id"]]["fused"],
                                                   "reranked": head["safety"][q["id"]]}},
                   "budgets": {}}
            for b in BUDGETS:
                source = {}
                main_limit = math.floor(b * (1 - SHARE))
                sel = extend(u, [], main, main_limit, "main", source)
                main_tokens = u.tokens(sel)
                sel = extend(u, sel, chan, b, "safety", source)
                sel = extend(u, sel, main, b, "main-rest", source)
                ranges = merge_ranges(u.span[i] for i in sel)
                rec["budgets"][str(b)] = {
                    "selected": sel, "source": [source[i] for i in sel], "main_limit": main_limit,
                    "main_tokens": main_tokens, "safety_units": sum(source[i] == "safety" for i in sel),
                    "ranges": [list(r) for r in ranges], "tokens": u.tokens(sel),
                    "score": score(q, ranges), "score_full_containment": score(q, ranges, 1.0)}
            records.append(rec)
        v = VARIANTS[row]
        cfg = {"row": row, "rung": 5, "default": row == DEFAULT, **{k: v[k] for k in ("dense", "lexical", "reranker")},
               "instructions": v.get("instructions"), "share": SHARE,
               "models": {"embedder": EMBEDDERS[v["dense"]],
                          "reranker": QWEN_RERANKER if v["reranker"] == "qwen3-reranker-4b" else RERANKERS[v["reranker"]],
                          "sparse": BGE_SPARSE if v["lexical"] == "bge-m3-sparse" else None},
               "qwen_scoring": "model card prompt (Transformers path); ranked by yes - no logit, float32",
               "main_channel": "61 flat windows: dense + lexical -> RRF -> top 30 reranked, tail in RRF order",
               "safety_channel": f"{len(prec)} units: dense + lexical -> RRF -> rerank all",
               "fill": "main to floor(B(1-s)), safety to B, main to B; A1 skip rule",
               "rrf_k": RRF_K, "candidates": CANDIDATES, "budgets": BUDGETS, "token_ruler": TOKENIZER,
               "timing": {**timing[key], "query_seconds_mean": timing[key]["rerank_seconds_mean"],
                          "query_seconds_max": timing[key]["rerank_seconds_max"],
                          "query_seconds_note": "reranking of both channels per question (first stage not timed; "
                                                "~0.06 s in S-25)",
                          "torch_peak_gib": torch_peak, "nvidia_smi_peak_mib": gpu.peak}}
        print("wrote", write_run(row, records, cfg))


if __name__ == "__main__":
    main()
