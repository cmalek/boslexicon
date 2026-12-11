"""
Look up Bosworth-Toller's abbreviations and find them in example texts.

The list (``data/bosworth_and_toller_abbreviations.json``) names the works
the dictionary quotes. An example without a language tag often ends with
such an abbreviation and a reference (``Blickl. Homl. 219, 4.``), and may
carry a language label (``Icel.``) that marks it as not Old English.
:class:`AbbreviationIndex` loads the list and answers both questions.
"""

from __future__ import annotations

import html
import json
import re
import unicodedata
from typing import TYPE_CHECKING, cast

from ..models.abbreviation import Abbreviation, AttributionMatch, SourceLanguage
from .folding import ASCII_KEY_FOLD, fold_text
from .language_names import language_name

if TYPE_CHECKING:
    from pathlib import Path

#: Language labels that mark a text as not Old English even when the list has
#: no record for them, or a record that is a cross-reference (``O. Sax.`` is
#: ``v. Hél.``). Every one is unambiguous: none is also the name of a work.
UNAMBIGUOUS_LABELS: tuple[str, ...] = (
    "Icel.",
    "Goth.",
    "O. Sax.",
    "O. H. Ger.",
    "M. H. Ger.",
    "O. L. Ger.",
    "O. Frs.",
    "O. Nrs.",
    "Lat.",
)

#: A reference after an abbreviation: a number, a lowercase roman numeral
#: ending in ``.`` or ``,``, or ``p.`` / ``pref.`` (``Exon. Th. 120, 2``,
#: ``Homl. Th. i. 462``, ``Bt. pref.``).
_REFERENCE = re.compile(r"\s+(?:\d|[ivxlc]+[.,]|p\.\s*\d|pref\.)")

#: What may follow an example's last attribution up to the end of its text:
#: further references (numbers, lowercase roman numerals, ``p.``, ``l.``,
#: ``pref.``), ``and`` and punctuation (``Orm. 2718, 2720; ii. 3, and p. 4.``).
_TRAILING_REFERENCES = re.compile(
    r"(?:\s|[,;:.()\[\]\-\u2013]|\d+[a-z]?\b|[ivxlc]+\b|pref\b|pp?\b|ll?\b|and\b|&)*"
)

#: A year after ``A. D.``, which then means anno Domini, not Böddeker.
_YEAR = re.compile(r"\s+\d{3,4}\b(?!\s*,\s*\d)")

#: Characters that may open a token without belonging to an abbreviation.
_OPENERS = "([\"'"

#: Characters that end a token which is no abbreviation (``Orm, 13289``).
_CLAUSE_END = (",", ":")

#: Entities of the list that HTML does not define.
_LIST_ENTITIES = {"&yogh;": "ȝ", "&YOGH;": "\u021c", "&emdash;": "—"}

#: A letter followed by the list's ``-acute;`` spelling of an acute accent.
_ACUTE_SUFFIX = re.compile(r"([^\W\d_])-acute;")

#: The fewest letters an abbreviation found in running text may have, so
#: single-letter headings (``B.``) are never taken for an attribution.
_MIN_LETTERS = 2


def unescape(text: str) -> str:
    """
    Unescape the HTML entities of the list, its own ones included.

    Args:
        text: A heading, spelling or description from the JSON file.

    Returns:
        `text` with standard entities unescaped, ``&yogh;`` as ``ȝ``,
        ``&emdash;`` as ``—`` and a vowel followed by ``-acute;`` (``æ-acute;``)
        as the acuted vowel.

    """
    for entity, char in _LIST_ENTITIES.items():
        text = text.replace(entity, char)
    text = html.unescape(text)
    return unicodedata.normalize(
        "NFC", _ACUTE_SUFFIX.sub(lambda m: m.group(1) + "\u0301", text)
    )


def fold_abbreviation(text: str) -> str:
    """
    Fold an abbreviation so its printed variants compare equal.

    Args:
        text: An abbreviation, such as ``A. R.``, ``A.R.`` or ``AElfc.``.

    Returns:
        `text` without marks or case, ``æ`` as ``ae`` (and ``þ``/``ð`` as
        ``th``), brackets dropped, every space removed, and trailing ``.``,
        ``;`` and ``,`` stripped.

    """
    folded = fold_text(text).translate(ASCII_KEY_FOLD)
    return "".join(folded.split()).rstrip(".;,")


class LexiconDataError(ValueError):
    """A lexicon data file is missing or not in the shape it must have."""


def read_json(path: Path, kind: type, what: str) -> object:
    """
    Read a JSON data file whose top level must be of one type.

    Args:
        path: The file.
        kind: ``list`` or ``dict``, the type its top level must be.
        what: What the file should hold, for the message.

    Raises:
        LexiconDataError: The file cannot be read, is not JSON, or its top
            level is not `kind`; the message names the file.

    Returns:
        The parsed JSON.

    """
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        msg = f"{path}: cannot read {what}: {exc}"
        raise LexiconDataError(msg) from exc
    if not isinstance(raw, kind):
        msg = f"{path}: expected {what}, found JSON {type(raw).__name__}"
        raise LexiconDataError(msg)
    return raw


class AbbreviationIndex:
    """
    The abbreviations list, loaded once and folded for lookup.

    Every record is indexed under its heading and each of its spellings, so a
    heading printed several ways is found by any of them.

    Args:
        path: The JSON file of records with ``heading``, ``spellings`` and
            ``text``; their HTML entities are unescaped on loading.

    Raises:
        LexiconDataError: The file is missing or malformed.

    """

    def __init__(self, path: Path) -> None:
        """
        Load and index the records.

        Args:
            path: The abbreviations JSON file.

        Raises:
            LexiconDataError: The file is missing, not JSON, not a list, or
                holds an item that is not an object with a ``heading``.

        """
        raw = cast(
            "list[object]", read_json(path, list, "a JSON list of abbreviation records")
        )
        items: list[dict[str, object]] = []
        for position, item in enumerate(raw):
            if not isinstance(item, dict) or "heading" not in item:
                msg = f"{path}: record {position} is not an object with a heading"
                raise LexiconDataError(msg)
            items.append(item)
        #: Every record, in file order.
        self.records: tuple[Abbreviation, ...] = tuple(
            self._record(position, item) for position, item in enumerate(items)
        )
        #: Folded heading or spelling to the records that carry it.
        self._keys: dict[str, list[Abbreviation]] = {}
        for record in self.records:
            for form in {record.heading, *record.spellings}:
                key = fold_abbreviation(form)
                if key and record not in self._keys.setdefault(key, []):
                    self._keys[key].append(record)
        #: The most whitespace-separated tokens any indexed form has.
        self._max_tokens = max(
            (len(form.split()) for r in self.records for form in r.spellings),
            default=1,
        )
        #: Foreign-language labels with the pattern that finds each.
        self._labels = self._label_patterns()

    @staticmethod
    def _record(position: int, item: dict[str, object]) -> Abbreviation:
        """
        Build one record from its JSON object.

        Args:
            position: The record's index in the file.
            item: The JSON object.

        Returns:
            The record, entities unescaped and spellings stripped.

        """
        spellings = item.get("spellings") or []
        return Abbreviation(
            heading=unescape(str(item["heading"])).strip(),
            spellings=tuple(
                unescape(str(s)).strip()
                for s in spellings  # type: ignore[attr-defined]
            ),
            text=unescape(str(item.get("text") or "")).strip(),
            position=position,
        )

    def lookup(self, abbreviation: str) -> tuple[Abbreviation, ...]:
        """
        Find every record an abbreviation names.

        Args:
            abbreviation: The abbreviation in any printed variant.

        Returns:
            The matching records in file order; empty when none match.

        """
        return tuple(self._keys.get(fold_abbreviation(abbreviation), ()))

    def find_attributions(self, text: str) -> list[AttributionMatch]:
        """
        Find every known abbreviation in `text` followed by a reference.

        A match is the longest run of whole tokens that folds to a known
        heading or spelling of at least two letters and is directly followed
        by a reference (a number, a roman numeral or ``p.``). A bare word
        that happens to be a heading is not a match.

        Args:
            text: An example's text.

        Returns:
            The matches in text order, not overlapping (of two overlapping
            matches the later, longer one is kept), spans excluding any
            opening bracket.

        """
        tokens = list(re.finditer(r"\S+", text))
        found: list[AttributionMatch] = []
        for last, token in enumerate(tokens):
            if token.group().endswith(_CLAUSE_END):
                continue
            if not _REFERENCE.match(text, token.end()):
                continue
            match = self._longest_at(text, tokens, last)
            if match is None or self._anno_domini(text, match):
                continue
            if found and match.start < found[-1].end:
                # "Lchdm. iii. 162": the longer span ending later replaces it.
                found.pop()
            found.append(match)
        return found

    def _longest_at(
        self, text: str, tokens: list[re.Match[str]], last: int
    ) -> AttributionMatch | None:
        """
        Find the longest known abbreviation ending with token `last`.

        Args:
            text: The text the tokens come from.
            tokens: The text's whitespace-separated tokens.
            last: The index of the token the abbreviation must end with.

        Returns:
            The match, or ``None`` when no run of tokens ending there is a
            known abbreviation.

        """
        end = tokens[last].end()
        for size in range(min(self._max_tokens, last + 1), 0, -1):
            first = tokens[last - size + 1]
            window = text[first.start() : end]
            inner = tokens[last - size + 1 : last]
            if any(t.group().endswith(_CLAUSE_END) for t in inner):
                continue
            start = first.start() + len(window) - len(window.lstrip(_OPENERS))
            key = fold_abbreviation(text[start:end])
            records = self._keys.get(key)
            if not records or sum(c.isalpha() for c in key) < _MIN_LETTERS:
                continue
            if text[start].islower() and all(
                r.heading[:1].isupper() for r in records
            ):
                # "mín 3" is not "Min." (Minot): a capital is printed as one.
                continue
            return AttributionMatch(abbreviation=records[0], start=start, end=end)
        return None

    @staticmethod
    def _anno_domini(text: str, match: AttributionMatch) -> bool:
        """
        Tell whether a match is ``A. D.`` before a year (anno Domini).

        Args:
            text: The text matched.
            match: An attribution match in it.

        Returns:
            ``True`` for ``A. D. 937`` (a year of three or four digits not
            followed by a line number), ``False`` for ``A. D. 98, 3``.

        """
        if fold_abbreviation(text[match.start : match.end]) != fold_abbreviation(
            "A. D."
        ):
            return False
        return _YEAR.match(text, match.end) is not None

    def find_mentions(self, text: str) -> list[AttributionMatch]:
        """
        Find every dotted known abbreviation in `text`, reference or not.

        Used on descriptions, which name other works (``printed in Homl. Th.
        i. 28``, ``See Wanley's Catalogue``). Only a run of tokens ending in
        ``.`` counts, so ordinary words that are headings are skipped.

        Args:
            text: A description.

        Returns:
            The longest match ending at each dotted token, in text order,
            without overlaps.

        """
        tokens = list(re.finditer(r"\S+", text))
        found: list[AttributionMatch] = []
        for last, token in enumerate(tokens):
            if not token.group().rstrip("),;").endswith("."):
                continue
            match = self._longest_at(text, tokens, last)
            if match is None or self._anno_domini(text, match):
                continue
            while found and found[-1].end > match.start:
                found.pop()
            found.append(match)
        return found

    def lookup_leading(self, text: str) -> tuple[tuple[Abbreviation, ...], str]:
        """
        Find the longest known abbreviation `text` starts with.

        Reads the target of a cross-reference (``L. Ælfc. P. (q.v.).``,
        ``Andr, Kmbl,``): a comma inside the target is read as a dot.

        Args:
            text: The text after a cross-reference marker.

        Returns:
            The records matched and the text that matched; empty when `text`
            starts with no known abbreviation.

        """
        tokens = list(re.finditer(r"\S+", text))
        for size in range(min(self._max_tokens, len(tokens)), 0, -1):
            candidate = text[tokens[0].start() : tokens[size - 1].end()]
            key = fold_abbreviation(candidate.replace(",", "."))
            if key in self._keys:
                return tuple(self._keys[key]), candidate.rstrip(",;")
        return (), ""

    def find_attribution(self, text: str) -> AttributionMatch | None:
        """
        Find the attribution at the end of an example's text.

        Args:
            text: An example's text.

        Returns:
            The last attribution, when nothing but further references and
            punctuation follows it to the end of `text`; ``None`` otherwise
            (``Orm. 2718 and eft gód is hé.`` has none at its end).

        """
        found = self.find_attributions(text)
        if not found:
            return None
        last = found[-1]
        if _TRAILING_REFERENCES.fullmatch(text, last.end) is None:
            return None
        return last

    def find_language_label(self, text: str) -> str | None:
        """
        Find a label of a language other than Old English in `text`.

        Labels match as printed (case-sensitive) and as whole tokens, with
        or without the spaces between their parts and the final ``.``:
        ``O.H.Ger.`` and ``Goth,`` are found, ``Gothic`` and ``lat.`` are not.

        Args:
            text: An example's text.

        Returns:
            The label as the list spells it (``O. H. Ger.``), or ``None``.

        """
        for label, pattern in self._labels:
            if pattern.search(text):
                return label
        return None

    def find_language_labels(self, text: str) -> list[tuple[str, int, int]]:
        """
        Find every foreign-language label in `text`, with its span.

        Args:
            text: An example's text.

        Returns:
            ``(label, start, end)`` for each occurrence, by
            :meth:`find_language_label`'s rules, in text order; a shorter
            label inside a longer one's span is not repeated.

        """
        found: list[tuple[str, int, int]] = []
        for label, pattern in self._labels:
            for match in pattern.finditer(text):
                start, end = match.span()
                if not any(s <= start and end <= e for _, s, e in found):
                    found.append((label, start, end))
        return sorted(found, key=lambda item: item[1])

    def _label_patterns(self) -> list[tuple[str, re.Pattern[str]]]:
        """
        Build the foreign-language labels and their patterns.

        Returns:
            ``(label, pattern)`` pairs, longest label first: the records whose
            text is a non-Old-English language name, and
            :data:`UNAMBIGUOUS_LABELS`.

        """
        labels = set(UNAMBIGUOUS_LABELS)
        for record in self.records:
            language = language_name(record.text)
            if language is not None and language is not SourceLanguage.OE:
                labels.add(record.heading)
        patterns = []
        for label in sorted(labels, key=lambda lab: (-len(lab), lab)):
            parts = [re.escape(p) for p in re.split(r"[.\s]+", label) if p]
            body = r"\.?\s*".join(parts)
            pattern = re.compile(rf"(?<![^\W\d_]){body}(?![^\W\d_])")
            patterns.append((label, pattern))
        return patterns
