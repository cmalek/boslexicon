"""Tests for the review screen's entry provider. No test opens a network connection."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from boslexicon.reconcile.ledger import Failure, append_failure, failures_for
from boslexicon.services.bt_parser import BTEntryParser
from boslexicon.services.entry_lookup import LookupFailed
from boslexicon.services.entry_provider import (
    PROBLEM_LOOKUP_FAILED,
    PROBLEM_NO_ENTRY_FOUND,
    PROBLEM_NO_ENTRY_RECORDED,
    PROBLEM_NOT_CACHED,
    PROBLEM_UNREADABLE,
    EntryProvider,
)

FIXTURES = Path(__file__).resolve().parents[1] / "bt" / "fixtures"
FLAG = "UNCERTAIN"


class _FakeLookup:
    """Returns canned ids, or raises the given exception; records calls."""

    def __init__(self, ids: list[str] | None = None, error: Exception | None = None):
        self.ids = ids or []
        self.error = error
        self.calls: list[str] = []
        self.keys: list[str | None] = []

    def find(self, headword_token: str, *, key: str | None = None) -> list[str]:
        self.calls.append(headword_token)
        self.keys.append(key)
        if self.error is not None:
            raise self.error
        return self.ids


def _row(entry_ids: tuple[str, ...] = ()) -> Failure:
    return Failure(
        raw_line="gehende wæs, he was going",
        offset=0,
        flag=FLAG,
        reason="no-match",
        query_words=("gehende", "going"),
        field="examples",
        passage=None,
        entry_ids=entry_ids,
    )


def _provider(
    tmp_path: Path, lookup: _FakeLookup | None = None, pages: tuple[str, ...] = ()
) -> tuple[EntryProvider, _FakeLookup]:
    cache = tmp_path / "cache"
    cache.mkdir(exist_ok=True)
    for page in pages:
        shutil.copy(FIXTURES / f"{page}.html", cache / f"{page}.html")
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    fake = lookup or _FakeLookup()
    provider = EntryProvider(
        BTEntryParser(),
        fake,  # type: ignore[arg-type]
        cache_dir=cache,
        state_dir=state,
    )
    return provider, fake


def test_row_with_one_cached_id_gives_one_entry_and_one_match(tmp_path):
    provider, _ = _provider(tmp_path, pages=("048274",))
    view = provider.for_row(_row(("048274",)))
    assert len(view.entries) == 1
    assert len(view.matches) == 1
    assert view.entries[0].entry_id == "048274"
    assert view.problem is None


def test_row_without_ids_has_no_entry_recorded(tmp_path):
    provider, _ = _provider(tmp_path)
    view = provider.for_row(_row())
    assert view.entries == ()
    assert view.matches == ()
    assert view.problem == PROBLEM_NO_ENTRY_RECORDED == "no entry recorded"


def test_uncached_page_is_a_problem_not_an_exception(tmp_path):
    provider, _ = _provider(tmp_path)
    view = provider.for_row(_row(("048274",)))
    assert view.entries == ()
    assert view.problem == PROBLEM_NOT_CACHED == "page not cached"


def test_row_naming_two_ids_gives_two_entries_and_matches_in_order(tmp_path):
    provider, _ = _provider(tmp_path, pages=("048274", "000465"))
    view = provider.for_row(_row(("000465", "048274")))
    assert [e.entry_id for e in view.entries] == ["000465", "048274"]
    assert len(view.matches) == 2
    assert view.problem is None


def test_unparseable_cached_page_is_a_problem_not_a_crash(tmp_path):
    provider, _ = _provider(tmp_path)
    (tmp_path / "cache" / "048274.html").write_text(
        "<html>nope</html>", encoding="utf-8"
    )
    view = provider.for_row(_row(("048274",)))
    assert view.entries == ()
    assert view.problem == PROBLEM_UNREADABLE == "unreadable page"


def test_undecodable_cached_page_is_unreadable(tmp_path):
    provider, _ = _provider(tmp_path)
    (tmp_path / "cache" / "048274.html").write_bytes(b"\xff\xfe\x00bad")
    view = provider.for_row(_row(("048274",)))
    assert view.problem == PROBLEM_UNREADABLE


def test_readable_page_wins_over_a_missing_one(tmp_path):
    provider, _ = _provider(tmp_path, pages=("048274",))
    view = provider.for_row(_row(("000465", "048274")))
    assert [e.entry_id for e in view.entries] == ["048274"]
    assert len(view.matches) == 1
    assert view.problem is None


def test_readable_page_wins_over_an_unreadable_one(tmp_path):
    provider, _ = _provider(tmp_path, pages=("048274",))
    (tmp_path / "cache" / "000465.html").write_text(
        "<html>nope</html>", encoding="utf-8"
    )
    view = provider.for_row(_row(("000465", "048274")))
    assert [e.entry_id for e in view.entries] == ["048274"]
    assert view.problem is None


def test_all_missing_is_not_cached(tmp_path):
    provider, _ = _provider(tmp_path)
    view = provider.for_row(_row(("000465", "048274")))
    assert view.problem == PROBLEM_NOT_CACHED


def test_missing_plus_unreadable_is_unreadable(tmp_path):
    provider, _ = _provider(tmp_path)
    (tmp_path / "cache" / "000465.html").write_text(
        "<html>nope</html>", encoding="utf-8"
    )
    view = provider.for_row(_row(("000465", "048274")))
    assert view.entries == ()
    assert view.problem == PROBLEM_UNREADABLE


def test_for_row_never_calls_the_lookup(tmp_path):
    fake = _FakeLookup(error=AssertionError("for_row must stay offline"))
    provider, _ = _provider(tmp_path, fake, pages=("048274",))
    provider.for_row(_row(("048274",)))
    provider.for_row(_row())
    provider.for_row(_row(("000465",)))
    assert fake.calls == []


def test_lookup_writes_the_ids_and_returns_the_entry(tmp_path):
    fake = _FakeLookup(["048274"])
    provider, _ = _provider(tmp_path, fake, pages=("048274",))
    row = _row()
    append_failure(tmp_path / "state", row)
    view = provider.lookup(row, "gehende")
    assert fake.calls == ["gehende"]
    assert [e.entry_id for e in view.entries] == ["048274"]
    assert view.problem is None
    (stored,) = failures_for(tmp_path / "state", FLAG)
    assert stored.entry_ids == ("048274",)


def test_lookup_passes_the_record_key_to_find(tmp_path):
    fake = _FakeLookup(["048274"])
    provider, _ = _provider(tmp_path, fake, pages=("048274",))
    row = _row()
    append_failure(tmp_path / "state", row)
    provider.lookup(row, "æf-dȳne", key="aefdyne")
    assert fake.calls == ["æf-dȳne"]
    assert fake.keys == ["aefdyne"]


def test_lookup_with_no_result_writes_nothing(tmp_path):
    fake = _FakeLookup([])
    provider, _ = _provider(tmp_path, fake)
    row = _row()
    append_failure(tmp_path / "state", row)
    view = provider.lookup(row, "gehende")
    assert view.entries == ()
    assert view.problem == PROBLEM_NO_ENTRY_FOUND == "no entry found"
    (stored,) = failures_for(tmp_path / "state", FLAG)
    assert stored.entry_ids == ()


@pytest.mark.parametrize(
    "error",
    [
        LookupFailed("down"),
        OSError("disk full"),
        UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad"),
    ],
)
def test_lookup_failure_of_any_kind_is_a_problem(tmp_path, error):
    provider, _ = _provider(tmp_path, _FakeLookup(error=error))
    row = _row()
    append_failure(tmp_path / "state", row)
    view = provider.lookup(row, "gehende")
    assert view.entries == ()
    assert view.problem == PROBLEM_LOOKUP_FAILED == "lookup failed"
    (stored,) = failures_for(tmp_path / "state", FLAG)
    assert stored.entry_ids == ()


def test_lookup_of_ids_not_cached_reports_the_page_problem(tmp_path):
    provider, _ = _provider(tmp_path, _FakeLookup(["048274"]))
    row = _row()
    append_failure(tmp_path / "state", row)
    view = provider.lookup(row, "gehende")
    assert view.problem == PROBLEM_NOT_CACHED
    (stored,) = failures_for(tmp_path / "state", FLAG)
    assert stored.entry_ids == ("048274",)
