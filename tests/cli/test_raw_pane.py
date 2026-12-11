"""
Tests for :mod:`boslexicon.cli.review_app.raw_pane`.

All lines are synthetic; no test touches the network or the data files.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from rich.style import Style

from boslexicon.cli.review_app.raw_pane import folded_count, render_raw

if TYPE_CHECKING:
    from rich.text import Span, Text

FLAG = "UNCERTAIN"


def _as_style(span: Span) -> Style:
    return span.style if isinstance(span.style, Style) else Style.parse(span.style)


def _spans_for(text: Text, start: int, end: int) -> list[Style]:
    """
    Return the styles of spans that cover the whole range ``start:end``.

    Args:
        text: The rendered text.
        start: The first character offset.
        end: One past the last character offset.

    Returns:
        The covering spans' styles.

    """
    return [_as_style(s) for s in text.spans if s.start <= start and s.end >= end]


def _line(prefix: int, suffix: int, *, key: str = "key") -> tuple[str, int]:
    """
    Build ``head@<prefix filler>UNCERTAIN<suffix filler>@key``.

    Args:
        prefix: Filler characters before the flag.
        suffix: Filler characters after the flag.

    Keyword Args:
        key: The record key after the last ``@``.

    Returns:
        The line and the flag's offset in it.

    """
    head = "head@"
    line = head + "a" * prefix + FLAG + "b" * suffix + "@" + key
    return line, len(head) + prefix


def test_flag_is_inverse_and_tags_are_colored() -> None:
    raw = "k@<B>word</B> and <I>gloss</I> then UNCERTAIN end@k"
    offset = raw.index(FLAG)
    text = render_raw(raw, FLAG, [offset])
    assert text.plain == raw
    b_start = raw.index("<B>")
    i_start = raw.index("<I>")
    b_styles = _spans_for(text, b_start, b_start + 3)
    i_styles = _spans_for(text, i_start, i_start + 3)
    assert b_styles
    assert i_styles
    assert b_styles != i_styles
    flag_styles = _spans_for(text, offset, offset + len(FLAG))
    assert any(s.reverse for s in flag_styles)
    assert not any(s.reverse for s in b_styles)


def test_far_text_is_folded_with_a_count() -> None:
    # 140 shown at the start, 610 folded, 200 shown before the flag.
    raw, offset = _line(prefix=950 - len("head@"), suffix=50)
    assert offset == 950
    text = render_raw(raw, FLAG, [offset])
    assert "610 chars folded" in text.plain
    assert folded_count(raw, [offset], FLAG) == 610
    expanded = render_raw(raw, FLAG, [offset], expanded=True)
    assert expanded.plain == raw
    assert "folded" not in expanded.plain


def test_record_key_is_dimmed() -> None:
    raw = "k@<B>w</B> UNCERTAIN more@recordkey"
    text = render_raw(raw, FLAG, [raw.index(FLAG)])
    start = raw.rindex("@") + 1
    styles = _spans_for(text, start, len(raw))
    assert any(s.dim for s in styles)
    body = _spans_for(text, 2, 5)
    assert not any(s.dim for s in body)


def test_longest_line_renders_fast() -> None:
    raw, _ = _line(prefix=14000, suffix=15000)
    raw = raw.replace("a" * 100, "<I>" + "a" * 94 + "</I>", 20)
    assert len(raw) > 29000
    offset = raw.index(FLAG)
    start = time.perf_counter()
    render_raw(raw, FLAG, [offset])
    render_raw(raw, FLAG, [offset], expanded=True)
    assert time.perf_counter() - start < 1.0


def test_no_offsets_shows_the_head_and_folds_the_rest() -> None:
    raw, _ = _line(prefix=500, suffix=100)
    text = render_raw(raw, FLAG, [])
    assert text.plain.startswith(raw[:140])
    assert f"{len(raw) - 140 - len('@key')} chars folded" in text.plain
    assert folded_count(raw, [], FLAG) == len(raw) - 140 - len("@key")
    assert not any(_as_style(s).reverse for s in text.spans)


def test_flag_in_the_head_folds_only_after_its_zone() -> None:
    raw, offset = _line(prefix=20, suffix=900)
    key = len("@key")
    assert folded_count(raw, [offset], FLAG) == (
        len(raw) - (offset + len(FLAG) + 200) - key
    )
    text = render_raw(raw, FLAG, [offset])
    assert text.plain.startswith(raw[: offset + len(FLAG) + 200])
    assert text.plain.count("chars folded") == 1


def test_the_trailing_record_key_stays_visible_on_a_long_line() -> None:
    raw, offset = _line(prefix=20, suffix=2000, key="aefdyne")
    text = render_raw(raw, FLAG, [offset])
    assert text.plain.endswith("⟫@aefdyne")
    start = len(text.plain) - len("aefdyne")
    assert any(s.dim for s in _spans_for(text, start, len(text.plain)))


def test_a_line_with_one_at_sign_has_no_record_key_zone() -> None:
    raw = "head@" + "a" * 2000 + FLAG
    offset = raw.index(FLAG)
    assert folded_count(raw, [offset], FLAG) == offset - 200 - 140


def test_overlapping_zones_form_one_visible_stretch() -> None:
    raw = "h@" + "a" * 600 + FLAG + "b" * 150 + FLAG + "c" * 600 + "@k"
    first = raw.index(FLAG)
    second = raw.rindex(FLAG)
    text = render_raw(raw, FLAG, [first, second])
    assert text.plain.count("chars folded") == 2
    assert raw[first - 200 : second + len(FLAG) + 200] in text.plain
    reverse_spans = [s for s in text.spans if _as_style(s).reverse]
    assert len(reverse_spans) == 2


def test_separate_zones_get_their_own_counts() -> None:
    raw = "h@" + "a" * 700 + FLAG + "b" * 900 + FLAG + "c" * 700 + "@k"
    offsets = [raw.index(FLAG), raw.rindex(FLAG)]
    total = folded_count(raw, offsets, FLAG)
    text = render_raw(raw, FLAG, offsets)
    assert text.plain.count("chars folded") == 3
    assert total == (502 - 140) + (1411 - 911) + (len(raw) - len("@k") - 1820)
    # Every marker count appears and the counts add up to the total.
    markers = [
        int(part.split("⟪")[1].split(" chars")[0])
        for part in text.plain.split("⟫")[:-1]
    ]
    assert sum(markers) == total


def test_flag_at_the_very_end() -> None:
    raw = "h@" + "a" * 600 + FLAG
    text = render_raw(raw, FLAG, [raw.index(FLAG)])
    assert text.plain.endswith(raw[-(200 + len(FLAG)) :])
    assert folded_count(raw, [raw.index(FLAG)], FLAG) == 402 - 140
    reversed_at_end = _spans_for(text, len(text.plain) - len(FLAG), len(text.plain))
    assert any(s.reverse for s in reversed_at_end)


def test_line_without_at_has_no_dim_text() -> None:
    raw = "plain " + FLAG + " words"
    text = render_raw(raw, FLAG, [raw.index(FLAG)])
    assert text.plain == raw
    assert not any(_as_style(s).dim for s in text.spans)


def test_short_line_is_never_folded() -> None:
    raw = "k@<I>short</I>@k"
    text = render_raw(raw, FLAG, [])
    assert text.plain == raw
    assert folded_count(raw, [], FLAG) == 0


def test_expanded_plain_equals_the_raw_line() -> None:
    raw, _ = _line(prefix=900, suffix=900)
    raw = raw.replace("a" * 50, "<I>" + "a" * 44 + "</I>", 5)
    text = render_raw(raw, FLAG, [raw.index(FLAG)], expanded=True)
    assert text.plain == raw


def test_a_tag_straddling_a_fold_boundary_stays_whole() -> None:
    # The head ends mid-tag: the tag is kept in full, never split.
    raw = "h@" + "a" * 130 + "<FONT size=2>" + "b" * 900 + FLAG + "@k"
    tag_start = raw.index("<FONT")
    tag_end = tag_start + len("<FONT size=2>")
    assert tag_start < 140 < tag_end
    text = render_raw(raw, FLAG, [raw.index(FLAG)])
    assert "<FONT size=2>" in text.plain
    assert folded_count(raw, [raw.index(FLAG)], FLAG) == (
        raw.index(FLAG) - 200 - tag_end
    )
    for span in text.spans:
        assert 0 <= span.start < span.end <= len(text.plain)


def test_a_tag_straddling_the_far_boundary_stays_whole() -> None:
    gap = 200
    raw = "h@" + "a" * 700 + "<I>" + "b" * 197 + "x" + FLAG + "@k"
    flag_at = raw.index(FLAG)
    tag_start = raw.index("<I>")
    # Zone starts at flag_at - 200 which falls inside "<I>".
    assert tag_start < flag_at - gap < tag_start + 3
    text = render_raw(raw, FLAG, [flag_at])
    assert "<I>" in text.plain
    assert folded_count(raw, [flag_at], FLAG) == tag_start - 140
    assert "⟪" in text.plain


def test_the_flag_is_reversed_after_a_fold() -> None:
    raw, offset = _line(prefix=950 - len("head@"), suffix=50)
    text = render_raw(raw, FLAG, [offset])
    at = text.plain.index(FLAG)
    assert "chars folded" in text.plain[:at]
    assert any(s.reverse for s in _spans_for(text, at, at + len(FLAG)))


def test_a_tag_wholly_inside_a_fold_is_folded() -> None:
    raw = "h@" + "a" * 300 + "<B>mid</B>" + "a" * 500 + FLAG + "@k"
    text = render_raw(raw, FLAG, [raw.index(FLAG)])
    assert "<B>" not in text.plain
    # The fold runs from the head to the flag's zone, the tag inside it.
    assert folded_count(raw, [raw.index(FLAG)], FLAG) == raw.index(FLAG) - 200 - 140


def test_nested_tags_of_one_name_style_the_whole_outer_span() -> None:
    raw = f"k@<I>outer <I>inner</I> tail</I> {FLAG}"
    text = render_raw(raw, FLAG, [raw.index(FLAG)])
    for word in ("outer", "inner", "tail"):
        at = raw.index(word)
        assert any(s.italic for s in _spans_for(text, at, at + len(word))), word
