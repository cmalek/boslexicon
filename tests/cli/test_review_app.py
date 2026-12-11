"""
Pilot tests for :class:`boslexicon.cli.review_app.app.ReviewApp`.

Every test builds a ledger and a data file under ``tmp_path`` and passes a
fake entry provider; no test touches the network or the repository's data.
"""

from __future__ import annotations

import ast
import asyncio
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from textual.widgets import Footer, ProgressBar, Static, TextArea
from textual.widgets._footer import FooterKey
from textual.worker import WorkerState

from boslexicon.cli.review_app import app as app_module
from boslexicon.cli.review_app.app import (
    REVIEW_BINDINGS,
    InsertButton,
    ReviewApp,
)
from boslexicon.cli.review_app.entry_pane import render_no_entry
from boslexicon.cli.review_app.reasons import REASON_WORDS
from boslexicon.cli.review_app.snippet_field import SnippetField
from boslexicon.models.bt_entry import BTEntry, BTExample, BTInline, BTSense
from boslexicon.reconcile import edit, ledger, resolve
from boslexicon.reconcile.ledger import Failure, _save_ledger, failures_for
from boslexicon.services import review_session
from boslexicon.services.entry_provider import (
    PROBLEM_NO_ENTRY_RECORDED,
    PROBLEMS,
    EntryView,
)
from boslexicon.services.review_session import ReviewSession
from boslexicon.services.sense_match import SenseMatch

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from textual.pilot import Pilot

FLAG = "UNCERTAIN"
_WORDS = "lorem ipsum dolor sit amet consectetur adipiscing elit sed do "
NO_ENTRY = EntryView((), (), PROBLEM_NO_ENTRY_RECORDED)


def _filler(length: int) -> str:
    return (_WORDS * (length // len(_WORDS) + 1))[:length]


def _line(head: str, flag_offsets: list[int], length: int = 1500) -> str:
    """Build ``head@`` plus filler with the flag planted at each offset."""
    raw = head + "@" + _filler(length)
    for off in flag_offsets:
        raw = raw[:off] + FLAG + raw[off + len(FLAG) :]
    return raw


def _row(raw: str, offset: int, **kwargs: Any) -> Failure:
    values: dict[str, Any] = {
        "reason": "anchor",
        "query_words": (),
        "field": None,
        "passage": None,
    }
    values.update(kwargs)
    return Failure(raw_line=raw, offset=offset, flag=FLAG, **values)


def _session(tmp_path: Path, lines: list[str], rows: list[Failure]) -> ReviewSession:
    data = tmp_path / "data.txt"
    data.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _save_ledger(tmp_path, rows)
    return ReviewSession(data, tmp_path, FLAG)


def _two_lines(tmp_path: Path) -> ReviewSession:
    a, b = _line("alpha", [700]), _line("beta", [700])
    return _session(tmp_path, [a, b], [_row(a, 700), _row(b, 700)])


def _entry(entry_id: str, headword: str, definition: str = "a thing") -> BTEntry:
    return BTEntry(
        entry_id=entry_id,
        headword=headword,
        senses=[
            BTSense(label="I.", definition=[BTInline(text=definition, kind="plain")]),
            BTSense(
                label="II.",
                definition=[BTInline(text="other", kind="plain")],
                examples=[BTExample(original=[BTInline(text="hidden", kind="plain")])],
            ),
        ],
    )


def _view(*entries: BTEntry) -> EntryView:
    match = SenseMatch(path=(0,), present=(), absent=())
    return EntryView(tuple(entries), tuple(match for _ in entries), None)


class FakeEntries:
    """An entry provider that records calls and never goes online."""

    def __init__(
        self,
        view: EntryView = NO_ENTRY,
        found: EntryView | None = None,
        gate: threading.Event | None = None,
    ) -> None:
        self.view = view
        self.found = found or view
        self.gate = gate
        self.rows: list[Failure] = []
        self.lookups: list[str] = []
        self.keys: list[str | None] = []

    def for_row(self, failure: Failure) -> EntryView:
        self.rows.append(failure)
        return self.view

    def lookup(
        self,
        failure: Failure,  # noqa: ARG002
        headword: str,
        key: str | None = None,
    ) -> EntryView:
        self.lookups.append(headword)
        self.keys.append(key)
        if self.gate is not None:
            self.gate.wait(10)
        return self.found


def _run(
    session: ReviewSession,
    scenario: Callable[[Pilot[None], ReviewApp], Awaitable[Any]],
    entries: FakeEntries | None = None,
    size: tuple[int, int] = (120, 40),
) -> Any:
    async def _go() -> Any:
        app = ReviewApp(session, entries or FakeEntries())
        async with app.run_test(size=size) as pilot:
            await pilot.pause()
            return await scenario(pilot, app)

    return asyncio.run(_go())


def _plain(app: ReviewApp, selector: str) -> str:
    return str(app.query_one(selector, Static).content)


def _status(app: ReviewApp) -> str:
    return _plain(app, "#status")


def _reason_literals(module_file: str) -> set[str]:
    """Collect the reason strings ``_fail``, ``_failed`` and ``or`` defaults pass."""
    tree = ast.parse(Path(module_file).read_text(encoding="utf-8"))
    found: set[str] = set()
    positions = {"_fail": 1, "_failed": 2}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            index = positions.get(node.func.id)
            if index is not None and len(node.args) > index:
                arg = node.args[index]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    found.add(arg.value)
                if isinstance(arg, ast.BoolOp):
                    found.update(
                        v.value
                        for v in arg.values
                        if isinstance(v, ast.Constant) and isinstance(v.value, str)
                    )
            for keyword in node.keywords:
                value = keyword.value
                if (
                    keyword.arg == "reason"
                    and isinstance(value, ast.Constant)
                    and isinstance(value.value, str)
                ):
                    found.add(value.value)
    return found


# Header and reason strip ---------------------------------------------------


def test_header_shows_key_line_flag_reason_counts_and_progress(tmp_path) -> None:
    raw = _line("alpha", [300, 900, 1400], length=2000)
    other = _line("beta", [700])
    rows = [
        _row(
            raw, 300, reason="shared-line", query_words=("wōd", "sæ"), field="examples"
        ),
        _row(raw, 900, reason="shared-line"),
        _row(raw, 1400, reason="shared-line"),
        _row(other, 700, passage="the site text"),
    ]
    session = _session(tmp_path, [raw, other], rows)

    async def scenario(pilot, app):
        first = _plain(app, "#header"), _plain(app, "#reasons")
        await pilot.press("ctrl+n")
        second = _plain(app, "#header")
        bar = app.query_one(ProgressBar)
        progress = bar.total, bar.progress
        await pilot.press("ctrl+n", "ctrl+n")
        third = _plain(app, "#reasons")
        return first, second, progress, third

    (header, reasons), second, bar, passage_strip = _run(session, scenario)
    assert header.startswith("alpha")
    assert "line 1" in header
    assert FLAG in header
    assert "shared-line" in header
    assert "saved 0 / skipped 0 / remaining 4" in header
    assert "flag 1 of 3 on this line" in header
    assert REASON_WORDS["shared-line"] in reasons
    assert "searched: wōd sæ in examples" in reasons
    assert "flag 2 of 3 on this line" in second
    assert "skipped 1" in second
    assert bar == (4, 1)
    assert "site passage: the site text" in passage_strip


def test_every_ledger_reason_has_words() -> None:
    reasons = _reason_literals(edit.__file__) | _reason_literals(resolve.__file__)
    # The scan must see the reasons ADR 0002 and ADR 0004 name.
    assert {"anchor", "shared-line", "tag", "italic", "boundary"} <= reasons
    assert {"region", "no-query", "fetch", "flag", "file", "newline"} <= reasons
    missing = reasons - REASON_WORDS.keys()
    assert not missing
    assert all(words.strip() for words in REASON_WORDS.values())


# The field -----------------------------------------------------------------


def test_snippet_is_prefilled_and_flag_selected(tmp_path) -> None:
    session = _two_lines(tmp_path)
    step = session.current
    assert step is not None

    async def scenario(pilot, app):
        field = app.query_one(SnippetField)
        before = field.text, field.selected_text, app.focused is field
        await pilot.press("x")
        return before, field.text

    (text, selected, focused), typed = _run(session, scenario)
    assert text == step.snippet
    assert selected == FLAG
    assert focused
    assert typed == step.snippet.replace(FLAG, "x", 1)


def test_ctrl_s_saves_and_advances(tmp_path) -> None:
    session = _two_lines(tmp_path)

    async def scenario(pilot, app):
        await pilot.press("f", "i", "x", "ctrl+s")
        await pilot.pause()
        return _plain(app, "#header"), _status(app), app.query_one(SnippetField).text

    header, status, text = _run(session, scenario)
    assert header.startswith("beta")
    assert "saved 1" in header
    assert status == "saved — 1 cleared"
    assert FLAG in text
    data = session.data_file.read_text(encoding="utf-8")
    assert data.splitlines()[0].count("fix") == 1
    assert len(failures_for(tmp_path, FLAG)) == 1


def test_a_save_keeps_double_spaces_the_user_did_not_touch(tmp_path) -> None:
    raw = _line("alpha", [700])
    raw = raw[:650] + "a  b" + raw[654:]
    session = _session(tmp_path, [raw], [_row(raw, 700)])

    async def scenario(pilot, _app):
        await pilot.press("f", "i", "x", "ctrl+s")
        await pilot.pause()

    _run(session, scenario)
    (saved,) = session.data_file.read_text(encoding="utf-8").splitlines()
    assert saved == raw.replace(FLAG, "fix", 1)


def test_refusal_is_shown_in_words_and_text_is_kept(tmp_path) -> None:
    session = _two_lines(tmp_path)
    before = session.data_file.read_text(encoding="utf-8")

    async def scenario(pilot, app):
        field = app.query_one(SnippetField)
        field.move_cursor((0, 0))
        await pilot.press("z", "ctrl+s")
        return _status(app), field.text, _plain(app, "#header")

    status, text, header = _run(session, scenario)
    assert REASON_WORDS["flag"] in status
    assert text.startswith("z")
    assert FLAG in text
    assert header.startswith("alpha")
    assert session.data_file.read_text(encoding="utf-8") == before


@pytest.mark.parametrize("error", [OSError("disk full"), ValueError("bad json")])
def test_a_ledger_failure_after_the_file_write_is_reported_and_refreshed(
    tmp_path, monkeypatch, error
) -> None:
    session = _two_lines(tmp_path)
    alpha, beta = session.data_file.read_text(encoding="utf-8").splitlines()

    def boom(*_args: object) -> None:
        raise error

    monkeypatch.setattr(ledger, "_save_ledger", boom)

    async def scenario(pilot, app):
        await pilot.press("f", "i", "x", "ctrl+s")
        await pilot.pause()
        first = _status(app), _plain(app, "#header"), app.query_one(SnippetField).text
        await pilot.press("ctrl+s")
        await pilot.pause()
        return first, app._step

    (status, header, text), step = _run(session, scenario)
    assert "the data file was written" in status
    assert "ledger was not updated" in status
    assert "resolve" in status
    assert str(error) in status
    # The screen moved to the session's real current step: the beta line.
    assert header.startswith("beta")
    assert step == session.current
    assert step.failures[0].raw_line == beta
    assert FLAG in text
    # The second Ctrl+S did not put the alpha snippet into the beta line.
    lines = session.data_file.read_text(encoding="utf-8").splitlines()
    assert lines[0] != alpha
    assert lines[0].count("fix") == 1
    assert lines[1] == beta


def test_a_failure_before_the_file_write_says_the_file_is_unchanged(
    tmp_path, monkeypatch
) -> None:
    session = _two_lines(tmp_path)
    before = session.data_file.read_text(encoding="utf-8")

    def denied(*_args: object) -> None:
        msg = "permission denied"
        raise PermissionError(msg)

    monkeypatch.setattr(review_session, "atomic_write_text", denied)

    async def scenario(pilot, app):
        await pilot.press("f", "i", "x", "ctrl+s")
        await pilot.pause()
        return _status(app), _plain(app, "#header"), app.query_one(SnippetField).text

    status, header, text = _run(session, scenario)
    assert status == "not saved — the data file was not changed: permission denied"
    assert header.startswith("alpha")
    # The step did not move, so the edit stays in the field.
    assert "fix" in text
    assert session.data_file.read_text(encoding="utf-8") == before


def test_a_save_for_a_step_no_longer_current_is_refused(tmp_path) -> None:
    session = _two_lines(tmp_path)
    before = session.data_file.read_text(encoding="utf-8")

    async def scenario(pilot, app):
        await pilot.press("f", "i", "x")
        # Something moved the session on behind the screen's back.
        session.skip()
        await pilot.press("ctrl+s")
        await pilot.pause()
        return _status(app), _plain(app, "#header"), app._step

    status, header, step = _run(session, scenario)
    assert REASON_WORDS["stale"] in status
    assert header.startswith("beta")
    assert step == session.current
    assert session.data_file.read_text(encoding="utf-8") == before


# Queue keys ----------------------------------------------------------------


def test_header_always_says_ctrl_q_quits(tmp_path) -> None:
    session = _two_lines(tmp_path)

    async def scenario(pilot, app):
        seen = [_plain(app, "#header")]
        await pilot.press("f", "i", "x", "ctrl+s")
        await pilot.pause()
        seen.append(_plain(app, "#header"))
        await pilot.press("ctrl+n")
        await pilot.pause()
        seen.append(_plain(app, "#header"))
        return seen, _status(app)

    headers, status = _run(session, scenario)
    assert status != "Ctrl+Q quits"
    assert all("Ctrl+Q quits" in header for header in headers)


def test_ctrl_n_skips_and_ctrl_p_goes_back(tmp_path) -> None:
    session = _two_lines(tmp_path)

    async def scenario(pilot, app):
        await pilot.press("ctrl+n")
        skipped = _plain(app, "#header")
        await pilot.press("ctrl+n")
        finished = _plain(app, "#header"), _status(app)
        await pilot.press("ctrl+s", "f2", "f5", "f8", "ctrl+l", "ctrl+o", "enter")
        await pilot.press("ctrl+p")
        return skipped, finished, _plain(app, "#header")

    skipped, (finished, status), back = _run(session, scenario)
    assert skipped.startswith("beta")
    assert "nothing left to review" in finished
    assert "nothing left to review" in status
    assert back.startswith("beta")
    assert len(failures_for(tmp_path, FLAG)) == 2


def test_ctrl_p_is_back_not_the_command_palette(tmp_path) -> None:
    session = _two_lines(tmp_path)

    async def scenario(pilot, app):
        await pilot.press("ctrl+n", "ctrl+p")
        await pilot.pause()
        return len(app.screen_stack), _plain(app, "#header")

    depth, header = _run(session, scenario)
    assert depth == 1
    assert header.startswith("alpha")
    assert ReviewApp.ENABLE_COMMAND_PALETTE is False


def test_f8_f9_change_snippet_length(tmp_path) -> None:
    session = _two_lines(tmp_path)

    async def scenario(pilot, app):
        field = app.query_one(SnippetField)
        start = len(field.text)
        await pilot.press("f8")
        narrow = len(field.text), field.selected_text
        await pilot.press("f9", "f9")
        return start, narrow, len(field.text), _status(app)

    start, (narrow, selected), wide, status = _run(session, scenario)
    assert narrow < start < wide
    assert selected == FLAG
    assert status == "snippet reset to new window"


def test_ctrl_l_toggles_whole_line(tmp_path) -> None:
    session = _two_lines(tmp_path)
    raw = _line("alpha", [700])

    async def scenario(pilot, app):
        field = app.query_one(SnippetField)
        await pilot.press("ctrl+l")
        whole = field.text
        await pilot.press("ctrl+l")
        return whole, field.text

    whole, window = _run(session, scenario)
    assert whole == raw
    assert len(window) < len(raw)


def test_ctrl_r_resets(tmp_path) -> None:
    session = _two_lines(tmp_path)
    step = session.current
    assert step is not None

    async def scenario(pilot, app):
        field = app.query_one(SnippetField)
        await pilot.press("f9", "q", "q", "ctrl+r")
        return field.text, field.selected_text

    text, selected = _run(session, scenario)
    assert text == step.snippet
    assert selected == FLAG


# Entries -------------------------------------------------------------------


def test_f2_f3_step_between_entries(tmp_path) -> None:
    session = _two_lines(tmp_path)
    entries = FakeEntries(_view(_entry("000001", "ān"), _entry("000002", "twā")))

    async def scenario(pilot, app):
        pane = app.query_one("#entry-pane")
        seen = [str(pane.border_title)]
        for key in ("f3", "f3", "f2", "f2"):
            await pilot.press(key)
            seen.append(str(pane.border_title))
        return seen, _plain(app, "#entry")

    seen, body = _run(session, scenario, entries)
    assert seen[0].startswith("entry 1 of 2 · 000001")
    assert seen[1].startswith("entry 2 of 2 · 000002")
    assert seen[2].startswith("entry 2 of 2")
    assert seen[3].startswith("entry 1 of 2")
    assert seen[4].startswith("entry 1 of 2")
    assert "ān" in body


def test_pane_header_shows_ranked_scores_and_a_close_call(tmp_path) -> None:
    session = _two_lines(tmp_path)
    entries = _view(_entry("000002", "twā"), _entry("000001", "ān"))
    scored = EntryView(entries.entries, entries.matches, None, (0.80, 0.78))
    fake = FakeEntries(scored)

    async def scenario(pilot, app):
        pane = app.query_one("#entry-pane")
        first = str(pane.border_title)
        await pilot.press("f3")
        return first, str(pane.border_title)

    first, second = _run(session, scenario, fake)
    assert first.startswith("entry 1 of 2 · 000002")
    assert first.endswith("80% match · close call")
    assert second.startswith("entry 2 of 2 · 000001")
    assert second.endswith("78% match · close call")


def test_several_entries_show_a_count(tmp_path) -> None:
    session = _two_lines(tmp_path)
    entries = FakeEntries(_view(_entry("000001", "ān"), _entry("000002", "twā")))

    async def scenario(_pilot, app):
        return str(app.query_one("#entry-pane").border_title)

    assert "entry 1 of 2" in _run(session, scenario, entries)


def test_f4_expands_senses(tmp_path) -> None:
    session = _two_lines(tmp_path)
    entries = FakeEntries(_view(_entry("000001", "ān")))

    async def scenario(pilot, app):
        before = _plain(app, "#entry")
        await pilot.press("f4")
        return before, _plain(app, "#entry")

    collapsed, expanded = _run(session, scenario, entries)
    assert "hidden" not in collapsed
    assert "hidden" in expanded


def test_no_entry_shows_message_and_screen_still_works(tmp_path) -> None:
    for index, problem in enumerate(PROBLEMS):
        root = tmp_path / str(index)
        root.mkdir()
        session = _two_lines(root)
        entries = FakeEntries(EntryView((), (), problem))

        async def scenario(pilot, app):
            body = _plain(app, "#entry")
            await pilot.press("f2", "f3", "f4", "ctrl+o", "ctrl+n")
            return body, _plain(app, "#header")

        body, header = _run(session, scenario, entries)
        assert body == render_no_entry(problem).plain
        assert not body.startswith("No entry to show")
        assert header.startswith("beta")


def test_f5_calls_lookup_only_on_keypress(tmp_path) -> None:
    session = _two_lines(tmp_path)
    entries = FakeEntries(found=_view(_entry("000009", "alpha")))

    async def scenario(pilot, app):
        await pilot.press("ctrl+n", "ctrl+p")
        before = list(entries.lookups)
        await pilot.press("f5")
        await app.workers.wait_for_complete()
        await pilot.pause()
        return before, str(app.query_one("#entry-pane").border_title)

    before, title = _run(session, scenario, entries)
    assert before == []
    assert entries.lookups == ["alpha"]
    assert "000009" in title
    assert entries.rows


def test_f5_does_not_block_the_screen(tmp_path) -> None:
    session = _two_lines(tmp_path)
    gate = threading.Event()
    entries = FakeEntries(found=_view(_entry("000009", "alpha")), gate=gate)

    async def scenario(pilot, app):
        field = app.query_one(SnippetField)
        await pilot.press("f5")
        await pilot.pause()
        await pilot.press("y")
        await pilot.pause()
        during = (
            "y" in field.text and FLAG not in field.text,
            _plain(app, "#header"),
            _status(app),
            str(app.query_one("#entry-pane").border_title),
        )
        gate.set()
        await app.workers.wait_for_complete()
        await pilot.pause()
        after = str(app.query_one("#entry-pane").border_title), _plain(app, "#header")
        return during, after

    (typed, header, status, title), (filled, header_after) = _run(
        session, scenario, entries
    )
    gate.set()
    assert typed
    assert "looking up" in header
    assert "looking up" in status
    assert "000009" not in title
    assert "000009" in filled
    assert "looking up" not in header_after


def test_ctrl_o_opens_the_entry_in_the_browser(tmp_path, monkeypatch) -> None:
    opened: list[str] = []
    monkeypatch.setattr("webbrowser.open", opened.append)
    session = _two_lines(tmp_path)

    async def scenario(pilot, _app):
        await pilot.press("ctrl+o")

    _run(session, scenario, FakeEntries(_view(_entry("012345", "ān"))))
    assert opened == ["https://bosworthtoller.com/012345"]
    opened.clear()
    other = tmp_path / "none"
    other.mkdir()
    _run(_two_lines(other), scenario, FakeEntries())
    assert opened == []


# Focus, panes, quit ----------------------------------------------------------


def test_tab_and_shift_tab_cycle_panes_and_field(tmp_path) -> None:
    session = _two_lines(tmp_path)

    async def scenario(pilot, app):
        seen = [app.focused.id]
        for key in ("tab", "tab", "tab", "shift+tab", "shift+tab"):
            await pilot.press(key)
            seen.append(app.focused.id)
        return seen, app.query_one(SnippetField).text

    seen, text = _run(session, scenario)
    assert seen == [
        "field",
        "entry-pane",
        "raw-pane",
        "field",
        "raw-pane",
        "entry-pane",
    ]
    assert "\t" not in text


def test_enter_on_the_raw_pane_expands_it(tmp_path) -> None:
    session = _two_lines(tmp_path)
    raw = _line("alpha", [700])

    async def scenario(pilot, app):
        app.query_one("#raw-pane").focus()
        await pilot.pause()
        folded = _plain(app, "#raw")
        await pilot.press("enter")
        expanded = _plain(app, "#raw")
        await pilot.press("enter")
        return folded, expanded, _plain(app, "#raw")

    folded, expanded, again = _run(session, scenario)
    assert "chars folded" in folded
    assert expanded == raw
    assert again == folded


def test_ctrl_q_quits(tmp_path) -> None:
    session = _two_lines(tmp_path)

    async def scenario(pilot, app):
        await pilot.press("ctrl+q")
        await pilot.pause()
        return app.is_running

    assert _run(session, scenario) is False


def test_insert_row_inserts_at_the_cursor(tmp_path) -> None:
    session = _two_lines(tmp_path)

    async def scenario(pilot, app):
        field = app.query_one(SnippetField)
        field.load_text("ab")
        field.move_cursor((0, 1))
        buttons = {b.letter: b for b in app.query(InsertButton)}
        await pilot.click(buttons["þ"])
        first = field.text, app.focused is field
        await pilot.click(buttons["ā"])
        await pilot.click(buttons["ω"])
        return first, field.text, app.focused is field

    (first, focused), second, still = _run(session, scenario)
    assert first == "aþb"
    assert focused
    assert second == "aþāωb"
    assert still


# Keys and footer -------------------------------------------------------------

CONSTRAINT_KEYS = {
    "ctrl+s",
    "ctrl+n",
    "ctrl+p",
    "ctrl+r",
    "ctrl+o",
    "f2",
    "f3",
    "f4",
    "f5",
    "f8",
    "f9",
    "ctrl+l",
    "tab",
    "shift+tab",
    "ctrl+q",
}


def test_bindings_are_exactly_the_constraint_keys_and_avoid_textarea() -> None:
    keys = {binding.key for binding in REVIEW_BINDINGS}  # type: ignore[union-attr]
    assert keys == CONSTRAINT_KEYS
    textarea = {
        key
        for binding in TextArea.BINDINGS
        for key in binding.key.split(",")  # type: ignore[union-attr]
    }
    assert not keys & textarea
    aliases = {"alt+a", "alt+d", "alt+t", "alt+w", "alt+apostrophe"}
    assert not keys & aliases
    for binding in REVIEW_BINDINGS:
        expected = binding.key not in {"tab", "shift+tab"}  # type: ignore[union-attr]
        assert binding.priority is expected  # type: ignore[union-attr]


def test_footer_lists_every_key_in_the_constraints(tmp_path) -> None:
    session = _two_lines(tmp_path)

    async def scenario(pilot, app):
        footer = app.query_one(Footer)
        shown = {key.key for key in footer.query(FooterKey)}
        clicks = {}
        for key in ("f8", "f9"):
            target = next(k for k in footer.query(FooterKey) if k.key == key)
            footer.scroll_to_widget(target, animate=False)
            await pilot.pause()
            before = len(app.query_one(SnippetField).text)
            await pilot.click(target)
            await pilot.pause()
            clicks[key] = (before, len(app.query_one(SnippetField).text))
        for key in ("f3", "f2", "f4"):
            target = next(k for k in footer.query(FooterKey) if k.key == key)
            footer.scroll_to_widget(target, animate=False)
            await pilot.pause()
            before = (
                _plain(app, "#entry"),
                str(app.query_one("#entry-pane").border_title),
            )
            await pilot.click(target)
            await pilot.pause()
            after = (
                _plain(app, "#entry"),
                str(app.query_one("#entry-pane").border_title),
            )
            clicks[key] = (before, after)
        target = next(k for k in footer.query(FooterKey) if k.key == "f5")
        footer.scroll_to_widget(target, animate=False)
        await pilot.pause()
        await pilot.click(target)
        await app.workers.wait_for_complete()
        await pilot.pause()
        return shown, clicks

    entries = FakeEntries(
        _view(_entry("000001", "ān"), _entry("000002", "twā")),
        found=_view(_entry("000009", "alpha")),
    )
    shown, clicks = _run(session, scenario, entries)
    assert shown == CONSTRAINT_KEYS
    assert clicks["f8"][1] < clicks["f8"][0]
    assert clicks["f9"][1] > clicks["f9"][0]
    assert clicks["f3"][0] != clicks["f3"][1]
    assert clicks["f2"][0] != clicks["f2"][1]
    assert clicks["f4"][0][0] != clicks["f4"][1][0]
    assert entries.lookups == ["alpha"]


def test_long_line_keeps_key_handling_fast(tmp_path, monkeypatch) -> None:
    """
    Typing on a 29k-character line never redraws the line.

    The real guard is the operation count: a keystroke must not re-render
    the raw pane or re-read the session. The time bounds are generous
    backstops (the suite once flaked on a 2-second bound under load).
    """
    raw = _line("long", [5000, 20000], length=29421)
    session = _session(tmp_path, [raw], [_row(raw, 5000), _row(raw, 20000)])
    renders: list[int] = []
    real_render = app_module.render_raw

    def counting(*args: Any, **kwargs: Any) -> Any:
        renders.append(1)
        return real_render(*args, **kwargs)

    monkeypatch.setattr(app_module, "render_raw", counting)

    async def scenario(pilot, _app):
        loop = asyncio.get_running_loop()
        before = len(renders)
        started = loop.time()
        await pilot.press(*"abcdefghijklmnopqrst")
        typed = loop.time() - started, len(renders) - before
        before = len(renders)
        started = loop.time()
        await pilot.press("ctrl+l", "ctrl+l", "f9", "f8")
        return typed, (loop.time() - started, len(renders) - before)

    (typed, typed_renders), (window, window_renders) = _run(session, scenario)
    assert typed_renders == 0
    assert window_renders == 4
    assert typed < 10.0
    assert window < 10.0


# Lookup failures, races and stale results -----------------------------------


class BrokenEntries(FakeEntries):
    """A provider whose lookup raises a non-OSError the first time."""

    def __init__(self, view: EntryView = NO_ENTRY) -> None:
        super().__init__(view, found=_view(_entry("000009", "alpha")))
        self.fail = True

    def lookup(
        self,
        failure: Failure,  # noqa: ARG002
        headword: str,
        key: str | None = None,  # noqa: ARG002
    ) -> EntryView:
        self.lookups.append(headword)
        if self.fail:
            self.fail = False
            msg = "bad ledger json"
            raise ValueError(msg)
        return self.found


async def _settle(pilot, app) -> None:
    await app.workers.wait_for_complete()
    await pilot.pause()
    await pilot.pause()


def test_a_lookup_error_is_reported_and_f5_works_again(tmp_path) -> None:
    session = _two_lines(tmp_path)
    entries = BrokenEntries()

    async def scenario(pilot, app):
        await pilot.press("f5")
        await _settle(pilot, app)
        failed = _status(app), _plain(app, "#header")
        await pilot.press("f5")
        await _settle(pilot, app)
        return failed, str(app.query_one("#entry-pane").border_title)

    (status, header), title = _run(session, scenario, entries)
    assert status == "lookup failed: bad ledger json"
    assert "looking up" not in header
    assert entries.lookups == ["alpha", "alpha"]
    assert "000009" in title


def test_f5_searches_the_line_headword_and_accepts_the_key(tmp_path) -> None:
    raw = "aefdyne@<B>æf-dȳne,</B> " + _line("x", [700])[2:]
    session = _session(tmp_path, [raw], [_row(raw, raw.index(FLAG))])
    entries = FakeEntries(found=_view(_entry("000009", "æf-dȳne")))

    async def scenario(pilot, app):
        await pilot.press("f5")
        await _settle(pilot, app)

    _run(session, scenario, entries)
    assert entries.lookups == ["æf-dȳne"]
    assert entries.keys == ["aefdyne"]


def test_an_oserror_from_lookup_is_reported(tmp_path) -> None:
    session = _two_lines(tmp_path)

    class DiskFull(FakeEntries):
        def lookup(self, failure, headword, key=None):  # noqa: ARG002
            msg = "disk full"
            raise OSError(msg)

    async def scenario(pilot, app):
        await pilot.press("f5")
        await _settle(pilot, app)
        return _status(app), _plain(app, "#header")

    status, header = _run(session, scenario, DiskFull())
    assert status == "lookup failed: disk full"
    assert "looking up" not in header


def test_ctrl_s_waits_while_a_lookup_runs(tmp_path) -> None:
    session = _two_lines(tmp_path)
    before = session.data_file.read_text(encoding="utf-8")
    gate = threading.Event()
    entries = FakeEntries(found=_view(_entry("000009", "alpha")), gate=gate)

    async def scenario(pilot, app):
        field = app.query_one(SnippetField)
        await pilot.press("f5")
        await pilot.pause()
        await pilot.press("f", "i", "x", "ctrl+s")
        await pilot.pause()
        during = (
            _status(app),
            field.text,
            session.data_file.read_text(encoding="utf-8"),
            session.completed,
        )
        gate.set()
        await _settle(pilot, app)
        await pilot.press("ctrl+s")
        await pilot.pause()
        return during, _status(app), session.completed

    (status, text, data, completed), after, saved = _run(session, scenario, entries)
    gate.set()
    assert status == "lookup running — saving waits until it finishes"
    assert "fix" in text
    assert FLAG not in text
    assert data == before
    assert completed == 0
    assert after == "saved — 1 cleared"
    assert saved == 1


def test_f5_while_a_lookup_runs_says_so(tmp_path) -> None:
    session = _two_lines(tmp_path)
    gate = threading.Event()
    entries = FakeEntries(found=_view(_entry("000009", "alpha")), gate=gate)

    async def scenario(pilot, app):
        await pilot.press("f5")
        await pilot.pause()
        await pilot.press("ctrl+n", "f5")
        await pilot.pause()
        status = _status(app)
        gate.set()
        await _settle(pilot, app)
        return status

    status = _run(session, scenario, entries)
    gate.set()
    assert status == "a lookup is still running"
    assert entries.lookups == ["alpha"]


def test_a_stale_lookup_result_does_not_overwrite_the_pane(tmp_path) -> None:
    session = _two_lines(tmp_path)
    gate = threading.Event()
    entries = FakeEntries(
        _view(_entry("000001", "ān")), found=_view(_entry("000009", "alpha")), gate=gate
    )

    async def scenario(pilot, app):
        await pilot.press("f5")
        await pilot.pause()
        await pilot.press("ctrl+n")
        await pilot.pause()
        gate.set()
        await _settle(pilot, app)
        return (
            _status(app),
            str(app.query_one("#entry-pane").border_title),
            _plain(app, "#header"),
        )

    status, title, header = _run(session, scenario, entries)
    gate.set()
    assert status == "lookup finished for a row no longer shown"
    assert "000001" in title
    assert header.startswith("beta")
    assert "looking up" not in header


def test_an_empty_lookup_keeps_the_cached_entries(tmp_path) -> None:
    session = _two_lines(tmp_path)
    entries = FakeEntries(
        _view(_entry("000001", "ān")), found=EntryView((), (), "no entry found")
    )

    async def scenario(pilot, app):
        await pilot.press("f5")
        await _settle(pilot, app)
        return _status(app), str(app.query_one("#entry-pane").border_title)

    status, title = _run(session, scenario, entries)
    assert status == "lookup: no entry found"
    assert "000001" in title


def test_a_lookup_problem_replaces_a_problem_pane(tmp_path) -> None:
    session = _two_lines(tmp_path)
    entries = FakeEntries(found=EntryView((), (), "no entry found"))

    async def scenario(pilot, app):
        await pilot.press("f5")
        await _settle(pilot, app)
        return _status(app), _plain(app, "#entry")

    status, body = _run(session, scenario, entries)
    assert status == "lookup: no entry found"
    assert body == render_no_entry("no entry found").plain


def test_ctrl_q_quits_is_in_the_first_status_line(tmp_path) -> None:
    session = _two_lines(tmp_path)

    async def scenario(_pilot, app):
        return _status(app)

    assert "Ctrl+Q quits" in _run(session, scenario)


def test_save_f_keys_and_quit_fit_the_footer_at_100_columns(tmp_path) -> None:
    session = _two_lines(tmp_path)
    must_show = {"ctrl+s", "f2", "f3", "f4", "f5", "f8", "f9", "ctrl+q"}

    async def scenario(_pilot, app):
        footer = app.query_one(Footer)
        width = app.size.width
        return {
            key.key
            for key in footer.query(FooterKey)
            if key.region.width > 0 and key.region.right <= width
        }

    visible = _run(session, scenario, size=(100, 30))
    assert must_show <= visible


# Deferred minors -------------------------------------------------------------


def test_a_lookup_failure_shows_its_reason(tmp_path) -> None:
    session = _two_lines(tmp_path)
    failed = EntryView((), (), "lookup failed", detail="HTTP 503 from the site")
    entries = FakeEntries(found=failed)

    async def scenario(pilot, app):
        await pilot.press("f5")
        await _settle(pilot, app)
        return _status(app)

    assert _run(session, scenario, entries) == (
        "lookup: lookup failed — HTTP 503 from the site"
    )


def test_prefill_selects_the_rows_own_flag_not_an_earlier_one(tmp_path) -> None:
    raw = _line("alpha", [700, 731])
    session = _session(tmp_path, [raw], [_row(raw, 700), _row(raw, 731)])
    session.skip()  # skips both rows of the merged step
    session.back()
    # Only the second flag is still flagged: the first was cleared elsewhere.
    _save_ledger(tmp_path, [_row(raw, 731)])
    step = session.current
    assert step is not None
    assert step.snippet.count(FLAG) == 2

    async def scenario(_pilot, app):
        return app.query_one(SnippetField).selection

    selection = _run(session, scenario)
    at = 731 - step.window.start
    assert selection.start == (0, at)
    assert selection.end == (0, at + len(FLAG))


def test_a_half_save_with_an_unreadable_ledger_keeps_the_screen_up(
    tmp_path, monkeypatch
) -> None:
    session = _two_lines(tmp_path)

    def boom(*_args: object) -> None:
        msg = "disk full"
        raise OSError(msg)

    real = session.is_current
    calls: list[object] = []

    def unreadable(step: object) -> bool:
        # The save's own staleness check reads fine; the handler's re-read
        # after the half-save finds the ledger unreadable.
        calls.append(step)
        if len(calls) == 1:
            return real(step)  # type: ignore[arg-type]
        msg = "ledger unreadable"
        raise OSError(msg)

    monkeypatch.setattr(ledger, "_save_ledger", boom)
    monkeypatch.setattr(session, "is_current", unreadable)

    async def scenario(pilot, app):
        await pilot.press("f", "i", "x", "ctrl+s")
        await pilot.pause()
        return _status(app), app.is_running

    status, running = _run(session, scenario)
    assert running
    assert "the data file was written" in status
    assert "disk full" in status


@pytest.mark.parametrize("error", ["bad [/x] json", "[bold]loud[/bold]"])
def test_save_error_text_is_shown_literally(tmp_path, monkeypatch, error) -> None:
    session = _two_lines(tmp_path)

    def denied(*_args: object) -> None:
        raise PermissionError(error)

    monkeypatch.setattr(review_session, "atomic_write_text", denied)

    async def scenario(pilot, app):
        await pilot.press("f", "i", "x", "ctrl+s")
        await pilot.pause()
        return _status(app)

    assert _run(session, scenario).endswith(error)


def test_lookup_error_text_is_shown_literally(tmp_path) -> None:
    session = _two_lines(tmp_path)

    class Odd(FakeEntries):
        def lookup(self, failure, headword, key=None):  # noqa: ARG002
            msg = "bad [/x] json"
            raise ValueError(msg)

    async def scenario(pilot, app):
        await pilot.press("f5")
        await _settle(pilot, app)
        return _status(app)

    assert _run(session, scenario, Odd()) == "lookup failed: bad [/x] json"


def test_ctrl_s_waits_while_a_lookup_for_another_row_runs(tmp_path) -> None:
    session = _two_lines(tmp_path)
    before = session.data_file.read_text(encoding="utf-8")
    gate = threading.Event()
    entries = FakeEntries(found=_view(_entry("000009", "alpha")), gate=gate)

    async def scenario(pilot, app):
        await pilot.press("f5")
        await pilot.pause()
        await pilot.press("ctrl+n")  # the lookup is for alpha; beta is shown
        await pilot.press("f", "i", "x", "ctrl+s")
        await pilot.pause()
        status = _status(app), _plain(app, "#header")
        gate.set()
        await _settle(pilot, app)
        return status

    status, header = _run(session, scenario, entries)
    gate.set()
    assert header.startswith("beta")
    assert status == "lookup running — saving waits until it finishes"
    assert session.data_file.read_text(encoding="utf-8") == before


def test_quit_during_a_lookup_does_not_wait_for_it(tmp_path) -> None:
    session = _two_lines(tmp_path)
    gate = threading.Event()  # never set by the scenario: the lookup hangs
    entries = FakeEntries(found=_view(_entry("000009", "alpha")), gate=gate)

    async def go() -> float:
        app = ReviewApp(session, entries)
        loop = asyncio.get_running_loop()
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            await pilot.press("f5")
            await pilot.pause()
            started = loop.time()
            await pilot.press("ctrl+q")
        return loop.time() - started

    try:
        elapsed = asyncio.run(go())
    finally:
        gate.set()
    assert elapsed < 5.0


def test_a_lookup_worker_that_dies_unreported_frees_f5(tmp_path) -> None:
    session = _two_lines(tmp_path)
    gate = threading.Event()
    entries = FakeEntries(found=_view(_entry("000009", "alpha")), gate=gate)

    async def scenario(pilot, app):
        await pilot.press("f5")
        await pilot.pause()
        died = SimpleNamespace(
            worker=SimpleNamespace(group="lookup", error=RuntimeError("killed")),
            state=WorkerState.ERROR,
        )
        app.on_worker_state_changed(died)
        status = _status(app), _plain(app, "#header")
        other = SimpleNamespace(
            worker=SimpleNamespace(group="other", error=None),
            state=WorkerState.CANCELLED,
        )
        app.on_worker_state_changed(other)
        unchanged = _status(app)
        gate.set()
        await _settle(pilot, app)
        return status, unchanged

    (status, header), unchanged = _run(session, scenario, entries)
    gate.set()
    assert status == "lookup failed: killed"
    assert "looking up" not in header
    assert unchanged == status
