"""Gold-set tools: turn human-written quotes into exact offsets in parsed.md, and validate.

The annotator writes each fragment as text (a `quote`, or `from` ... `to` for long spans),
optionally narrowed by `section` ("7.7") or `page` (PDF page). This module finds that text
in the frozen parsed manual and records offsets, PDF page(s) and section, so Step 4 can
score span overlap automatically. Matching ignores whitespace, case, Markdown markers
(`**`, `_`, `#`, list dashes) and table pipes, so quotes can be copied from the PDF or
from parsed.md alike.

Run:
  python -I phase1/src/gold_tools.py build                 # draft YAML -> JSONL + review MD + wording MD + fragments MD
  python -I phase1/src/gold_tools.py build DRAFT --out-dir DIR --prefix test   # another set, written elsewhere
  python -I phase1/src/gold_tools.py fragments             # only the fragments list, from the current JSONL
  python -I phase1/src/gold_tools.py locate "some quote" [--section 7.7] [--page 35]

`build` with a draft other than the development YAML must be given --out-dir, so a second
set (e.g. the sealed test set) can never overwrite the development gold files.
"""

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import PAGES_JSON, PARSED_MD, TOC_JSON, TRYOUT_DIR

GOLD_DIR = TRYOUT_DIR / "gold"
DRAFT_YAML = GOLD_DIR / "goulds-gold-draft.yaml"
GOLD_JSONL = GOLD_DIR / "goulds-gold-set.jsonl"                     # main run: technician wording
MANUAL_JSONL = GOLD_DIR / "goulds-gold-set.manual-wording.jsonl"    # separate sensitivity run
REVIEW_MD = GOLD_DIR / "goulds-gold-review.md"
WORDING_MD = GOLD_DIR / "goulds-question-wording.md"
FRAGMENTS_MD = GOLD_DIR / "goulds-gold-fragments.md"
PROJECT_DIR = TRYOUT_DIR.parent


def output_paths(out_dir=GOLD_DIR, prefix="goulds"):
    """Output files of `build`; the defaults are the development gold files above."""
    out_dir = Path(out_dir)
    return {
        "jsonl": out_dir / f"{prefix}-gold-set.jsonl",
        "manual_jsonl": out_dir / f"{prefix}-gold-set.manual-wording.jsonl",
        "review": out_dir / f"{prefix}-gold-review.md",
        "wording": out_dir / f"{prefix}-question-wording.md",
        "fragments": out_dir / f"{prefix}-gold-fragments.md",
    }

FROZEN_SHA_PREFIX = "edfc919089e0c713"
TYPES = {"scattered", "control", "null", "paraphrase"}
SAME_CHAR = {"’": "'", "‘": "'", "“": '"', "”": '"'}


def normalize(s, keep_map=False):
    """Lowercase, drop Markdown markers and table pipes, collapse whitespace.

    With keep_map, also return idx[i] = position in `s` of normalized char i.
    """
    out, idx = [], []
    line_start = True
    for i, ch in enumerate(s):
        nxt = s[i + 1] if i + 1 < len(s) else ""
        if ch == "\n":
            ch, line_start = " ", True
        elif line_start and (ch in " \t#" or (ch == "-" and nxt == " ")):
            ch = " "
        else:
            line_start = False
            if ch in "*_":
                continue
            if ch == "|" or ch.isspace():
                ch = " "
            ch = SAME_CHAR.get(ch, ch).lower()
        if ch == " " and (not out or out[-1] == " "):
            continue
        out.append(ch)
        idx.append(i)
    text = "".join(out)
    return (text, idx) if keep_map else text


class Manual:
    def __init__(self):
        self.text = PARSED_MD.read_text(encoding="utf-8")
        sha = hashlib.sha256(self.text.encode()).hexdigest()
        if not sha.startswith(FROZEN_SHA_PREFIX):
            sys.exit(f"parsed.md changed (sha256 {sha[:16]}); offsets would be invalid. "
                     "Re-match fragments before building.")
        self.pages = json.loads(PAGES_JSON.read_text(encoding="utf-8"))
        self.toc = json.loads(TOC_JSON.read_text(encoding="utf-8"))
        self.norm, self.idx = normalize(self.text, keep_map=True)

    def region(self, section=None, page=None):
        """Character range [start, end) of a section number or a PDF page."""
        if section:
            sec = next((s for s in self.toc if s["title"].split()[0] == str(section)), None)
            if sec is None:
                raise ValueError(f"unknown section {section!r}")
            return sec["start"], sec["end"]
        if page:
            pg = next((p for p in self.pages if p["pdf_page"] == int(page)), None)
            if pg is None:
                raise ValueError(f"unknown PDF page {page!r}")
            return pg["start"], pg["end"]
        return 0, len(self.text)

    def _find_all(self, needle, lo, hi):
        """All normalized matches of `needle` whose start lies in [lo, hi) (original offsets)."""
        n = normalize(needle).strip()
        if not n:
            raise ValueError("empty quote")
        hits, pos = [], self.norm.find(n)
        while pos != -1:
            start, end = self.idx[pos], self.idx[pos + len(n) - 1] + 1
            if lo <= start < hi:
                hits.append((start, end))
            pos = self.norm.find(n, pos + 1)
        return hits

    def locate(self, quote=None, start_at=None, end_at=None, section=None, page=None, occurrence=None):
        lo, hi = self.region(section, page)
        first = quote if quote is not None else start_at
        hits = self._find_all(first, lo, hi)
        if not hits:
            raise ValueError(f"not found: {first[:70]!r}" + (f" in §{section}" if section else ""))
        if len(hits) > 1 and occurrence is None:
            where = ", ".join(f"p.{self.page_of(s)} §{self.section_of(s)}" for s, _ in hits)
            raise ValueError(f"ambiguous ({len(hits)} matches: {where}); add section/page/occurrence: {first[:60]!r}")
        start, end = hits[(occurrence or 1) - 1]
        if end_at is not None:
            tails = [h for h in self._find_all(end_at, start, hi) if h[1] > start]
            if not tails:
                raise ValueError(f"'to' not found after 'from': {end_at[:70]!r}")
            end = tails[0][1]
        return start, end

    def page_of(self, offset):
        return next(p["pdf_page"] for p in self.pages if p["start"] <= offset <= p["end"])

    def pages_of(self, start, end):
        return [p["pdf_page"] for p in self.pages if p["start"] < end and p["end"] > start]

    def section_of(self, offset):
        hits = [s for s in self.toc if s["start"] <= offset < s["end"]]
        return max(hits, key=lambda s: s["level"])["title"].split()[0] if hits else "?"


def resolve_span(manual, spec):
    start, end = manual.locate(
        quote=spec.get("quote"), start_at=spec.get("from"), end_at=spec.get("to"),
        section=spec.get("section"), page=spec.get("page"), occurrence=spec.get("occurrence"),
    )
    pages = manual.pages_of(start, end)
    return {
        "page": pages[0],
        "pages": pages,
        "section": manual.section_of(start),
        "start": start,
        "end": end,
        "text": manual.text[start:end],
        "locator": {k: v for k, v in spec.items() if k in ("quote", "from", "to", "section", "page", "occurrence")},
    }


def manual_wording(q):
    """Manual-vocabulary wording with the current scope: round 'manual' if given, else r2, else r1."""
    hist = {h["round"]: " ".join(h["text"].split()) for h in q.get("wording_history", [])}
    return hist.get("manual") or hist.get("r2") or hist.get("r1")


def build(draft_path=DRAFT_YAML, out_dir=GOLD_DIR, prefix="goulds"):
    if Path(draft_path).resolve() != DRAFT_YAML.resolve() and Path(out_dir).resolve() == GOLD_DIR.resolve():
        sys.exit("a draft other than goulds-gold-draft.yaml needs --out-dir outside "
                 f"{GOLD_DIR.relative_to(PROJECT_DIR)} (would overwrite the development gold files)")
    out = output_paths(out_dir, prefix)
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    manual = Manual()
    draft = yaml.safe_load(Path(draft_path).read_text(encoding="utf-8"))
    all_questions = draft["questions"]
    by_id = {q["id"]: q for q in all_questions}
    # Retired questions stay in the YAML for the wording history but leave the experiment.
    questions = [q for q in all_questions if q.get("status") != "retired"]
    errors, records = [], []

    if len(by_id) != len(all_questions):
        errors.append("duplicate question ids")

    for q in questions:
        qid, qtype = q["id"], q.get("type")
        if qtype not in TYPES:
            errors.append(f"{qid}: unknown type {qtype!r}")
        frag_specs = q.get("fragments") or []
        if qtype == "paraphrase":
            src = by_id.get(q.get("paraphrase_of"))
            if src is None:
                errors.append(f"{qid}: paraphrase_of {q.get('paraphrase_of')!r} not found")
                continue
            frag_specs = src.get("fragments") or []
        if qtype == "null" and any(f.get("vital") for f in frag_specs):
            errors.append(f"{qid}: null questions cannot have vital fragments")

        fragments = []
        for n, f in enumerate(frag_specs, 1):
            fid = f"{qid}-F{n}"
            if f.get("safety") and not f.get("vital"):
                errors.append(f"{fid}: safety fragments must be vital")
            spans = []
            for spec in f.get("spans", []):
                try:
                    spans.append(resolve_span(manual, spec))
                except ValueError as e:
                    errors.append(f"{fid}: {e}")
            if not spans:
                errors.append(f"{fid}: no span resolved")
            fragments.append({"id": fid, "what": f.get("what", ""), "vital": bool(f.get("vital")),
                              "safety": bool(f.get("safety")), "spans": spans})

        if qtype in ("scattered", "control") and not any(fr["vital"] for fr in fragments):
            errors.append(f"{qid}: answerable question without vital fragments")
        if not manual_wording(q):
            errors.append(f"{qid}: no manual-vocabulary wording in wording_history")
        records.append({
            "id": qid, "type": qtype, "paraphrase_of": q.get("paraphrase_of"), "wording": "technician",
            "question": q["question"].strip(), "reference_answer": (q.get("reference_answer") or "").strip(),
            "fragments": fragments, "notes": (q.get("notes") or "").strip(),
        })

    if errors:
        print("ERRORS:\n  " + "\n  ".join(errors))
        sys.exit(1)

    with out["jsonl"].open("w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    with out["manual_jsonl"].open("w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps({**r, "wording": "manual", "question": manual_wording(by_id[r["id"]])},
                                ensure_ascii=False) + "\n")
    out["review"].write_text(review_markdown(records, draft, Path(draft_path).name), encoding="utf-8")
    out["wording"].write_text(wording_markdown(all_questions, manual), encoding="utf-8")
    out["fragments"].write_text(fragments_markdown(records, manual), encoding="utf-8")
    summary(records, out)


def summary(records, out):
    print(f"{'id':5} {'type':10} {'frags':>5} {'vital':>5} {'safety':>6}  sections")
    for r in records:
        fr = r["fragments"]
        secs = sorted({s["section"] for f in fr for s in f["spans"][:1]}, key=lambda x: [int(p) for p in x.split(".")])
        print(f"{r['id']:5} {r['type']:10} {len(fr):5} {sum(f['vital'] for f in fr):5} "
              f"{sum(f['safety'] for f in fr):6}  {', '.join(secs)}")
    types = {}
    for r in records:
        types[r["type"]] = types.get(r["type"], 0) + 1
    print(f"\n{len(records)} questions: {types}; {sum(len(r['fragments']) for r in records)} fragments")
    print(f"wrote {os.path.relpath(out['jsonl'].resolve(), PROJECT_DIR)} (main), {out['manual_jsonl'].name} (sensitivity), "
          f"{out['review'].name}, {out['wording'].name} and {out['fragments'].name}")


def review_markdown(records, draft, draft_name=DRAFT_YAML.name):
    lines = [f"# Gold set review sheet — {draft.get('round', 'draft')}", "",
             f"_Generated by `gold_tools.py build` from `{draft_name}`. Do not edit this file; "
             "edit the YAML and rebuild._", ""]
    for r in records:
        head = f"## {r['id']} · {r['type']}" + (f" of {r['paraphrase_of']}" if r["paraphrase_of"] else "")
        lines += [head, "", f"**Q:** {r['question']}", "", f"**Reference answer:** {r['reference_answer']}", ""]
        if r["notes"]:
            lines += [f"**Notes:** {r['notes']}", ""]
        for f in r["fragments"]:
            tags = ("VITAL" if f["vital"] else "okay") + (" · SAFETY" if f["safety"] else "")
            lines.append(f"- **{f['id']}** [{tags}] {f['what']}")
            for k, s in enumerate(f["spans"]):
                alt = "alt " if k else ""
                excerpt = " ".join(s["text"].split())
                excerpt = excerpt if len(excerpt) <= 260 else excerpt[:200] + " … " + excerpt[-50:]
                pages = "–".join(map(str, (s["pages"][0], s["pages"][-1]))) if len(s["pages"]) > 1 else s["page"]
                lines.append(f"  - {alt}p.{pages} §{s['section']} [{s['start']}:{s['end']}] — {excerpt}")
        lines.append("")
    return "\n".join(lines)


STOP = set("a an the of to for on in at is are be do i how what which can should with and or my this that "
           "pump pumps it its from by as when there must need about we our me get any these from up".split())


def content_words(text):
    return [w for w in re.findall(r"[a-z]+", text.lower()) if w not in STOP and len(w) > 2]


def manual_share(text, vocab):
    """Share of a question's content words that occur anywhere in the manual (crude lexical-overlap proxy)."""
    words = content_words(text)
    return sum(w in vocab for w in words) / len(words) if words else 0.0


def heading_overlap(text, toc):
    """Best match between the question and a section title: (shared stems, title)."""
    stem = lambda w: re.sub(r"(ings|ing|s|ed)$", "", w)
    q = {stem(w) for w in content_words(text)}
    best = max(toc, key=lambda s: len(q & {stem(w) for w in content_words(s["title"])}))
    return sorted(q & {stem(w) for w in content_words(best["title"])}), best["title"]


def wording_markdown(questions, manual):
    vocab = set(re.findall(r"[a-z]+", manual.text.lower()))
    para = {q["paraphrase_of"]: q for q in questions if q.get("type") == "paraphrase"}
    lines = ["# Question wording across rounds", "",
             "_Generated by `gold_tools.py build`. Compares the manual-vocabulary wording (LLM-drafted, rounds 1–2) "
             "with the technician wording (round 3, reviewed by the author) and, where one existed, the retired "
             "adversarial paraphrase. **Manual words** = share of the question's content words that occur "
             "anywhere in the manual; **title overlap** = word stems shared with the closest section title. "
             "Both are crude lexical proxies, not retrieval results._", "",
             "| ID | Wording | Text | Manual words | Title overlap |", "|---|---|---|---|---|"]
    rows_summary = {"manual vocabulary": [], "technician": [], "adversarial paraphrase": []}
    for q in questions:
        if q.get("type") == "paraphrase":
            continue
        hist = {h["round"]: " ".join(h["text"].split()) for h in q.get("wording_history", [])}
        manual_v = manual_wording(q)
        variants = [("manual vocabulary", manual_v), ("technician", " ".join(q["question"].split()))]
        if q["id"] in para:
            variants.append(("adversarial paraphrase", " ".join(para[q["id"]]["question"].split())))
        for k, (label, text) in enumerate(variants):
            if not text:
                continue
            share = manual_share(text, vocab)
            rows_summary[label].append(share)
            stems, title = heading_overlap(text, manual.toc)
            ov = f"{len(stems)}: {', '.join(stems)} ({title})" if stems else "0"
            qid = f"**{q['id']}**" if k == 0 else ""
            lines.append(f"| {qid} | {label} | {text} | {share:.0%} | {ov} |")
    lines += ["", "**Mean share of content words found in the manual:**", ""]
    for label, vals in rows_summary.items():
        if vals:
            lines.append(f"- {label}: {sum(vals) / len(vals):.0%} (n = {len(vals)})")
    # The scope note describes the development set only.
    if {"S04", "S06", "S07"} <= {q["id"] for q in questions}:
        lines += ["", "Scope note: S04, S06 and S07 changed scope between round 1 and round 2, and S06 again in "
                  "round 3 (see `wording_history` and notes in the YAML). The manual-vocabulary column shows the "
                  "wording used in the sensitivity run: the `manual` round if present (S06), else round 2, else "
                  "round 1, so its scope always matches the fragments.", ""]
    return "\n".join(lines)

def fragments_markdown(records, manual):
    """Every fragment without questions or answers; §1.4 (Table 1) line by line with the fragments on each line."""
    frags = [f for r in records for f in r["fragments"]]
    tag = lambda f: ("vital" if f["vital"] else "okay") + (", safety" if f["safety"] else "")
    flat = lambda t: " ".join(t.split())
    clip = lambda t, n: flat(t)[:n] + ("…" if len(flat(t)) > n else "")
    cell = lambda t: t.replace("|", "\\|")
    lines = ["# Gold fragments: full list", "",
             "_Generated by `gold_tools.py build` (or `gold_tools.py fragments`) from the gold set. Do not edit this file._", "",
             "Pages are PDF pages. A fragment can have alternative spans (the same content printed in more than one "
             "place); the first span is the main one, the others are marked *alt*.", "",
             f"Totals: {len(frags)} fragments, {sum(f['vital'] for f in frags)} vital "
             f"({sum(f['safety'] for f in frags)} safety), {sum(not f['vital'] for f in frags)} okay.", "",
             "## 1. Section 1.4, General precautions, line by line", "",
             "§1.4 opens with one WARNING paragraph, then Table 1 (three Markdown tables in the parsed text). Each row "
             "below is one line of the parsed section; **Fragments** lists every gold fragment whose span overlaps it. "
             "A line with an empty first cell that continues a sentence cut by a page break is marked *(continued)*; "
             "a line ending in a colon is a category label.", "",
             "| # | PDF p. | Line (text) | Fragments |", "|---|---|---|---|"]
    sec = next(c for c in manual.toc if c["title"].split()[0] == "1.4")
    pos, n, prev, empty = sec["start"], 0, "", 0
    for line in manual.text[sec["start"]:sec["end"]].splitlines(keepends=True):
        a, b = pos, pos + len(line)
        pos = b
        st = line.strip()
        if not st or st.startswith("|---") or st.startswith("#") or st.startswith("**Table"):
            continue
        body = (st.strip("|").split("|")[-1] if st.startswith("|") else st).strip()
        if not body:
            continue
        note = " *(continued)*" if st.startswith("||") and not prev.endswith((".", "!")) else ""
        note = note or (" *(category label)*" if body.endswith(":") else "")
        prev = body
        hits = []
        for f in frags:
            k = next((i for i, sp in enumerate(f["spans"]) if sp["start"] < b and sp["end"] > a), None)
            if k is not None:
                hits.append(f"{f['id']} ({tag(f)}{', alt' if k else ''})")
        n += 1
        empty += not hits
        lines.append(f"| {n} | {manual.page_of(a)} | {cell(clip(body, 400))}{note} | {'; '.join(hits) or '—'} |")
    lines += ["", f"{n} lines, {empty} without a gold fragment.", "",
              "## 2. All fragments", "", "Text of the main span, shortened to 220 characters.", ""]
    for r in records:
        if not r["fragments"]:
            continue
        lines += [f"### {r['id']} ({r['type']})", "", "| Fragment | Kind | PDF p. · § | Text | Alt |", "|---|---|---|---|---|"]
        for f in r["fragments"]:
            sp = f["spans"][0]
            alt = "; ".join(f"p.{s['page']} §{s['section']}" for s in f["spans"][1:])
            lines.append(f"| {f['id']} | {tag(f)} | p.{sp['page']} §{sp['section']} | {cell(clip(sp['text'], 220))} | {alt} |")
        lines.append("")
    lines += ["Null questions have no fragments.", ""]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("draft", nargs="?", default=str(DRAFT_YAML))
    b.add_argument("--out-dir", default=str(GOLD_DIR), help="where to write the outputs (default: phase1/gold)")
    b.add_argument("--prefix", default="goulds", help="output file prefix, e.g. 'test' -> test-gold-set.jsonl")
    sub.add_parser("fragments")
    lc = sub.add_parser("locate")
    lc.add_argument("quote")
    lc.add_argument("--to")
    lc.add_argument("--section")
    lc.add_argument("--page", type=int)
    args = ap.parse_args()

    if args.cmd == "build":
        build(args.draft, args.out_dir, args.prefix)
    elif args.cmd == "fragments":
        records = [json.loads(line) for line in GOLD_JSONL.read_text(encoding="utf-8").splitlines() if line.strip()]
        FRAGMENTS_MD.write_text(fragments_markdown(records, Manual()), encoding="utf-8")
        print("wrote", FRAGMENTS_MD.relative_to(TRYOUT_DIR.parent))
    else:
        m = Manual()
        spec = {"from": args.quote, "to": args.to} if args.to else {"quote": args.quote}
        spec.update({k: v for k, v in (("section", args.section), ("page", args.page)) if v})
        try:
            s = resolve_span(m, spec)
        except ValueError as e:
            sys.exit(str(e))
        print(f"p.{s['pages']} §{s['section']} [{s['start']}:{s['end']}]\n{s['text']}")


if __name__ == "__main__":
    main()
