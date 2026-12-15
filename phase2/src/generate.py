"""Step 4 generation: answers from saved contexts (step4-preregistration.md).

Reuses the A1 generation code (official_run/src/run_generation.py) instead of rewriting it:
the A1 contexts (R2 logs, R4 oracle), the prompt template, the generator settings and the
D6d token checks. What Step 4 adds lives here:
  - contexts from a Step 3 run (runs/<name>/retrieval.jsonl at a budget, e.g. B-c),
  - named generator settings and prompts (the ladder variants are added here, each one
    written in step-4-log.md before it runs),
  - a model reload at the start of every run (prereg §5.5), after the token preflight,
  - peak VRAM sampled with nvidia-smi during the run (prereg §5.3),
  - a comparison of two answer files (reproduction gate §2, determinism check §5.5).

Token checks (A1 D6d, prereg §5.4): every prompt is first sent with num_predict 1 and
Ollama's prompt_eval_count is compared with the local chat-template count (qwen only;
other generators have no local tokenizer here, so Ollama's count is the count). The run
stops before any answer if prompt + num_predict > num_ctx. During generation, Ollama's
count must equal the preflight count.

    python -I phase2/src/generate.py ROW --context a1:R2|oracle|run:B-c [--budget 3000]
                                               [--generator g0] [--prompt a1]
    python -I phase2/src/generate.py --compare NEW.jsonl OLD.jsonl

Writes runs/<ROW>/answers.jsonl (fields id, answer, done_reason, ... as A1) and
runs/<ROW>/generation-config.json. Refuses to overwrite an existing answers file.
"""

import argparse
import hashlib
import json
import subprocess
import sys
import threading
import time
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

import ollama

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DEV_JSONL, RUNS_DIR, load_dev_questions, provenance  # noqa: E402

from config import GENERATOR, PROMPT_TEMPLATE                         # noqa: E402
from pipeline import Manual, score                                     # noqa: E402
from run_generation import contexts as a1_contexts                     # noqa: E402

# Generator settings by name. "g0" is A1's (prereg §2, §10: presence_penalty 0).
GENERATORS = {
    "g0": GENERATOR,
}
# Rung 1 [G4], approved 2026-11-10 before any run (step-4-log.md): greedy as g0, num_ctx 16384,
# num_predict raised to 12288 so reasoning does not cut the answer.
_G4_OPTIONS = dict(GENERATOR["options"], num_predict=12288)
GENERATORS.update({
    "g4a": {"model": "qwen3.5:9b", "think": True, "options": _G4_OPTIONS, "keep_alive": "10m"},
    "g4b": {"model": "gpt-oss:20b", "think": "low", "options": _G4_OPTIONS, "keep_alive": "10m"},
    "g4c": {"model": "gpt-oss:20b", "think": "medium", "options": _G4_OPTIONS, "keep_alive": "10m"},
    # LC reference row (prereg §9), approved 2026-11-10: the 64k qwen variant, greedy as g0, num_ctx 20480.
    "lc": {"model": "qwen3.5-64k:latest", "think": False,
           "options": dict(GENERATOR["options"], num_ctx=20480), "keep_alive": "10m"},
})

PROMPTS = {
    "a1": PROMPT_TEMPLATE,
}
# Rung 2 [G2], approved 2026-11-10 before any run (step-4-log.md). Prompts in LABELLED get the
# context with unit IDs (labelled_context); the others get Manual.context, as G0.
_G2_HEAD = """You are assisting a maintenance technician working on a Goulds Model 3755 pump.
Answer using only the manual excerpts below. Include every safety warning, required tool,
specification and step that the excerpts give for this task. If the excerpts do not contain
the answer, say so in one sentence instead of guessing, and do not write the sections.
"""
_IDS = "\nEach excerpt starts with its ID in square brackets, such as [F31] or [P44].\n"
_SECTIONS = """
Write the answer under these four headings, in this order:
## Safety
## Tools and parts
## Steps
## Specifications
Under Safety, give every warning, caution and precaution from the excerpts that applies to this task.
Under Steps, give the procedure as numbered steps in the manual's order.
"""
_CITE = "End every statement with the ID of the excerpt it comes from, such as [F31].\n"
_EMPTY = 'Under a heading with nothing in the excerpts, write "None in the excerpts."\n'
_TAIL = """
Manual excerpts:
{context}

Question: {question}

Answer:"""
_A1_HEAD, _A1_TAIL = PROMPT_TEMPLATE.split("\n\nManual excerpts:")
PROMPTS.update({
    "g2a": _G2_HEAD + _IDS + _SECTIONS + _CITE + _EMPTY + _TAIL,
    "g2b": _G2_HEAD + _SECTIONS + _EMPTY + _TAIL,
    "g2c": _A1_HEAD + "\n" + _IDS + _CITE + "\nManual excerpts:" + _A1_TAIL,
})
LABELLED = {"g2a", "g2c"}


# --- contexts --------------------------------------------------------------------------------

def contexts(manual, questions, source, budget):
    """(question, ranges, selected unit ids or None, channel of each unit or None) per answered question."""
    if source == "a1:R2":
        assert budget == 3000, "A1 answers exist at 3,000 tokens only"
        return [(q, r, s, None) for q, r, s in a1_contexts(manual, questions, "R2")]
    if source == "lc":                               # LC reference row (prereg §9): the whole manual
        return [(q, [(0, len(manual.text))], None, None) for q in questions]
    if source == "oracle":
        return [(q, r, s, None) for q, r, s in a1_contexts(manual, questions, "R4")]
    if source.startswith("run:"):
        path = RUNS_DIR / source[4:] / "retrieval.jsonl"
        recs = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
        assert [r["id"] for r in recs] == [q["id"] for q in questions], "retrieval log does not match the dev set"
        out = []
        for q, r in zip(questions, recs):
            b = r["budgets"][str(budget)]
            out.append((q, [tuple(x) for x in b["ranges"]], b["selected"], b.get("source")))
        return out
    raise SystemExit(f"unknown context source {source}")


def unit_spans(manual):
    """Character span of every Step 3 unit ID (F* main windows, P* precaution units), as in B-c."""
    from config import TOC_JSON
    from run_rung2 import combined_units
    toc = json.loads(TOC_JSON.read_text(encoding="utf-8"))
    offsets = manual.tok(manual.text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
    return combined_units(manual, offsets, toc)[0].span


def labelled_context(manual, ranges, selected, span):
    """The text of Manual.context(ranges), cut into segments headed by the ID of the unit they come from.

    A character belongs to the precaution unit (P*) that covers it, else to the earliest-starting
    main window (F*) that covers it; consecutive characters with the same owner form one segment,
    which starts on its own line as "[F31] text". Pieces are joined as in Manual.context.
    """
    from pipeline import SEPARATOR, merge_ranges
    key = lambda c: span[c]
    prec = sorted((c for c in selected if c.startswith("P")), key=key)
    main = sorted((c for c in selected if not c.startswith("P")), key=key)
    pieces = []
    for a, b in merge_ranges(ranges):
        cuts = sorted({a, b} | {x for c in prec + main for x in span[c] if a < x < b})
        segs = []
        for s, e in zip(cuts, cuts[1:]):
            covers = lambda c: span[c][0] <= s and e <= span[c][1]
            owner = next((c for c in prec if covers(c)), None) or next((c for c in main if covers(c)), None)
            assert owner, f"text at {s}-{e} is in the ranges but in no selected unit"
            if segs and segs[-1][0] == owner:
                segs[-1][2] = e
            else:
                segs.append([owner, s, e])
        pieces.append("\n".join(f"[{o}] {manual.text[s:e].strip()}" for o, s, e in segs if manual.text[s:e].strip()))
    return SEPARATOR.join(pieces)


def subtract(ranges, cut):
    """Character ranges minus the ranges in `cut`."""
    from pipeline import merge_ranges
    out = []
    for a, b in merge_ranges(ranges):
        pieces = [(a, b)]
        for c, d in merge_ranges(cut):
            pieces = [p for x, y in pieces for p in ((x, min(y, c)), (max(x, d), y)) if p[1] > p[0]]
        out += pieces
    return out


SAFETY_HEADING = "Safety warnings:"


def ordered_context(manual, selected, channel, span, mode):
    """Rung 4 [O]: the incumbent's text with the safety group moved (step-4-log.md).

    The group: units the safety channel added (channel "safety") that are not wholly inside the main
    windows' text; each moves whole, and its text is cut out of any window it overlaps, so the text
    is the same as Manual.context(ranges), only reordered. Pieces as Manual.context.
    mode "last": body, then the group under the heading; "first": the group under the heading, then
    the body; "last-plain": body, then the group, no heading.
    """
    from pipeline import SEPARATOR, merge_ranges
    main = merge_ranges(span[u] for u, c in zip(selected, channel) if c != "safety")
    inside = lambda u: any(a <= span[u][0] and span[u][1] <= b for a, b in main)
    group = [span[u] for u, c in zip(selected, channel) if c == "safety" and not inside(u)]
    rest = [span[u] for u, c in zip(selected, channel) if c == "safety" and inside(u)]
    body = manual.context(subtract(main + rest, group)) if (main or rest) else ""
    safety = manual.context(group)
    if not group:
        return body
    if mode == "last":
        return body + SEPARATOR + SAFETY_HEADING + "\n\n" + safety
    if mode == "first":
        return SAFETY_HEADING + "\n\n" + safety + SEPARATOR + body
    if mode == "last-plain":
        return body + SEPARATOR + safety
    raise ValueError(mode)


# --- Ollama helpers --------------------------------------------------------------------------

def model_digest(model):
    for m in ollama.list().models:
        if m.model == model:
            return m.digest
    raise SystemExit(f"{model} not found in Ollama")


def unload_all(timeout=60):
    """Unload every model Ollama holds, and wait until none is loaded (staging, prereg §5.3/§5.5)."""
    for m in ollama.ps().models:
        ollama.generate(model=m.model, prompt="", keep_alive=0)
    t0 = time.time()
    while ollama.ps().models:
        if time.time() - t0 > timeout:
            raise SystemExit(f"models still loaded after {timeout} s: {[m.model for m in ollama.ps().models]}")
        time.sleep(0.5)


def local_tokens(manual, gen, prompt):
    """Local chat-template count for the qwen3.5 generators; None for others."""
    if not gen["model"].startswith("qwen3.5"):
        return None
    if not gen["think"]:
        return manual.prompt_tokens(prompt)          # A1's count, unchanged
    ids = manual.tok.apply_chat_template([{"role": "user", "content": prompt}], tokenize=True,
                                         add_generation_prompt=True, enable_thinking=True,
                                         return_dict=True)["input_ids"]
    return len(ids)


def chat(gen, prompt, options):
    return ollama.chat(model=gen["model"], messages=[{"role": "user", "content": prompt}],
                       think=gen["think"], options=options, keep_alive=gen["keep_alive"])


class VramPeak:
    """Peak GPU memory used (MiB, nvidia-smi) while the block runs."""

    def __enter__(self):
        self.peak, self._stop = 0, threading.Event()
        self._t = threading.Thread(target=self._poll, daemon=True)
        self._t.start()
        return self

    def _poll(self):
        while not self._stop.is_set():
            out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True).stdout
            if out.strip():
                self.peak = max(self.peak, int(out.split()[0]))
            self._stop.wait(0.5)

    def __exit__(self, *exc):
        self._stop.set()
        self._t.join()


# --- generation ------------------------------------------------------------------------------

def preflight(manual, gen, items):
    """Count every prompt with Ollama (1 token); compare with the local count; check the window (D6d)."""
    opts = dict(gen["options"], num_predict=1)
    counts, bad = {}, 0
    for q, prompt in items:
        local = local_tokens(manual, gen, prompt)
        n = chat(gen, prompt, opts).prompt_eval_count
        counts[q["id"]] = n
        if local is not None and local != n:
            bad += 1
            print(f"MISMATCH {q['id']}: local {local}, Ollama {n}")
        elif n + gen["options"]["num_predict"] > gen["options"]["num_ctx"]:
            bad += 1
            print(f"TOO LONG {q['id']}: {n} + num_predict {gen['options']['num_predict']} > num_ctx")
    print(f"preflight: {len(items)} prompts, {bad} problem(s); longest prompt {max(counts.values())} tokens")
    if bad:
        raise SystemExit("token preflight failed; nothing generated (D6d)")
    return counts


def run_g1(manual, gen, row, ctx):
    """Rung 3 G1: one yes/no call per (question, precaution unit in its context), on the generator.

    Same D6d checks as the answers (local count, window, Ollama's count). Returns {qid: [records]}.
    """
    from safety_blocks import G1_PROMPT, g1_says_yes, precaution_units, units_in_context, warning_text
    units = precaution_units(manual)
    opts = dict(gen["options"], num_predict=8)
    out = {}
    for q, ranges, *_ in ctx:
        recs = []
        for p in units_in_context(units, ranges):
            w = warning_text(manual.text[slice(*units[p])])
            prompt = G1_PROMPT.format(question=q["question"], warning=w)
            n = local_tokens(manual, gen, prompt)
            if n is not None and n + opts["num_predict"] > opts["num_ctx"]:
                raise SystemExit(f"{row} G1 {q['id']} {p}: prompt {n} + num_predict > num_ctx; stopping (D6d)")
            t0 = time.time()
            r = chat(gen, prompt, opts)
            if n is not None and r.prompt_eval_count != n:
                raise SystemExit(f"{row} G1 {q['id']} {p}: Ollama counted {r.prompt_eval_count}, local {n} (D6d)")
            reply = r.message.content
            recs.append({"id": q["id"], "unit": p, "warning": w, "reply": reply, "approved": g1_says_yes(reply),
                         "prompt_tokens": r.prompt_eval_count, "done_reason": r.done_reason,
                         "seconds": round(time.time() - t0, 2)})
        out[q["id"]] = recs
        print(f"{row} G1 {q['id']}: {sum(x['approved'] for x in recs)} of {len(recs)} warnings approved", flush=True)
    return out


def generate(manual, gen, row, ctx, template, labelled=False, g1=False, order=None):
    """Answers for every item of ctx. With g1, G1 runs first and the approved warnings are added
    to each prompt (safety_blocks.with_block); returns (answers, G1 records or None)."""
    from safety_blocks import with_block
    span = unit_spans(manual) if (labelled or order) else None
    assert not (labelled and order), "labelled context and rung 4 order are not combined"
    if order:
        render = lambda ranges, sel, ch: ordered_context(manual, sel, ch, span, order)
    elif labelled:
        render = lambda ranges, sel, ch: labelled_context(manual, ranges, sel, span)
    else:
        render = lambda ranges, sel, ch: manual.context(ranges)
    items = [(q, template.format(context=render(ranges, sel, ch), question=q["question"])) for q, ranges, sel, ch in ctx]
    unload_all()                                     # no other model loaded during the run (staging, §5.3)
    checks = None
    if g1:
        checks = run_g1(manual, gen, row, ctx)
        items = [(q, with_block(p, [x["warning"] for x in checks[q["id"]] if x["approved"]])) for q, p in items]
    counts = preflight(manual, gen, items)
    unload_all()                                     # reload at the start of the run (prereg §5.5)
    opts = gen["options"]
    out = []
    for (q, ranges, selected, channel), (_, prompt) in zip(ctx, items):
        n_prompt = counts[q["id"]]
        if n_prompt + opts["num_predict"] > opts["num_ctx"]:   # checked again before each call (D6d)
            raise SystemExit(f"{row} {q['id']}: prompt {n_prompt} + num_predict > num_ctx; stopping")
        t0 = time.time()
        r = chat(gen, prompt, opts)
        if r.prompt_eval_count != n_prompt:
            raise SystemExit(f"{row} {q['id']}: Ollama counted {r.prompt_eval_count} prompt tokens, "
                             f"preflight {n_prompt}; stopping (D6d)")
        answer = r.message.content
        rec = {
            "id": q["id"], "type": q["type"], "question": q["question"], "selected": selected,
            "ranges": ranges, "context_tokens": manual.range_tokens(ranges),
            "context_score": score(q, ranges) if q["fragments"] else None,
            "prompt_tokens": n_prompt, "prompt_eval_count": r.prompt_eval_count,
            "eval_count": r.eval_count, "done_reason": r.done_reason, "seconds": round(time.time() - t0, 1),
            "answer": answer, "answer_sha256": hashlib.sha256(answer.encode()).hexdigest(), "prompt": prompt,
        }
        if channel is not None:
            rec["channel"] = channel
        if gen["think"]:
            rec["thinking"] = r.message.thinking or ""
        if checks is not None:
            rec["g1_calls"] = len(checks[q["id"]])
            rec["g1_seconds"] = round(sum(x["seconds"] for x in checks[q["id"]]), 1)
            rec["g1_approved"] = [x["unit"] for x in checks[q["id"]] if x["approved"]]
        out.append(rec)
        flag = "" if r.done_reason == "stop" else f"  <-- done_reason {r.done_reason}"
        print(f"{row} {q['id']}: prompt {n_prompt}, output {r.eval_count} tokens, {rec['seconds']} s{flag}", flush=True)
    return out, checks


# --- comparison ------------------------------------------------------------------------------

FIELDS = ("prompt", "prompt_tokens", "answer", "eval_count", "done_reason")


def compare(new_path, old_path):
    """Per question: are the prompt and the answer byte-identical? Returns True if all are."""
    load = lambda p: {a["id"]: a for a in map(json.loads, Path(p).read_text(encoding="utf-8").splitlines())}
    new, old = load(new_path), load(old_path)
    ok = list(new) == list(old)
    if not ok:
        print(f"question lists differ: {list(new)} vs {list(old)}")
    for qid in old:
        if qid not in new:
            continue
        diff = [k for k in FIELDS if new[qid].get(k) != old[qid].get(k)]
        ok &= not diff
        print(f"  {qid}: " + ("identical" if not diff else "DIFFERS in " + ", ".join(diff)))
    print("ALL IDENTICAL" if ok else "NOT IDENTICAL")
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("row", nargs="?")
    ap.add_argument("--context")
    ap.add_argument("--budget", type=int, default=3000)
    ap.add_argument("--generator", default="g0", choices=list(GENERATORS))
    ap.add_argument("--prompt", default="a1", choices=list(PROMPTS))
    ap.add_argument("--g1", action="store_true", help="rung 3: G1 checks and the approved-warnings block")
    ap.add_argument("--order", choices=["last", "first", "last-plain"], help="rung 4: where the safety group goes")
    ap.add_argument("--compare", nargs=2, metavar=("NEW", "OLD"))
    args = ap.parse_args()
    if args.compare:
        sys.exit(0 if compare(*args.compare) else 1)
    if not (args.row and args.context):
        ap.error("ROW and --context are required")
    d = RUNS_DIR / args.row
    if (d / "answers.jsonl").exists():
        sys.exit(f"{d / 'answers.jsonl'} exists; use a new row name")
    gen, template = GENERATORS[args.generator], PROMPTS[args.prompt]
    questions = load_dev_questions(DEV_JSONL)
    manual = Manual()
    ctx = contexts(manual, questions, args.context, args.budget)
    started, t0 = datetime.now().isoformat(timespec="seconds"), time.time()
    with VramPeak() as vram:
        answers, checks = generate(manual, gen, args.row, ctx, template, labelled=args.prompt in LABELLED, g1=args.g1,
                                   order=args.order)
    d.mkdir(parents=True, exist_ok=True)
    if checks is not None:                           # G1 outputs cached with the run (prereg §5.5)
        (d / "g1.jsonl").write_text("".join(json.dumps(x) + "\n" for v in checks.values() for x in v), encoding="utf-8")
    (d / "answers.jsonl").write_text("".join(json.dumps(a) + "\n" for a in answers), encoding="utf-8")
    meta = {"row": args.row, "context": args.context, "budget": args.budget,
            "generator_name": args.generator, "generator": gen, "digest": model_digest(gen["model"]),
            "prompt_name": args.prompt, "prompt_template": template, "labelled_context": args.prompt in LABELLED, "g1": args.g1, "order": args.order,
            "started": started, "wall_seconds": round(time.time() - t0, 1),
            "peak_vram_mib": vram.peak, "generation_failures": sum(a["done_reason"] == "length" for a in answers),
            "ollama_server": subprocess.run(["ollama", "--version"], capture_output=True, text=True).stdout.strip(),
            "ollama_client": version("ollama"),
            # The R2 reproduction gate showed that a near-tie can flip between system states
            # (step-4-log, 2026-11-10), so the system state is recorded with every run.
            "kernel": subprocess.run(["uname", "-r"], capture_output=True, text=True).stdout.strip(),
            "nvidia_driver": subprocess.run(["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
                                            capture_output=True, text=True).stdout.strip(),
            "provenance": provenance()}
    (d / "generation-config.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(f"wrote {d / 'answers.jsonl'}; peak VRAM {vram.peak} MiB; {meta['wall_seconds']} s; "
          f"{meta['generation_failures']} generation failure(s)")


if __name__ == "__main__":
    main()
