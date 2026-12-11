"""
Decide the language of the works Bosworth-Toller's abbreviations cite.

A record of the abbreviations list describes a work, often in German; the
question here is the language of the texts quoted from that work, not the
language of the description. :class:`SourceLanguageClassifier` makes one
rule-based pass over the records: a user override, a language name, a
cross-reference (inheriting the language of its target), the keyword rules
of :mod:`boslexicon.services.source_language_rules`, and a few fallbacks.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, cast

from ..models.abbreviation import (
    Abbreviation,
    SourceLanguage,
    SourceLanguageVerdict,
)
from .abbreviation_index import LexiconDataError, read_json
from .language_names import language_name
from .source_language_rules import KeywordRules

if TYPE_CHECKING:
    from pathlib import Path

    from .abbreviation_index import AbbreviationIndex

#: A cross-reference at the start of a description: ``= X``, ``v. X``,
#: ``See X``, ``See under X``, ``Cf. X``, after any ``(2).`` numbering.
_CROSS_REFERENCE = re.compile(
    r"^(?:\(\d\)\.?\s*(?:\([^)]*\)\.?\s*)?)?[;:]?\s*"
    r"(?:=|v\.|See under\b|See either\b|See\b|Cf\.)\s*(?P<target>.+)$",
    re.DOTALL,
)

#: A description that points at the record before it.
_PRECEDING = re.compile(
    r"^(?:v\.\s*preceding|The same\b(?! (?:poem|glossary) as)"
    r"|Additamenta to the preceding|A poem printed in the above)"
)

#: ``The same poem as X``: the target is named.
_SAME_AS = re.compile(r"^The same (?:poem|glossary) as (?P<target>.+)$", re.DOTALL)

#: A numbered record chosen by a cross-reference: ``v. Gl. Prud. (2).``.
_NUMBER_HINT = re.compile(r"^\s*\((?P<n>\d)\)")

#: Heading families whose members describe themselves only by subject; a
#: member without evidence inherits from the family's record.
HEADING_FAMILIES: tuple[tuple[str, str], ...] = (("L. ", "L.; Th."),)

#: Words that open a manuscript shelfmark, after which an abbreviation-like
#: token (``Jul.``) is part of the shelfmark.
_SHELFMARK_WORDS = frozenset({"MS.", "Cott.", "Bibl.", "Cod."})

#: Languages of texts: a fallback target with one of these decides.
_TEXT_LANGUAGES = frozenset(SourceLanguage) - {
    SourceLanguage.OTHER,
    SourceLanguage.NOT_A_TEXT,
}


class SourceLanguageClassifier:
    """
    Classify every record of the abbreviations list by the language of the
    texts it cites, once, and answer per record.

    Args:
        index: The loaded abbreviations list.
        overrides_file: A JSON object of heading to language name (a
            :class:`SourceLanguage` value) that beats the rules; a missing
            file means no overrides.

    Raises:
        LexiconDataError: The overrides file is not a JSON object of heading
            to a known language.

    """

    def __init__(
        self, index: AbbreviationIndex, overrides_file: Path | None = None
    ) -> None:
        """
        Hold the index and read the overrides.

        Args:
            index: The loaded abbreviations list.
            overrides_file: The overrides JSON file, or ``None``.

        Raises:
            LexiconDataError: The overrides file is malformed.

        """
        #: The abbreviations list the verdicts are about.
        self.index = index
        #: Heading to the language the user decided for it.
        self._overrides = self._read_overrides(overrides_file)
        headings = {record.heading for record in index.records}
        #: Problems worth telling the user that do not stop the run, such as
        #: an override whose heading is in no record.
        self.warnings: list[str] = [
            f"{overrides_file}: override for {heading!r} matches no heading"
            for heading in self._overrides
            if heading not in headings
        ]
        #: The keyword rules applied to descriptions.
        self._rules = KeywordRules()
        #: Verdicts already decided, by record position.
        self._cache: dict[int, SourceLanguageVerdict] = {}

    @staticmethod
    def _read_overrides(path: Path | None) -> dict[str, SourceLanguage]:
        """
        Read the overrides file.

        Args:
            path: The file, or ``None``.

        Raises:
            LexiconDataError: The file is not JSON, not an object, or names
                an unknown language; the message names the file.

        Returns:
            Heading to language; empty when there is no file.

        """
        if path is None or not path.exists():
            return {}
        raw = cast(
            "dict[str, object]",
            read_json(path, dict, "a JSON object of heading to language"),
        )
        known = {language.value for language in SourceLanguage}
        for heading, value in raw.items():
            if value not in known:
                msg = f"{path}: override for {heading!r}: unknown language {value!r}"
                raise LexiconDataError(msg)
        return {h.strip(): SourceLanguage(str(v)) for h, v in raw.items()}

    def verdicts(self) -> list[SourceLanguageVerdict]:
        """
        Classify every record.

        Returns:
            One verdict per record, in file order.

        """
        return [self.verdict(record) for record in self.index.records]

    def language_of(self, record: Abbreviation) -> SourceLanguage:
        """
        Give the language of the texts a record cites.

        Args:
            record: A record of the index.

        Returns:
            The language of its verdict.

        """
        return self.verdict(record).language

    def verdict(self, record: Abbreviation) -> SourceLanguageVerdict:
        """
        Classify one record.

        Args:
            record: A record of the index.

        Returns:
            Its verdict, decided once and then remembered.

        """
        return self._verdict(record, ())

    def _verdict(
        self, record: Abbreviation, path: tuple[int, ...]
    ) -> SourceLanguageVerdict:
        """
        Classify a record reached through the cross-references in `path`.

        Args:
            record: The record.
            path: Positions of the records whose cross-references led here.

        Returns:
            The verdict; ``other`` at low confidence for a cycle.

        """
        if record.position in path:
            return SourceLanguageVerdict(
                language=SourceLanguage.OTHER,
                evidence=("cross-reference cycle",),
                confidence="low",
            )
        cached = self._cache.get(record.position)
        if cached is not None:
            return cached
        verdict = self._decide(record, (*path, record.position))
        if not path or verdict.confidence == "high":
            self._cache[record.position] = verdict
        return verdict

    def _decide(
        self, record: Abbreviation, path: tuple[int, ...]
    ) -> SourceLanguageVerdict:
        """
        Apply the steps of the pass to one record, first decision winning.

        Args:
            record: The record.
            path: The cross-reference path, ending with `record`.

        Returns:
            The verdict.

        """
        override = self._overrides.get(record.heading)
        if override is not None:
            return SourceLanguageVerdict(language=override, evidence=("override",))
        named = self._language_name(record)
        if named is not None:
            return named
        referred = self._cross_reference(record, path)
        if referred is not None and referred.language is not SourceLanguage.OTHER:
            return referred
        outcome = self._rules.decide(record.text)
        if outcome is not None:
            low = outcome.confidence == "low" or referred is not None
            return SourceLanguageVerdict(
                language=outcome.language,
                evidence=outcome.evidence,
                confidence="low" if low else "high",
            )
        return self._fallback(record, path, referred)

    def _language_name(self, record: Abbreviation) -> SourceLanguageVerdict | None:
        """
        Read a record, or another record with its heading, as a language name.

        ``O. H. Ger.`` is listed twice, once as ``Old High German, v. Grff.``
        and once as ``v. Grff.``; both name the language, not Graff's
        dictionary.

        Args:
            record: The record.

        Returns:
            The language named, or ``None`` when neither the record nor a
            record with the same heading is a language name.

        """
        for candidate in (record, *self.index.lookup(record.heading)):
            named = language_name(candidate.text)
            if named is not None:
                how = (
                    "language name"
                    if candidate is record
                    else "heading's language name"
                )
                return SourceLanguageVerdict(
                    language=named, evidence=(f"{how} ({candidate.text[:30]!r})",)
                )
        return None

    def _cross_reference(
        self, record: Abbreviation, path: tuple[int, ...]
    ) -> SourceLanguageVerdict | None:
        """
        Follow a description that is a cross-reference.

        Args:
            record: The record.
            path: The cross-reference path, ending with `record`.

        Returns:
            The target's verdict marked as inherited; ``other`` at low
            confidence when the target is unknown; ``None`` when the
            description is no cross-reference.

        """
        text = record.text
        if _PRECEDING.match(text) and record.position > 0:
            target = self.index.records[record.position - 1]
            return self._inherit(target, path, "preceding record")
        same = _SAME_AS.match(text)
        found = same or _CROSS_REFERENCE.match(text)
        if found is None:
            return None
        records, matched = self.index.lookup_leading(found.group("target"))
        rest = found.group("target")[len(matched) :]
        targets = [r for r in records if r.position != record.position]
        if not targets:
            return SourceLanguageVerdict(
                language=SourceLanguage.OTHER,
                evidence=(f"unresolved cross-reference ({text[:40]!r})",),
                confidence="low",
            )
        return self._inherit_any(targets, path, rest)

    def _inherit_any(
        self, targets: list[Abbreviation], path: tuple[int, ...], rest: str
    ) -> SourceLanguageVerdict:
        """
        Inherit from one of several records a cross-reference names.

        Args:
            targets: The records the target names, in file order.
            path: The cross-reference path.
            rest: The text after the target, which may hold ``(2)``.

        Returns:
            The verdict of the numbered record when `rest` gives a number,
            else of the first record, at low confidence when the records
            disagree.

        """
        hint = _NUMBER_HINT.match(rest)
        if hint:
            numbered = [t for t in targets if t.text.startswith(f"({hint['n']})")]
            targets = numbered or targets
        verdicts = [self._inherit(t, path, "cross-reference") for t in targets]
        texts = [v for v in verdicts if v.language is not SourceLanguage.OTHER]
        verdicts = texts or verdicts
        first = verdicts[0]
        if len({v.language for v in verdicts}) > 1:
            return first.model_copy(
                update={
                    "confidence": "low",
                    "evidence": (*first.evidence, "targets disagree"),
                }
            )
        return first

    def _inherit(
        self, target: Abbreviation, path: tuple[int, ...], how: str
    ) -> SourceLanguageVerdict:
        """
        Give a record the verdict of the record it points at.

        Args:
            target: The record pointed at.
            path: The cross-reference path.
            how: How the target was found, for the evidence.

        Returns:
            The target's language and confidence, with evidence naming it.

        """
        inherited = self._verdict(target, path)
        return SourceLanguageVerdict(
            language=inherited.language,
            evidence=(f"{how} -> {target.heading}", *inherited.evidence),
            resolved_via=target.heading,
            confidence=inherited.confidence,
        )

    def _fallback(
        self,
        record: Abbreviation,
        path: tuple[int, ...],
        referred: SourceLanguageVerdict | None,
    ) -> SourceLanguageVerdict:
        """
        Decide a record no rule matched, at low confidence.

        Tries, in order: another record with the same heading; the record's
        heading family; a work the description mentions (``printed in Homl.
        Th.``) whose language is a text language; else ``other``.

        Args:
            record: The record.
            path: The cross-reference path.
            referred: The unresolved cross-reference verdict, if any.

        Returns:
            The verdict, always at low confidence.

        """
        candidates = [(t, "same heading") for t in self.index.lookup(record.heading)]
        candidates += [
            (t, "heading family")
            for prefix, family in HEADING_FAMILIES
            if record.heading.startswith(prefix)
            for t in self.index.lookup(family)
        ]
        candidates += [(t, "mentioned work") for t in self._mentions(record)]
        for target, how in candidates:
            if target.position == record.position:
                continue
            inherited = self._inherit(target, path, how)
            if inherited.language in _TEXT_LANGUAGES:
                return inherited.model_copy(update={"confidence": "low"})
        if referred is not None:
            return referred
        return SourceLanguageVerdict(
            language=SourceLanguage.OTHER,
            evidence=("no evidence",),
            confidence="low",
        )

    def _mentions(self, record: Abbreviation) -> list[Abbreviation]:
        """
        List the works a description mentions, outside manuscript shelfmarks.

        Args:
            record: The record.

        Returns:
            The records mentioned, in text order, skipping a mention right
            after ``MS.``, ``Cott.``, ``Bibl.`` or ``Cod.`` (``Cott. MS. Jul.
            A. 6`` names a manuscript, not the work ``Jul.``).

        """
        found = []
        for mention in self.index.find_mentions(record.text):
            before = record.text[: mention.start].split()
            if before and before[-1] in _SHELFMARK_WORDS:
                continue
            found.append(mention.abbreviation)
        return found
