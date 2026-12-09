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

What ``resolve`` does
---------------------

``resolve`` walks every occurrence of that flag in ``data/oe_bt.txt`` as the
file stood when the run started, including a flag glued to a neighboring
letter such as ``UNCERTAINdeorc``.

For one occurrence it sends one advanced-search request to bosworthtoller.com,
then fetches each result whose text contains the query words. Entry pages are
cached by their own URL. A plain ``?q=`` page is not an entry page. Requests
are serial. The wait applies to every request, including each entry page.

A write replaces only the gap between the nearest letter-words on either side
of the flag. The Entry preview, the examples body, and the search snippet on
each fetched entry page must agree on that gap, including spaces. The
search-results page is not one of those copies. If no entry page was fetched,
or any of those fetches failed, the occurrence is a ledger row and the file
is not written.

A line that contains the flag more than once is searched and then left for
``review``. The file is not written.

The Rich log prints four numbers for this run: started, attempted, successful,
and failed. Successful means the gate wrote the file. Failed means a ledger
row for this run is still present.

What ``review`` does
--------------------

``review`` is one screen over the ledger rows for that flag. It does not
fetch. The header shows the opening token of the raw line, the current line
number, the flag, and the counts of remaining, completed, and skipped rows.

The screen asks for the whole corrected raw line. A submitted line that still
contains that same flag is refused. A different flag may remain. Enter skips
the row and leaves it in the ledger. A later session starts skipped at 0, so
a skipped row is remaining again.

The two commands cannot run at the same time
---------------------------------------------

Both take ``reconcile/reconcile.lock`` and write their pid in it. If the
recorded pid is not running, the next start deletes the lock and takes it.
The lock is deleted on exit.

Runs and the ledger
-------------------

The run record is ``reconcile/run.json``. It stores the flag, the status, the
start snapshot, each successful write, and each repair. Status stays
``running`` until every start occurrence has a judgment, then ``finished``.
A crash, a stop, or a reboot leaves it ``running``.

Starting ``resolve`` again with the same flag resumes that running snapshot
and does not fetch an occurrence already recorded. A running snapshot for a
different flag is left untouched, and the command exits. A finished record
is not reopened. The next ``resolve`` for that flag snapshots the file as it
is now, and does not fetch ledger rows that are still present.

The ledger is ``reconcile/ledger.json``, one file for every flag. A row holds
the raw line, the flag position, the flag, the reason, the query words, the
field searched, and the site passage or none. These three files are runtime
state and are not committed:

- ``reconcile/ledger.json``
- ``reconcile/run.json``
- ``reconcile/reconcile.lock``

Group options
-------------

``--user-agent``, ``--wait``, and ``--cache-dir`` are options on the
``reconcile`` group. They override the settings for that invocation.

The defaults are:

- user agent ``Mozilla/5.0 (wyrdcraeft research; polite crawl)``
- wait 6 seconds
- cache directory ``reconcile/cache`` at the repository root, gitignored. A relative path is resolved from the repository root.

The same values are the settings ``bosworth_toller_user_agent``,
``bosworth_toller_wait_seconds``, and ``bosworth_toller_cache_dir``, with
environment names ``BOSLEXICON_BOSWORTH_TOLLER_USER_AGENT``,
``BOSLEXICON_BOSWORTH_TOLLER_WAIT_SECONDS``, and
``BOSLEXICON_BOSWORTH_TOLLER_CACHE_DIR``.

Word choice and the write rule
------------------------------

The query window, the Old English test, the ending list, and the three-copy
rule are in the ADR. The command does not guess a reading. Neighboring
spellings stay, including macrons, ``ð``, and ``þ``. The write does not
change the line count or drop the trailing newline. There is no switch that
turns the write off, and there is no second search.
