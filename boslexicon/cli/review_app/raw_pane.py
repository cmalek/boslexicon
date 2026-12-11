"""
Render one raw ``oe_bt.txt`` line for the review screen's right-hand pane.

The renderer is pure layout: it turns a line into a :class:`rich.text.Text`
with its inline tags colored, the flag occurrences in reverse video, the
trailing record key dimmed and the stretches far from any flag folded into
a ``⟪N chars folded⟫`` marker. The app wraps the result in a ``Static``.

Fold rules
----------

* The first :data:`HEAD_CHARS` characters are always shown.
* Everything within ``fold_distance`` characters of a flag occurrence (the
  occurrence spans ``len(flag)`` characters) is shown.
* Every remaining stretch is replaced by one marker carrying its own count;
  :func:`folded_count` is the sum of those counts.
* The trailing record key (the text after a last ``@`` that is not the
  first, at most :data:`RECORD_KEY_CHARS` long) is always shown, so a long
  line with an early flag still ends with its key.
* With no offsets only the head (and the record key) is shown and the rest
  of the line is folded.
* A tag (``<I>``, ``</B>``, ``<FONT size=2>``) that would be cut by a fold
  boundary is kept whole: the fold shrinks so the tag stays fully visible. A
  tag lying wholly inside a folded stretch is folded with it. No style span
  is ever left half-applied.

Offsets index into the raw line passed in.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from typing import TYPE_CHECKING

from rich.text import Text

if TYPE_CHECKING:
    from collections.abc import Sequence

#: Characters always shown at the start of a folded line.
HEAD_CHARS = 140

#: The longest trailing ``@key`` kept visible on a folded line.
RECORD_KEY_CHARS = 64

#: Default distance (in characters) around a flag that is never folded.
DEFAULT_FOLD_DISTANCE = 200

#: Style of the tag tokens ``<B>`` and ``</B>``.
BOLD_TAG_STYLE = "bold yellow"

#: Style of the tag tokens ``<I>`` and ``</I>``.
ITALIC_TAG_STYLE = "cyan"

#: Style of any other tag token (``<FONT ...>``, ``<TD>``, and so on).
OTHER_TAG_STYLE = "green"

#: Style of the text enclosed by ``<B>...</B>``.
BOLD_TEXT_STYLE = "bold"

#: Style of the text enclosed by ``<I>...</I>``.
ITALIC_TEXT_STYLE = "italic"

#: Style of each flag occurrence.
FLAG_STYLE = "bold reverse"

#: Style of the record key after the last ``@``.
RECORD_KEY_STYLE = "dim"

#: Style of a fold marker.
FOLD_STYLE = "dim italic magenta"

#: A single inline tag, opening or closing, with optional attributes.
_TAG = re.compile(r"</?([A-Za-z][A-Za-z0-9]*)[^<>]*>")

#: Style of a tag token, keyed by its upper-cased name.
_TAG_STYLES = {"B": BOLD_TAG_STYLE, "I": ITALIC_TAG_STYLE}

#: Style of the text between a tag pair, keyed by the upper-cased name.
_TEXT_STYLES = {"B": BOLD_TEXT_STYLE, "I": ITALIC_TEXT_STYLE}


class _TagIndex:
    """
    Locate the inline tags of a line.

    Args:
        raw_line: The raw line to scan.

    """

    def __init__(self, raw_line: str) -> None:
        """
        Scan ``raw_line`` for tags.

        Args:
            raw_line: The raw line to scan.

        """
        #: ``(start, end, upper-cased name, is_closing)`` of each tag.
        self.tags: list[tuple[int, int, str, bool]] = [
            (m.start(), m.end(), m.group(1).upper(), m.group(0)[1] == "/")
            for m in _TAG.finditer(raw_line)
        ]
        #: Start offsets of :attr:`tags`, for bisection.
        self._starts = [tag[0] for tag in self.tags]

    def straddling(self, position: int) -> tuple[int, int] | None:
        """
        Find the tag that ``position`` falls strictly inside of.

        Args:
            position: A character offset (a cut point between characters).

        Returns:
            The ``(start, end)`` of the tag, or ``None`` when ``position``
            is not inside any tag.

        """
        idx = bisect_right(self._starts, position) - 1
        if idx >= 0:
            start, end = self.tags[idx][:2]
            if start < position < end:
                return start, end
        return None


class _FoldPlanner:
    """
    Decide which stretches of a line are folded.

    Args:
        length: Length of the raw line.
        offsets: Flag occurrence offsets.
        flag: The flag text; its length is the occurrence width.
        fold_distance: Characters around a flag that stay visible.
        tags: The line's tags, used to keep tags whole.

    """

    def __init__(
        self,
        length: int,
        offsets: Sequence[int],
        flag: str,
        fold_distance: int,
        tags: _TagIndex,
    ) -> None:
        """
        Remember the line's geometry.

        Args:
            length: Length of the raw line.
            offsets: Flag occurrence offsets.
            flag: The flag text; its length is the occurrence width.
            fold_distance: Characters around a flag that stay visible.
            tags: The line's tags, used to keep tags whole.

        """
        #: Length of the raw line.
        self.length = length
        #: Flag occurrence offsets.
        self.offsets = offsets
        #: Width of one flag occurrence.
        self.width = len(flag)
        #: Characters around a flag that stay visible.
        self.fold_distance = fold_distance
        #: The line's tag index.
        self.tags = tags
        #: Where the trailing ``@key`` starts, or ``None`` when not shown.
        self.key_at: int | None = None

    def visible_zones(self) -> list[tuple[int, int]]:
        """
        Merge the head and every flag zone into disjoint visible stretches.

        Returns:
            Sorted, non-overlapping ``(start, end)`` ranges.

        """
        zones = [(0, min(HEAD_CHARS, self.length))]
        if self.key_at is not None:
            zones.append((self.key_at, self.length))
        for offset in self.offsets:
            start = max(0, offset - self.fold_distance)
            end = min(self.length, offset + self.width + self.fold_distance)
            if start < end:
                zones.append((start, end))
        zones.sort()
        merged = [zones[0]]
        for start, end in zones[1:]:
            if start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))
        return merged

    def folds(self) -> list[tuple[int, int]]:
        """
        Compute the folded ranges, snapped so no tag is cut.

        Returns:
            Sorted, non-overlapping, non-empty ``(start, end)`` ranges.

        """
        gaps: list[tuple[int, int]] = []
        cursor = 0
        for start, end in self.visible_zones():
            if start > cursor:
                gaps.append((cursor, start))
            cursor = end
        if cursor < self.length:
            gaps.append((cursor, self.length))
        folds = []
        for gap_start, gap_end in gaps:
            before = self.tags.straddling(gap_start)
            after = self.tags.straddling(gap_end)
            start = before[1] if before else gap_start
            end = after[0] if after else gap_end
            if start < end:
                folds.append((start, end))
        return folds


def _planner(
    raw_line: str,
    offsets: Sequence[int],
    flag: str,
    fold_distance: int,
    tags: _TagIndex,
) -> _FoldPlanner:
    """
    Build the fold planner for a line, with its trailing record key kept.

    Args:
        raw_line: The raw line.
        offsets: Flag occurrence offsets.
        flag: The flag text.
        fold_distance: Characters around a flag that stay visible.
        tags: The line's tag index.

    Returns:
        The planner.

    """
    planner = _FoldPlanner(len(raw_line), offsets, flag, fold_distance, tags)
    key_at = raw_line.rfind("@")
    if key_at > raw_line.find("@") and len(raw_line) - key_at <= RECORD_KEY_CHARS:
        planner.key_at = key_at
    return planner


def _styled(raw_line: str, flag: str, offsets: Sequence[int], tags: _TagIndex) -> Text:
    """
    Build the full, unfolded text with every style applied.

    Args:
        raw_line: The raw line.
        flag: The flag text.
        offsets: Flag occurrence offsets.
        tags: The line's tag index.

    Returns:
        The styled text; its plain text is ``raw_line``.

    """
    text = Text(raw_line, no_wrap=False)
    # One stack per tag name, so ``<I>a <I>b</I> c</I>`` styles all of it.
    open_at: dict[str, list[int]] = {}
    for start, end, name, closing in tags.tags:
        text.stylize(_TAG_STYLES.get(name, OTHER_TAG_STYLE), start, end)
        if not closing:
            open_at.setdefault(name, []).append(end)
        elif open_at.get(name):
            begin = open_at[name].pop()
            if name in _TEXT_STYLES and begin < start:
                text.stylize(_TEXT_STYLES[name], begin, start)
    for offset in offsets:
        if 0 <= offset < len(raw_line):
            text.stylize(FLAG_STYLE, offset, min(len(raw_line), offset + len(flag)))
    key_at = raw_line.rfind("@")
    if key_at >= 0 and key_at + 1 < len(raw_line):
        text.stylize(RECORD_KEY_STYLE, key_at + 1, len(raw_line))
    return text


def render_raw(
    raw_line: str,
    flag: str,
    offsets: Sequence[int],
    *,
    expanded: bool = False,
    fold_distance: int = DEFAULT_FOLD_DISTANCE,
) -> Text:
    """
    Render a raw line with tags colored, flags reversed and far text folded.

    Args:
        raw_line: The raw ``oe_bt.txt`` line.
        flag: The flag text whose occurrences are highlighted.
        offsets: Offsets of the flag occurrences in ``raw_line``.

    Keyword Args:
        expanded: Show the whole line unfolded.
        fold_distance: Characters around a flag that are never folded.

    Returns:
        The styled text. When ``expanded`` its plain text is ``raw_line``.

    """
    tags = _TagIndex(raw_line)
    text = _styled(raw_line, flag, offsets, tags)
    if expanded:
        return text
    folds = _planner(raw_line, offsets, flag, fold_distance, tags).folds()
    if not folds:
        return text
    cuts = [point for fold in folds for point in fold]
    pieces = text.divide(cuts)
    result = Text(no_wrap=False)
    for index, piece in enumerate(pieces):
        if index % 2 == 0:
            result.append_text(piece)
        else:
            start, end = folds[index // 2]
            result.append(f"⟪{end - start} chars folded⟫", style=FOLD_STYLE)
    return result


def folded_count(
    raw_line: str,
    offsets: Sequence[int],
    flag: str,
    fold_distance: int = DEFAULT_FOLD_DISTANCE,
) -> int:
    """
    Count the characters :func:`render_raw` folds away.

    Args:
        raw_line: The raw ``oe_bt.txt`` line.
        offsets: Offsets of the flag occurrences in ``raw_line``.
        flag: The flag text.
        fold_distance: Characters around a flag that are never folded.

    Returns:
        The sum of the counts shown in every fold marker.

    """
    planner = _planner(raw_line, offsets, flag, fold_distance, _TagIndex(raw_line))
    return sum(end - start for start, end in planner.folds())
