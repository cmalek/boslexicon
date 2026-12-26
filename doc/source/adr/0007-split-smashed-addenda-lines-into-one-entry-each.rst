Split smashed Addenda lines into one entry each
===============================================

Every line of ``data/oe_bt.txt`` is ``key@body@headword``, one entry per line. Toller's Addenda run many short entries one after another, and the file holds some whole runs on the line of the first entry, joined by a ``:`` or by nothing. Line 6013, ``begrafan``, carries the Addenda entry for ``be-grindan`` after its own; a run on ``bearde`` (line 5507) carries dozens. Such a line has the wrong key for most of its text, and a flag in a later entry is refused as ``shared-line`` when the line holds two. This ADR decides how ``boslexicon reconcile split-entries`` finds the entries on a line and puts each on a line of its own.

**Status:** proposed

Decision
--------

1. Where an entry starts
~~~~~~~~~~~~~~~~~~~~~~~~

``EntrySplitter`` in ``boslexicon.services.entry_splitter`` reads each ``<B>…</B>`` span after the first. A span starts a new entry only when all of these hold:

- It is shaped like a headword: words joined by ``-``, ``'`` or a space, beginning with a lower-case letter or ``-``, and not a sense marker (``I.``, ``II.``, ``B. IV.``, ``a``, ``3.``).
- The text before it ends an entry: a stop, ``:``, ``]``, ``)``, ``;`` or a closing italic.
- That text does not end on a cross-reference cue: ``v.``, ``l.``, ``Cf.``, ``see``, ``here``, ``and add``, ``to``, ``and``, or ``Substitute`` (with or without its colon). A bold word after these names or replaces a form inside the same entry.
- Its headword sorts at or after the headword before it, under ``fold_headword_ascii``. Addenda are alphabetical; a cross-reference usually is not. Toller sorts some ``ge-`` words under ``g`` and others under the letter after the prefix, so a word passes if it is in order with the prefix kept or with a leading ``ge-`` and hyphen dropped.

The headword is the bold text before the first ``,`` or ``;``, lower case, with macrons and other marks dropped and ``ǣ`` written ``æ``. That reproduces the last field on 91% of existing lines.

2. Two confidence tiers
~~~~~~~~~~~~~~~~~~~~~~~

A boundary is ``HIGH`` when a join colon ends the text before it, or an Addenda cue follows the headword: ``v.``, ``Cf.``, or ``<I>`` ``Add``, ``Dele``, ``For``, ``Substitute``, ``Take``, ``l.``. Otherwise it is ``REVIEW``. A run applies only ``HIGH`` boundaries; ``--include-review`` applies both. The ``REVIEW`` boundaries are counted in the summary and written to ``--review-file`` as tab-separated ``line, key, headword, occurrence, context``, for a person to read.

A person can then delete the rows that are not entries and pass the file back with ``--apply-review-file``. The run splits every ``HIGH`` boundary and exactly the ``REVIEW`` boundaries left in the file. A row names its boundary by record key, headword, occurrence (a long run can repeat a headword) and the text around it, not by line number, so the file still matches in the same run that splits the ``HIGH`` boundaries. A row that matches nothing, because it was already applied or the file is stale, is reported and does nothing. An older four-column file (no occurrence) is accepted and matches every repeat of its headword.

3. The new lines
~~~~~~~~~~~~~~~~

Each entry becomes ``key@body@headword``. The first keeps the old key and last field. Each later one takes the key ``fold_headword_ascii(headword)`` and the headword form above. The join ``:`` and the space around it are dropped from the end of the body.

Each new line goes in key order, after every line that already has its key, so the file stays sorted (it has no out-of-order keys today) and the Addenda for ``be-grindan`` follow the main ``begrindan`` entry. Lines are split on ``\n`` only, so a ``U+2028`` or form feed inside an entry stays put, and the final newline is kept or absent as it was.

4. The ledger
~~~~~~~~~~~~~

A ledger row names its line by text and offset, not by line number, so inserting lines moves nothing. A split changes the text, so ``record_splits`` in ``boslexicon.reconcile.ledger`` moves each row of a split line onto the entry that holds its flag, rebases its offset, and keeps its entry ids and origin (taking its pre-split instance as origin when it had none). A row that no entry holds is dropped and counted. A line with two flags becomes two lines with one each, so those rows stop being refused as ``shared-line``.

The ledger is rewritten before the data file. If the file write fails, a re-run finds rows that already name the split lines, leaves them, and splits the file the same way.

5. The command
~~~~~~~~~~~~~~

``boslexicon reconcile split-entries [--data-file] [--state-dir] [--dry-run] [--include-review] [--review-file] [--apply-review-file]``. It takes the reconcile lock, never opens the network, and prints one summary line. A second run finds nothing to split. ``run.json`` is not changed; the moved rows carry their origin, so a running ``resolve`` still accounts for them.

What the data showed
--------------------

On a copy of the real file and ledger: 1,154 lines split into 3,312 entries (2,158 added), 290 boundaries left for review. Keeping every other row of the review file and applying it added 145 more entries, one per row kept, and a second run split nothing. The file went from 58,164 to 60,322 lines with no key out of order and every line three fields. All 324 ledger rows kept a valid flag position. A second run split nothing. Every entry produced is unsplittable by the splitter. A check of random ``HIGH`` boundaries found one false positive, ``<I>Substitute</I>: <B>ge-hōn</B>``, which led to the ``Substitute`` cue.

Consequences
------------

- Splitting is a rewrite of ``data/oe_bt.txt``. Commit the file first; a ``--dry-run`` shows the counts without writing.
- ``REVIEW`` boundaries are mostly real entries without a join or cue (``<B>tract;</B> trachtere``), and some are not. They wait for a person, or for ``--include-review``.
- A ``HIGH`` boundary can still be wrong where a join colon follows a bold form that is not an entry; that stays a risk, caught by the sorted-headword test in most cases.
- Entries with a headword that is not shaped as above (``[seim]``, a bold form with digits) are not split.
- Some entries the file already holds on their own line may also appear inside a smashed run. The split does not look for duplicates; it adds the line.
