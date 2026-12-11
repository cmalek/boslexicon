"""
Shared helpers and tables for reading bosworthtoller.com entry markup.

The readers in :mod:`boslexicon.services.bt_senses` and
:mod:`boslexicon.services.bt_metadata` build on these.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from lxml import html


class BTParseError(ValueError):
    """The text is not an entry page, or lacks its headword or body."""


def has_class(name: str) -> str:
    """
    Build an XPath predicate matching one whole class token.

    Args:
        name: The class token, such as ``btd--entry-headword``.

    Returns:
        The predicate, to be placed in ``[...]``.

    """
    return f"contains(concat(' ', normalize-space(@class), ' '), ' {name} ')"


def collapsed_text(element: html.HtmlElement) -> str:
    """
    Return an element's text with whitespace collapsed to single spaces.

    Args:
        element: The element to read.

    Returns:
        The collapsed text.

    """
    return " ".join(element.text_content().split())


def class_tokens(element: html.HtmlElement) -> set[str]:
    """
    Return an element's class tokens.

    Args:
        element: The element.

    Returns:
        The set of class tokens.

    """
    return set((element.get("class") or "").split())


def is_element(element: html.HtmlElement, tag: str, name: str) -> bool:
    """
    Test an element's tag and one class token.

    Args:
        element: The element.
        tag: The expected tag name.
        name: The expected class token.

    Returns:
        ``True`` on a match.

    """
    return element.tag == tag and name in class_tokens(element)


#: Inline span classes that map to a :class:`BTInline` kind.
SPAN_KINDS: dict[str, str] = {
    "equivalent": "equivalent",
    "cognate": "cognate",
    "citation": "citation",
}

#: Boxes that can sit inside running text: tag, class, inline kind.
EMBEDDED: tuple[tuple[str, str, str], ...] = (
    ("section", "btd--entry-grammar-box", "grammar"),
    ("section", "btd--entry-etymology", "etymology"),
    ("section", "btd--entry-linked", "linked"),
    ("ul", "btd--entry-sense-references", "reference"),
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
KNOWN_CLASSES: frozenset[str] = frozenset(
    {"base", "variant", "original", "translation", "citation", "cognate"}
    | set(SPAN_KINDS)
)

#: Tags of the icons the site draws inside section titles.
ICON_TAGS: frozenset[str] = frozenset({"svg", "path"})

#: Characters that make a loose text run a mere separator between items.
SEPARATORS = frozenset(":;,. ")

#: XPath, relative to ``section.btd--entry-body``, of the unclassed wrapper
#: ``div`` that holds the senses. A page whose body is only a linked-entries
#: list (such as 000136) has no wrapper, only the two-column area.
BODY_WRAPPER = "./div[not(@class)]"
