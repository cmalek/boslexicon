# Review Snippet Screen Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the whole-line `boslexicon reconcile review` screen with the two-pane, snippet-editing screen of ADR 0004, including the ledger changes ADR 0002's code needs for it.

**Architecture:** Ledger rows gain `entry_ids` and an origin instance; a splice function in `edit.py` and a `record_splice` in `ledger.py` replace whole-line replacement. Pure services in `boslexicon.services` (window planner, sense matcher, entry lookup, review session) hold all logic with no Textual import. Textual code lives in `boslexicon.cli`: an OE-aware `SnippetField`, two pane renderers, and the app.

**Tech Stack:** Python, Textual 8.2.8, Rich, Pydantic, `lxml` via plan 1, pytest with Textual's pilot.

**Spec:** `doc/source/adr/0004-review-edits-a-snippet-beside-the-parsed-site-entry.rst` (amends `0002-resolve-flags-by-a-main-run-and-a-manual-fix-ledger.rst`)

**Depends on:** `docs/superpowers/plans/2026-12-09-bt-entry-model-and-parser.md` (ADR 0003) for `BTEntry` and `BTEntryParser`. Tasks 7 (lookup), 8 (sense matcher), 8b (entry provider), 11 (entry pane), 12 (the app, which consumes `BTEntry` and `SenseMatch`), and 13 (wiring) need it. Tasks 1 to 6, 9, and 10 do not.

## Global Constraints

- Run tools as `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`. Add packages with `uv add`.
- Models in `boslexicon.models`; logic in `boslexicon.services`; display, widgets, and the app in `boslexicon.cli` only. Settings in the `boslexicon.settings` `Settings` class. Textual is imported only under `boslexicon.cli`.
- Methods and functions are 60 lines or fewer. One responsibility per class. Constructor injection.
- Docstrings per AGENTS.md (class contract, only applicable sections, `#:` comments on attributes and module globals).
- Window: 120 characters each side of a flag, snapped outward to a word boundary, never cutting through a `<...>` tag. `F8` narrows and `F9` widens by 40, floor 20. Raw pane folds text more than 200 characters from every flag.
- Keys, exactly: `Ctrl+S` save, `Ctrl+N` skip, `Ctrl+P` back to previous skipped, `Ctrl+R` reset snippet, `Ctrl+O` open site, `F2`/`F3` previous/next entry, `F4` expand or collapse senses, `F5` look up entry, `F8`/`F9` narrow/widen, `Ctrl+L` whole-line toggle, `Tab`/`Shift+Tab` move focus, `Ctrl+Q` quit. Enter inserts nothing. No binding may collide with a Textual 8.2.8 `TextArea` binding (`F6` and `F7` are taken, which is why narrow and widen are `F8` and `F9`) or an `Alt+a/d/t/w/'` alias. The one deliberate collision is `Ctrl+P`, which is Textual's command palette: `ReviewApp` sets `ENABLE_COMMAND_PALETTE = False`. Verified on 10 December 2026 that an app-level `priority=True` binding wins over both the palette and a `TextArea` binding.
- Every F-key action also has a clickable footer entry, because a Mac keyboard may send media functions for the F keys.
- The edit field is one line: Enter is swallowed, pasted line breaks become single spaces, text is NFC.
- Refusals are `flag` (snippet still contains the flag), `file` (line count, final newline, or uniqueness), `newline` (snippet contains a line break), each shown in words.
- `review` fetches only on `F5`, through the shared fetcher with the existing user-agent, wait, and cache settings. It takes the same pid lock as `resolve`.
- Never test against the real `data/oe_bt.txt` or `reconcile/ledger.json`. Use `tmp_path` copies.
- After implementation: ruff and mypy on touched files, `make napoleon-gate`, `graphify update .`.

## Review Focus

- A flag directly beside a tag (`<I>UNCERTAIN`, `UNCERTAIN</I>`) must not produce a window that cuts the tag. Tested in Task 3.
- An edit that changes the snippet's length must shift the offsets of later flags on the same line, and a line that is not in the file exactly once must refuse the save. Tested in Tasks 2 and 4.
- Pasted text with `\n`, `\r\n`, or tabs, and a held Enter, must never put a line break in the saved line. Tested in Tasks 4 and 9.
- A row with no recorded entry, a page that is not cached, or several matching entries (16 rows today) must show a message and never crash the screen. Tested in Tasks 7 and 11.
- A crash between writing `oe_bt.txt` and writing the ledger must leave a state the next session handles: the stale rows are dropped as repairs. Tested in Task 6.
- A 29,421-character line (the longest in the file) must plan, render, and save in under one second. Tested in Task 3.
- Saving one flag of two on a line, then quitting and resuming the running snapshot, must keep the other flag's row and not repair its start instance. Tested in Task 1.
- Starting a new `resolve` run after a re-keyed row exists must reset that row's origin so the new run can finish. Tested in Task 1.
- A lookup that takes 10 seconds (the configured wait is per request) must not freeze the screen. Tested in Task 12.
- A window widened over the next flag must merge that flag into the step, and one save must clear both. Tested in Task 4.

---

## File Structure

- Modify `boslexicon/reconcile/ledger.py`: `Failure` fields, serialization, origin-based accounting, `record_splice`, `set_entry_ids`; remove `record_review`; make `_atomic_write_text` public as `atomic_write_text`.
- Modify `boslexicon/reconcile/edit.py`: add `splice_line`; delete `replace_line` when nothing else uses it.
- Modify `boslexicon/reconcile/resolve.py`: write `entry_ids` on failures.
- Modify `boslexicon/reconcile/query.py`: `FieldName` gains `"headword"`. Modify `boslexicon/reconcile/fetch.py`: its eth-thorn table is imported from `services/folding.py`.
- Create `boslexicon/services/review_window.py`, `folding.py`, `sense_match.py`, `entry_lookup.py`, `entry_provider.py`, `review_session.py`. `boslexicon/services/` is an empty directory with no `__init__.py` today; plan 1 Task 2 creates `boslexicon/services/__init__.py`, and if this plan runs first, its first service task must.
- Create `boslexicon/cli/review_app/` (a package): `__init__.py`, `snippet_field.py`, `entry_pane.py`, `raw_pane.py`, `theme.py`, `app.py`.
- Modify `boslexicon/cli/cli.py` (`review` command and the `from ..reconcile.review import run_review` import on line 21), `boslexicon/settings.py` only if a new setting is needed.
- Delete `boslexicon/reconcile/review.py` and `tests/reconcile/test_review.py` once Task 12 passes.
- Tests: `tests/reconcile/` for ledger, edit, resolve; new `tests/services/` and `tests/cli/` directories for the rest. None gets an `__init__.py`, matching `tests/reconcile`, so every test module basename must stay unique across `tests/`. The CLI command tests go in the existing `tests/test_cli_commands.py`.

---

### Task 1: Ledger row fields and origin accounting

**Files:**
- Modify: `boslexicon/reconcile/ledger.py`, `tests/reconcile/test_ledger.py`

**Interfaces:**
- Produces: `Failure` gains `entry_ids: tuple[str, ...] = ()`, `origin_raw_line: str | None = None`, `origin_offset: int | None = None`, and property `origin -> Instance` (the origin pair when both are set, otherwise `instance`). Serialization writes all three and loads old rows with defaults.

- [ ] **Step 1: Write tests.**
  - `test_old_rows_load_with_defaults`: a ledger JSON dict with only the seven old keys loads to a `Failure` with `entry_ids == ()` and `origin == instance`.
  - `test_round_trip_keeps_new_fields`: save then load a row with `entry_ids=("000465",)` and an origin differing from its instance; equal after the round trip.
  - `test_rekeyed_row_still_accounts_for_its_start_instance`: a running run whose `start` holds `(old_line, 90)`, and a ledger row with `raw_line=new_line, offset=87, origin=(old_line, 90)`; `_maybe_finish` treats the start instance as accounted for and finishes the run, and `counts(...)` reports it as a failed row.
  - `test_resume_keeps_a_rekeyed_row_and_does_not_repair_its_start_instance`: the same state with `old_line` absent from the file and `new_line` present with the flag at offset 87; `open_run` for the flag returns `to_fetch == ()`, `run.repairs == ()`, and the row is still in the ledger. This is the case the second loop in `_resume` would otherwise mark as a repair, because `old_line` is not in the file.
  - `test_new_run_resets_origins`: a finished run and a ledger row with `origin != instance`; `open_run` for the same flag starts a new run, and the saved row has `origin == instance`, so the new run can finish.
- [ ] **Step 2: Run `.venv/bin/pytest tests/reconcile/test_ledger.py -v`.** Expected: FAIL.
- [ ] **Step 3: Implement.** Add the fields and property. Compare against the run's snapshot by `row.origin` in `_accounted_for`, `counts`, and `_resume` (the repair recording, the second loop over `run.start`, which must skip any start instance that a surviving row has as its origin, and the `excluded` set that builds `to_fetch`). `_start_new` is the opposite case: its snapshot is taken from the file as it is, so it keeps `surviving` and `to_fetch` on `row.instance` and writes every kept row of the flag with `origin_raw_line` and `origin_offset` reset to `None`. Comparisons against the file's current text keep `row.raw_line`.
- [ ] **Step 4: Run the whole ledger test file; expect PASS.**
- [ ] **Step 5: Commit** `feat: give ledger rows entry ids and an origin instance`.

### Task 2: Splice function and `record_splice`

**Files:**
- Modify: `boslexicon/reconcile/edit.py`, `boslexicon/reconcile/ledger.py`, `tests/reconcile/test_edit.py`, `tests/reconcile/test_ledger.py`

**Interfaces:**
- Produces: `splice_line(text: str, old_line: str, start: int, end: int, snippet: str, flag: str) -> Edit` with failure reasons `"flag"`, `"file"`, `"newline"`; and `record_splice(directory: Path, flag: str, old_line: str, new_line: str, start: int, end: int, snippet: str) -> int`, returning how many rows it dropped.

- [ ] **Step 1: Write tests.**
  - `test_splice_replaces_only_the_window`: result equals `text` with `old_line[:start] + snippet + old_line[end:]`; line count and final newline unchanged.
  - `test_splice_refuses_when_snippet_still_has_flag` (reason `flag`), `test_splice_refuses_newline` (reason `newline`, for `"a\nb"` and `"a\rb"`), `test_splice_refuses_non_unique_line` (reason `file`).
  - `test_splice_matches_whole_lines_only`: `old_line` is `"abc"` and the file holds the single line `"xabcx"` and no line `"abc"`; reason `file`. (`text.count(old_line) == 1` would accept it, because it counts substrings.)
  - `test_splice_allows_a_different_flag_to_remain`.
  - `test_record_splice_shifts_later_rows_and_drops_cleared_ones`: line with the flag at offsets 10 and 400 and a window `(0, 249)` replaced by a snippet 30 characters shorter. The offset-10 row is dropped; the offset-400 row is re-keyed to `new_line` at offset 370, keeps its origin, and `entry_ids`.
  - `test_record_splice_keeps_other_flag_inside_window_when_it_survives`: another flag string still in the snippet is re-keyed to its first index in the snippet plus `start`; one that is gone is dropped.
  - `test_record_splice_records_repairs_by_origin`: with a running run for `flag`, each dropped row's origin joins `repairs`; a finished run is left byte-identical.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement.** `splice_line` builds the new line, rejects line breaks in `snippet`, rejects `flag in snippet`, rejects any file in which `old_line` is not exactly one whole line (compare against `text.split("\n")`, not a substring count), and reuses `_preserves_shape`. `record_splice` replaces `record_review`'s drop-all-by-line behavior: rows of `old_line` before `start` keep their offset; rows at or after `end` shift by `len(snippet) - (end - start)`; rows inside the window are dropped when their flag equals `flag`, otherwise kept if their flag string occurs in `snippet`. The run and ledger save order is unchanged from `record_review`. A whole-line edit is `start=0, end=len(old_line)`.
- [ ] **Step 4: Run; expect PASS. Remove `record_review` and its tests, and `replace_line` if nothing else uses it.**
- [ ] **Step 5: Commit** `feat: splice a snippet into a line and re-key the ledger`.

### Task 3: Window planner

**Files:**
- Create: `boslexicon/services/review_window.py`, `tests/services/test_review_window.py`

**Interfaces:**
- Produces: `@dataclass(frozen=True) class Window(start: int, end: int, offsets: tuple[int, ...])`; `class WindowPlanner` with `__init__(self, half: int = 120)`, `plan(self, raw_line: str, offsets: Sequence[int], flag: str) -> list[Window]` (windows in line order, overlapping ones merged), `wider(self) -> WindowPlanner`, `narrower(self) -> WindowPlanner` (±40, floor 20).

- [ ] **Step 1: Write tests.**
  - `test_single_flag_window_is_120_each_side_snapped_to_words`: window bounds fall on spaces or line ends; `window.start <= offset` and `window.end >= offset + len(flag)`.
  - `test_close_flags_merge`: offsets 31 apart give one `Window` with both offsets; offsets 1,193 apart give two.
  - `test_window_never_cuts_a_tag`: for lines like `"... <I>ea sibi</I> UNCERTAIN x"` and `"a <I>UNCERTAIN</I> b"`, `raw_line[w.start:w.end].count("<") == raw_line[w.start:w.end].count(">")`.
  - `test_window_stops_at_line_start_and_end`.
  - `test_wider_and_narrower`: `wider()` then `narrower()` returns the original `half`; `narrower()` never goes below 20.
  - `test_longest_line_is_fast`: a 29,421-character line with three flags plans in under one second.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement.** Per flag, expand to `offset - half` and `offset + len(flag) + half`, move each bound outward to the nearest space (or line end), and move outward again past any unbalanced `<` or `>`; then merge windows that overlap or touch.
- [ ] **Step 4: Run; expect PASS.**
- [ ] **Step 5: Commit** `feat: plan snippet windows around flags`.

### Task 4: Review session, part 1: queue, steps, skip, back

**Files:**
- Create: `boslexicon/services/review_session.py`, `tests/services/test_review_session.py`

**Interfaces:**
- Consumes: Task 1 `Failure`, Task 3 `WindowPlanner`, `ledger.failures_for`.
- Produces: `@dataclass(frozen=True) class ReviewStep(failures: tuple[Failure, ...], window: Window, snippet: str, headword: str, line_number: int | None, position: int, line_flags: int)`; `class ReviewSession` with `__init__(self, data_file: Path, state_dir: Path, flag: str, planner: WindowPlanner | None = None)`, properties `current -> ReviewStep | None`, `remaining`, `completed`, `skipped` (ints), and methods `skip() -> None`, `back() -> bool`, `reset() -> None`, `widen() -> None`, `narrow() -> None`, `toggle_whole_line() -> None`. `position` is the 1-based index of the step among that line's steps. `headword` is the raw line's text before its first `@`, or the whole line when it has none; `opening_token` and `line_number` are moved here from `reconcile/review.py`, which Task 13 deletes, and `EntryLookup` (Task 7) takes `headword` as its search token.

- [ ] **Step 1: Write tests (use `tmp_path` copies).**
  - `test_current_is_first_ledger_row_with_a_snippet_around_the_flag`.
  - `test_close_flags_share_one_step`: `failures` has both rows; `snippet` contains both flags.
  - `test_distant_flags_are_separate_steps_in_line_order`: `position == 1` then `2`, `line_flags == 2`.
  - `test_skip_hides_the_row_and_counts_it`, `test_new_session_starts_with_skipped_zero`.
  - `test_back_returns_to_the_previous_skipped_row`; `back()` returns `False` when none.
  - `test_widen_and_narrow_change_the_snippet_but_reset_restores_it`.
  - `test_widen_merges_the_next_flag_into_the_step`: a line with two flags 400 characters apart is two steps; after `widen()` three times (half 240), `current.failures` has both rows and the snippet contains both flags; `reset()` returns to one row.
  - `test_whole_line_toggle_sets_window_to_the_full_line`.
  - `test_headword_and_line_number`: `current.headword` is the text before the first `@`; `line_number` is the 1-based index of the exact line, or `None` when the line is missing or occurs twice.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement.** Candidates are the flag's ledger rows not skipped (skips keyed by row origin). Group rows by `raw_line`; plan windows with the planner; the current step is the first window of the first group, or the next unsaved window of the line just saved (Task 5 sets that cursor). `widen` and `narrow` swap in `planner.wider()` or `planner.narrower()` and re-plan the current line, so a grown window absorbs the next flag's row into `failures`; `reset` restores the original planner.
- [ ] **Step 4: Run; expect PASS.**
- [ ] **Step 5: Commit** `feat: review session queue, steps, skip and back`.

### Task 5: Review session, part 2: save

**Files:**
- Modify: `boslexicon/services/review_session.py`, `tests/services/test_review_session.py`

**Interfaces:**
- Produces: `@dataclass(frozen=True) class SaveResult(ok: bool, reason: str | None, dropped: int)` (moved from `reconcile/review.py`) and `ReviewSession.save(self, snippet: str) -> SaveResult`.

- [ ] **Step 1: Write tests.**
  - `test_save_splices_and_drops_the_cleared_rows`: the data file has the new line, `completed` rises by the rows cleared, and the ledger holds none of them.
  - `test_save_surfaces_the_next_flag_on_the_same_line_immediately`: after saving flag 1 of 2, `current.position == 2` and `current.failures[0].raw_line` is the new line.
  - `test_refusal_keeps_everything`: for reasons `flag`, `file`, `newline`, the data file and ledger are byte-identical and the session keeps the same step.
  - `test_pasted_line_break_is_refused_not_written`: a snippet with `"\r\n"` returns reason `newline`.
  - `test_whole_line_save_is_a_full_line_splice`.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement `save`** with `splice_line` then an atomic write of the data file then `record_splice`, in that order, using `atomic_write_text` from `ledger.py` (rename the private `_atomic_write_text` there to public and update its callers; `reconcile/review.py` and `resolve.py` each hold a private copy, and `review.py`'s goes with the file in Task 13). The data file lives outside `state_dir`, and `atomic_write_text` writes its temp file in the target's own directory, which is what keeps the rename atomic. Keep a session cursor naming the line just saved so the next step is its next window.
- [ ] **Step 4: Run; expect PASS.**
- [ ] **Step 5: Commit** `feat: review session save with multi-flag lines`.

### Task 6: Crash safety between the two writes

**Files:**
- Modify: `tests/services/test_review_session.py` (and the session only if the test finds a bug)

- [ ] **Step 1: Write `test_crash_after_file_write_before_ledger_write`.** Monkeypatch the ledger save to raise after the data file is written. Start a new `ReviewSession` on the same files with a running run for the flag.
- [ ] **Step 2: Assert:** constructing the session and reading `current` does not raise; the stale rows (their `raw_line` no longer in the file) are not offered as a step; after `ledger.open_run` runs the normal resume, they are recorded as repairs by origin. A known cost, accepted: if the crashed save was one flag of two on a line, the other flag's row is stale too and is dropped as a repair, though its flag is still in the file. The next `resolve` run finds it as a fresh instance and judges it again.
- [ ] **Step 3: Run; expect PASS or fix.** If it fails, the fix goes in `ReviewSession._candidates`: skip any row whose `raw_line` is not in the file exactly once.
- [ ] **Step 4: Commit** `test: review survives a crash between the file and ledger writes`.

### Task 7: `resolve` records entry ids; entry lookup service

**Files:**
- Modify: `boslexicon/reconcile/resolve.py`, `boslexicon/reconcile/query.py` (`FieldName`), `tests/reconcile/test_resolve_cli.py`
- Create: `boslexicon/services/folding.py`, `boslexicon/services/entry_lookup.py`, `tests/services/test_folding.py`, `tests/services/test_entry_lookup.py`
- Modify: `boslexicon/reconcile/ledger.py` (`set_entry_ids`), `boslexicon/reconcile/fetch.py` (import the eth-thorn table)

**Interfaces:**
- Produces: `ledger.set_entry_ids(directory: Path, instance: Instance, entry_ids: Sequence[str]) -> None`; `folding.fold_text(text: str) -> str` (NFD, drop combining marks, lowercase, then read `ð` as `þ`) and `folding.fold_headword(text: str) -> str` (`fold_text` with hyphens and spaces removed); `class EntryLookup` with `__init__(self, parser: BTEntryParser, *, cache_dir, wait_seconds: float, user_agent: str, transport, sleep)` and `find(self, headword_token: str) -> list[str]` returning the ids of the entry pages whose parsed headword equals the token under `fold_headword`; `class LookupFailed(Exception)`.

Two folds, because they answer different questions. Headword equality ignores hyphens and spaces (`ge-hende` equals `gehende`). Matching query words against sense text must not: removing spaces would glue words together and invent matches across word boundaries. Task 8 uses `fold_text`.

- [ ] **Step 1: Write tests.**
  - `test_fold_text_and_fold_headword`: `fold_text("Ðǽre") == fold_text("þære")`; `fold_text("a b") == "a b"`; `fold_headword("ge-hende") == fold_headword("Gehende") == "gehende"`; the eth-thorn table in `fetch.py` is the one from `folding.py`.
  - `test_failures_carry_entry_ids` (resolve): a failure from a judged instance whose fetched pages are `https://bosworthtoller.com/000465` has `entry_ids == ("000465",)` for the `region` reason and for an edit-refusal reason (`anchor`, `tag`, and so on); a `no-query` or `fetch` failure has `()`, because no page was fetched.
  - `test_set_entry_ids_updates_only_the_matching_row`.
  - `test_find_keeps_pages_whose_headword_folds_equal` with a fake transport serving fixture pages `048274` (`ge-hende`) and `000465`: `find("gehende") == ["048274"]`. The fake serves a search response whose single result's `search` text holds the token, so the existing results filter keeps it; the page set follows the fake.
  - `test_find_returns_empty_when_nothing_matches` and `test_find_raises_lookup_failed_on_fetch_error` (a `FetchError` from the transport).
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement.** In `_judge_instance`, add `entry_ids` (each page URL's last path segment, zero-padded to six digits) to the two `Failure(...)` constructions that follow a successful fetch: the `region` failure and the final edit-refusal failure. The `no-query` and `fetch` failures stay at `()`. Add `"headword"` to `FieldName`. `EntryLookup.find` calls the existing `fetch_entries` with `[token]` and field `"headword"`, parses each page with the injected parser, and keeps matches; it wraps `FetchError` in `LookupFailed`. Rename `resolve.py`'s private `_http_transport` to `http_transport` (and its call site) so Task 13 can reuse it.
- [ ] **Step 4: Run; expect PASS.**
- [ ] **Step 5: GATED manual step, ask the user first.** ADR 0004 section 2 leaves two things to confirm: that a search in the `headword` field for `gehende` returns entry `048274`, and that `matching_entry_urls`' membership test (the result's `search` text must hold the query word) does not drop it. With the user's approval, run `EntryLookup.find("gehende")` once live, with the configured wait and the real user agent, and report the ids returned. If nothing comes back, try the same search without the membership filter once more, and if that works add a keyword to `fetch_entries` that skips the filter for headword searches. If it still fails, stop and ask the user which field to use. Do not send any other live request.
- [ ] **Step 6: Commit** `feat: record entry ids and look up an entry by headword`.

### Task 7b: Backfill entry ids from the cache (optional, needs the user's go-ahead)

ADR 0004 lists this as undecided. Skip the task if the user declines it.

**Files:**
- Create: `boslexicon/services/entry_backfill.py`, `tests/services/test_entry_backfill.py`; modify `boslexicon/cli/cli.py` to add `boslexicon reconcile link-entries FLAG`.

**Interfaces:**
- Consumes: `ledger.failures_for`, `ledger.set_entry_ids`, `BTEntryParser.regions` (plan 1), `query.to_acute`, `folding.fold_text`.
- Produces: `class EntryBackfill` with `__init__(self, parser: BTEntryParser, *, cache_dir: Path, state_dir: Path)` and `run(self, flag: str) -> int`, the number of rows that gained ids. It never opens the network.

- [ ] **Step 1: Write tests** on a tmp cache of two fixture pages and a tmp ledger: a row whose `query_words` (macron form) each occur, after `to_acute` and the eth-thorn fold, in one page's search region gets that page's id; a row matching no cached page is left unchanged; a row that already has `entry_ids` is left unchanged; a second run changes nothing.
- [ ] **Step 2: Run; expect FAIL. Step 3: Implement.** For each row of the flag with empty `entry_ids`, apply the same membership test `matching_entry_urls` applies (every acute query word, eth-thorn folded, a substring of the page's `search` region) over the cached pages, then `set_entry_ids`. A read-only dry run over the real ledger and the 488 cached pages that have a search region gave 192 of 354 rows at least one page (162 none, 54 with three or more), so about 162 rows still need `F5`.
- [ ] **Step 4: Run; expect PASS. Step 5: Commit** `feat: link ledger rows to cached entry pages`.

### Task 8: Sense matcher

**Files:**
- Create: `boslexicon/services/sense_match.py`, `tests/services/test_sense_match.py`

**Interfaces:**
- Consumes: `BTEntry`, `BTSense`, `folding.fold_text` (Task 7).
- Produces: `@dataclass(frozen=True) class SenseMatch(path: tuple[int, ...] | None, present: tuple[str, ...], absent: tuple[str, ...])`; `class SenseMatcher` with `match(self, entry: BTEntry, query_words: Sequence[str]) -> SenseMatch`. `path` indexes into `entry.senses` then `children`. `present` and `absent` are the query words as given, split by whether any sense text holds the folded word.

- [ ] **Step 1: Write tests using the parsed `048274` fixture.**
  - `test_ge_hende_has_si_but_not_thonne`: `match(entry, ["þonne", "sȳ"])` gives `present == ("sȳ",)`, `absent == ("þonne",)`, `path == (1,)` (sense II). Verify against the page first: the ADR says `sȳ` occurs once, printed `sý`, in II.
  - `test_ties_go_to_the_first_sense`; `test_no_sense_scores_gives_none_path`.
  - `test_words_do_not_match_across_a_word_boundary`: a sense whose text is `"ge hende"` does not match the query word `"gehende"` (the reason `fold_text` keeps spaces).
  - `test_short_words_match_whole_words_only`: the query word `"sȳ"` (folds to `sy`) does not match a sense whose only text is `"gesyne"`, and does match `"sý"`.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement.** Split each sense's folded definition and example text into letter runs (`str.isalpha`, the same rule `reconcile/edit._words` uses, so a hyphen is a boundary), and score a sense by how many distinct folded query words equal one of those runs; the best nonzero score wins, ties to page order, children searched depth-first. A whole-word test is needed because query words can be two letters long.
- [ ] **Step 4: Run; expect PASS.**
- [ ] **Step 5: Commit** `feat: pick the sense that matches the query words`.

### Task 8b: Entry provider service

AGENTS.md keeps business logic out of `boslexicon.cli`. Reading cached pages, parsing them, and running `F5`'s lookup are logic, so they live in a service that the app receives, not in `run_review`.

**Files:**
- Create: `boslexicon/services/entry_provider.py`, `tests/services/test_entry_provider.py`

**Interfaces:**
- Consumes: `Failure`, `ledger.set_entry_ids`, `BTEntryParser.parse`, `EntryLookup`, `SenseMatcher`.
- Produces: `@dataclass(frozen=True) class EntryView(entries: tuple[BTEntry, ...], matches: tuple[SenseMatch, ...], problem: str | None)` where `problem` is `None` or one of `"no entry recorded"`, `"page not cached"`, `"unreadable page"`, `"lookup failed"`, `"no entry found"`; and `class EntryProvider` with `__init__(self, parser: BTEntryParser, lookup: EntryLookup, *, cache_dir: Path, state_dir: Path)`, `for_row(self, failure: Failure) -> EntryView` (offline: reads `<id>.html` for each of `failure.entry_ids`, parses, scores each page against `failure.query_words`), and `lookup(self, failure: Failure, headword: str) -> EntryView` (runs `EntryLookup.find(headword)`, writes the ids with `set_entry_ids`, then returns `for_row` of the updated row).

- [ ] **Step 1: Write tests** in a tmp cache with fixture pages `048274` and `000465`: a row with `entry_ids=("048274",)` gives one entry, one match, `problem is None`; a row with `()` gives `problem == "no entry recorded"`; a row naming an id with no file gives `problem == "page not cached"`, not an exception; a row naming two ids gives two entries; `lookup` with a fake `EntryLookup` returning `["048274"]` writes the ids onto the row in the ledger and returns that entry; one returning `[]` gives `"no entry found"` and writes nothing; one raising `LookupFailed` gives `"lookup failed"`; `for_row` never calls `EntryLookup`.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement.** A cached file is read like `fetch_entries` reads one (UTF-8). A page that raises `BTParseError` gives `problem == "unreadable page"`. Add `test_unparseable_cached_page_is_a_problem_not_a_crash` for it.
- [ ] **Step 4: Run; expect PASS.**
- [ ] **Step 5: Commit** `feat: entry provider for the review screen`.

### Task 9: `SnippetField` widget

**Files:**
- Create: `boslexicon/cli/review_app/__init__.py`, `boslexicon/cli/review_app/snippet_field.py`, `tests/cli/test_snippet_field.py`

**Interfaces:**
- Produces: `class SnippetField(TextArea)` with `__init__(self, text: str = "")`, one-line, soft-wrapped, `tab_behavior="focus"`, NFC, OE aliases, and `insert_text(self, text: str) -> None` that inserts at the cursor with the same NFC and combining-mark composition as typing (the insert row calls it). It adds no bindings of its own; the app binds every action key.

- [ ] **Step 1: Write the spike's nine cases as pilot tests**, copied from `docs/superpowers/spikes/2026-12-09-textarea-spike.py` (the spike, kept in the repo; its 9 cases passed on Textual 8.2.8): literal `þ ð æ ā ǣ α ω`; `a` then U+0304 composes to `ā`; `Alt+t`, `Alt+d`, `Alt+'` give `þ ð æ`; `Alt+a` then `e` gives `ē`; pasted `"bāx\ny  z"` gives `"bāx y z"`; Enter inserts nothing; Tab moves focus; `Ctrl+E` leaves text alone; `Alt+a`, `i` after a letter gives a trailing `ī`. Add `test_held_enter_and_crlf_paste_never_add_a_break` `test_combining_key_names_are_in_the_alias_table` (`combining_macron`, `combining_dot_above`), and `test_insert_text_inserts_at_the_cursor_and_composes`: with text `"ab"` and the cursor between them, `insert_text("þ")` gives `"aþb"`; with `"a"` and the cursor after it, `insert_text("̄")` gives `"ā"`.
- [ ] **Step 2: Run; expect FAIL (import error).**
- [ ] **Step 3: Implement `SnippetField`** from the spike file, with the alias table including the combining key names. Put a comment above the table naming `wyrdcraeft/services/dictionary/browse_tui.py` and the wyrdcraeft commit it was taken from (read it with `git -C /Users/cmalek/src/personal/wyrdcraeft rev-parse HEAD`).
- [ ] **Step 4: Run; expect PASS.**
- [ ] **Step 5: Commit** `feat: OE-aware one-line snippet field`.

### Task 10: Raw pane renderer

**Files:**
- Create: `boslexicon/cli/review_app/raw_pane.py`, `tests/cli/test_raw_pane.py`

**Interfaces:**
- Produces: `render_raw(raw_line: str, flag: str, offsets: Sequence[int], *, expanded: bool = False, fold_distance: int = 200) -> rich.text.Text` and `folded_count(raw_line, offsets, flag, fold_distance=200) -> int`.

- [ ] **Step 1: Write tests.**
  - `test_flag_is_inverse_and_tags_are_colored`: spans for `<B>...</B>` and `<I>...</I>` carry distinct styles; the flag span has reverse video.
  - `test_far_text_is_folded_with_a_count`: the rendered plain text contains `"610 chars folded"` for a line with a flag 810 characters from the start and 140 characters shown at the start; `expanded=True` returns the whole line unfolded.
  - `test_record_key_is_dimmed`: the text after the last `@` has a dim style.
  - `test_longest_line_renders_fast`: 29,421 characters renders in under one second.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement** with `rich.text.Text.stylize` over regex tag spans; keep the first 140 characters, fold the middle, show everything within `fold_distance` of any flag.
- [ ] **Step 4: Run; expect PASS.**
- [ ] **Step 5: Commit** `feat: render the raw line pane`.

### Task 11: Entry pane renderer

**Files:**
- Create: `boslexicon/cli/review_app/entry_pane.py`, `tests/cli/test_entry_pane.py`

**Interfaces:**
- Consumes: `BTEntry`, `SenseMatch`.
- Produces: `render_entry(entry: BTEntry, match: SenseMatch, *, expanded: bool = False) -> rich.text.Text` and `render_no_entry(problem: str) -> rich.text.Text`, where `problem` is an `EntryView.problem` value from Task 8b.

- [ ] **Step 1: Write tests using the parsed `048274` fixture.**
  - `test_matched_sense_is_expanded_and_others_collapsed`: plain text contains the examples of sense II, and for sense I only its label, definition, and an example count.
  - `test_expanded_shows_every_sense`.
  - `test_absent_words_banner`: contains `"þonne: absent"` and `"sȳ"`.
  - `test_query_words_are_underlined_across_acute_and_macron`: the span covering `sý` is underlined, and the `sy` inside a longer word is not (whole words only, as in Task 8).
  - `test_labels_are_verbatim` on the `026847` fixture (`I.`, `II.`, `¶.`).
  - `test_no_entry_messages`: `render_no_entry` has its own wording for each of `"no entry recorded"` (it mentions `F5`), `"page not cached"`, `"unreadable page"`, `"lookup failed"`, and `"no entry found"`, and an unknown value does not raise.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement.** Header line (headword, category chips), preface, then the sense tree; a banner when `match.absent` is non-empty or `match.path is None`.
- [ ] **Step 4: Run; expect PASS.**
- [ ] **Step 5: Commit** `feat: render the parsed site entry pane`.

### Task 12: The app

**Files:**
- Create: `boslexicon/cli/review_app/theme.py`, `boslexicon/cli/review_app/app.py`, `tests/cli/test_review_app.py`

**Interfaces:**
- Consumes: Tasks 4 to 11.
- Produces: `class ReviewApp(App[None])` with `ENABLE_COMMAND_PALETTE = False` and `__init__(self, session: ReviewSession, entries: EntryProviderLike)`, where `EntryProviderLike` is a protocol with `for_row(failure: Failure) -> EntryView` and `lookup(failure: Failure, headword: str) -> EntryView` (the Task 8b service satisfies it; tests pass a fake); `REASON_WORDS: dict[str, str]` mapping every reason a ledger row can carry to a plain sentence (`anchor`, `shared-line`, `tag`, `italic`, `boundary`, `region`, `no-query`, `fetch`, and the `flag` and `file` refusals), with the meanings in ADR 0002 and the `Reasons` board of the design artifact; `theme.py` holds the `wyrdcraeft` palette as a Textual `Theme` (colors copied from `wyrdcraeft/services/dictionary/browse_theme.py`, with a comment naming the file and commit).

- [ ] **Step 1: Write pilot tests.**
  - `test_header_shows_key_line_flag_reason_counts_and_progress`: includes `flag 2 of 3 on this line` on a multi-flag line and a progress bar.
  - `test_every_ledger_reason_has_words`: each reason string in `edit.py` and `resolve.py` is a key of `REASON_WORDS`.
  - `test_snippet_is_prefilled_and_flag_selected`.
  - `test_ctrl_s_saves_and_advances`; `test_refusal_is_shown_in_words_and_text_is_kept`.
  - `test_ctrl_n_skips_and_ctrl_p_goes_back`; `test_ctrl_p_is_back_not_the_command_palette` (the screen stack stays one screen deep).
  - `test_f8_f9_change_snippet_length`; `test_ctrl_l_toggles_whole_line`; `test_ctrl_r_resets`.
  - `test_f2_f3_step_between_entries`; `test_f4_expands_senses`.
  - `test_f5_calls_lookup_only_on_keypress`: the provider's `lookup` is never called at startup. `test_f5_does_not_block_the_screen`: a fake `lookup` that waits on a `threading.Event` leaves the app answering a keypress (the snippet still accepts typing and the header shows a looking-up status), and releasing the event fills the pane.
  - `test_ctrl_o_opens_the_entry_in_the_browser`: with `webbrowser.open` monkeypatched, it receives `https://bosworthtoller.com/<id>` for the shown entry, and does nothing when there is none.
  - `test_tab_and_shift_tab_cycle_panes_and_field`; `test_enter_on_the_raw_pane_expands_it`; `test_ctrl_q_quits`.
  - `test_insert_row_inserts_at_the_cursor`: clicking the `þ` button puts `þ` at the cursor in the field and leaves focus in the field; clicking a macron-vowel button inserts the precomposed vowel.
  - `test_no_entry_shows_message_and_screen_still_works` (a fake returning each `EntryView.problem`) and `test_several_entries_show_a_count` (`entry 1 of 2`).
  - `test_footer_lists_every_key_in_the_constraints`, and each F-key footer entry is clickable.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement the app:** header with a progress bar, reason strip (`REASON_WORDS`, the search words and field, and the stored passage when present), two panes (`entry_pane` left, `raw_pane` right, both focusable and scrollable), `SnippetField`, insert-button row (`æ þ ð ȝ`, macron vowels, Greek letters, each calling `SnippetField.insert_text`), and the footer. Bind exactly the constraint keys, all `priority=True` except `Tab` and `Shift+Tab`. `F5` runs `entries.lookup` in a thread worker (`self.run_worker(..., thread=True)`) and shows a looking-up status until it returns, because the configured wait is per request. The provider is injected so tests use a fake.
- [ ] **Step 4: Run; expect PASS. Also run `textual run --screenshot 3` against a tmp-copy fixture and look at it once.**
- [ ] **Step 5: Commit** `feat: the two-pane review app`.

### Task 13: Wire the command; remove the old screen

**Files:**
- Modify: `boslexicon/cli/cli.py` (`review`, and the import on line 21), `doc/source/overview/command_reconcile.rst`, `tests/test_cli_commands.py` (the existing CLI test module; there is no `tests/cli/` module of that name)
- Delete: `boslexicon/reconcile/review.py`, `tests/reconcile/test_review.py`

**Interfaces:**
- Produces: `run_review(flag: str, *, data_file: Path, state_dir: Path, cache_dir, wait_seconds: float, user_agent: str) -> None` in `boslexicon/cli/review_app/__init__.py`, taking the same group-level overrides `resolve` already reads. `run_review` only assembles collaborators; it holds no logic.

- [ ] **Step 1: Write tests.** `test_review_command_passes_group_options_through` (a monkeypatched `run_review` receives the cache, wait, and user-agent options from `ctx.obj`); `test_review_help_no_longer_claims_it_never_fetches`; `test_review_still_fails_when_resolve_holds_the_lock`.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement.** `review` gains `@click.pass_context` (it has none today) and reads `ctx.obj["cache_dir"]`, `["wait_seconds"]`, and `["user_agent"]` as `resolve` does. Update the command docstring to say it fetches only on `F5`. Build the `BTEntryParser`, `EntryLookup`, `EntryProvider` (Task 8b), and `ReviewSession` in `run_review` and run the app under the existing `acquire(state_dir)` lock, using the real `urllib` transport `resolve` builds (`_http_transport`, which Task 7 should expose from `resolve.py` as `http_transport` rather than copy). Delete the old module and its tests. Update the reconcile documentation page with the keys and the snippet behavior.
- [ ] **Step 4: Run `.venv/bin/pytest tests -q`.** Expected: all PASS.
- [ ] **Step 5: Commit** `feat: review uses the snippet screen; remove the whole-line screen`.

### Task 14: Acceptance and close-out

- [ ] **Step 1: Copy `data/oe_bt.txt` and `reconcile/` to a temp directory.** Run `boslexicon reconcile review UNCERTAIN --data-file <tmp>/oe_bt.txt --state-dir <tmp>/reconcile` against the copies. Ask the user to fix three entries by hand: one single-flag line, one line with close flags, one with distant flags; confirm the file diff shows only the snippet changed and the ledger counts fall as expected.
- [ ] **Step 2: Add to `CONTEXT.md`:** `snippet`, `window`, `origin instance`, and `entry ids`, each in one line.
- [ ] **Step 3: Set ADR 0004's status to `accepted`**, and add a note to ADR 0002 that sections 2, 4, and 5 are amended by 0004.
- [ ] **Step 4: Run the gate:** `ruff`, `.venv/bin/mypy` on touched files, `make napoleon-gate`, `graphify update .`. Report pre-existing failures separately.
- [ ] **Step 5: Commit** `docs: accept ADR 0004`.

---

## Self-review notes

- ADR 0004 coverage: panes and strip (12), finding the entry (1, 7, 7b, 8b), sense marking (8, 11), snippet and splice (2, 3, 5), several flags and origin (1, 2, 4, 5), typing (9), keys (12), network and lock (7, 13), code location (all).
- Type names are consistent across tasks: `Window`, `WindowPlanner`, `ReviewStep`, `ReviewSession`, `SaveResult`, `SenseMatch`, `EntryLookup`, `EntryView`, `EntryProvider`, `SnippetField`.
- Task 2's rule for other-flag rows inside a window (kept and re-keyed when the flag string survives in the snippet, otherwise dropped) is this plan's decision. ADR 0004 only says a different flag may remain; confirm it when reviewing the plan.
- The headword search field and the results filter in Task 7 are unconfirmed and gated on a live check with the user's approval. Task 7b is optional until the user decides.
- A review of this plan against the code and cached pages on 10 December 2026 found and fixed: `_resume` and `_start_new` mishandling re-keyed rows (Task 1), F7 and `Ctrl+P` colliding with Textual bindings, `FieldName` having no `headword`, two (not four) `Failure` constructions following a fetch, one fold used for both headword equality and word matching, substring matching of two-letter words, the entry provider living in the CLI layer, `opening_token` being deleted with `review.py`, a scratchpad path as a spike source, and test paths that do not exist (`tests/cli/test_cli_commands.py`).
- Task 7 says `resolve.py`'s private `_http_transport` should be exposed as `http_transport`; it is a one-line rename plus the call site, and is part of Task 7's diff.
