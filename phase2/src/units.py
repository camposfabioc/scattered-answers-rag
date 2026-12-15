"""Rung 1 [I]: units by element of the parsed manual (step-3-log 2026-11-08, variants I-a/b/c).

Inside each TOC subsection (the chapter heading goes with its first subsection, as in R3)
the text is split into blocks at blank lines and read as atoms:
  notice   a WARNING / CAUTION / NOTICE / DANGER heading with the paragraph after it
  row      one row of a precaution table (first cell WARNING / CAUTION; Table 1): a "||"
           continuation line joins the row before it, a "|---|" separator joins it too
  table    any other table, with its caption (split by rows if over the group size)
  step     a top-level numbered step with the indented or plain blocks that follow it,
           up to the next step, heading, table or notice
  prose    any other paragraph
Headings and "**Table/Figure ...**" captions attach to the next atom of the subsection
(to the last one if none follows). Steps and prose are grouped greedily up to the group
size; notices, rows and tables stay alone. An atom over the group size is cut into
windows (size, 15% overlap) like the A1 chunks. No unit crosses a subsection.

Each unit has a manual span (what goes in the context and the budget) and a retrieval
text (what is embedded, BM25-indexed and reranked): the span text, plus the table caption
and header for table pieces and precaution rows, plus the section path if `prefix`.
"""

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402,F401  (sets the import path)
from chunk_ceiling import make_chunks  # noqa: E402
from r3_ceiling import Units  # noqa: E402

NOTICE = re.compile(r"^#{2,4} \*\*(WARNING|CAUTION|NOTICE|DANGER)\b")
HEADING = re.compile(r"^#{1,6} ")
CAPTION = re.compile(r"^\*\*(Table|Figure) ")
STEP = re.compile(r"^\d+\.\s")
PRECAUTION_CELL = re.compile(r"^\|(WARNING|CAUTION|DANGER)\|")


@dataclass
class Atom:
    kind: str
    a: int
    b: int
    caption: str = ""
    header: list = field(default_factory=list)  # table pieces: caption + header lines for retrieval text


def blocks(text, a, b):
    """(start, end, first line) of the non-blank blocks of text[a:b]."""
    out, pos = [], a
    for m in re.finditer(r"\n[ \t]*\n", text[a:b] + "\n\n"):
        s, e = pos, a + m.start()
        seg = text[s:e]
        if seg.strip():
            lead = len(seg) - len(seg.lstrip())
            out.append((s + lead, e, seg.lstrip().split("\n", 1)[0]))
        pos = a + m.end()
    return out


def table_lines(text, s, e):
    """(start, end, line) of each line of a table block."""
    out, pos = [], s
    for line in text[s:e].split("\n"):
        if line.strip():
            out.append((pos, pos + len(line), line))
        pos += len(line) + 1
    return out


def atoms(text, a, b):
    bl = blocks(text, a, b)
    out, pending, i = [], None, 0  # pending: start of headings/captions waiting for the next atom
    caption = ""

    def push(atom):
        nonlocal pending
        if pending is not None:
            atom.a, pending = pending, None
        out.append(atom)

    while i < len(bl):
        s, e, first = bl[i]
        if NOTICE.match(first):
            j = i + 1 if i + 1 < len(bl) and not (HEADING.match(bl[i + 1][2]) or bl[i + 1][2].startswith("|")) else i
            push(Atom("notice", s, bl[j][1]))
            i = j + 1
        elif HEADING.match(first) or CAPTION.match(first):
            if CAPTION.match(first) and first.startswith("**Table"):
                caption = first.strip("* ")
            pending = s if pending is None else pending
            i += 1
        elif first.startswith("|"):
            j = i  # consecutive table blocks (a table cut by page breaks) form one table
            while j + 1 < len(bl) and bl[j + 1][2].startswith("|"):
                j += 1
            lines = [ln for k in range(i, j + 1) for ln in table_lines(text, bl[k][0], bl[k][1])]
            if PRECAUTION_CELL.match(lines[0][2]):
                rows = []
                for ls, le, ln in lines:
                    if rows and (ln.startswith("||") or ln.startswith("|---")):
                        rows[-1].b = le
                    else:
                        rows.append(Atom("row", ls, le, caption=caption))
                push(rows[0])
                out.extend(rows[1:])
            else:
                head = [ln for _, _, ln in lines[:2]]
                push(Atom("table", s, bl[j][1], caption=caption, header=head))
            caption = ""
            i = j + 1
        elif STEP.match(first):
            j = i
            while (j + 1 < len(bl) and not STEP.match(bl[j + 1][2]) and not HEADING.match(bl[j + 1][2])
                   and not CAPTION.match(bl[j + 1][2]) and not bl[j + 1][2].startswith("|")):
                j += 1
            push(Atom("step", s, bl[j][1]))
            i = j + 1
        else:
            push(Atom("prose", s, e))
            i += 1
    if pending is not None:  # headings or captions with nothing after them in the subsection
        if out:
            out[-1].b = bl[-1][1]
        else:
            out.append(Atom("prose", pending, bl[-1][1]))
    return out


def sections(toc):
    """(chapter title, subsection title, start, end); the chapter heading joins its first subsection."""
    out = []
    for ch in (e for e in toc if e["level"] == 1):
        subs = [e for e in toc if e["level"] == 2 and ch["start"] <= e["start"] < ch["end"]]
        for j, s in enumerate(subs):
            out.append((ch["title"], s["title"], ch["start"] if j == 0 else s["start"], s["end"]))
    return out


def build_element_units(text, offsets, toc, size=300, prefix=True):
    """Units (A1 class, so fill() and the token ruler are unchanged), unit ids, retrieval texts, kinds."""
    u = Units(offsets)
    ids, rtext, kind = [], {}, {}
    overlap = round(size * 0.15)

    def add(k, a, b, extra, path):
        uid = f"E{len(ids)}"
        u.add(uid, a, b)
        ids.append(uid)
        kind[uid] = k
        body = text[a:b]
        if extra and extra.split("\n")[0] in body:  # first piece already holds its caption
            extra = ""
        rtext[uid] =(f"Section: {path}\n" if prefix else "") + (extra + "\n" if extra else "") + body

    def add_sized(k, a, b, extra, path):
        if ntok(u, a, b) <= size:
            add(k, a, b, extra, path)
            return
        for wa, wb in make_chunks(offsets[u.tok(a):u.tok(b)], size, overlap):
            add(k, wa, wb, extra, path)

    for ch, sub, a, b in sections(toc):
        path = f"{ch} > {sub}"
        group = None
        for at in atoms(text, a, b) + [None]:
            groupable = at is not None and at.kind in ("step", "prose")
            if group and (not groupable or ntok(u, group[0], at.b) > size):
                add_sized("text", group[0], group[1], "", path)
                group = None
            if at is None:
                break
            if groupable:
                group = [group[0] if group else at.a, at.b]
            elif at.kind == "row":
                add("row", at.a, at.b, at.caption, path)
            elif at.kind == "notice":
                add_sized("notice", at.a, at.b, "", path)
            else:  # table: pieces of whole rows, caption and header repeated in the retrieval text
                add_table(u, text, at, size, path, add)
    return u, ids, rtext, kind


def add_table(u, text, at, size, path, add):
    lines = table_lines(text, at.a, at.b)
    extra = "\n".join([at.caption] + at.header) if at.caption else "\n".join(at.header)
    if ntok(u, at.a, at.b) <= size:
        add("table", at.a, at.b, "", path)
        return
    start = at.a
    for k, (ls, le, _) in enumerate(lines):
        if ntok(u, start, le) > size and ls > start:
            add("table", start, lines[k - 1][1], "" if start == at.a else extra, path)
            start = ls
    add("table", start, at.b, "" if start == at.a else extra, path)


def ntok(u, a, b):
    """Tokens of text[a:b] on the generator's ruler."""
    return u.tok(b) - u.tok(a)
