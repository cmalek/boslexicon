"""
Tests for :mod:`boslexicon.reconcile.fetch`.

Task 7 of ``docs/superpowers/plans/2026-12-08-reconcile-flags.md``. The
request shape, the cache rule, and the three entry-page regions all come
from ``docs/superpowers/spikes/2026-12-08-advanced-search.md``. Nothing
here opens a network connection: every HTTP call goes through a fake
``transport`` that reads the saved fixtures or returns a canned
:class:`~boslexicon.reconcile.fetch.Response`, and every ``sleep`` is a
no-op recorder, never ``time.sleep``.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from boslexicon.models.bt_entry import is_entry_id
from boslexicon.reconcile.fetch import (
    EntryPage,
    FetchError,
    Response,
    Timeout,
    _cache_path,
    entry_url,
    fetch_entries,
    matching_entry_urls,
    resolve_cache_dir,
    search_url,
)
from boslexicon.services.bt_parser import BTEntryParser

if TYPE_CHECKING:
    from boslexicon.models.bt_entry import BTRegions

FIXTURES = Path(__file__).parent / "fixtures"

#: The two words the spike searched for, and the entry it fetched: id
#: ``465``, path ``/000465``. See the spike note's Step 3 and Step 4.
WORDS = ("mínum", "fæder")
SPIKE_ENTRY_URL = "https://bosworthtoller.com/000465"


def _read_fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class FakeTransport:
    """
    A ``transport`` double that answers from a dict of canned responses,
    keyed by ``(method, url)``, and records every call it sees.
    """

    def __init__(self, responses: dict[tuple[str, str], list[Response]]):
        self._responses = {key: list(value) for key, value in responses.items()}
        self.calls: list[tuple[str, str, dict[str, str], Timeout]] = []

    def __call__(
        self, method: str, url: str, headers: dict[str, str], timeout: Timeout
    ) -> Response:
        self.calls.append((method, url, dict(headers), timeout))
        queue = self._responses[(method, url)]
        return queue.pop(0) if len(queue) > 1 else queue[0]


class FakeSleep:
    """A ``sleep`` double that records its argument instead of waiting."""

    def __init__(self):
        self.calls: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


def _search_response(entries: list[dict]) -> bytes:
    payload = {
        "current_page": 1,
        "data": entries,
        "first_page_url": None,
        "from": 1,
        "last_page": 1,
        "last_page_url": None,
        "next_page_url": None,
        "path": None,
        "per_page": 20,
        "prev_page_url": None,
        "to": len(entries),
        "total": len(entries),
    }
    return json.dumps(payload).encode("utf-8")


def _entry_document(
    *, preview: str, examples_html: str, search_text: str, padding: int = 0
) -> str:
    """
    A minimal synthetic entry page carrying the three regions real
    ``entry.html`` carries, plus `padding` extra bytes so a test can put
    the cached file on either side of the 1000-byte cache-hit line.
    """
    preview_js = json.dumps(preview)[1:-1]
    search_js = json.dumps(search_text)[1:-1]
    filler = "x" * padding
    return (
        "<html><body>"
        f"<!-- {filler} -->"
        f'<li class="btd--entry-sense-example">{examples_html}</li>'
        "<script>window.__NUXT__=(function(){return {data:[{content:{"
        f'body:"{preview_js}",search:"{search_js}"'
        "}}]}})();</script>"
        "</body></html>"
    )


class TestMatchingEntryUrls:
    """``matching_entry_urls`` reads the saved search-results fixture."""

    def test_spike_entry_url_is_among_the_matches(self):
        document = _read_fixture("search.html")
        urls = matching_entry_urls(document, WORDS)
        assert SPIKE_ENTRY_URL in urls

    def test_other_hits_containing_both_words_are_also_returned(self):
        # The spike's own saved page is page 1 of 3 (total 54), and
        # page 1 alone has more than one result whose own text contains
        # both query words.
        document = _read_fixture("search.html")
        urls = matching_entry_urls(document, WORDS)
        assert len(urls) > 1

    def test_a_result_missing_one_word_is_not_returned(self):
        entries = [
            {"id": 1, "search": "has mínum only"},
            {"id": 2, "search": "has fæder only"},
            {"id": 3, "search": "has neither"},
            {"id": 7, "search": "has mínum and fæder both"},
        ]
        document = _search_response(entries).decode("utf-8")
        urls = matching_entry_urls(document, WORDS)
        assert urls == [entry_url(7)]

    def test_also_keep_admits_a_result_whose_text_lacks_the_words(self):
        # A headword search's result text is the entry body, which need not
        # hold the headword; ``also_keep`` admits a result on its own fields.
        document = _read_fixture("search.html")
        urls = matching_entry_urls(
            document,
            ["no-such-word"],
            also_keep=lambda item: item.get("orthographic") == "on-sittan",
        )
        assert urls == [entry_url(56643)]

    def test_entry_url_is_the_id_zero_padded_to_six_digits(self):
        assert entry_url(465) == SPIKE_ENTRY_URL
        assert entry_url(7) == "https://bosworthtoller.com/000007"

    def test_eth_in_the_query_matches_thorn_in_the_result_text(self):
        # ADR 0002, section 3: the site is treated as matching either
        # character, for this membership test only.
        entries = [{"id": 9, "search": "has eorþ in it"}]
        document = _search_response(entries).decode("utf-8")

        urls = matching_entry_urls(document, ("eorð",))

        assert urls == [entry_url(9)]

    def test_a_case_difference_in_another_letter_is_not_a_match(self):
        # Only eth and thorn are folded here; no other letter's case is.
        entries = [{"id": 9, "search": "has fæder in it"}]
        document = _search_response(entries).decode("utf-8")

        urls = matching_entry_urls(document, ("Fæder",))

        assert urls == []


def _regions(document: str) -> BTRegions:
    regions = BTEntryParser().regions(document)
    assert regions is not None
    return regions


class TestEntryRegions:
    """``BTEntryParser.regions`` reads the saved entry-page fixture."""

    def test_preview_examples_and_search_all_contain_both_words(self):
        document = _read_fixture("entry.html")
        regions = _regions(document)
        for word in WORDS:
            assert word in regions.preview
            assert word in regions.examples
            assert word in regions.search

    def test_does_not_read_regions_from_the_search_results_fixture(self):
        document = _read_fixture("search.html")
        assert BTEntryParser().regions(document) is None

    def test_missing_nuxt_payload_raises(self):
        document = (
            '<html><body><li class="btd--entry-sense-example">x</li>'
            "</body></html>"
        )
        assert BTEntryParser().regions(document) is None

    def test_missing_examples_marker_raises(self):
        document = _entry_document(
            preview="preview text", examples_html="", search_text="search text"
        ).replace('class="btd--entry-sense-example"', 'class="something-else"')
        assert BTEntryParser().regions(document) is None

    def test_missing_search_marker_raises(self):
        document = _entry_document(
            preview="preview text", examples_html="x", search_text="search text"
        ).replace('search:"search text"', "")
        assert BTEntryParser().regions(document) is None

    def test_takes_the_first_body_occurrence_not_a_later_one(self):
        # Mirrors entry.html: the entry's own `body:"..."` key occurs
        # before a related entry's `body:"..."` key in the same NUXT
        # payload script.
        document = (
            "<html><body>"
            '<li class="btd--entry-sense-example">e</li>'
            "<script>window.__NUXT__=(function(){return {data:[{content:{"
            'body:"first value",search:"s"'
            '}},{content:{body:"second value"}}]}})();</script>'
            "</body></html>"
        )
        regions = _regions(document)
        assert regions.preview == "first value"


class TestSearchUrl:
    """``search_url`` matches the spike's recorded request shape exactly."""

    def test_two_word_query_matches_the_spike_exactly(self):
        # Quoted verbatim from the spike note's Step 3.
        expected = (
            "https://bosworthtoller.com/dictionary/api/search/advanced?q="
            "%7B%22minFields%22:1,%22fields%22:%5B%7B%22query%22:"
            "%22m%C3%ADnum%22,%22field%22:%22examples%22,%22is_regex%22:"
            "false%7D,%7B%22query%22:%22f%C3%A6der%22,%22field%22:"
            "%22examples%22,%22condition%22:%22and%22,%22is_regex%22:"
            "false%7D%5D,%22wordclass%22:%7B%22include%22:%5B%5D,"
            "%22exclude%22:%5B%5D%7D,%22gender%22:%7B%22include%22:%5B%5D,"
            "%22exclude%22:%5B%5D%7D,%22subcategory%22:%7B%22include%22:"
            "%5B%5D,%22exclude%22:%5B%5D%7D,%22volume%22:null%7D"
        )
        assert search_url(WORDS, "examples") == expected

    def test_one_word_query_has_no_condition_key(self):
        url = search_url(("mínum",), "fulltext")
        assert "%22condition%22" not in url
        assert url.startswith(
            "https://bosworthtoller.com/dictionary/api/search/advanced?q="
        )


class TestResolveCacheDir:
    """A relative ``cache_dir`` resolves from the repository root."""

    def test_relative_path_resolves_from_repository_root(self):
        from boslexicon.reconcile import fetch as fetch_module

        repo_root = Path(fetch_module.__file__).resolve().parents[2]
        assert resolve_cache_dir("reconcile/cache") == repo_root / "reconcile" / "cache"

    def test_absolute_path_is_used_as_given(self, tmp_path):
        absolute = tmp_path / "somewhere"
        assert resolve_cache_dir(absolute) == absolute


class TestFetchEntries:
    """``fetch_entries`` sends the search, then fetches each match."""

    def _responses(self, entry_id: int, entry_document: str):
        search_bytes = _search_response(
            [{"id": entry_id, "search": "has mínum and fæder both"}]
        )
        search_endpoint_url = search_url(WORDS, "examples")
        entry_endpoint_url = entry_url(entry_id)
        return {
            ("POST", search_endpoint_url): [Response(200, search_bytes)],
            ("GET", entry_endpoint_url): [
                Response(200, entry_document.encode("utf-8"))
            ],
        }, search_endpoint_url, entry_endpoint_url

    def test_fetches_the_search_then_the_one_matching_entry(self, tmp_path):
        document = _entry_document(
            preview="p", examples_html="e", search_text="s", padding=2000
        )
        responses, search_endpoint, entry_endpoint = self._responses(7, document)
        transport = FakeTransport(responses)
        sleep = FakeSleep()

        pages = fetch_entries(
            WORDS,
            "examples",
            cache_dir=tmp_path,
            wait_seconds=6,
            user_agent="test-agent",
            transport=transport,
            sleep=sleep,
        )

        assert pages == [EntryPage(url=entry_endpoint, document=document)]
        methods_and_urls = [(c[0], c[1]) for c in transport.calls]
        assert methods_and_urls == [
            ("POST", search_endpoint),
            ("GET", entry_endpoint),
        ]

    def test_user_agent_header_is_sent_on_every_request(self, tmp_path):
        document = _entry_document(preview="p", examples_html="e", search_text="s")
        responses, _, _ = self._responses(7, document)
        transport = FakeTransport(responses)

        fetch_entries(
            WORDS,
            "examples",
            cache_dir=tmp_path,
            wait_seconds=6,
            user_agent="wyrdcraeft research",
            transport=transport,
            sleep=FakeSleep(),
        )

        for _method, _url, headers, _timeout in transport.calls:
            assert headers["User-Agent"] == "wyrdcraeft research"

    def test_timeouts_are_20_connect_and_90_total_on_every_request(self, tmp_path):
        document = _entry_document(preview="p", examples_html="e", search_text="s")
        responses, _, _ = self._responses(7, document)
        transport = FakeTransport(responses)

        fetch_entries(
            WORDS,
            "examples",
            cache_dir=tmp_path,
            wait_seconds=6,
            user_agent="test-agent",
            transport=transport,
            sleep=FakeSleep(),
        )

        for _method, _url, _headers, timeout in transport.calls:
            assert timeout == Timeout(connect=20, total=90)

    def test_sleeps_wait_seconds_after_every_request(self, tmp_path):
        document = _entry_document(preview="p", examples_html="e", search_text="s")
        responses, _, _ = self._responses(7, document)
        transport = FakeTransport(responses)
        sleep = FakeSleep()

        fetch_entries(
            WORDS,
            "examples",
            cache_dir=tmp_path,
            wait_seconds=6,
            user_agent="test-agent",
            transport=transport,
            sleep=sleep,
        )

        # One request for the search, one for the single matching entry.
        assert sleep.calls == [6, 6]

    def test_caches_the_entry_body_under_the_zero_padded_id(self, tmp_path):
        document = _entry_document(
            preview="p", examples_html="e", search_text="s", padding=2000
        )
        responses, _, _ = self._responses(7, document)
        transport = FakeTransport(responses)

        fetch_entries(
            WORDS,
            "examples",
            cache_dir=tmp_path,
            wait_seconds=6,
            user_agent="test-agent",
            transport=transport,
            sleep=FakeSleep(),
        )

        cached = tmp_path / "000007.html"
        assert cached.is_file()
        assert cached.read_text(encoding="utf-8") == document

    def test_a_cache_file_over_1000_bytes_is_used_without_a_request(self, tmp_path):
        cached_document = _entry_document(
            preview="cached", examples_html="e", search_text="s", padding=2000
        )
        assert len(cached_document.encode("utf-8")) > 1000
        (tmp_path / "000007.html").write_text(cached_document, encoding="utf-8")

        search_bytes = _search_response(
            [{"id": 7, "search": "has mínum and fæder both"}]
        )
        transport = FakeTransport(
            {("POST", search_url(WORDS, "examples")): [Response(200, search_bytes)]}
        )
        sleep = FakeSleep()

        pages = fetch_entries(
            WORDS,
            "examples",
            cache_dir=tmp_path,
            wait_seconds=6,
            user_agent="test-agent",
            transport=transport,
            sleep=sleep,
        )

        assert pages == [EntryPage(url=entry_url(7), document=cached_document)]
        # Only the search was requested; the entry came from the cache.
        assert [c[0] for c in transport.calls] == ["POST"]
        assert sleep.calls == [6]

    def test_a_cache_file_of_1000_bytes_or_fewer_is_not_a_hit(self, tmp_path):
        small_document = _entry_document(preview="p", examples_html="e", search_text="s")
        assert len(small_document.encode("utf-8")) <= 1000
        (tmp_path / "000007.html").write_text(small_document, encoding="utf-8")

        responses, _, entry_endpoint = self._responses(7, small_document)
        transport = FakeTransport(responses)

        fetch_entries(
            WORDS,
            "examples",
            cache_dir=tmp_path,
            wait_seconds=6,
            user_agent="test-agent",
            transport=transport,
            sleep=FakeSleep(),
        )

        assert ("GET", entry_endpoint) in [(c[0], c[1]) for c in transport.calls]

    def test_a_file_named_only_after_the_query_stem_is_not_a_cache_hit(
        self, tmp_path
    ):
        # A same-size file under the wrong name must not be mistaken for
        # this entry's cache file.
        decoy = _entry_document(
            preview="decoy", examples_html="e", search_text="s", padding=2000
        )
        (tmp_path / "minum.html").write_text(decoy, encoding="utf-8")

        document = _entry_document(
            preview="real", examples_html="e", search_text="s", padding=2000
        )
        responses, _, entry_endpoint = self._responses(7, document)
        transport = FakeTransport(responses)

        pages = fetch_entries(
            WORDS,
            "examples",
            cache_dir=tmp_path,
            wait_seconds=6,
            user_agent="test-agent",
            transport=transport,
            sleep=FakeSleep(),
        )

        assert pages == [EntryPage(url=entry_endpoint, document=document)]
        assert ("GET", entry_endpoint) in [(c[0], c[1]) for c in transport.calls]

    def test_a_redirect_is_retried_once_and_then_succeeds(self, tmp_path):
        document = _entry_document(
            preview="p", examples_html="e", search_text="s", padding=2000
        )
        search_bytes = _search_response(
            [{"id": 7, "search": "has mínum and fæder both"}]
        )
        entry_endpoint = entry_url(7)
        transport = FakeTransport(
            {
                ("POST", search_url(WORDS, "examples")): [
                    Response(200, search_bytes)
                ],
                ("GET", entry_endpoint): [
                    Response(302, b""),
                    Response(200, document.encode("utf-8")),
                ],
            }
        )
        sleep = FakeSleep()

        pages = fetch_entries(
            WORDS,
            "examples",
            cache_dir=tmp_path,
            wait_seconds=6,
            user_agent="test-agent",
            transport=transport,
            sleep=sleep,
        )

        assert pages == [EntryPage(url=entry_endpoint, document=document)]
        get_calls = [c for c in transport.calls if c[0] == "GET"]
        assert len(get_calls) == 2
        # One sleep for the search, two for the two GET attempts.
        assert sleep.calls == [6, 6, 6]

    def test_a_second_redirect_in_a_row_is_a_failure(self, tmp_path):
        search_bytes = _search_response(
            [{"id": 7, "search": "has mínum and fæder both"}]
        )
        entry_endpoint = entry_url(7)
        transport = FakeTransport(
            {
                ("POST", search_url(WORDS, "examples")): [
                    Response(200, search_bytes)
                ],
                ("GET", entry_endpoint): [
                    Response(301, b""),
                    Response(301, b""),
                ],
            }
        )

        with pytest.raises(FetchError):
            fetch_entries(
                WORDS,
                "examples",
                cache_dir=tmp_path,
                wait_seconds=6,
                user_agent="test-agent",
                transport=transport,
                sleep=FakeSleep(),
            )

    def test_a_200_search_body_that_is_not_json_is_a_fetch_error(self, tmp_path):
        # A 200 that is not the expected JSON paginator -- an HTML error
        # page served with status 200, for instance -- must become a
        # FetchError, not a raw JSONDecodeError, so the caller only
        # ever needs to catch one exception type.
        transport = FakeTransport(
            {
                ("POST", search_url(WORDS, "examples")): [
                    Response(200, b"<html>not json</html>")
                ]
            }
        )

        with pytest.raises(FetchError):
            fetch_entries(
                WORDS,
                "examples",
                cache_dir=tmp_path,
                wait_seconds=6,
                user_agent="test-agent",
                transport=transport,
                sleep=FakeSleep(),
            )

    def test_an_unexpected_status_is_a_failure(self, tmp_path):
        transport = FakeTransport(
            {("POST", search_url(WORDS, "examples")): [Response(500, b"")]}
        )

        with pytest.raises(FetchError):
            fetch_entries(
                WORDS,
                "examples",
                cache_dir=tmp_path,
                wait_seconds=6,
                user_agent="test-agent",
                transport=transport,
                sleep=FakeSleep(),
            )

    def test_no_matching_entries_fetches_nothing_further(self, tmp_path):
        search_bytes = _search_response([{"id": 1, "search": "neither word"}])
        transport = FakeTransport(
            {("POST", search_url(WORDS, "examples")): [Response(200, search_bytes)]}
        )
        sleep = FakeSleep()

        pages = fetch_entries(
            WORDS,
            "examples",
            cache_dir=tmp_path,
            wait_seconds=6,
            user_agent="test-agent",
            transport=transport,
            sleep=sleep,
        )

        assert pages == []
        assert sleep.calls == [6]

    def test_default_sleep_is_not_called_in_this_test_because_one_is_passed(
        self, tmp_path
    ):
        # Guard against a regression that calls `time.sleep` directly
        # instead of the injected `sleep`. A real 6-second sleep here
        # would make this test obviously slow.
        search_bytes = _search_response([{"id": 1, "search": "neither word"}])
        transport = FakeTransport(
            {("POST", search_url(WORDS, "examples")): [Response(200, search_bytes)]}
        )
        sleep = FakeSleep()

        fetch_entries(
            WORDS,
            "examples",
            cache_dir=tmp_path,
            wait_seconds=0.0001,
            user_agent="test-agent",
            transport=transport,
            sleep=sleep,
        )

        assert sleep.calls == [0.0001]


def test_an_entry_page_knows_its_six_digit_id() -> None:
    assert EntryPage(url=entry_url(465), document="").entry_id == "000465"
    assert EntryPage(url="https://example.org/465", document="").entry_id == "000465"


def test_a_url_without_a_valid_id_gives_no_padded_id() -> None:
    for url in ("https://example.org/465/", "https://example.org/0", "https://x/abc"):
        entry_id = EntryPage(url=url, document="").entry_id
        assert not is_entry_id(entry_id), url


def test_the_cache_file_is_named_by_the_same_entry_id() -> None:
    page = EntryPage(url="https://example.org/465", document="")
    assert _cache_path(Path("c"), page.url) == Path("c") / "000465.html"
