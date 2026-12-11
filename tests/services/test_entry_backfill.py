"""Tests for linking ledger rows to cached entry pages. No network."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from boslexicon.reconcile.ledger import (
    Failure,
    _load_ledger,
    _save_ledger,
)
from boslexicon.services.bt_parser import BTEntryParser
from boslexicon.services.entry_backfill import EntryBackfill

FIXTURES = Path(__file__).resolve().parents[1] / "bt" / "fixtures"
FLAG = "UNCERTAIN"


def _row(
    n: int,
    words: tuple[str, ...],
    entry_ids: tuple[str, ...] = (),
    flag: str = FLAG,
) -> Failure:
    line = f"line {n} {flag} text"
    return Failure(
        raw_line=line,
        offset=line.index(flag),
        flag=flag,
        reason="anchor",
        query_words=words,
        field="fulltext",
        passage=None,
        entry_ids=entry_ids,
    )


@pytest.fixture
def cache(tmp_path: Path) -> Path:
    directory = tmp_path / "cache"
    directory.mkdir()
    for name in ("048274", "000465"):
        shutil.copy(FIXTURES / f"{name}.html", directory / f"{name}.html")
    return directory


def _backfill(tmp_path: Path, cache: Path) -> EntryBackfill:
    return EntryBackfill(BTEntryParser(), cache_dir=cache, state_dir=tmp_path / "state")


def _seed(tmp_path: Path, rows: list[Failure]) -> None:
    state = tmp_path / "state"
    state.mkdir()
    _save_ledger(state, rows)


def _ids(tmp_path: Path) -> list[tuple[str, ...]]:
    return [row.entry_ids for row in _load_ledger(tmp_path / "state")]


def test_row_whose_words_all_occur_in_one_search_region_gets_that_id(
    tmp_path: Path, cache: Path
) -> None:
    # Macron query word: to_acute turns it into the page's acute form, and
    # the eth-thorn fold lets ``ð`` in the page meet ``þ`` in the query.
    _seed(tmp_path, [_row(1, ("þǣre", "gehende"))])
    assert _backfill(tmp_path, cache).run(FLAG).linked == 1
    assert _ids(tmp_path) == [("048274",)]


def test_row_matching_several_pages_gets_every_id_sorted(
    tmp_path: Path, cache: Path
) -> None:
    _seed(tmp_path, [_row(1, ("Ælfc.",))])
    assert _backfill(tmp_path, cache).run(FLAG).linked == 1
    assert _ids(tmp_path) == [("000465", "048274")]


def test_row_matching_no_cached_page_is_unchanged(tmp_path: Path, cache: Path) -> None:
    _seed(tmp_path, [_row(1, ("gehende", "posthumus"))])
    assert _backfill(tmp_path, cache).run(FLAG).linked == 0
    assert _ids(tmp_path) == [()]


def test_row_without_query_words_is_unchanged(tmp_path: Path, cache: Path) -> None:
    _seed(tmp_path, [_row(1, ())])
    assert _backfill(tmp_path, cache).run(FLAG).linked == 0
    assert _ids(tmp_path) == [()]


def test_row_that_already_has_ids_is_unchanged(tmp_path: Path, cache: Path) -> None:
    _seed(tmp_path, [_row(1, ("gehende",), entry_ids=("999999",))])
    assert _backfill(tmp_path, cache).run(FLAG).linked == 0
    assert _ids(tmp_path) == [("999999",)]


def test_other_flags_rows_are_unchanged(tmp_path: Path, cache: Path) -> None:
    _seed(tmp_path, [_row(1, ("gehende",), flag="ILLEGIBLE")])
    assert _backfill(tmp_path, cache).run(FLAG).linked == 0
    assert _ids(tmp_path) == [()]


def test_second_run_changes_nothing(tmp_path: Path, cache: Path) -> None:
    _seed(tmp_path, [_row(1, ("gehende",)), _row(2, ("nowhere",))])
    backfill = _backfill(tmp_path, cache)
    assert backfill.run(FLAG).linked == 1
    before = (tmp_path / "state" / "ledger.json").read_bytes()
    assert backfill.run(FLAG).linked == 0
    assert (tmp_path / "state" / "ledger.json").read_bytes() == before


def test_unlinked_counts_the_flags_rows_without_ids(
    tmp_path: Path, cache: Path
) -> None:
    _seed(
        tmp_path,
        [_row(1, ("gehende",)), _row(2, (), entry_ids=("1",)), _row(3, ("x",))],
    )
    backfill = _backfill(tmp_path, cache)
    assert backfill.unlinked(FLAG) == 2
    backfill.run(FLAG)
    assert backfill.unlinked(FLAG) == 1


def test_pages_without_a_search_region_and_other_files_are_skipped(
    tmp_path: Path, cache: Path
) -> None:
    (cache / "000001.html").write_text("<html><body>nothing</body></html>")
    (cache / "notes.txt").write_text("gehende")
    _seed(tmp_path, [_row(1, ("gehende",))])
    assert _backfill(tmp_path, cache).run(FLAG).linked == 1
    assert _ids(tmp_path) == [("048274",)]


def test_missing_cache_dir_links_nothing(tmp_path: Path) -> None:
    _seed(tmp_path, [_row(1, ("gehende",))])
    backfill = EntryBackfill(
        BTEntryParser(), cache_dir=tmp_path / "none", state_dir=tmp_path / "state"
    )
    assert backfill.run(FLAG).linked == 0


def test_an_unreadable_cache_page_is_skipped_and_counted(
    tmp_path: Path, cache: Path
) -> None:
    (cache / "000001.html").write_bytes(b"\xff\xfe\x00 not utf-8")
    _seed(tmp_path, [_row(1, ("gehende",))])
    result = _backfill(tmp_path, cache).run(FLAG)
    assert (result.linked, result.unreadable) == (1, 1)
    assert _ids(tmp_path) == [("048274",)]


def test_a_row_sharing_an_instance_with_a_linked_row_keeps_its_ids(
    tmp_path: Path, cache: Path
) -> None:
    linked = _row(1, ("gehende",), entry_ids=("000465",))
    pending = _row(1, ("gehende",))
    _seed(tmp_path, [linked, pending])
    assert _backfill(tmp_path, cache).run(FLAG).linked == 1
    assert _ids(tmp_path) == [("000465",), ("048274",)]


def test_unlinked_leaves_out_rows_without_query_words(
    tmp_path: Path, cache: Path
) -> None:
    # A row with no query words can never be linked, so it is not in "of M".
    _seed(tmp_path, [_row(1, ("gehende",)), _row(2, ())])
    assert _backfill(tmp_path, cache).unlinked(FLAG) == 1
