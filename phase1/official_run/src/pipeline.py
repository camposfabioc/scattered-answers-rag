"""Step 4 pipeline pieces shared by the run scripts (plan 4.1).

Chunks and token counts come from r3_ceiling.build(), so the runs use exactly the
units and the union-based token ruler behind the perfect-retriever ceilings:
61 flat 300/45 windows (R1, R2) and 83 section-bounded chunks (R3), counted with
the generator's tokenizer (D7).

Retrieval (R2, R3): dense and BM25 rank *every* chunk, RRF (k = 60) fuses the full
rankings, the fused list is cut at 30 and reranked. The budget is filled by walking
the ranking and skipping any chunk that would push the union past the budget;
chunks are never cut. R3 checks HiChunk's Auto-Merge conditions after each addition.
"""

import json
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "src"))  # phase1/src: config, gold_tools, ceilings
from config import PARSED_MD, TOC_JSON, TOKENIZER
from r3_ceiling import build

BUDGETS = (900, 1500, 3000)  # k x 300 for k = 3, 5, 10 (D4d)
GEN_BUDGET = 3000            # answers are generated at k = 10 only (D1)
RRF_K = 60
CANDIDATES = 30              # fused list cut before the reranker (D4b)
SEPARATOR = "\n\n---\n\n"    # between non-contiguous pieces of the context
ROWS = {                     # row -> (chunk set, retrieval, Auto-Merge)
    "R1": ("flat", "dense", False),
    "R2": ("flat", "hybrid", False),
    "R3-before-expansion": ("r3", "hybrid", False),
    "R3": ("r3", "hybrid", True),
}


def bm25_tokens(s):
    return re.findall(r"\w+", s.lower())


def merge_ranges(ranges):
    out = []
    for a, b in sorted(ranges):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [tuple(r) for r in out]


def span_coverage(span, ranges):
    """Share of the span's characters inside the (merged) ranges."""
    s, e = span["start"], span["end"]
    got = sum(max(0, min(e, b) - max(s, a)) for a, b in ranges)
    return got / (e - s)


class Manual:
    """The frozen parsed manual, its chunk sets and the generator's tokenizer."""

    def __init__(self):
        from transformers import AutoTokenizer
        self.text = PARSED_MD.read_text(encoding="utf-8")
        toc = json.loads(TOC_JSON.read_text(encoding="utf-8"))
        self.tok = AutoTokenizer.from_pretrained(TOKENIZER["repo"], revision=TOKENIZER["revision"])
        offsets = self.tok(self.text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
        self.units, flat, r3, _ = build(self.text, offsets, toc)
        self.sets = {"flat": flat, "r3": r3}

    def chunk_text(self, uid):
        a, b = self.units.span[uid]
        return self.text[a:b]

    def tokens(self, ids):
        return self.units.tokens(ids)

    def ranges(self, ids):
        return merge_ranges(self.units.span[i] for i in ids)

    def range_tokens(self, ranges):
        """Tokens in the union of character ranges, on the same ruler as tokens()."""
        return sum(self.units.tok(b) - self.units.tok(a) for a, b in merge_ranges(ranges))

    def context(self, ranges):
        """Text of the merged ranges in manual order; overlapping text appears once (D3).

        Each piece is stripped of leading and trailing whitespace. Without this, a
        piece ending or starting in blank lines next to the separator makes runs such
        as "---\n\n\n\n", which the local tokenizer and Ollama's split differently
        (found on R1 S08, 2026-10-13: 3,005 vs 3,006 tokens), breaking the D6d check.
        """
        return SEPARATOR.join(self.text[a:b].strip() for a, b in merge_ranges(ranges))

    def prompt_tokens(self, prompt):
        """Prompt length as Ollama counts it: chat template with thinking off (D6d)."""
        ids = self.tok.apply_chat_template([{"role": "user", "content": prompt}], tokenize=True,
                                           add_generation_prompt=True, enable_thinking=False,
                                           return_dict=True)["input_ids"]
        return len(ids)


# --- rankings -------------------------------------------------------------------
# Ties are broken by manual order (np.argsort with kind="stable" on chunk order).

def order(ids, scores):
    return [ids[i] for i in np.argsort(-np.asarray(scores), kind="stable")]


def dense_ranking(ids, chunk_emb, query_emb):
    return order(ids, chunk_emb @ query_emb)


def bm25_ranking(ids, bm25, question):
    return order(ids, bm25.get_scores(bm25_tokens(question)))


def rrf(rankings, ids, k=RRF_K):
    """Reciprocal rank fusion over full rankings: every chunk has an exact rank in each."""
    score = dict.fromkeys(ids, 0.0)
    for ranking in rankings:
        assert len(ranking) == len(ids)
        for rank, uid in enumerate(ranking, 1):
            score[uid] += 1.0 / (k + rank)
    return order(ids, [score[i] for i in ids])


# --- filling the budget -----------------------------------------------------------

def fill(units, ranked, budget, merge):
    """Walk the ranking; add a chunk if the union stays within the budget, else skip it.

    Same rule as r3_ceiling.auto_merge() (checked by test_pipeline.py), plus a log:
    with merge=True a parent replaces its selected children under HiChunk's
    conditions (>= 2 children, their tokens >= theta* of the parent, parent fits).
    """
    sel, added, skipped, merges = [], [], [], []
    for c in ranked:
        anc = units.parent[c]
        while anc and anc not in sel:
            anc = units.parent[anc]
        if c in sel or anc:
            continue  # already inside the context
        if units.tokens(sel + [c]) > budget:
            skipped.append(c)
            continue
        sel.append(c)
        added.append(c)
        node = c
        while merge and units.parent[node]:
            p = units.parent[node]
            kids = [x for x in sel if x in units.children[p]]
            theta = (1 + units.tokens(sel) / budget) / 3
            trial = [x for x in sel if x not in kids] + [p]
            if len(kids) >= 2 and units.tokens(kids) >= theta * units.tokens([p]) and units.tokens(trial) <= budget:
                merges.append({"parent": p, "children": kids})
                sel, node = trial, p
            else:
                break
    return {"selected": sel, "added": added, "skipped": skipped, "merges": merges}


# --- scoring (ANNOTATION-PROTOCOL.md §5) --------------------------------------------

def score(question, ranges, threshold=0.5):
    """Fragment retrieved if one of its spans has >= threshold of its characters in the ranges."""
    frags = question["fragments"]
    got = {f["id"]: any(span_coverage(s, ranges) >= threshold for s in f["spans"]) for f in frags}
    vital = [f for f in frags if f["vital"]]
    safety = [f for f in frags if f["safety"]]
    return {
        "fragments": len(frags), "retrieved": sum(got.values()),
        "vital": len(vital), "vital_retrieved": sum(got[f["id"]] for f in vital),
        "safety": len(safety), "safety_retrieved": sum(got[f["id"]] for f in safety),
        "complete": all(got[f["id"]] for f in vital),
        "missing": [f["id"] for f in frags if not got[f["id"]]],
    }


def gold_ranges(question):
    """Every span of every fragment, vital and okay, alternatives included, merged."""
    return merge_ranges((s["start"], s["end"]) for f in question["fragments"] for s in f["spans"])


def precision_tokens(manual, question, ranges):
    """(context tokens inside a gold span, context tokens), on the budget's ruler.

    Precision is the first over the second: the share of what the generator reads that
    belongs to the answer. Pooled over questions by summing both counts.
    """
    gold = gold_ranges(question)
    inside = [(max(a, c), min(b, d)) for a, b in ranges for c, d in gold if min(b, d) > max(a, c)]
    return manual.range_tokens(inside), manual.range_tokens(ranges)


def oracle_ranges(question):
    """R4 context: the first span of every fragment, vital and okay (D6b)."""
    return merge_ranges((f["spans"][0]["start"], f["spans"][0]["end"]) for f in question["fragments"])


def load_questions(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
