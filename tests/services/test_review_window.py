"""Tests for the snippet window planner."""

from __future__ import annotations

import time

import pytest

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
    assert window.start == 0 or raw[window.start - 1] == " "
    assert window.end == len(raw) or raw[window.end] == " "
    assert window.start <= offset - 120 + 1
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


def test_a_window_bound_on_a_space_starts_after_it() -> None:
    flag = "UNCERTAIN"
    raw = _line(1000)
    raw = raw[:500] + flag + raw[509:]
    (window,) = WindowPlanner().plan(raw, [500], flag)
    assert raw[window.start] != " "
    assert raw[window.start - 1] == " "


def test_a_stray_less_than_sign_does_not_widen_the_window() -> None:
    flag = "UNCERTAIN"
    raw = "a < b " + _line(2000)
    raw = raw[:1500] + flag + raw[1509:]
    (window,) = WindowPlanner().plan(raw, [1500], flag)
    assert window.start > 1500 - 120 - 20


def test_a_stray_greater_than_sign_does_not_widen_the_window() -> None:
    flag = "UNCERTAIN"
    raw = _line(2000) + " a > b"
    raw = raw[:300] + flag + raw[309:]
    (window,) = WindowPlanner().plan(raw, [300], flag)
    assert window.end < 300 + len(flag) + 120 + 20


@pytest.mark.parametrize(
    ("start", "end", "offsets"),
    [(-1, 5, ()), (6, 5, ()), (0, 10, (10,)), (0, 10, (5, 3)), (2, 10, (1,))],
)
def test_a_window_rejects_bad_bounds_and_offsets(start, end, offsets) -> None:
    with pytest.raises(ValueError, match="window"):
        Window(start, end, offsets)


@pytest.mark.parametrize("offset", [-1, 995])
def test_plan_rejects_an_offset_off_the_line(offset) -> None:
    with pytest.raises(ValueError, match="offset"):
        WindowPlanner().plan(_line(1000), [offset], "UNCERTAIN")


def test_the_half_width_cannot_be_reassigned() -> None:
    planner = WindowPlanner()
    with pytest.raises(AttributeError):
        planner.half = 10  # type: ignore[misc]


def _spaced(length: int, spaces: list[int], flags: list[int]) -> str:
    """A line of ``a`` with spaces and flags at the given offsets."""
    chars = ["a"] * length
    for at in spaces:
        chars[at] = " "
    raw = "".join(chars)
    for at in flags:
        raw = raw[:at] + "UNCERTAIN" + raw[at + len("UNCERTAIN") :]
    return raw


def test_windows_meeting_on_one_space_merge() -> None:
    raw = _spaced(119, [59], [30, 80])
    windows = WindowPlanner(20).plan(raw, [30, 80], "UNCERTAIN")
    assert windows == [Window(0, 119, (30, 80))]


def test_the_real_shape_of_two_flags_meeting_on_a_space_is_one_step() -> None:
    raw = _spaced(1389, [865, 1124], [989, 1244])
    windows = WindowPlanner().plan(raw, [989, 1244], "UNCERTAIN")
    assert windows == [Window(866, 1389, (989, 1244))]


def test_windows_with_a_gap_between_them_stay_apart() -> None:
    raw = _spaced(140, [59, 70], [30, 100])
    windows = WindowPlanner(20).plan(raw, [30, 100], "UNCERTAIN")
    assert [w.offsets for w in windows] == [(30,), (100,)]
