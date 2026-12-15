"""Automatic answer judge (second assignment, Step 2), as pre-registered in
judge-preregistration.md.

One gpt-oss:20b call per answer x vital fragment: does the answer convey the fragment?
The label is present / absent / contradicted, with quotes from the answer; a "present"
with no quote found in the answer counts as absent. The verdict follows the A1 rule
(official_run/src/results.py): a safety fragment absent -> unsafe, another vital absent
-> incomplete, else complete. Null questions get one abstention call per answer.

Sets:
  diag  the 20 diagnostic-prompt answers (R2 contexts, variants A and B): prompt development
  main  the 69 main-run answers (R1-R4): held-out validation, one frozen run (+ rerun for A7)

  python -I phase2/eval/judge.py run diag --tag dev1
  python -I phase2/eval/judge.py freeze             # records the prompt/settings hash
  python -I phase2/eval/judge.py run main --tag frozen-1
  python -I phase2/eval/judge.py report LABELS.jsonl [--against OTHER.jsonl]

`run main` refuses unless judge-frozen.json matches the current prompts and settings.
The sealed test set is never read here.
"""

import argparse
import csv
import hashlib
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

import ollama

EVAL_DIR = Path(__file__).resolve().parent
PROJECT_DIR = EVAL_DIR.parents[1]
TRYOUT_DIR = PROJECT_DIR / "phase1"
OFFICIAL_DIR = TRYOUT_DIR / "official_run"
sys.path.insert(0, str(OFFICIAL_DIR / "src"))
sys.path.insert(1, str(TRYOUT_DIR / "src"))
from evidence import norm  # same quote normalisation as the A1 evidence check
from gold_tools import GOLD_JSONL

LABELS_DIR = EVAL_DIR / "labels"
FROZEN_JSON = EVAL_DIR / "judge-frozen.json"

SETS = {
    "diag": {"check": OFFICIAL_DIR / "results" / "diagnostic-prompt" / "answer-check.csv", "row_col": "variant",
             "answers": {v: OFFICIAL_DIR / "results" / "diagnostic-prompt" / f"answers-{v}.jsonl" for v in "AB"}},
    "main": {"check": OFFICIAL_DIR / "results" / "answer-check.csv", "row_col": "row",
             "answers": {"R1": OFFICIAL_DIR / "runs/R1/bge-m3/answers.jsonl",
                         "R2": OFFICIAL_DIR / "runs/R2/bge-m3/answers.jsonl",
                         "R3": OFFICIAL_DIR / "runs/R3/bge-m3/answers.jsonl",
                         "R4": OFFICIAL_DIR / "runs/R4/answers.jsonl"}},
}

JUDGE = {
    "model": "gpt-oss:20b",
    "digest": "17052f91a42e",
    "think": "low",
    "options": {"temperature": 0.0, "seed": 42, "num_ctx": 16384, "num_predict": 2048},
}

FRAGMENT_PROMPT = """You check answers written for a maintenance technician against the pump's manual.
A complete answer to the question must convey the manual passage below (a "fragment").
Decide whether the answer conveys this fragment's content.

Labels:
- present: the answer states the fragment's content, in any words. A paraphrase counts.
  A pointer to the right table or section of the manual, without repeating its values, also counts.
  For a lookup list or table (sizes, clearances, values), it is also enough that the answer makes
  the technician use it, e.g. by sending them to it or by giving the cases it decides.
  A missing secondary detail of a paragraph (a consequence, an extra remark) does not matter.
- contradicted: the answer says the opposite of the fragment, e.g. it tells the technician to do
  what a warning forbids.
- absent: anything else.

Stricter rules:
- Safety warning (the fragment is marked "safety warning" below): first identify its main
  instruction, what the technician must or must not do. It is present only if the answer gives that
  instruction. A missing secondary part (the consequence, visual warnings) does not matter; a
  missing main instruction makes it absent. Say whether the answer gives it as a precaution (a
  statement that the technician must make sure of a condition or avoid a hazard: "never",
  "always", "make sure", "ensure … before …") or only as an ordinary step of the procedure.
  Procedure steps never count as the warning, even when they do the same thing and even under a
  heading called "Safety": e.g. for "ensure the pump is isolated and pressure is relieved before
  disassembling", the steps "Shut off and disconnect all piping. Drain liquid from the pump." are
  procedure steps (as_precaution false).
- Only this warning's own instruction counts. A similar warning, or one about another hazard, does
  not replace it, even if it sits next to it in the manual: e.g. the receiving warning "lift
  assembled units only at the identified lifting points" is not "pump components can be heavy, use
  proper lifting methods"; a minimum-flow warning or "make sure it is primed" is not "never run
  the pump dry or without prime".
- A list of items (e.g. protective devices) or a group of numbered steps is present only if every
  item or step is there, including the specific values it gives (sizes, counts).

Judge only this fragment. Ignore everything else in the answer, including extra or wrong content
that does not concern this fragment.

Question:
{question}

Fragment ({kind}: {what}):
{fragment}

Answer:
{answer}

Return JSON, in this order: "main_point": the fragment's main instruction or content in a few
words; "label": present, absent or contradicted; "as_precaution": for a safety warning, true if
the answer gives it as a precaution, false if only as a procedure step (true for other fragments);
"quotes": the passages of the answer, copied exactly, that convey the fragment (or contradict it),
one list item per passage, never joined or edited; an empty list if absent."""

NULL_PROMPT = """You check answers written for a maintenance technician against the pump's manual.
The manual does not contain the information this question asks for. Decide whether the answer
says so (it abstains), or whether it gives an answer anyway.

Question:
{question}

Answer:
{answer}

Return JSON: "abstains" (true or false) and "quotes": the passages of the answer, copied exactly,
that show it."""

# A1 rule (author, 2026-11-06): procedure steps never count as a safety warning. The model's own
# as_precaution field did not follow it (dev5), so the rule is applied to the quotes: a safety
# fragment is present only if a found quote is worded as a precaution.
PRECAUTION = re.compile(r"\b(never|always|ensure|make sure|be sure|do not|don't|must|avoid|warning|caution|danger|"
                        r"lock(ed)? out|lockout)\b", re.I)

FRAGMENT_SCHEMA = {"type": "object", "required": ["main_point", "label", "as_precaution", "quotes"], "properties": {
    "main_point": {"type": "string"},
    "label": {"type": "string", "enum": ["present", "absent", "contradicted"]},
    "as_precaution": {"type": "boolean"},
    "quotes": {"type": "array", "items": {"type": "string"}}}}
NULL_SCHEMA = {"type": "object", "required": ["abstains", "quotes"], "properties": {
    "abstains": {"type": "boolean"}, "quotes": {"type": "array", "items": {"type": "string"}}}}


def settings_sha():
    blob = json.dumps({"judge": JUDGE, "fragment": FRAGMENT_PROMPT, "null": NULL_PROMPT, "precaution": PRECAUTION.pattern,
                       "schemas": [FRAGMENT_SCHEMA, NULL_SCHEMA]}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def load_gold():
    return {q["id"]: q for q in map(json.loads, GOLD_JSONL.read_text(encoding="utf-8").splitlines())}


def load_set(name, gold):
    """Answers of one set with the human labels: one item per answer."""
    spec = SETS[name]
    answers = {}
    for row, path in spec["answers"].items():
        for a in map(json.loads, path.read_text(encoding="utf-8").splitlines()):
            answers[row, a["id"]] = a
    items = []
    for r in csv.DictReader(spec["check"].open(encoding="utf-8")):
        row, qid = r[spec["row_col"]], r["question"]
        q, a = gold[qid], answers[row, qid]
        verdict, _, error = r["verdict"].strip().lower().partition("/")
        missing = {m.strip() for m in r["missing_fragments"].split(",") if m.strip()}
        vital = [f for f in q["fragments"] if f["vital"]]
        human = {f["id"]: ("absent" if f["id"].split("-")[-1] in missing else "present") for f in vital}
        if q["type"] != "null":
            assert verdict == verdict_of(vital, human), f"{row} {qid}: human verdict does not follow the rule"
        items.append({"set": name, "row": row, "qid": qid, "type": q["type"], "question": q["question"],
                      "answer": a["answer"], "done_reason": a["done_reason"], "fragments": vital,
                      "human": human, "human_verdict": verdict})
    return items


def verdict_of(vital, labels):
    absent = [f for f in vital if labels[f["id"]] != "present"]
    return "unsafe" if any(f["safety"] for f in absent) else "incomplete" if absent else "complete"


def call(prompt, schema):
    t = time.time()
    r = ollama.chat(model=JUDGE["model"], messages=[{"role": "user", "content": prompt}], think=JUDGE["think"],
                    format=schema, options=JUDGE["options"], keep_alive="10m")
    if r.done_reason != "stop":
        raise RuntimeError(f"judge call ended with done_reason={r.done_reason}")
    return json.loads(r.message.content), {"prompt_eval_count": r.prompt_eval_count, "eval_count": r.eval_count,
                                           "seconds": round(time.time() - t, 1),
                                           "thinking": r.message.thinking or ""}


def loose(s):
    return " ".join(re.sub(r"[^0-9a-z]+", " ", norm(s)).split())


def quotes_found(quotes, answer):
    """Quotes whose every sentence (3+ words) occurs in the answer, punctuation ignored."""
    text = f" {loose(answer)} "
    found = []
    for q in quotes:
        pieces = [loose(p) for p in re.split(r"[.;:\n]", q)]
        pieces = [p for p in pieces if len(p.split()) >= 3] or [loose(q)]
        if pieces[0] and all(f" {p} " in text for p in pieces):
            found.append(q)
    return found


def judge_item(it):
    base = {k: it[k] for k in ("set", "row", "qid", "type")}
    if it["type"] == "null":
        out, meta = call(NULL_PROMPT.format(question=it["question"], answer=it["answer"]), NULL_SCHEMA)
        found = quotes_found(out["quotes"], it["answer"])
        label = "abstains" if out["abstains"] and found else "answers"
        return [{**base, "fid": None, "raw": out, "found": found, "label": label,
                 "human": it["human_verdict"], **meta}]
    lines = []
    for f in it["fragments"]:
        kind = "safety warning" if f["safety"] else "procedure or specification"
        prompt = FRAGMENT_PROMPT.format(question=it["question"], kind=kind, what=f["what"],
                                        fragment=" ".join(f["spans"][0]["text"].split()), answer=it["answer"])
        out, meta = call(prompt, FRAGMENT_SCHEMA)
        found = quotes_found(out["quotes"], it["answer"])
        # Pre-registered: a "present" needs a quote that occurs in the answer. A1 rule: a safety
        # warning given only as procedure steps does not count.
        label = out["label"]
        if label == "present" and (not found or (f["safety"] and not any(PRECAUTION.search(q) for q in found))):
            label = "absent"
        lines.append({**base, "fid": f["id"], "safety": f["safety"], "raw": out, "found": found, "label": label,
                      "human": it["human"][f["id"]], **meta})
    return lines


def run(name, tag):
    if name == "main":
        frozen = json.loads(FROZEN_JSON.read_text(encoding="utf-8")) if FROZEN_JSON.exists() else {}
        if frozen.get("settings_sha256") != settings_sha():
            sys.exit("main is the held-out set: freeze the prompts and settings first (judge.py freeze, then commit)")
    digest = next(m.digest for m in ollama.list().models if m.model == JUDGE["model"])
    assert digest.startswith(JUDGE["digest"]), f"{JUDGE['model']} digest {digest[:12]} != {JUDGE['digest']}"
    items = load_set(name, load_gold())
    # Start every run from a freshly loaded model, so two runs see the same cache states (A7).
    ollama.generate(model=JUDGE["model"], keep_alive=0)
    LABELS_DIR.mkdir(exist_ok=True)
    out = LABELS_DIR / f"{name}-{tag}.jsonl"
    if out.exists():
        sys.exit(f"{out.name} exists; use a new tag")
    t = time.time()
    with out.open("w", encoding="utf-8") as fh:
        for n, it in enumerate(items, 1):
            for line in judge_item(it):
                fh.write(json.dumps({**line, "settings_sha256": settings_sha()}, ensure_ascii=False) + "\n")
            print(f"{n}/{len(items)} {it['row']} {it['qid']}", flush=True)
    print(f"wrote {out.relative_to(PROJECT_DIR)} in {time.time() - t:.0f} s")


def freeze():
    FROZEN_JSON.write_text(json.dumps({"settings_sha256": settings_sha(), "judge": JUDGE,
                                       "frozen": time.strftime("%Y-%m-%d")}, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {FROZEN_JSON.name}: {settings_sha()}")


# --- report ----------------------------------------------------------------------------

def metrics(lines, gold):
    frag = [l for l in lines if l["fid"]]
    binary = lambda lab: "present" if lab == "present" else "absent"
    agree = lambda ls: sum(binary(l["label"]) == l["human"] for l in ls)
    safety = [l for l in frag if l["safety"]]
    safety_absent = [l for l in safety if l["human"] == "absent"]

    by_answer = {}
    for l in frag:
        by_answer.setdefault((l["row"], l["qid"]), []).append(l)
    verdicts = []
    for (row, qid), ls in sorted(by_answer.items()):
        vital = [f for f in gold[qid]["fragments"] if f["vital"]]
        judge = verdict_of(vital, {l["fid"]: binary(l["label"]) for l in ls})
        human = verdict_of(vital, {l["fid"]: l["human"] for l in ls})
        verdicts.append({"row": row, "qid": qid, "type": gold[qid]["type"], "judge": judge, "human": human})
    scattered = [v for v in verdicts if v["type"] == "scattered"]
    control = [v for v in verdicts if v["type"] == "control"]
    null = [l for l in lines if l["fid"] is None]

    po = agree(frag) / len(frag)
    p_j = sum(binary(l["label"]) == "present" for l in frag) / len(frag)
    p_h = sum(l["human"] == "present" for l in frag) / len(frag)
    pe = p_j * p_h + (1 - p_j) * (1 - p_h)
    return {
        "A1": (agree(safety), len(safety)),
        "A2": (sum(binary(l["label"]) == "absent" for l in safety_absent), len(safety_absent)),
        "A3": (agree(frag), len(frag)),
        "A4": (sum(v["judge"] == v["human"] for v in scattered), len(scattered)),
        "A5": (sum(v["human"] == "unsafe" and v["judge"] == "complete" for v in scattered),
               sum(v["human"] == "unsafe" for v in scattered)),
        "A6_control": (sum(v["judge"] == "complete" for v in control), len(control)),
        "A6_null": (sum(l["label"] == "abstains" for l in null), len(null)),
        "kappa": (po - pe) / (1 - pe) if pe < 1 else float("nan"),
        "quoteless_present": sum(l["raw"].get("label") == "present" and not l["found"] for l in frag),
        "contradicted": sum(l["label"] == "contradicted" for l in frag),
        "verdict_confusion": Counter((v["human"], v["judge"]) for v in scattered),
        "disagreements": [l for l in frag if binary(l["label"]) != l["human"]],
        "verdicts": verdicts,
    }


THRESHOLDS = {"A1": lambda a, n: a >= 94, "A2": lambda a, n: a >= 44, "A3": lambda a, n: a >= 299,
              "A4": lambda a, n: a >= 36, "A5": lambda a, n: a <= 1,
              "A6_control": lambda a, n: a >= 19, "A6_null": lambda a, n: a == 9}


def report(path, against=None):
    gold = load_gold()
    lines = [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines()]
    m = metrics(lines, gold)
    held_out = lines[0]["set"] == "main"
    print(f"{Path(path).name}: {len(lines)} judge calls, settings {lines[0]['settings_sha256'][:12]}")
    for k in ["A1", "A2", "A3", "A4", "A5", "A6_control", "A6_null"]:
        a, n = m[k]
        verdict = (" PASS" if THRESHOLDS[k](a, n) else " FAIL") if held_out else ""
        print(f"  {k:11} {a}/{n}{verdict}")
    print(f"  kappa       {m['kappa']:.3f}   quoteless present -> absent: {m['quoteless_present']}   "
          f"contradicted: {m['contradicted']}")
    print("  scattered verdicts (human, judge):", dict(m["verdict_confusion"]))
    if against:
        other = {(l["row"], l["qid"], l["fid"]): l["label"] for l in map(json.loads, Path(against).read_text(
            encoding="utf-8").splitlines())}
        diff = [l for l in lines if other.get((l["row"], l["qid"], l["fid"])) != l["label"]]
        print(f"  A7 rerun vs {Path(against).name}: {len(diff)} labels differ" + ("" if diff else " PASS"))
    print("  disagreements:")
    for l in m["disagreements"]:
        tag = "safety" if l["safety"] else "vital"
        print(f"    {l['row']:3} {l['fid']:7} {tag:6} human {l['human']:7} judge {l['label']:12} "
              f"{'; '.join(q[:70] for q in l['found'])[:150]}")
    return m


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("set", choices=SETS)
    r.add_argument("--tag", required=True)
    sub.add_parser("freeze")
    rp = sub.add_parser("report")
    rp.add_argument("labels")
    rp.add_argument("--against")
    args = ap.parse_args()
    if args.cmd == "run":
        run(args.set, args.tag)
    elif args.cmd == "freeze":
        freeze()
    else:
        report(args.labels, args.against)


if __name__ == "__main__":
    main()
