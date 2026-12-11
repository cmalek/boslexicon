"""
Read everything on an entry page except the sense tree: header, grammar,
etymology, cross references, information and navigation.
"""

from __future__ import annotations

from lxml import etree, html

from ..models.bt_entry import (
    BTEntryRef,
    BTEtymology,
    BTEtymologyItem,
    BTGrammar,
    BTInformation,
    BTLink,
    BTVariant,
    BTWordCategory,
)
from .bt_markup import (
    BODY_WRAPPER,
    BTParseError,
    class_tokens,
    collapsed_text,
    has_class,
)
from .oe_orthography import OEOrthography

#: XPath filter keeping only elements outside the body's unclassed wrapper
#: div, where senses and their embedded boxes live.
OUTSIDE_WRAPPER = (
    "[not(ancestor::div[not(@class)]"
    "[parent::section[contains(@class,'btd--entry-body')]])]"
)

#: Section classes that may sit in the two-column area beside the body.
SIDE_SECTIONS: frozenset[str] = frozenset(
    {
        "btd--entry-etymology",
        "btd--entry-derived-forms",
        "btd--entry-linked",
        "btd--entry-grammar-box",
        "btd--entry-grammar",
    }
)


class MetadataReader:
    """
    Read the parts of one entry page that are not senses.

    Args:
        root: The parsed document root.
        entry_id: The six-digit entry id.
        warnings: The page's warnings list, shared with the other readers.
        orthography: Spells the Old English fields with macrons. These are
            the headword, the grammar line outside its brackets, its variants,
            the derived forms and the linked and similar headwords. Everything
            else (categories, etymology, dictionary links, information and
            the Wright section numbers) is not Old English text and is kept
            as the page has it.

    """

    def __init__(
        self,
        root: html.HtmlElement,
        entry_id: str,
        warnings: list[str],
        orthography: OEOrthography | None = None,
    ) -> None:
        """
        Hold the parsed tree and entry id for one page.

        Args:
            root: The parsed document root.
            entry_id: The six-digit entry id.
            warnings: The list to append unrecognised elements to.
            orthography: The macron converter; a default one when ``None``.

        """
        #: The document root.
        self._root = root
        #: The entry id given by the caller.
        self._entry_id = entry_id
        #: Unrecognised elements, as ``tag.class``.
        self._warnings = warnings
        #: Converts Old English text from acutes to macrons.
        self._oe = orthography or OEOrthography()

    def _first(self, tag: str, name: str) -> html.HtmlElement | None:
        """
        Find the first element with a tag and class.

        Args:
            tag: The tag name.
            name: One class token.

        Returns:
            The element, or ``None``.

        """
        found = self._root.xpath(f"//{tag}[{has_class(name)}]")
        return found[0] if found else None

    def headword(self) -> str:
        """
        Read the headword.

        Raises:
            BTParseError: The headword is missing or empty.

        Returns:
            The headword text.

        """
        element = self._first("h1", "btd--entry-headword")
        if element is None or not collapsed_text(element):
            msg = f"entry {self._entry_id}: no headword"
            raise BTParseError(msg)
        return self._oe.to_macrons(collapsed_text(element))

    def categories(self) -> list[BTWordCategory]:
        """
        Read the word categories.

        Returns:
            One category per list item; empty when the list is empty or absent.

        """
        listing = self._first("ul", "btd--entry-word-categories")
        if listing is None:
            return []
        categories = []
        for item in listing.xpath("./li"):
            detail_class = has_class("btd--entry-word-category-detail")
            detail_spans = item.xpath(f".//span[{detail_class}]")
            detail = collapsed_text(detail_spans[0]) if detail_spans else None
            strong = item.xpath("./strong")
            pos = collapsed_text(strong[0] if strong else item)
            if pos:
                categories.append(BTWordCategory(pos=pos, detail=detail))
        return categories

    def grammar(self) -> BTGrammar | None:
        """
        Read the entry's grammar box, ignoring boxes embedded in senses.

        Returns:
            The grammar, or ``None`` when the page has none.

        """
        found = self._root.xpath(
            f"//section[{has_class('btd--entry-grammar')}]{OUTSIDE_WRAPPER}"
        )
        if not found:
            return None
        box = found[0]
        variants = [
            BTVariant(
                text=self._oe.to_macrons(collapsed_text(span)),
                full=self._oe.to_macrons(span.get("data-full") or ""),
            )
            for span in box.xpath(f".//span[{has_class('variant')}]")
        ]
        text = self._oe.to_macrons_outside_brackets(collapsed_text(box))
        return BTGrammar(text=text, variants=variants)

    def wright(self) -> list[BTLink]:
        """
        Read the Wright grammar links.

        Returns:
            One link per anchor in the section titled for Wright's grammar.

        """
        links = self._root.xpath(
            "//section[contains(div[@class='btd--entry-section-title'], "
            '"Wright")]//a[@href]'
        )
        return [BTLink(name=collapsed_text(a), url=a.get("href")) for a in links]

    def etymology(self) -> BTEtymology | None:
        """
        Read the entry's etymology, ignoring ones embedded in senses.

        Returns:
            The etymology, or ``None`` when the page has none.

        """
        sections = self._root.xpath(
            f"//section[{has_class('btd--entry-etymology')}]{OUTSIDE_WRAPPER}"
        )
        if not sections:
            return None
        items = []
        for section in sections:
            for div in section.xpath(
                f".//div[{has_class('btd--entry-etymology-item')}]"
            ):
                src = has_class("btd--entry-etymology-source")
                items.append(
                    BTEtymologyItem(
                        sources=[
                            collapsed_text(e) for e in div.xpath(f".//span[{src}]")
                        ],
                        forms=[
                            collapsed_text(e)
                            for e in div.xpath(f".//span[{has_class('cognate')}]")
                        ],
                    )
                )
        text = " ".join(collapsed_text(s) for s in sections)
        return BTEtymology(text=text, items=items)

    def derived_forms(self) -> list[str]:
        """
        Read the derived forms.

        Returns:
            The text of each derived form.

        """
        spans = self._root.xpath(
            f"//span[{has_class('btd--entry-derived-form')}]"
        )
        return [self._oe.to_macrons(collapsed_text(span)) for span in spans]

    def oe_forms(self) -> list[str]:
        """
        Read the entry's Old English forms as the page prints them.

        Returns:
            Unconverted, in page order: the headword, each grammar variant's
            full form and text, the derived forms, and the linked and similar
            headwords. The evidence for reading ``ge`` + acuted vowel.

        """
        variant = has_class("variant")
        derived = has_class("btd--entry-derived-form")
        linked = has_class("btd--entry-linked")
        headword = has_class("btd--entry-headword")
        forms = [collapsed_text(e) for e in self._root.xpath(f"//h1[{headword}]")]
        for span in self._root.xpath(f"//span[{variant}]"):
            forms += [span.get("data-full") or "", collapsed_text(span)]
        forms += [collapsed_text(e) for e in self._root.xpath(f"//span[{derived}]")]
        forms += [
            collapsed_text(a) for a in self._root.xpath(f"//section[{linked}]//a")
        ]
        return forms

    def _entry_ref(self, href: str, headword: str | None) -> BTEntryRef | None:
        """
        Build a reference to another entry from a link.

        Args:
            href: The link target, such as ``/49045``.
            headword: The link text, or ``None``.

        Returns:
            The reference with a six-digit id, or ``None`` when the target is not an
            entry path.

        """
        path = href.split("#", 1)[0].split("?", 1)[0]
        tail = path.rstrip("/").rsplit("/", 1)[-1]
        if not tail.isdigit():
            return None
        spelled = self._oe.to_macrons(headword) if headword else None
        return BTEntryRef(entry_id=tail.zfill(6), headword=spelled or None)

    def cross_references(self) -> tuple[list[BTEntryRef], list[BTEntryRef]]:
        """
        Read the linked and similar entries.

        Side Effects:
            Appends a warning for a linked section with neither title position.

        Returns:
            The linked entries and the similar entries.

        """
        linked: list[BTEntryRef] = []
        similar: list[BTEntryRef] = []
        title = f"div[{has_class('btd--entry-section-title')}]"
        found = self._root.xpath(
            f"//section[{has_class('btd--entry-linked')}]{OUTSIDE_WRAPPER}"
        )
        for section in found:
            if section.xpath(f"./{title}"):
                target = linked
            elif section.xpath(f"./preceding-sibling::*[1][self::{title}]"):
                target = similar
            else:
                self._warnings.append("section.btd--entry-linked")
                continue
            for anchor in section.xpath(".//a[@href]"):
                ref = self._entry_ref(anchor.get("href"), collapsed_text(anchor))
                if ref is not None:
                    target.append(ref)
        return linked, similar

    def dictionary_links(self) -> list[BTLink]:
        """
        Read the links to other dictionaries.

        Returns:
            One link per ``btd--entry-database-link`` anchor.

        """
        anchors = self._root.xpath(
            f"//a[{has_class('btd--entry-database-link')}]"
        )
        return [
            BTLink(name=collapsed_text(a), url=a.get("href") or "") for a in anchors
        ]

    def information(self) -> BTInformation | None:
        """
        Read the entry information box.

        Returns:
            The information, or ``None`` when the box is absent.

        """
        box = self._first("section", "btd--entry-information")
        if box is None:
            return None
        paragraphs = box.xpath(".//p")
        checked = box.xpath(".//strong[contains(., 'Checked')]")
        images = box.xpath(f".//div[{has_class('btd--image-pin-pan')}]//img")
        return BTInformation(
            citation=collapsed_text(paragraphs[0]) if paragraphs else None,
            checked=" ".join((checked[0].tail or "").split()) or None
            if checked
            else None,
            scanned_page=images[0].get("src") if images else None,
        )

    def navigation(self) -> tuple[BTEntryRef | None, BTEntryRef | None]:
        """
        Read the previous and next entry links.

        Returns:
            The previous and next references; either may be ``None``.

        """
        nav = self._first("div", "btd--entry-navigation")
        if nav is None:
            return None, None
        cells = nav.xpath("./div")
        if not cells:
            return None, None

        def ref(cell: html.HtmlElement) -> BTEntryRef | None:
            for anchor in cell.xpath("./a[@href]"):
                found = self._entry_ref(anchor.get("href"), None)
                if found is not None:
                    return found
            return None

        previous = ref(cells[0])
        following = ref(cells[-1]) if len(cells) > 1 else None
        return previous, following

    def warn_unknown_sections(self) -> None:
        """
        Record sections beside the body that no reader handles.

        Side Effects:
            Appends ``section.<class>`` to the page warnings.

        """
        area = has_class("btd--two-columns-md-gap")
        for node in self._root.xpath(f"//div[{area}]//section"):
            tokens = class_tokens(node)
            if not tokens & SIDE_SECTIONS:
                self._warnings.append(f"section.{' '.join(sorted(tokens))}")

    def preface(self, body: html.HtmlElement) -> str | None:
        """
        Read the loose text after the leading ``<?xml?>`` comment.

        Args:
            body: The ``section.btd--entry-body`` element.

        Returns:
            The collapsed text, or ``None`` when blank.

        """
        wrapper = body.xpath(BODY_WRAPPER)
        if not wrapper or not len(wrapper[0]):
            return None
        first = wrapper[0][0]
        if first.tag is not etree.Comment:
            return None
        return " ".join((first.tail or "").split()) or None

    def body(self) -> html.HtmlElement:
        """
        Find the entry body.

        Raises:
            BTParseError: The page has no ``section.btd--entry-body``.

        Returns:
            The body element.

        """
        found = self._first("section", "btd--entry-body")
        if found is None:
            msg = f"entry {self._entry_id}: no body"
            raise BTParseError(msg)
        return found
