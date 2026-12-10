"""
Parse a bosworthtoller.com entry page into a :class:`BTEntry`.

The parser takes page text and an entry id and does no I/O.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable

from lxml import etree, html

from ..models.bt_entry import (
    BTEntry,
    BTEntryRef,
    BTEtymology,
    BTEtymologyItem,
    BTExample,
    BTGrammar,
    BTInformation,
    BTInline,
    BTLink,
    BTRegions,
    BTSense,
    BTVariant,
    BTWordCategory,
)

#: Inline span classes that map to a :class:`BTInline` kind.
_SPAN_KINDS: dict[str, str] = {
    "equivalent": "equivalent",
    "cognate": "cognate",
    "citation": "citation",
}

#: Boxes that can sit inside running text: tag, class, inline kind.
_EMBEDDED: tuple[tuple[str, str, str], ...] = (
    ("section", "btd--entry-grammar-box", "grammar"),
    ("section", "btd--entry-etymology", "etymology"),
    ("section", "btd--entry-linked", "linked"),
    ("ul", "btd--entry-sense-references", "reference"),
)

#: XPath filter keeping only elements outside the body's unclassed wrapper
#: div, where senses and their embedded boxes live.
_OUTSIDE_WRAPPER = (
    "[not(ancestor::div[not(@class)]"
    "[parent::section[contains(@class,'btd--entry-body')]])]"
)

#: Formatting tags whose text is kept without a warning.
PLAIN_TAGS: frozenset[str] = frozenset({"b", "i", "u", "sup", "sub", "br", "em", "strong"})

#: ``btd--`` classes the parser reads.
MAPPED_CLASSES: frozenset[str] = frozenset(
    {
        "btd--entry-body",
        "btd--entry-database-link",
        "btd--entry-definition",
        "btd--entry-derived-form",
        "btd--entry-derived-forms",
        "btd--entry-etymology",
        "btd--entry-etymology-item",
        "btd--entry-etymology-source",
        "btd--entry-examples-button-container",
        "btd--entry-grammar",
        "btd--entry-grammar-box",
        "btd--entry-headword",
        "btd--entry-information",
        "btd--entry-linked",
        "btd--entry-navigation",
        "btd--entry-section-title",
        "btd--entry-sense",
        "btd--entry-sense-example",
        "btd--entry-sense-examples",
        "btd--entry-sense-reference",
        "btd--entry-sense-references",
        "btd--entry-word-categories",
        "btd--entry-word-category-detail",
        "btd--image-pin-pan",
        "btd--link",
    }
)

#: ``btd--`` classes inside parsed regions that carry no entry data.
IGNORED_CLASSES: frozenset[str] = frozenset(
    {
        "btd--add-comma",
        "btd--cite-select",
        "btd--entry-button",
        "btd--entry-examples",
        "btd--entry-examples-button",
        "btd--entry-length-ind",
        "btd--entry-mode",
        "btd--input",
        "btd--label-to-select",
        "btd--leader-l",
        "btd--leader-md",
        "btd--margin-left-xs",
        "btd--margin-left-xss",
        "btd--margin-right-xs",
        "btd--margin-right-xss",
        "btd--old-english",
        "btd--select",
        "btd--spacing-md",
        "btd--spacing-no",
        "btd--text-right",
        "btd--two-columns-md-gap",
        "btd--two-columns-mdx-gap",
    }
)

#: Characters that make a loose text run a mere separator between items.
_SEPARATORS = frozenset(":;,. ")


class MissingRegionError(ValueError):
    """A region of the page's script payload or example markup is missing."""


#: Where the ``window.__NUXT__`` SSR-state script starts, and the tag
#: it is embedded in.
_NUXT_MARKER = "window.__NUXT__"
_SCRIPT_CLOSE = "</script>"

#: The two JS object keys read out of that script. Quoted from the
#: spike note's Step 5.
_BODY_MARKER = 'body:"'
_SEARCH_MARKER = 'search:"'

#: The rendered-DOM marker for one example citation. Quoted from the
#: spike note's Step 5.
_EXAMPLE_OPEN = '<li class="btd--entry-sense-example">'

_LI_OPEN_RE = re.compile(r"<li\b", re.IGNORECASE)
_LI_CLOSE_RE = re.compile(r"</li\s*>", re.IGNORECASE)


def _extract_js_string(script: str, value_start: int) -> str:
    """
    The raw (still-escaped) text of a JS double-quoted string literal
    whose content starts at `value_start`, up to its closing quote.

    Raises:
        MissingRegionError: The string is never closed before `script`
            ends.

    """
    i = value_start
    length = len(script)
    while i < length:
        ch = script[i]
        if ch == "\\":
            i += 2
            continue
        if ch == '"':
            return script[value_start:i]
        i += 1
    msg = "Unterminated string literal in the window.__NUXT__ payload."
    raise MissingRegionError(msg)


def _decode_js_string(raw: str) -> str:
    """
    Turn a JS double-quoted string literal's raw (still-escaped) inner
    text into real text.

    JS escapes this payload actually uses (``\\uXXXX``, ``\\"``,
    ``\\n``, ``\\\\``) are also valid JSON escapes, so re-quoting and
    decoding as JSON is exact.
    """
    return json.loads(f'"{raw}"')


def _nuxt_script(document: str) -> str:
    """The ``<script>`` tag's content starting at ``window.__NUXT__``."""
    start = document.find(_NUXT_MARKER)
    if start == -1:
        msg = "No window.__NUXT__ payload in the document."
        raise MissingRegionError(msg)
    end = document.find(_SCRIPT_CLOSE, start)
    if end == -1:
        end = len(document)
    return document[start:end]


def _first_js_value(script: str, marker: str) -> str:
    """The decoded value of the first ``marker`` key in `script`."""
    at = script.find(marker)
    if at == -1:
        msg = f"No {marker!r} marker in the window.__NUXT__ payload."
        raise MissingRegionError(msg)
    raw = _extract_js_string(script, at + len(marker))
    return _decode_js_string(raw)


def _examples_region(document: str) -> str:
    """
    Every ``btd--entry-sense-example`` element's raw HTML, in document
    order, joined by a newline.

    A nested ``<li>`` (a reference, inside one example) is tracked by
    depth, so an example's own closing ``</li>`` is found even when a
    nested ``<li>...</li>`` closes first.

    Raises:
        MissingRegionError: No such element is in `document`, or one is
            never closed.

    """
    pieces: list[str] = []
    search_from = 0
    while True:
        start = document.find(_EXAMPLE_OPEN, search_from)
        if start == -1:
            break
        pos = start + len(_EXAMPLE_OPEN)
        depth = 1
        while depth > 0:
            next_open = _LI_OPEN_RE.search(document, pos)
            next_close = _LI_CLOSE_RE.search(document, pos)
            if next_close is None:
                msg = "An examples <li> is never closed."
                raise MissingRegionError(msg)
            if next_open is not None and next_open.start() < next_close.start():
                depth += 1
                pos = next_open.end()
            else:
                depth -= 1
                pos = next_close.end()
        pieces.append(document[start:pos])
        search_from = pos
    if not pieces:
        msg = "No btd--entry-sense-example elements in the document."
        raise MissingRegionError(msg)
    return "\n".join(pieces)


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

    def _tokens(self, element: html.HtmlElement) -> set[str]:
        return set((element.get("class") or "").split())

    def _is(self, element: html.HtmlElement, tag: str, name: str) -> bool:
        return element.tag == tag and name in self._tokens(element)

    def _add_text(
        self,
        out: list[BTInline],
        text: str | None,
        *,
        drop_separators: bool,
    ) -> None:
        collapsed = " ".join((text or "").split())
        if not collapsed:
            return
        if drop_separators and set(collapsed) <= _SEPARATORS:
            return
        out.append(BTInline(text=collapsed))

    def _add_node(self, out: list[BTInline], node: html.HtmlElement) -> None:
        if not isinstance(node.tag, str):
            return
        if self._is(node, "div", "btd--entry-definition"):
            out.extend(self._collect(node))
            return
        kinds = [_SPAN_KINDS[t] for t in self._tokens(node) if t in _SPAN_KINDS]
        if kinds:
            if _text(node):
                out.append(BTInline(text=_text(node), kind=kinds[0]))  # type: ignore[arg-type]
            return
        if self._add_box(out, node):
            return
        if self._is(node, "div", "btd--entry-section-title"):
            self._add_text(out, _text(node), drop_separators=False)
            return
        if node.tag not in PLAIN_TAGS or self._tokens(node):
            label = f"{node.tag}.{' '.join(sorted(self._tokens(node)))}"
            self._warnings.append(label)
        self._add_text(out, node.text_content(), drop_separators=False)

    def _add_box(self, out: list[BTInline], node: html.HtmlElement) -> bool:
        """Add a box embedded in running text as one inline. True if it was."""
        for tag, name, kind in _EMBEDDED:
            if self._is(node, tag, name):
                title = _has_class("btd--entry-section-title")
                words = node.xpath(f".//text()[not(ancestor::div[{title}])]")
                text = " ".join(" ".join(words).split())
                if text:
                    out.append(BTInline(text=text, kind=kind))  # type: ignore[arg-type]
                return True
        return False

    def _collect(
        self,
        element: html.HtmlElement,
        *,
        stop: Callable[[html.HtmlElement], bool] | None = None,
        drop_separators: bool = False,
    ) -> list[BTInline]:
        out: list[BTInline] = []
        self._add_text(out, element.text, drop_separators=drop_separators)
        for child in element:
            if stop is not None and stop(child):
                break
            self._add_node(out, child)
            self._add_text(out, child.tail, drop_separators=drop_separators)
        return out

    def _is_sense(self, element: html.HtmlElement) -> bool:
        return self._is(element, "section", "btd--entry-sense")

    def _ends_definition(self, child: html.HtmlElement) -> bool:
        return (
            self._is_sense(child)
            or self._is(child, "ul", "btd--entry-sense-examples")
            or self._is(child, "div", "btd--entry-examples-button-container")
        )

    def _references(self, listing: html.HtmlElement) -> list[str]:
        """
        Read a reference list.

        Each ``li`` is one reference. Loose text after an ``li`` that is more
        than a separator continues that reference; loose text before the first
        ``li``, or in a list with none, is a reference of its own.
        """
        refs: list[str] = []

        def add(text: str | None, *, join: bool) -> None:
            collapsed = " ".join((text or "").split())
            if not collapsed or set(collapsed) <= _SEPARATORS:
                return
            if join and refs:
                refs[-1] = f"{refs[-1]} {collapsed}"
            else:
                refs.append(collapsed)

        add(listing.text, join=False)
        for child in listing:
            if self._is(child, "li", "btd--entry-sense-reference"):
                add(_text(child), join=False)
                add(child.tail, join=True)
            else:
                add(child.text_content() if isinstance(child.tag, str) else "", join=bool(refs))
                add(child.tail, join=True)
        return refs

    def _example(self, item: html.HtmlElement) -> BTExample:
        original: list[BTInline] = []
        translations: list[str] = []
        references: list[str] = []
        lang: str | None = None
        self._add_text(original, item.text, drop_separators=True)
        for child in item:
            if self._is(child, "p", "original"):
                original.extend(self._collect(child))
                lang = lang or child.get("lang")
            elif self._is(child, "p", "translation"):
                translations.append(_text(child))
            elif self._is(child, "ul", "btd--entry-sense-references"):
                references.extend(self._references(child))
            else:
                self._add_node(original, child)
            self._add_text(original, child.tail, drop_separators=True)
        return BTExample(
            original=original,
            original_lang=lang,
            translation=" ".join(translations) or None,
            references=references,
        )

    def _runs(
        self, sense: html.HtmlElement
    ) -> tuple[list[BTInline], list[BTInline]]:
        """Split a sense's own text into definition and trailing runs."""
        definition: list[BTInline] = []
        trailing: list[BTInline] = []
        self._add_text(definition, sense.text, drop_separators=True)
        target = definition
        for child in sense:
            if self._ends_definition(child):
                target = trailing
            else:
                self._add_node(target, child)
            self._add_text(target, child.tail, drop_separators=True)
        return definition, trailing

    def _examples(self, parent: html.HtmlElement) -> list[BTExample]:
        """Read the examples of every example list directly under `parent`."""
        out: list[BTExample] = []
        for listing in parent.xpath(
            f"./ul[{_has_class('btd--entry-sense-examples')}]"
        ):
            out.extend(self._list_examples(listing))
        return out

    def _list_examples(self, listing: html.HtmlElement) -> list[BTExample]:
        """
        Read one example list.

        Loose text between examples becomes an example of its own, so it is
        not lost. A list nested in a list (malformed pages) is read in place.
        """
        out: list[BTExample] = []

        def loose(text: str | None) -> None:
            inline: list[BTInline] = []
            self._add_text(inline, text, drop_separators=True)
            if inline:
                out.append(BTExample(original=inline))

        loose(listing.text)
        for child in listing:
            if self._is(child, "li", "btd--entry-sense-example"):
                out.append(self._example(child))
            elif self._is(child, "ul", "btd--entry-sense-examples"):
                out.extend(self._list_examples(child))
            elif not self._ends_definition(child):
                node: list[BTInline] = []
                self._add_node(node, child)
                if node:
                    out.append(BTExample(original=node))
            loose(child.tail)
        return out

    def _senses(self, parents: list[html.HtmlElement]) -> list[BTSense]:
        senses = []
        child_path = f"./section[{_has_class('btd--entry-sense')}]"
        for sense in parents:
            definition, trailing = self._runs(sense)
            senses.append(
                BTSense(
                    label=sense.get("data-num") or "",
                    definition=definition,
                    examples=self._examples(sense),
                    trailing=trailing,
                    children=self._senses(sense.xpath(child_path)),
                )
            )
        return senses

    def _entry_level(self, wrapper: html.HtmlElement) -> BTSense | None:
        """Content outside any sense section, as one unlabelled sense."""
        out: list[BTInline] = []
        loose: list[BTExample] = []
        self._add_text(out, wrapper.text, drop_separators=True)
        for position, child in enumerate(wrapper):
            if position == 0 and child.tag is etree.Comment:
                continue  # its tail is the preface
            if self._is(child, "li", "btd--entry-sense-example"):
                loose.append(self._example(child))
            elif not (self._is_sense(child) or self._ends_definition(child)):
                self._add_node(out, child)
            self._add_text(out, child.tail, drop_separators=True)
        examples = self._examples(wrapper) + loose
        if not out and not examples:
            return None
        return BTSense(label="", definition=out, examples=examples, children=[])

    def _grammar(self) -> BTGrammar | None:
        found = self._root.xpath(
            f"//section[{_has_class('btd--entry-grammar')}]{_OUTSIDE_WRAPPER}"
        )
        if not found:
            return None
        box = found[0]
        variants = [
            BTVariant(text=_text(span), full=span.get("data-full") or "")
            for span in box.xpath(f".//span[{_has_class('variant')}]")
        ]
        return BTGrammar(text=_text(box), variants=variants)

    def _wright(self) -> list[BTLink]:
        links = self._root.xpath(
            "//section[contains(div[@class='btd--entry-section-title'], "
            "\"Wright\")]//a[@href]"
        )
        return [BTLink(name=_text(a), url=a.get("href")) for a in links]

    def _etymology(self) -> BTEtymology | None:
        sections = self._root.xpath(
            f"//section[{_has_class('btd--entry-etymology')}]{_OUTSIDE_WRAPPER}"
        )
        if not sections:
            return None
        items = []
        for section in sections:
            for div in section.xpath(
                f".//div[{_has_class('btd--entry-etymology-item')}]"
            ):
                src = _has_class("btd--entry-etymology-source")
                items.append(
                    BTEtymologyItem(
                        sources=[_text(e) for e in div.xpath(f".//span[{src}]")],
                        forms=[
                            _text(e)
                            for e in div.xpath(f".//span[{_has_class('cognate')}]")
                        ],
                    )
                )
        text = " ".join(_text(s) for s in sections)
        return BTEtymology(text=text, items=items)

    def _derived_forms(self) -> list[str]:
        spans = self._root.xpath(
            f"//span[{_has_class('btd--entry-derived-form')}]"
        )
        return [_text(span) for span in spans]

    def _entry_ref(self, href: str, headword: str | None) -> BTEntryRef | None:
        tail = href.split("#")[0].split("?")[0].rstrip("/").rsplit("/", 1)[-1]
        if not tail.isdigit():
            return None
        return BTEntryRef(entry_id=tail.zfill(6), headword=headword or None)

    def _cross_references(self) -> tuple[list[BTEntryRef], list[BTEntryRef]]:
        linked: list[BTEntryRef] = []
        similar: list[BTEntryRef] = []
        title = "div[%s]" % _has_class("btd--entry-section-title")
        found = self._root.xpath(
            f"//section[{_has_class('btd--entry-linked')}]{_OUTSIDE_WRAPPER}"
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
                ref = self._entry_ref(anchor.get("href"), _text(anchor))
                if ref is not None:
                    target.append(ref)
        return linked, similar

    def _dictionary_links(self) -> list[BTLink]:
        anchors = self._root.xpath(
            f"//a[{_has_class('btd--entry-database-link')}]"
        )
        return [BTLink(name=_text(a), url=a.get("href") or "") for a in anchors]

    def _information(self) -> BTInformation | None:
        box = self._first("section", "btd--entry-information")
        if box is None:
            return None
        paragraphs = box.xpath(".//p")
        checked = box.xpath(".//strong[contains(., 'Checked')]")
        images = box.xpath(f".//div[{_has_class('btd--image-pin-pan')}]//img")
        return BTInformation(
            citation=_text(paragraphs[0]) if paragraphs else None,
            checked=" ".join((checked[0].tail or "").split()) or None
            if checked
            else None,
            scanned_page=images[0].get("src") if images else None,
        )

    def _navigation(self) -> tuple[BTEntryRef | None, BTEntryRef | None]:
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

    def _preface(self, body: html.HtmlElement) -> str | None:
        wrapper = body.xpath("./div")
        if not wrapper or not len(wrapper[0]):
            return None
        first = wrapper[0][0]
        if first.tag is not etree.Comment:
            return None
        return " ".join((first.tail or "").split()) or None

    def parse(self) -> BTEntry:
        """
        Build the entry.

        Returns:
            The parsed entry.

        Raises:
            BTParseError: If the headword or the body is missing.

        """
        headword = self._headword()
        body = self._first("section", "btd--entry-body")
        if body is None:
            msg = f"entry {self._entry_id}: no body"
            raise BTParseError(msg)
        sense = _has_class("btd--entry-sense")
        top = body.xpath(f".//section[{sense}][not(ancestor::section[{sense}])]")
        senses = self._senses(top)
        wrapper = body.xpath("./div")
        leading = self._entry_level(wrapper[0]) if wrapper else None
        if leading is not None:
            senses.insert(0, leading)
        linked, similar = self._cross_references()
        previous, following = self._navigation()
        return BTEntry(
            entry_id=self._entry_id,
            headword=headword,
            categories=self._categories(),
            grammar=self._grammar(),
            wright=self._wright(),
            etymology=self._etymology(),
            derived_forms=self._derived_forms(),
            linked=linked,
            similar=similar,
            dictionary_links=self._dictionary_links(),
            information=self._information(),
            previous=previous,
            next=following,
            preface=self._preface(body),
            senses=senses,
            warnings=self._warnings,
        )


class BTEntryParser:
    """
    Parse entry pages. Stateless: each call builds its own page parser.

    """

    def regions(self, document: str) -> BTRegions | None:
        """
        Read the preview, examples and search text `resolve` compares.

        Needs no headword or body, so minimal test pages work.

        Args:
            document: The page text.

        Returns:
            The three regions, or ``None`` when the page lacks one.

        """
        try:
            script = _nuxt_script(document)
            preview = _first_js_value(script, _BODY_MARKER)
            search = _first_js_value(script, _SEARCH_MARKER)
            examples = _examples_region(document)
        except MissingRegionError:
            return None
        return BTRegions(preview=preview, examples=examples, search=search)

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
        entry = _PageParser(root, entry_id).parse()
        return entry.model_copy(update={"regions": self.regions(document)})

