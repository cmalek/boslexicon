"""
Plan the snippet windows the review screen shows around each flag.

A window is a slice of a raw line around one or more flag offsets. Its
bounds sit on spaces (or the line ends) and never cut an inline tag such as
``<I>`` or ``</I>``. Each flag's bound scan is local to that flag (worst case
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
        self.half = half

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

        Returns:
            The windows in line order, with overlapping or touching windows
            merged and carrying all the offsets they cover.

        """
        windows: list[Window] = []
        for offset in sorted(set(offsets)):
            start = self._start_bound(raw_line, offset - self.half)
            end = self._end_bound(raw_line, offset + len(flag) + self.half)
            if windows and start <= windows[-1].end:
                last = windows[-1]
                windows[-1] = Window(
                    last.start, max(last.end, end), (*last.offsets, offset)
                )
            else:
                windows.append(Window(start, end, (offset,)))
        return windows

    @staticmethod
    def _start_bound(raw_line: str, wanted: int) -> int:
        """
        Move a start bound outward to a space, then out of any open tag.

        Args:
            raw_line: The line being windowed.
            wanted: The unsnapped start index.

        Returns:
            The snapped start index.

        """
        if wanted <= 0:
            return 0
        start = max(raw_line.rfind(" ", 0, wanted + 1), 0)
        lt = raw_line.rfind("<", 0, start)
        if lt > raw_line.rfind(">", 0, start):
            return lt
        return start

    @staticmethod
    def _end_bound(raw_line: str, wanted: int) -> int:
        """
        Move an end bound outward to a space, then out of any open tag.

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
        gt = raw_line.find(">", end)
        if gt != -1:
            lt = raw_line.find("<", end)
            if lt == -1 or gt < lt:
                return gt + 1
        return end
