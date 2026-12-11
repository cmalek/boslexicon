Bosworth-Toller readings lock one printed shape at a time
=========================================================

The conversion of Bosworth-Toller into structured dictionary records is still in investigation. This ADR is the reference copy of the readings accepted through 18 October 2026, ending at the Hatton manuscript parenthesis on ``ā-dīl(i)gian``. It is the document to consult without reopening the questioning session.

The working copy remains the glossary at ``/Users/cmalek/src/personal/boslexicon/CONTEXT.md``. A later yes is written there first. This ADR does not change until it is revised. The source the readings were taken from is ``boslexicon/data/oe_bt.txt`` (about 58,000 lines). Counts below were measured in that file on 18 October 2026.

**Status:** accepted for the readings in Decisions 1–10. Decision 11 is the open list and is not a reading.

How a reading gets locked
-------------------------

One question is one printed shape, asked on one concrete line, with a recommended reading. A yes locks that shape. A later entry that prints the same shape uses the ruling and is not asked again. Headwords in the glossary are the test cases: 59 canonical terms, 254 readings that begin with "On" and a headword, 209 distinct headwords.

The first sentence of a glossary bullet is the term. Each later sentence that names a printed label or a headword is a locked reading. A widened reading applies to that shape on other headwords. A reading that still names one headword stays on that shape. Long bullets stay unsplit. An ordinary ending ``v.`` that names Old English words is a see-also and is not reopened. A new question is only for an odd construction, or for a printed shape that has no reading yet.

When investigation ends
-----------------------

Questioning stops when all three are true:

1. A pass over ``oe_bt.txt`` finds no printed construction the glossary does not already read.
2. Every note marked Provisional is either confirmed or explicitly left for the first extraction.
3. The investigation is declared finished.

That declaration also unparks the 83 ``ILLEGIBLE`` flags. Until then the work is the glossary and this ADR. There is no parser, no JSONL, no SQLite load, and no browse UI for these readings.

The known remainder is one apparatus family plus a closing scan. ``v.l.`` (739) and ``v. ll.`` (248) have no reading. ``the MS. has`` (26) and ``another MS`` (5) have no reading. ``Cott. MS`` / ``Cott. MSS.`` (326) is the Hatton parenthesis with Cotton named. One clear abbreviation-curl note remains (``fost`` with a curl over the ``o``). If the closing scan finds another family the size of ``Take here`` or the Northern Gospels, the investigation grows by that family. It does not grow by the length of the dictionary.

After the investigation, planning is a written pass over these readings: how a line is walked, which term each shape fills, and which glossary headwords are the tests. Implementation is the parser and the records that satisfy those tests.

Decision
--------

.. _1-the-record-model:

1. The record model
~~~~~~~~~~~~~~~~~~~

These terms are the records. Names to avoid are in the glossary and are not repeated here.

- A **dictionary source block** is one contiguous Bosworth-Toller headword in source order, including its main text and any uniquely targetable editorial follow-ons. Merging those follow-ons produces one dictionary entry.
- A **dictionary entry** is that headword after its editorial entries have been applied. It carries its senses, attestations, citations, variants, etymology, and the raw Bosworth line. It does not carry the Toller line or a merged raw text. When a Substitute reprints the headword, that spelling becomes the entry's headword and the Bosworth spelling stays on the entry. A headword only Toller prints has no Bosworth line. Editorial entries are applied in source order. A line targets an entry when its headword matches the entry's headword or any spelling kept on it. A line that arrives through ``Add to`` is part of the named entry's sequence, in its file position. Two homographs and no printed part of speech leave the line unapplied, and that line needs review. Latin printed on an attestation stays as printed.
- An **editorial entry** is one Toller line kept apart from the dictionary entry it changes, so the edit can be used without the merged entry. It keeps that Toller line as its own raw text.
- An **edit record** is the editorial entry: the operation, the target headword, the target sense when printed, and whether the edit was applied.
- An **editorial operation** is Add, Dele, Substitute, or Dele-and-add.
- A **dictionary homograph entry** is a distinct Bosworth-Toller entry that shares a spelling.
- A **sense label** is the printed marker of one sense (``I.``, ``II a.``, ``(1)``, ``IVa.``). Browse shows this label. ``II a.`` is a child of ``II``. An ``Add`` that prints a label joins the sense it names.
- A **sense path** is the numeric parent/child order (``1``, ``2``, ``2.1``), kept beside the sense label.
- A **sense gloss** is the English and the Latin printed for one sense before its attestations. The two languages stay separate. Attestations begin at ``:--``.
- A **sense modifier** is a usage qualifier on one sense, such as ``intransitive``, ``intrans.``, ``transitive``, ``weak``, ``indeclinable``, or ``interrogative``. On a verb, a printed ``intrans.`` overrides the default transitive reading.
- A **sense part of speech** is the part of speech printed on one sense. It overrides the headword's part of speech for that sense only.
- A **required object case** is the case or cases one sense allows for its object or governs as a preposition: ``nom.``, ``dat.``, ``gen.``, ``acc.``, or ``inst.``. A parenthesis on the sense lists the cases that sense allows. A verb with no intransitive mark stores an accusative object.
- A **usage note** is free text on one sense for a longer construction.
- A **passage** is one attestation inside a sense. Toller counts them (``first passage``, ``second passage``, ``last passage``) and sometimes names one by its citation.
- An **attestation** is the quoted passage on one sense, with the English gloss and Latin gloss printed for it.
- A **quotation** is one cited spelling of that passage. A phrase-level ``=`` that restates the passage and carries its own citation is another quotation. A roman numeral in the Old English stays as printed. The English gloss may give its value.
- An **attestation note** is a conjecture, emendation, gloss equation, paradigm remark, or cognate printed on a quotation.
- A **spelling note** is a parenthesis ``(= form, citation)`` or ``(= form?)`` that corrects the word it follows, in that word's language. The citation is where the corrected form is shown. When no citation is printed, none is stored. The corrected form is not an Old English spelling of the headword and not a cross-gloss. Example: ``Dwolma cahus ( = chaos, Lk. 16, 26)`` corrects Latin ``cahus`` to ``chaos``.
- A **cross-gloss** would be a different Old English word for the same Latin lemma. No quotation of that shape has been separated from a spelling note yet. Provisional.
- A **citation** is the ordered list of pieces split on ``;`` after a quotation. A piece that repeats no abbreviation is a further locus of the preceding work.
- A **bibliographic work** is one abbreviated source, with the full title a reader sees on asking. Repeated headings for the same work are one work.
- A **citation reference** is one printed abbreviation, the locus printed with it, and the bibliographic work that abbreviation names.
- **Sense source**, **attestation source**, **gloss source**, and **grammar source** are pointers to the dictionary entry or editorial entry that supplied that part. They are not copies of the raw line.
- **Source fragment raw** is the exact raw substring for one parsed sense before normalization. **Prefix fragment raw** is the raw leading fragment for one sense before the core gloss.
- **Needs review** is the mark on one span whose guess would delete, move, or drop text. A counted passage takes the mark. So does grammar a Substitute leaves unprinted when Bosworth printed it.
- An **unresolved attestation mark** is a span inside a quotation that needs review. It stays raw on that quotation. Only a clear phrase-level respelling with its own citation is promoted out of it.

.. _2-authority-and-the-two-text-files:

2. Authority and the two text files
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

bosworthtoller.com is the authority for what the printed text says, including the page image. oldenglishdictionary.net is a hint when the site's parse is confused and the line can be read two ways. When the two disagree, the site wins. A runic inscription on oldenglishdictionary.net is not Bosworth-Toller and is not imported.

``data/oe_bosworthtoller.txt`` is a second OCR of the dictionary and the supplement. The site stays the authority when the sentence is on the site. The second OCR is the cross-check when our line is flagged or broken and the site is silent. If the second OCR prints a clear word there, that word is the reading. If the two copies are broken in different ways, the line needs review. A broken length-mark or an ``ILLEGIBLE`` flag in the second OCR does not replace a reading our file already has.

On ``mǣl`` sense II, the page image prints ``ōþiēwde``, and that spelling is now in ``boslexicon/data/oe_bt.txt``. The second OCR's ``ðþ`` artifact does not replace it.

The user's 1882 PDF is the main dictionary. It says a supplement will be published later. Toller's supplement lines stay separate records and do not replace the 1882 entry. On ``ge-brogne``, the 1882 entry stays neuter ``A bush``. The supplement line ``The gender is uncertain`` stores no gender and does not replace that neuter. The tail ``: ge-brosn-gebrosnendlic`` is not on the 1882 page and not on the site entry, so it is not stored.

``UNCERTAIN`` (about 860 hits) is a file flag, not an Old English word, and is not stored. It is distinct from the parked ``ILLEGIBLE`` flags.

The **file key** is not part of Bosworth-Toller. The creator of ``oe_bt.txt`` added both keys. The string before the first ``@`` is the word with no macrons and no punctuation. The string after the last ``@`` is the other key. Neither key is a spelling of the entry.

.. _3-spelling-script-and-match:

3. Spelling, script, and match
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

A **headword variant** is another spelling of the headword, printed before the part of speech, in order. The comma keeps that order. The entry's headword is the first spelling. The semicolon starts the part of speech. A form in brackets in that list is the next spelling, so ``beōn [biōn]`` stores ``biōn`` after ``beōn``. Those brackets are not an etymology bracket. A terminal ``v.`` is a see-also, not a spelling of this entry.

An **optional letter** is a letter in parentheses inside any form. Both spellings are stored, with the letter present first and then absent.

**Bosworth's doubt** is a ``?`` or ``(?)`` Bosworth printed. It stays, and it is not a needs-review mark. A ``(?)`` after a headword is doubt on that headword, and the headword is still stored.

**Diphthong macron.** Bosworth and Toller put the macron on the second vowel of a long diphthong. ``data/oe_bt.txt`` keeps that spelling. The parsed bosworthtoller.com entry model puts the macron on the first vowel (ADR 0003 section 4); folded comparisons make the two agree.

**Insignificant macron.** A macron on an affix that does not distinguish a different word. The affixes named so far are ``a-``/``ā-``, ``an-``/``ān-``, ``for-``/``fōr-``, ``fore-``/``fōre-``, and ``-lic``/``-līc``. Provisional: each affix still needs research, and there are probably more.

**Spelling match**, each provisional pending the first extraction. The stored spelling stays as printed. The match is not a needs-review mark.

- ``þ`` and ``ð`` count as the same letter. ``þæt`` finds ``ðæt``.
- ``ae`` counts as ``æ`` when ``ae`` is that vowel. A hyphen between ``a`` and ``e`` keeps them two letters.
- ``oe`` counts as ``œ`` when ``oe`` is that vowel. A hyphen between ``o`` and ``e`` keeps them two letters. ``œ`` does not count as ``æ``.
- A capital letter does not block a match.
- Leaving a hyphen out does not block a match. A space still separates words.

**Script repair.** The words ``HEBREW`` and ``GREEK`` are file markers where the original character could not be stored. The structured parse purges them wherever they appear. A rune stays a rune.

**Broken acute.** ``acute;`` is left where the HTML entity ``&acute;`` was broken. Bosworth-Toller marked a long vowel with an acute, and the stored spelling uses a macron on that vowel. ``bliacute;ðemōd`` is stored ``blīðemōd``. A hyphen before ``acute;`` belongs to the broken entity and drops. ``aelig`` is the broken entity for ``æ``. Particular ``thorn-bar``, ``THORN``, ``SUNCERTAIN``, ``pound``, and ``ad-bar`` repairs are headword readings in the glossary under this term. Provisional as a family until the first extraction confirms the repairs.

.. _4-grammar-on-the-headword:

4. Grammar on the headword
~~~~~~~~~~~~~~~~~~~~~~~~~~

**Gender** is the noun's ``m.``, ``f.``, or ``n.``, printed on the headword and kept on the dictionary entry. A Substitute follows the substitute paradigm. On ``mǣl``, ``n. m.`` stores neuter and masculine. Both genders stay.

**Noun class** is the ending printed before the gender, such as ``es``, ``e``, or ``an``. ``an`` is weak. Any other ending is strong. ``indecl`` is indeclinable, neither weak nor strong. The semicolon separates that class ending from the gender. A case list is one with a label, such as ``gen. ena``. One entry may carry more than one class, in printed order. A colon starts the next class on the same entry. On ``stole``, the colon starts a second declension: the first is weak feminine ``stole``, and ``(in Northern specimens)`` says neuter ``stol``, genitive ``stoles``, is the northern one.

**Noun inflection** is a printed case ending on a noun headword. Each case label holds an ordered list of forms. A semicolon starts the next case. The glossary holds the paradigm readings for ``ferþ``, ``-as``, ``letanīa``, ``niht``, ``dæg``, ``fōt``, ``cild``, ``fær``, and the other headwords named on that bullet. A headword that is itself an inflected form stays that form and points at the lemma the line names. It is not rewritten as the lemma.

**Verb inflection** is a labeled form printed on a verb headword: a present person, ``p.`` for the preterite, or ``pp.`` for the past participle. A leading hyphen continues the first element of the headword. The glossary holds the paradigm readings on that bullet, including the northern and mixed strong/weak paradigms named below.

**Substitute paradigm** is the grammar a Substitute reprints: inflections, gender, degree, or verb type. A shorter paradigm replaces the Bosworth one, and a label it omits stays empty.

**Degree** is positive, comparative, or superlative of an adjective. Positive is the headword and its variants, and it remains when ``comp.`` or ``sup.`` is also printed. ``cpve.`` means comparative. For adjectives the degree reading is provisional.

**Adjective ending** is a case ending on an adjective. On the positive, ``-ra`` is the genitive plural for masculine, feminine, and strong neuter, and ``-re`` is the strong feminine singular dative and genitive. The glossary states the rest of that grid.

**Verb grammar marker.** ``v. a.`` is verb active, a transitive verb. ``v. n.`` is verb neuter, an intransitive verb. A verb with no intransitive mark is transitive and stores an accusative object. A printed ``trans.`` or ``intrans.`` on a sense overrides that default for that sense. ``wk.`` has three uses in the glossary: a weak noun class, a weak verb, and a tentative dental past. On ``ā-breōtan`` the tentative dental past stays tentative.

**Etymology** is a bracket of cognates, such as ``[O. Sax. O. Frs. ā: Goth. us-.]``.

A **cognate** is one shared form and the language labels printed with it. ``O. Sax. O. Frs. ā`` is one cognate. ``Goth. us-`` is another. A colon starts the next cognate. A semicolon stays inside the current one. Two labels before one form stay one cognate. An italic English gloss after the form belongs to that cognate. A gender printed after a cognate form belongs to that cognate. On ``ealdor-ner``, ``(poet.)`` after ``fire`` says the Icelandic cognate ``aldr-nari`` is a poetic word. ``fire`` is its gloss. That ``(poet.)`` is not a part of speech of the headword and not a see-also. ``Plat.`` means an unnamed Middle English manuscript.

A **language label** is the language name on a cognate, such as ``Goth.`` or ``O. Sax.``. It is the italic abbreviation in the etymology bracket. The spelling after it stays as printed.

An **etymology note** is a prose bracket. A bracket that is neither cognates, nor prose, nor a compound note needs review.

A **compound note** is a bracket after the principal parts naming the elements of the headword, such as ``[a, bycgan to buy, procure]`` on ``ā-bycgan``. Provisional: confirm against the first extraction.

A **derivative** is a fully qualified spelling linked from a ``DER.`` list. A leading hyphen continues the first element. A trailing hyphen continues the second element. A colon starts a new group. A gloss printed on a derivative stays on it. The bare affix is not stored, and no part of speech is guessed. The spelling is kept even when no dictionary entry has it.

.. _5-senses-glosses-and-object-case:

5. Senses, glosses, and object case
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The English gloss and the Latin gloss of one sense stay separate. On ``fōt`` sense I, ``pēs`` is the Latin gloss. On ``fær`` sense I, ``ĭter`` and ``expĕdītio bellĭca`` are two Latin glosses, in that order.

A pilcrow starts a further sense. The new sense does not replace the sense already printed. Quotations after ``:--`` stay on the sense they follow.

``Later the word means`` is a new sense. On ``stunian`` it is ``to confound, astonish, stupefy``, and it does not replace ``to crash, make a loud sound``. ``stowned``, ``Stonyn``, and ``Stonyd`` stay later spellings. ``Elsewhere the word means`` is the same kind of new sense: other texts. On ``tæflan`` it is ``to talk, argue``, and it does not replace ``To gamble, game``. ``But later the word means`` on ``thicgan`` is that same shape.

On ``lah-slit``, the component-parts gloss ``a breach or violation of the law`` and the legal application (the fine for that breach, only of the Danes) stay one sense. ``wīte`` is the English term for that fine, not a spelling of ``lah-slit``.

``fig.`` marks a sense or subsense as figurative. On ``gōma``, ``(2 a) fig.`` marks that subsense. ``lit. or fig.`` and ``lit. and fig.`` keep both. A bare ``fig.`` with no paired ``lit.`` stays the tentative figurative mark the glossary records. ``i. e.`` restates. ``sc.`` marks an understood word.

**Gender uncertain** stores no gender.

- On ``eār-lipprica``, the word is used with masculine, feminine, and neuter pronouns. The gloss stays ``The flap of the ear``.
- On ``þeōr``, ``es(?)`` and ``e(?)`` stay doubted endings. The guess that ``þære`` would make it feminine is not stored.
- On ``sūsl`` sense (3), the neuter of sense (1) is not copied onto it. ``(dat. or acc.)`` on ``sūsle`` stores neither case.
- On ``ge-brogne``, see Decision 2. The supplement line stores no gender.

**Object case** is stored only from the case the sense prints, except the default accusative on an unmarked transitive verb. The glossary's ``required object case`` bullet is the headword-by-headword grid (``āscian``, ``ge-līcian``, ``ofer``, ``beorgan``, ``hyngrian``, ``for-beodan``, ``costian``, ``æt-sacan``, ``full``, ``æt``, and the others named there). A label that does not name a case does not invent one. ``with clause`` stores a clause, not a case.

.. _6-see-also-and-the-odd-v:

6. See-also and the odd ``v.``
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Every terminal ``v.`` is a see-also. It does not have to be a different word, and it does not need review. ``ā-būtan. v. þǣr-ā``, ``ō ever. v. ā``, and ``angel-cyning. v. Engle`` are see-alsos. The see-also stores that spelling only, with no guessed part of speech.

``l. costnung`` on ``æfstnung`` is a see-also. ``costnung`` is a different word, not a spelling of ``æfstnung``. ``l.`` before a spelling elsewhere is a reading of the form it follows: ``l. ā-tiēfran`` says the headword is read ``ā-tiēfran``. Which ``l.`` is which depends on the construction. The glossary sentences name the line.

A hyphen after a prefix, with the stem printed once at the end of the group, joins that prefix to the stem. On ``sprecan``, ``v. ā-, be-, for-, forþ-, ge-, mis-, ofer-sprecan`` is those seven see-alsos. A semicolon starts a new stem. These are see-alsos, not senses.

A comma can separate two see-alsos of different shapes. ``v. gysternlīc dæg, gyrstan-dæg`` is the phrase ``gysternlīc dæg`` and the compound ``gyrstan-dæg``. The space stays inside the phrase. ``gysternlīc`` and ``dæg`` each get a spelling pointer. The phrase also points at the headword ``gysternlīc-dæg`` when that hyphenated headword exists. The phrase is not rewritten to that headword. More than one match leaves that pointer off and needs review.

Odd ``v.`` constructions already locked:

- ``v. next word`` and ``v. preceding word`` point at the neighboring entry in the file. The words ``next word`` and ``preceding word`` are not Old English.
- ``v. next two words`` points at the next two entries.
- ``v. following words`` points at the following entries built on that word. The run stops when the headword is no longer one of them. A supplement line that says ``Add:`` belongs to the entry it follows and is not another word.
- ``v. Seebohm, Vill. Comm. s. v. acre, and Sax. Engl. i. 96`` is a note naming modern books. ``s. v. acre`` says the passage is under the word ``acre``.
- ``v. ātor, etc.`` is a see-also to ``ātor``. ``etc.`` means the list goes on. No further see-also is invented. The same ``etc.`` inside a gloss, as on ``hȳð``, means the list goes on. No further noun is invented.
- ``(v. II.)`` inside a quotation points at that sense of the same entry. The quotation stays where it is printed. ``(v. IV below)`` and ``(v. II above)`` are that shape.
- ``(v. Mt. 5, 13)`` after a Latin word is a scripture citation, not a see-also to an Old English word.
- ``For exs. v. Dict.`` points at the Bosworth dictionary entry for this headword. ``Dict.`` is not an Old English word.
- On ``blǣd``, ``(v. Bd. S. 569, 8)`` is the citation for the feminine the supplement adds. Both genders stay. Provisional: confirm the phrase against the first extraction.

``q.v.`` stays a note on the word it follows. It is not a second see-also list. ``cf.`` starts a compare-note. The word after ``cf.`` is not a see-also and not a spelling of the headword.

``v. next three words`` (one hit) has no reading yet.

.. _7-citation-apparatus:

7. Citation apparatus
~~~~~~~~~~~~~~~~~~~~~

``pp.`` is pages. ``873 ff.`` and ``sqq.`` mean that page and the following pages. ``infra`` means later in the entry. ``supra`` means earlier in the entry. ``ib.`` repeats the work just cited. ``vol.`` is a volume. ``W. S.`` is West-Saxon. ``Kent. Gl.`` is a work, not the dialect. ``Thorpe's North. Myth.`` is a book.

``and cf.`` starts a compare-note, as on ``mǣl``, where the cognates follow that note and are not see-alsos.

.. _8-dialect-and-text-group-labels:

8. Dialect and text-group labels
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The entry itself is not "Northern." The label hangs on the piece the line marks: a noun class, a spelling, a sense, a printed form, or a quotation. ``Northern specimens`` is the text-group name for the Lindisfarne Gospels, the Rushworth Gospels, and the Durham Ritual. ``North.`` and ``North`` are Northumbrian. The conversion stores the printed label. A later classification (Northumbrian against Mercian) is not a substitute for that label. Bosworth-Toller follow Skeat and do not split Rushworth into Farman's Mercian Matthew and Owun's Northumbrian share. The Vespasian Psalter and a Mercian charter stay outside "Northern Gospels," as on ``dōn``.

Locked on these lines:

- ``hē``: the bracket adds dialect forms of the nominative singular. Northumbrian ``hiā``, ``hiū``, ``hiuu``; then Kentish ``hī``, ``hiā``. Those forms stay in the bracket. They are not copied onto the masculine and feminine lists outside it.
- ``deādian``: ``(in Northern specimens)`` says the printed preterite ``ode`` is the northern form. The gloss stays ``To die``.
- ``anda``: the pilcrow starts a further sense in northern texts, glossed ``fear``. It does not replace ``Malice, envy, hatred, anger, zeal, annoyance, vexation``.
- ``dærst`` sense II: ``in the Northern specimens leaven, barm`` is the northern sense. Sense I stays ``mostly in pl. dregs, lees``.
- ``eār-lipprica``: ``(used only in the Northern specimens)`` says the gloss ``The flap of the ear`` is found only in northern texts. It is not a second sense.
- ``efne-``: the prefix is the northern form of Latin ``con-``. ``con-`` is not Old English. ``v. efen-`` stays a see-also.
- ``ende-byrdnes``: ``(-bred-, in Northern specimens)`` is another form of ``-byrd-``, giving ``ende-brednes``. The headword is not marked northern.
- ``fore-weard``: the pilcrow says northern texts use the prefix ``for-``. ``forwueard``, ``Foruard``, and ``Forueard`` stay quotation spellings. The headword stays ``fore-weard``.
- ``sōþ``: occurs in Northern specimens, apparently corresponding to Latin ``pro`` in compounds. ``apparently`` stays Bosworth's doubt. ``pro`` is not Old English. No English gloss is printed, so none is added.
- ``fore`` (the adverb line): ``fore`` plus the Old English verb renders Latin ``prae-`` or ``pro-``. ``Such forms for the most part are not cited`` adds no further headword. Latin ``ob`` is rendered the same way. ``prae``, ``pro``, and ``ob`` are not Old English.
- ``twigu``: northern forms ``tuigge`` and plural ``tuiggo``. ``may also`` stays Bosworth's doubt. Weak feminine ``twigu`` stays.
- ``tīn`` sense I: the adjective is uninflected when it stands with a noun, except in northern texts. Inflected northern readings stay quotation spellings.
- ``hīwisc``: the bracket is a note on sense I. The northern form is uninflected. The note rejects reading it as an adjective of ``fæder``. It stays a noun.
- ``wæccan``: outside northern texts the verb is found only as a present participle. ``seems`` stays the doubt. ``wacian (q.v.)`` is the verb used elsewhere. ``wæccende`` is not copied out of quotations. Preterite ``wæhte`` stays as printed.
- ``ge-brūcan``: the bracket adds preterites of the northern gospel glosses. A leading hyphen continues ``ge-``.
- ``ā-weorþan``: in the northern gospel glosses this verb is the same as ``ge-weorþan``. ``ge-weorþan`` is not stored as a spelling of ``ā-weorþan``.
- ``ge-fēon``: ``[The Northern Gospels have weak forms]`` says weak forms occur and prints none, so none is added. The same shape on ``ge-sceādan`` is the same reading.
- ``ge-lācnian``: ``-lēcnian (in Northern Gospels)`` adds the spelling ``ge-lēcnian``. The headword is not marked as belonging only to those glosses.
- ``slǣpan``: the northern gospel glosses also show forms of ``slēpian``. ``slēpian`` is that other verb, not a spelling and not a see-also.
- ``dōn``: forms from the Northern Gospels and the Vespasian Psalter share one list, because the line does not say which form is from which source. ``In a Mercian charter a subjunctive dē occurs`` adds Mercian subjunctive ``dē`` off that list. ``deodan, p. pl. indic., dede faceret, Kent. Gl. 257, are Kentish forms``: ``deodan`` is the preterite plural indicative, ``dede`` is the other form, and ``faceret`` is its Latin gloss. Neither joins the shared list or the Mercian subjunctive.
- ``tō-sceādan``: weak forms occur in the northern gospel glosses and none is printed, so none is added from those glosses. ``-sceādde`` is the weak preterite ``tō-sceādde`` and belongs to Bede.
- ``hwilc-hwega``: in the northern gospel glosses the whole form is declined; elsewhere only ``hwilc`` is declined. No declined endings are built.
- ``efter-sōna``: frequent in the northern gospel glosses. ``L.`` is Lindisfarne (``er`` generally the abbreviation symbol). ``R.`` is Rushworth (``er`` written in full). No spelling is built from the symbol. ``v. eft-sōna`` stays a see-also.
- ``pæþ``: in the northern gospel glosses ``pæþ`` and ``dene`` are two glosses of the same Latin. ``dene`` is not a spelling of ``pæþ``.
- ``sceatt``: two glosses of Latin ``dragmas decem``. The West-Saxon ``tȳn scyllingas`` is not a spelling of ``sceatt``.
- ``stregdan``: one entry holds a strong verb and a weak verb. ``(strong)`` and ``(weak)`` assign the printed forms. ``(v. strēdun, Mk. 11, 8: but the form may be weak = strægdon)`` points at ``strēdun`` in Mark 11:8. That ``v.`` is not a see-also to another headword. Neither form is added to the paradigm. ``the frequent loss of g`` says ``g`` often drops. ``forms of the strong verb are found (?) belonging to two classes`` stays doubt; no second strong class is built. ``cf. bregdan`` is a compare-note.
- ``yfelsian`` and ``yfelsung``: forms after ``:--`` are the northern renderings and stay quotations. They are not copied onto the paradigm. Rushworth readings stay inside the quotations. On ``yfelsung``, the Northern Gospels and the Durham Ritual share the quotations that gloss Latin ``blasphemia``.
- ``þe``: ``þe = se, in Northern Gospels`` says the word is the same as ``se`` in those glosses. ``se`` is not a spelling of ``þe``.
- ``sprǣc`` sense XII: in the northern gospel glosses ``sprēc`` renders a Latin word for a place of speaking. ``(sprēc, Lind.)`` stays a quotation spelling.
- ``and-speornan``: weak forms occur in the northern gospel glosses and none is printed, so none is added.
- ``þyrstan``: ``see also extracts from Northern Gospels in I`` points at quotations already printed in sense I. They stay in sense I. It is not a see-also to another headword.

The ``lytlum`` essay, clause by clause, with ``v. lytel`` remaining a see-also:

- ``beōn``, ``dōn``, and ``gān`` sometimes keep the old first-person singular present ending in the northern gospel glosses. ``eom`` is the form that keeps it. No form of those three is added.
- The plural ``m`` of Gothic and Old High German is not found in Old English. No plural ending is built.
- Later, dative ``n`` replaces ``m``. ``ðan`` is the later form of ``ðam``. The note does not replace every dative ``-um`` with ``-un``.
- The rune named ``man`` stays ``ᛗ``. The rune named ``dæg`` stays ``ᛞ``. The note says they are sometimes confused. Neither is rewritten as the other.
- After runes were replaced by Latin letters, the symbol sometimes stands for the word that is its name. The rune stays in the gloss.
- The rune accompanying the Runic poem is ``ᛗ``. ``Kmbl. plate 16, fig. 11`` is the plate. The table after ``:--`` is the verse. Each Old English half-line stays the quotation; the English beside it is that half-line's gloss. Citation ``Kmbl. 343, 11-18``.

.. _9-joining-bringing-in-and-the-misread-add:

9. Joining, bringing in, and the misread add
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

``Take these together`` is one join wherever it is printed. Extra words are kept only when printed. On ``dærst``, ``Take these together under`` joins ``dærst`` and ``dærstan`` under the printed declension. ``dærstan`` is its own headword. The join names that headword. The line prints no ``v.``, so no see-also is stored. On ``for-grīpan`` the phrase joins ``for-grīpan`` and ``fōr-grīpan``, and ``(l. for-)`` reads the second spelling as ``for-grīpan``. On ``hǣþ`` it joins the heath and the plant, and the printed substitute replaces ``e; f.`` with ``es``, neuter and masculine. On ``fore-spræc``, ``under fore-sprǣc`` names the spelling they are filed under. On ``god``, masculine and neuter stay the two that are joined. On ``lǣþ``, the land and the lathe stay the two that are joined. No substitute is made where none is printed.

``Take here`` brings the named headword, spellings, or passages into this entry. ``and add`` is the add. ``in Dict.`` is not stored. Passages the line names but does not print are not copied. Their text stays in the entry that prints them.

- ``an-weald``: brings ``on-weald`` in. ``v. sundor-a`` stays a see-also.
- ``and-sliht``: passages under ``hand-sliht`` where alliteration seems to require a vowel belong with this entry. This line prints no quotation, so none is copied.
- ``ā-stirfan``: brings the dictionary entry ``ā-styrfan`` in and adds ``to destroy``. ``v. stirfan`` stays a see-also.
- ``ā-ferian``: ``Take the last two passages under next word`` points at the next entry, ``aferian``. Those two passages belong here and are not copied onto this line.
- ``aferian``: brings the last two passages of dictionary ``ā-ferian`` into this entry. The quotation after ``:--`` stays. The gloss is ``To perform carrying service for a lord``.
- ``āc``: ``Take here the passage given under ǣc and add``. That passage belongs here. The add is dative ``ǣc`` (also ``āc``) and plural ``ǣc``.
- ``ge-mǣnan``: sense I brings in dictionary sense I; sense II brings in dictionary sense IV. ``v. mǣnan`` stays a see-also.
- ``ge-tīma``: brings ``ge-teāma`` and ``ge-tȳma`` in. ``and see teām; III`` points at sense III of ``teām`` and is not a ``v.`` see-also. The colon starts the next headword on the same line, ``ge-tīman to vouch to warranty``. The next colon starts ``ge-tīman to happen``. ``v. ge-tīmian`` stays a see-also of that headword.

``and odd:`` is the misread ``and add:``. On ``a-tiefran``, ``and odd:--`` is that misread add. The quotation stays on the line. ``l. ā-tiēfran`` says the headword is read ``ā-tiēfran``. ``v. ā-tǣfran`` stays a see-also. The same misread on the other two hits uses this reading.

On ``ge-nēdedlic``, ``ge-nȳdenlic is the form in one MS.`` says ``ge-nȳdenlic`` is the spelling in one manuscript. ``Bd. Sch. 59, 15`` is the citation. The dictionary headword stays ``ge-nēdedlic``. ``ge-nȳdenlic`` is not a second headword.

.. _10-manuscript-parentheses:

10. Manuscript parentheses
~~~~~~~~~~~~~~~~~~~~~~~~~~

Each of these is its own shape. The quotation stays as printed. The manuscript reading is not a headword spelling.

- ``(beot-, MS.)`` on ``bōtian``. The hyphen means the rest of the word is unchanged. The manuscript has ``beot-`` where the quotation prints ``bōte-``, so the manuscript reading is ``beotgean``. The quotation stays ``bōtegean``.
- ``(e before o erased in one MS.)`` on ``bōtian`` is a note on ``bōtiende``. One manuscript had an ``e`` before ``o`` that was erased. No second spelling is stored.
- ``(alde, MS.)`` on ``ǣngancundes`` is the manuscript's whole form of ``ādle``. No hyphen is printed, so nothing from ``ādle`` is carried over. The quotation stays ``ādle``.
- ``(on þǣron oð, MS.)`` on ``ā-gān`` is the manuscript's order of the printed ``þǣron oð on``. Those words are not a spelling of ``ā-gān``.
- ``(oncear bendum, MS.)`` on ``ancor-bend`` gives the manuscript as two words where the quotation prints one word ``oncerbendum``.
- ``(? syer, MS.)`` on ``brīþel`` doubts the manuscript reading ``syer`` of ``sȳre``. The doubt stays. ``syer`` is not a headword spelling.
- ``(-dīlegian, Hatt. MS.)`` on ``ā-dīl(i)gian`` says the Hatton manuscript has ``-dīlegian`` where the quotation prints the corresponding part of ``ādīlgian``. The unchanged start gives ``ādīlegian``. ``Hatt.`` is the printed name; the abbreviation list's ``Hat.`` is the Hatton manuscript in the Bodleian. The quotation stays ``ādīlgian``.

``(= form, MS.)`` as a spelling note, and ``(form, Hat.`` when it is a spelling note rather than this parenthesis, stay on the spelling-note bullet.

.. _11-still-open:

11. Still open
~~~~~~~~~~~~~~

These are not readings.

+-------------------------------+--------------+--------------------------------------------------------------------------------------------+
| Printed mark                  | Hits         | Why it is open                                                                             |
+===============================+==============+============================================================================================+
| ``v.l.``                      | 739          | A variant in parentheses, as ``Āfeōll (āsāh, v.l.)`` on ``ǣfen-tīd``.                      |
+-------------------------------+--------------+--------------------------------------------------------------------------------------------+
| ``v. ll.``                    | 248          | Several variants, as ``(-yrian, -ergean, v. ll.)``.                                        |
+-------------------------------+--------------+--------------------------------------------------------------------------------------------+
| ``the MS. has``               | 26           | Prose, often beside ``Dele``.                                                              |
+-------------------------------+--------------+--------------------------------------------------------------------------------------------+
| ``another MS``                | 5            | Prose, as ``The reading of another MS. is gemonu``.                                        |
+-------------------------------+--------------+--------------------------------------------------------------------------------------------+
| ``Cott. MS`` / ``Cott. MSS.`` | 326          | The Hatton parenthesis with Cotton named.                                                  |
+-------------------------------+--------------+--------------------------------------------------------------------------------------------+
| curl over a letter            | 1 clear case | ``fost`` with a curl over the ``o`` on ``fōstor``. Other "curl" hits are the English word. |
+-------------------------------+--------------+--------------------------------------------------------------------------------------------+
| ``v. next three words``       | 1            | Named above. Not asked.                                                                    |
+-------------------------------+--------------+--------------------------------------------------------------------------------------------+
| ``ILLEGIBLE``                 | 83           | Parked until the investigation is declared finished.                                       |
+-------------------------------+--------------+--------------------------------------------------------------------------------------------+

Also still open, and already marked in the glossary: the cross-gloss until a real example is separated from a spelling note; adjective degree; the compound-note check; insignificant-macron affixes; the spelling-match rules; the diphthong-macron import; the broken-acute family; the ``blǣd`` phrase check. Those wait for the first extraction unless a printed line contradicts them.

``u.`` on ``æl-fer`` and ``wt.`` on ``wang`` were seen and not asked. ``wt.`` may be a misread ``wk. n.``.

Consequences
------------

A later parser plan has to satisfy Decisions 1–10 and leave Decision 11 unread until those shapes are locked. Headwords named in this ADR and in the glossary are the test cases. Storage, the browse UI, and the ``ILLEGIBLE`` cleanup are out of scope until the investigation is declared finished.

The glossary remains the working copy. This ADR is the readable snapshot through the Hatton parenthesis. Revising either one without the other will make them disagree.
