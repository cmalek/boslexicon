"""
Replace one flag's gap, or one whole raw line, in ``oe_bt.txt`` text.

This module does no HTTP, imports no ledger, lock, or query chooser, and
never reads or writes ``data/oe_bt.txt``. It is a pure function over the
strings it is given. See
``doc/source/adr/0002-resolve-flags-by-a-main-run-and-a-manual-fix-ledger.rst``
section 2 for the decision this implements.

``replace_gap`` finds the one flag occurrence it is allowed to edit,
locates its left and right anchor words in `text`, and, only when every
region in `regions` agrees on the text between those same two words,
replaces the raw slice between the anchors with that agreed text.

``replace_line`` replaces one whole raw line with a submitted
replacement, refusing a replacement that still carries the flag.

``splice_line`` replaces one window of one whole raw line with a
submitted snippet, under the same refusals plus a refusal of any line
break in the snippet.

All three functions return an :class:`Edit`. On failure, `Edit.text` is the
input `text`, unchanged. On success, `Edit.old_line` is the raw line that
was replaced, for the caller to use when it drops ledger rows.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import NamedTuple, Sequence

#: Every character ``str.splitlines`` treats as a line break. A snippet
#: holding one would split a saved line, so :func:`splice_line` refuses it.
LINE_BREAK_CHARS = frozenset("\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029")

#: Matches one HTML-like tag, open or close, for stripping.
_TAG_RE = re.compile(r"<[^>]*>")


@dataclass(frozen=True)
class Edit:
    """
    The result of :func:`replace_gap`, :func:`replace_line`, or
    :func:`splice_line`.

    Attributes:
        ok: Whether the edit was made.
        text: The new file text on success; the input `text`, byte for
            byte, on failure.
        reason: Why the edit was refused, or ``None`` on success.
        old_line: The raw line that was replaced, or ``None`` on
            failure.

    """

    ok: bool
    text: str
    reason: str | None
    old_line: str | None


class _Word(NamedTuple):
    """One letter-run found while scanning raw text."""

    text: str
    start: int
    end: int


def _fail(text: str, reason: str) -> Edit:
    return Edit(ok=False, text=text, reason=reason, old_line=None)


def _strip_tags(text: str) -> str:
    """Remove every ``<...>`` tag from `text`, leaving only its content."""
    return _TAG_RE.sub("", text)


def _words(text: str) -> list[_Word]:
    """
    Every letter-run in `text`.

    A word is a maximal run of characters for which ``str.isalpha()`` is
    true; this covers ASCII letters, ``æ``, ``þ``, ``ð``, ``ȝ``, and
    macron vowels, in either case. A hyphen is not a letter, so it is a
    boundary, not part of a word. Text inside ``<`` and ``>`` is skipped
    entirely; it never contributes a word. The flag's own characters are
    ordinary letters here: a flag with no separating punctuation from a
    neighboring word (as in ``UNCERTAINdeorc``) forms one letter-run that
    spans the flag, not two separate words. Such a run overlaps the flag
    and is excluded from both anchor searches by position alone.
    """
    words: list[_Word] = []
    buf: list[str] = []
    buf_start: int | None = None
    length = len(text)
    i = 0

    def flush(end: int) -> None:
        nonlocal buf, buf_start
        if buf:
            words.append(_Word("".join(buf), buf_start, end))  # type: ignore[arg-type]
            buf = []
            buf_start = None

    while i < length:
        ch = text[i]
        if ch == "<":
            flush(i)
            close = text.find(">", i + 1)
            i = close + 1 if close != -1 else length
            continue
        if ch.isalpha():
            if buf_start is None:
                buf_start = i
            buf.append(ch)
            i += 1
            continue
        flush(i)
        i += 1
    flush(length)
    return words


def _is_italic(text: str, pos: int) -> bool:
    """Whether `pos` sits inside ``<I>...</I>``, tracked from the start."""
    italic = False
    for match in _TAG_RE.finditer(text, 0, pos):
        name = match.group(0)[1:-1].strip().lower()
        if name == "i":
            italic = True
        elif name == "/i":
            italic = False
    return italic


def _preserves_shape(before: str, after: str) -> bool:
    """Whether `after` has the same newline count and trailing newline."""
    return (
        before.count("\n") == after.count("\n")
        and before.endswith("\n") == after.endswith("\n")
    )


def _region_slice(stripped: str, left_word: str, right_word: str) -> str | None:
    """
    The exact text between one occurrence of `left_word` and one
    occurrence of `right_word` in `stripped`, or ``None`` when either
    word is missing or repeated, or the left occurrence does not end
    before the right occurrence starts.

    `stripped` is tag-stripped text, so no occurrence here is inside a
    tag. An anchor word is matched the same way the file finds words: a
    maximal run of letters (`_words`, built on `str.isalpha()`). A word
    occurs once only when exactly one of those letter-runs equals the
    anchor string; a letter inside a longer word, as `is` inside
    `mistlice`, is not an occurrence of `is`, so a substring search is
    never used here.
    """
    words = _words(stripped)
    left_matches = [w for w in words if w.text == left_word]
    right_matches = [w for w in words if w.text == right_word]
    if len(left_matches) != 1 or len(right_matches) != 1:
        return None
    left = left_matches[0]
    right = right_matches[0]
    if left.end > right.start:
        return None
    return stripped[left.end : right.start]


def replace_gap(text: str, flag: str, regions: Sequence[str]) -> Edit:
    """
    Replace the gap around the one editable occurrence of `flag` in
    `text`, when every region in `regions` agrees on the text that
    belongs there.

    Args:
        text: The raw text holding the one flag occurrence to resolve.
        flag: The flag string, e.g. ``UNCERTAIN``.
        regions: Every tag-bearing region from every fetched entry page
            for this instance: the Entry preview, the examples body, and
            the search snippet, three per page, one page or more.

    Returns:
        An :class:`Edit`. On success, `old_line` is the raw line that
        held `flag` before the edit.

    """
    occurrences = text.count(flag)
    if occurrences > 1:
        return _fail(text, "shared-line")
    if occurrences == 0:
        return _fail(text, "anchor")

    flag_at = text.index(flag)
    flag_end = flag_at + len(flag)

    if _is_italic(text, flag_at):
        return _fail(text, "italic")
    if flag_end < len(text) and text[flag_end] == "@":
        return _fail(text, "boundary")

    words = _words(text)
    left_candidates = [w for w in words if w.end <= flag_at]
    right_candidates = [w for w in words if w.start >= flag_end]
    if not left_candidates or not right_candidates:
        return _fail(text, "anchor")
    left = max(left_candidates, key=lambda w: w.end)
    right = min(right_candidates, key=lambda w: w.start)

    file_slice = text[left.end : right.start]
    if "<" in file_slice or ">" in file_slice:
        return _fail(text, "tag")

    needle = text[left.start : right.end]
    if text.count(needle) > 1:
        return _fail(text, "anchor")

    if not regions:
        return _fail(text, "anchor")

    slices: list[str] = []
    for region in regions:
        stripped = _strip_tags(region)
        slice_ = _region_slice(stripped, left.text, right.text)
        if slice_ is None:
            return _fail(text, "anchor")
        slices.append(slice_)

    agreed = slices[0]
    if any(slice_ != agreed for slice_ in slices[1:]):
        return _fail(text, "anchor")

    if flag in agreed:
        return _fail(text, "flag")

    new_text = text[: left.end] + agreed + text[right.start :]
    if not _preserves_shape(text, new_text):
        return _fail(text, "file")

    line_start = text.rfind("\n", 0, flag_at) + 1
    line_end = text.find("\n", flag_at)
    if line_end == -1:
        line_end = len(text)
    old_line = text[line_start:line_end]

    return Edit(ok=True, text=new_text, reason=None, old_line=old_line)


# Removed with the old whole-line review screen in Task 13.
def replace_line(text: str, old_line: str, new_line: str, flag: str) -> Edit:
    """
    Replace the one occurrence of `old_line` in `text` with `new_line`.

    Args:
        text: The raw text holding `old_line`.
        old_line: The exact raw line to replace. Must occur exactly once
            in `text`.
        new_line: The replacement raw line. Must not contain `flag`.
        flag: The flag that `new_line` must not contain. A different
            flag string may remain.

    Returns:
        An :class:`Edit`. On success, `old_line` on the result is
        `old_line` itself.

    """
    if text.count(old_line) != 1:
        return _fail(text, "file")
    if flag in new_line:
        return _fail(text, "flag")

    at = text.find(old_line)
    new_text = text[:at] + new_line + text[at + len(old_line) :]
    if not _preserves_shape(text, new_text):
        return _fail(text, "file")

    return Edit(ok=True, text=new_text, reason=None, old_line=old_line)


def splice_line(  # noqa: PLR0913, PLR0917
    text: str, old_line: str, start: int, end: int, snippet: str, flag: str
) -> Edit:
    """
    Replace ``old_line[start:end]`` with `snippet` in the one line of
    `text` that is exactly `old_line`.

    Args:
        text: The raw text holding `old_line` as one whole line.
        old_line: The exact raw line to edit. Must be exactly one whole
            line of `text`; a line that merely contains it does not count.
        start: Index in `old_line` where the replaced window starts.
        end: Index in `old_line` where the replaced window ends.
        snippet: The text that takes the window's place. Must hold no
            line break and must not contain `flag`.
        flag: The flag that `snippet` must not contain. A different flag
            string may remain.

    Returns:
        An :class:`Edit`. On failure, `reason` is ``newline`` for a line
        break in `snippet`, ``flag`` for `flag` in `snippet`, and
        ``file`` for a bad window, a line that is not unique, or a changed
        line count. On success, `old_line` on the result is `old_line`
        itself.

    """
    if LINE_BREAK_CHARS.intersection(snippet):
        return _fail(text, "newline")
    if flag in snippet:
        return _fail(text, "flag")
    if not 0 <= start <= end <= len(old_line):
        return _fail(text, "file")

    lines = text.split("\n")
    if lines.count(old_line) != 1:
        return _fail(text, "file")

    new_line = old_line[:start] + snippet + old_line[end:]
    lines[lines.index(old_line)] = new_line
    new_text = "\n".join(lines)
    if not _preserves_shape(text, new_text):
        return _fail(text, "file")

    return Edit(ok=True, text=new_text, reason=None, old_line=old_line)
