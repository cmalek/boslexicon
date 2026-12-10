"""Tests for the snippet window planner."""

from __future__ import annotations

import time

from boslexicon.services.review_window import Window, WindowPlanner

_WORDS = "lorem ipsum dolor sit amet consectetur adipiscing elit sed do "


def _line(length: int) -> str:
    """Build a plain space-separated line of at least ``length`` chars."""
    return (_WORDS * (length // len(_WORDS) + 1))[:length]


def test_single_flag_window_is_120_each_side_snapped_to_words() -> None:
    raw = _line(1000)
    offset = 500
    flag = "UNCERTAIN"
    raw = raw[:offset] + flag + raw[offset + len(flag) :]
    (window,) = WindowPlanner().plan(raw, [offset], flag)
    assert window.start == 0 or raw[window.start] == " "
    assert window.end == len(raw) or raw[window.end] == " "
    assert window.start <= offset - 120
    assert window.end >= offset + len(flag) + 120
    assert window.start > offset - 120 - 20
    assert window.end < offset + len(flag) + 120 + 20
    assert window.offsets == (offset,)


def test_close_flags_merge() -> None:
    flag = "UNCERTAIN"
    raw = _line(2000)
    close = [400, 431]
    for off in close:
        raw = raw[:off] + flag + raw[off + len(flag) :]
    windows = WindowPlanner().plan(raw, close, flag)
    assert len(windows) == 1
    assert windows[0].offsets == (400, 431)

    far = [400, 400 + 1193]
    raw = _line(3000)
    for off in far:
        raw = raw[:off] + flag + raw[off + len(flag) :]
    windows = WindowPlanner().plan(raw, far, flag)
    assert len(windows) == 2
    assert [w.offsets for w in windows] == [(400,), (400 + 1193,)]
    assert windows[0].end < windows[1].start


def test_window_never_cuts_a_tag() -> None:
    flag = "UNCERTAIN"
    lines = [
        "a <I>UNCERTAIN</I> b",
        "x " * 20 + "<I>ea sibi</I> UNCERTAIN x",
        "<I class=a>"
        + "ab " * 30
        + "</I> UNCERTAIN "
        + "<I x=y>"
        + "cd " * 30
        + "</I>",
    ]
    for raw in lines:
        offset = raw.index(flag)
        for half in (20, 33, 60, 120):
            for window in WindowPlanner(half).plan(raw, [offset], flag):
                text = raw[window.start : window.end]
                assert text.count("<") == text.count(">"), (raw, half, text)
                assert window.start <= offset
                assert window.end >= offset + len(flag)


_TAG = "<FONT color=red size=2>"
#: Offset of the first (attribute-separating) space inside ``_TAG``.
_TAG_SPACE = _TAG.index(" ")


def _inside_tag(raw: str, pos: int) -> bool:
    """Say whether ``pos`` falls between a ``<`` and its closing ``>``."""
    return raw.rfind("<", 0, pos) > raw.rfind(">", 0, pos)


def _tag_before_flag(half: int, flag: str) -> tuple[str, int]:
    """Build a line whose start bound snaps onto a space inside ``_TAG``."""
    prefix = "w " * 60
    offset = len(prefix) + _TAG_SPACE + half + 2
    filler = "z" * (offset - len(prefix) - len(_TAG))
    return prefix + _TAG + filler + flag + " tail", offset


def _tag_after_flag(half: int, flag: str) -> tuple[str, int]:
    """Build a line whose end bound snaps onto a space inside ``_TAG``."""
    prefix = "w " * 60
    offset = len(prefix)
    filler = "z" * (half - 2)
    return prefix + flag + filler + _TAG + "x</FONT> tail", offset


def test_window_bounds_never_land_inside_a_tag() -> None:
    flag = "UNCERTAIN"
    for half in (20, 40, 120):
        for build in (_tag_before_flag, _tag_after_flag):
            raw, offset = build(half, flag)
            assert raw[offset : offset + len(flag)] == flag
            for window in WindowPlanner(half).plan(raw, [offset], flag):
                where = (build.__name__, half, window)
                assert not _inside_tag(raw, window.start), where
                assert not _inside_tag(raw, window.end), where
                text = raw[window.start : window.end]
                assert text.count("<") == text.count(">"), where
                assert window.start <= offset
                assert window.end >= offset + len(flag)


def test_window_stops_at_line_start_and_end() -> None:
    flag = "UNCERTAIN"
    raw = f"{flag} short line {flag}"
    windows = WindowPlanner().plan(raw, [0, len(raw) - len(flag)], flag)
    assert windows == [Window(0, len(raw), (0, len(raw) - len(flag)))]


def test_wider_and_narrower() -> None:
    planner = WindowPlanner()
    assert planner.half == 120
    assert planner.wider().half == 160
    assert planner.wider().narrower().half == planner.half
    assert planner.half == 120  # immutable
    floor = WindowPlanner(30).narrower()
    assert floor.half == 20
    assert floor.narrower().half == 20


def test_longest_line_is_fast() -> None:
    flag = "UNCERTAIN"
    raw = _line(29_421)
    offsets = [100, 14_000, 29_000]
    for off in offsets:
        raw = raw[:off] + flag + raw[off + len(flag) :]
    start = time.perf_counter()
    windows = WindowPlanner().plan(raw, offsets, flag)
    assert time.perf_counter() - start < 1.0
    assert len(windows) == 3


def test_longest_line_without_spaces_is_fast() -> None:
    flag = "UNCERTAIN"
    raw = "x" * 29_421
    offsets = [100, 14_000, 29_000]
    start = time.perf_counter()
    windows = WindowPlanner().plan(raw, offsets, flag)
    assert time.perf_counter() - start < 1.0
    # No spaces: every bound snaps to a line end, so the windows merge.
    assert windows == [Window(0, len(raw), tuple(offsets))]
