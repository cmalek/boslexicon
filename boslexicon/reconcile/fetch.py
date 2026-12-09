"""
Fetch bosworthtoller.com advanced-search results and entry pages, and
cache entry pages on disk by their numeric id.

The request shape (method, URL, and the single ``q`` parameter), the
cache-hit rule, and the three independent text regions on an entry page
all come from
``docs/superpowers/spikes/2026-12-08-advanced-search.md``. This module
does not read ``data/oe_bt.txt`` and does not choose a query; see
:mod:`boslexicon.reconcile.query` for that. It never opens a network
connection itself: every HTTP call goes through a caller-supplied
``transport`` callable, so tests can run against saved fixtures.
"""
from __future__ import annotations

import json
import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote

from boslexicon.reconcile.query import FieldName

#: Scheme and host for every bosworthtoller.com request. Non-www, per
#: the spike note.
_HOST = "https://bosworthtoller.com"

#: The advanced-search endpoint, behind the Nuxt app's axios fallback
#: ``baseURL`` of ``/dictionary/api``. Quoted from the spike note's
#: Step 2.
_SEARCH_PATH = "/dictionary/api/search/advanced"

#: Characters JavaScript's ``encodeURI`` leaves unescaped. Everything
#: else -- including every non-ASCII character, UTF-8-encoded first --
#: is percent-escaped. Verified against the spike note's Step 3 request.
_ENCODE_URI_SAFE = "-_.!~*'();/?:@&=+$,#"

#: A cached entry page must be larger than this many bytes to count as
#: a cache hit; otherwise it is fetched again.
_CACHE_HIT_MIN_BYTES = 1000

#: Connect and total timeout seconds, per the spike note's
#: ``curl --connect-timeout 20 --max-time 90``.
_CONNECT_TIMEOUT = 20.0
_TOTAL_TIMEOUT = 90.0

#: HTTP statuses that trigger exactly one retry of the same URL.
_REDIRECT_STATUSES = (301, 302)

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

#: Folds ``ð``, ``Ð``, ``þ``, and ``Þ`` to one character, for
#: :func:`matching_entry_urls`'s membership test only. Per the ADR, the
#: site is treated as matching either character there; no other letter
#: is folded, and the outbound query and the file comparison in
#: :mod:`boslexicon.reconcile.edit` are both unaffected.
_ETH_THORN_FOLD = str.maketrans({"ð": "þ", "Ð": "þ", "þ": "þ", "Þ": "þ"})


class Timeout(NamedTuple):
    """The two timeout numbers every request carries."""

    connect: float
    total: float


class Response(NamedTuple):
    """What a ``transport`` call returns."""

    status: int
    body: bytes


#: ``transport(method, url, headers, timeout) -> Response``. No network
#: of its own in tests.
Transport = Callable[[str, str, "dict[str, str]", Timeout], Response]

#: ``sleep(seconds) -> None``. Defaults to :func:`time.sleep`.
Sleep = Callable[[float], None]


class FetchError(Exception):
    """A request to bosworthtoller.com could not be completed."""


class MissingRegionError(ValueError):
    """
    One of the three entry-page regions -- the Entry preview, the
    examples body, or the search snippet -- is missing from a document.
    """


@dataclass(frozen=True)
class EntryPage:
    """
    One fetched (or cache-loaded) entry page.

    Attributes:
        url: The entry page's URL, e.g. ``https://bosworthtoller.com/000465``.
        document: The page's raw HTML, decoded as UTF-8.

    """

    url: str
    document: str


@dataclass(frozen=True)
class EntryRegions:
    """
    The three independent copies of an entry's text, named in the spike
    note. The search-results page is not one of them.

    Attributes:
        preview: The entry's own ``body`` from the page's
            ``window.__NUXT__`` payload: the first ``content.body``
            string in that script, not a later related entry's ``body``.
        examples: The rendered ``btd--entry-sense-example`` elements,
            concatenated in document order.
        search: The entry's own ``search`` string from the same
            ``window.__NUXT__`` payload.

    """

    preview: str
    examples: str
    search: str


def entry_url(result_id: int) -> str:
    """
    The entry page URL for a search result's numeric ``id``.

    Args:
        result_id: A search result's ``id`` field. Not
            ``child_entries``' id.

    Returns:
        ``https://bosworthtoller.com/`` plus `result_id` zero-padded to
        six digits.

    """
    return f"{_HOST}/{result_id:06d}"


def matching_entry_urls(document: str, words: Sequence[str]) -> list[str]:
    """
    Every entry URL in a search-results `document` whose own ``search``
    text contains every word in `words`.

    Args:
        document: The advanced-search endpoint's JSON response body,
            as text: a Laravel-style paginator with a ``data`` array.
        words: The query words, as literal substrings to look for.

    Returns:
        One URL per matching result, in the order ``data`` lists them.
        A result is not deduplicated against another result with the
        same text; `child_entries` is never consulted. For this
        membership test only, ``ð``, ``Ð``, ``þ``, and ``Þ`` are treated
        as the same character; no other letter is case-folded, so
        ``Fæder`` still does not match ``fæder``.

    """
    payload = json.loads(document)
    urls: list[str] = []
    for item in payload.get("data", []):
        text = item.get("search") or ""
        folded_text = text.translate(_ETH_THORN_FOLD)
        if all(word.translate(_ETH_THORN_FOLD) in folded_text for word in words):
            urls.append(entry_url(item["id"]))
    return urls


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


def entry_regions(document: str) -> EntryRegions:
    """
    The three independent text regions of an entry page.

    Args:
        document: One entry page's raw HTML.

    Raises:
        MissingRegionError: The ``window.__NUXT__`` payload, its first
            ``body:"..."`` key, its ``search:"..."`` key, or a rendered
            ``btd--entry-sense-example`` element is missing. No other
            field is substituted for a missing one.

    Returns:
        An :class:`EntryRegions` with all three regions filled in.

    """
    script = _nuxt_script(document)
    preview = _first_js_value(script, _BODY_MARKER)
    search_snippet = _first_js_value(script, _SEARCH_MARKER)
    examples = _examples_region(document)
    return EntryRegions(preview=preview, examples=examples, search=search_snippet)


def _search_fields(words: Sequence[str], field: FieldName) -> list[dict]:
    """
    The ``search.fields`` rows for `words`, matching the Vue component's
    data model quoted in the spike note's Step 2: row 0 has no
    ``condition``; every later row is joined to the one before it by
    ``and``.
    """
    rows: list[dict] = []
    for index, word in enumerate(words):
        row: dict = {"query": word, "field": field, "is_regex": False}
        if index >= 1:
            row = {
                "query": word,
                "field": field,
                "condition": "and",
                "is_regex": False,
            }
        rows.append(row)
    return rows


def _search_payload(words: Sequence[str], field: FieldName) -> dict:
    return {
        "minFields": 1,
        "fields": _search_fields(words, field),
        "wordclass": {"include": [], "exclude": []},
        "gender": {"include": [], "exclude": []},
        "subcategory": {"include": [], "exclude": []},
        "volume": None,
    }


def _encode_uri(text: str) -> str:
    """Replicate JavaScript's ``encodeURI`` closely enough for this URL."""
    return quote(text, safe=_ENCODE_URI_SAFE)


def search_url(words: Sequence[str], field: FieldName) -> str:
    """
    The advanced-search POST URL for `words` in `field`.

    Args:
        words: One or two query words, each a row of the search,
            joined by ``and`` when there are two.
        field: ``examples`` or ``fulltext``.

    Returns:
        ``https://bosworthtoller.com/dictionary/api/search/advanced?q=``
        plus the JSON search object, ``encodeURI``-encoded and then
        put through one non-global ``"+"`` -> ``"%2B"`` replace, exactly
        as the spike note's Step 2 quotes the submit code.

    """
    payload = _search_payload(words, field)
    body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    encoded = _encode_uri(body).replace("+", "%2B", 1)
    return f"{_HOST}{_SEARCH_PATH}?q={encoded}"


def resolve_cache_dir(cache_dir: str | Path) -> Path:
    """
    Resolve `cache_dir` to an absolute path.

    Args:
        cache_dir: A cache directory, such as the
            ``bosworth_toller_cache_dir`` setting.

    Returns:
        `cache_dir` unchanged when it is already absolute. Otherwise,
        `cache_dir` resolved against the repository root (not the
        process's current directory).

    """
    path = Path(cache_dir)
    if path.is_absolute():
        return path
    # boslexicon/reconcile/fetch.py -> boslexicon/reconcile -> boslexicon
    # -> the repository root.
    repo_root = Path(__file__).resolve().parents[2]
    return repo_root / path


def _cache_path(cache_dir: Path, url: str) -> Path:
    """
    The cache file for an entry `url`, named after the numeric id in its
    path, e.g. ``000465.html``. Never a name derived from a query word.
    """
    entry_id = url.rsplit("/", 1)[-1]
    return cache_dir / f"{entry_id}.html"


def _headers(user_agent: str) -> dict[str, str]:
    return {"User-Agent": user_agent}


def _request(
    transport: Transport,
    method: str,
    url: str,
    headers: dict[str, str],
    wait_seconds: float,
    sleep: Sleep,
) -> bytes:
    """
    Send one request through `transport`, sleeping `wait_seconds` after
    it. On a 301 or 302, sleep again and request the same `url` once
    more; a second redirect is a failure. Any other non-200 status is
    also a failure.

    Raises:
        FetchError: The request redirected twice in a row, or its final
            status was not 200.

    """
    timeout = Timeout(connect=_CONNECT_TIMEOUT, total=_TOTAL_TIMEOUT)
    response = transport(method, url, headers, timeout)
    sleep(wait_seconds)
    if response.status in _REDIRECT_STATUSES:
        response = transport(method, url, headers, timeout)
        sleep(wait_seconds)
        if response.status in _REDIRECT_STATUSES:
            msg = f"{method} {url} redirected twice in a row."
            raise FetchError(msg)
    if response.status != 200:
        msg = f"{method} {url} returned status {response.status}."
        raise FetchError(msg)
    return response.body


def fetch_entries(
    words: Sequence[str],
    field: FieldName,
    *,
    cache_dir: str | Path,
    wait_seconds: float,
    user_agent: str,
    transport: Transport,
    sleep: Sleep = time.sleep,
) -> list[EntryPage]:
    """
    Search for `words` in `field`, then fetch (or load from cache) every
    matching entry page.

    Args:
        words: One or two query words.
        field: ``examples`` or ``fulltext``.
        cache_dir: Where cached entry pages live. A relative path
            resolves from the repository root.
        wait_seconds: Seconds to sleep after every request `transport`
            makes, including each entry page.
        user_agent: Sent as the ``User-Agent`` header on every request.
        transport: Makes the actual HTTP call. No network of its own in
            tests.
        sleep: Called after every request `transport` makes. Defaults
            to :func:`time.sleep`; tests pass a no-op.

    Side Effects:
        Creates `cache_dir` if it does not exist. Writes a fetched
        (not cache-loaded) entry page's body to its cache file,
        overwriting any smaller, stale file of the same name.

    Raises:
        FetchError: The search request, or any entry page request,
            redirected twice in a row or returned a non-200 status, or
            the search response's body, though a 200, was not the
            expected UTF-8 JSON paginator -- a result page that changed
            shape, or a non-JSON error page served with status 200.

    Returns:
        One :class:`EntryPage` per matching entry, in the order
        :func:`matching_entry_urls` returns them.

    """
    headers = _headers(user_agent)
    endpoint = search_url(words, field)
    search_body = _request(transport, "POST", endpoint, headers, wait_seconds, sleep)
    try:
        document = search_body.decode("utf-8")
        urls = matching_entry_urls(document, words)
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError) as exc:
        msg = f"POST {endpoint} returned a 200 body that is not the expected JSON."
        raise FetchError(msg) from exc

    directory = resolve_cache_dir(cache_dir)

    pages: list[EntryPage] = []
    for url in urls:
        cache_file = _cache_path(directory, url)
        if (
            cache_file.is_file()
            and cache_file.stat().st_size > _CACHE_HIT_MIN_BYTES
        ):
            page_text = cache_file.read_text(encoding="utf-8")
        else:
            page_body = _request(transport, "GET", url, headers, wait_seconds, sleep)
            page_text = page_body.decode("utf-8")
            directory.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(page_text, encoding="utf-8")
        pages.append(EntryPage(url=url, document=page_text))
    return pages
