"""
Decide whether an example without a language tag is Old English.

The site omits the language tag on many Old English quotations, so an
untagged example is read as Old English, except when its text shows that it
is not: a foreign-language label (``Icel.``, ``Goth.``, ``O. Sax.``), or an
attribution at its end to a work whose texts are not Old English
(``Orm. 13289``). :class:`UntaggedExampleRule` applies that rule; see
``doc/source/adr/0005-*.rst``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..models.abbreviation import SourceLanguage
from ..models.untagged_example import UntaggedDecision, UntaggedTreatment

if TYPE_CHECKING:
    from ..models.abbreviation import Abbreviation
    from .abbreviation_index import AbbreviationIndex
    from .source_language import SourceLanguageClassifier

#: Attribution languages that do not count against Old English: Old English
#: itself, and reference works, which say nothing about the quotation.
_NOT_AGAINST = frozenset({SourceLanguage.OE, SourceLanguage.NOT_A_TEXT})


class UntaggedExampleRule:
    """
    Decide how the plain runs of an untagged example are spelled.

    Stateless apart from its collaborators, so one instance can be shared.

    Args:
        index: Finds language labels and attributions in example text.
        classifier: Gives the language of the work an attribution names.

    """

    def __init__(
        self, index: AbbreviationIndex, classifier: SourceLanguageClassifier
    ) -> None:
        """
        Hold the collaborators.

        Args:
            index: The abbreviations index.
            classifier: The source-language classifier over the same index.

        """
        #: Finds language labels and attributions.
        self._index = index
        #: Gives the language of an attributed work.
        self._classifier = classifier

    def decide(self, text: str) -> UntaggedDecision:
        """
        Decide the treatment of an untagged example.

        Args:
            text: The example's plain text, runs joined with spaces.

        Returns:
            ``keep`` for a foreign-language label outside square brackets or
            an attribution at the end of the text whose every possible work
            is not Old English (a reference work, or a verdict of low
            confidence, counts as no attribution; one Old English reading of
            a shared spelling such as ``Jul.`` is enough to convert);
            ``outside_brackets`` when every
            label is inside square brackets; ``convert`` otherwise, including
            when there is no attribution.

        """
        labels = self._index.find_language_labels(text)
        if labels:
            names = ", ".join(sorted({label for label, _, _ in labels}))
            if all(self._bracketed(text, start) for _, start, _ in labels):
                return UntaggedDecision(
                    treatment=UntaggedTreatment.OUTSIDE_BRACKETS,
                    reason=f"bracketed language label {names}",
                )
            return UntaggedDecision(
                treatment=UntaggedTreatment.KEEP, reason=f"language label {names}"
            )
        last = self._index.find_attribution(text)
        if last is None:
            return UntaggedDecision(
                treatment=UntaggedTreatment.CONVERT, reason="no attribution"
            )
        spelled = text[last.start : last.end]
        works = self._index.lookup(spelled)
        languages = [self._unresolved_or(work) for work in works]
        named = ", ".join(
            sorted(
                f"{w.heading}: {self._classifier.verdict(w).language.value}"
                for w in works
            )
        )
        reason = f"attributed to {spelled} ({named})"
        treatment = (
            UntaggedTreatment.CONVERT
            if any(language in _NOT_AGAINST for language in languages)
            else UntaggedTreatment.KEEP
        )
        return UntaggedDecision(treatment=treatment, reason=reason)

    def _unresolved_or(self, work: Abbreviation) -> SourceLanguage:
        """
        Give the language of a cited work, reading a guess as unresolved.

        Args:
            work: A record the attribution's abbreviation names.

        Returns:
            Its language, or ``not_a_text`` when the verdict is low
            confidence (no evidence, or only a fallback such as a mention),
            which says nothing about the quotation.

        """
        verdict = self._classifier.verdict(work)
        if verdict.confidence == "low":
            return SourceLanguage.NOT_A_TEXT
        return verdict.language

    def protected_spans(self, text: str) -> list[tuple[int, int]]:
        """
        Find the spans of a run that keep their spelling when it is converted.

        Args:
            text: One plain run of an untagged example.

        Returns:
            The spans of the abbreviations its attributions name (``Gú.`` in
            ``Gú. 275`` is a source label, not Old English text).

        """
        return [(m.start, m.end) for m in self._index.find_attributions(text)]

    @staticmethod
    def _bracketed(text: str, position: int) -> bool:
        """
        Tell whether a position of `text` is inside square brackets.

        Args:
            text: The text.
            position: An offset into it.

        Returns:
            ``True`` when more ``[`` than ``]`` come before `position`.

        """
        before = text[:position]
        return before.count("[") > before.count("]")
