"""Checks for the Step 3 helpers that do not need models.

    python -I phase2/src/test_step3.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import SEALED_DIR, load_dev_questions, with_tail  # noqa: E402


def test_sealed_set_refused():
    for name in ("test-gold-set.jsonl", "test-gold-set.manual-wording.jsonl", "anything.jsonl"):
        try:
            load_dev_questions(SEALED_DIR / name)
        except PermissionError:
            continue
        raise AssertionError(f"{name} was not refused")
    # also through a path that walks out and back in
    try:
        load_dev_questions(SEALED_DIR / ".." / "gold" / "test-gold-set.jsonl")
    except PermissionError:
        pass
    else:
        raise AssertionError("relative path into gold/ was not refused")


def test_dev_set_loads():
    qs = load_dev_questions()
    assert len(qs) == 18
    assert sum(q["type"] == "scattered" for q in qs) == 10


def test_tail():
    assert with_tail(["c", "a"], ["a", "b", "c", "d"]) == ["c", "a", "b", "d"]
    assert with_tail([], ["a", "b"]) == ["a", "b"]


def test_units_cover_manual():
    """Element units leave no non-space character of the manual uncovered (plan, Verificação);
    the safety channel has 42 Table 1 rows + 12 blocks, 50 after the §1.3 definitions."""
    import json

    from config import TOC_JSON
    from pipeline import Manual
    from run_rung2 import channel_units, combined_units
    from units import build_element_units

    manual = Manual()
    toc = json.loads(TOC_JSON.read_text(encoding="utf-8"))
    offsets = manual.tok(manual.text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
    for size, n in ((300, 136), (150, 189)):
        u, ids, _, kind = build_element_units(manual.text, offsets, toc, size=size, prefix=True)
        assert len(ids) == n, (size, len(ids))
        covered = bytearray(len(manual.text))
        for i in ids:
            a, b = u.span[i]
            covered[a:b] = b"\x01" * (b - a)
        holes = [k for k, c in enumerate(manual.text) if not c.isspace() and not covered[k]]
        assert not holes, (size, holes[:10])
    assert sum(k == "row" for k in kind.values()) == 42
    u, prec, pkind = combined_units(manual, offsets, toc)
    assert len(prec) == 54 and sum(k == "notice" for k in pkind.values()) == 12
    assert len(channel_units(manual, u, prec, toc)) == 50


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
