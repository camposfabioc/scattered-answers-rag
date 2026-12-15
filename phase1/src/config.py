"""Shared settings for the Goulds 3755 study (Phase 1, shared by Phase 2).

Every model is pinned to a Hugging Face commit so runs are reproducible.
Environment and model setup: see the README at the repository root.
"""

from pathlib import Path

TRYOUT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = TRYOUT_DIR / "data"

MANUAL_PDF = DATA_DIR / "goulds-3755.pdf"
PARSED_MD = DATA_DIR / "goulds-3755.parsed.md"
TOC_JSON = DATA_DIR / "goulds-3755.toc.json"
PAGES_JSON = DATA_DIR / "goulds-3755.pages.json"

# Printed page number = PDF page index (1-based) - 2. Gold fragments store the PDF page.
PRINTED_PAGE_OFFSET = 2

# The ruler for every token count in Step 4: chunk sizes, budgets, retrieved tokens and
# the num_ctx check (plan Step 4.0, D7). It is the generator's own tokenizer: it gave
# Ollama's prompt_eval_count exactly on all 55 TOC sections and on the whole manual
# (15,587 tokens). Embedders and the reranker still read the text with their own.
TOKENIZER = {
    "repo": "Qwen/Qwen3.5-9B",
    "revision": "c202236235762e1c871ad0ccb60c8ee5ba337b9a",
}

EMBEDDERS = {
    "bge-m3": {
        "repo": "BAAI/bge-m3",
        # refs/pr/130: SFconvertbot's safetensors variant of main (5617a9f).
        # transformers 5 will not load main's pytorch_model.bin, so pin what is loaded.
        "revision": "9a0624b896d81da7492a910ffa53731274b6cf3d",
        "query_prompt": None,
    },
    "qwen3-emb-0.6b": {
        "repo": "Qwen/Qwen3-Embedding-0.6B",
        "revision": "97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3",
        # Qwen3-Embedding expects an instruction on queries only (model card).
        "query_prompt": (
            "Instruct: Given a question about a pump maintenance manual, "
            "retrieve passages that answer it\nQuery: "
        ),
    },
}

RERANKERS = {
    "bge-reranker-v2-m3": {
        "repo": "BAAI/bge-reranker-v2-m3",
        "revision": "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e",
    },
}

GENERATOR = {
    "model": "qwen3.5:9b",  # Ollama tag; Q4_K_M, 9.7B
    "think": False,
    # Ollama's defaults for this model are temperature 1, presence_penalty 1.5;
    # override them so every row of the grid sees the same deterministic decoding.
    "options": {
        "temperature": 0.0,
        "top_k": 1,
        "top_p": 1.0,
        "presence_penalty": 0.0,
        "seed": 42,
        "num_ctx": 16384,  # set explicitly; Ollama truncates silently otherwise
        # Answer cap (plan Step 4.0, D6). It costs no VRAM (num_ctx sets the KV cache) and,
        # with greedy decoding, does not change answers that end earlier. An answer that
        # stops with done_reason "length" counts as a generation failure.
        "num_predict": 4096,
    },
    "keep_alive": "10m",
}

# Context before question, for every row (KohakuRAG ablation).
PROMPT_TEMPLATE = """You are assisting a maintenance technician working on a Goulds Model 3755 pump.
Answer using only the manual excerpts below. Include every safety warning, required tool,
specification and step that the excerpts give for this task. If the excerpts do not contain
the answer, say so instead of guessing.

Manual excerpts:
{context}

Question: {question}

Answer:"""
