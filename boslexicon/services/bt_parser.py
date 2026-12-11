"""
Parse a bosworthtoller.com entry page into a :class:`BTEntry`.

The parser takes page text and an entry id and does no I/O. It delegates to
three readers: :class:`~boslexicon.services.bt_metadata.MetadataReader` for
the header and sidebar parts, :class:`~boslexicon.services.bt_senses.SenseReader`
for the sense tree, and :class:`~boslexicon.services.bt_regions.RegionReader`
for the regions ``resolve`` compares.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from lxml import etree, html

from ..models.bt_entry import BTEntry, BTRegions
from .bt_markup import IGNORED_CLASSES, MAPPED_CLASSES, BTParseError
from .bt_metadata import MetadataReader
from .bt_regions import MissingRegionError, RegionReader
from .bt_senses import SenseReader
from .ge_prefix_lexicon import GeStemCollector
from .oe_orthography import OEOrthography
from .untagged_examples import UntaggedExampleRule

if TYPE_CHECKING:
    from .abbreviation_index import AbbreviationIndex
    from .ge_prefix_lexicon import GePrefixLexicon
    from .source_language import SourceLanguageClassifier

__all__ = [
    "IGNORED_CLASSES",
    "MAPPED_CLASSES",
    "BTEntryParser",
    "BTParseError",
    "MissingRegionError",
]


class BTEntryParser:
    """
    Parse bosworthtoller.com entry pages into :class:`BTEntry` models.

    Stateless and free of I/O: each call takes page text and builds its own
    per-page readers, so one instance can be shared.

    Keyword Args:
        abbreviations: Bosworth-Toller's abbreviations list.
        source_languages: The language of the works it cites. With both,
            an example without a language tag is converted to macrons only
            when nothing in its text marks it as not Old English; without
            them every untagged example is converted.
        ge_lexicon: The ``ge-`` + long-vowel stems of the data file. A word
            ``ge`` + ``á``/``ó`` is read as the prefix and a long vowel when
            it matches one of these or a ``ge-`` form of the same entry;
            otherwise as the diphthong.

    """

    #: Reads the regions ``resolve`` compares. Stateless, so shared.
    _regions = RegionReader()

    #: Spells Old English text with macrons when no ``ge-`` stems are known.
    _orthography = OEOrthography()

    #: Reads the ``ge-`` stems of one entry's forms. Stateless, so shared.
    _ge_collector = GeStemCollector()

    def __init__(
        self,
        *,
        abbreviations: AbbreviationIndex | None = None,
        source_languages: SourceLanguageClassifier | None = None,
        ge_lexicon: GePrefixLexicon | None = None,
    ) -> None:
        """
        Build the untagged-example rule when both services are given.

        Keyword Args:
            abbreviations: The abbreviations list, or ``None``.
            source_languages: The source-language classifier, or ``None``.
            ge_lexicon: The data file's ``ge-`` stems, or ``None`` for the
                entry's own evidence only.

        """
        #: The data file's ``ge-`` stems, or ``None``.
        self._ge_lexicon = ge_lexicon
        #: Decides whether an untagged example is Old English, or ``None``.
        self._untagged = (
            UntaggedExampleRule(abbreviations, source_languages)
            if abbreviations is not None and source_languages is not None
            else None
        )

    def regions(self, document: str) -> BTRegions | None:
        """
        Read the preview, examples and search text `resolve` compares.

        Needs no headword or body, so minimal test pages work.

        Args:
            document: The page text.

        Returns:
            The three regions, or ``None`` when the page lacks one.

        """
        return self._regions.read(document)

    def parse(self, document: str, entry_id: str) -> BTEntry:
        """
        Parse one entry page.

        Args:
            document: The page text.
            entry_id: The six-digit entry id (the URL path or cache stem).

        Returns:
            The parsed entry.

        Raises:
            BTParseError: If the text is not an entry page, or lacks the
                headword or the body.

        """
        try:
            root = html.fromstring(document)
        except (etree.ParserError, etree.XMLSyntaxError, ValueError) as exc:
            msg = f"entry {entry_id}: not an HTML page"
            raise BTParseError(msg) from exc
        warnings: list[str] = []
        orthography = self._orthography_for(root, entry_id)
        meta = MetadataReader(root, entry_id, warnings, orthography)
        headword = meta.headword()
        body = meta.body()
        senses = SenseReader(warnings, orthography, untagged=self._untagged).read(
            body
        )
        linked, similar = meta.cross_references()
        meta.warn_unknown_sections()
        previous, following = meta.navigation()
        return BTEntry(
            entry_id=entry_id,
            headword=headword,
            categories=meta.categories(),
            grammar=meta.grammar(),
            wright=meta.wright(),
            etymology=meta.etymology(),
            derived_forms=meta.derived_forms(),
            linked=linked,
            similar=similar,
            dictionary_links=meta.dictionary_links(),
            information=meta.information(),
            previous=previous,
            next=following,
            preface=meta.preface(body),
            senses=senses,
            regions=self._regions.read(document),
            warnings=warnings,
        )

    def _orthography_for(self, root: html.HtmlElement, entry_id: str) -> OEOrthography:
        """
        Make the converter for one page, with its ``ge-`` stem evidence.

        Args:
            root: The parsed page.
            entry_id: The entry id.

        Returns:
            The shared converter when no ``ge-`` stem is known, else one
            bound to the entry's own stems and then the data file's.

        """
        forms = MetadataReader(root, entry_id, []).oe_forms()
        stems = dict(self._ge_collector.collect(forms))
        if self._ge_lexicon is not None:
            for stem, evidence in self._ge_lexicon.stems.items():
                stems.setdefault(stem, evidence)
        if not stems:
            return self._orthography
        return self._orthography.with_ge_stems(stems)
