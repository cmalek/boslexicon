"""
Plan the snippet windows the review screen shows around each flag.

A window is a slice of a raw line around one or more flag offsets. It
starts just after a space and ends on one (or at the line ends), and never
cuts an inline tag such as ``<I>`` or ``</I>``. A ``<`` or ``>`` more than
:data:`MAX_TAG_CHARS` from a bound is literal text, not part of a tag the
bound sits in. Each flag's bound scan is local to that flag (worst case
O(n) in the line length when no space or tag is nearby), and the line is never
rescanned per character.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

#: Default characters of context kept each side of a flag.
DEFAULT_HALF = 120
#: How many characters ``wider`` and ``narrower`` change the half-width by.
HALF_STEP = 40
#: The smallest half-width ``narrower`` will return.
MIN_HALF = 20
#: The longest inline tag a bound is moved out of; a ``<`` or ``>`` further
#: away is a literal character and does not widen the window.
MAX_TAG_CHARS = 80


@dataclass(frozen=True)
class Window:
    """
    A slice of a raw line that covers one or more flags.

    Args:
        start: Index of the first character of the window.
        end: Index one past the last character of the window.
        offsets: The flag offsets the window covers, in ascending order.

    """

    #: Index of the first character of the window.
    start: int
    #: Index one past the last character of the window.
    end: int
    #: The flag offsets the window covers, in ascending order.
    offsets: tuple[int, ...]

    def __post_init__(self) -> None:
        """
        Check the bounds and the offsets.

        Raises:
            ValueError: `start` is negative or after `end`, or the offsets
                are not ascending and inside ``start:end``.

        """
        if not 0 <= self.start <= self.end:
            msg = f"window bounds {self.start}:{self.end} are not ordered"
            raise ValueError(msg)
        inside = all(self.start <= o < self.end for o in self.offsets)
        if not inside or list(self.offsets) != sorted(self.offsets):
            msg = f"window offsets {self.offsets} not ascending in bounds"
            raise ValueError(msg)


class WindowPlanner:
    """
    Plan non-overlapping windows around flags in a raw line.

    Immutable: ``wider`` and ``narrower`` return new planners.

    Args:
        half: Characters of context to keep each side of a flag.

    """

    def __init__(self, half: int = DEFAULT_HALF) -> None:
        """
        Store the half-width.

        Args:
            half: Characters of context to keep each side of a flag.

        """
        #: Characters of context kept each side of a flag.
        self._half = half

    @property
    def half(self) -> int:
        """
        Characters of context kept each side of a flag; read-only.

        Returns:
            The half-width.

        """
        return self._half

    def wider(self) -> WindowPlanner:
        """
        Make a planner with more context each side.

        Returns:
            A new planner whose half-width is 40 larger.

        """
        return WindowPlanner(self.half + HALF_STEP)

    def narrower(self) -> WindowPlanner:
        """
        Make a planner with less context each side, never below 20.

        Returns:
            A new planner whose half-width is 40 smaller, floored at 20.

        """
        return WindowPlanner(max(MIN_HALF, self.half - HALF_STEP))

    def plan(self, raw_line: str, offsets: Sequence[int], flag: str) -> list[Window]:
        """
        Plan the windows for the flags of one line.

        Args:
            raw_line: The line the flags are in.
            offsets: Where each flag starts in ``raw_line``.
            flag: The flag text, which each window must wholly contain.

        Raises:
            ValueError: An offset leaves no room for `flag` in the line.

        Returns:
            The windows in line order, with overlapping windows, and
            windows that meet on one space, merged and carrying all the
            offsets they cover.

        """
        windows: list[Window] = []
        for offset in sorted(set(offsets)):
            if not 0 <= offset <= len(raw_line) - len(flag):
                msg = f"flag offset {offset} is off a line of {len(raw_line)}"
                raise ValueError(msg)
            start = self._start_bound(raw_line, offset - self.half)
            end = self._end_bound(raw_line, offset + len(flag) + self.half)
            if windows and self._touches(raw_line, windows[-1], start):
                last = windows[-1]
                windows[-1] = Window(
                    last.start, max(last.end, end), (*last.offsets, offset)
                )
            else:
                windows.append(Window(start, end, (offset,)))
        return windows

    @staticmethod
    def _touches(raw_line: str, last: Window, start: int) -> bool:
        """
        Tell whether a window starting at `start` merges into `last`.

        Args:
            raw_line: The line being windowed.
            last: The window planned before it.
            start: The new window's start.

        Returns:
            ``True`` when the windows overlap, or meet on one space: `last`
            ends on the space the new window starts just after.

        """
        if start <= last.end:
            return True
        return start == last.end + 1 and raw_line[last.end] == " "

    @staticmethod
    def _start_bound(raw_line: str, wanted: int) -> int:
        """
        Move a start bound outward past a space, then out of any open tag.

        Args:
            raw_line: The line being windowed.
            wanted: The unsnapped start index.

        Returns:
            The snapped start index: just after the space, or the ``<`` of
            a tag within :data:`MAX_TAG_CHARS` that the space sits inside.

        """
        if wanted <= 0:
            return 0
        space = raw_line.rfind(" ", 0, wanted + 1)
        if space == -1:
            return 0
        floor = max(0, space - MAX_TAG_CHARS)
        lt = raw_line.rfind("<", floor, space)
        if lt != -1 and lt > raw_line.rfind(">", floor, space):
            return lt
        return space + 1

    @staticmethod
    def _end_bound(raw_line: str, wanted: int) -> int:
        """
        Move an end bound outward to a space, then out of any open tag
        within :data:`MAX_TAG_CHARS`.

        Args:
            raw_line: The line being windowed.
            wanted: The unsnapped end index.

        Returns:
            The snapped end index.

        """
        length = len(raw_line)
        if wanted >= length:
            return length
        end = raw_line.find(" ", wanted)
        end = length if end == -1 else end
        ceiling = end + MAX_TAG_CHARS
        gt = raw_line.find(">", end, ceiling)
        if gt != -1:
            lt = raw_line.find("<", end, ceiling)
            if lt == -1 or gt < lt:
                return gt + 1
        return end
