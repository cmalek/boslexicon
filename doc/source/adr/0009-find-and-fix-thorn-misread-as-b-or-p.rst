Find and fix thorn misread as b or p
====================================

OCR read some þ in ``data/oe_bt.txt`` as ``b`` or ``p``: ``bæs`` for ``þæs``, ``purh`` for ``þurh``, ``onfindeb`` for ``onfindeþ``. ``b`` and ``p`` are real letters, so no rule can tell an error from a word without evidence, and looking up each entry on bosworthtoller.com is not acceptable use of their service. This ADR decides how the errors are found and how reviewed ones are fixed.

**Status:** proposed

Decision
--------

1. Find them with the file's own word counts
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

``bin/thorn_report.py`` counts the words of attestation text (never italics, bold, or ``[bracketed]`` etymology). A word with a ``b`` or ``p`` is reported when it is seen at most 3 times and swapping one such letter for þ gives a word seen at least 8 times and at least 8 times as often. A two-letter word needs a variant seen 200 times. A word seen more than once in italics is English or Latin and is skipped. The headword field is read the same way. The report is ranked by how much commoner the þ form is, and it changes nothing.

2. A person reviews the report
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The lowest rows are ambiguous (``hæb`` and ``hæþ``, ``pell``), and a common real word such as ``be`` can never be found this way. The reviewed file is the authority: rows that are not errors are deleted from it.

3. Apply the reviewed rows
~~~~~~~~~~~~~~~~~~~~~~~~~~

``boslexicon reconcile fix-thorn --apply-review-file PATH`` applies each row to the line it names, found by the text around the word and not by line number. All rows are matched against the line as it was, so rows close together do not spoil each other, and only plain text is edited, as the report only reads plain text. A headword row also changes the first bold span and, when the key is the folded headword, the key, and the line moves to its sorted place. ``rekey_lines`` moves the ledger rows and the run snapshot, shifting each offset by the length of the longer key. The ledger is written before the data file.

Consequences
------------

- On the real file the report has 270 rows; after review 269 apply to 252 lines, and 85 move because their key changes. Every changed character was checked to be ``b`` or ``p`` becoming þ, in plain text, the first bold span, or the headword field.
- Words that are real in both forms, and errors in italics or etymologies, are not found. They need a different signal (the Wiktionary Old English list, or a comparison with the original source file).
- A row whose word repeats within one 60-character window and sits within 30 characters of the start of the body can be applied to the wrong occurrence of two identical words; both are then the same misspelling.
