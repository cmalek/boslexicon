"""
Render a parsed bosworthtoller.com entry for the review screen's left pane.

The renderer is pure layout: it turns a :class:`~boslexicon.models.bt_entry.BTEntry`
and the :class:`~boslexicon.services.sense_match.SenseMatch` for the reviewer's
query words into a :class:`rich.text.Text`. The app wraps the result in a
``Static``. All text is appended with explicit styles, never as markup, so
``[`` and ``]`` in the page stay literal.

Layout
------

* A header line (headword, category chips), then the grammar box and the
  preface (labelled as the Supplement's note) when the page has them.
* A banner naming every query word that no sense holds (or that no sense
  matched at all). When the flag sits in a bracketed passage and the
  etymology holds it, a further banner line says so and the passage's
  words are underlined in the etymology.
* The sense tree, indented by depth with each printed label verbatim. The
  matched sense is marked with ``▶`` and shows its definition and every
  example; every other sense shows its label, definition and an example
  count. ``expanded`` shows every sense in full.
* Whole-word occurrences of the present query words are underlined under
  :func:`~boslexicon.services.folding.fold_text` and the shared word rule
  of :func:`~boslexicon.services.folding.word_forms`, so ``sȳ`` marks
  ``sý`` but not the ``sy`` inside ``gesyne``, and ``ān-līpig`` is marked
  whole.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.text import Text

from boslexicon.services.entry_provider import (
    PROBLEM_LOOKUP_FAILED,
    PROBLEM_NO_ENTRY_FOUND,
    PROBLEM_NO_ENTRY_RECORDED,
    PROBLEM_NOT_CACHED,
    PROBLEM_UNREADABLE,
)
from boslexicon.services.folding import WORD_PATTERN, fold_text

if TYPE_CHECKING:
    from collections.abc import Sequence

    from boslexicon.models.bt_entry import (
        BTEntry,
        BTExample,
        BTInline,
        BTSense,
        BTWordCategory,
    )
    from boslexicon.services.sense_match import SenseMatch

#: Style of the headword.
HEADWORD_STYLE = "bold"

#: Style of a category chip such as ``[noun · masculine]``.
CHIP_STYLE = "dim cyan"

#: Style of the banner naming absent query words.
BANNER_STYLE = "bold red"

#: Style of the banner entries for query words some sense holds.
FOUND_STYLE = "green"

#: Banner shown when the etymology holds the bracketed passage of the flag.
ETYMOLOGY_BANNER = "bracketed passage found in the etymology"

#: Marker that leads the matched sense's label line.
MATCH_MARKER = "▶"

#: Style of the matched sense's marker and label line.
MATCH_STYLE = "bold white on blue"

#: Style of the label of every other sense.
LABEL_STYLE = "bold"

#: Style of the example count on a collapsed sense.
COUNT_STYLE = "dim"

#: Style of an example's language tag.
LANG_STYLE = "dim cyan"

#: How a language tag reads in the pane; a tag not listed is shown as is.
LANGUAGE_LABELS = {"oen": "OE"}

#: Label put before the page's preface, the Supplement's editorial note
#: (``Add:``, ``Substitute:``) on the main Dictionary entry.
PREFACE_LABEL = "Supplement: "

#: Banner shown when the matched sense's path is not in the sense tree.
LOST_PATH_BANNER = "the matched sense is not on this page"

#: Style of an example's translation.
TRANSLATION_STYLE = "italic"

#: Style of an example's references.
REFERENCE_STYLE = "dim"

#: Style added to a whole-word query match.
QUERY_STYLE = "underline"

#: Spaces of indentation added per level of sense depth.
INDENT = "  "

#: Style of each inline kind; ``plain`` text carries none.
INLINE_STYLES = {
    "plain": "",
    "equivalent": "green",
    "cognate": "magenta",
    "citation": "cyan",
    "grammar": "yellow",
    "etymology": "italic yellow",
    "linked": "blue",
    "reference": "dim",
}

#: Characters that attach to the preceding run without a space.
_CLOSERS = ",.;:!?)]"

#: Characters after which the next run follows without a space.
_OPENERS = "(["

#: Wording shown for each :class:`EntryView` problem value.
_PROBLEM_MESSAGES = {
    PROBLEM_NO_ENTRY_RECORDED: (
        "No site entry is recorded for this line. Press F5 to look it up, "
        "or run `boslexicon reconcile link-entries FLAG`."
    ),
    PROBLEM_NOT_CACHED: "The site page for this entry is not cached yet.",
    PROBLEM_UNREADABLE: "The cached site page could not be read.",
    PROBLEM_LOOKUP_FAILED: "Looking the entry up on the site failed.",
    PROBLEM_NO_ENTRY_FOUND: "The site has no entry for this look-up key.",
}


def _style_with(base: str, extra: str) -> str:
    """
    Join two style strings.

    Args:
        base: The kind's style, possibly empty.
        extra: A style to add.

    Returns:
        The combined style string.

    """
    return f"{base} {extra}".strip()


class _EntryRenderer:
    """
    Lay out one entry into a :class:`rich.text.Text`.

    Args:
        entry: The parsed entry page.
        match: The sense match for the reviewer's query words.
        expanded: Show every sense in full.

    """

    def __init__(self, entry: BTEntry, match: SenseMatch, *, expanded: bool) -> None:
        """
        Remember the entry and the words to underline.

        Args:
            entry: The parsed entry page.
            match: The sense match for the reviewer's query words.

        Keyword Args:
            expanded: Show every sense in full.

        """
        #: The entry being rendered.
        self.entry = entry
        #: The sense match naming the focused sense and the absent words.
        self.match = match
        #: Whether every sense is shown in full.
        self.expanded = expanded
        #: Folded query words that are underlined where they occur.
        self.words = {fold_text(word) for word in match.present}
        #: Folded bracketed-passage words underlined in the etymology.
        self.etymology_words = self.words | {fold_text(w) for w in match.etymology}
        #: The text under construction.
        self.text = Text(no_wrap=False)

    def render(self) -> Text:
        """
        Build the whole pane.

        Returns:
            The styled text.

        """
        self._header()
        self._banner()
        self._senses(self.entry.senses, (), 0)
        self._etymology()
        return self.text

    def _header(self) -> None:
        """Append the headword line, grammar box and preface."""
        self.text.append(self.entry.headword, style=HEADWORD_STYLE)
        for category in self.entry.categories:
            self.text.append(" ")
            self.text.append(self._chip(category), style=CHIP_STYLE)
        self.text.append("\n")
        if self.entry.grammar:
            self._words(self.entry.grammar.text, INLINE_STYLES["grammar"])
            self.text.append("\n")
        if self.entry.preface:
            self.text.append(PREFACE_LABEL, style=LABEL_STYLE)
            self._words(self.entry.preface, "")
            self.text.append("\n")

    @staticmethod
    def _chip(category: BTWordCategory) -> str:
        """
        Format one word category.

        Args:
            category: The part of speech and its detail.

        Returns:
            ``[pos]`` or ``[pos · detail]``.

        """
        inner = category.pos
        if category.detail:
            inner = f"{inner} · {category.detail}"
        return f"[{inner}]"

    def _banner(self) -> None:
        """
        Append the query words, absent ones flagged, when any is missing.

        Nothing is added when every query word is held by some sense. When
        no sense holds one but the etymology holds the bracketed passage,
        a line saying so follows the query words.
        """
        if self.match.path is not None and not self._on_page(self.match.path):
            self.text.append(f"{LOST_PATH_BANNER}\n", style=BANNER_STYLE)
        if self.match.path is not None and not self.match.absent:
            return
        if self.match.path is None:
            self.text.append("no sense holds a query word\n", style=BANNER_STYLE)
        for word in self.match.present:
            self.text.append(f"{word}: found\n", style=FOUND_STYLE)
        for word in self.match.absent:
            self.text.append(f"{word}: absent\n", style=BANNER_STYLE)
        if self.match.path is None and self.match.etymology:
            self.text.append(f"{ETYMOLOGY_BANNER}\n", style=FOUND_STYLE)

    def _on_page(self, path: tuple[int, ...]) -> bool:
        """
        Tell whether `path` names a sense of the entry.

        Args:
            path: Child indexes from the top of the sense tree.

        Returns:
            ``True`` when every index is in range.

        """
        senses = self.entry.senses
        for index in path:
            if not 0 <= index < len(senses):
                return False
            senses = senses[index].children
        return True

    def _senses(
        self, senses: Sequence[BTSense], prefix: tuple[int, ...], depth: int
    ) -> None:
        """
        Append sibling senses and, below each, its children.

        Args:
            senses: The sibling senses.
            prefix: The path of their parent.
            depth: Their depth in the tree, zero at the top.

        """
        for index, sense in enumerate(senses):
            path = (*prefix, index)
            focused = path == self.match.path
            full = self.expanded or focused
            self._label_line(sense, depth, focused=focused, full=full)
            if full:
                self._examples(sense, depth)
            self._senses(sense.children, path, depth + 1)

    def _label_line(
        self, sense: BTSense, depth: int, *, focused: bool, full: bool
    ) -> None:
        """
        Append a sense's label, definition and, when collapsed, example count.

        Args:
            sense: The sense to show.
            depth: Its depth in the tree.

        Keyword Args:
            focused: Whether this is the matched sense.
            full: Whether its examples follow, so no count is shown.

        """
        lead = f"{INDENT * depth}{MATCH_MARKER if focused else ' '} "
        head = f"{lead}{sense.label}"
        self.text.append(head, style=MATCH_STYLE if focused else LABEL_STYLE)
        self.text.append(" ")
        self._inlines(sense.definition)
        count = len(sense.examples)
        if not full and count:
            noun = "example" if count == 1 else "examples"
            self.text.append(f" ({count} {noun})", style=COUNT_STYLE)
        self.text.append("\n")

    def _examples(self, sense: BTSense, depth: int) -> None:
        """
        Append every example and the trailing text of a sense.

        Args:
            sense: The sense whose examples are shown.
            depth: Its depth in the tree.

        """
        pad = f"{INDENT * depth}    "
        for example in sense.examples:
            self._example(example, pad)
        if sense.trailing:
            self.text.append(pad)
            self._inlines(sense.trailing)
            self.text.append("\n")

    def _example(self, example: BTExample, pad: str) -> None:
        """
        Append one example: language tag and original, translation, references.

        Args:
            example: The example to show.
            pad: The indentation of its lines.

        """
        self.text.append(pad)
        if example.original_lang:
            lang = LANGUAGE_LABELS.get(example.original_lang, example.original_lang)
            self.text.append(f"{lang} ", style=LANG_STYLE)
        self._inlines(example.original)
        self.text.append("\n")
        if example.translation:
            self.text.append(f"{pad}  = ")
            self._words(example.translation, TRANSLATION_STYLE)
            self.text.append("\n")
        if example.references:
            refs = "; ".join(example.references)
            self.text.append(f"{pad}  {refs}\n", style=REFERENCE_STYLE)

    def _etymology(self) -> None:
        """Append the etymology section when the page has one."""
        if self.entry.etymology:
            self.text.append("Etymology: ", style=LABEL_STYLE)
            self._words(
                self.entry.etymology.text,
                INLINE_STYLES["etymology"],
                self.etymology_words,
            )
            self.text.append("\n")

    def _inlines(self, inlines: Sequence[BTInline]) -> None:
        """
        Append inline runs, each in its kind's style.

        Empty runs are skipped. Runs are joined with one space, except
        before a closing mark (:data:`_CLOSERS`) or after an opening
        bracket (:data:`_OPENERS`).

        Args:
            inlines: The runs to append.

        """
        previous = ""
        for inline in inlines:
            if not inline.text:
                continue
            if previous and previous[-1:] not in _OPENERS:
                if inline.text[:1] not in _CLOSERS:
                    self.text.append(" ")
            previous = inline.text
            self._words(inline.text, INLINE_STYLES[inline.kind])

    def _words(self, run: str, style: str, words: set[str] | None = None) -> None:
        """
        Append `run`, underlining whole-word occurrences of the query words.

        Words follow the shared rule of
        :func:`~boslexicon.services.folding.word_forms`, as the sense
        matcher does: a whole word (hyphenated ones included) is underlined
        when it is marked, otherwise each marked hyphen-separated part is.
        Words are folded one at a time, so the spans always line up with
        the characters of `run`; combining marks belong to their letter.

        Args:
            run: The text to append.
            style: The base style of the text.
            words: The folded words to underline; the query words when
                omitted.

        """
        marked = self.words if words is None else words
        plain: list[str] = []
        cursor = 0
        for match in WORD_PATTERN.finditer(run):
            plain.append(run[cursor : match.start()])
            cursor = match.end()
            word = match.group()
            if fold_text(word) in marked:
                self._flush(plain, style)
                self.text.append(word, style=_style_with(style, QUERY_STYLE))
                continue
            for index, part in enumerate(word.split("-")):
                if index:
                    plain.append("-")
                if fold_text(part) in marked:
                    self._flush(plain, style)
                    self.text.append(part, style=_style_with(style, QUERY_STYLE))
                else:
                    plain.append(part)
        plain.append(run[cursor:])
        self._flush(plain, style)

    def _flush(self, plain: list[str], style: str) -> None:
        """
        Append and clear the buffered unmarked text.

        Args:
            plain: Pieces waiting to be appended.
            style: Their style.

        """
        if plain:
            self.text.append("".join(plain), style=style or None)
            plain.clear()


def render_entry(entry: BTEntry, match: SenseMatch, *, expanded: bool = False) -> Text:
    """
    Render a parsed site entry for the review screen's entry pane.

    Args:
        entry: The parsed entry page.
        match: The sense match for the reviewer's query words.

    Keyword Args:
        expanded: Show every sense in full rather than only the matched one.

    Returns:
        The styled text: header, banner for absent words, then the sense tree
        with the matched sense marked and expanded.

    """
    return _EntryRenderer(entry, match, expanded=expanded).render()


def render_no_entry(problem: str) -> Text:
    """
    Explain why no entry is shown.

    Args:
        problem: An ``EntryView.problem`` value.

    Returns:
        A short message in its own wording for each known problem, and a
        generic one quoting `problem` for any other value.

    """
    message = _PROBLEM_MESSAGES.get(problem, f"No entry to show ({problem}).")
    return Text(message, style="dim", no_wrap=False)
