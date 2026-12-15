# Parse notes: Goulds Model 3755 IOM

**Source.** `goulds-3755.pdf`, ITT Goulds Pumps, *Model 3755 Installation, Operation, and Maintenance Manual*, form IOM.3755.en-US.2021.09. It has 40 pages, a born-digital text layer and a 55-entry PDF outline. Its sha256 is `411e81c6d2d42b97109254bca2603981fc03f3573650a6ba3c5e5e4386a042df`. The manufacturer's server names the file `Goulds-3775.pdf` ("3775" is their file name, not a typo); save it as `phase1/data/goulds-3755.pdf`.

**Source URL.** <https://www.gouldspumps.com/getmedia/27fb8046-bba0-4c9f-9b3f-8a0552c0dfbf/Goulds-3775.pdf> (official Goulds site; downloaded 2026-10-07). The server returns an HTML page instead of the PDF to scripted downloads, so the hash could not be re-checked automatically on 2026-10-12; identify the document by its form number and the sha256 above.

**Parser.** PyMuPDF4LLM 1.28.2 with `pymupdf-layout` 1.28.2 (CPU layout model), run by `src/parse_manual.py`. The output is deterministic: two runs gave the same sha256. **Frozen version for the gold set:** `goulds-3755.parsed.md` sha256 begins `edfc919089e0c713` (65,723 characters). Gold-fragment offsets, and the `<<manual:START:END>>` pointers in the data files, are valid only for this hash: `tools/restore_manual_text.py` refuses to run on any other version.

**Outputs.**

| File | Content |
|---|---|
| `goulds-3755.parsed.md` | Canonical text, 65,723 characters (~16.4k bge-m3 tokens). **Gold-fragment offsets refer to this file**; re-parsing invalidates them. |
| `goulds-3755.pages.json` | PDF page → `[start, end)` character span in `parsed.md`, with the printed page number. |
| `goulds-3755.toc.json` | All 55 outline sections (7 chapters, 48 subsections) with level, PDF/printed page and `[start, end)` span in `parsed.md`. A section ends where the next section of the same or a higher level starts. |

## Settings and why

| Setting | Value | Reason |
|---|---|---|
| OCR | off (`use_ocr=False`) | Text-only rule. The layout path OCRs image regions by default, which would have pulled the scanned table on PDF p. 33 into the text. |
| Page headers and footers | dropped | The running title ("Model 3755 Installation, Operation…") and page numbers would otherwise sit inside chunks. |
| Pages 1–4 | skipped | Cover, blank page and printed TOC. The TOC is kept as `toc.json`; as text it would be a retrievable chunk matching almost any query. |
| Table cells | `-<br>` between lowercase letters joined; other `<br>` → space | Line-break hyphens inside cells ("trap-<br>ped", "misalign-<br>ment"). All 22 words were checked: every join is a genuine line-break hyphen. Body text was already de-hyphenated by the parser. |
| Blank lines | runs of 3+ newlines collapsed to one blank line | Cosmetic. |

## Page numbers

**Printed page = PDF page − 2** (e.g. printed p. 31 = PDF p. 33). The outline, `pages.json` and gold fragments use **PDF pages**. Page numbers in the manual's own cross-references ("see … on page 29") are **printed** pages.

## What the parser lost (image-only content, excluded under the text-only rule)

| PDF p. (printed) | Content | Effect on questions |
|---|---|---|
| 33 (31) | One scanned image holding two tables: **(a) the parts list and interchangeability table** (item no. → part name, material, interchangeability by group S/M/L and size), and **(b) "Construction details"**: casing thickness, max working pressure and test pressure (psi), stuffing box dimensions and packing size, shaft and sleeve diameters, bearing numbers, and **temperature limits** (max liquid temperature without cooling, with quenching gland, with water-cooled frame, with both) | Any question needing pressure limits, packing size or the temperature-limit table needs image-only content. Temperature thresholds for cooling and quenching *also* appear in text (§3.5, §3.6: 180/220/250/350 °F), so a question like "pumping a 240 °F liquid" can be answered from text, but not the construction-details limits themselves. The parts' item numbers in procedures, e.g. "(356)", are defined only in table (a); procedures usually name the part next to the number, so little is lost. |
| 31–32 (29–30) | Sectional-view drawings (two wearing rings; suction ring only; oil-lubricated construction) | Only the size lists and captions survive. |
| various | Figures 1–13 are drawings; only captions survive | Notably **Figure 7, pipe submergence and entrance calculation** (PDF p. 17): §2.5 refers the submergence calculation to the data in Figure 7, so that data is image-only. Figure 8's A/B oiler table and Table 4 (impeller locating, PDF p. 37) **are** in the text layer and parsed correctly. |
