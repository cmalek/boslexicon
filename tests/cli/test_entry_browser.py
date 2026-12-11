"""Tests for the entry browser's pane header: match badge and close call."""

from __future__ import annotations

from boslexicon.cli.review_app.entry_browser import EntryBrowser
from boslexicon.models.bt_entry import BTEntry
from boslexicon.services.entry_provider import EntryView
from boslexicon.services.sense_match import SenseMatch

_MATCH = SenseMatch(path=None, present=(), absent=())


def _view(*scores: float) -> EntryView:
    entries = tuple(
        BTEntry(entry_id=f"{n:06d}", headword="ān-līpig")
        for n in range(1, len(scores) + 1)
    )
    return EntryView(entries, tuple(_MATCH for _ in entries), None, scores)


def _browser(view: EntryView) -> EntryBrowser:
    browser = EntryBrowser()
    browser.show(view)
    return browser


def test_header_shows_the_score_as_a_percentage() -> None:
    title = _browser(_view(0.995, 0.13)).title()
    assert title.startswith("entry 1 of 2 · 000001")
    assert "99% match" in title
    assert "close call" not in title


def test_stepping_shows_the_score_of_the_entry_on_show() -> None:
    browser = _browser(_view(0.995, 0.13))
    browser.step(1)
    title = browser.title()
    assert title.startswith("entry 2 of 2 · 000002")
    assert "13% match" in title


def test_a_single_candidate_shows_no_badge() -> None:
    title = _browser(_view(0.8)).title()
    assert "match" not in title
    assert "close call" not in title


def test_a_view_without_scores_shows_no_badge() -> None:
    entry = BTEntry(entry_id="000001", headword="x")
    view = EntryView((entry, entry), (_MATCH, _MATCH), None)
    assert "match" not in _browser(view).title()


def test_close_top_two_are_marked_on_both_and_not_on_the_third() -> None:
    browser = _browser(_view(0.80, 0.78, 0.10))
    assert "close call" in browser.title()
    browser.step(1)
    assert "close call" in browser.title()
    browser.step(1)
    assert "close call" not in browser.title()
    assert "10% match" in browser.title()


def test_a_clear_margin_is_not_a_close_call() -> None:
    assert "close call" not in _browser(_view(0.80, 0.70)).title()


def test_no_badge_or_close_call_when_nothing_matches_the_line() -> None:
    title = _browser(_view(0.0, 0.0)).title()
    assert "match" not in title
    assert "close call" not in title
