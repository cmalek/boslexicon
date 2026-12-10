"""
Parse a bosworthtoller.com entry page into a :class:`BTEntry`.

The parser takes page text and an entry id and does no I/O.
"""

from __future__ import annotations

from lxml import etree, html

from ..models.bt_entry import BTEntry, BTWordCategory


class BTParseError(ValueError):
    """The text is not an entry page, or lacks its headword or body."""


def _has_class(name: str) -> str:
    """
    Build an XPath predicate matching one whole class token.

    Args:
        name: The class token, such as ``btd--entry-headword``.

    Returns:
        The predicate, to be placed in ``[...]``.

    """
    return f"contains(concat(' ', normalize-space(@class), ' '), ' {name} ')"


def _text(element: html.HtmlElement) -> str:
    """
    Return an element's text with whitespace collapsed to single spaces.

    Args:
        element: The element to read.

    Returns:
        The collapsed text.

    """
    return " ".join(element.text_content().split())


class _PageParser:
    """
    Parse one document. Holds the tree and the warnings for that page.

    Args:
        root: The parsed document root.
        entry_id: The six-digit entry id.

    """

    def __init__(self, root: html.HtmlElement, entry_id: str) -> None:
        #: The document root.
        self._root = root
        #: The entry id given by the caller.
        self._entry_id = entry_id
        #: Unrecognised elements, as ``tag.class``.
        self._warnings: list[str] = []

    def _first(self, tag: str, name: str) -> html.HtmlElement | None:
        found = self._root.xpath(f"//{tag}[{_has_class(name)}]")
        return found[0] if found else None

    def _headword(self) -> str:
        element = self._first("h1", "btd--entry-headword")
        if element is None or not _text(element):
            msg = f"entry {self._entry_id}: no headword"
            raise BTParseError(msg)
        return _text(element)

    def _categories(self) -> list[BTWordCategory]:
        listing = self._first("ul", "btd--entry-word-categories")
        if listing is None:
            return []
        categories = []
        for item in listing.xpath("./li"):
            detail_class = _has_class("btd--entry-word-category-detail")
            detail_spans = item.xpath(f".//span[{detail_class}]")
            detail = _text(detail_spans[0]) if detail_spans else None
            strong = item.xpath("./strong")
            if strong:
                pos = _text(strong[0])
            else:
                pos = _text(item)
            if pos:
                categories.append(BTWordCategory(pos=pos, detail=detail))
        return categories

    def parse(self) -> BTEntry:
        """
        Build the entry.

        Returns:
            The parsed entry.

        Raises:
            BTParseError: If the headword or the body is missing.

        """
        headword = self._headword()
        if self._first("section", "btd--entry-body") is None:
            msg = f"entry {self._entry_id}: no body"
            raise BTParseError(msg)
        return BTEntry(
            entry_id=self._entry_id,
            headword=headword,
            categories=self._categories(),
            warnings=self._warnings,
        )


class BTEntryParser:
    """
    Parse entry pages. Stateless: each call builds its own page parser.

    """

    def parse(self, document: str, entry_id: str) -> BTEntry:
        """
        Parse one entry page.

        Args:
            document: The page text.
            entry_id: The six-digit entry id (the URL path or cache stem).

        Returns:
            The parsed entry.

        Raises:
            BTParseError: If the text is not an entry page.

        """
        try:
            root = html.fromstring(document)
        except (etree.ParserError, etree.XMLSyntaxError, ValueError) as exc:
            msg = f"entry {entry_id}: not an HTML page"
            raise BTParseError(msg) from exc
        return _PageParser(root, entry_id).parse()

