"""
Pilot tests for :class:`boslexicon.cli.review_app.app.ReviewApp`.

Every test builds a ledger and a data file under ``tmp_path`` and passes a
fake entry provider; no test touches the network or the repository's data.
"""

from __future__ import annotations

import ast
from pathlib import Path

from boslexicon.cli.review_app.reasons import REASON_WORDS
from boslexicon.reconcile import edit, resolve

FLAG = "UNCERTAIN"


def _reason_literals(module_file: str) -> set[str]:
    """Collect the reason strings ``_fail``, ``_failed`` and ``or`` defaults pass."""
    tree = ast.parse(Path(module_file).read_text(encoding="utf-8"))
    found: set[str] = set()
    positions = {"_fail": 1, "_failed": 2}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            index = positions.get(node.func.id)
            if index is not None and len(node.args) > index:
                arg = node.args[index]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    found.add(arg.value)
                if isinstance(arg, ast.BoolOp):
                    found.update(
                        v.value
                        for v in arg.values
                        if isinstance(v, ast.Constant) and isinstance(v.value, str)
                    )
            for keyword in node.keywords:
                value = keyword.value
                if (
                    keyword.arg == "reason"
                    and isinstance(value, ast.Constant)
                    and isinstance(value.value, str)
                ):
                    found.add(value.value)
    return found


def test_every_ledger_reason_has_words() -> None:
    reasons = _reason_literals(edit.__file__) | _reason_literals(resolve.__file__)
    # The scan must see the reasons ADR 0002 and ADR 0004 name.
    assert {"anchor", "shared-line", "tag", "italic", "boundary"} <= reasons
    assert {"region", "no-query", "fetch", "flag", "file", "newline"} <= reasons
    missing = reasons - REASON_WORDS.keys()
    assert not missing
    assert all(words.strip() for words in REASON_WORDS.values())
