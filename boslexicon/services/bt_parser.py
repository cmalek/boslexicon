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
from .oe_orthography import OEOrthography
from .untagged_examples import UntaggedExampleRule

if TYPE_CHECKING:
    from .abbreviation_index import AbbreviationIndex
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

    """

    #: Reads the regions ``resolve`` compares. Stateless, so shared.
    _regions = RegionReader()

    #: Spells Old English text with macrons. Stateless, so shared.
    _orthography = OEOrthography()

    def __init__(
        self,
        *,
        abbreviations: AbbreviationIndex | None = None,
        source_languages: SourceLanguageClassifier | None = None,
    ) -> None:
        """
        Build the untagged-example rule when both services are given.

        Keyword Args:
            abbreviations: The abbreviations list, or ``None``.
            source_languages: The source-language classifier, or ``None``.

        """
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
        meta = MetadataReader(root, entry_id, warnings, self._orthography)
        headword = meta.headword()
        body = meta.body()
        senses = SenseReader(
            warnings, self._orthography, untagged=self._untagged
        ).read(body)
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
