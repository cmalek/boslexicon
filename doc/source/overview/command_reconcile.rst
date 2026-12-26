Reconcile flags
===============

``boslexicon reconcile`` is specified by
:doc:`/adr/0002-resolve-flags-by-a-main-run-and-a-manual-fix-ledger`.
This page is the user guide for that command. The ADR is the decision
record.

The group has four commands. All but ``split-entries`` take one flag argument.

.. code-block:: bash

    boslexicon reconcile resolve FLAG
    boslexicon reconcile split-entries
    boslexicon reconcile link-entries FLAG
    boslexicon reconcile review FLAG

The flag is one of ``UNCERTAIN``, ``ILLEGIBLE``, ``ILLIGIBLE``, ``ILLEGABLE``,
``GREEK``, or ``HEBREW``. Any other argument is rejected. A flag is not a
needs-review mark.

The workflow
------------

0. ``split-entries`` puts each entry of a smashed line on a line of its own,
   so a flag sits on the line of the entry it belongs to. Run it once,
   before ``resolve``, and commit ``data/oe_bt.txt`` first.
1. ``resolve`` walks every occurrence of the flag in ``data/oe_bt.txt``.
   It writes a gap only when the copies on bosworthtoller.com agree.
   Every other occurrence is a row in ``reconcile/ledger.json``.
2. ``link-entries`` links each ledger row that has no entry pages to the
   cached pages that hold its search words, so ``review`` can show the
   site entry beside the line without a request. Run it once after
   ``resolve``; it never opens the network.
3. ``review`` opens that flag's ledger rows on one two-pane screen. You
   edit a snippet of the raw line beside the parsed bosworthtoller.com
   entry, and a save writes the whole line with only that snippet
   changed. ``Ctrl+N`` leaves the row. Quit writes nothing.
4. A later ``resolve`` of the same flag snapshots the file as it stands
   then. Rows still in the ledger are not fetched again. A repair
   recorded while the run was ``running`` is not fetched again either.

One flag at a time. A running snapshot for a different flag is left
byte for byte as it is, and the new ``resolve`` exits with this message:

.. code-block:: text

    A running snapshot for a different flag already exists; exiting without touching it.

What ``resolve`` does
---------------------

``resolve`` walks every occurrence of that flag in ``data/oe_bt.txt`` as the
file stood when the run started, including a flag glued to a neighboring
letter such as ``UNCERTAINdeorc``. ``UNCERTAINHēr`` keeps ``Hēr``. A hyphen
immediately before the flag is not glued to it.

For one occurrence it sends one advanced-search request, then fetches each
result whose text contains the query words. The request is a POST with no
body. The URL is ``https://bosworthtoller.com/dictionary/api/search/advanced``
with one query parameter, ``q``. Entry pages are fetched by the result id,
zero-padded to six digits, as in ``https://bosworthtoller.com/000465``. A
plain ``?q=`` page is not an entry page.

Requests are serial. The wait applies after every request, including the
last, and including each entry page. A 301 or 302 waits and requests that
same URL once more. A second redirect fails the fetch. The command does
not follow a ``Location`` header.

Entry pages are cached under ``reconcile/cache/`` as ``{id}.html``, for
example ``000465.html``. A file is a hit only when it exists and is larger
than 1000 bytes. A relative cache path is resolved from the repository
root, not from the current directory.

The outbound query sends ``ð`` and ``þ`` as spelled, and does not change
case. When a search result is tested for those words, ``ð``, ``Ð``, ``þ``,
and ``Þ`` count as one character. The slice written into the file has to
match exactly, so ``ð`` and ``þ`` stay different there, and so do an acute
and a macron.

A write replaces only the gap between the nearest letter-words on either
side of the flag. The Entry preview, the examples body, and the search
snippet on each fetched entry page must agree on that gap, including
spaces. Those three regions are parts of the entry page. The
search-results page is not one of those copies. If no entry page was
fetched, or any of those fetches failed, the occurrence is a ledger row
and the file is not written. Pages that did load are not used to fill a
gap when another fetch for that occurrence failed.

A line that contains the flag more than once is searched and then left for
``review``. The file is not written. The ledger reason is ``shared-line``.

The Rich log prints ``Started:`` once. That number is the original run's
start count, including on a resume. After each occurrence it prints the
lemma (the raw text before the first ``@``), then the raw text around
the flag (40 characters on each side, with ``...`` where the line
continues), then ``Attempted:``, ``Successful:``, and ``Failed:``.
Successful means the gate wrote the file. Failed means a ledger row for
a start occurrence of this flag is still present. Attempted is
successful plus failed plus repairs. Repairs are counted and are not a
separate label on that line.

What ``split-entries`` does
---------------------------

Toller's Addenda run short entries one after another, and some lines of
``data/oe_bt.txt`` hold a whole run, joined by a ``:`` or by nothing.
``split-entries`` cuts such a line into one ``key@body@headword`` line per
entry and inserts each new line in key order, after any line that already has
its key. It moves the ledger rows of a split line onto the entry that holds
their flag. It sends no request and prints one line, for example
``split 1154 lines, adding 2158 entries; 290 boundaries left for review``.

A boundary with a join colon or an Addenda cue (``v.``, ``Add``, ``Dele``)
is split. One with neither is left for review. ``--review-file PATH`` writes
those to a tab-separated file. Delete the rows that are not separate entries
and pass the file back with ``--apply-review-file PATH`` to split the rows
you kept, along with every join-or-cue boundary, in one run. A row that
matches nothing (already split, or the file is out of date) is reported and
changes nothing. ``--include-review`` splits all of them instead.
``--dry-run`` reports the counts and writes nothing. A second run finds
nothing to split. See ADR 0007.

What ``restore-l-stroke`` does
------------------------------

OCR read the abbreviation ł (Old English *oððe*, "or") as a one-letter ``l``.
``restore-l-stroke`` turns it back, but only where a plain word stands on each
side of the ``l`` in the text of an attestation. It never changes the key,
the headword field, or anything inside ``<I>`` or ``<B>``. A bare ``l`` in a
citation or a sense number is nearly always the digit ``1`` (``Bt. 32, l;``,
``(l) an object``, ``VII. l a.``, ``l Pet. 3, 4``) and is left alone. ł is one
character like ``l``, so every offset in the ledger still holds: the command
only re-keys the rows and the run snapshot to the changed lines. It sends no
request and prints one line, for example
``restored ł on 1167 lines (1483 words); 52 ledger rows re-keyed``.
``--dry-run`` reports the counts and writes nothing, and ``--changes-file PATH``
writes every restored word with its context so it can be checked. A second
run finds nothing. See ADR 0008.

What ``fix-thorn`` does
-----------------------

OCR sometimes read þ as ``b`` or ``p``. ``python bin/thorn_report.py
data/oe_bt.txt thorn_report.tsv`` writes a ranked list of words that may have
lost a thorn: a rare word with a ``b`` or ``p`` whose þ form the file uses far
more often. It reads attestation text and the headword field, never italics,
bold, or ``[bracketed]`` etymology, and it changes nothing. Delete the rows
that are wrong and pass the file to ``fix-thorn --apply-review-file PATH``.

A row in attestation text changes one letter in place. A row in the headword
field changes the headword field and the first bold span the same way, and,
when the key is the folded headword, the key as well (``þ`` folds to ``th``),
so the line moves to its sorted place, after any line that has the new key.
Ledger rows and the run snapshot follow the changed lines, and their offsets
shift by the longer key. Every row is matched against the line as it was, by
the text around its word, so a changed line is left alone. A row that matches
nothing (already applied, or a case for a hand fix) is listed and changes
nothing. ``--dry-run`` reports the counts and writes nothing. A second run
finds nothing to do. See ADR 0009.

What ``link-entries`` does
--------------------------

Rows written before entry ids existed, and rows whose search found no
page, record no entry pages, so ``review`` shows ``no entry recorded`` on
them. ``link-entries`` reads the cached entry pages under
``reconcile/cache/`` and gives each row that has no ids, and stores query
words, every cached page whose search text holds all of those words
(macrons read as acutes, ``ð`` and ``þ`` as one letter). Rows that
already have ids are left alone. It prints ``linked N of M rows``, where
M counts the rows it could try (no ids, some query words), adding how
many cached pages it skipped as unreadable, and takes the same lock as
``resolve`` and ``review``. It sends no request.
A row it cannot link can still be looked up with ``F5`` in ``review``.

What ``review`` does
--------------------

``review`` is one screen over the ledger rows for that flag. It is
specified by
:doc:`/adr/0004-review-edits-a-snippet-beside-the-parsed-site-entry`.
It fetches only when you press ``F5``, and never at startup.

The screen, top to bottom:

- A header with the record key (the raw text before the first ``@``), the
  line number (``?`` when the line is missing or occurs more than once),
  the flag, the reason, and the saved, skipped, and remaining counts. A
  line with several flags adds ``flag N of M on this line``. The header
  always ends with ``Ctrl+Q quits``.
- A strip with the reason in words, the search words and field the failed
  run used, and the site passage it compared, when the row stores one.
- Two panes side by side. The left pane is the bosworthtoller.com entry
  as a sense tree, with the best-matching sense marked. The right pane is
  the raw line, with ``<B>`` and ``<I>`` colored, the flag highlighted, and
  text more than 200 characters from every flag folded to a marker; the
  trailing ``@key`` stays visible.
- The edit field, a row of insert buttons (``æ þ ð ȝ``, the macron vowels,
  and Greek letters; a click inserts at the cursor), and the key footer.

The snippet
~~~~~~~~~~~

The edit field holds a snippet, not the whole line. It is prefilled with
the text about 120 characters either side of the flag, snapped outward to a
word boundary and never cutting through a ``<...>`` tag, with the flag
selected. At the start or end of the line the snippet stops there. The rest
of the line is locked. A save splices the edited snippet into the line in
place of the original window, so the line count and the final newline do
not change.

``F8`` narrows the window and ``F9`` widens it, by 40 characters, down to
a floor of 20. A window that grows over the next flag on the line merges
that flag into the snippet, and one save clears both. ``Ctrl+R`` returns
the field to the original snippet. ``Ctrl+L`` switches the field between
the snippet and the whole line, for the rare fix that reaches outside any
window. A change of window refills the field and discards an unsaved edit.

The field is one line. Enter inserts nothing, pasted line breaks and tabs
become single spaces, and text is stored in NFC. The prefilled snippet
keeps its runs of spaces, so a save changes only the text you edit.

Keys
~~~~

.. list-table::
   :header-rows: 1
   :widths: 20 80

   * - Key
     - Action
   * - ``Ctrl+S``
     - Save the snippet.
   * - ``Ctrl+N``
     - Skip the row and leave it in the ledger.
   * - ``Ctrl+P``
     - Go back to the previous skipped row this session.
   * - ``Ctrl+R``
     - Reset the snippet to its original window.
   * - ``Ctrl+O``
     - Open the shown entry's page in the browser.
   * - ``F2`` / ``F3``
     - Show the previous or next recorded entry.
   * - ``F4``
     - Expand or collapse the senses.
   * - ``F5``
     - Look up the entry on bosworthtoller.com. The only network path.
   * - ``F8`` / ``F9``
     - Narrow or widen the snippet window.
   * - ``Ctrl+L``
     - Toggle between the snippet and the whole line.
   * - ``Tab`` / ``Shift+Tab``
     - Move focus between the panes and the field.
   * - ``Enter``
     - On the focused raw-line pane, expand or fold the raw line. In the
       edit field it inserts nothing.
   * - ``Ctrl+Q``
     - Quit. Nothing is written.

Every F-key action also has a clickable footer entry, because a Mac
keyboard may send media functions for the F keys unless ``fn`` is held.
``Ctrl+P`` is Textual's command palette key; the palette is off in this
screen.

Typing Old English
~~~~~~~~~~~~~~~~~~

The field takes ``ð``, ``þ``, ``æ``, precomposed macron vowels, Greek
letters, and a base letter followed by a combining mark, from the keyboard
and from paste. These Alt keys also type for you:

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Key
     - Types
   * - ``Alt+a``
     - A combining macron, applied to the next letter you type.
   * - ``Alt+w``
     - A combining dot above, applied to the next letter you type.
   * - ``Alt+d`` / ``Alt+Shift+D``
     - ``ð`` / ``Ð``
   * - ``Alt+t`` / ``Alt+Shift+T``
     - ``þ`` / ``Þ``
   * - ``Alt+'`` / ``Alt+Shift+'``
     - ``æ`` / ``Æ``

A bare combining macron or dot above, as a macOS dead key sends it,
combines with the next letter in the same way.

Fetching with ``F5``
~~~~~~~~~~~~~~~~~~~~

A row records the entry pages its failed judgment fetched, and the left
pane shows them from the cache. A row with none shows ``no entry recorded``;
run ``link-entries`` first, or press ``F5``. ``F5`` sends one headword
search for the line's own headword, the first ``<B>`` span after the record
key (cut at its first comma, semicolon, colon, or full stop, with macrons
sent as acutes), or for the record key when the line has no such span. It
keeps the result pages whose headword matches that headword or the record
key once macrons, acutes, hyphens, spaces, and case are removed, ``æ`` is
read as ``ae``, ``þ`` and ``ð`` as ``th``, ``œ`` as ``oe``, and the marks
``( ) [ ] ? = '`` are dropped. So the key ``aefdyne`` finds the entry
``æf-dȳne``. It writes their ids onto the row and caches the
pages. It goes through the same fetcher as ``resolve``, with the same user
agent, wait, and cache settings, so a lookup takes several seconds. It runs
in the background with a status in the header, and a save waits until it
finishes. A failed lookup says why in the status line. Cached pages are
not fetched again.

Saving
~~~~~~

A save writes only when the raw line occurs in the file exactly once, the
snippet does not contain the flag being fixed, the snippet has no line
break, and the line count and the final newline stay as they are. A
different flag may remain in the snippet. Each refusal is shown in words
(``flag``, ``newline``, or ``file``) and keeps what you typed. A save for a
line that is no longer the current one is refused as ``stale``, and the
screen is redrawn on the current line.

If the data file is written but the ledger cannot be updated, for example
when the disk fills, the status says the file was written and the ledger
was not. The screen moves on, because that line's rows no longer match the
file. Run ``resolve`` again to repair the ledger, and do not save that line
again. Any other failed save says the data file was not changed and keeps
what you typed.

A save clears every flag its window covered. The remaining ledger rows on
that line are re-keyed to the new line, with their offsets shifted by the
change in length, so a row never points at a line that no longer exists.
Saved increases by the number of flags the save cleared. If ``run.json`` is
``running`` for this flag, each cleared start occurrence is a repair. A
finished run does not gain a repair. After a save, the next flag on the same
line is shown at once.

``Ctrl+N`` leaves the ledger row, increments skipped, and remaining
excludes rows skipped in this session. A skipped row that a later, wider
save clears counts as saved, not skipped. A new session starts skipped and
saved at 0, so a skipped row is remaining again. Quit writes nothing.

When the ledger for that flag is empty, or every row has been dealt with,
the header says ``nothing left to review``.

The commands cannot run at the same time
----------------------------------------

``resolve``, ``split-entries``, ``link-entries``, and ``review`` all take
``reconcile/reconcile.lock`` with a
non-blocking exclusive flock and write this process's pid in the file. If another live process
holds the lock, the command prints ``reconcile lock held by process N``
and exits 1. A dead pid, a non-integer, or an empty file is overwritten
once this process holds the flock. On exit the file is removed only while
it still names this process.

Runs and the ledger
-------------------

The run record is ``reconcile/run.json``. It stores the flag, the status,
the start snapshot, each successful write, and each repair. Status stays
``running`` until every start occurrence is a success, a remaining ledger
row, or a repair, then ``finished``. A crash, a stop, or a reboot leaves
it ``running``.

Starting ``resolve`` again with the same flag resumes that running
snapshot and does not fetch an occurrence already recorded. A start
occurrence whose raw line is already gone, and which is neither a success
nor a ledger row, is recorded as a repair on that resume. A running
snapshot for a different flag is left untouched, and the command exits.
A finished record is not reopened. The next ``resolve`` for that flag
snapshots the file as it is now, and does not fetch ledger rows that are
still present. When every current occurrence is already a ledger row,
that new snapshot is marked ``finished`` immediately, so another flag is
not blocked.

When a repair is recorded, ``run.json`` is written before
``ledger.json``.

The ledger is ``reconcile/ledger.json``, one file for every flag. A row
holds the raw line, the flag position, the flag, the reason, the query
words, the field searched, and the site passage or none. A reason is one
of:

- ``no-query``: no query words could be chosen, so no request was sent.
- ``fetch``: the search or an entry fetch failed. A non-JSON 200 body, a
  missing id, or a body that is not UTF-8 is this reason. The file is
  not written and the run continues.
- ``region``: a fetched page was missing the Entry preview, the examples
  body, or the search snippet.
- ``shared-line``: the line contains the flag more than once.
- ``italic``: the flag sits in italics.
- ``boundary``: the character immediately after the flag is ``@``.
- ``anchor``: the copies do not agree on one slice, or a side word is
  missing or not unique.
- ``tag``: the raw slice contains ``<`` or ``>``.
- ``flag``: the agreed slice, or a review replacement, still contains
  that flag.
- ``file``: the raw line is not unique, or the edit would change the
  line count or the trailing newline.

These paths are runtime state and are not committed:

- ``reconcile/ledger.json``
- ``reconcile/run.json``
- ``reconcile/reconcile.lock``
- ``reconcile/cache/``

Options
-------

``--user-agent``, ``--wait``, and ``--cache-dir`` are options on the
``reconcile`` group. They override the settings for that invocation.
``review`` reads them too, for its ``F5`` lookup.

The defaults are:

- user agent ``Mozilla/5.0 (wyrdcraeft research; polite crawl)``
- wait 6 seconds after each request
- cache directory ``reconcile/cache`` at the repository root, gitignored

The same values are the settings ``bosworth_toller_user_agent``,
``bosworth_toller_wait_seconds``, and ``bosworth_toller_cache_dir``, with
environment names ``BOSLEXICON_BOSWORTH_TOLLER_USER_AGENT``,
``BOSLEXICON_BOSWORTH_TOLLER_WAIT_SECONDS``, and
``BOSLEXICON_BOSWORTH_TOLLER_CACHE_DIR``.

``resolve``, ``split-entries``, and ``review`` each take ``--data-file`` and
``--state-dir``; ``link-entries`` takes only ``--state-dir``.
``--data-file`` defaults to ``data/oe_bt.txt`` at the repository root and
must name an existing file. ``--state-dir`` defaults to ``reconcile/`` at
the repository root. That directory holds ``ledger.json``, ``run.json``,
and ``reconcile.lock``.

Word choice and the write rule
------------------------------

The query window, the Old English test, the ending list, and the
three-copy rule are in the ADR. The command does not guess a reading.
Neighboring spellings stay, including macrons, ``ð``, and ``þ``. The
write does not change the line count or drop the trailing newline. There
is no switch that turns the write off, and there is no second search.
