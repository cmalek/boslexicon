"""Tests for the headword entry lookup. No test opens a network connection."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from boslexicon.reconcile.fetch import (
    FetchError,
    Response,
    Timeout,
    entry_url,
    search_url,
)
from boslexicon.services.bt_parser import BTEntryParser
from boslexicon.services.entry_lookup import EntryLookup, LookupFailed

FIXTURES = Path(__file__).resolve().parents[1] / "bt" / "fixtures"


def _search_response(entries: list[dict]) -> bytes:
    payload = {"current_page": 1, "data": entries, "total": len(entries)}
    return json.dumps(payload).encode("utf-8")


class _Transport:
    """Serves the fixture pages for any entry GET and a canned search body."""

    def __init__(
        self,
        result_ids: list[int],
        text: str = "gehende",
        pages: dict[str, bytes] | None = None,
        orthographic: str | None = None,
    ):
        self.calls: list[tuple[str, str]] = []
        self._pages = pages or {}
        items: list[dict] = [{"id": rid, "search": text} for rid in result_ids]
        if orthographic is not None:
            for item in items:
                item["orthographic"] = orthographic
        self._body = _search_response(items)

    def __call__(
        self, method: str, url: str, _headers: dict[str, str], _timeout: Timeout
    ) -> Response:
        self.calls.append((method, url))
        if method == "POST":
            return Response(200, self._body)
        name = url.rsplit("/", 1)[-1]
        if name in self._pages:
            return Response(200, self._pages[name])
        return Response(200, (FIXTURES / f"{name}.html").read_bytes())


def _lookup(tmp_path: Path, transport) -> EntryLookup:
    return EntryLookup(
        BTEntryParser(),
        cache_dir=tmp_path / "cache",
        wait_seconds=0.0,
        user_agent="test-agent",
        transport=transport,
        sleep=lambda _seconds: None,
    )


def test_find_keeps_pages_whose_headword_folds_equal(tmp_path: Path) -> None:
    transport = _Transport([48274, 465])
    assert _lookup(tmp_path, transport).find("gehende") == ["048274"]
    assert ("GET", entry_url(465)) in transport.calls


def test_find_returns_empty_when_nothing_matches(tmp_path: Path) -> None:
    assert _lookup(tmp_path, _Transport([465])).find("gehende") == []
    assert _lookup(tmp_path, _Transport([])).find("gehende") == []


def test_find_raises_lookup_failed_on_fetch_error(tmp_path: Path) -> None:
    def broken(*_args: object) -> Response:
        msg = "connection refused"
        raise FetchError(msg)

    with pytest.raises(LookupFailed):
        _lookup(tmp_path, broken).find("gehende")


def _renamed_page(headword: str) -> bytes:
    """The ``ge-hende`` fixture page with its headword spelled `headword`."""
    page = (FIXTURES / "048274.html").read_text(encoding="utf-8")
    return page.replace("ge-hende", headword).encode("utf-8")


def test_find_matches_an_ascii_ae_key_against_an_ae_headword(tmp_path: Path) -> None:
    # 000465's headword is "æfter-genga"; record keys spell it "aeftergenga".
    # The result's body text does not contain the key, but its headword
    # (``orthographic``) folds equal to it, so the page is fetched.
    transport = _Transport([465], text="body text", orthographic="æfter-genga")
    assert _lookup(tmp_path, transport).find("aeftergenga") == ["000465"]


def test_find_matches_an_ascii_th_key_against_an_eth_headword(tmp_path: Path) -> None:
    transport = _Transport(
        [48274],
        text="body text",
        pages={"048274": _renamed_page("cwīðan")},
        orthographic="cwíðan",
    )
    assert _lookup(tmp_path, transport).find("cwithan") == ["048274"]


def test_find_skips_results_whose_headword_does_not_match(tmp_path: Path) -> None:
    transport = _Transport([48274], text="body text", orthographic="ge-hende")
    assert _lookup(tmp_path, transport).find("aeftergenga") == []
    assert [call for call in transport.calls if call[0] == "GET"] == []


def test_find_sends_the_query_with_acutes_and_accepts_the_key(tmp_path: Path) -> None:
    # The query is the line's own <B> headword; a page whose headword
    # folds equal to either the query or the record key is kept.
    transport = _Transport(
        [48274],
        text="body text",
        pages={"048274": _renamed_page("fæþm")},
        orthographic="fæþm",
    )
    assert _lookup(tmp_path, transport).find("fǣðme", key="faethm") == ["048274"]
    assert transport.calls[0] == ("POST", search_url(["fǽðme"], "headword"))


def test_find_sends_each_macron_as_an_acute_where_it_stands(tmp_path: Path) -> None:
    # The data file marks a diphthong on its second vowel (heāfod), and a
    # first-vowel macron is a hiatus (sīe, Iudēa); the site spells them
    # heáfod, síe and Iudéa.
    transport = _Transport([48274], text="body text", orthographic="ge-hende")
    for word, sent in [("heāfod", "heáfod"), ("sīe", "síe"), ("Iudēa", "Iudéa")]:
        _lookup(tmp_path, transport).find(word)
        assert ("POST", search_url([sent], "headword")) in transport.calls


def test_find_returns_every_matching_page_in_site_order(tmp_path: Path) -> None:
    transport = _Transport([465, 48274], pages={"000465": _renamed_page("ge-hende")})
    assert _lookup(tmp_path, transport).find("gehende") == ["000465", "048274"]


def test_find_logs_a_page_that_does_not_parse(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    transport = _Transport([465, 48274], pages={"000465": b"<html></html>"})
    with caplog.at_level("WARNING", logger="boslexicon.services.entry_lookup"):
        assert _lookup(tmp_path, transport).find("gehende") == ["048274"]
    assert "000465" in caplog.text
