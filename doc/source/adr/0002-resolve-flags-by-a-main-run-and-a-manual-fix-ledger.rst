Resolve flags by a main run and a manual-fix ledger
===================================================

``oe_bt.txt`` still contains flag tokens. Resolving them by hand in a model session rereads the same rules on every wake. This ADR locks a command that applies a reading only when the site copies agree, and keeps every other case for a person.

bosworthtoller.com remains the authority for the printed text. The command does not guess. The file's macrons, ``ð``, and ``þ`` stay as they are except where an agreed gap is filled.

**Status:** proposed

.. note::

   Sections 2, 4, and 5 are amended by ADR 0004.

Decision
--------

1. Two commands, one flag argument
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The flag is a mandatory argument. ``UNCERTAIN``, ``ILLEGIBLE``, ``ILLIGIBLE``, ``ILLEGABLE``, ``GREEK``, and ``HEBREW`` are flags. A flag is not a needs-review mark.

Both commands sit on a Click group, ``reconcile``. The user-agent, wait, and cache overrides are options on that group.

``boslexicon reconcile resolve FLAG`` is the main run. It walks every instance of that flag, sends one search, fetches each matching entry page, and either writes the gap or records a failure.

``boslexicon reconcile review FLAG`` is the remediation run. It is one Textual screen over the manual-fix ledger. Textual is a new dependency. Rich stays the log for the main run.

2. What the main run may write
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

An automatic write replaces only the gap. The left anchor is the nearest word that ends before the flag and does not overlap it. The right anchor is the nearest word that starts after the flag and does not overlap it. A word is a run of letters, including ``æ``, ``þ``, ``ð``, ``ȝ``, and vowels with macrons. Punctuation is not an anchor. The file slice is the exact raw text between those anchors, and it contains the flag, including any letters glued to the flag. The raw slice contains no tags. The anchors plus the file slice occur once in the file.

The three copies are three regions of each fetched entry page: the Entry preview, the examples body, and the search snippet on that same page. The search-results page is not a copy. Tags are removed before the anchors are sought. In each region, each anchor word occurs exactly once, and the left one ends before the right one starts. The text between them is that region's slice. Every region on every fetched entry page has the same slice, including spaces. The agreed slice does not contain the flag. An acute on the site does not match a macron in the file, and ``ð`` does not match ``þ``. A missing anchor, a repeated anchor, or a disagreeing slice is a failure. The first match is not used.

The flag is outside italics. The flag is not the token sitting against a record-boundary ``@key``. The write replaces that raw slice with the agreed slice. Neighboring spellings stay, including macrons, ``ð``, and ``þ``. A fixture ``Ispeniun UNCERTAIN (Hispania`` becomes ``Ispeniun (Hispania`` when every copy's slice is `` (``. The historical line had ``<I>`` before the next word, so that raw slice contains a tag and stays a failure.

A line that contains the flag more than once is not auto-edited. Each of its instances is still searched and recorded as a failure, so the run can finish. ``review`` replaces that whole line. Forty-eight lines contain two or more ``UNCERTAIN`` flags.

The write does not change the line count or drop the trailing newline. The file has 58,163 lines today. The check is that this write left the count and the final newline as it found them.

Anything else is a failure. A fetch error is a failure and is not retried in that run.

3. The search
~~~~~~~~~~~~~

Each instance sends one advanced-search request. There is no second search. The run then opens each result that contains the query words and fetches that entry page, unless that page is already cached. If any of those fetches fails, the instance is a failure and the pages that did load are not a basis for a write. Entry pages are cached by their own URL. A plain ``?q=`` page already in the cache is not an entry page. Fetches stay serial, and the wait applies to each of them.

The window is 60 characters on either side of the flag. Only the flag's own characters are excluded. In ``UNCERTAINdeorc`` the tail ``deorc`` is a word in the right-hand window. A word farther than 60 characters from the flag is not a candidate, whatever its length. When a spelling occurs more than once, the occurrence with the smaller gap to the flag is the one that is ranked. A word is marked Old English when it contains ``æ``, ``þ``, ``ð``, ``ȝ``, or a vowel with a macron. Editorial English does not. It is also marked when stripping one ending leaves a headword of at least four letters. The headword is the token before the first ``@`` on the line. The longest ending is tried first. Whether a word stands in italics is read from the raw line, so an ``<I>`` that opened before the window still counts.

That opening token has no macrons and no hyphens, and it is lowercase. On the line that begins ``abilgan@``, the printed headword is ``ā-bilgan`` and the closing token is ``a-bilgan``. The compare removes macrons and hyphens from the candidate, lowercases it, and matches it to the opening token. ``Helende`` matches ``helan``. The search query does not lowercase and does not strip macrons. Macrons in the query are sent as acutes.

These endings leave the stem: ``-um``, ``-as``, ``-ena``, ``-ne``, ``-ra``, ``-es``. ``bisceopum`` and ``bisceopas`` become ``bisceop``. ``healfne``, ``mīnne``, ``sylfne``, and ``hwilcne`` lose ``-ne``. ``eallra`` loses ``-ra``. ``bisceopes`` and ``cyninges`` lose ``-es``. Pronouns that decline use these adjective endings. ``hwilcne``, ``hwilces``, ``hwilcum``, and ``hwilcra`` are that list.

These endings are rewritten to an infinitive: ``-odest``, ``-odon``, and ``-ode`` become ``-ian``; ``-iende`` becomes ``-ian``; ``-ende`` becomes ``-an``; ``-anne`` and ``-enne`` become ``-an``. ``folgode`` becomes ``folgian``. ``fleogende`` becomes ``fleogan``. ``tellanne`` becomes ``tellan``. The strip only has to show that the token is Old English. ``Helende`` matches ``helan`` once it is lowercased. ``werod`` is not marked by these endings. Bare ``-od`` is not one of them.

A query word is a run of letters. Characters inside ``<`` and ``>`` are not words. Length is the number of characters. ``ǣc`` is two characters, U+01E3 and ``c``. ``āc`` is two characters, U+0101 and ``c``.

The pair is two distinct words. The same spelling is not sent twice. Two longest means length descending, then the smaller gap between the word and the flag. The order is:

1. Two longest distinct marked words of at least four letters.
2. If fewer than two, two longest distinct marked words of at least two letters.
3. If exactly one marked word of at least two letters, keep it. The partner is the longest other word of at least four letters outside italics, or, if there is none, the longest other word of at least four letters anywhere. If there is no partner, send the marked word alone.
4. If no marked word, two longest distinct words of at least four letters outside italics. If fewer than two, two longest distinct words of at least four letters anywhere. One such word is sent alone. No such word means no request.

On line 250 the window contains ``<B>āc</B>. <I>Take here the passage given under</I> ǣc UNCERTAIN`` and, after the flag, ``ǣc (āc)``. The marked words are ``ǣc`` and ``āc``. The search is those two, not ``passage`` and ``given``.

Macrons are converted to acutes in the query only. ``ð`` and ``þ`` are sent as they stand in the file. The site is treated as matching either character. The file is not rewritten to match that.

When the choice yields two words, the search is two rows joined by **and**. The attestation test only chooses the field. A ``:--`` precedes the flag, and no ``<B>`` sits between that ``:--`` and the flag: both rows are Examples. Otherwise both rows are Fulltext. The two words are never packed into one box.

One word is sent alone, with no **and**. No word means no request, and the instance is a failure.

The request URL of the advanced form was not on the static page. A spike, not this command, confirms that a search hit can be opened by its entry URL and that the entry page itself carries an Entry preview, an examples body, and a search snippet. The results page only supplies entry URLs. Auto-update is then part of the command. A write still requires those three entry-page regions to agree. The command has no switch that turns auto-update off.

4. Runs survive a stop
~~~~~~~~~~~~~~~~~~~~~~

A main run has a status and a flag. It stays ``running`` until every flag instance present at its start has a judgment. Only then is it ``finished``. A crash, a manual stop, or a reboot leaves it ``running``.

``resolve`` starts in one of three ways. If the run record is ``running`` and its flag is the argument, resume that snapshot and judge only instances it has not recorded. If the run record is ``running`` for a different flag, exit without changing the record or the ledger. ``resolve ILLEGIBLE`` does not resume or replace an unfinished ``UNCERTAIN`` run. If the record is ``finished`` or missing, snapshot the file as it is now. Ledger rows for this flag whose raw line is still in the file are failures and are not fetched. A row whose raw line is gone is dropped and is not part of the new snapshot.

A successful judgment is stored in the run record, because the ledger holds failures only. Resume does not fetch an instance already stored there, even though the written line no longer matches the start snapshot. A saved failure whose raw line is no longer in the file is dropped at the start. If the run is ``running``, its flag is the argument, and that raw line and offset are in its start snapshot, the drop records the instance as repaired. Resume does not fetch a repaired instance. A save against a ``finished`` run does not write a repair into that old snapshot.

The four numbers belong to the main run. Started is every occurrence of that flag string when the run began, including a flag glued to a neighboring letter. Successful means the gate wrote the file. Failed means a ledger row for this flag's start-snapshot instance is still present. Rows for another flag do not count. A repaired instance is neither a success nor a remaining failure. Attempted is successes plus remaining failures plus repairs. The numbers continue from judgments already recorded and update after each instance. The run is finished only when every start instance is one of those three.

The remediation screen shows the headword key, the line's current number, the flag, how many ledger entries remain, how many this session has saved, and how many this session has skipped. Remaining excludes skips. A later remediation session starts with skipped at 0, so skipped entries are back in remaining. A save that clears the flag drops every ledger entry for that old line, and completed increases by how many entries were dropped.

``review`` cannot open while ``resolve`` is running. The lock in section 6 is what enforces that. A failure repaired by ``review`` is not fetched again. If that raw line is no longer in the file when ``resolve`` next starts, the ledger entry is dropped. A repair is recorded only when the run is ``running`` and its flag is the flag ``review`` was given. A later ``resolve`` of a ``finished`` run snapshots the file as it is, so a line ``review`` already replaced is not walked again.

5. The manual-fix ledger
~~~~~~~~~~~~~~~~~~~~~~~~

There is one ledger, for every failure, in ``reconcile/`` at the repository root. Each record holds the whole raw line, the flag position, the flag, the reason, the query words, the field searched, and the site passage when the search returned one. The run status is in that same folder, so a reboot does not drop it.

A flag instance is that exact raw line plus the position of the flag in it. The line number on the screen is found again from the exact line.

The remediation screen asks for the whole corrected raw line. Enter skips and leaves the entry. A submitted line that still contains that flag is refused. A different flag may remain. The replacement is written only when that raw line occurs once, and the line count and trailing newline are unchanged.

The tool does not open a PDF. The stored raw line is what a person uses to search the site or a printed copy.

6. Settings
~~~~~~~~~~~

The user agent, the wait between requests, and the cache directory are settings. The cache default is ``reconcile/cache`` at the repository root, and that directory is gitignored. A relative cache path is resolved from the repository root, not from the process's current directory. The wait default is 6 seconds. The user agent default is ``Mozilla/5.0 (wyrdcraeft research; polite crawl)``. Each may be overridden on the command line. Requests are serial. A cached page is not fetched again.

The ledger and the run record are each written by replacing a temporary file, so a crash does not leave a half-written file.

``resolve`` and ``review`` cannot run at the same time. Both take ``reconcile/reconcile.lock`` and write their pid in it. If the lock names a pid that is not running, the next start deletes the lock and takes it. The lock is deleted on exit.

Consequences
------------

``UNCERTAIN`` occurs 359 times. 306 of those stand as their own word. 53 are glued to a neighboring letter, as in ``UNCERTAINdeorc`` and ``a-geUNCERTAINau``. Started counts all 359.

Of the 306 word-boundary ``UNCERTAIN`` flags measured on 8 December 2026, before the ending list was added, 178 have two marked words of at least four letters. 28 more have two marked words only when three-letter marked words are allowed. Those counts do not include ``ǣc`` and ``āc``, which are two characters. 95 have no such pair and fall through to unmarked words outside italics, which includes Latin in roman and English that the file did not italicize. 5 fall through to words inside italics. An inflected word is marked when one of the endings above leaves a headword. ``penegas`` is still unmarked, because the headword is ``pening`` and the stem left by those endings is ``peneg``. A strong past is unmarked: ``bāt`` is not ``bītan``, and ``bundon`` is not ``bindan``. ``hine`` is not ``hē``, and ``þisne`` leaves ``þiss``. ``ieldra`` is not ``eald``. A cognate that carries a macron, such as ``būk`` or ``pāda``, is preferred. A miss on any of these is a manual fix. That residual is accepted.

Of 359 ``UNCERTAIN`` flags measured the same day, 263 sit after a ``:--`` with no ``<B>`` between. 73 of those sit inside a bracket opened after the ``:--``. 76 have no ``:--``. 18 have a ``<B>`` between the ``:--`` and the flag, and that tag is sometimes a sense number inside a citation. A misfiled search becomes a manual fix. It does not become an edit.

Wyrdcraeft's ``normalize_old_english`` folds ``ð`` to ``þ`` and strips length marks. That function is not the outbound query. ``normalize_bt_spelling`` turns the site's acutes into macrons when a spelling is read back. The query does the opposite for length marks, and only in the request.

Considered options
------------------

A model loop was rejected. It rereads the rules and the file on every wake.

A database, and a folder of one file per failure, were rejected. One ledger file is enough.

Pausing the main run on each miss was rejected. The remediation screen is where a person works.

Searching the headword, sending a third word, and issuing a second request in another field were rejected. A wrong or empty page is a failure.

Packing both words into one Fulltext box was rejected. Two words are two rows joined by **and**, in the field the attestation test picked.

Taking the two longest words with no regard for language was rejected. ``Take here the passage given`` is editorial English in the Toller addenda, and it occurs many times. A general floor of three letters was rejected for unmarked words, so ``mid`` is not a search word. A marked word of two characters is kept, because ``ǣc`` and ``āc`` are two characters. One marked word is kept and paired with the longest other word, rather than dropped in favor of two editorial words.

Marking a word just because it is an exact headword was rejected. Of the 95 flags with no marked pair, 47 have a fallback word that is an exact key, and those hits are the neighboring headword or a cognate, as with ``grindan`` and ``cennan``. An ending is required.

These strips were rejected. ``-an`` is the weak adjective ending and the infinitive, and it marks ``grafan``, ``grindan``, and ``hweorfan``. ``-re`` turns ``swegre`` into ``sweg``. ``-e``, ``-a``, ``-u``, and ``-o`` are one letter, and on ``ġearu`` the ``-u`` is part of the stem. A bare ``-de`` or ``-don`` matches ``heafdon`` and ``crowde``. A strong past, a contract verb, and ``dōn``, ``gān``, and ``wesan`` do not keep the infinitive stem. Personal pronouns and ``hwā`` do not strip back to a headword.

Folding ``ð`` into ``þ`` in the query was rejected. The site is treated as matching either character, and the file keeps the character it has.

Building the three-copy probe into the command was rejected. That probe is a spike. After it passes, auto-update stays on.

Caching the search page under a word stem was rejected. The cache holds the entry pages, keyed by their URLs.

Keeping that cache in ``/tmp`` was rejected. A reboot would drop the pages, and the next run would fetch them again.
