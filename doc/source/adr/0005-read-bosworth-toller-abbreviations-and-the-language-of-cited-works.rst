Read Bosworth-Toller's abbreviations and the language of the works they cite
============================================================================

ADR 0003 section 4 converts the plain runs of an example with no language tag to macrons, because the site omits the tag on some Old English quotations. It accepted a cost: a few poem abbreviations such as ``Gú.`` and some Icelandic, Gothic, Old Saxon and Middle English quotations were converted wrongly. This ADR replaces that accepted cost with a rule, and adds the two pieces the rule needs: an index of Bosworth-Toller's list of abbreviations, and a classifier that says what language the cited work is written in.

**Status:** proposed

Decision
--------

1. The abbreviation index
~~~~~~~~~~~~~~~~~~~~~~~~~

``data/bosworth_and_toller_abbreviations.json`` holds the dictionary's list of abbreviations: 633 records, each with a printed ``heading``, a list of ``spellings`` (the forms the heading stands for, such as ``Blickl. Homl.`` and ``Homl. Blick.``) and the description ``text``. The text uses HTML entities (``&AElig;``, ``&yogh;``, ``&uuml;``).

``AbbreviationIndex`` in ``boslexicon.services.abbreviation_index`` loads the file once, unescapes the entities to NFC, and looks abbreviations up on a fold of the heading and every spelling: marks stripped, case dropped, ``ð`` read as ``þ``, ``æ`` read as ``ae``, whitespace removed and a trailing ``.``, ``;`` or ``,`` dropped. ``Ælfc.``, ``AElfc.`` and ``Aelfc.`` are one key, and ``O.H.Ger.`` is ``O. H. Ger.``. One abbreviation can name several records; ``lookup`` returns them all.

An attribution is the longest run of whole tokens that folds to a known abbreviation of at least two letters and is directly followed by a reference: a number, a roman numeral or ``p.``. A bare word that happens to be a heading is not an attribution, and a word printed in lowercase is not a heading printed with a capital (``mín 3`` is not ``Min.``, Minot). ``A. D.`` before a year of three or four digits is anno Domini, not Böddeker's *Altenglische Dichtungen*. Of two overlapping matches (``Lchdm.`` before ``iii.``, and ``Lchdm. iii.`` before ``162``) the longer is kept.

A language label is one of the unambiguous labels ``Icel.``, ``Goth.``, ``O. Sax.``, ``O. H. Ger.``, ``M. H. Ger.``, ``O. L. Ger.``, ``O. Frs.``, ``O. Nrs.`` and ``Lat.``, or a heading whose description is the name of a language other than Old English. It is matched as whole tokens, case-sensitively, with dots and spaces optional, so ``Goth,`` and ``O.H.Ger.`` match.

The file is read only. Its path is the setting ``abbreviations_file``, resolved against the repository root when relative.

2. The language of the cited work, not of the description
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

``SourceLanguageClassifier`` in ``boslexicon.services.source_language`` gives each record one of ``oe``, ``me``, ``on``, ``goth``, ``osax``, ``ohg``, ``other_germanic``, ``lat``, ``other`` and ``not_a_text``, with the evidence that decided it and a confidence of ``high`` or ``low``. It classifies the language of the texts the cited work contains. Every description is written in English or German, so the language of the description says nothing.

The rules are applied in this order, and the first that decides wins:

- An entry in the override file. The evidence is ``override``.
- The record, or another record with the same heading, is a language name (``Icelandic``, ``Old Saxon``): that language.
- A cross-reference (``v. Blickl. Homl.``, ``The same``, ``See …``) inherits the target's verdict, with ``resolved_via`` naming the target. A cycle gives ``other`` at low confidence.
- Keyword rules in ``boslexicon.services.source_language_rules``, in tiers: authors, reference works (dictionaries, grammars, journals, catalogues, which are ``not_a_text``), named texts of a specific language (``Heliand``, ``Otfrid``, ``Edda``, ``Ulfilas``), Old English evidence (``Anglo-Saxon``, ``Codex Exoniensis``, ``Vercelli``, ``Alfred``, glosses, charters, laws, ``Leechdoms``, named poems, and Old English texts printed by the E.E.T.S. such as Morris's *Legends of the Holy Rood*), Middle English evidence (``Middle English``, ``E.E.T.S.`` without Old English evidence, a list of Middle English titles), and weak evidence at low confidence. A reference-work rule looks only at the title, the first clause of the description. Strong evidence for two languages lowers the confidence.
- Fallbacks at low confidence: a record with the same heading, a heading family, then the abbreviations the description mentions.

``oe`` is given only on positive evidence. A record with none is ``other`` at low confidence.

The override file is the setting ``abbreviation_languages_file``, by default ``data/abbreviation_languages.json``, which starts as ``{}``. It maps a heading, exactly as the record prints it, to a language value, and covers every record with that heading. A missing file is an empty override. A file that is not JSON or not an object, or a value that is not a language, stops the program with an error naming the file (``LexiconDataError``; the command line shows it without a traceback), as does a missing or malformed abbreviations file. An override whose heading is in no record is a warning: ``abbreviations expand`` prints it on stderr, and ``review`` and ``reconcile link-entries`` log it.

The file holds two overrides: ``Chron. Abing.`` (the *Chronicon Monasterii de Abingdon*, which prints Old English charters, read ``lat`` by the rules) and ``Octo Vit. cap[it].`` (an Old English homily in Junius 24, read ``me`` from a mention), both ``oe``.

On the real file the classifier gives ``oe`` 411, ``me`` 104, ``not_a_text`` 66, ``other`` 32, ``osax`` 4, ``on`` 4, ``other_germanic`` 4, ``ohg`` 4, ``lat`` 2 and ``goth`` 2. 114 records are low confidence or ``other``. Three readings deserve a check by a person: ``A. D.`` (Böddeker's *Altenglische Dichtungen* of MS. Harley 2253) is ``me``, because the Harley lyrics are Middle English and nineteenth-century "altenglisch" means early Middle English; ``Trist.`` is ``on`` though the work mixes Old Norse and Middle English; ``Ps.`` (*An Early English Psalter*) is ``me``.

3. ``boslexicon abbreviations expand``
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

``boslexicon abbreviations expand ABBR`` prints, as JSON, the number of matches and, for each record the abbreviation names, its heading, spellings, unescaped text, the language of the cited work, the evidence, ``resolved_via`` and the confidence. It exits with status 1 and a message on stderr when nothing matches. ``--abbreviations-file`` and ``--languages-file`` override the two settings. The command is how a person checks a verdict before adding an override.

4. The rule for untagged examples
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

``UntaggedExampleRule`` in ``boslexicon.services.untagged_examples`` decides each example with no language tag. Examples tagged ``oen`` or another language are not affected.

- A language label outside square brackets: the plain runs keep the page's spelling.
- Language labels only inside square brackets (``[Cf. O. H. Ger. …]``): the text outside the brackets converts and the bracketed text keeps its spelling.
- Otherwise the attribution at the end of the text decides: the last attribution, when nothing but further references (numbers, roman numerals, ``p.``, ``l.``, ``and``) and punctuation follows it. An attribution inside the text (``Hé cwæð Orm. 2718 and eft gód is hé.``) does not count. The plain runs keep the page's spelling when every record its abbreviation names is in a language other than Old English. One Old English reading of a shared spelling is enough to convert: ``Jul.`` names both the Exeter Book *Juliana* and the Middle English *Liflade of St. Juliana*. A reference work (``not_a_text``) and any verdict at low confidence say nothing about the quotation and count as no attribution.
- No attribution: convert, as before.

When an example converts, the abbreviations of its attributions keep their spelling: ``Gú. 275`` stays ``Gú.``, while the Old English before it converts.

``BTEntryParser`` and ``SenseReader`` take the index and the classifier as optional constructor arguments. Without them the parser converts every untagged example, as ADR 0003 did, so tests and callers that build a bare parser are unchanged. ``LexiconResources`` in ``boslexicon.services.lexicon_resources`` builds the index, the classifier and a parser with both from the settings, and ``review`` and ``reconcile link-entries`` use it.

Consequences
------------

On the 506 cached pages, 382 plain runs of untagged examples on 125 pages were compared with and without the rule (read-only). Five runs change: ``029006`` (``Cf. Icel. Þú hefir …``) and ``047998`` (``Goth, ga-fáhan: O. Sax. O.H.Ger. gi-fáhan``) keep their acutes, and in ``035171``, ``053864`` and ``035322`` the attributions ``Gú.``, ``Gú`` and ``Rún.`` keep their spelling.

Accepted costs:

- An unattributed Middle English quotation still converts. The Ormulum quotations on ``023056`` and ``053513`` carry no attribution in their run and are converted.
- A verdict is only as good as the description. A wrong verdict on a work used in untagged examples changes those examples; the override file corrects it without code.
- The rule reads the example's own text. An example whose source is given only in its reference list has no attribution and converts.

Two settings were added: ``abbreviations_file`` and ``abbreviation_languages_file``.

ADR 0003 section 4 now points here for untagged examples.

Considered options
------------------

Classifying a work by the language of its description was rejected. Every description is in English or German, so every work would be one of two languages.

Matching headings anywhere in the text, without a following reference, was rejected. Many headings are ordinary words or letters (``B.``, ``Met.``, ``Th.``), and an example's text would match them constantly.

A language field added to the JSON by hand was rejected as the first step. It means 633 judgments before anything works, and the file is upstream data. The override file keeps the hand judgments to the records where the rules are wrong.

Treating an attribution to a work of unknown language, or a low-confidence verdict, as non-Old English was rejected after the real-data check and review. ``Shrn.`` (Cockayne's *The Shrine*, which prints Old English texts) has no evidence either way, and ``Octo Vit. cap.`` is Middle English only through a mention; the untagged examples citing them are Old English.

Leaving every untagged example unconverted was rejected. Most of them are Old English, and the review screen would show acutes beside the file's macrons.
