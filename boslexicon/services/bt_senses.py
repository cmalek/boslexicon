"""
Read the sense tree of an entry page: definitions, examples and references.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from lxml import etree, html

from ..models.bt_entry import BTExample, BTInline, BTSense
from ..models.untagged_example import UntaggedTreatment
from .bt_markup import (
    BODY_WRAPPER,
    EMBEDDED,
    ICON_TAGS,
    IGNORED_CLASSES,
    KNOWN_CLASSES,
    MAPPED_CLASSES,
    PLAIN_TAGS,
    SEPARATORS,
    SPAN_KINDS,
    class_tokens,
    collapsed_text,
    has_class,
    is_element,
)
from .oe_orthography import OEOrthography

if TYPE_CHECKING:
    from collections.abc import Callable

    from .untagged_examples import UntaggedExampleRule


class SenseReader:
    """
    Read the sense tree of one entry page.

    Per page: it appends unrecognised elements to the warnings list it is
    given.

    Old English text is spelled with macrons, decided by what the parser knows
    a run to be and never by the page's language attribute alone. Converted:
    ``citation`` runs (the site marks the Old English word with them),
    ``linked`` boxes (headwords), ``grammar`` boxes outside their square
    brackets, and every ``plain`` run of an example whose original is tagged
    ``oen``. The site omits the tag on some Old English quotations, so an
    example with no language tag is read as Old English too, unless the
    untagged-example rule (when given) finds that it is not: a
    foreign-language label in its text, or an attribution to a work whose
    texts are not Old English, leaves its plain runs as the page has them; a
    label only inside square brackets leaves just the bracketed text; and
    when it is converted, the abbreviations of its attributions (``Gú.`` in
    ``Gú. 275``) keep their spelling. Without the rule every untagged example
    is converted, at the cost of a few wrong conversions (see
    ``doc/source/adr/0005-*.rst``). Not converted: ``equivalent`` and
    ``cognate`` runs, ``etymology`` and ``reference`` boxes, translations,
    citations' bibliographic strings, labels, and plain definition text
    (English prose that quotes Old English words, which the parser cannot
    tell apart).

    Args:
        warnings: The page's warnings list, shared with the other readers.
        orthography: Spells Old English text with macrons.

    Keyword Args:
        untagged: Decides whether an untagged example is Old English; when
            ``None`` every untagged example is.

    """

    #: Inline kinds that are Old English wherever they occur.
    _OE_KINDS = frozenset({"citation", "linked"})

    #: Language tags of examples whose original is read as Old English: ``oen``,
    #: and ``None`` because the site omits the tag on some Old English
    #: quotations (subject to the untagged-example rule).
    _OE_EXAMPLE_LANGS = frozenset({None, "oen"})

    def __init__(
        self,
        warnings: list[str],
        orthography: OEOrthography | None = None,
        *,
        untagged: UntaggedExampleRule | None = None,
    ) -> None:
        """
        Hold the page's warnings list and collaborators.

        Args:
            warnings: The list to append unrecognised elements to.
            orthography: The macron converter; a default one when ``None``.

        Keyword Args:
            untagged: The untagged-example rule, or ``None``.

        """
        #: Unrecognised elements, as ``tag.class``.
        self._warnings = warnings
        #: Converts Old English text from acutes to macrons.
        self._oe = orthography or OEOrthography()
        #: Decides whether an untagged example is Old English.
        self._untagged = untagged

    def read(self, body: html.HtmlElement) -> list[BTSense]:
        """
        Read every sense in the body.

        Content outside any sense section becomes a leading sense with an
        empty label.

        Args:
            body: The ``section.btd--entry-body`` element.

        Returns:
            The top-level senses, children nested.

        """
        sense = has_class("btd--entry-sense")
        top = body.xpath(f".//section[{sense}][not(ancestor::section[{sense}])]")
        senses = self._senses(top)
        wrapper = body.xpath(BODY_WRAPPER)
        leading = self._entry_level(wrapper[0]) if wrapper else None
        if leading is not None:
            senses.insert(0, leading)
        return senses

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
        if drop_separators and set(collapsed) <= SEPARATORS:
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
        if is_element(node, "div", "btd--entry-definition"):
            out.extend(self._collect(node))
            return
        kinds = [SPAN_KINDS[t] for t in class_tokens(node) if t in SPAN_KINDS]
        if kinds:
            if collapsed_text(node):
                text = self._spell(collapsed_text(node), kinds[0])
                out.append(BTInline(text=text, kind=kinds[0]))  # type: ignore[arg-type]
            return
        if self._add_box(out, node):
            return
        if is_element(node, "div", "btd--entry-section-title"):
            self._add_text(out, collapsed_text(node), drop_separators=False)
            return
        tokens = class_tokens(node)
        plain = node.tag in PLAIN_TAGS and not tokens
        if not plain and not tokens & IGNORED_CLASSES:
            self._warnings.append(f"{node.tag}.{' '.join(sorted(tokens))}")
        self._add_text(out, node.text_content(), drop_separators=False)

    def _spell(self, text: str, kind: str) -> str:
        """
        Spell the text of a run of `kind` with macrons when it is Old English.

        Args:
            text: The run's text.
            kind: The run's :class:`BTInline` kind.

        Returns:
            The converted text for ``citation``, ``linked`` and ``grammar``
            runs (a grammar run keeps its square-bracketed glosses); `text`
            unchanged for every other kind.

        """
        if kind in self._OE_KINDS:
            return self._oe.to_macrons(text)
        if kind == "grammar":
            return self._oe.to_macrons_outside_brackets(text)
        return text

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
        known = MAPPED_CLASSES | IGNORED_CLASSES | KNOWN_CLASSES
        for node in element.iterdescendants():
            if not isinstance(node.tag, str) or node.tag in ICON_TAGS:
                continue
            tokens = class_tokens(node)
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
        for tag, name, kind in EMBEDDED:
            if is_element(node, tag, name):
                self._warn_unknown(node)
                title = has_class("btd--entry-section-title")
                words = node.xpath(f".//text()[not(ancestor::div[{title}])]")
                text = " ".join(" ".join(words).split())
                if text:
                    spelled = self._spell(text, kind)
                    out.append(BTInline(text=spelled, kind=kind))  # type: ignore[arg-type]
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
        return is_element(element, "section", "btd--entry-sense")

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
            or is_element(child, "ul", "btd--entry-sense-examples")
            or is_element(child, "div", "btd--entry-examples-button-container")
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
            if not collapsed or set(collapsed) <= SEPARATORS:
                return
            if join and refs:
                refs[-1] = f"{refs[-1]} {collapsed}"
            else:
                refs.append(collapsed)

        add(listing.text, join=False)
        for child in listing:
            if is_element(child, "li", "btd--entry-sense-reference"):
                add(collapsed_text(child), join=False)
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
            if is_element(child, "p", "original"):
                original.extend(self._collect(child))
                lang = lang or child.get("lang")
            elif is_element(child, "p", "translation"):
                self._warn_unknown(child)
                translations.append(collapsed_text(child))
            elif is_element(child, "ul", "btd--entry-sense-references"):
                references.extend(self._references(child))
            else:
                self._add_node(original, child)
            self._add_text(original, child.tail, drop_separators=True)
        if lang is None:
            original = self._untagged_in_macrons(original)
        elif lang in self._OE_EXAMPLE_LANGS:
            original = self._in_macrons(original)
        return BTExample(
            original=original,
            original_lang=lang,
            translation=" ".join(translations) or None,
            references=references,
        )

    def _in_macrons(self, inlines: list[BTInline]) -> list[BTInline]:
        """
        Spell the plain runs of an Old English example with macrons.

        Args:
            inlines: The runs of an example whose original is tagged ``oen``
                or carries no language tag.

        Returns:
            The runs, with each ``plain`` run converted. The other kinds were
            already decided when they were read.

        """
        return [
            i.model_copy(update={"text": self._oe.to_macrons(i.text)})
            if i.kind == "plain"
            else i
            for i in inlines
        ]

    def _untagged_in_macrons(self, inlines: list[BTInline]) -> list[BTInline]:
        """
        Spell the plain runs of an untagged example as the rule decides.

        Args:
            inlines: The runs of an example with no language tag.

        Returns:
            The runs: all plain runs converted when there is no rule;
            otherwise unchanged, converted outside square brackets, or
            converted except for the abbreviations of their attributions,
            as the rule decides for the example's plain text.

        """
        if self._untagged is None:
            return self._in_macrons(inlines)
        plain = " ".join(i.text for i in inlines if i.kind == "plain")
        treatment = self._untagged.decide(plain).treatment
        if treatment is UntaggedTreatment.KEEP:
            return inlines
        out = []
        for inline in inlines:
            if inline.kind != "plain":
                out.append(inline)
                continue
            if treatment is UntaggedTreatment.OUTSIDE_BRACKETS:
                text = self._oe.to_macrons_outside_brackets(inline.text)
            else:
                spans = self._untagged.protected_spans(inline.text)
                text = self._oe.to_macrons_except(inline.text, spans)
            out.append(inline.model_copy(update={"text": text}))
        return out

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
            f"./ul[{has_class('btd--entry-sense-examples')}]"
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
                out.append(BTExample(original=self._untagged_in_macrons(inline)))

        loose(listing.text)
        for child in listing:
            if is_element(child, "li", "btd--entry-sense-example"):
                out.append(self._example(child))
            elif is_element(child, "ul", "btd--entry-sense-examples"):
                out.extend(self._list_examples(child))
            elif not self._ends_definition(child):
                node: list[BTInline] = []
                self._add_node(node, child)
                if node:
                    out.append(BTExample(original=self._untagged_in_macrons(node)))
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
        child_path = f"./section[{has_class('btd--entry-sense')}]"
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
            if is_element(child, "li", "btd--entry-sense-example"):
                examples.append(self._example(child))
            elif is_element(child, "ul", "btd--entry-sense-examples"):
                examples.extend(self._list_examples(child))
            elif not (self._is_sense(child) or self._ends_definition(child)):
                self._add_node(out, child)
            self._add_text(out, child.tail, drop_separators=True)
        if not out and not examples:
            return None
        return BTSense(label="", definition=out, examples=examples, children=[])
