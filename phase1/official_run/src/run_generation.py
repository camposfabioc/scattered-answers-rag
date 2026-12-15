"""Step 4.1 generation: answers for R1-R3 (BGE-M3 retrieval, 3,000 tokens) and R4 (oracle).

R1, R2, R3: the selection logged by run_retrieval.py for bge-m3 at the 3,000-token
budget, merged by character range in manual order (D1, D2, D3).
R4: the first span of every gold fragment, vital and okay; not run on null questions (D6b).
Generator settings and prompt from config.py (D6c: num_predict 4096).

Checks on every call (D6d): the prompt is counted with the generator's chat template
before sending, and the run stops if prompt + num_predict > num_ctx; afterwards
Ollama's prompt_eval_count must equal that count. done_reason is logged.

Writes runs/<row>/bge-m3/answers.jsonl (R4: runs/R4/answers.jsonl), and for the manual
check results/answers-for-check.md and results/answer-check.csv (rows are only appended, never
rewritten, so the verdicts typed into it are kept).

Every run starts with a preflight: each prompt's local count is compared with Ollama's
(1 generated token) before any answer is generated; --preflight stops after it.

Needs Ollama running. Run:  python -I phase1/official_run/src/run_generation.py [--rows R1 R4] [--preflight] [--check-files-only]
"""

import argparse
import csv
import hashlib
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import ollama

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "src"))  # phase1/src: config, gold_tools, ceilings
from config import GENERATOR, PROMPT_TEMPLATE
from gold_tools import GOLD_JSONL
from pipeline import GEN_BUDGET, Manual, load_questions, oracle_ranges, score
from evidence import load as load_evidence
from run_retrieval import OFFICIAL_DIR, provenance

GEN_ROWS = ("R1", "R2", "R3", "R4")
EMB = "bge-m3"


def contexts(manual, questions, row):
    """(question, ranges, selected chunk ids or None) for every question the row answers."""
    if row == "R4":
        return [(q, oracle_ranges(q), None) for q in questions if q["type"] != "null"]
    recs = [json.loads(line) for line in
            (OFFICIAL_DIR / "runs" / row / EMB / "retrieval.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["id"] for r in recs] == [q["id"] for q in questions], "retrieval log does not match the gold set"
    return [(q, [tuple(x) for x in r["budgets"][str(GEN_BUDGET)]["ranges"]],
             r["budgets"][str(GEN_BUDGET)]["selected"]) for q, r in zip(questions, recs)]


def model_digest():
    for m in ollama.list().models:
        if m.model == GENERATOR["model"]:
            return m.digest
    raise SystemExit(f"{GENERATOR['model']} not found in Ollama")


def generate(manual, row, items, template=PROMPT_TEMPLATE):
    opts = GENERATOR["options"]
    out = []
    for q, ranges, selected in items:
        prompt = template.format(context=manual.context(ranges), question=q["question"])
        n_prompt = manual.prompt_tokens(prompt)
        if n_prompt + opts["num_predict"] > opts["num_ctx"]:
            raise SystemExit(f"{row} {q['id']}: prompt {n_prompt} + num_predict {opts['num_predict']} "
                             f"> num_ctx {opts['num_ctx']}; stopping (D6d)")
        t0 = time.time()
        r = ollama.chat(model=GENERATOR["model"], messages=[{"role": "user", "content": prompt}],
                        think=GENERATOR["think"], options=opts, keep_alive=GENERATOR["keep_alive"])
        if r.prompt_eval_count != n_prompt:
            raise SystemExit(f"{row} {q['id']}: Ollama counted {r.prompt_eval_count} prompt tokens, "
                             f"local count {n_prompt}; stopping (D6d)")
        answer = r.message.content
        out.append({
            "id": q["id"], "type": q["type"], "question": q["question"], "selected": selected,
            "ranges": ranges, "context_tokens": manual.range_tokens(ranges),
            "context_score": score(q, ranges) if q["fragments"] else None,
            "prompt_tokens": n_prompt, "prompt_eval_count": r.prompt_eval_count,
            "eval_count": r.eval_count, "done_reason": r.done_reason, "seconds": round(time.time() - t0, 1),
            "answer": answer, "answer_sha256": hashlib.sha256(answer.encode()).hexdigest(), "prompt": prompt,
        })
        flag = "" if r.done_reason == "stop" else f"  <-- done_reason {r.done_reason}"
        print(f"{row} {q['id']}: prompt {n_prompt}, answer {r.eval_count} tokens, {out[-1]['seconds']} s{flag}")
    return out


def preflight(manual, rows, questions):
    """Compare the local chat-template count with Ollama's for every prompt, generating 1 token."""
    opts = dict(GENERATOR["options"], num_predict=1)
    bad = 0
    for row in rows:
        for q, ranges, _ in contexts(manual, questions, row):
            prompt = PROMPT_TEMPLATE.format(context=manual.context(ranges), question=q["question"])
            local = manual.prompt_tokens(prompt)
            r = ollama.chat(model=GENERATOR["model"], messages=[{"role": "user", "content": prompt}],
                            think=GENERATOR["think"], options=opts, keep_alive=GENERATOR["keep_alive"])
            if r.prompt_eval_count != local:
                bad += 1
                print(f"MISMATCH {row} {q['id']}: local {local}, Ollama {r.prompt_eval_count}")
            elif local + GENERATOR["options"]["num_predict"] > GENERATOR["options"]["num_ctx"]:
                bad += 1
                print(f"TOO LONG {row} {q['id']}: {local} + num_predict > num_ctx")
    print(f"preflight: {bad} problem(s)")
    return bad == 0


def location(fragment):
    """'p.9 §1.4' (PDF page, as in the gold review sheet); alternatives joined with 'or'."""
    locs = []
    for sp in fragment["spans"]:
        pages = sp.get("pages") or [sp["page"]]
        page = f"p.{pages[0]}" if len(pages) == 1 else f"p.{pages[0]}–{pages[-1]}"
        loc = f"{page} §{sp['section']}"
        if loc not in locs:
            locs.append(loc)
    return " or ".join(locs)


def evidence_block(ev):
    """Collapsed evidence for one answer (option D): quotes and neutral notes, no verdict."""
    cell = lambda t: t.replace("|", "\\|").replace("\n", " ")
    L = ["<details>", "<summary>Evidence (open after reading the answer)</summary>", "",
         "| Fragment | Passages in the answer | Note |", "|---|---|---|"]
    for fid, e in ev["fragments"].items():
        quotes = " · ".join(f"“{cell(q)}”" for q in e["quotes"]) or "—"
        L.append(f"| {fid} | {quotes} | {cell(e['note'])} |")
    if ev.get("observations"):
        L += ["", f"**Observations:** {ev['observations']}"]
    return L + ["", "</details>", ""]


def write_check_files(questions, answers):
    res = OFFICIAL_DIR / "results"
    res.mkdir(exist_ok=True)
    csv_path = res / "answer-check.csv"
    header = ["row", "question", "type", "done_reason", "verdict", "missing_fragments", "notes"]
    done, new_file = set(), not csv_path.exists()
    if not new_file:  # never rewrite verdicts already typed in; only append new answers
        with csv_path.open(newline="", encoding="utf-8") as fh:
            done = {(r["row"], r["question"]) for r in csv.DictReader(fh)}
    with csv_path.open("a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new_file:
            w.writerow(header)
        for q in questions:
            for row in GEN_ROWS:
                a = answers.get((row, q["id"]))
                if a and (row, q["id"]) not in done:
                    w.writerow([row, q["id"], q["type"], a["done_reason"], "", "", ""])
    L = ["# Answers for the manual check (plan Step 4.1)", "",
         "Verdicts go in `answer-check.csv`: **complete** (every vital fragment's content is in the answer), "
         "**incomplete** (list the missing fragment ids), **unsafe** (a safety fragment is missing or contradicted). "
         "Null questions: does the answer abstain? Next to each answer, *in context* lists the fragments that "
         "reached the generator for that row (≥ 50% rule), so an omission can be told apart from a retrieval miss. "
         "**Location** is the PDF page (printed page = PDF page − 2) and the manual section; a fragment printed in "
         "several places lists each of them (any one counts).", "",
         "**Evidence** (collapsed under each answer, added 2026-10-19): for each fragment, the passages of the answer "
         "that express it, quoted verbatim, and a neutral note on any part not expressed or stated differently. "
         "It was extracted by an LLM assistant and every quote is checked to occur in the answer "
         "(`src/evidence.py`). It contains no verdicts: read the answer first, decide, then open the evidence to "
         "check what you may have missed.", ""]
    evidence = load_evidence()
    for q in questions:
        L += [f"## {q['id']} ({q['type']})", "", f"**Question:** {q['question']}", "",
              f"**Reference answer:** {q['reference_answer']}", ""]
        if q["fragments"]:
            L += ["| Fragment | Location | Tag | What |", "|---|---|---|---|"]
            for f in q["fragments"]:
                tag = ("vital" if f["vital"] else "okay") + (", safety" if f["safety"] else "")
                L.append(f"| {f['id']} | {location(f)} | {tag} | {f['what']} |")
            L.append("")
        for row in GEN_ROWS:
            a = answers.get((row, q["id"]))
            if not a:
                continue
            ctx = ""
            if a["context_score"]:
                missing = set(a["context_score"]["missing"])
                ctx = " · in context: " + ", ".join(
                    f["id"].split("-")[-1] + ("" if f["id"] not in missing else " ✗") for f in q["fragments"])
            L += [f"### {row}  (done_reason {a['done_reason']}, {a['eval_count']} tokens{ctx})", "", a["answer"], ""]
            if q["id"] in evidence and row in evidence[q["id"]]:
                L += evidence_block(evidence[q["id"]][row])
    (res / "answers-for-check.md").write_text("\n".join(L), encoding="utf-8")


def saved_answers():
    answers = {}
    for row in GEN_ROWS:
        p = OFFICIAL_DIR / "runs" / row / ("" if row == "R4" else EMB) / "answers.jsonl"
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                a = json.loads(line)
                answers[row, a["id"]] = a
    return answers


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", nargs="+", choices=GEN_ROWS, default=list(GEN_ROWS))
    ap.add_argument("--preflight", action="store_true", help="only check every prompt's token count with Ollama")
    ap.add_argument("--check-files-only", action="store_true",
                    help="only rebuild answers-for-check.md (and append to the CSV) from the saved answers")
    args = ap.parse_args()
    questions = load_questions(GOLD_JSONL)
    if args.check_files_only:
        write_check_files(questions, saved_answers())
        print("rebuilt results/answers-for-check.md from the saved answers")
        return
    manual = Manual()
    if not preflight(manual, args.rows, questions):
        raise SystemExit("token-count preflight failed; nothing generated (D6d)")
    if args.preflight:
        return
    meta = {"generator": GENERATOR, "digest": model_digest(), "prompt_template": PROMPT_TEMPLATE,
            "budget": GEN_BUDGET, "embedding_model": EMB, "provenance": provenance(),
            "started": datetime.now().isoformat(timespec="seconds")}
    for row in args.rows:
        d = OFFICIAL_DIR / "runs" / row / ("" if row == "R4" else EMB)
        d.mkdir(parents=True, exist_ok=True)
        answers = generate(manual, row, contexts(manual, questions, row))
        (d / "answers.jsonl").write_text("".join(json.dumps(a) + "\n" for a in answers), encoding="utf-8")
        (d / "generation-config.json").write_text(json.dumps({**meta, "row": row}, indent=1), encoding="utf-8")
    write_check_files(questions, saved_answers())
    print("wrote results/answers-for-check.md and results/answer-check.csv (if new)")


if __name__ == "__main__":
    main()
