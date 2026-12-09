# Reconcile flags implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `boslexicon reconcile resolve FLAG` and `boslexicon reconcile review FLAG` so a flag in `data/oe_bt.txt` is filled only when bosworthtoller.com's copies agree, and every other case waits in a repo-local ledger.

**Architecture:** One Click group, `reconcile`. Pure functions choose the query and decide whether a gap may be written. A spike, run once before any HTTP client is written, records the advanced-search request and the entry-page shape. The command then searches once per flag instance, fetches each matching entry page by its own URL, and caches those pages. `resolve` and `review` share a pid lock. Auto-update has no off switch. The three-copy agreement is the per-write rule, not a probe built into the command.

**Tech Stack:** Click, Rich, pydantic-settings, pytest. Textual is added only for `review`. No database.

**Spec:** `doc/source/adr/0002-resolve-flags-by-a-main-run-and-a-manual-fix-ledger.rst`

---

## File map

| Path | Responsibility |
|---|---|
| `boslexicon/settings.py` | User agent, wait seconds, cache directory |
| `boslexicon/reconcile/query.py` | Window, Old English mark, word pair, field, acute conversion |
| `boslexicon/reconcile/ledger.py` | One JSON ledger and the run record, atomic replace |
| `boslexicon/reconcile/lock.py` | `reconcile/reconcile.lock` with pid |
| `boslexicon/reconcile/edit.py` | Gap replace for `resolve`, whole-line replace for `review` |
| `boslexicon/reconcile/fetch.py` | Search and entry-page fetch, written only after the spike |
| `boslexicon/reconcile/resolve.py` | Walk instances, log the four numbers |
| `boslexicon/reconcile/review.py` | One Textual screen |
| `boslexicon/cli/cli.py` | `reconcile` group and the two subcommands |
| `doc/source/overview/command_reconcile.rst` | User guide for `resolve` and `review` |
| `doc/source/overview/` | Installed commands, configuration, and the index. Already rewritten. Task 11 removes the "not installed yet" sentences and adds the three settings. |
| `docs/superpowers/spikes/2026-12-08-advanced-search.md` | Spike findings. Committed. |
| `reconcile/ledger.json` | Failures. Gitignored. |
| `reconcile/run.json` | Run status. Gitignored. |
| `reconcile/reconcile.lock` | Pid lock. Gitignored. |

Code lives in the package `boslexicon/reconcile/`. The data directory `reconcile/` at the repo root has no `__init__.py`.

## Stop rule

Task 1 is the spike. If the saved entry page is missing an Entry preview, an examples body, or a search snippet, write `STOP` and do not start Task 7 or Task 8. Tasks 2 through 6 do not fetch and do not read the spike. Task 7 reads the spike file and a saved fixture. It does not invent the request. Task 8 is the command that writes a gap, so it waits on a spike that did not say `STOP`.

## Out of scope

No PDF reader. No second search in another field. No database. No runtime switch that disables auto-update. No reuse of a cached `?q=` page as an entry page. Do not call wyrdcraeft `normalize_old_english` or `normalize_bt_spelling` on the outbound query. Do not retry the hung query `Andreas wæs ahangen`.

---

### Task 1: Spike the advanced search

**Files:**
- Create: `docs/superpowers/spikes/2026-12-08-advanced-search.md`
- Create: `/tmp/bt-unc-resolve/spike/` (fixtures, not committed)

The form page is already cached at `/tmp/bt-unc-resolve/advanced-search.html` (165122 bytes). Do not fetch it again. The static HTML has no `action` URL. The Nuxt payload on that page is empty.

- [ ] **Step 1: Read the cached form**

Confirm the field values `examples` and `fulltext`, and the condition value `and`. Record the input names for row 0, row 1, and the condition.

- [ ] **Step 2: Find the submit URL with at most one extra request**

Search the cached HTML and, if the URL is not there, fetch one referenced `/_nuxt/*.js` file. Wait 6 seconds before that fetch. User agent `Mozilla/5.0 (wyrdcraeft research; polite crawl)`. `curl --connect-timeout 20 --max-time 90`. Host is `bosworthtoller.com`, not `www`. On HTTP 301 or 302, wait 6 seconds and request the same non-www URL again. Do not use `-L`.

- [ ] **Step 3: Send one search**

Query words `mínum` and `fæder` (macrons already converted to acutes), two Examples rows joined by `and`. Wait 6 seconds after the previous fetch. Save the response under `/tmp/bt-unc-resolve/spike/search.html`.

- [ ] **Step 4: Open one matching entry page**

From that response, take one result whose text contains both query words. Fetch that entry URL once. Save it as `/tmp/bt-unc-resolve/spike/entry.html`. Record the URL. Pretty slug URLs have returned HTTP 500 before. Prefer the numeric entry URL the result actually links to.

- [ ] **Step 5: Write the spike note and stop if the examples body is missing**

`docs/superpowers/spikes/2026-12-08-advanced-search.md` must record:

- method, URL, and parameter names
- how a result that contains the query words is recognized
- the entry URL that was fetched
- whether that entry page contains an Entry preview, an examples body, and a search snippet, and the markers the page actually uses for each. The search-results page is not one of the three copies.

If any of those three regions is missing from the entry page, write `STOP` at the top of the note and do not start Task 7. Report that to the user. The command's auto-update is not built on a page shape the spike did not see.

- [ ] **Step 6: Commit the note**

```bash
git add docs/superpowers/spikes/2026-12-08-advanced-search.md
git commit -m "Record the bosworthtoller advanced-search request shape."
```

### Task 2: Settings

**Files:**
- Modify: `boslexicon/settings.py`
- Test: `tests/test_configuration.py`

- [ ] **Step 1: Write the failing test**

```python
def test_reconcile_setting_defaults(self):
    settings = Settings()
    assert settings.bosworth_toller_user_agent == (
        "Mozilla/5.0 (wyrdcraeft research; polite crawl)"
    )
    assert settings.bosworth_toller_wait_seconds == 6
    assert settings.bosworth_toller_cache_dir == "reconcile/cache"
```

- [ ] **Step 2: Run the test and confirm it fails**

Run: `pytest tests/test_configuration.py::TestConfiguration::test_reconcile_setting_defaults -v`

Expected: FAIL, attribute missing.

- [ ] **Step 3: Add the three fields**

```python
bosworth_toller_user_agent: str = Field(
    default="Mozilla/5.0 (wyrdcraeft research; polite crawl)",
    description="User agent for bosworthtoller.com",
)
bosworth_toller_wait_seconds: int = Field(
    default=6, description="Seconds to wait between bosworthtoller.com requests"
)
bosworth_toller_cache_dir: str = Field(
    default="reconcile/cache",
    description="Directory for cached bosworthtoller.com entry pages, relative to the repository root",
)
```

Env prefix is already `BOSLEXICON_`, so the variables are `BOSLEXICON_BOSWORTH_TOLLER_USER_AGENT`, `BOSLEXICON_BOSWORTH_TOLLER_WAIT_SECONDS`, and `BOSLEXICON_BOSWORTH_TOLLER_CACHE_DIR`.

- [ ] **Step 4: Run the test and confirm it passes**

- [ ] **Step 5: Commit**

```bash
git commit -m "Add bosworthtoller fetch settings."
```

### Task 3: Choose the query

**Files:**
- Create: `boslexicon/reconcile/__init__.py`
- Create: `boslexicon/reconcile/query.py`
- Test: `tests/reconcile/test_query.py`

The opening token of a line is the text before the first `@`. Every opening token in `data/oe_bt.txt` is lowercase and has no hyphen and no macron. `abilgan@` matches a candidate `ā-bilgan` only after the candidate loses its macron and its hyphen and is lowercased. `Helende` matches the key `helan`. `werod` does not match `werian`, because bare `-od` is not an ending.

A word is marked when it contains `æ þ ð ȝ` or a macron vowel, or when the longest matching ending leaves an opening token of at least four letters. Endings that leave the stem: `um as ena ne ra es`. Endings rewritten to an infinitive: `odest odon ode` → `ian`, `iende` → `ian`, `ende` → `an`, `anne enne` → `an`. Try the longest ending first. `anne` must be tried before `ne`.

A query word is a letter-run inside the 60 characters before the flag or the 60 characters after it. Only the flag's own characters are excluded. In `UNCERTAINdeorc`, `deorc` is a word in the right-hand window. A word more than 60 characters from the flag is not a candidate. Characters inside `<` and `>` are not words, so a tag name is not a word. Length is the number of characters. `ǣc` and `āc` have length 2. Italic state is tracked from the start of the raw line.

The search sends two distinct words, or one, or none. The same spelling is not sent twice. When a spelling occurs more than once, keep the occurrence with the smaller gap to the flag, then rank. Two longest means length descending, then the smaller gap between the word and the flag. The order is: two longest distinct marked words of at least four letters; if fewer than two, two longest distinct marked words of at least two letters; if exactly one marked word, keep it and pair it with the longest other word of at least four letters outside italics, else the longest other word of at least four letters anywhere, else send it alone; if no marked word, two longest distinct words of at least four letters outside italics, else two longest distinct words of at least four letters anywhere, else one such word, else no request.

The field is `examples` when the nearest `:--` before the flag has no `<B>` between it and the flag. Otherwise `fulltext`. Two words are two rows joined by `and`. One word is sent alone. No word means no request.

Macrons become acutes in the query only: `ā á`, `ē é`, `ī í`, `ō ó`, `ū ú`, `ȳ ý`, `ǣ ǽ`, and the capitals. `ð` and `þ` are unchanged.

- [ ] **Step 1: Write failing tests for the examples in the ADR**

Cover at least:

- `abilgan` matches candidate `ā-bilgan` against opening token `abilgan`
- `<B>āc</B>. <I>Take here the passage given under</I> ǣc UNCERTAIN <I>and add: dat.</I> ǣc (āc)` yields `ǣc` and `āc`, not `passage` and `given`
- one marked word beside longer editorial words keeps the marked word and pairs it with the longest other word, rather than searching the two editorial words
- a longer marked word more than 60 characters from the flag is not chosen
- `UNCERTAINdeorc` still yields `deorc` from the right-hand window, and the flag characters are not a word
- `folgode` is marked because `folgian` is an opening token in the fixture keys
- `Helende` is marked because `helan` is an opening token
- `bisceopum` is marked because `bisceop` is an opening token
- `werod` is not marked when `werian` is the only relevant key
- `grafan` is not marked merely because `graf` is a key
- `mínum` is the query form of `mīnum`
- a window after `:--` with no `<B>` before the flag selects `examples`
- a window with `<B>` between `:--` and the flag selects `fulltext`
- `ð` is not folded to `þ`

Use a tiny key list in the test. Do not read all of `oe_bt.txt` in the unit test.

- [ ] **Step 2: Run the tests and confirm they fail**

Run: `pytest tests/reconcile/test_query.py -v`

- [ ] **Step 3: Implement `choose_query(line, flag_at, keys) -> Query | None`**

`Query` holds `words`, `field`, and `acute_words`. Return `None` when the window has no usable word. The returned words are the surface tokens. `acute_words` is what is sent.

- [ ] **Step 4: Run the tests and confirm they pass**

- [ ] **Step 5: Commit**

```bash
git commit -m "Choose the advanced-search words for a flag."
```

### Task 4: Ledger and run status

**Files:**
- Create: `boslexicon/reconcile/ledger.py`
- Test: `tests/reconcile/test_ledger.py`

One file, `reconcile/ledger.json`, holds every failure for every flag. `reconcile/run.json` holds one run: its flag, its status, the start snapshot, and each successful judgment as the start raw line plus the flag offset. A success is not a ledger row. Both files are replaced by writing a temporary file in the same directory and renaming it.

A failure record holds the raw line, the flag offset, the flag, the reason, the query words, the field, and the site passage or `null`. An instance is that raw line plus that offset. Started is every occurrence of the flag string, including `UNCERTAINdeorc`.

A run stays `running` until every instance present at start is a success, a remaining failure, or a repair, then `finished`. Resume a `running` snapshot only when its flag is the argument. A `running` snapshot for another flag is left untouched, and the command exits. A `finished` record, or a missing file, starts a new snapshot of the file as it is now. Ledger rows for this flag whose raw line is still present are failures and are not fetched. A row whose raw line is gone is dropped and is not put in the new snapshot. A repair is recorded only when the snapshot is `running` and its flag matches. A repair is not a success. Failed counts only this flag's snapshot rows that are still present. Attempted is successes plus remaining failures plus repairs.

- [ ] **Step 1: Write failing tests**

Cover append, atomic replace, resume skipping a recorded failure, resume skipping a recorded success that is not in the ledger, dropping a missing raw line, recording that drop as repaired only when the run is `running` for the same flag, leaving a `running` snapshot for another flag untouched, starting a new snapshot when the record is `finished`, not fetching this flag's ledger rows that are still present, and started counting a glued flag in `M UNCERTAINdeorc`.

- [ ] **Step 2: Run the tests and confirm they fail**

- [ ] **Step 3: Implement the ledger and the run record**

- [ ] **Step 4: Run the tests and confirm they pass**

- [ ] **Step 5: Commit**

```bash
git commit -m "Record reconcile failures and run status in the repo."
```

### Task 5: Pid lock

**Files:**
- Create: `boslexicon/reconcile/lock.py`
- Test: `tests/reconcile/test_lock.py`

- [ ] **Step 1: Write failing tests**

A live pid in `reconcile/reconcile.lock` makes the second acquire raise. A lock whose pid is not running is deleted and the new acquire succeeds. Exit deletes the lock. Use a fake `pid_alive` callable in the test.

- [ ] **Step 2: Run the tests and confirm they fail**

- [ ] **Step 3: Implement the lock**

- [ ] **Step 4: Run the tests and confirm they pass**

- [ ] **Step 5: Commit**

```bash
git commit -m "Keep resolve and review from writing at the same time."
```

### Task 6: Edits to oe_bt.txt

**Files:**
- Create: `boslexicon/reconcile/edit.py`
- Test: `tests/reconcile/test_edit.py`

The left anchor is the nearest word that ends before the flag and does not overlap it. The right anchor is the nearest word that starts after the flag and does not overlap it. A word is a run of letters, including `æ`, `þ`, `ð`, `ȝ`, and macron vowels. Punctuation is not an anchor. The file slice is the exact raw text between those anchors. It contains the flag and any letters glued to it. The raw slice contains no tags. The anchors plus the file slice occur once in the file. The flag is outside italics and is not the token against a record-boundary `@`.

The three copies are the Entry preview, the examples body, and the search snippet of each fetched entry page. The search-results page is not a copy. Tags are stripped before anchors are sought. In each region, each anchor word occurs exactly once, and the left one ends before the right one starts. Otherwise the outcome is a failure, reason `anchor`. The first match is not used. Every region's slice must be identical, including spaces, and the agreed slice must not contain the flag. Site text is matched exactly: an acute does not match a macron, and `ð` does not match `þ`.

The write replaces the raw slice with that agreed slice. A fixture `Ispeniun UNCERTAIN (Hispania` becomes `Ispeniun (Hispania` when every copy's slice is ` (`. The historical line had `<I>` before the next word, so that raw slice contains a tag and is a ledger case, not this fixture. `M UNCERTAINdeorc earfoðe` replaces the slice between `M` and `earfoðe` when those two words each occur once in every copy. A copy where `M` occurs twice is a failure, even if an earlier span happens to match.

A line that contains the flag more than once is not passed to this replace. Forty-eight lines have two or more `UNCERTAIN` flags. `review` replaces the whole raw line, once. The submitted line must not contain that same flag. A different flag may remain. The line count and trailing newline stay unchanged. On success, drop every ledger entry whose raw line is the old line.

Tests use a small string with a known line count. They must not rewrite `data/oe_bt.txt`.

- [ ] **Step 1: Write failing tests**

Cover `Ispeniun UNCERTAIN (Hispania` → `Ispeniun (Hispania` when the copies agree on ` (`, `M UNCERTAINdeorc earfoðe` → `M deorc earfoðe` when the copies agree on ` deorc ` and each anchor occurs once, a copy where `M` occurs twice, an acute that does not match a macron, a file `ð` that does not match a site `þ`, a repeated file slice, an italic flag, `UNCERTAIN@byld` as the flag against `@key`, a tag inside the raw slice, an agreed slice that still contains the flag, a review line that still contains the flag, and a line-count change.

- [ ] **Step 2: Run the tests and confirm they fail**

- [ ] **Step 3: Implement both replaces**

- [ ] **Step 4: Run the tests and confirm they pass**

- [ ] **Step 5: Commit**

```bash
git commit -m "Replace a flag gap or a whole raw line only when the file stays intact."
```

### Task 7: Fetch entry pages

**Files:**
- Create: `boslexicon/reconcile/fetch.py`
- Test: `tests/reconcile/test_fetch.py`
- Read: `docs/superpowers/spikes/2026-12-08-advanced-search.md`
- Fixture: copy `/tmp/bt-unc-resolve/spike/search.html` and `entry.html` into `tests/reconcile/fixtures/`

Do not start this task if the spike note says `STOP`.

- [ ] **Step 1: Write a failing test against the saved search fixture**

The test loads `tests/reconcile/fixtures/search.html` and asserts the entry URL recorded in the spike note is one of the URLs whose text contains both `mínum` and `fæder`. Other hits that also contain both words are returned too. A second test loads `entry.html` and asserts the Entry preview, the examples body, and the search snippet named in the spike note. It does not read those regions from the search-results fixture.

- [ ] **Step 2: Run the tests and confirm they fail**

- [ ] **Step 3: Implement the parser and the client**

The client uses the method, URL, and parameter names from the spike note. The cache directory default is `reconcile/cache` at the repository root. A relative `bosworth_toller_cache_dir` is resolved from the repository root, not from the process's current directory. It sleeps `wait_seconds` after every request, including each entry page. It caches the entry body under a filename derived from the entry URL inside the cache directory. If that file exists and is larger than 1000 bytes, it does not fetch again. A file whose name is only a query stem is not a cache hit. Timeouts are 20 seconds to connect and 90 seconds total. On 301 or 302, wait and request the same URL once more. If that response is again a redirect, the fetch is a failure. Do not follow redirects with `-L`.

- [ ] **Step 4: Run the tests and confirm they pass**

The tests must not open a network connection. Pass a transport that reads the fixtures.

- [ ] **Step 5: Commit**

```bash
git commit -m "Fetch matching Bosworth-Toller entry pages and cache them by URL."
```

### Task 8: `reconcile resolve`

**Files:**
- Modify: `boslexicon/cli/cli.py`
- Create: `boslexicon/reconcile/resolve.py`
- Test: `tests/reconcile/test_resolve_cli.py`

The group options are `--user-agent`, `--wait`, and `--cache-dir`. They override the settings. The flag argument is required and is one of `UNCERTAIN`, `ILLEGIBLE`, `ILLIGIBLE`, `ILLEGABLE`, `GREEK`, or `HEBREW`. Any other argument is rejected.

The Rich log prints started once, then attempted, successful, and failed after each instance. Successful means the edit was written. Failed means a ledger row was appended, including a fetch error. A fetch error is not retried in that run.

Use the region markers named in the spike note. For one flag on a line, read the Entry preview, the examples body, and the search snippet from each fetched entry page. Do not read a copy from the search-results page. If no entry page was fetched, append a ledger row and do not write. An empty set of pages is not agreement. If any matching entry page fails to load, append a ledger row and do not write from the pages that did load. Task 6's anchors and slice are how those regions are compared. Write only when every matching entry page loaded and every region on every fetched page has the same slice. A missing anchor, a repeated anchor, a tag in the raw slice, a disagreeing slice, or a missing region is a ledger row. The stored passage is the entry text that was compared, or `null`. Record each successful write in `run.json` as the start raw line plus the flag offset.

A line with two or more occurrences of the flag is searched per occurrence and then recorded as `shared-line`. The file is not written. No usable query word is a ledger row with no request, and that row is a judgment. A fetch error is a judgment and is not retried.

On start, resume a `running` snapshot only when its flag is the argument, and skip instances recorded as failures, successes, or repairs. If the snapshot is `running` for another flag, exit without writing it. If the record is `finished` or missing, snapshot the file as it is now and do not fetch this flag's ledger rows that are still present. Drop a ledger row whose raw line is no longer in the file. Record a repair only when that snapshot is `running` for this flag. Started stays the original count. Successful counts gate writes. Failed counts this flag's snapshot rows that are still present. Attempted is successes plus remaining failures plus repairs. The run finishes only when every start instance is one of those three. Pass every opening token in the file as `keys`. The command acquires the same lock as `review`. There is no switch that turns auto-update off.

- [ ] **Step 1: Write a failing CLI test**

Use `CliRunner` and a temporary fixture file. One single-flag line agrees, the slice is replaced, and `run.json` records that start line and offset. One single-flag line disagrees and the ledger gains a row. One line with two flags is not written and gains two `shared-line` rows. A search that returns no entry page gains a ledger row and does not write. A fetch that fails for one of two matching pages gains a ledger row and does not write. A second invoke of the same flag resumes and does not fetch the failure, the success, or a repaired instance. An invoke for a different flag, while the first snapshot is `running`, exits without changing that snapshot. An invoke after `finished` snapshots the file as it is and does not fetch a ledger row that is still present. A flag with no query word gains a ledger row and no request is made. An argument other than the six flag names is rejected. The command acquires the lock.

- [ ] **Step 2: Run the test and confirm it fails**

Run: `pytest tests/reconcile/test_resolve_cli.py -v`

- [ ] **Step 3: Implement the group and `resolve`**

Walk every occurrence of the flag string from the snapshot taken at the start of this run. Do not skip a glued flag. Do not write a shared line. `choose_query` receives every opening token in the file.

- [ ] **Step 4: Run the test and confirm it passes**

- [ ] **Step 5: Commit**

```bash
git commit -m "Add reconcile resolve."
```

### Task 9: `reconcile review`

**Files:**
- Modify: `pyproject.toml` (add `textual`)
- Create: `boslexicon/reconcile/review.py`
- Test: `tests/reconcile/test_review.py`

One screen, showing only ledger rows for the flag argument. Header shows the opening token of the raw line, the current line number found by searching for that exact line, the flag, remaining, completed, and skipped. The body shows the reason, the site passage or none, and the raw line in a text area. Save refuses a line that still contains that flag, writes when the line is unique, drops every ledger entry for the old line, and adds the number dropped to completed. If `run.json` is `running`, its flag is this flag, and its start snapshot contains that raw line and offset, the save records each dropped instance as repaired. A later `resolve` of that same flag does not fetch it. A `finished` run is not given a repair record. Enter or the skip action leaves the entry in the ledger, increments skipped, and does not count it in remaining. Quit leaves the rest. A later session starts skipped at 0. The screen does not fetch.

- [ ] **Step 1: Add textual and write a failing test for save, refuse, and skip**

Test the decision function with a temporary file, including a save that records a repair in a running `run.json`. A Textual pilot test is required only for the header bindings, not for a pixel check.

- [ ] **Step 2: Run the test and confirm it fails**

- [ ] **Step 3: Implement the one screen**

`review` acquires the same pid lock as `resolve`. It does not fetch.

- [ ] **Step 4: Run the test and confirm it passes**

- [ ] **Step 5: Commit**

```bash
git commit -m "Add reconcile review."
```

### Task 10: Ignore runtime files

**Files:**
- Modify: `.gitignore`

- [ ] **Step 1: Ignore the ledger, the run record, and the lock**

```
/reconcile/ledger.json
/reconcile/run.json
/reconcile/reconcile.lock
/reconcile/cache/
```

Do not ignore `docs/superpowers/spikes/`.

- [ ] **Step 2: Commit**

```bash
git commit -m "Ignore the reconcile ledger and lock."
```

### Task 11: Document the commands

**Files:**
- Modify: `doc/source/overview/command_reconcile.rst`
- Modify: `doc/source/overview/configuration.rst`
- Modify: `doc/source/overview/usage.rst`
- Modify: `doc/source/overview/faq.rst`
- Modify: `doc/source/index.rst`
- Modify: `doc/source/overview/quickstart.rst`

The overview already describes `version` and `settings` as they work today, and `command_reconcile.rst` already states the ADR. Do not put `group1`, tfmate, or AWS back into these pages.

- [ ] **Step 1: Remove the "not installed yet" sentences**

In `index.rst`, `quickstart.rst`, `usage.rst`, `faq.rst`, and `command_reconcile.rst`, delete the sentences that say `reconcile` is not installed. The pages should read as the guide for the command Task 8 and Task 9 added.

- [ ] **Step 2: Document the three settings that now exist**

Add `bosworth_toller_user_agent`, `bosworth_toller_wait_seconds`, and `bosworth_toller_cache_dir` to `configuration.rst` and to the field list in `usage.rst`, with the environment names `BOSLEXICON_BOSWORTH_TOLLER_USER_AGENT`, `BOSLEXICON_BOSWORTH_TOLLER_WAIT_SECONDS`, and `BOSLEXICON_BOSWORTH_TOLLER_CACHE_DIR`. Defaults stay the user agent `Mozilla/5.0 (wyrdcraeft research; polite crawl)`, wait 6, and cache `reconcile/cache` at the repository root. That directory is gitignored. A relative cache path is resolved from the repository root. State that `--user-agent`, `--wait`, and `--cache-dir` on the `reconcile` group override them for that invocation.

- [ ] **Step 3: Build the docs**

From the boslexicon repo, build the Sphinx HTML and confirm `command_reconcile` is in the output and that `group1`, `tfmate`, and `__FILL_ME_IN__` are gone.

- [ ] **Step 4: Commit**

```bash
git commit -m "Document reconcile next to the installed commands."
```

## ADR coverage

| ADR rule | Task |
|---|---|
| `reconcile resolve` and `reconcile review` | 8, 9 |
| Flag argument, six flag names | 8 |
| Group-level user agent, wait, cache | 2, 8 |
| Gap-only auto write, three agreeing copies, line count, trailing newline | 6, 8 |
| One search, then matching entry URLs, cache by URL | 1, 7 |
| Word choice, endings, opening token, acutes, `ð`/`þ` | 3 |
| Examples vs fulltext | 3 |
| No request when no word | 3 |
| Spike, then permanent auto-update | 1, 8 |
| Run status, resume, successes in `run.json`, four numbers, glued flags counted | 4, 8 |
| Review counts, skip returns next session, same flag refused | 9 |
| Review and resolve cannot overlap, pid lock | 5, 8, 9 |
| Ledger in `reconcile/`, one file, required fields | 4 |
| User guide for the commands | 11 |
| No PDF, no second search | out of scope |
