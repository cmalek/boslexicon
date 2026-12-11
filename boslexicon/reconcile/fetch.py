"""
Fetch bosworthtoller.com advanced-search results and entry pages, and
cache entry pages on disk by their numeric id.

The request shape (method, URL, and the single ``q`` parameter) and the
cache-hit rule come from
``docs/superpowers/spikes/2026-12-08-advanced-search.md``. The three
text regions of an entry page are read by
:meth:`boslexicon.services.bt_parser.BTEntryParser.regions`. This module
does not read ``data/oe_bt.txt`` and does not choose a query; see
:mod:`boslexicon.reconcile.query` for that. It never opens a network
connection itself: every HTTP call goes through a caller-supplied
``transport`` callable, so tests can run against saved fixtures.
"""
from __future__ import annotations

import json
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote

from boslexicon.reconcile.query import FieldName
from boslexicon.services.folding import ETH_THORN_FOLD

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


#: How many digits an entry id has.
ENTRY_ID_DIGITS = 6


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

    @property
    def entry_id(self) -> str:
        """
        The page's entry id.

        Returns:
            See :func:`entry_id_from_url`.

        """
        return entry_id_from_url(self.url)


def entry_id_from_url(url: str) -> str:
    """
    Read the entry id from an entry page URL; the one derivation of it.

    Args:
        url: An entry page URL, such as ``https://bosworthtoller.com/465``.

    Returns:
        The last path segment zero-padded to six digits when it is one to
        six ASCII digits and not all zeros; otherwise the segment as it
        is (empty for a trailing slash), which is not a valid entry id.

    """
    segment = url.rsplit("/", 1)[-1]
    valid = 0 < len(segment) <= ENTRY_ID_DIGITS and segment.isascii()
    if valid and segment.isdigit() and segment.strip("0"):
        return segment.zfill(ENTRY_ID_DIGITS)
    return segment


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


def fold_eth_thorn(text: str) -> str:
    """
    `text` with ``ð``, ``Ð``, ``þ``, and ``Þ`` all read as ``þ``.

    Args:
        text: Any text.

    Returns:
        `text` with only those four letters changed.

    """
    return text.translate(ETH_THORN_FOLD)


def contains_all_words(folded_text: str, words: Sequence[str]) -> bool:
    """
    The membership test of :func:`matching_entry_urls`: every word is a
    literal substring of the text, after the eth-thorn fold.

    Args:
        folded_text: Text already passed through :func:`fold_eth_thorn`.
        words: The query words, as literal substrings to look for. They
            are folded here.

    Returns:
        ``True`` when every word occurs in `folded_text`.

    """
    return all(fold_eth_thorn(word) in folded_text for word in words)


#: Decides from one search result's JSON object whether to keep it even
#: though its ``search`` text lacks a query word.
ResultFilter = Callable[[dict], bool]


def matching_entry_urls(
    document: str, words: Sequence[str], *, also_keep: ResultFilter | None = None
) -> list[str]:
    """
    Every entry URL in a search-results `document` whose own ``search``
    text contains every word in `words`, or that `also_keep` accepts.

    Args:
        document: The advanced-search endpoint's JSON response body,
            as text: a Laravel-style paginator with a ``data`` array.
        words: The query words, as literal substrings to look for.

    Keyword Args:
        also_keep: Called with each result whose text lacks a word; a
            ``True`` answer keeps the result. A headword search uses it,
            because a result's ``search`` text is the entry body, which
            need not contain the headword.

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
        folded_text = fold_eth_thorn(item.get("search") or "")
        if contains_all_words(folded_text, words) or (
            also_keep is not None and also_keep(item)
        ):
            urls.append(entry_url(item["id"]))
    return urls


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
        field: ``examples``, ``fulltext``, or ``headword``.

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
    The cache file for an entry `url`, named after the id in its path.

    Never a name derived from a query word.

    Args:
        cache_dir: The entry-page cache directory.
        url: The entry page URL.

    Returns:
        ``cache_dir / "<id>.html"`` with the id from
        :func:`entry_id_from_url`, e.g. ``000465.html``.

    """
    return cache_dir / f"{entry_id_from_url(url)}.html"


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
    also_keep: ResultFilter | None = None,
) -> list[EntryPage]:
    """
    Search for `words` in `field`, then fetch (or load from cache) every
    matching entry page.

    Args:
        words: One or two query words.
        field: ``examples``, ``fulltext``, or ``headword``.
        cache_dir: Where cached entry pages live. A relative path
            resolves from the repository root.
        wait_seconds: Seconds to sleep after every request `transport`
            makes, including each entry page.
        user_agent: Sent as the ``User-Agent`` header on every request.
        transport: Makes the actual HTTP call; tests pass a fake.
        sleep: Called after every request; defaults to :func:`time.sleep`.
        also_keep: Passed to :func:`matching_entry_urls`.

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
        urls = matching_entry_urls(document, words, also_keep=also_keep)
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError) as exc:
        msg = f"POST {endpoint} returned a 200 body that is not the expected JSON."
        raise FetchError(msg) from exc

    directory = resolve_cache_dir(cache_dir)

    def get(url: str) -> bytes:
        return _request(transport, "GET", url, headers, wait_seconds, sleep)

    return [EntryPage(url, _load_page(directory, url, get)) for url in urls]


def _load_page(directory: Path, url: str, get: Callable[[str], bytes]) -> str:
    """
    Read an entry page from the cache, or fetch it and cache it.

    Args:
        directory: The resolved cache directory.
        url: The entry page's URL.
        get: Requests a URL and returns the response body.

    Side Effects:
        On a cache miss, creates `directory` if needed and writes the page
        to its cache file, overwriting a smaller, stale file.

    Returns:
        The page text.

    """
    cache_file = _cache_path(directory, url)
    if cache_file.is_file() and cache_file.stat().st_size > _CACHE_HIT_MIN_BYTES:
        return cache_file.read_text(encoding="utf-8")
    page_text = get(url).decode("utf-8")
    directory.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(page_text, encoding="utf-8")
    return page_text
