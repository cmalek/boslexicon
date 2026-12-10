"""
Parse a bosworthtoller.com entry page into a :class:`BTEntry`.

The parser takes page text and an entry id and does no I/O.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

from lxml import etree, html

if TYPE_CHECKING:
    from collections.abc import Callable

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
PLAIN_TAGS: frozenset[str] = frozenset(
    {"b", "i", "u", "sup", "sub", "br", "em", "strong"}
)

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

#: Classes without a ``btd--`` prefix that the site uses inside parts the
#: parser reads as text.
_KNOWN_CLASSES: frozenset[str] = frozenset(
    {"base", "variant", "original", "translation", "citation", "cognate"}
    | set(_SPAN_KINDS)
)

#: Tags of the icons the site draws inside section titles.
_ICON_TAGS: frozenset[str] = frozenset({"svg", "path"})

#: Section classes that may sit in the two-column area beside the body.
_SIDE_SECTIONS: frozenset[str] = frozenset(
    {
        "btd--entry-etymology",
        "btd--entry-derived-forms",
        "btd--entry-linked",
        "btd--entry-grammar-box",
        "btd--entry-grammar",
    }
)

#: Characters that make a loose text run a mere separator between items.
_SEPARATORS = frozenset(":;,. ")


class MissingRegionError(ValueError):
    """A region of the page's script payload or example markup is missing."""


#: Where the ``window.__NUXT__`` SSR-state script starts, and the tag
#: it is embedded in.
_NUXT_MARKER = "window.__NUXT__"
#: The closing tag of that script.
_SCRIPT_CLOSE = "</script>"

#: The two JS object keys read out of that script. Quoted from the
#: spike note's Step 5.
_BODY_MARKER = 'body:"'
#: The key of the entry's search text.
_SEARCH_MARKER = 'search:"'

#: The rendered-DOM marker for one example citation. Quoted from the
#: spike note's Step 5.
_EXAMPLE_OPEN = '<li class="btd--entry-sense-example">'

#: Opening ``<li>`` tag, for depth tracking.
_LI_OPEN_RE = re.compile(r"<li\b", re.IGNORECASE)
#: Closing ``</li>`` tag, for depth tracking.
_LI_CLOSE_RE = re.compile(r"</li\s*>", re.IGNORECASE)


def _extract_js_string(script: str, value_start: int) -> str:
    """
    Read a JS double-quoted string literal out of a script.

    Args:
        script: The script text.
        value_start: Index where the literal's content starts.

    Raises:
        MissingRegionError: The string is never closed before `script` ends.

    Returns:
        The raw (still-escaped) text up to the closing quote.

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
    r"""
    Turn a JS string literal's raw inner text into real text.

    JS escapes this payload uses (``\\uXXXX``, ``\\"``, ``\\n``, ``\\\\``) are also
    valid JSON escapes, so re-quoting and decoding as JSON is exact.

    Args:
        raw: The raw, still-escaped inner text.

    Returns:
        The decoded text.

    """
    return json.loads(f'"{raw}"')


def _nuxt_script(document: str) -> str:
    """
    Find the ``window.__NUXT__`` script.

    Args:
        document: The page text.

    Raises:
        MissingRegionError: The page has no such payload.

    Returns:
        The ``<script>`` content starting at ``window.__NUXT__``.

    """
    start = document.find(_NUXT_MARKER)
    if start == -1:
        msg = "No window.__NUXT__ payload in the document."
        raise MissingRegionError(msg)
    end = document.find(_SCRIPT_CLOSE, start)
    if end == -1:
        end = len(document)
    return document[start:end]


def _first_js_value(script: str, marker: str) -> str:
    """
    Read the first value for a key in the payload script.

    Args:
        script: The script text.
        marker: The key and opening quote, such as ``body:"``.

    Raises:
        MissingRegionError: The marker is absent.

    Returns:
        The decoded string value.

    """
    at = script.find(marker)
    if at == -1:
        msg = f"No {marker!r} marker in the window.__NUXT__ payload."
        raise MissingRegionError(msg)
    raw = _extract_js_string(script, at + len(marker))
    return _decode_js_string(raw)


def _examples_region(document: str) -> str:
    """
    Collect every example element's raw HTML.

    A nested ``<li>`` (a reference inside one example) is tracked by depth, so
    an example's own closing ``</li>`` is found even when a nested one closes
    first.

    Args:
        document: The page text.

    Raises:
        MissingRegionError: No example element is present, or one is never
            closed.

    Returns:
        The elements in document order, joined by a newline.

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
        """
        Hold the parsed tree and entry id for one page.

        Args:
            root: The parsed document root.
            entry_id: The six-digit entry id.

        """
        #: The document root.
        self._root = root
        #: The entry id given by the caller.
        self._entry_id = entry_id
        #: Unrecognised elements, as ``tag.class``.
        self._warnings: list[str] = []

    def _first(self, tag: str, name: str) -> html.HtmlElement | None:
        """
        Find the first element with a tag and class.

        Args:
            tag: The tag name.
            name: One class token.

        Returns:
            The element, or ``None``.

        """
        found = self._root.xpath(f"//{tag}[{_has_class(name)}]")
        return found[0] if found else None

    def _headword(self) -> str:
        """
        Read the headword.

        Raises:
            BTParseError: The headword is missing or empty.

        Returns:
            The headword text.

        """
        element = self._first("h1", "btd--entry-headword")
        if element is None or not _text(element):
            msg = f"entry {self._entry_id}: no headword"
            raise BTParseError(msg)
        return _text(element)

    def _categories(self) -> list[BTWordCategory]:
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
            detail_class = _has_class("btd--entry-word-category-detail")
            detail_spans = item.xpath(f".//span[{detail_class}]")
            detail = _text(detail_spans[0]) if detail_spans else None
            strong = item.xpath("./strong")
            pos = _text(strong[0] if strong else item)
            if pos:
                categories.append(BTWordCategory(pos=pos, detail=detail))
        return categories

    def _tokens(self, element: html.HtmlElement) -> set[str]:
        """
        Return an element's class tokens.

        Args:
            element: The element.

        Returns:
            The set of class tokens.

        """
        return set((element.get("class") or "").split())

    def _is(self, element: html.HtmlElement, tag: str, name: str) -> bool:
        """
        Test an element's tag and one class token.

        Args:
            element: The element.
            tag: The expected tag name.
            name: The expected class token.

        Returns:
            ``True`` on a match.

        """
        return element.tag == tag and name in self._tokens(element)

    def _add_text(
        self,
        out: list[BTInline],
        text: str | None,
        *,
        drop_separators: bool,
    ) -> None:
        """
        Append a text run as a plain inline.

        Args:
            out: The list to append to.
            text: The raw text, or ``None``.

        Keyword Args:
            drop_separators: Skip runs made only of ``:;,.`` and spaces.

        Side Effects:
            Appends to `out`.

        """
        collapsed = " ".join((text or "").split())
        if not collapsed:
            return
        if drop_separators and set(collapsed) <= _SEPARATORS:
            return
        out.append(BTInline(text=collapsed))

    def _add_node(self, out: list[BTInline], node: html.HtmlElement) -> None:
        """
        Append one element's content as inlines.

        Spans of a known kind keep their kind, embedded boxes keep theirs, and an
        unknown element is kept as plain text and recorded in the warnings.

        Args:
            out: The list to append to.
            node: The element.

        Side Effects:
            Appends to `out` and to the page warnings.

        """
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
        tokens = self._tokens(node)
        plain = node.tag in PLAIN_TAGS and not tokens
        if not plain and not tokens & IGNORED_CLASSES:
            self._warnings.append(f"{node.tag}.{' '.join(sorted(tokens))}")
        self._add_text(out, node.text_content(), drop_separators=False)

    def _warn_unknown(self, element: html.HtmlElement) -> None:
        """
        Record descendants of `element` that no reader handles.

        Args:
            element: A part read as plain text (a translation, a reference
                list or an embedded box).

        Side Effects:
            Appends ``tag.class`` to the page warnings for each unknown
            descendant.

        """
        known = MAPPED_CLASSES | IGNORED_CLASSES | _KNOWN_CLASSES
        for node in element.iterdescendants():
            if not isinstance(node.tag, str) or node.tag in _ICON_TAGS:
                continue
            tokens = self._tokens(node)
            if tokens & known or any(t.startswith("lang-") for t in tokens):
                continue
            if node.tag in PLAIN_TAGS or node.tag == "a":
                if not tokens:
                    continue
            self._warnings.append(f"{node.tag}.{' '.join(sorted(tokens))}")

    def _add_box(self, out: list[BTInline], node: html.HtmlElement) -> bool:
        """
        Add a box embedded in running text as one inline.

        Args:
            out: The list to append to.
            node: The element.

        Side Effects:
            Appends to `out`.

        Returns:
            ``True`` when `node` was an embedded box.

        """
        for tag, name, kind in _EMBEDDED:
            if self._is(node, tag, name):
                self._warn_unknown(node)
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
        """
        Collect an element's text and children as inlines.

        Args:
            element: The element.

        Keyword Args:
            stop: Ends the walk at the first child it accepts.
            drop_separators: Skip separator-only text runs.

        Returns:
            The inlines in document order.

        """
        out: list[BTInline] = []
        self._add_text(out, element.text, drop_separators=drop_separators)
        for child in element:
            if stop is not None and stop(child):
                break
            self._add_node(out, child)
            self._add_text(out, child.tail, drop_separators=drop_separators)
        return out

    def _is_sense(self, element: html.HtmlElement) -> bool:
        """
        Test whether an element is a sense section.

        Args:
            element: The element.

        Returns:
            ``True`` for ``section.btd--entry-sense``.

        """
        return self._is(element, "section", "btd--entry-sense")

    def _ends_definition(self, child: html.HtmlElement) -> bool:
        """
        Test whether a child ends a sense's definition.

        Args:
            child: A child of a sense.

        Returns:
            ``True`` for a child sense, an example list, or the examples button.

        """
        return (
            self._is_sense(child)
            or self._is(child, "ul", "btd--entry-sense-examples")
            or self._is(child, "div", "btd--entry-examples-button-container")
        )

    def _references(self, listing: html.HtmlElement) -> list[str]:
        """
        Read a reference list.

        Each ``li`` is one reference. Loose text after an ``li`` that is more than a
        separator continues that reference; loose text before the first ``li``, or in
        a list with none, is a reference of its own.

        Args:
            listing: The ``ul`` of references.

        Returns:
            The references in order.

        """
        refs: list[str] = []
        self._warn_unknown(listing)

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
                text = child.text_content() if isinstance(child.tag, str) else ""
                add(text, join=bool(refs))
                add(child.tail, join=True)
        return refs

    def _example(self, item: html.HtmlElement) -> BTExample:
        """
        Read one example.

        Args:
            item: The example ``li``.

        Returns:
            The example, with original text, translation and references.

        """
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
                self._warn_unknown(child)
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
        """
        Split a sense's own text into definition and trailing runs.

        Args:
            sense: The sense section.

        Side Effects:
            May append to the page warnings.

        Returns:
            The definition inlines and the trailing inlines.

        """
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
        """
        Read the examples of every example list directly under a parent.

        Args:
            parent: A sense or the body wrapper.

        Returns:
            The examples in order.

        """
        out: list[BTExample] = []
        for listing in parent.xpath(
            f"./ul[{_has_class('btd--entry-sense-examples')}]"
        ):
            out.extend(self._list_examples(listing))
        return out

    def _list_examples(self, listing: html.HtmlElement) -> list[BTExample]:
        """
        Read one example list.

        Loose text between examples becomes an example of its own, so it is not
        lost. A list nested in a list (malformed pages) is read in place.

        Args:
            listing: The example ``ul``.

        Returns:
            The examples in order.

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
        """
        Read sections as senses, recursively.

        Args:
            parents: The sense sections.

        Returns:
            One sense per section, children included.

        """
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
        """
        Read content outside any sense section as one unlabelled sense.

        Args:
            wrapper: The body's unclassed wrapper ``div``.

        Returns:
            The sense, or ``None`` when the wrapper holds no such content.

        """
        out: list[BTInline] = []
        examples: list[BTExample] = []
        self._add_text(out, wrapper.text, drop_separators=True)
        for position, child in enumerate(wrapper):
            if position == 0 and child.tag is etree.Comment:
                continue  # its tail is the preface
            if self._is(child, "li", "btd--entry-sense-example"):
                examples.append(self._example(child))
            elif self._is(child, "ul", "btd--entry-sense-examples"):
                examples.extend(self._list_examples(child))
            elif not (self._is_sense(child) or self._ends_definition(child)):
                self._add_node(out, child)
            self._add_text(out, child.tail, drop_separators=True)
        if not out and not examples:
            return None
        return BTSense(label="", definition=out, examples=examples, children=[])

    def _grammar(self) -> BTGrammar | None:
        """
        Read the entry's grammar box, ignoring boxes embedded in senses.

        Returns:
            The grammar, or ``None`` when the page has none.

        """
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
        """
        Read the Wright grammar links.

        Returns:
            One link per anchor in the section titled for Wright's grammar.

        """
        links = self._root.xpath(
            "//section[contains(div[@class='btd--entry-section-title'], "
            '"Wright")]//a[@href]'
        )
        return [BTLink(name=_text(a), url=a.get("href")) for a in links]

    def _etymology(self) -> BTEtymology | None:
        """
        Read the entry's etymology, ignoring ones embedded in senses.

        Returns:
            The etymology, or ``None`` when the page has none.

        """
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
        """
        Read the derived forms.

        Returns:
            The text of each derived form.

        """
        spans = self._root.xpath(
            f"//span[{_has_class('btd--entry-derived-form')}]"
        )
        return [_text(span) for span in spans]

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
        return BTEntryRef(entry_id=tail.zfill(6), headword=headword or None)

    def _cross_references(self) -> tuple[list[BTEntryRef], list[BTEntryRef]]:
        """
        Read the linked and similar entries.

        Side Effects:
            Appends a warning for a linked section with neither title position.

        Returns:
            The linked entries and the similar entries.

        """
        linked: list[BTEntryRef] = []
        similar: list[BTEntryRef] = []
        title = f"div[{_has_class('btd--entry-section-title')}]"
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
        """
        Read the links to other dictionaries.

        Returns:
            One link per ``btd--entry-database-link`` anchor.

        """
        anchors = self._root.xpath(
            f"//a[{_has_class('btd--entry-database-link')}]"
        )
        return [BTLink(name=_text(a), url=a.get("href") or "") for a in anchors]

    def _information(self) -> BTInformation | None:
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
        images = box.xpath(f".//div[{_has_class('btd--image-pin-pan')}]//img")
        return BTInformation(
            citation=_text(paragraphs[0]) if paragraphs else None,
            checked=" ".join((checked[0].tail or "").split()) or None
            if checked
            else None,
            scanned_page=images[0].get("src") if images else None,
        )

    def _navigation(self) -> tuple[BTEntryRef | None, BTEntryRef | None]:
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

    def _warn_unknown_sections(self) -> None:
        """
        Record sections beside the body that no reader handles.

        Side Effects:
            Appends ``section.<class>`` to the page warnings.

        """
        area = _has_class("btd--two-columns-md-gap")
        for node in self._root.xpath(f"//div[{area}]//section"):
            tokens = self._tokens(node)
            if not tokens & _SIDE_SECTIONS:
                self._warnings.append(f"section.{' '.join(sorted(tokens))}")

    def _preface(self, body: html.HtmlElement) -> str | None:
        """
        Read the loose text after the leading ``<?xml?>`` comment.

        Args:
            body: The ``section.btd--entry-body`` element.

        Returns:
            The collapsed text, or ``None`` when blank.

        """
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
        self._warn_unknown_sections()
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
    Parse bosworthtoller.com entry pages into :class:`BTEntry` models.

    Stateless and free of I/O: each call takes page text and builds its own
    per-page parser, so one instance can be shared.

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
        except ValueError:  # MissingRegionError, or a bad escape in the payload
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

