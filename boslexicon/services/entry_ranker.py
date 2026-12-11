"""
Order candidate site entries by how closely they match a raw line.

Toller's addenda are separate site entries with the same headword as the
Bosworth entry they extend, so one ledger row can name several entries.
The one whose text the raw line quotes almost verbatim is the one to show
first.
"""

from __future__ import annotations

from itertools import groupby
from typing import TYPE_CHECKING

from boslexicon.models.entry_ranking import RankedCandidate
from boslexicon.services.folding import MIN_WORD_LENGTH, TAG_PATTERN, fold_text

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from boslexicon.models.bt_entry import BTEntry, BTInline, BTSense


#: Inline kinds that name other entries or sources rather than say what
#: this entry says; their words would let a line that merely cites the
#: same work score as a quotation.
NOT_ENTRY_TEXT = frozenset({"linked", "reference"})


def word_set(text: str) -> frozenset[str]:
    """
    Split `text` into the distinct folded words that count for ranking.

    Args:
        text: Any text.

    Returns:
        The maximal alphabetic runs of ``fold_text(text)`` longer than two
        characters.

    """
    return frozenset(
        word
        for is_letter, chars in groupby(fold_text(text), key=str.isalpha)
        if is_letter and len(word := "".join(chars)) >= MIN_WORD_LENGTH
    )


class EntryText:
    """
    Collect the words an entry itself says.

    The text is the headword, grammar box, preface, etymology and every
    sense (definitions, examples with translations and references,
    trailing text, child senses), leaving out inline runs of a
    :data:`NOT_ENTRY_TEXT` kind. Navigation and metadata (linked, similar,
    previous, next, dictionary links, the information box, regions and
    ids) are left out.
    """

    def words(self, entry: BTEntry) -> frozenset[str]:
        """
        Collect the distinct words of `entry`'s own text.

        Args:
            entry: The parsed entry page.

        Returns:
            The folded words, see :func:`word_set`.

        """
        return word_set(" ".join(self._pieces(entry)))

    def _pieces(self, entry: BTEntry) -> Iterable[str]:
        """
        Yield the text-bearing fields of `entry`.

        Args:
            entry: The parsed entry page.

        Yields:
            Each piece of the entry's own text.

        """
        yield entry.headword
        if entry.grammar:
            yield entry.grammar.text
        if entry.preface:
            yield entry.preface
        if entry.etymology:
            yield entry.etymology.text
        yield from self._sense_pieces(entry.senses)

    def _sense_pieces(self, senses: Sequence[BTSense]) -> Iterable[str]:
        """
        Yield the text of sibling senses and, recursively, their children.

        Args:
            senses: The sibling senses.

        Yields:
            Each piece of the senses' text.

        """
        for sense in senses:
            yield from self._inline_pieces(sense.definition)
            for example in sense.examples:
                yield from self._inline_pieces(example.original)
                if example.translation:
                    yield example.translation
                yield from example.references
            yield from self._inline_pieces(sense.trailing)
            yield from self._sense_pieces(sense.children)

    @staticmethod
    def _inline_pieces(inlines: Iterable[BTInline]) -> Iterable[str]:
        """
        Yield the text of each inline run that is the entry's own words.

        Args:
            inlines: The runs.

        Yields:
            Each run's text, except :data:`NOT_ENTRY_TEXT` runs.

        """
        for inline in inlines:
            if inline.kind not in NOT_ENTRY_TEXT:
                yield inline.text


class EntryRanker:
    """
    Score candidate entries against a raw line and order them best first.

    The score of an entry is ``|line words ∩ entry words| / |entry words|``:
    the share of the entry's own words that the line also holds. A plain
    Bosworth entry and a Toller addendum for the same headword differ
    mostly in what the line quotes, so the addendum the line copies scores
    near ``1.0`` and the other low.

    Args:
        text: Reads the words of an entry; defaults to :class:`EntryText`.

    """

    def __init__(self, text: EntryText | None = None) -> None:
        """
        Store the collaborator.

        Args:
            text: Reads the words of an entry.

        """
        #: Reads the words of an entry.
        self._text = text or EntryText()

    def rank(
        self, entries: Sequence[BTEntry], raw_line: str
    ) -> tuple[RankedCandidate, ...]:
        """
        Score `entries` against `raw_line` and sort them best first.

        Args:
            entries: The candidate entries, in the row's own order.
            raw_line: The raw line of the data file.

        Returns:
            One candidate per entry, highest score first, each with its
            position in `entries`; equal scores keep the order of `entries`.
            An entry with no text scores ``0.0``.

        """
        line_words = word_set(TAG_PATTERN.sub(" ", raw_line))
        scored = [
            RankedCandidate(entry.entry_id, self._score(entry, line_words), index)
            for index, entry in enumerate(entries)
        ]
        return tuple(sorted(scored, key=lambda candidate: -candidate.score))

    def _score(self, entry: BTEntry, line_words: frozenset[str]) -> float:
        """
        Share of an entry's words that the line holds.

        Args:
            entry: The candidate entry.
            line_words: The words of the raw line.

        Returns:
            The score, ``0.0`` for an entry with no words.

        """
        words = self._text.words(entry)
        if not words:
            return 0.0
        return len(line_words & words) / len(words)
