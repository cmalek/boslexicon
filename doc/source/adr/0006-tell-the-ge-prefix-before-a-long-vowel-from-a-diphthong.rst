Tell the ge- prefix before a long vowel from a diphthong
========================================================

ADR 0003 section 4 moves the site's diphthong mark to the first vowel: ``eá`` becomes ``ēa``. In running text the site writes a prefixed word without its hyphen, so ``ge`` + ``āhnian`` is printed ``geáhnode``, and the rule turns it into ``gēahnode``, a diphthong the word does not have. The same letters are a true diphthong in ``geár`` (``gēar``, year) and ``geómor``. This ADR decides between the two readings with evidence from the entry and from ``data/oe_bt.txt``.

**Status:** proposed

Decision
--------

1. Two readings
~~~~~~~~~~~~~~~

A whole word that begins ``ge`` (any case) + acuted ``á`` or ``ó``, with no hyphen, has two readings:

- Reading A, the prefix and a long vowel: ``geáhnode`` becomes ``geāhnode``. Only that vowel's acute becomes a macron; there is no diphthong swap.
- Reading B, the diphthong: ``geár`` becomes ``gēar``, as in ADR 0003.

A is chosen only on evidence that the word is ``ge-`` + a known stem. Otherwise B, which is what the parser did before. A hyphenated ``ge-á…`` and every word that does not begin ``ge`` + ``á``/``ó`` are untouched by this rule.

2. The evidence: stems printed ge- + a long vowel
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

A stem is the part after ``ge-`` of a form printed with its hyphen and a marked first vowel: ``ge-āgnian`` in the data file, ``ge-ágnian`` on the site. ``GeStemCollector`` in ``boslexicon.services.ge_prefix_lexicon`` reads them from a list of forms. A form ``-X`` right after a ``ge-`` form whose stem starts with the same letter is the variant ``ge-X`` (``ge-āgnian, -āhnian``).

There are two sources, and the entry's own forms come first:

- The same entry: the headword, each grammar variant's full form and text, the derived forms, and the linked and similar headwords, as the page prints them (``MetadataReader.oe_forms``).
- The data file: ``GePrefixLexicon`` reads the first bold headword list of every line of ``data/oe_bt.txt`` and the text after it, once, on first use, and never writes the file. It also accepts an unmarked ``ge-`` form when its stem is marked in another headword and has at least two consonants: ``ge-axian`` counts because ``āxian`` and ``of-āxian`` are marked, while ``ge-an`` (from ``ge-unnan``) and ``ge-orn`` do not.

On the real file the lexicon holds 52 stems: 40 marked, 7 variants and 5 unmarked.

3. Dialect-tolerant matching
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

``GeStemMatcher`` in ``boslexicon.services.ge_stem_matcher`` matches a word against the stems. The word's remainder after ``ge`` is folded (marks and case dropped, ``ð`` read as ``þ``).

- Exact: the remainder is a stem (``geáhnian``, stem ``āhnian``).
- Skeleton: the stem is split into a root and a class by its ending: a weak class-2 verb (``-ian``, ``-igan``, ``-igean``), another verb (``-an``) or a noun or adjective (the whole stem). The word matches when a prefix of its remainder ends on a consonant and has the root's consonant skeleton, and the rest of the word is a regular ending of that class. For a verb the rest must start with an ending (``-od`` in ``-ode``, ``-ig`` in ``-igende``). For a noun or adjective the rest must be exactly one ending (``e``, ``es``, ``a``, ``um``, ``an``, ``ne``, ``ra``, ``re``, ``u``, ``o``, ``ena``, ``ost``, ``or``) or nothing, so a compound such as ``geāndȳne`` (``gēan`` + ``dȳne``) does not match a noun stem in ``ānd-``. The skeleton drops vowels and non-letters, reads ``x`` as ``ks`` and ``c`` as ``k``, and writes a doubled consonant once, so ``acsian`` and ``axian`` agree and the vowels after the first need not. The first vowel must be the same, except that ``a`` may stand for a stem's ``æ`` when the root has at least two consonants.

A weak class-2 root takes ``ia``, ``ie``, ``ig``, ``od``, ``ad``, ``ed``, ``ud``, ``ung``, ``ast`` or ``aþ``, not a bare ``i``: ``geárríme`` is not ``ge-ārian``. The two-consonant condition keeps ``tōgēanes`` from matching ``ge-ǣnan``.

``OEOrthography`` takes the stems through ``with_ge_stems``, which returns a new converter; an instance without stems behaves as before. ``BTEntryParser`` builds one per page from the entry's stems and the lexicon's, and ``LexiconResources.entry_parser`` takes the data file: ``review`` passes its ``--data-file``, and ``reconcile link-entries`` the default ``data/oe_bt.txt``.

4. What the data showed
~~~~~~~~~~~~~~~~~~~~~~~

The data file prints a long diphthong without a hyphen and with the macron on its second vowel (``geār``), and a prefixed long vowel with the hyphen (``ge-āgnian``). Running text writes prefixed words unhyphenated. Several prefix verbs are hyphenated but unmarked (``ge-axian``, ``ge-ascian``, ``ge-ahsian``, ``ge-acsian``), while the simplex and other prefixed forms are marked (``āscian``, ``of-āxian``, ``be-āhsian``), which is why unmarked stems need the cross-check in section 2.

Across the 506 cached pages, 239 ``ge`` + ``á``/``ó`` words fall in Old English fields. 29 are read A: 8 by exact stem and 21 by skeleton. 210 are read B. The A words are the forms of ``ge-āgnian``/``ge-āhnian``, ``ge-āhsian``, ``ge-axian``/``ge-acsian``, ``ge-ārian`` and ``ge-ascian`` (``geáscodon``, ``geáscade``). The B words include ``geár`` and its forms (``geára`` 60, ``geár`` 32, ``geáre`` 30), ``geó``, ``geáp``, ``geát``, ``Geáta``, ``geómor`` and ``geoguð`` and their forms.

One reading was decided by a dialect spelling and would have been B on exact vowels: ``geágenudu`` (it matches the stem ``agan``; the vowels differ). ``geáscodon`` and ``geáscade`` first matched the noun ``ge-ǣsce`` through ``a`` for ``æ``; with whole endings required of noun stems they match ``ge-ascian`` with the same vowels. ``geáxode`` matches ``ge-acsian`` and ``ge-axian`` alike, since ``x`` reads as ``ks`` and ``c`` as ``k``. The entry's own forms alone give 9 of the 29 A readings; the lexicon gives all 29.

Consequences
------------

The known prefix verbs keep a long vowel after an unmarked ``ge``, and the true diphthongs are unchanged.

Residual ambiguity, accepted:

- A prefixed word whose stem appears nowhere hyphenated and marked, in the entry or the file, stays B. The file is the limit of the evidence.
- A diphthong word that happens to share a skeleton and an ending with a known stem would be read A. None was found in the cache, but the matcher has no list of exceptions.
- The part after a hyphen is matched as a word of its own: ``geánes`` in ``tó-geánes`` and the variant ``-geánes`` (page ``030691``). That is right for this word, a diphthong, and is the reason for the two-consonant condition in section 3.
- The file's cross-references between dialect variants (``scylan: v. sculan``) are not read. Adding the targets of ``v.`` references from a ``ge-`` headword as variant stems would widen the lexicon; it was not needed for any word in the cache.

The lexicon reads ``data/oe_bt.txt`` once per parser. ``review`` edits that file while it runs, and the stems are not refreshed; a save adds or removes a ``ge-`` headword only rarely.

ADR 0003 section 4 now points here for ``ge`` + acuted vowel.

Considered options
------------------

Leaving every ``ge`` + ``á`` word unconverted for a person to review was rejected. The words occur in many entries, 239 times in 506 pages alone, and a review step for each is unworkable across the dictionary.

Reading every such word as the diphthong, as before, was rejected. The known prefix verbs (``gēahnian``, ``gēaxode``, ``gēagnað``) would all be wrong.

Matching stems by exact spelling only was rejected. It leaves the inflected forms, which are most of the A words (21 of 29), and dialect spellings unread.

Using the same-entry evidence alone was rejected. It finds 9 of the 29 A words; most prefixed forms appear in entries whose headword is another word.
