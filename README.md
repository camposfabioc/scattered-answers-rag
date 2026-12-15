# Scattered answers in equipment manuals: code and data

Code, configurations, answer keys and results for the MSc thesis of Fábio Césare Campos
(Master of Science in Applied Data Science and AI, OPIT – Open Institute of Technology).
The study asks how a retrieval-augmented generation (RAG) system can give complete and
safe answers when the answer to a maintenance question is scattered across a long
equipment manual, with the general safety precautions far from the procedures they govern.

The folders follow the two phases of the thesis methodology (Chapter 3):

| Folder | Thesis | Content |
|---|---|---|
| `phase1/` | Phase 1: Building the Baseline | Parser, gold set, configurations R1–R4, retrieval logs, hand verdicts, failure analysis |
| `phase2/` | Phase 2: The Design Ladder | Steps 1–10, automatic judges, finalists, final configuration, sealed test |
| `analysis/` | Chapter 4 | The exact McNemar tests of *The Sealed Test* |
| `tools/` | | Restores the manual's text into the data files from your own copy of the manual |

Phase 2 imports the Phase 1 code (`phase1/src`, `phase1/official_run/src`), so the two
folders work together and must stay side by side.

## The manual is not included

The study uses one manual: ITT Goulds Pumps, *Model 3755 Installation, Operation, and
Maintenance Manual*, form IOM.3755.en-US.2021.09. It is copyrighted by its publisher, so
this repository contains **no text of the manual** and no PDF. The answer keys give
questions, fragment offsets, page numbers and section identifiers only.

Where a data field held an exact passage of the manual (the text of every gold fragment
span and its locating quotes, among others), the passage is stored as a pointer,
`"<<manual:START:END>>"`, into the parsed manual, and can be restored. Strings that mixed
manual text with other text were removed and replaced by `"<<removed:sha256=…>>"`, the
first 16 hex digits of the SHA-256 of the removed string, so a regenerated string can be
checked against it. Removed, and not restorable: generated answers, prompts, the judges'
quotes and reasoning, the warning texts in the LLM caches and in the per-warning check
(`g1.jsonl`), the reference answers of the gold sets (paraphrases of the manual) and a few
notes. The full answer hashes are kept in every `answers.jsonl` (`answer_sha256`).

To work with the full data:

1. Download the manual from the manufacturer (URL and SHA-256 in
   [`phase1/data/PARSE-NOTES.md`](phase1/data/PARSE-NOTES.md)) and save it as
   `phase1/data/goulds-3755.pdf`.
2. Parse it: `python -I phase1/src/parse_manual.py`. The parse is deterministic and must
   give `goulds-3755.parsed.md` with SHA-256 `edfc9190…56bc06`.
3. Restore the passages: `python -I tools/restore_manual_text.py`. It refuses to run on
   any other version of the parse. After it, the gold fragments carry their text again,
   and the data files that had no removed strings are byte-identical to the ones used in
   the thesis.

## Setup

Tested on Linux with one NVIDIA GeForce RTX 5070 Ti (16 GB), CUDA 13, Python 3.12.

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt        # direct dependencies, pinned
# or: pip install -r requirements-lock.txt   (the full environment of the thesis runs)
```

- Retrieval models are downloaded from Hugging Face on first use, at the revisions pinned in
  `phase1/src/config.py` and `phase2/final-config.json` (BGE-M3, bge-reranker-v2-m3,
  Qwen3-Embedding-0.6B, Qwen3-Reranker-4B).
- Generation and the first judge run locally through [Ollama](https://ollama.com) 0.18.2:
  `ollama pull qwen3.5:9b` (digest `6488c96fa5fa`) and `ollama pull gpt-oss:20b`.
- The second judge (`phase2/eval/judge2.py`) calls the OpenAI API. Put your own key in a
  `.env` file at the repository root (see `.env.example`). Nothing else uses a hosted model.

Run every script from the repository root with `python -I <script>`; the usage of each
script is in its docstring. The scripts and result files keep the names they had while the
study ran: the thesis calls the stages of the ladder *steps*, the code calls them *rungs*
(`run_rung1.py` … `run_rung6.py`), and the generation steps were the fourth stage of the
work, hence `step4-*` (see *Thesis labels and folders* below). Comments and reports sometimes cite the dated development
notes, plans and pre-registrations of the study (step logs, briefs). Those are not part
of this repository.

## Reproducing the results

| What | Command | Reproduces |
|---|---|---|
| Unit checks | `python -I phase1/official_run/src/test_pipeline.py` and `python -I phase2/src/test_step3.py` | |
| Phase 1 retrieval, R1–R3 | `python -I phase1/official_run/src/run_retrieval.py` | `phase1/official_run/runs/*/*/retrieval.jsonl`, byte-identical |
| Phase 2 retrieval, Steps 1–6 | `run_rung1.py`, `run_rung2.py`, `run_rung3.py v1`, `run_rung4.py run v1`, `run_rung5.py`, `run_rung6.py run v1`, all in `phase2/src/` | All 20 `phase2/runs/<variant>/retrieval.jsonl`, byte-identical |
| Answers | `phase1/official_run/src/run_generation.py`, `phase2/src/generate.py`, `phase2/src/run_step5.py` | New answers, to compare with `answer_sha256` |
| Chance test | `python analysis/uncertainty.py` | p = 0.016 and p = 0.125 in *The Sealed Test* (the script also prints Wilson intervals) |

Retrieval is deterministic: rerunning the Phase 1 retrieval and the six Phase 2 retrieval
steps from this repository gives files byte-identical to the published ones (tested after the restore step). Generation is not fully deterministic across runs and machines, as the
thesis discusses, so regenerated answers may differ from the hashed ones. Scripts that
read answer text (the judges, the copying and failure analyses) need regenerated answers.

The cached LLM outputs that feed retrieval are kept (`phase2/index_cache`: hazard tags
and links of Step 3; `phase2/query_cache`: sub-queries of Step 4 and gap queries of
Step 6), so retrieval does not depend on a new LLM call.

`phase2/final-config.json` records the code hashes of the frozen final configuration. The
code was edited for publication (folder names and comments only), so `run_step5.py verify`
reports a code-hash mismatch; the settings, model digests and data hashes still match.

## Where the thesis numbers come from

Table numbers follow the draft of December 2026.

| Thesis | Files |
|---|---|
| Table 2, Software Components | `phase1/src/config.py`, `phase2/final-config.json` (revisions and digests) |
| Table 3, Gold Sets | `phase1/gold/goulds-gold-set.jsonl` (18 development questions), `phase2/gold/test-gold-set.jsonl` (4 sealed test questions); `*.manual-wording.jsonl` hold the manual-vocabulary wording of the same questions |
| Table 4, Configurations of Phase 1 | `phase1/src/config.py`, `phase1/official_run/src/pipeline.py`, `phase1/official_run/runs/*/config.json` |
| Tables 6 and 7, Phase 1 retrieval and answers | `phase1/official_run/results/results-table.md`, `results.json`; hand verdicts in `answer-check.csv`. Runs in `runs/R1`–`R4`; R3 before Auto-Merge is `runs/R3-before-expansion` |
| Table 8, where the fragments were lost in Phase 1; copying | `phase1/official_run/results/failure-analysis-tables.md`, `failure-analysis.json` |
| Table 9, Retrieval Steps | `phase2/results/rung1-ladder.md` … `rung6-ladder.md` (Steps 1–6) and `rung4/5/6-diagnostics.md` |
| Table 10, Retrieval After Each Kept Step | the R2, `S-25`, `R-b` and `B-c` rows of the same files |
| Table 11, Generation Steps as Screened by the Automatic Judge | `phase2/results/step4-rung1.md` (Step 7), `step4-rung2.md` (Step 8), `step4-rung3.md` (Step 9), `step4-rung4.md` (Step 10), the starting point in `step4-G0.md`; judge labels in `phase2/eval/labels-v2/triage-*.jsonl` |
| The LLM Judges | first judge: `phase2/eval/judge.py`, `validation-report.md`, labels in `eval/labels/` (`diag-*` development, `main-frozen-*` validation); second judge: `judge2.py`, `judge2-dev-report.md`, `judge2-validation-report.md`, labels in `eval/labels-v2/` |
| Table 12, Hand Check of the Three Finalists | `phase2/results/step4-manual-check.csv` (blind verdicts) with its key `step4-manual-check-KEY-do-not-open.json` |
| Tables 13–15, The Sealed Test | `phase2/results/step5-test-check.csv` (blind verdicts) with its key, `step5-tables.md` (sections 1–3), `phase2/runs/step5-test/` |
| Table 16, fragments still missing in the final configuration | the missing fragments are in the hand verdicts (`step4-manual-check.csv` for development, `step5-test-check.csv` for the test), the stage counts in `step5-tables.md` section 3; the likely reasons are the author's reading |

### Thesis labels and folders

The thesis names each Phase 2 variant by its step (Roman numeral) and a letter. The runs
keep the names they had when they ran:

| Step | Thesis labels | Folders in `phase2/runs/` |
|---|---|---|
| Starting point | R2 | `R2` |
| 1. Element units | I-a, I-b, I-c | `I-a`, `I-b`, `I-c` |
| 2. Safety channel | II-a, II-b, II-c | `S-15`, `S-25`, `S-35` |
| 3. Hazard tags and links | III-a, III-b, III-c | `T`, `L`, `T+L` |
| 4. Facet decomposition | IV-a, IV-b, IV-c | `Q-a`, `Q-b`, `Q-c` |
| 5. Reranker and embedder | V-a … V-d | `R-a` … `R-d` |
| 6. Second round | VI-a, VI-b, VI-c | `B-a`, `B-b`, `B-c` |
| Starting point of the generation steps | VI-c with the prompt and generator of Phase 1 | `G0` |
| 7. Generator | VII-a, VII-b, VII-c | `G4-a`, `G4-b`, `G4-c` |
| 8. Structured answer | VIII-a, VIII-b, VIII-c | `G2-a`, `G2-b`, `G2-c` |
| 9. Per-warning check | IX-a, IX-b, IX-c | `G1G3-a`, `G1-b`, `G3-c` |
| 10. Context order | X-a, X-b, X-c | `O-a`, `O-b`, `O-c`; the second generation of X-a is `O-a-rerun`, its second judgment `eval/labels-v2/triage-O-a-judge2.jsonl` |
| Sealed test | final configuration, R2, R4 | `step5-test/final`, `step5-test/R2`, `step5-test/R4` |

The final configuration is VI-c with the answer step of `G0`; the finalists of Table 12 are
`G0`, `G1-b` (IX-b) and `O-a` (X-a).

Only the runs and files that the thesis reports are included. Some generated tables
(`results-table.md`, `rung<N>-ladder.md`, `step4-*.md`, `step5-tables.md`) also list
side rows of the study that are not reported in the thesis, and the scripts can write
such rows again (for example an embedder comparison in Phase 1); their runs are not in
this repository.

## Licence

- Code (`*.py`): MIT, see [`LICENSE`](LICENSE).
- Questions, annotations, verdicts and results: CC BY 4.0, see [`LICENSE-DATA`](LICENSE-DATA).
- The Goulds 3755 manual is not covered by either licence and is not distributed here.
- Third-party packages keep their own licences (PyMuPDF and PyMuPDF4LLM are AGPL-3.0).

## Citation

See [`CITATION.cff`](CITATION.cff).
