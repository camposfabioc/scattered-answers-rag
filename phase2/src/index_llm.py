"""Rung 3 [S], offline: hazard tags for the 54 safety-channel warnings and section -> warning links.

The LLM sees only the manual (table of contents, warnings, section text): never the dev
questions or the gold. Prompts are generic and were read by the author before any run
(step-3-log 2026-11-08). Outputs are cached in phase2/index_cache/ and committed.

    python -I phase2/src/index_llm.py show     # print one filled prompt of each kind
    python -I phase2/src/index_llm.py run      # generate tags and links (refuses to overwrite)
    python -I phase2/src/index_llm.py audit    # sample >= 20 links for the author's audit sheet
"""

import hashlib
import json
import random
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import A2_DIR  # noqa: E402
from run_rung2 import combined_units  # noqa: E402

from config import TOC_JSON  # noqa: E402
from pipeline import Manual  # noqa: E402

CACHE = A2_DIR / "index_cache"
LLM = {"model": "gpt-oss:20b", "digest": "17052f91a42e", "think": "low",
       "options": {"temperature": 0.0, "seed": 42, "num_ctx": 16384, "num_predict": 4096}}
LINK_CHAPTERS = ("2", "3", "4", "5", "6", "7")  # every subsection outside chapter 1 (the safety chapter)
AUDIT_N, AUDIT_SEED = 24, 20261108

TAG_PROMPT = """You are indexing the safety warnings of an industrial pump's installation, operation and maintenance manual, so that a search engine can find each warning when a technician asks about a job.

Below are the manual's table of contents and one safety warning from it.

List the tasks and situations described in this manual during which a technician must observe this warning. Include tasks where the hazard arises only as a consequence of how the work is done, not only tasks that mention the hazard. Write short phrases (3 to 10 words each), in the plain words a field technician would use to describe the job and also in the manual's own terms. Give between 3 and 10 phrases. If the warning applies to all work on the pump, say so in one phrase and then list the main kinds of work it covers.

Table of contents:
{toc}

Warning (from {path}):
{warning}

Answer in JSON: {{"tasks": ["...", "..."]}}"""

LINK_PROMPT = """You are linking the sections of an industrial pump's installation, operation and maintenance manual to the general safety warnings that apply to them. The manual never refers to its safety warnings from the other sections, so a technician reading one section may miss them.

Below are one section of the manual and the list of the manual's safety warnings, each with an ID.

Which warnings must a technician observe while doing what this section describes? A warning applies if carrying out this section's work exposes people or equipment to the hazard the warning is about, including general warnings whose wording covers this kind of work. Do not link a warning only because it shares words with the section. If the section describes no work on the equipment, return an empty list.

Section ({path}):
{section}

Warnings:
{warnings}

Answer in JSON: {{"links": [{{"id": "W..", "reason": "<one short sentence>"}}]}}"""


def plain(t):
    """Warning text without markdown for the prompts: '|WARNING|x|' -> 'WARNING: x', no #, *, table rules."""
    t = re.sub(r"\|(WARNING|CAUTION|DANGER)\|", r"\1: ", t)
    t = re.sub(r"\|-+\|-+\|", " ", t)
    t = re.sub(r"[#*|]", " ", t)
    t = re.sub(r"\b(WARNING|CAUTION|NOTICE|DANGER):\s*:", r"\1:", t)
    return " ".join(t.split())


def load():
    manual = Manual()
    toc = json.loads(TOC_JSON.read_text(encoding="utf-8"))
    offsets = manual.tok(manual.text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
    u, prec, _ = combined_units(manual, offsets, toc)
    wid = {p: f"W{n:02d}" for n, p in enumerate(sorted(prec, key=lambda p: u.span[p][0]), 1)}
    wtext = {wid[p]: plain(manual.text[slice(*u.span[p])]) for p in prec}
    chapters = {e["title"].split()[0]: e["title"] for e in toc if e["level"] == 1}
    path = lambda pos: next(f"{chapters[e['title'].split('.')[0]]} > {e['title']}" for e in toc
                            if e["level"] == 2 and e["start"] <= pos < e["end"])
    wpath = {wid[p]: path(u.span[p][0]) for p in prec}
    sections = [{"section": e["title"].split()[0], "path": f"{chapters[e['title'].split('.')[0]]} > {e['title']}",
                 "text": manual.text[e["start"]:e["end"]].strip()}
                for e in toc if e["level"] == 2 and e["title"].split(".")[0] in LINK_CHAPTERS]
    toc_text = "\n".join(("  " if e["level"] == 2 else "") + e["title"] for e in toc)
    return {"wid": wid, "wtext": wtext, "wpath": wpath, "sections": sections, "toc": toc_text}


def tag_prompt(d, w):
    return TAG_PROMPT.format(toc=d["toc"], path=d["wpath"][w], warning=d["wtext"][w])


def link_prompt(d, s):
    warnings = "\n".join(f"{w}: {t}" for w, t in sorted(d["wtext"].items()))
    return LINK_PROMPT.format(path=s["path"], section=s["text"], warnings=warnings)


def settings_sha():
    blob = json.dumps({"llm": LLM, "tag": TAG_PROMPT, "link": LINK_PROMPT, "chapters": LINK_CHAPTERS}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def call(prompt, schema):
    """One call; if it hits the output cap (a sporadic loop, step-3-log), reload the model and retry once."""
    import ollama
    t = time.time()
    for attempt in (1, 2):
        r = ollama.chat(model=LLM["model"], messages=[{"role": "user", "content": prompt}], think=LLM["think"],
                        format=schema, options=LLM["options"], keep_alive="10m")
        if r.done_reason == "stop":
            break
        if attempt == 2:
            raise RuntimeError(f"LLM call ended twice with done_reason={r.done_reason}")
        ollama.generate(model=LLM["model"], keep_alive=0)
    return json.loads(r.message.content), {"prompt_eval_count": r.prompt_eval_count, "eval_count": r.eval_count,
                                           "seconds": round(time.time() - t, 1), "attempts": attempt,
                                           "thinking": r.message.thinking or ""}


def run(tag):
    import ollama
    d = load()
    digest = next(m.digest for m in ollama.list().models if m.model == LLM["model"])
    assert digest.startswith(LLM["digest"]), f"{LLM['model']} digest {digest[:12]} != {LLM['digest']}"
    CACHE.mkdir(exist_ok=True)
    out = {k: CACHE / f"{k}-{tag}.jsonl" for k in ("tags", "links")}
    if any(p.exists() for p in out.values()):
        sys.exit(f"{tag}: cache exists; use a new tag")
    ollama.generate(model=LLM["model"], keep_alive=0)  # start from a freshly loaded model (as the judge did)
    tag_schema = {"type": "object", "properties": {"tasks": {"type": "array", "items": {"type": "string"}}},
                  "required": ["tasks"]}
    ids = sorted(d["wtext"])
    link_schema = {"type": "object", "properties": {"links": {"type": "array", "items": {
        "type": "object", "properties": {"id": {"type": "string", "enum": ids}, "reason": {"type": "string"}},
        "required": ["id", "reason"]}}}, "required": ["links"]}
    with out["tags"].open("w", encoding="utf-8") as fh:
        for w in ids:
            res, meta = call(tag_prompt(d, w), tag_schema)
            fh.write(json.dumps({"id": w, "warning": d["wtext"][w], "tasks": res["tasks"], **meta}) + "\n")
            print(w, res["tasks"][:3], meta["seconds"], flush=True)
    with out["links"].open("w", encoding="utf-8") as fh:
        for s in d["sections"]:
            res, meta = call(link_prompt(d, s), link_schema)
            fh.write(json.dumps({"section": s["section"], "path": s["path"], "links": res["links"], **meta}) + "\n")
            print(s["section"], [x["id"] for x in res["links"]], meta["seconds"], flush=True)
    meta = {"tag": tag, "settings_sha256": settings_sha(), "model_digest": digest, "llm": LLM,
            "warning_ids": {w: d["wtext"][w] for w in ids}}
    (CACHE / f"settings-{tag}.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")


def audit(tag):
    links = [(r["section"], r["path"], x["id"], x["reason"])
             for r in map(json.loads, (CACHE / f"links-{tag}.jsonl").read_text().splitlines()) for x in r["links"]]
    wtext = json.loads((CACHE / f"settings-{tag}.json").read_text())["warning_ids"]
    sample = random.Random(AUDIT_SEED).sample(links, min(AUDIT_N, len(links)))
    L = [f"# Rung 3 link audit ({tag})", "",
         f"{len(sample)} of {len(links)} links, sampled with seed {AUDIT_SEED} before any rung 3 result was computed.",
         "For each: does a technician doing this section's work need this warning? Mark **ok** or **wrong** "
         "(and a short note). The audit is reported, the links are not corrected (step-3-log, decision 4).", "",
         "| # | Section | Warning | LLM reason | ok / wrong | Note |", "|---|---|---|---|---|---|"]
    for n, (sec, path, w, why) in enumerate(sample, 1):
        L.append(f"| {n} | {path} | {w}: {wtext[w]} | {why} |  |  |")
    p = CACHE / f"audit-{tag}.md"
    p.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote", p)


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "show"
    if cmd == "show":
        d = load()
        print(f"{len(d['wtext'])} warnings, {len(d['sections'])} sections to link; settings sha {settings_sha()[:12]}\n")
        print("=" * 30, "TAG PROMPT (one of 54), W01", "=" * 30)
        print(tag_prompt(d, "W01"))
        s = next(x for x in d["sections"] if x["section"] == "2.1")
        print("\n" + "=" * 30, "LINK PROMPT (one of", len(d["sections"]), "), section", s["section"], "=" * 30)
        print(link_prompt(d, s))
    elif cmd == "run":
        run(sys.argv[2] if len(sys.argv) > 2 else "v1")
    elif cmd == "audit":
        audit(sys.argv[2] if len(sys.argv) > 2 else "v1")


if __name__ == "__main__":
    main()
