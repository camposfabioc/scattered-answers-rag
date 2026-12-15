"""Automatic answer judge v2 (second assignment, before Step 4), as pre-registered in
judge2-preregistration.md.

One gpt-6-luna call (OpenAI Responses API, strict JSON schema) per answer x vital fragment:
does the answer convey the fragment? Label present / absent / contradicted, with quotes copied
from the answer. Rules applied in code (RULES_IN_CODE below) turn some "present" into "absent".
The verdict follows the A1 rule (official_run/src/results.py): a safety fragment absent ->
unsafe, another vital absent -> incomplete, else complete. Null questions get one abstention
call per answer.

Development data: the 89 human verdicts (69 main-run + 20 diagnostic-prompt answers). They
carry no validation weight; validation is on the author's manual verdicts of the Step 4 finalists.

  python -I phase2/eval/judge2.py dev --prompt p1 --effort low --tag dev1
  python -I phase2/eval/judge2.py report labels-v2/dev-dev1.jsonl [--against OTHER.jsonl]
  python -I phase2/eval/judge2.py cost
  python -I phase2/eval/judge2.py freeze --prompt pN --effort E --dev-labels L  # only once the gate is met
  python -I phase2/eval/judge2.py score ANSWERS.jsonl --tag T --phase triage|validation  # frozen only

The sealed test set is never read here: the only gold file is the development gold set.
The API key comes from .env at the repository root and is never printed or logged.
"""

import argparse
import csv
import hashlib
import inspect
import json
import math
import os
import re
import sys
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
PROJECT_DIR = EVAL_DIR.parents[1]
TRYOUT_DIR = PROJECT_DIR / "phase1"
OFFICIAL_DIR = TRYOUT_DIR / "official_run"
sys.path.insert(0, str(OFFICIAL_DIR / "src"))
sys.path.insert(1, str(TRYOUT_DIR / "src"))
from evidence import norm  # same quote normalisation as the A1 evidence check
from gold_tools import GOLD_JSONL

PROMPTS_DIR = EVAL_DIR / "prompts-v2"
LABELS_DIR = EVAL_DIR / "labels-v2"
USAGE_LOG = LABELS_DIR / "usage.jsonl"
FROZEN_JSON = EVAL_DIR / "judge2-frozen.json"

MODEL = "gpt-6-luna"
PRICE_IN, PRICE_OUT = 0.10 / 1e6, 0.50 / 1e6  # USD per token, standard tier (probe_openai.py); cache discount ignored
MAX_OUTPUT_TOKENS = 6000
DEV_BUDGET = 1.50  # pre-registration §7: development <= US$ 1.50
BUDGETS = {"dev": DEV_BUDGET, "triage": 1.00, "validation": 0.50}  # §7 allocation of the US$ 3
WORKERS = 8

SETS = {
    "diag": {"check": OFFICIAL_DIR / "results" / "diagnostic-prompt" / "answer-check.csv", "row_col": "variant",
             "answers": {v: OFFICIAL_DIR / "results" / "diagnostic-prompt" / f"answers-{v}.jsonl" for v in "AB"}},
    "main": {"check": OFFICIAL_DIR / "results" / "answer-check.csv", "row_col": "row",
             "answers": {"R1": OFFICIAL_DIR / "runs/R1/bge-m3/answers.jsonl",
                         "R2": OFFICIAL_DIR / "runs/R2/bge-m3/answers.jsonl",
                         "R3": OFFICIAL_DIR / "runs/R3/bge-m3/answers.jsonl",
                         "R4": OFFICIAL_DIR / "runs/R4/answers.jsonl"}},
}

# --- rules applied in code -----------------------------------------------------------------
# R1 (annotation rule 1, pre-registered): procedure steps never count as a safety warning. A
# safety fragment is present only if one of its found quotes is worded as a precaution. The
# word list starts from v1's and is part of the frozen hash.
PRECAUTION = re.compile(r"\b(never|always|ensure|make sure|be sure|do not|don't|must|avoid|warning|caution|danger|"
                        r"lock(ed)? out|lockout|"
                        # added in development (dev1): plain warning wording that v1's list missed
                        r"not|no|wear|hazards?|hazardous|risks?|injury|injuries|explosive|explosion|"
                        r"(may|can|could|will) (result|cause|lead))\b", re.I)
RULES_IN_CODE = [
    "R0 quote check: 'present' needs at least one quote found in the answer (every sentence of 3+ words "
    "occurs in the answer, punctuation and markdown ignored; a sentence of 8+ words may instead match a stretch "
    "of the answer with word-level similarity >= 0.9); otherwise 'absent'. Same for 'abstains'.",
    "R1 precaution wording (annotation rule 1): a safety fragment is 'present' only if a found quote matches "
    "PRECAUTION; otherwise 'absent'.",
    "R2 'contradicted' counts as absent in the verdict (a contradicted safety fragment makes the answer unsafe).",
    "R1 word list extended in development (dev1): not, no, wear, hazard(s), hazardous, risk(s), injury, injuries, "
    "explosive, explosion, may/can/could/will result/cause/lead; v1's list rejected 11 warnings the human "
    "marked present ('wear heavy work gloves', 'it is not OK to run ...', 'may result in ...').",
]

FRAGMENT_SCHEMA = {"type": "object", "additionalProperties": False,
                   "required": ["main_point", "reasoning", "label", "quotes"], "properties": {
                       "main_point": {"type": "string"},
                       "reasoning": {"type": "string"},
                       "label": {"type": "string", "enum": ["present", "absent", "contradicted"]},
                       "quotes": {"type": "array", "items": {"type": "string"}}}}
NULL_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["reasoning", "abstains", "quotes"],
               "properties": {"reasoning": {"type": "string"}, "abstains": {"type": "boolean"},
                              "quotes": {"type": "array", "items": {"type": "string"}}}}


def prompts(version):
    return {k: (PROMPTS_DIR / f"{k}-{version}.txt").read_text(encoding="utf-8").strip()
            for k in ("fragment", "null")}


# --- answer reading (frozen with the prompt) ------------------------------------------------

def answer_text(a):
    """The final answer text the judge reads. A1 answers: the `answer` field as generated."""
    return a["answer"].strip()


def fragment_input(question, f, answer):
    kind = "safety warning" if f["safety"] else "procedure or specification"
    text = " ".join(f["spans"][0]["text"].split())
    return (f"QUESTION:\n{question}\n\nANSWER:\n{answer}\n\n"
            f"MANUAL FRAGMENT (kind: {kind}; topic: {f['what']}):\n{text}")


def null_input(question, answer):
    return f"QUESTION:\n{question}\n\nANSWER:\n{answer}"


# --- loaders, quote check, verdict rule (as judge.py v1) -------------------------------------

def load_gold():
    return {q["id"]: q for q in map(json.loads, GOLD_JSONL.read_text(encoding="utf-8").splitlines())}


def verdict_of(vital, labels):
    absent = [f for f in vital if labels[f["id"]] != "present"]
    return "unsafe" if any(f["safety"] for f in absent) else "incomplete" if absent else "complete"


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
        verdict = r["verdict"].strip().lower().partition("/")[0]
        missing = {m.strip() for m in r["missing_fragments"].split(",") if m.strip()}
        vital = [f for f in q["fragments"] if f["vital"]]
        human = {f["id"]: ("absent" if f["id"].split("-")[-1] in missing else "present") for f in vital}
        if q["type"] != "null":
            assert verdict == verdict_of(vital, human), f"{row} {qid}: human verdict does not follow the rule"
        items.append({"set": name, "row": row, "qid": qid, "type": q["type"], "question": q["question"],
                      "answer": answer_text(a), "done_reason": a["done_reason"], "fragments": vital,
                      "human": human, "human_verdict": verdict})
    return items


def loose(s):
    return " ".join(re.sub(r"[^0-9a-z]+", " ", norm(s)).split())


QUOTE_SIMILARITY = 0.9  # added in development (dev3): tolerate small copying slips, word level


def piece_in(piece, text, words):
    """A sentence piece occurs in the answer: exactly, or as a stretch of the answer whose word-level
    similarity is >= QUOTE_SIMILARITY (a dropped, added or changed word in a long sentence)."""
    if f" {piece} " in text:
        return True
    pw = piece.split()
    n = len(pw)
    if n < 8:  # short pieces must match exactly
        return False
    sm = SequenceMatcher(autojunk=False)
    sm.set_seq2(pw)
    for size in range(max(1, n - 2), n + 3):
        for i in range(0, max(1, len(words) - size + 1)):
            window = words[i:i + size]
            if window[0] not in pw[:3] and window[-1] not in pw[-3:]:
                continue
            sm.set_seq1(window)
            if sm.ratio() >= QUOTE_SIMILARITY:
                return True
    return False


def quotes_found(quotes, answer):
    """Quotes whose every sentence (3+ words) occurs in the answer, punctuation and markdown ignored."""
    text = f" {loose(answer)} "
    words = text.split()
    found = []
    for q in quotes:
        pieces = [loose(p) for p in re.split(r"[.;:\n]", q)]
        pieces = [p for p in pieces if len(p.split()) >= 3] or [loose(q)]
        if pieces[0] and all(piece_in(p, text, words) for p in pieces):
            found.append(q)
    return found


def apply_rules(f, out, found):
    """Final label of one fragment call, and which code rule (if any) changed it."""
    label = out["label"]
    if label != "present":
        return label, None
    if not found:
        return "absent", "R0"
    if f["safety"] and not any(PRECAUTION.search(q) for q in found):
        return "absent", "R1"
    return label, None


# --- API calls, usage and budget --------------------------------------------------------------

_lock = threading.Lock()
_client = None


def client():
    global _client
    if _client is None:
        from dotenv import load_dotenv
        from openai import OpenAI
        load_dotenv(PROJECT_DIR / ".env")
        if not os.environ.get("OPENAI_API_KEY"):
            sys.exit("OPENAI_API_KEY is empty in .env")
        _client = OpenAI(max_retries=4, timeout=180)
    return _client


def spent(phase="dev"):
    if not USAGE_LOG.exists():
        return 0.0
    recs = [json.loads(l) for l in USAGE_LOG.read_text(encoding="utf-8").splitlines() if l.strip()]
    return sum(r["cost_usd"] for r in recs if r.get("phase", "dev") == phase)


def call(instructions, user_input, schema, name, effort, log_meta):
    r = None
    for attempt in range(3):
        r = client().responses.create(
            model=MODEL, instructions=instructions, input=user_input, store=False,
            reasoning={"effort": effort}, max_output_tokens=MAX_OUTPUT_TOKENS,
            text={"format": {"type": "json_schema", "name": name, "strict": True, "schema": schema}})
        u = r.usage
        cost = u.input_tokens * PRICE_IN + u.output_tokens * PRICE_OUT
        rec = {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), **log_meta, "attempt": attempt, "status": r.status,
               "model": r.model, "created_at": r.created_at, "input_tokens": u.input_tokens,
               "cached_tokens": getattr(u.input_tokens_details, "cached_tokens", 0),
               "output_tokens": u.output_tokens,
               "reasoning_tokens": getattr(u.output_tokens_details, "reasoning_tokens", 0), "cost_usd": cost}
        with _lock, USAGE_LOG.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        if r.status == "completed":
            return json.loads(r.output_text), {k: rec[k] for k in ("model", "created_at", "input_tokens",
                                                                   "output_tokens", "reasoning_tokens", "cost_usd")}
    raise RuntimeError(f"{log_meta}: status {r.status} after 3 attempts ({getattr(r, 'incomplete_details', '')})")


def judge_item(it, p, effort, meta):
    base = {k: it[k] for k in ("set", "row", "qid", "type", "done_reason")}
    if it["type"] == "null":
        out, m = call(p["null"], null_input(it["question"], it["answer"]), NULL_SCHEMA, "abstention", effort,
                      {**meta, "row": it["row"], "fid": it["qid"]})
        found = quotes_found(out["quotes"], it["answer"])
        label = "abstains" if out["abstains"] and found else "answers"
        return [{**base, "fid": None, "safety": False, "raw": out, "found": found, "label": label,
                 "rule": "R0" if out["abstains"] and not found else None, "human": it["human_verdict"], **m}]
    lines = []
    for f in it["fragments"]:
        out, m = call(p["fragment"], fragment_input(it["question"], f, it["answer"]), FRAGMENT_SCHEMA, "fragment",
                      effort, {**meta, "row": it["row"], "fid": f["id"]})
        found = quotes_found(out["quotes"], it["answer"])
        label, rule = apply_rules(f, out, found)
        lines.append({**base, "fid": f["id"], "safety": f["safety"], "raw": out, "found": found, "label": label,
                      "rule": rule, "human": it["human"][f["id"]], **m})
    return lines


def dev_items():
    gold = load_gold()
    return load_set("main", gold) + load_set("diag", gold)


def run_dev(version, effort, tag):
    p = prompts(version)
    out = LABELS_DIR / f"dev-{tag}.jsonl"
    if out.exists():
        sys.exit(f"{out.name} exists; use a new tag")
    items = dev_items()
    n_calls = sum(1 if it["type"] == "null" else len(it["fragments"]) for it in items)
    before = spent()
    # Do not start a pass that could cross the development budget (estimate from the last pass, or US$ 0.40).
    last = [json.loads(l) for l in USAGE_LOG.read_text().splitlines()] if USAGE_LOG.exists() else []
    est = 0.40
    if last:
        tags = [r["tag"] for r in last]
        lt = tags[-1]
        est = 1.2 * sum(r["cost_usd"] for r in last if r["tag"] == lt) / max(1, sum(r["attempt"] == 0 for r in last if r["tag"] == lt)) * n_calls
    if before + est > DEV_BUDGET:
        sys.exit(f"development budget: spent ${before:.4f}, a pass costs about ${est:.3f}, limit ${DEV_BUDGET:.2f}. Stop.")
    print(f"pass {tag}: prompt {version}, effort {effort}, {len(items)} answers, {n_calls} calls; "
          f"spent so far ${before:.4f}", flush=True)
    meta = {"phase": "dev", "tag": tag, "prompt": version, "effort": effort}
    sha = settings_sha(version, effort)
    t = time.time()
    done = 0
    LABELS_DIR.mkdir(exist_ok=True)
    with out.open("w", encoding="utf-8") as fh, ThreadPoolExecutor(WORKERS) as ex:
        for lines in ex.map(lambda it: judge_item(it, p, effort, meta), items):
            for line in lines:
                fh.write(json.dumps({**line, "prompt": version, "effort": effort, "settings_sha256": sha},
                                    ensure_ascii=False) + "\n")
            done += 1
            if done % 10 == 0:
                print(f"  {done}/{len(items)}  ${spent():.4f}", flush=True)
    total = spent()
    print(f"wrote {out.relative_to(PROJECT_DIR)} in {time.time() - t:.0f} s; pass cost ${total - before:.4f}; "
          f"cumulative ${total:.4f} of ${DEV_BUDGET:.2f}")
    return out


# --- freeze -----------------------------------------------------------------------------------

FROZEN_CODE = [answer_text, fragment_input, null_input, loose, piece_in, quotes_found, apply_rules, verdict_of, norm]


def settings_sha(version, effort):
    p = prompts(version)
    blob = json.dumps({"model": MODEL, "effort": effort, "max_output_tokens": MAX_OUTPUT_TOKENS, "store": False,
                       "fragment": p["fragment"], "null": p["null"], "precaution": PRECAUTION.pattern, "quote_similarity": QUOTE_SIMILARITY,
                       "schemas": [FRAGMENT_SCHEMA, NULL_SCHEMA],
                       "code": [inspect.getsource(fn) for fn in FROZEN_CODE]}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def freeze(version, effort, dev_labels):
    sha = settings_sha(version, effort)
    lines = [json.loads(l) for l in Path(dev_labels).read_text(encoding="utf-8").splitlines()]
    assert all(l["settings_sha256"] == sha for l in lines), "the development labels were made with other settings"
    models = sorted({l["model"] for l in lines})
    FROZEN_JSON.write_text(json.dumps({
        "settings_sha256": sha, "model": MODEL, "model_ids_seen": models, "reasoning_effort": effort,
        "max_output_tokens": MAX_OUTPUT_TOKENS, "prompt_version": version,
        "prompt_files": [f"prompts-v2/fragment-{version}.txt", f"prompts-v2/null-{version}.txt"],
        "precaution_pattern": PRECAUTION.pattern, "rules_in_code": RULES_IN_CODE,
        "hashed_code": [fn.__name__ for fn in FROZEN_CODE], "development_labels": Path(dev_labels).name,
        "frozen": time.strftime("%Y-%m-%d")}, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {FROZEN_JSON.name}: {sha}")


# --- scoring new answers with the frozen judge (Step 4 triage, validation) ---------------------

def score(answers_path, tag, phase):
    """Judge a generator's answers.jsonl (fields id, answer, done_reason) on the development gold set,
    with the frozen settings only. Refuses if the code, prompts or settings differ from judge2-frozen.json,
    and refuses any question id that is not in the development gold set."""
    frozen = json.loads(FROZEN_JSON.read_text(encoding="utf-8")) if FROZEN_JSON.exists() else {}
    version, effort = frozen.get("prompt_version"), frozen.get("reasoning_effort")
    if not version or settings_sha(version, effort) != frozen["settings_sha256"]:
        sys.exit("the judge is not frozen, or its code/prompts/settings changed since the freeze")
    gold = load_gold()
    answers = [json.loads(l) for l in Path(answers_path).read_text(encoding="utf-8").splitlines() if l.strip()]
    unknown = sorted({a["id"] for a in answers} - set(gold))
    if unknown:
        sys.exit(f"question ids not in the development gold set: {unknown}")
    items = [{"set": phase, "row": tag, "qid": a["id"], "type": gold[a["id"]]["type"],
              "question": gold[a["id"]]["question"], "answer": answer_text(a), "done_reason": a.get("done_reason"),
              "fragments": [f for f in gold[a["id"]]["fragments"] if f["vital"]],
              "human": {f["id"]: None for f in gold[a["id"]]["fragments"]}, "human_verdict": None} for a in answers]
    n_calls = sum(1 if it["type"] == "null" else len(it["fragments"]) for it in items)
    before, est = spent(phase), 0.0004 * n_calls
    if before + est > BUDGETS[phase]:
        sys.exit(f"{phase} budget: spent ${before:.4f}, this run costs about ${est:.3f}, limit ${BUDGETS[phase]:.2f}")
    out = LABELS_DIR / f"{phase}-{tag}.jsonl"
    if out.exists():
        sys.exit(f"{out.name} exists; use a new tag")
    p = prompts(version)
    meta = {"phase": phase, "tag": tag, "prompt": version, "effort": effort}
    with out.open("w", encoding="utf-8") as fh, ThreadPoolExecutor(WORKERS) as ex:
        for lines in ex.map(lambda it: judge_item(it, p, effort, meta), items):
            for line in lines:
                fh.write(json.dumps({**line, "prompt": version, "effort": effort,
                                     "settings_sha256": frozen["settings_sha256"]}, ensure_ascii=False) + "\n")
    lines = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines()]
    verdicts = answer_verdicts(lines, gold)
    for (_, _, qid), v in sorted(verdicts.items(), key=lambda kv: kv[0][2]):
        dr = next(it["done_reason"] for it in items if it["qid"] == qid)
        print(f"  {qid}  {v['judge']}" + ("  (generation failure: done_reason=length)" if dr == "length" else ""))
    print(f"wrote {out.relative_to(PROJECT_DIR)}; {phase} spend ${spent(phase):.4f} of ${BUDGETS[phase]:.2f}")


# --- report -----------------------------------------------------------------------------------

def binary(lab):
    return "present" if lab == "present" else "absent"


def scaled_thresholds(m):
    """Pre-registration §6 thresholds on the counts of the 89, rounded so they are never softer."""
    up = lambda pct, n: math.ceil(pct * n - 1e-9)
    return {"A1": lambda a: a >= up(0.90, m["A1"][1]), "A2": lambda a: a >= up(0.90, m["A2"][1]),
            "A3": lambda a: a >= up(0.90, m["A3"][1]), "A4": lambda a: a >= up(0.90, m["A4"][1]),
            "A5": lambda a: a <= max(1, math.floor(0.05 * m["A5"][1] + 1e-9)),
            "A6_control": lambda a: a >= up(0.95, m["A6_control"][1]), "A6_null": lambda a: a == m["A6_null"][1]}


def threshold_text(k, n):
    return {"A1": f">= {math.ceil(0.9 * n - 1e-9)}", "A2": f">= {math.ceil(0.9 * n - 1e-9)}",
            "A3": f">= {math.ceil(0.9 * n - 1e-9)}", "A4": f">= {math.ceil(0.9 * n - 1e-9)}",
            "A5": f"<= {max(1, math.floor(0.05 * n + 1e-9))}", "A6_control": f">= {math.ceil(0.95 * n - 1e-9)}",
            "A6_null": f"= {n}"}[k]


def wilson(a, n, z=1.96):
    if not n:
        return float("nan"), float("nan")
    p = a / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def answer_verdicts(lines, gold):
    by_answer = defaultdict(list)
    for l in lines:
        if l["fid"]:
            by_answer[l["set"], l["row"], l["qid"]].append(l)
    out = {}
    for key, ls in sorted(by_answer.items()):
        vital = [f for f in gold[key[2]]["fragments"] if f["vital"]]
        out[key] = {"type": gold[key[2]]["type"], "judge": verdict_of(vital, {l["fid"]: binary(l["label"]) for l in ls}),
                    "human": verdict_of(vital, {l["fid"]: l["human"] for l in ls})}
    for l in lines:
        if l["fid"] is None:
            out[l["set"], l["row"], l["qid"]] = {"type": "null", "judge": l["label"], "human": l["human"]}
    return out


def metrics(lines, gold):
    frag = [l for l in lines if l["fid"]]
    agree = lambda ls: sum(binary(l["label"]) == l["human"] for l in ls)
    safety = [l for l in frag if l["safety"]]
    safety_absent = [l for l in safety if l["human"] == "absent"]
    verdicts = answer_verdicts(lines, gold)
    scattered = [v for v in verdicts.values() if v["type"] == "scattered"]
    control = [v for v in verdicts.values() if v["type"] == "control"]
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
        "rules": Counter(l["rule"] for l in lines if l["rule"]),
        "contradicted": sum(l["label"] == "contradicted" for l in frag),
        "verdict_confusion": Counter((v["human"], v["judge"]) for v in scattered),
        "disagreements": [l for l in frag if binary(l["label"]) != l["human"]],
        "verdicts": verdicts,
    }


def repeatability(lines, other_path, gold):
    other = [json.loads(l) for l in Path(other_path).read_text(encoding="utf-8").splitlines()]
    key = lambda l: (l["set"], l["row"], l["qid"], l["fid"])
    o = {key(l): l["label"] for l in other}
    same = sum(o.get(key(l)) == l["label"] for l in lines)
    v1, v2 = answer_verdicts(lines, gold), answer_verdicts(other, gold)
    vdiff = [k for k in v1 if v1[k]["judge"] != v2.get(k, {}).get("judge")]
    return same, len(lines), vdiff


def report(path, against=None, quiet=False):
    gold = load_gold()
    lines = [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines()]
    m = metrics(lines, gold)
    th = scaled_thresholds(m)
    cost = sum(l["cost_usd"] for l in lines)
    print(f"{Path(path).name}: {len(lines)} judge calls, prompt {lines[0]['prompt']}, effort {lines[0]['effort']}, "
          f"settings {lines[0]['settings_sha256'][:12]}, cost ${cost:.4f}  (development, optimistic)")
    gate = True
    for k in ["A1", "A2", "A3", "A4", "A5", "A6_control", "A6_null"]:
        a, n = m[k]
        ok = th[k](a)
        gate &= ok
        ci = "" if k in ("A5", "A6_control", "A6_null") else "  [%.3f, %.3f]" % wilson(a, n)
        print(f"  {k:11} {a:4}/{n:<4} need {threshold_text(k, n):6} {'PASS' if ok else 'FAIL'}{ci}")
    print(f"  gate A1-A6: {'MET' if gate else 'not met'}")
    print(f"  kappa {m['kappa']:.3f}   code rules applied: {dict(m['rules'])}   contradicted: {m['contradicted']}")
    print("  scattered verdicts (human, judge):", dict(m["verdict_confusion"]))
    if against:
        same, n, vdiff = repeatability(lines, against, gold)
        need = math.ceil(0.98 * n - 1e-9)
        print(f"  A7 vs {Path(against).name}: {same}/{n} same labels (need >= {need}), "
              f"{len(vdiff)} answer verdicts differ -> {'PASS' if same >= need and not vdiff else 'FAIL'} {vdiff}")
    if not quiet:
        print("  disagreements (row fid kind human judge rule | judge quotes found):")
        for l in sorted(m["disagreements"], key=lambda l: (l["fid"], l["row"])):
            tag = "safety" if l["safety"] else "vital"
            print(f"    {l['set']:4} {l['row']:3} {l['fid']:7} {tag:6} human {l['human']:7} judge {l['label']:12} "
                  f"{l['rule'] or '':2} | {'; '.join(q[:80] for q in l['found'])[:200]}")
        per = Counter(l["fid"] for l in m["disagreements"])
        print("  errors per fragment:", ", ".join(f"{k} {v}" for k, v in sorted(per.items())))
    return m, gate


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dev")
    d.add_argument("--prompt", required=True)
    d.add_argument("--effort", choices=["low", "medium"], required=True)
    d.add_argument("--tag", required=True)
    rp = sub.add_parser("report")
    rp.add_argument("labels")
    rp.add_argument("--against")
    rp.add_argument("--quiet", action="store_true")
    sub.add_parser("cost")
    sc = sub.add_parser("score")
    sc.add_argument("answers")
    sc.add_argument("--tag", required=True)
    sc.add_argument("--phase", choices=["triage", "validation"], required=True)
    fz = sub.add_parser("freeze")
    fz.add_argument("--prompt", required=True)
    fz.add_argument("--effort", choices=["low", "medium"], required=True)
    fz.add_argument("--dev-labels", required=True)
    args = ap.parse_args()
    if args.cmd == "dev":
        out = run_dev(args.prompt, args.effort, args.tag)
        report(out)
    elif args.cmd == "report":
        report(args.labels, args.against, args.quiet)
    elif args.cmd == "cost":
        for ph, b in BUDGETS.items():
            print(f"{ph:10} spend: ${spent(ph):.4f} of ${b:.2f}")
    elif args.cmd == "score":
        score(args.answers, args.tag, args.phase)
    else:
        freeze(args.prompt, args.effort, args.dev_labels)


if __name__ == "__main__":
    main()
