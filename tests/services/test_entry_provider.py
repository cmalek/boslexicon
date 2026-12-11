"""Tests for the review screen's entry provider. No test opens a network connection."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from boslexicon.models.bt_entry import (
    BTEntry,
    BTEtymology,
    BTExample,
    BTInline,
    BTSense,
)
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
    EntryView,
)
from boslexicon.services.sense_match import SenseMatch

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


def test_row_naming_two_ids_gives_two_entries_and_matches_best_first(tmp_path):
    provider, _ = _provider(tmp_path, pages=("048274", "000465"))
    for ids in (("000465", "048274"), ("048274", "000465")):
        view = provider.for_row(_row(ids))
        # The row's text is about gehende, so 048274 leads whatever the ids' order.
        assert [e.entry_id for e in view.entries] == ["048274", "000465"]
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
    assert view.detail == str(error)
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


class _EntriesById:
    """A parser stand-in that returns prepared entries, whatever the page says."""

    def __init__(self, entries: dict[str, BTEntry]) -> None:
        self.entries = entries

    def parse(self, _document: str, entry_id: str) -> BTEntry:
        return self.entries[entry_id]


ANLIPIG_LINE = (
    "anlipig@<B>ān-līpig</B> <I>Add: Single;</I> singulus:--ǣnlīpige men "
    "<I>singuli homines,</I> Ælfc. Gr. 284, 5. "
    "[<I>Orm.</I> UNCERTAIN ainlepi; : <I>A.R.</I> onlepi, elpi]"
)


def _plain_entry() -> BTEntry:
    return BTEntry(
        entry_id="001897",
        headword="ān-līpig",
        senses=[
            BTSense(
                label="I.",
                definition=[
                    BTInline(text="single, sole, solitary, private, particular")
                ],
            )
        ],
    )


def _addendum_entry() -> BTEntry:
    return BTEntry(
        entry_id="038770",
        headword="ān-līpig",
        preface="Add: Single; singulus",
        senses=[
            BTSense(
                label="I.",
                examples=[
                    BTExample(
                        original=[BTInline(text="ǣnlīpige men")],
                        translation="singuli homines",
                        references=["Ælfc. Gr. 284, 5"],
                    )
                ],
            )
        ],
        etymology=BTEtymology(text="Orm. ainlepi; A.R. onlepi, elpi"),
    )


def _ranked_provider(tmp_path: Path) -> EntryProvider:
    cache = tmp_path / "cache"
    cache.mkdir(exist_ok=True)
    for entry_id in ("001897", "038770"):
        (cache / f"{entry_id}.html").write_text("page", encoding="utf-8")
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    parser = _EntriesById({"001897": _plain_entry(), "038770": _addendum_entry()})
    return EntryProvider(
        parser,  # type: ignore[arg-type]
        _FakeLookup(),  # type: ignore[arg-type]
        cache_dir=cache,
        state_dir=state,
    )


def _anlipig_row(*entry_ids: str) -> Failure:
    return Failure(
        raw_line=ANLIPIG_LINE,
        offset=ANLIPIG_LINE.index(FLAG),
        flag=FLAG,
        reason="no-match",
        query_words=("ǣnlīpige", "singuli"),
        field="examples",
        passage=None,
        entry_ids=entry_ids,
    )


def test_candidates_are_listed_best_match_first_with_their_scores(tmp_path):
    provider = _ranked_provider(tmp_path)
    view = provider.for_row(_anlipig_row("001897", "038770"))
    assert [e.entry_id for e in view.entries] == ["038770", "001897"]
    assert len(view.scores) == 2
    assert view.scores[0] > 0.9
    assert view.scores[0] > view.scores[1]


def test_each_sense_match_belongs_to_the_entry_at_its_position(tmp_path):
    provider = _ranked_provider(tmp_path)
    view = provider.for_row(_anlipig_row("001897", "038770"))
    # The query words occur only in the addendum, which is now first.
    assert view.matches[0].path == (0,)
    assert view.matches[0].absent == ()
    assert view.matches[1].path is None


def test_a_single_candidate_has_one_score(tmp_path):
    provider = _ranked_provider(tmp_path)
    view = provider.for_row(_anlipig_row("038770"))
    assert len(view.scores) == 1


def test_a_view_without_entries_has_no_scores(tmp_path):
    provider = _ranked_provider(tmp_path)
    assert provider.for_row(_anlipig_row()).scores == ()


def test_close_call_needs_two_scores_less_than_the_margin_apart():
    entry = BTEntry(entry_id="000001", headword="x")
    match = SenseMatch(path=None, present=(), absent=())
    two = (entry, entry)
    assert EntryView(two, (match, match), None, (0.50, 0.46)).close_call
    assert not EntryView(two, (match, match), None, (0.50, 0.40)).close_call
    assert not EntryView((entry,), (match,), None, (0.5,)).close_call
    assert not EntryView((), (), None).close_call


def test_a_margin_of_exactly_five_points_is_not_a_close_call_despite_float_noise():
    entry = BTEntry(entry_id="000001", headword="x")
    match = SenseMatch(path=None, present=(), absent=())
    # 0.70 - 0.65 is 0.04999999999999993 in floating point.
    view = EntryView((entry, entry), (match, match), None, (0.70, 0.65))
    assert not view.close_call


def test_all_zero_scores_are_not_a_close_call():
    entry = BTEntry(entry_id="000001", headword="x")
    match = SenseMatch(path=None, present=(), absent=())
    view = EntryView((entry, entry), (match, match), None, (0.0, 0.0))
    assert not view.close_call


def test_flag_in_an_etymology_bracket_is_matched_against_the_shown_entrys_etymology(
    tmp_path,
):
    provider = _ranked_provider(tmp_path)
    line = ANLIPIG_LINE.replace("UNCERTAIN ainlepi", "[UNCERTAIN]ainlepi")
    row = Failure(
        raw_line=line,
        offset=line.index(FLAG),
        flag=FLAG,
        reason="anchor",
        # Words from outside the bracket, which no sense of either entry holds.
        query_words=("ǣnlȳpige", "munecas"),
        field="examples",
        passage=None,
        entry_ids=("001897", "038770"),
    )
    view = provider.for_row(row)
    assert view.entries[0].entry_id == "038770"
    assert view.matches[0].path is None
    assert view.matches[0].etymology == ("ainlepi", "onlepi", "elpi")
    assert view.matches[1].etymology == ()


def test_flag_outside_any_bracket_is_not_matched_against_the_etymology(tmp_path):
    provider = _ranked_provider(tmp_path)
    line = "anlipig@" + ANLIPIG_LINE.split("@")[1].replace("[", "(").replace("]", ")")
    row = Failure(
        raw_line=line,
        offset=line.index(FLAG),
        flag=FLAG,
        reason="anchor",
        query_words=("ǣnlȳpige", "munecas"),
        field="examples",
        passage=None,
        entry_ids=("038770",),
    )
    assert provider.for_row(row).matches[0].etymology == ()


#: Six fullwidth digits: ``str.isdigit`` accepts them, a file name must not.
FULLWIDTH_ID = "\uff10\uff14\uff18\uff12\uff17\uff14"


@pytest.mark.parametrize("bad", ["../048274", "48274", "04827a", FULLWIDTH_ID])
def test_an_entry_id_that_is_not_six_ascii_digits_is_never_read(tmp_path, bad):
    provider, _ = _provider(tmp_path)
    # A real page sits where a path-escaping id would land.
    shutil.copy(FIXTURES / "048274.html", tmp_path / "048274.html")
    shutil.copy(FIXTURES / "048274.html", tmp_path / "cache" / "48274.html")
    view = provider.for_row(_row((bad,)))
    assert view.entries == ()
    assert view.problem == PROBLEM_NOT_CACHED


def test_lookup_with_several_ids_records_and_shows_them_all(tmp_path):
    fake = _FakeLookup(["048274", "000465"])
    provider, _ = _provider(tmp_path, fake, pages=("048274", "000465"))
    row = _row()
    append_failure(tmp_path / "state", row)
    view = provider.lookup(row, "gehende")
    assert sorted(e.entry_id for e in view.entries) == ["000465", "048274"]
    assert len(view.matches) == len(view.scores) == 2
    (stored,) = failures_for(tmp_path / "state", FLAG)
    assert stored.entry_ids == ("048274", "000465")
