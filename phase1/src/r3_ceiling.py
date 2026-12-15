"""Step 4 (D4): perfect-retriever ceilings for the R3 design, at equal token budgets.

R3 units follow the TOC: each subsection (level 2) is one chunk if it fits in 300
tokens, otherwise 300-token windows with a 45-token overlap that restart at the
section start. A chapter's heading line goes with its first subsection. Expansion is
HiChunk's Auto-Merge (Lu et al., ACL 2026, Algorithm 2): walking the ranked chunks,
a parent replaces its retrieved children when (1) at least two children are
retrieved, (2) they cover at least theta* = (1 + T_used / T_max) / 3 of the parent,
and (3) the parent fits in the budget. Hierarchy: window -> subsection -> chapter.

The "perfect retriever" ranks first the cheapest set of chunks (in tokens) that
holds every vital fragment, then all other chunks. That set is tried in manual and
in reverse order, since merges depend on order. Context and budget are counted on
the union of the selected text, so overlapping windows are counted once, with the
generator's tokenizer (`--ruler bge-m3` for BGE-M3's, as the first D4 analysis did).

Rows: R1/R2 (flat 300/45 windows), R3 without expansion, R3 with Auto-Merge, and
whole subsections as units (the "complete each hit's own subsection" alternative).

Run:  python -I phase1/src/r3_ceiling.py [--ruler bge-m3]
"""

import bisect
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chunk_ceiling import covered, load_ruler, make_chunks, solve
from config import PARSED_MD, TOC_JSON
from gold_tools import GOLD_JSONL

SIZE, OVERLAP = 300, 45
BUDGETS = (900, 1500, 3000)  # k = 3, 5, 10 chunks of 300 tokens


class Units:
    """Character ranges of chunks and their parents, with token counts on unions."""

    def __init__(self, offsets):
        self.offsets, self.tok_start = offsets, [a for a, _ in offsets]
        self.span, self.parent, self.children = {}, {}, {}

    def add(self, uid, a, b, parent=None):
        self.span[uid], self.parent[uid], self.children[uid] = (a, b), parent, []
        if parent:
            self.children[parent].append(uid)

    def tok(self, c):
        return bisect.bisect_left(self.tok_start, c)

    def tokens(self, ids):
        total, cur = 0, -1
        for a, b in sorted(self.span[i] for i in ids):
            a = max(a, cur)
            if b > a:
                total += self.tok(b) - self.tok(a)
                cur = b
        return total

    def windows(self, a, b, prefix, parent):
        """Leaf ids for [a, b): the range itself if it fits in SIZE tokens, else windows."""
        win = make_chunks(self.offsets[self.tok(a):self.tok(b)], SIZE, OVERLAP)
        if len(win) == 1:
            return [prefix]
        ids = []
        for i, (wa, wb) in enumerate(win):
            self.add(f"{prefix}#{i}", wa, wb, parent)
            ids.append(f"{prefix}#{i}")
        return ids


def build(text, offsets, toc):
    u = Units(offsets)
    flat = []
    for i, (a, b) in enumerate(make_chunks(offsets, SIZE, OVERLAP)):
        u.add(f"F{i}", a, b)
        flat.append(f"F{i}")
    r3, subsections = [], []
    for ch in (e for e in toc if e["level"] == 1):
        cid = "ch" + ch["title"].split()[0]
        u.add(cid, ch["start"], ch["end"])
        subs = [e for e in toc if e["level"] == 2 and ch["start"] <= e["start"] < ch["end"]]
        for j, s in enumerate(subs):
            sid = s["title"].split()[0]
            u.add(sid, ch["start"] if j == 0 else s["start"], s["end"], cid)
            subsections.append(sid)
            r3 += u.windows(*u.span[sid], sid, sid)
    return u, flat, r3, subsections


def auto_merge(u, ranked, budget, merge=True):
    sel = []
    for c in ranked:
        anc = u.parent[c]
        while anc and anc not in sel:
            anc = u.parent[anc]
        if c in sel or anc or u.tokens(sel + [c]) > budget:
            continue
        sel.append(c)
        node = c
        while merge and u.parent[node]:
            p = u.parent[node]
            kids = [x for x in sel if x in u.children[p]]
            theta = (1 + u.tokens(sel) / budget) / 3
            trial = [x for x in sel if x not in kids] + [p]
            if len(kids) >= 2 and u.tokens(kids) >= theta * u.tokens([p]) and u.tokens(trial) <= budget:
                sel, node = trial, p
            else:
                break
    return sel


def main():
    text = PARSED_MD.read_text(encoding="utf-8")
    toc = json.loads(TOC_JSON.read_text(encoding="utf-8"))
    gold = [json.loads(line) for line in GOLD_JSONL.read_text(encoding="utf-8").splitlines()]
    tok = load_ruler()
    offsets = tok(text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
    u, flat, r3, subsections = build(text, offsets, toc)
    sizes = sorted(u.tokens([s]) for s in subsections)
    print(f"R1/R2: {len(flat)} windows; R3: {len(r3)} chunks "
          f"({sum(u.tokens([c]) < 100 for c in r3)} under 100 tokens); subsections median "
          f"{sizes[len(sizes) // 2]}, max {sizes[-1]}, §1.4 {u.tokens(['1.4'])}; chapters max "
          f"{max(u.tokens([c]) for c in u.span if c.startswith('ch'))}")

    rows = [("R1/R2 flat", flat, False), ("R3 no expansion", r3, False), ("R3 Auto-Merge", r3, True),
            ("Whole subsections", subsections, False)]
    questions = [q for q in gold if q["type"] != "null"]
    for budget in BUDGETS:
        print(f"\n== budget {budget} tokens")
        for name, ids, merge in rows:
            ok = {"manual": [], "reverse": []}
            for q in questions:
                vital = [f for f in q["fragments"] if f["vital"]]
                ranges = [u.span[i] for i in ids]
                need = [ids[i] for i in solve(ranges, vital, cost=[u.tokens([i]) for i in ids])[0]]
                rest = [i for i in ids if i not in need]
                for order, seeds in (("manual", need), ("reverse", need[::-1])):
                    sel = auto_merge(u, seeds + rest, budget, merge)
                    done = all(any(covered(s, [u.span[i] for i in sel]) for s in f["spans"]) for f in vital)
                    ok[order].append((q["id"], q["type"], done))
            for order, res in ok.items():
                if order == "reverse" and not merge:
                    continue  # without merges the order cannot change the outcome
                scat = sum(d for _, t, d in res if t == "scattered")
                ctrl = sum(d for _, t, d in res if t == "control")
                fails = [i for i, _, d in res if not d]
                print(f"   {name:<16} {order:<8} scattered {scat}/10, control {ctrl}/5, incomplete: {fails}")


if __name__ == "__main__":
    main()
