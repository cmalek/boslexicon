Restore the l-stroke abbreviation in attestations
=================================================

OCR read the Old English abbreviation ł (*oððe*, "or") as a one-letter ``l`` in ``data/oe_bt.txt``: ``Gēmde l hǣlde`` stands for ``Gēmde ł hǣlde``. The same shape, a lone ``l``, also stands in citations and sense numbers, where it is almost always the digit ``1`` misread (``Bt. 32, l;`` for ``Bt. 32, 1;``, ``(l) an object`` for ``(1)``). This ADR decides how ``boslexicon reconcile restore-l-stroke`` tells the two apart and fixes the first kind.

**Status:** proposed

Decision
--------

1. What is restored
~~~~~~~~~~~~~~~~~~~

``LStrokeRestorer`` in ``boslexicon.services.l_stroke`` restores an ``l`` only when all of these hold:

- It is a whole one-letter word: no letter, digit, period, hyphen or apostrophe touches it.
- It is in the body field and outside every ``<I>…</I>`` and ``<B>…</B>`` span. The key and the headword field are never read.
- A word of letters stands before it, and a word of letters after it, reading across italic tags (so ``<I>bipennes</I> l <I>secures,</I>`` counts).
- The word before is not a capital roman numeral (``VII l a.`` is a sense number).
- No sub-sense label (``a.``) and no book name (``Pet.``, ``Kings 19``) follows (``l Pet. 3, 4`` is 1 Peter).

Neighbours that carry a digit or a period, such as ``32, l;`` or ``Ors. l, 12``, never qualify, which is what keeps citations out.

2. The ledger
~~~~~~~~~~~~~

ł and ``l`` are each one character, so a restored line is exactly as long and every ledger offset holds. ``rekey_lines`` in ``boslexicon.reconcile.ledger`` moves each row, its origin line, and the ``run.json`` snapshot instances onto the new text. The ledger is written before the data file, so a failed file write leaves rows that a re-run still matches.

3. The command
~~~~~~~~~~~~~~

``restore-l-stroke`` takes ``--data-file``, ``--state-dir``, ``--dry-run`` and ``--changes-file``. It takes the reconcile lock, sends no request, and a second run finds nothing.

Consequences
------------

- On the real file the rule restores 1,483 ł on 1,167 lines. A survey of every bare ``l`` outside italics found 2,980; the 1,497 left alone were almost all digits in citations and numbered senses. Samples of the restored words read as real Old English.
- A genuine ł after a word that ends in punctuation (``word, l word``), or beside a word with a combining mark, is left as ``l``. That is the cost of refusing to touch citations.
- A ``1`` that sits between two words and looks like prose would be restored wrongly. The ``--changes-file`` exists so the result can be spot-checked.
- Rows whose text did not change are not touched.
