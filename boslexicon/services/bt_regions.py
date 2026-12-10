"""
Read the three text regions of an entry page that ``resolve`` compares.

The regions are the page's preview and search text from its
``window.__NUXT__`` script, and the rendered example elements. Reading them
needs no headword or body, so minimal test pages work.
"""

from __future__ import annotations

import json
import re

from ..models.bt_entry import BTRegions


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


class RegionReader:
    """
    Read the preview, examples and search regions of an entry page.

    Stateless: one instance can be shared.
    """

    def read(self, document: str) -> BTRegions | None:
        """
        Read the three regions.

        Args:
            document: The page text.

        Returns:
            The regions, or ``None`` when the page lacks one or its payload
            cannot be decoded.

        """
        try:
            script = _nuxt_script(document)
            preview = _first_js_value(script, _BODY_MARKER)
            search = _first_js_value(script, _SEARCH_MARKER)
            examples = _examples_region(document)
        except ValueError:  # MissingRegionError, or a bad escape in the payload
            return None
        return BTRegions(preview=preview, examples=examples, search=search)
