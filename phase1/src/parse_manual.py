"""Parse the Goulds 3755 manual into the canonical text used by every later step.

Outputs (all in phase1/data):
  goulds-3755.parsed.md   canonical text; gold-fragment offsets refer to this file
  goulds-3755.pages.json  PDF page -> [start, end) character span in parsed.md
  goulds-3755.toc.json    PDF outline with each section's [start, end) span in parsed.md

Choices (see data/PARSE-NOTES.md):
  - PyMuPDF4LLM with the pymupdf-layout module (CPU).
  - OCR off: text-only rule, nothing comes from images.
  - Running page headers/footers dropped; pages 1-4 (cover, blank, printed TOC) skipped.
  - Table cells: line-break hyphens joined, <br> replaced by a space.

Run:  python -I phase1/src/parse_manual.py
"""

import hashlib
import json
import re
import sys
from pathlib import Path

import pymupdf
import pymupdf4llm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import MANUAL_PDF, PAGES_JSON, PARSED_MD, PRINTED_PAGE_OFFSET, TOC_JSON

FIRST_BODY_PAGE = 5  # 1-based; pages 1-4 are cover, blank page and printed TOC

HYPHEN_BREAK = re.compile(r"([a-z])-<br>([a-z])")


def clean_page(text, joins):
    # Only table cells carry <br>; prose is already de-hyphenated by the parser.
    for m in HYPHEN_BREAK.finditer(text):
        joins.append(m.group(0))
    text = HYPHEN_BREAK.sub(r"\1\2", text)
    text = text.replace("<br>", " ")
    text = "\n".join(line.rstrip() for line in text.splitlines())
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip("\n")


def norm_title(s):
    return re.sub(r"\s+", " ", s).strip().lower()


def locate_sections(parsed, toc):
    """Find each outline entry's heading line in parsed.md, in document order."""
    heading_re = re.compile(r"^#{1,6} \*\*(.+?)\*\*\s*$", re.M)
    headings = [(m.start(), norm_title(m.group(1))) for m in heading_re.finditer(parsed)]

    sections, cursor, missing = [], 0, []
    for level, title, pdf_page in toc:
        if pdf_page < FIRST_BODY_PAGE:
            continue
        hit = next((h for h in headings if h[0] >= cursor and h[1] == norm_title(title)), None)
        if hit is None:
            missing.append(title)
            continue
        cursor = hit[0] + 1
        sections.append({
            "level": level,
            "title": title.strip(),
            "pdf_page": pdf_page,
            "printed_page": pdf_page - PRINTED_PAGE_OFFSET,
            "start": hit[0],
        })

    # A section ends where the next section of the same or a higher level starts.
    for i, sec in enumerate(sections):
        nxt = next((s for s in sections[i + 1:] if s["level"] <= sec["level"]), None)
        sec["end"] = nxt["start"] if nxt else len(parsed)
    return sections, missing


def main():
    doc = pymupdf.open(MANUAL_PDF)
    body_pages = list(range(FIRST_BODY_PAGE - 1, doc.page_count))
    chunks = pymupdf4llm.to_markdown(
        doc,
        pages=body_pages,
        page_chunks=True,
        header=False,
        footer=False,
        use_ocr=False,
        write_images=False,
        embed_images=False,
        show_progress=False,
    )

    parts, pages, joins, pos = [], [], [], 0
    for chunk in chunks:
        pdf_page = chunk["metadata"]["page_number"]
        text = clean_page(chunk["text"], joins)
        if parts:
            parts.append("\n\n")
            pos += 2
        pages.append({
            "pdf_page": pdf_page,
            "printed_page": pdf_page - PRINTED_PAGE_OFFSET,
            "start": pos,
            "end": pos + len(text),
        })
        parts.append(text)
        pos += len(text)
    parsed = "".join(parts) + "\n"

    sections, missing = locate_sections(parsed, doc.get_toc())

    PARSED_MD.write_text(parsed, encoding="utf-8")
    PAGES_JSON.write_text(json.dumps(pages, indent=1), encoding="utf-8")
    TOC_JSON.write_text(json.dumps(sections, indent=1, ensure_ascii=False), encoding="utf-8")

    print(f"pages parsed: {len(pages)} (PDF {pages[0]['pdf_page']}-{pages[-1]['pdf_page']})")
    print(f"characters: {len(parsed)}  sha256: {hashlib.sha256(parsed.encode()).hexdigest()[:16]}")
    print(f"outline entries located: {len(sections)}; not found: {missing or 'none'}")
    print(f"hyphen joins in table cells ({len(joins)}): {sorted(set(joins))}")


if __name__ == "__main__":
    main()
