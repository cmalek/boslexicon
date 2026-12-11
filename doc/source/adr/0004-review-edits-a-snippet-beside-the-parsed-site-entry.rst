Review edits a snippet beside the parsed site entry
===================================================

``resolve`` wrote 5 of 359 ``UNCERTAIN`` flags and left 354 for ``review``. The first ``review`` screen asks for the whole raw line in a plain text area, shows the site passage as unformatted text, and cannot be relied on for ``ð``, ``þ``, macrons, or Greek. A raw line can be over a thousand characters, and the longest is 29,421. This ADR locks a screen a person can work through 354 times.

It amends ADR 0002 sections 2, 4, and 5 where they describe the remediation screen and the ledger. The amendments are listed under Consequences.

**Status:** accepted. Section 6 passed its spike, and a hand test of the finished screen on a copy of the real data (2026-12-10) confirmed snippet editing, special-character typing, F5 look-up and Ctrl+Q.

Decision
--------

1. Two panes, then the edit field
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The screen has, top to bottom:

- A header: the headword key, the line number, the flag, the reason, and the remaining, saved, and skipped counts, with a progress bar. A line with more than one flag adds ``flag 2 of 3 on this line``.
- A strip with the reason in words, the search words and field used, and, when the row stores one, the site passage the failed run compared.
- Two panes side by side. The left pane is the bosworthtoller.com entry, parsed by ADR 0003 and shown as a sense tree. The right pane is the raw line from ``oe_bt.txt``.
- The edit field under both panes, then a row of insert buttons, then the key footer.

The right pane shows the raw line with ``<B>`` and ``<I>`` colored, the flag highlighted, and the record key dimmed. Text more than 200 characters from every flag on the line is folded to a marker such as ``610 chars folded``. Pressing Enter on the focused raw pane expands it. The folded text is never edited.

The colors are the ``wyrdcraeft`` Textual theme's palette. Color is never the only signal: a flag is also inverse, and a tag is also in angle brackets.

2. Finding the site entry for a row
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

A ledger row has never recorded which entry pages it was judged against. Matching the headword to the cache finds no page for 203 of the 354 rows, and several for 16, so the left pane cannot be filled by guessing.

A row gains ``entry_ids``: the six-digit ids, in ADR 0003's sense, of the entry pages the failed judgment fetched. ``resolve`` writes them on every row it records from now on. An existing row loads with an empty tuple.

The left pane shows the pages in ``entry_ids``, and ``F2`` and ``F3`` step between them when there is more than one. A row with none shows ``no entry recorded`` and offers ``F5``, which looks the entry up.

``F5`` is the only network path in ``review``. It sends one search through the same fetcher ``resolve`` uses, with the same user agent, wait, and cache settings, for the opening token of the raw line in the site's ``headword`` field. The spike note lists ``headword`` among the searchable fields, but ``resolve`` has only ever searched ``examples`` and ``fulltext``, and it keeps a result only when its ``search`` text holds the query word. On 10 December 2026, with the author's approval, one live ``headword`` search for ``gehende``, with the configured wait and user agent, returned entry 048274 among six entries whose headword equals the token. The field search works and the results filter keeps it. ``F5`` keeps the result entry pages whose headword equals the token once macrons, acutes, hyphens, and case are removed and ``ð`` is read as ``þ``, writes their ids onto the row, and caches the pages. The search and each page fetched wait the configured seconds, so a lookup takes several seconds and runs in a background thread with a visible status. ``review`` never fetches at startup or without a keypress.

3. Marking the sense that matches
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The left pane marks one sense. Each sense is scored by how many of the row's ``query_words`` appear in its examples and definition as whole words. Both sides are folded first: macrons and acutes are removed, ``ð`` is read as ``þ``, and case is dropped. Whole words are needed because a query word can be two letters long: ``sȳ`` folds to ``sy``, which sits inside many longer words. The sense with the highest nonzero score is expanded and marked, and ties go to the first in page order. Every whole-word occurrence of a query word in the page is underlined.

When no sense scores, the pane says so and lists which query words are absent. For ``ge-hende`` the page has no ``þonne`` and one ``sȳ``, printed ``sý``. That is the likely reason that instance failed, and the person should see it at once.

Sense labels are shown as printed. The other senses are collapsed and ``F4`` expands or collapses them all.

4. The edit field holds a snippet
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The field is prefilled with a window of the raw line around the flag, and the flag is selected. The window is 120 characters on each side, snapped outward to a word boundary and never cutting through a tag. At the start or end of the line it stops there.

The rest of the line is locked. Saving splices the edited snippet into the line in place of the original window and writes the whole new line. The line count and trailing newline are unchanged.

``F8`` narrows the window and ``F9`` widens it, and a window that grows over the next flag on the line merges it into the snippet. ``Ctrl+R`` returns the field to the original snippet. ``Ctrl+L`` switches the field to the whole line for the rare fix that reaches outside any window. The field soft-wraps.

The field is one line. Enter inserts nothing, and pasted text has its line breaks replaced by single spaces. A save is refused for three reasons, each shown in the strip in words: the snippet still contains the flag being fixed (``flag``), the snippet contains a line break (``newline``), or the splice would change the line count or the final newline, or the original line is no longer in the file exactly once (``file``). A different flag may remain in the snippet. A refusal keeps what was typed.

This needs a new splice function in ``boslexicon.reconcile.edit``. ``replace_line`` refuses any new line that contains the flag anywhere, which cannot work on a line with several flags.

5. A line with several flags
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Of the 72 adjacent flag pairs on multi-flag lines, 37 have overlapping windows and 35 do not. Flags whose windows overlap share one merged snippet, with both highlighted, and one save clears both. A merged snippet is at most 443 characters in the ledger today, with a median of 249.

Flags whose windows do not overlap are separate steps in line order. After a save, the next flag on that line is shown at once with its own window, whatever the queue order says.

After each splice, the line's remaining ledger rows are re-keyed to the new raw line with offsets shifted by the change in length. A row never points at a line that no longer exists.

Re-keying must not break the run's accounting. The run's start snapshot holds each instance as it was at the start, and the finish check needs every start instance to be a success, a remaining failure, or a repair. Each row therefore gains ``origin_raw_line`` and ``origin_offset``, the instance it began as. A row that was never re-keyed has an origin equal to its own instance. Failed counts, the finish check, and repairs all use the origin. A repair is recorded for a cleared flag's origin, not for its current instance. Resuming a running snapshot compares its start instances with rows by origin, so a re-keyed row is not mistaken for a start instance whose line is gone. A new run takes its snapshot from the file as it is, so it resets every surviving row's origin to its own instance. ``record_splice`` does this. It replaced ``record_review``, which dropped every row for the old line and recorded repairs by current instance.

The ``flag N of M on this line`` header counts steps saved in the current session, so saving flag 1 of 2 shows flag 2 of 2. The count restarts when the screen is reopened, and a fresh session shows only the steps that remain.

The saved count rises by the number of flags a save cleared. A repair is still recorded only when the run is ``running`` and its flag is the flag ``review`` was given.

6. Typing special characters
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The edit field must accept ``ð``, ``þ``, precomposed macron vowels, a base letter followed by a combining mark, and Greek letters, from the keyboard and from paste. Typed or pasted combining marks are composed to NFC.

The proven implementation is wyrdcraeft's ``OldEnglishSearchInput``, which handles macOS dead-key combining marks, the ``Alt+t``, ``Alt+d``, ``Alt+'``, ``Alt+a``, and ``Alt+w`` aliases, and NFC on paste. It subclasses ``Input``. This screen's field is a ``TextArea``, whose key handling is different, and no one has shown the same code path works there.

On 9 December 2026 a throwaway spike, a ``TextArea`` subclass run against Textual 8.2.8 under the pilot, passed 9 of 9 cases: the literal characters ``þ ð æ ā ǣ α ω``; a base letter followed by U+0304, composed to NFC; the ``Alt+t``, ``Alt+d``, and ``Alt+'`` aliases; ``Alt+a`` then a vowel; pasted NFD text with a line break, stored flat and NFC; Enter inserting nothing; Tab moving focus; and ``Ctrl+E`` leaving the text alone. A bare combining mark reaches the widget as a key named ``combining_macron`` with no character, so the alias table must include those key names. The author then typed every Old English character with and without macrons, Greek letters, and unusual linguistic characters by hand in their own terminal, and all entered correctly. The spike passed both ways, so this section is accepted and the ``Input`` fallback is not needed. A ``TextArea`` subclass is the field.

The alias code is copied into boslexicon with a comment naming the wyrdcraeft file and commit it came from. No test spans the two repositories.

Greek letters come from the keyboard's own input and from an insert row of the common letters. The row also holds ``æ þ ð ȝ`` and the macron vowels. A click inserts at the cursor.

7. Keys
~~~~~~~

The keys avoid every binding a Textual 8.2.8 ``TextArea`` defines, including ``Ctrl+A``, ``Ctrl+E``, ``Ctrl+K``, ``Ctrl+U``, ``Ctrl+W``, ``Ctrl+D``, ``Ctrl+Z``, ``F6``, ``F7`` and the arrow combinations, and the Alt keys the aliases use. ``Ctrl+P`` is the one key that collides, with Textual's own command palette. The app turns the palette off, and a test pins that ``Ctrl+P`` goes back. A Mac laptop may send media functions for the F keys unless ``fn`` is held, so every F-key action also has a clickable footer entry.

- ``Ctrl+S`` saves.
- ``Ctrl+N`` skips and leaves the ledger row.
- ``Ctrl+P`` goes back to the previous skipped entry this session. A save is final and is not undone here. ``Ctrl+Z`` undoes typing in the field.
- ``Ctrl+R`` resets the snippet.
- ``Ctrl+O`` opens the shown entry's page in the browser.
- ``F2`` and ``F3`` step between recorded entries. ``F4`` expands or collapses senses. ``F5`` looks up an entry. ``F8`` and ``F9`` narrow and widen the window. ``Ctrl+L`` toggles whole-line editing.
- ``Tab`` and ``Shift+Tab`` move focus between the panes and the field, and the field is configured so Tab does not insert.
- ``Ctrl+Q`` quits.

8. Network and lock
~~~~~~~~~~~~~~~~~~~

``review`` takes the same pid lock as ``resolve``. It opens a connection only for ``F5``, only after a keypress, and only through the shared fetcher. Cached pages are never fetched again.

9. Where the code lives
~~~~~~~~~~~~~~~~~~~~~~~

The Textual widgets and app move to ``boslexicon.cli``. The window, the splice, the re-keying, the sense scoring, and the session state are service classes in ``boslexicon.services`` with no Textual import, so they are tested without a terminal. The settings the screen needs are in ``boslexicon.settings``.

Consequences
------------

354 flags are worked from one screen. A long line is edited through a snippet of a few hundred characters.

This ADR changes locked ADR 0002 behavior, and its tests change with it:

- A ledger row gains ``entry_ids``, ``origin_raw_line``, and ``origin_offset``. Existing rows load with defaults.
- ``record_splice`` replaced ``record_review``. It re-keys rows and records repairs and failed counts by origin.
- ``review`` is no longer fetch-free. It fetches on ``F5`` only.
- ``review`` refuses a save by snippet, not by whole line, and gains a splice function.
- The remediation screen's keys change, and Enter no longer skips.
- The Textual code moves out of ``boslexicon.reconcile``.

Not decided here: queue order, which stays in ledger order; whether ``resolve`` should relax its rules to clear some of the 120 ``shared-line`` rows; and prefilling the snippet with the site's own reading for the 178 rows that store a site passage. The last would likely save the most time, and a later ADR should weigh it.

The backfill of ``entry_ids`` on the existing rows from the cache, without any request, was built as ``boslexicon reconcile link-entries FLAG``. Each row stores the words ``resolve`` searched, and the pages that search returned were cached. Matching those words, with acutes, against each cached page's ``search`` text gives 192 of the 354 rows at least one page (162 none, 54 with three or more), against 151 by headword. The rest need ``F5``, one live search each at several seconds a request. On a read-only dry run the backfill linked 192 of the 354 rows, which spares most of those lookups.

Considered options
------------------

Editing the whole raw line in the field was rejected. A line can be tens of thousands of characters, and the field becomes unmanageable.

A modal editor opened from a list was rejected. It hides the two copies while the person types.

Treating every flag on a line as an independent queue item was rejected. The second flag would come up far from the first, with no hint that the line had just changed.

Keeping ``review`` fully offline was rejected. Without a recorded page for 57% of the rows, the left pane is empty for most of the queue.

Finding each row's page by matching headwords, with no stored ids, was rejected. It fails for 203 of 354 rows and is ambiguous for 16 more.

Importing the key handling from wyrdcraeft was rejected. It couples two projects for about eighty lines.

Keeping Ctrl+E and Ctrl+K for senses and skip was rejected. A ``TextArea`` already binds both.
