"""Checks that pipeline.py agrees with the ceiling code the design decisions rest on.

1. Chunk sets: 61 flat windows and 83 section-bounded chunks, both covering the manual.
2. fill() selects exactly what r3_ceiling.auto_merge() selects, on random rankings.
3. score() at 50% agrees with chunk_ceiling.covered().
4. Perfect-retriever ceilings reproduce the D4/D7 figures (scattered questions
   completable at 900 / 1,500 / 3,000 tokens: flat 3/8/10, R3 unexpanded 5/8/10,
   R3 with Auto-Merge 5/8/10; controls 5/5 everywhere).
5. RRF on a toy example, and the chat-template count of "hello" (13, as Ollama).
6. precision_tokens(): 1 on the oracle context, the gold share on the whole manual, and
   equal to a direct count of the tokens that start inside both the selection and gold.

No retriever or generator is run. Run:  python -I phase1/official_run/src/test_pipeline.py
"""

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "src"))  # phase1/src: config, gold_tools, ceilings
from chunk_ceiling import covered, solve
from gold_tools import GOLD_JSONL
from pipeline import (BUDGETS, Manual, fill, gold_ranges, load_questions, merge_ranges, oracle_ranges,
                      precision_tokens, rrf, score)
from r3_ceiling import auto_merge

EXPECTED = {  # budget -> (flat, R3 unexpanded, R3 Auto-Merge), scattered complete out of 10
    900: (3, 5, 5), 1500: (8, 8, 8), 3000: (10, 10, 10),
}


def main():
    m = Manual()
    u, flat, r3 = m.units, m.sets["flat"], m.sets["r3"]
    assert (len(flat), len(r3)) == (61, 83), (len(flat), len(r3))
    for ids in (flat, r3):
        rs = m.ranges(ids)
        assert rs == [(0, len(m.text))], rs[:3]
    print("1. chunk sets: 61 flat, 83 R3, both cover the whole manual")

    rng = random.Random(42)
    for _ in range(300):
        ids = rng.choice([flat, r3])
        ranked = rng.sample(ids, len(ids))
        budget, merge = rng.choice(BUDGETS), rng.random() < 0.5
        assert fill(u, ranked, budget, merge)["selected"] == auto_merge(u, ranked, budget, merge)
        assert u.tokens(fill(u, ranked, budget, merge)["selected"]) <= budget
    print("2. fill() == auto_merge() on 300 random rankings; union never exceeds the budget")

    gold = load_questions(GOLD_JSONL)
    qs = [q for q in gold if q["type"] != "null"]
    for _ in range(200):
        q = rng.choice(qs)
        sel = rng.sample(flat, rng.randint(1, 12))
        chosen = [u.span[i] for i in sel]
        expect = [any(covered(s, chosen) for s in f["spans"]) for f in q["fragments"]]
        got = score(q, merge_ranges(chosen))
        assert got["retrieved"] == sum(expect)
    print("3. score() at 50% == chunk_ceiling.covered() on 200 random selections")

    for budget, exp in EXPECTED.items():
        res = []
        for ids, merge in ((flat, False), (r3, False), (r3, True)):
            done = {"scattered": 0, "control": 0}
            for q in qs:
                vital = [f for f in q["fragments"] if f["vital"]]
                need = [ids[i] for i in solve([u.span[i] for i in ids], vital, cost=[u.tokens([i]) for i in ids])[0]]
                sel = fill(u, need + [i for i in ids if i not in need], budget, merge)["selected"]
                done[q["type"]] += score(q, m.ranges(sel))["complete"]
            assert done["control"] == 5, (budget, done)
            res.append(done["scattered"])
        assert tuple(res) == exp, (budget, res, exp)
    print("4. ceilings reproduced: " + "; ".join(f"{b}: {e}" for b, e in EXPECTED.items()))

    ids = ["a", "b", "c"]
    # a and c tie at 1/61 + 1/63 (> b's 2/62); the tie goes to manual order
    assert rrf([["a", "b", "c"], ["c", "b", "a"]], ids) == ["a", "c", "b"]
    assert rrf([["b", "a", "c"], ["b", "c", "a"]], ids)[0] == "b"
    assert m.prompt_tokens("hello") == 13
    print("5. RRF toy cases; chat-template count of 'hello' = 13")

    whole = [(0, len(m.text))]
    for q in qs:
        inside, total = precision_tokens(m, q, oracle_ranges(q))
        assert inside == total > 0, q["id"]
        inside, total = precision_tokens(m, q, whole)
        assert (inside, total) == (m.range_tokens(gold_ranges(q)), m.range_tokens(whole)), q["id"]
    for _ in range(200):
        q = rng.choice(qs)
        rs = merge_ranges(u.span[i] for i in rng.sample(flat, rng.randint(1, 12)))
        g = set().union(*(range(a, b) for a, b in gold_ranges(q)))
        chars = set().union(*(range(a, b) for a, b in rs))
        starts = [s for s in u.tok_start if s in chars]
        assert precision_tokens(m, q, rs) == (sum(s in g for s in starts), len(starts)), q["id"]
    print("6. precision_tokens(): 1 on oracle contexts, gold share on the whole manual, "
          "direct token count on 200 random selections")


if __name__ == "__main__":
    main()
