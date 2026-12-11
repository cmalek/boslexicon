"""
Pick the sense of an entry that a set of query words points at.

The review screen shows one sense of an entry next to the reviewer's query
words. This module finds that sense by whole-word matching folded text.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import groupby
from typing import TYPE_CHECKING

from boslexicon.services.folding import fold_text

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from boslexicon.models.bt_entry import BTEntry, BTSense


#: Source-language and work labels (folded) that open etymology items. They
#: occur in many entries, so they say nothing about whether an etymology is
#: the one a passage quotes and are ignored when counting passage words.
ETYMOLOGY_LABELS = frozenset(
    {
        "icel",
        "sax",
        "lat",
        "goth",
        "orm",
        "laym",
        "ayenb",
        "hml",
        "ger",
        "dan",
        "swed",
        "engl",
    }
)

#: Common English words (folded) of three letters or more that occur in
#: almost every etymology; like the source labels, they are ignored when
#: counting passage words, so ``and`` and ``the`` cannot make two hits.
PASSAGE_STOPWORDS = frozenset(
    {
        "and",
        "the",
        "for",
        "from",
        "with",
        "not",
        "see",
        "also",
        "that",
        "this",
        "which",
        "are",
        "was",
        "under",
        "into",
    }
)

#: Fewest words (besides source labels) a passage may have for the etymology
#: fallback to apply, and fewest of them the etymology must hold.
MIN_PASSAGE_HITS = 2


@dataclass(frozen=True)
class SenseMatch:
    """
    The result of matching query words against an entry.

    Args:
        path: Indexes into ``entry.senses`` and then each ``children`` list
            that lead to the best sense, or ``None`` when no sense holds a
            query word.
        present: The query words, as given, that some sense holds.
        absent: The query words, as given, that no sense holds.
        etymology: The bracketed-passage words, as given, that the entry's
            etymology holds. Set only when no sense holds a query word, the
            passage has at least two words that are not source labels, and
            at least two of them and half of them occur in the etymology;
            otherwise empty.

    """

    #: Indexes leading to the best sense, ``None`` when none scored.
    path: tuple[int, ...] | None
    #: Query words that occur in some sense of the entry.
    present: tuple[str, ...]
    #: Query words that occur in no sense of the entry.
    absent: tuple[str, ...]
    #: Words of the bracketed passage around the flag that the etymology holds.
    etymology: tuple[str, ...] = ()


class SenseMatcher:
    """
    Choose the sense whose own text holds the most distinct query words.

    A sense's own text is its definition, its examples (original and
    translation) and its trailing text, every inline kind included (the
    entry ranker, by contrast, leaves linked and reference runs out); child
    senses are separate candidates. Words match whole letter runs of
    folded text, never parts of a word and never across a hyphen or space.

    When the flag sits in a ``[`` ... ``]`` passage (the data file's
    etymology convention) and no sense holds a query word, the entry's
    etymology is searched for the passage's words before giving up.
    """

    def match(
        self,
        entry: BTEntry,
        query_words: Sequence[str],
        *,
        passage_words: Sequence[str] = (),
    ) -> SenseMatch:
        """
        Match `query_words` against every sense of `entry`.

        Args:
            entry: The parsed entry page.
            query_words: The words to look for, in any spelling.

        Keyword Args:
            passage_words: The words of the bracketed passage around the
                flag, empty when the flag is in no bracket.

        Returns:
            The best sense path (ties go to page order, parent before
            children) and the query words, each once in query order, split
            by whether any sense holds them. When no sense holds a query
            word, ``etymology`` names the `passage_words` found in the
            entry's etymology.

        """
        folded = {word: fold_text(word) for word in query_words}
        best_path: tuple[int, ...] | None = None
        best_score = 0
        seen: set[str] = set()
        for path, sense in self._walk(entry.senses, ()):
            runs = self._letter_runs(self._own_text(sense))
            hits = {word for word in folded.values() if word in runs}
            seen |= hits
            if len(hits) > best_score:
                best_path, best_score = path, len(hits)
        return SenseMatch(
            path=best_path,
            present=tuple(w for w in folded if folded[w] in seen),
            absent=tuple(w for w in folded if folded[w] not in seen),
            etymology=(
                self._etymology_hits(entry, passage_words) if best_path is None else ()
            ),
        )

    def _etymology_hits(
        self, entry: BTEntry, passage_words: Sequence[str]
    ) -> tuple[str, ...]:
        """
        Find the passage words the entry's etymology holds.

        Args:
            entry: The parsed entry page.
            passage_words: The words of the bracketed passage.

        Returns:
            The passage words found, or nothing when the entry has no
            etymology, the passage has fewer than two words besides source
            labels and common words, or fewer than two (or than half) of
            them are found.

        """
        ignored = ETYMOLOGY_LABELS | PASSAGE_STOPWORDS
        words = tuple(word for word in passage_words if fold_text(word) not in ignored)
        if entry.etymology is None or len(words) < MIN_PASSAGE_HITS:
            return ()
        runs = self._letter_runs(fold_text(entry.etymology.text))
        hits = tuple(word for word in words if fold_text(word) in runs)
        enough = len(hits) >= MIN_PASSAGE_HITS and 2 * len(hits) >= len(words)
        return hits if enough else ()

    def _walk(
        self, senses: Sequence[BTSense], prefix: tuple[int, ...]
    ) -> Iterator[tuple[tuple[int, ...], BTSense]]:
        """
        Yield every sense with its path, depth first, parent before children.

        Args:
            senses: Sibling senses to walk.
            prefix: The path of their parent.

        Yields:
            Each ``(path, sense)`` pair in page order.

        """
        for index, sense in enumerate(senses):
            path = (*prefix, index)
            yield path, sense
            yield from self._walk(sense.children, path)

    def _own_text(self, sense: BTSense) -> str:
        """
        Fold the text a sense carries itself, leaving its children out.

        Args:
            sense: The sense to read.

        Returns:
            Definition, example and trailing text, folded and space-joined.

        """
        parts = [inline.text for inline in sense.definition]
        for example in sense.examples:
            parts.extend(inline.text for inline in example.original)
            if example.translation:
                parts.append(example.translation)
        parts.extend(inline.text for inline in sense.trailing)
        return fold_text(" ".join(parts))

    @staticmethod
    def _letter_runs(text: str) -> set[str]:
        """
        Split `text` into maximal runs of ``str.isalpha`` characters.

        Args:
            text: Folded text.

        Returns:
            The distinct runs; a space, hyphen, digit or punctuation mark
            ends a run.

        """
        return {
            "".join(run)
            for is_letter, run in groupby(text, key=str.isalpha)
            if is_letter
        }
