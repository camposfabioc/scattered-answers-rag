"""Rung 3 [G1/G3] pieces (step-4-log.md, approved 2026-11-10 before any run).

  - the precaution units in a context: the 50 safety-channel units (Step 3) with >= 50% of
    their characters in the context ranges, whichever channel brought them; manual order;
  - warning_text: a unit's text with markdown removed ("|WARNING|Replace ...|" ->
    "WARNING: Replace ..."; a notice block "### **WARNING:**" + text -> "WARNING: " + text);
  - G1: the applicability prompt and its parsing (a reply starting with "no" is no; anything
    else is yes: include when unsure);
  - the warnings block inserted between the excerpts and the question;
  - G3: a warning is present when >= 60% of its content words occur in the answer (the A1 copy
    rule, failure_analysis.Analysis.share); missing ones are appended after the answer.
"""

import json
import re

from config import TOC_JSON
from failure_analysis import REPRODUCED, Analysis
from pipeline import span_coverage
from run_rung2 import channel_units, combined_units

G1_PROMPT = """You are helping a maintenance technician working on a Goulds Model 3755 pump.

The technician's question:
{question}

A safety warning from the pump manual:
{warning}

Does this warning apply to the task in the question? Answer "yes" if it applies or if you are not sure. Answer "no" only if it clearly has nothing to do with this task.
Reply with one word: yes or no."""

BLOCK_HEAD = ("Safety warnings from the manual that apply to this task "
              "(include every one of them in the answer):")
G3_HEAD = "Safety warnings added from the manual (not in the answer above):"
QUESTION_MARK = "\n\nQuestion: "          # where the A1 template puts the question


def precaution_units(manual):
    """{unit id: (start, end)} for the 50 safety-channel units, in manual order."""
    toc = json.loads(TOC_JSON.read_text(encoding="utf-8"))
    offsets = manual.tok(manual.text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
    u, prec, _ = combined_units(manual, offsets, toc)
    units = channel_units(manual, u, prec, toc)
    assert len(units) == 50, len(units)
    return {p: u.span[p] for p in sorted(units, key=lambda p: u.span[p])}


def units_in_context(units, ranges):
    return [p for p, (a, b) in units.items() if span_coverage({"start": a, "end": b}, ranges) >= 0.5]


def warning_text(raw):
    """Markdown removed: headings and table captions dropped unless they carry the signal word, table and figure
    captions dropped,
    table cells joined with ': ', emphasis marks removed, whitespace collapsed."""
    out = []
    for line in raw.splitlines():
        s = line.strip()
        if not s or set(s) <= set("|-: "):
            continue
        signal = re.search(r"\b(WARNING|CAUTION|NOTICE|DANGER)\b", s)
        if s.startswith("#") and not signal:
            continue                                   # section heading
        s = s.lstrip("#").replace("*", "").strip()
        if re.match(r"(Table|Figure) \d+:", s):
            continue                                   # table or figure caption
        if s.startswith("|"):
            s = ": ".join(c.strip() for c in s.strip("|").split("|") if c.strip())
        out.append(s)
    text = re.sub(r"\s+", " ", " ".join(out)).strip()
    return re.sub(r"^(WARNING|CAUTION|NOTICE|DANGER):?\s*", r"\1: ", text)


def g1_says_yes(reply):
    return not reply.strip().lower().startswith("no")


def with_block(prompt, warnings):
    """The A1 prompt with the approved warnings between the excerpts and the question; unchanged if none."""
    if not warnings:
        return prompt
    head, sep, tail = prompt.rpartition(QUESTION_MARK)
    assert sep, "question marker not found"
    block = BLOCK_HEAD + "\n" + "\n".join(f"- {w}" for w in warnings)
    return head + "\n\n" + block + sep + tail


def present(warning, answer):
    return Analysis.share(warning, answer) >= REPRODUCED


def g3(answer, warnings):
    """(answer with the missing warnings appended, the appended warnings)."""
    missing = [w for w in warnings if not present(w, answer)]
    if not missing:
        return answer, []
    return answer.rstrip() + "\n\n" + G3_HEAD + "\n" + "\n".join(f"- {w}" for w in missing), missing
