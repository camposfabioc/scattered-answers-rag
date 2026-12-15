"""Put the manual's text back into the data files, from your own parse of the manual.

The published data files contain no text of the Goulds 3755 manual. Every string that was
an exact passage of the parsed manual is stored as a pointer, "<<manual:START:END>>",
into phase1/data/goulds-3755.parsed.md. Strings that mixed manual text with other text
(generated answers, prompts, judge quotes) were removed and replaced by
"<<removed:sha256=...>>", the first 16 hex digits of the SHA-256 of the removed string, so a
regenerated string can be checked against it.

Steps:
  1. Download the manual (form IOM.3755.en-US.2021.09) from the manufacturer and save it as
     phase1/data/goulds-3755.pdf (see phase1/data/PARSE-NOTES.md for URL and hash).
  2. python -I phase1/src/parse_manual.py
  3. python -I tools/restore_manual_text.py          # rewrites the data files in place
     python -I tools/restore_manual_text.py --check  # only counts the pointers
"""

import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARSED = ROOT / "phase1" / "data" / "goulds-3755.parsed.md"
PARSED_SHA256 = "edfc919089e0c71379a952ffb72fb13b9c3fd15234e5e673e6d65040f256bc06"
POINTER = re.compile(r'"<<manual:(\d+):(\d+)>>"')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="count pointers, change nothing")
    args = ap.parse_args()
    if not PARSED.exists():
        raise SystemExit(f"{PARSED.relative_to(ROOT)} not found: download the PDF and run phase1/src/parse_manual.py first")
    data = PARSED.read_bytes()
    if hashlib.sha256(data).hexdigest() != PARSED_SHA256:
        raise SystemExit("parsed.md does not match the version the offsets refer to (see PARSE-NOTES.md)")
    text = data.decode("utf-8")
    files = total = 0
    for f in sorted(list(ROOT.glob("phase*/**/*.json")) + list(ROOT.glob("phase*/**/*.jsonl"))):
        raw = f.read_text(encoding="utf-8")
        n = len(POINTER.findall(raw))
        if not n:
            continue
        files += 1
        total += n
        if not args.check:
            # same escaping as the file was written with: raw UTF-8 if it holds any non-ASCII character
            ascii_only = all(ord(ch) < 128 for ch in raw)
            raw = POINTER.sub(lambda m: json.dumps(text[int(m.group(1)):int(m.group(2))], ensure_ascii=ascii_only), raw)
            f.write_text(raw, encoding="utf-8")
    print(f"{total} pointers in {files} files" + ("" if args.check else " restored"))


if __name__ == "__main__":
    main()
