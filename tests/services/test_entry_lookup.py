"""Tests for the headword entry lookup. No test opens a network connection."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from boslexicon.reconcile.fetch import FetchError, Response, Timeout, entry_url
from boslexicon.services.bt_parser import BTEntryParser
from boslexicon.services.entry_lookup import EntryLookup, LookupFailed

FIXTURES = Path(__file__).resolve().parents[1] / "bt" / "fixtures"


def _search_response(entries: list[dict]) -> bytes:
    payload = {"current_page": 1, "data": entries, "total": len(entries)}
    return json.dumps(payload).encode("utf-8")


class _Transport:
    """Serves the fixture pages for any entry GET and a canned search body."""

    def __init__(self, result_ids: list[int], text: str = "gehende"):
        self.calls: list[tuple[str, str]] = []
        self._body = _search_response(
            [{"id": rid, "search": text} for rid in result_ids]
        )

    def __call__(
        self, method: str, url: str, _headers: dict[str, str], _timeout: Timeout
    ) -> Response:
        self.calls.append((method, url))
        if method == "POST":
            return Response(200, self._body)
        name = url.rsplit("/", 1)[-1]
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
