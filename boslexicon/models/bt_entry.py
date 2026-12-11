"""
Typed model of one bosworthtoller.com entry page.

The models copy the page faithfully, with one change: Old English text is
spelled with macrons, not the site's acutes, and a long diphthong takes its
mark on the first vowel (``eá`` becomes ``ēa``). Printed sense labels stay
verbatim strings and nothing else is normalized.

Old English fields (converted): ``BTEntry.headword``; ``BTGrammar.text`` outside
its square brackets and ``BTVariant.text`` and ``full``; ``derived_forms``;
``BTEntryRef.headword`` in ``linked`` and ``similar``; the ``citation`` and
``linked`` runs and the ``grammar`` runs (outside brackets) of every
:class:`BTInline`; and the ``plain`` runs of ``BTExample.original`` when
``original_lang`` is ``oen``, or ``None`` (the site omits the tag on some Old
English quotations, so an untagged example is read as Old English unless a
foreign-language label or an attribution to a work that is not Old English
says otherwise; the abbreviations of its attributions keep their spelling).

Everything else keeps the page's spelling: ``BTEtymology`` and ``etymology``,
``equivalent``, ``cognate`` and ``reference`` runs, definition prose,
translations, references, the information box, categories, dictionary links,
Wright links, the preface, and the examples tagged with another language
(except their ``citation`` and ``linked`` runs). The raw page stays in the
cache.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

#: A site entry id as the cache and the ledger spell it: six ASCII digits.
ENTRY_ID_PATTERN = re.compile(r"[0-9]{6}")


def is_entry_id(text: str) -> bool:
    """
    Tell whether `text` is a six-digit entry id, safe to use as a file name.

    Args:
        text: A candidate id, such as a ledger row's entry id.

    Returns:
        ``True`` only for exactly six ASCII digits.

    """
    return ENTRY_ID_PATTERN.fullmatch(text) is not None


class _Frozen(BaseModel):
    """Base for every entry model: immutable once built."""

    #: Pydantic settings: instances cannot be changed after construction.
    model_config = ConfigDict(frozen=True)


class BTInline(_Frozen):
    """A run of text with the kind of span it came from."""

    #: The text of the run, whitespace collapsed.
    text: str
    #: ``plain`` text; an ``equivalent``, ``cognate`` or ``citation`` span;
    #: or a box embedded in running text: ``grammar``, ``etymology``,
    #: ``linked`` (a cross-reference note) or ``reference`` (a citation list).
    kind: Literal[
        "plain",
        "equivalent",
        "cognate",
        "citation",
        "grammar",
        "etymology",
        "linked",
        "reference",
    ] = "plain"


class BTExample(_Frozen):
    """One example under a sense."""

    #: The original-language text as inline segments.
    original: list[BTInline] = Field(default_factory=list)
    #: The language tag of the original, or ``None`` when the page gives none.
    original_lang: str | None = None
    #: The translation, when the page gives one.
    translation: str | None = None
    #: Citations for the example, one string per reference.
    references: list[str] = Field(default_factory=list)


class BTSense(_Frozen):
    """One sense, possibly with child senses."""

    #: The printed label (``I.``, ``a.``, ``¶.``), verbatim.
    label: str
    #: The definition as inline segments.
    definition: list[BTInline] = Field(default_factory=list)
    #: Examples listed under this sense.
    examples: list[BTExample] = Field(default_factory=list)
    #: Text and boxes that follow the first example list or child sense,
    #: outside any of them, in page order.
    trailing: list[BTInline] = Field(default_factory=list)
    #: Nested senses.
    children: list[BTSense] = Field(default_factory=list)


class BTWordCategory(_Frozen):
    """A part of speech with its optional bracketed detail."""

    #: The part of speech (or, on some pages, a notice sentence).
    pos: str
    #: The detail inside the brackets, such as ``masculine``.
    detail: str | None = None


class BTVariant(_Frozen):
    """A variant ending in a grammar box with its full form."""

    #: The variant as printed.
    text: str
    #: The full form from the span's ``data-full`` attribute.
    full: str


class BTGrammar(_Frozen):
    """The grammar box of an entry."""

    #: The box text, whitespace collapsed.
    text: str
    #: Variants found in the text.
    variants: list[BTVariant] = Field(default_factory=list)


class BTLink(_Frozen):
    """A named link."""

    #: The link text.
    name: str
    #: The href as printed.
    url: str


class BTEntryRef(_Frozen):
    """A reference to another entry."""

    #: The six-digit entry id.
    entry_id: str
    #: The headword when the link text gives one.
    headword: str | None = None


class BTEtymologyItem(_Frozen):
    """One structured etymology item."""

    #: Source-language labels.
    sources: list[str] = Field(default_factory=list)
    #: Cognate forms.
    forms: list[str] = Field(default_factory=list)


class BTEtymology(_Frozen):
    """The etymology of an entry."""

    #: The section text, whitespace collapsed.
    text: str
    #: Structured items, empty for plain-text etymologies.
    items: list[BTEtymologyItem] = Field(default_factory=list)


class BTInformation(_Frozen):
    """The entry information box."""

    #: The citation paragraph.
    citation: str | None = None
    #: The ``Checked`` value.
    checked: str | None = None
    #: The scanned page image path.
    scanned_page: str | None = None


class BTRegions(_Frozen):
    """The three text regions ``resolve`` compares."""

    #: Preview text from the page payload.
    preview: str
    #: Examples markup region.
    examples: str
    #: Search text from the page payload.
    search: str


class BTEntry(_Frozen):
    """A whole parsed entry page."""

    #: The six-digit entry id.
    entry_id: str
    #: The headword.
    headword: str
    #: Word categories.
    categories: list[BTWordCategory] = Field(default_factory=list)
    #: The grammar box.
    grammar: BTGrammar | None = None
    #: Wright grammar links.
    wright: list[BTLink] = Field(default_factory=list)
    #: Loose preface text such as ``Add:``.
    preface: str | None = None
    #: Top-level senses.
    senses: list[BTSense] = Field(default_factory=list)
    #: The etymology.
    etymology: BTEtymology | None = None
    #: Derived forms.
    derived_forms: list[str] = Field(default_factory=list)
    #: Linked entries.
    linked: list[BTEntryRef] = Field(default_factory=list)
    #: Similar entries.
    similar: list[BTEntryRef] = Field(default_factory=list)
    #: Links to other dictionaries.
    dictionary_links: list[BTLink] = Field(default_factory=list)
    #: The information box.
    information: BTInformation | None = None
    #: The previous entry (id only).
    previous: BTEntryRef | None = None
    #: The next entry (id only).
    next: BTEntryRef | None = None
    #: The regions `resolve` reads, ``None`` when the page lacks them.
    regions: BTRegions | None = None
    #: Elements the parser did not recognise, as ``tag.class``.
    warnings: list[str] = Field(default_factory=list)


BTSense.model_rebuild()
