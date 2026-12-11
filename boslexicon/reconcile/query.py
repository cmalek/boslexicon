"""
Choose the bosworthtoller.com advanced-search words for one flag instance.

This module is a pure function over a single raw line, the index of one
flag occurrence in it, and the set of opening tokens from
``data/oe_bt.txt``. It does no HTTP, reads no file, and writes nothing. See
``doc/source/adr/0002-resolve-flags-by-a-main-run-and-a-manual-fix-ledger.rst``
for the decision this implements.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Literal

#: How many characters on each side of the flag count as its window.
WINDOW = 60

#: A search field of the site's advanced search.
FieldName = Literal["examples", "fulltext", "headword"]

#: Characters that, on their own, mark a word as Old English.
_SPECIAL_CHARS = frozenset("æÆþÞðÐȝȜ")

#: Macron vowels, both cases, that also mark a word as Old English.
_MACRON_TO_BASE: dict[str, str] = {
    "ā": "a",
    "Ā": "A",
    "ē": "e",
    "Ē": "E",
    "ī": "i",
    "Ī": "I",
    "ō": "o",
    "Ō": "O",
    "ū": "u",
    "Ū": "U",
    "ȳ": "y",
    "Ȳ": "Y",
    "ǣ": "æ",
    "Ǣ": "Æ",
}

_MACRON_TO_ACUTE: dict[str, str] = {
    "ā": "á",
    "Ā": "Á",
    "ē": "é",
    "Ē": "É",
    "ī": "í",
    "Ī": "Í",
    "ō": "ó",
    "Ō": "Ó",
    "ū": "ú",
    "Ū": "Ú",
    "ȳ": "ý",
    "Ȳ": "Ý",
    "ǣ": "ǽ",
    "Ǣ": "Ǽ",
}

#: A long diphthong in macron spelling: ``ēa``, ``ēo``, ``īo`` or ``īe``, in any
#: mix of cases.
_MACRON_DIPHTHONG = re.compile("[ēĒ][aAoO]|[īĪ][oOeE]")

#: The first vowel of a macron diphthong without its macron.
_DIPHTHONG_FIRST = str.maketrans({"ē": "e", "Ē": "E", "ī": "i", "Ī": "I"})

#: The second vowel of a diphthong with the acute the site puts on it.
_DIPHTHONG_SECOND = str.maketrans(
    {"a": "á", "A": "Á", "o": "ó", "O": "Ó", "e": "é", "E": "É"}
)

_MARKED_CHARS = _SPECIAL_CHARS | frozenset(_MACRON_TO_BASE)

#: Endings that leave the stem untouched once removed.
_STEM_ENDINGS: tuple[str, ...] = ("ena", "um", "as", "ne", "ra", "es")

#: Endings rewritten to an infinitive when removed.
_INFINITIVE_ENDINGS: tuple[tuple[str, str], ...] = (
    ("odest", "ian"),
    ("iende", "ian"),
    ("odon", "ian"),
    ("ode", "ian"),
    ("anne", "an"),
    ("enne", "an"),
    ("ende", "an"),
)

#: All endings, longest first, so "anne" is tried before "ne".
_ALL_ENDINGS: tuple[tuple[str, str], ...] = tuple(
    sorted(
        [(ending, "") for ending in _STEM_ENDINGS] + list(_INFINITIVE_ENDINGS),
        key=lambda pair: len(pair[0]),
        reverse=True,
    )
)


@dataclass(frozen=True)
class Query:
    """
    The advanced-search words chosen for one flag instance.

    Attributes:
        words: The surface tokens, one or two, as they stand in the line.
        field: ``examples`` or ``fulltext``.
        acute_words: The same words with macrons turned into acutes. This
            is what is actually sent to the search.

    """

    words: tuple[str, ...]
    field: FieldName
    acute_words: tuple[str, ...]


def normalize_candidate(word: str) -> str:
    """
    Strip hyphens and macrons from `word`, then lowercase it, so it can be
    compared to an opening token.

    Args:
        word: A candidate word as it stands in the raw line.

    Returns:
        The normalized form, suitable for comparison against opening
        tokens, which are already lowercase and have no hyphen or macron.

    """
    unhyphenated = word.replace("-", "")
    unmacroned = "".join(_MACRON_TO_BASE.get(ch, ch) for ch in unhyphenated)
    return unmacroned.lower()


def is_marked(word: str, keys: Iterable[str]) -> bool:
    """
    Decide whether `word` is Old English.

    A word is marked when it contains ``æ``, ``þ``, ``ð``, ``ȝ``, or a
    macron vowel, or when stripping the single longest ending the word
    actually ends with (an ending is required; an exact, unstripped match
    to a key does not mark a word) leaves an opening token in `keys` of
    at least four letters. A key being merely a prefix of the normalized
    word, with no recognized ending removed, is not a match. If that one
    longest ending's stem is not such a key, the word is not marked; a
    shorter ending is not then tried.

    Args:
        word: A candidate word as it stands in the raw line.
        keys: Opening tokens from ``data/oe_bt.txt``: lowercase, no
            hyphen, no macron.

    Returns:
        ``True`` when `word` is marked as Old English.

    """
    if any(ch in _MARKED_CHARS for ch in word):
        return True

    keys_set = keys if isinstance(keys, (set, frozenset)) else set(keys)
    normalized = normalize_candidate(word)

    for ending, replacement in _ALL_ENDINGS:
        if len(normalized) > len(ending) and normalized.endswith(ending):
            # This is the longest ending `normalized` ends with, since
            # `_ALL_ENDINGS` is sorted longest first. Decide on it alone;
            # do not fall through to a shorter ending.
            stem = normalized[: -len(ending)] + replacement
            return stem in keys_set and len(stem) >= 4

    return False


def _diphthong_to_site(match: re.Match[str]) -> str:
    """
    Spell one macron diphthong the way the site does.

    Args:
        match: A match of :data:`_MACRON_DIPHTHONG`.

    Returns:
        The diphthong with an unmarked first vowel and an acute second vowel.

    """
    pair = match.group()
    return pair[0].translate(_DIPHTHONG_FIRST) + pair[1].translate(_DIPHTHONG_SECOND)


def to_acute(word: str) -> str:
    """
    Convert macron vowels in `word` to acutes, for the outbound query only.

    The site marks a long diphthong on its second vowel, so ``ēa``, ``ēo``,
    ``īo`` and ``īe`` become ``eá``, ``eó``, ``ió`` and ``ié``. Every other
    macron vowel takes the acute where it stands. ``ð`` and ``þ`` are left
    exactly as they are.

    Args:
        word: A surface word as it stands in the raw line.

    Returns:
        `word` with each long diphthong spelled as the site spells it and
        every other macron vowel replaced by its acute equivalent.

    """
    site = _MACRON_DIPHTHONG.sub(_diphthong_to_site, word)
    return "".join(_MACRON_TO_ACUTE.get(ch, ch) for ch in site)


def select_field(line: str, flag_at: int) -> FieldName:
    """
    Choose the search field for the flag at `flag_at` in `line`.

    Args:
        line: The whole raw line.
        flag_at: The index of the flag in `line`.

    Returns:
        ``examples`` when the nearest ``:--`` before the flag has no
        ``<B>`` between it and the flag. ``fulltext`` otherwise, including
        when there is no ``:--`` before the flag at all.

    """
    marker = line.rfind(":--", 0, flag_at)
    if marker == -1:
        return "fulltext"
    between = line[marker + len(":--") : flag_at]
    if "<B>" in between:
        return "fulltext"
    return "examples"


@dataclass(frozen=True)
class _Word:
    """One letter-run found while scanning the raw line."""

    text: str
    start: int
    end: int
    italic: bool


#: Every flag token ``choose_query`` may see, longest first so a prefix
#: relationship among them (there is none today) would not matter either
#: way.
_FLAG_NAMES: tuple[str, ...] = (
    "UNCERTAIN",
    "ILLEGIBLE",
    "ILLIGIBLE",
    "ILLEGABLE",
    "GREEK",
    "HEBREW",
)


def _flag_end(line: str, flag_at: int) -> int:
    """
    The index just past the flag string that starts at `flag_at`.

    The flag is exactly one of `_FLAG_NAMES`. A following character is
    never part of it, even when that character is itself an uppercase
    letter, as in ``UNCERTAINHēr``.

    Raises:
        ValueError: `line` does not start one of the six flag strings at
            `flag_at`.

    """
    for name in _FLAG_NAMES:
        end = flag_at + len(name)
        if line[flag_at:end] == name:
            return end
    msg = f"No recognized flag starts at index {flag_at} in {line!r}."
    raise ValueError(msg)


def _words(line: str, flag_at: int, flag_end: int) -> list[_Word]:
    """
    Every letter-run in `line`.

    A hyphen joins two letter-runs into one word, as in ``ā-bilgan``, but a
    hyphen with no letter on both sides is a boundary, not part of a word.
    A hyphen immediately before the flag, as in ``word-UNCERTAIN``, is
    also a boundary: the next character being the first character of the
    flag does not count as "a letter" for this purpose, so the hyphen is
    not glued onto the preceding word. The flag's own characters, from
    `flag_at` to `flag_end`, are treated as a boundary too, so they are
    never part of a word, and letters glued to the flag still start a
    fresh word right after it. Text inside ``<`` and ``>`` is not a word.
    Italic state is tracked from the start of `line`, toggled by ``<I>``
    and ``</I>``.
    """
    words: list[_Word] = []
    italic = False
    length = len(line)
    buf: list[str] = []
    buf_start: int | None = None

    def flush(end: int) -> None:
        nonlocal buf, buf_start
        if buf:
            words.append(_Word("".join(buf), buf_start, end, italic))  # type: ignore[arg-type]
            buf = []
            buf_start = None

    i = 0
    while i < length:
        if i == flag_at:
            flush(i)
            i = flag_end
            continue
        ch = line[i]
        if ch == "<":
            flush(i)
            close = line.find(">", i + 1)
            end_of_tag = close + 1 if close != -1 else length
            tag_text_end = close if close != -1 else length
            name = line[i + 1 : tag_text_end].strip().lower()
            if name == "i":
                italic = True
            elif name == "/i":
                italic = False
            i = end_of_tag
            continue
        if ch.isalpha():
            if buf_start is None:
                buf_start = i
            buf.append(ch)
            i += 1
            continue
        if (
            ch == "-"
            and buf
            and i + 1 < length
            and i + 1 != flag_at
            and line[i + 1].isalpha()
        ):
            buf.append(ch)
            i += 1
            continue
        flush(i)
        i += 1
    flush(length)
    return words


@dataclass(frozen=True)
class _Candidate:
    """One distinct spelling found in the window, ready to be ranked."""

    text: str
    length: int
    gap: int
    italic: bool
    marked: bool


def _candidates(
    line: str, flag_at: int, flag_end: int, keys: Iterable[str]
) -> list[_Candidate]:
    """
    Every distinct-spelling word inside the 60-character window on either
    side of the flag.

    When a spelling occurs more than once in the window, the occurrence
    kept is the one with the smaller gap to the flag.
    """
    keys_set = keys if isinstance(keys, (set, frozenset)) else set(keys)
    left_start = max(0, flag_at - WINDOW)
    right_end = min(len(line), flag_end + WINDOW)

    best: dict[str, tuple[int, bool]] = {}
    for word in _words(line, flag_at, flag_end):
        if word.start >= left_start and word.end <= flag_at:
            gap = flag_at - word.end
        elif word.start >= flag_end and word.end <= right_end:
            gap = word.start - flag_end
        else:
            # Entirely outside the window on both measures: not a
            # candidate, whatever its length.
            continue
        prior = best.get(word.text)
        if prior is None or gap < prior[0]:
            best[word.text] = (gap, word.italic)

    return [
        _Candidate(
            text=text,
            length=len(text),
            gap=gap,
            italic=italic,
            marked=is_marked(text, keys_set),
        )
        for text, (gap, italic) in best.items()
    ]


def _rank(candidates: list[_Candidate]) -> list[_Candidate]:
    """Length descending, then gap ascending."""
    return sorted(candidates, key=lambda c: (-c.length, c.gap))


def _top_two(pool: list[_Candidate]) -> list[_Candidate]:
    return _rank(pool)[:2]


def _top_one(pool: list[_Candidate]) -> _Candidate | None:
    ranked = _rank(pool)
    return ranked[0] if ranked else None


def choose_query(line: str, flag_at: int, keys: Iterable[str]) -> Query | None:
    """
    Choose the advanced-search words for the flag at `flag_at` in `line`.

    Args:
        line: The whole raw line containing the flag.
        flag_at: The index of the flag in `line`.
        keys: Every opening token in ``data/oe_bt.txt``: lowercase, no
            hyphen, no macron.

    Returns:
        A :class:`Query` holding one or two words, or ``None`` when the
        60-character window on either side of the flag has no usable
        word.

    """
    flag_end = _flag_end(line, flag_at)
    candidates = _candidates(line, flag_at, flag_end, keys)

    marked_4 = [c for c in candidates if c.marked and c.length >= 4]
    marked_2 = [c for c in candidates if c.marked and c.length >= 2]

    chosen: list[_Candidate]
    if len(marked_4) >= 2:
        chosen = _top_two(marked_4)
    elif len(marked_2) >= 2:
        chosen = _top_two(marked_2)
    elif len(marked_2) == 1:
        primary = marked_2[0]
        others = [c for c in candidates if c.text != primary.text and c.length >= 4]
        outside_italics = [c for c in others if not c.italic]
        partner = _top_one(outside_italics) if outside_italics else _top_one(others)
        chosen = [primary, partner] if partner is not None else [primary]
    else:
        long_words = [c for c in candidates if c.length >= 4]
        outside_italics = [c for c in long_words if not c.italic]
        if len(outside_italics) >= 2:
            chosen = _top_two(outside_italics)
        elif len(long_words) >= 2:
            chosen = _top_two(long_words)
        elif len(long_words) == 1:
            chosen = long_words
        else:
            chosen = []

    if not chosen:
        return None

    return Query(
        words=tuple(c.text for c in chosen),
        field=select_field(line, flag_at),
        acute_words=tuple(to_acute(c.text) for c in chosen),
    )
