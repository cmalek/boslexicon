Reconcile flags
===============

``boslexicon reconcile`` is specified by
:doc:`/adr/0002-resolve-flags-by-a-main-run-and-a-manual-fix-ledger`.
This page is the user guide for that command. The ADR is the decision
record.

The group has two commands. Both take one flag argument.

.. code-block:: bash

    boslexicon reconcile resolve FLAG
    boslexicon reconcile review FLAG

The flag is one of ``UNCERTAIN``, ``ILLEGIBLE``, ``ILLIGIBLE``, ``ILLEGABLE``,
``GREEK``, or ``HEBREW``. Any other argument is rejected. A flag is not a
needs-review mark.

The workflow
------------

1. ``resolve`` walks every occurrence of the flag in ``data/oe_bt.txt``.
   It writes a gap only when the copies on bosworthtoller.com agree.
   Every other occurrence is a row in ``reconcile/ledger.json``.
2. ``review`` opens that flag's ledger rows on one screen. A save
   replaces the whole raw line. Enter leaves the row. Quit writes
   nothing.
3. A later ``resolve`` of the same flag snapshots the file as it stands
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

What ``review`` does
--------------------

``review`` is one screen over the ledger rows for that flag. It does not
fetch, and it does not open the network.

The header is the opening token, the line number, the flag, and the
counts:

.. code-block:: text

    {opening token}    line {n|none}    {flag}    remaining: {r}    completed: {c}    skipped: {s}

The opening token is the raw text before the first ``@``. The line number
is the 1-based unique exact match of the raw line, or ``none`` when that
line is missing or occurs more than once. The body shows the reason, the
site passage or ``none``, and the raw line in a text area. The footer
shows the keys.

- ``ctrl+s`` saves the text area as the whole corrected raw line.
- ``enter`` skips the row. Enter does not insert a newline, including
  while the text area is focused.
- ``ctrl+q`` quits.

A save writes only when the raw line occurs once, the replacement does
not contain that same flag, and the line count and the trailing newline
stay as they are. A different flag may remain. The save drops every
ledger row for that old raw line, whichever flag the row was filed
under. Completed increases by the number of rows dropped. If
``run.json`` is ``running`` for this flag and the start snapshot contains
that raw line and offset, each dropped start occurrence is a repair. A
finished run does not gain a repair. A refused save shows
``refused: {reason}`` in the reason slot and leaves the file and the
ledger unchanged. A row whose raw line is already gone shows
``line none``, and a save is refused with ``file``.

Enter leaves the ledger row, increments skipped, and remaining excludes
rows skipped in this session. A new session starts skipped and completed
at 0, so a skipped row is remaining again. Quit writes nothing.

When the ledger for that flag is empty, the header is:

.. code-block:: text

    {flag}    no entries remain    remaining: 0    completed: {c}    skipped: {s}

The two commands cannot run at the same time
---------------------------------------------

Both take ``reconcile/reconcile.lock`` with a non-blocking exclusive
flock and write this process's pid in the file. If another live process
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
``review`` does not read them, because it does not fetch.

The defaults are:

- user agent ``Mozilla/5.0 (wyrdcraeft research; polite crawl)``
- wait 6 seconds after each request
- cache directory ``reconcile/cache`` at the repository root, gitignored

The same values are the settings ``bosworth_toller_user_agent``,
``bosworth_toller_wait_seconds``, and ``bosworth_toller_cache_dir``, with
environment names ``BOSLEXICON_BOSWORTH_TOLLER_USER_AGENT``,
``BOSLEXICON_BOSWORTH_TOLLER_WAIT_SECONDS``, and
``BOSLEXICON_BOSWORTH_TOLLER_CACHE_DIR``.

``resolve`` and ``review`` each take ``--data-file`` and ``--state-dir``.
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
