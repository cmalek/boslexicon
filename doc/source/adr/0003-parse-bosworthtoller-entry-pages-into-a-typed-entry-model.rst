Parse bosworthtoller.com entry pages into a typed entry model
=============================================================

``resolve`` reads three regions out of each fetched entry page with ad hoc code in ``fetch.py``. ``review`` needs the same page as something a person can read. A later export command needs the whole entry as data. This ADR locks one parser and one model for the page, so the site's HTML is understood in exactly one place.

bosworthtoller.com remains the authority for the printed text. The parser records what the page says. It does not correct or merge it. The one normalization it applies is the Old English spelling in section 4.

**Status:** accepted

Decision
--------

1. One model, the whole entry
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The model covers every part of an entry page, including parts no screen shows today. It is not trimmed to what ``review`` displays, so the export command does not reshape it later.

The models are Pydantic classes in ``boslexicon.models``, in one semantically named module. They are bare data plus validation. They hold no fetching, caching, or display code.

- ``BTEntry``: the site's entry id, the headword, the word categories, the grammar text, the Wright grammar section references, the preface, the sense tree, the etymology (its printed text, and its structured items when it has them), the derived forms, the linked entries, the similar entries, the dictionary links (name and address), the entry information (the printed citation and the scanned-page link), the previous and next entries from the page's navigation (id only), the three ``resolve`` regions, and a list of parse warnings.
- ``BTSense``: the label, the definition, the examples, the trailing text (what follows the first example list or child sense, outside both), and the child senses. Content in the body outside any sense section becomes a leading sense with an empty label, so no page text is lost.
- ``BTExample``: the original text as inline segments with one language tag, the translation when there is one, and the references.
- ``BTInline``: one run of text with a kind, so a definition or example keeps which words the site marked. The kinds are ``plain``, ``equivalent``, ``cognate`` and ``citation``, plus four for boxes that the site embeds in running text: ``grammar``, ``etymology``, ``linked`` (a cross-reference note) and ``reference`` (a citation list). Text between examples is kept as an example with no translation or references.

The site's entry id is the six-digit number in the entry URL, such as ``001107``. It is the key for an entry and for its cache file.

2. The parser reads a page and does nothing else
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The parser is a service class in ``boslexicon.services``. It takes the text of one entry page and returns a ``BTEntry``. ``BTEntryParser`` is a thin facade over three readers in the same package: ``MetadataReader`` (header, grammar, etymology, cross references, information, navigation), ``SenseReader`` (the sense tree) and ``RegionReader`` (the three ``resolve`` regions). Shared markup helpers and the mapped and ignored class lists are in ``bt_markup``. It opens no network connection and no file. The fetch and cache code stays where it is and hands the parser a string.

The parser uses ``lxml.html`` and XPath on the ``btd--entry-*`` classes. ``lxml`` is a new core dependency, added with ``uv add lxml``. Every entry body begins with a stray ``<?xml version="1.0"?>`` processing instruction, and ``lxml.html`` accepts it. This was checked on 9 December 2026: all 494 cached pages parse with lxml 6.2.1, and one XPath on the sense class finds 3,955 senses, the same count as a class survey.

A page that is not an entry page, or lacks the headword or the body, raises a parse error. The parser never returns a half-built entry.

3. What the 494 cached pages show
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The model was fitted to the 494 pages in ``reconcile/cache/``, all of which are entry pages.

Every page has a headword, a word-category list, a body, and an entry-information block. These are optional, with the number of pages that have each: grammar box 296, etymology 186, linked entries 310, similar entries 357, a Wright grammar section 221, derived forms 21. The word-category list is empty on 169 pages. Where present it reads like ``verb [ weak ]`` or ``noun [ masculine ]``: a part of speech and a bracketed detail. One page, ``053802``, carries the site's notice "This might be a link to, a part of or a variant of another entry." in that list. The parser keeps it as a category with no detail.

Senses are a tree. A ``section.btd--entry-sense`` element holds its definition, its examples, and further sense sections. The 494 pages hold 3,955 senses, a median of 3 per page and at most 87. Nesting reaches seven levels, and 293 pages are flat.

Each sense carries its printed label in ``data-num``. About 3,520 labels are roman, arabic, or lowercase-letter. 433 labels are irregular: ``α.``, ``Ia.``, ``(3 a).``, ``2para.``, ``¶.``, ``VI..``. The model keeps the label as the exact string. It does not parse a label into numbers and does not repair it.

A definition is text with inline spans. ``equivalent`` marks an English equivalent, 2,145 times. ``cognate`` marks a cognate form, 711 times. An example has a ``p.original`` with a ``lang`` of ``oen``, ``lat``, or ``eng``, a ``span.citation`` marking the headword form inside it, an optional ``p.translation``, and a list of references. The references of one example are separate items. A translation is present on 4,894 of the 13,043 examples. Punctuation between and after the items (``:``, ``;``, ``,``, ``.``) is separator text outside the items. The parser drops it.

The markup is not uniform, and the parser accepts each variant below. The counts were taken on 10 December 2026 across the 494 pages.

- A sense definition is a ``div.btd--entry-definition``. A sense can hold several, with loose text between them (page ``005075``): the definition is every such div and every loose run of text, in document order, up to the first examples list or child sense. In 1,165 senses there is no such div and the definition is bare text at the start of the section. In 128 senses there is no definition at all.
- A reference list is ``li`` items in 6,959 lists and bare text directly inside the ``ul`` in 6,024 others. A bare list is one reference.
- An example has no ``p.original`` in 326 of 13,043 cases. It is then bare text (a stray reference or a heading such as ``V a.``), or a ``p.translation`` alone, sometimes with its own reference list, and a few mix text with reference lists. The parser keeps the bare text as the original, with no language, and keeps the translation and references.
- Loose text such as ``Add:`` sits in the body before the first sense on 133 pages. It is the text that follows the leading ``<?xml?>`` marker, which ``lxml.html`` reads as a comment node. The model keeps it as the entry's ``preface``.
- An etymology is a bracketed plain-text section on 54 of the 195 etymology sections, such as ``[From Latin.]``. The others hold ``div.btd--entry-etymology-item`` elements, each with a source and a cognate form, inside the same bracket text. The model keeps the printed text and the items.
- A linked-entries block is a ``section.btd--entry-linked`` with its own title ``Linked entries``. The similar-entries block is the same element with the title ``Similar entries`` as the preceding sibling. Both read like ``v. word, word.`` with each word a link.

4. Text is kept as the site prints it, except Old English
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The site prints an acute where the file prints a macron, and marks a long diphthong on its second vowel (``eá``). The parser spells the Old English fields with macrons, through ``OEOrthography`` in ``boslexicon.services.oe_orthography``. An acute becomes a macron, and a diphthong takes the macron on its first vowel: ``eá``, ``ió``, ``eó`` and ``ié`` become ``ēa``, ``īo``, ``ēo`` and ``īe``. ADR 0006 reads an unhyphenated ``ge`` + ``á`` or ``ó`` as the prefix and a long vowel when a known ``ge-`` stem matches (``geáhnode`` becomes ``geāhnode``). The raw page stays in the cache.

The converted fields are the headword, the grammar line outside its square brackets and its variants, the derived forms, the headwords of linked and similar entries, the ``citation``, ``linked`` and ``grammar`` runs, and the plain runs of an example whose original is tagged ``oen`` or carries no tag (the site omits the tag on some Old English quotations). ADR 0005 decides which untagged examples are not Old English and keep the site's spelling, and keeps the abbreviations of attributions as printed. The etymology, English definitions, translations, reference strings, the information box and the page's own ``regions`` keep the site's spelling. The ``boslexicon.models.bt_entry`` module docstring documents the list.

``data/oe_bt.txt`` is a third spelling: it marks a diphthong on its second vowel (``heāfod``), so its macrons differ from the model's (``hēafod``). Nothing compares the two raw. Every comparison goes through the folds in ``boslexicon.services.folding``, which strip marks, so ``heāfod``, ``hēafod`` and ``heáfod`` agree. The search query sent to the site is built from the file's text by ``to_acute``, which puts each acute where the file's macron stands; that already gives the site's ``eá``.

Whitespace inside a text node is collapsed to single spaces, and the text of an element is joined in document order. No other change is made to a string, apart from the Old English spelling in section 4.

An element the parser does not know is not dropped silently. The parser keeps its text as plain inline text and records its tag and class in a ``warnings`` list on the entry, so a new site feature shows up in a test run.

5. Fixtures and the check
~~~~~~~~~~~~~~~~~~~~~~~~~

The page is read in named regions: the header (headword and word categories), the dictionary links, the grammar box and Wright section, the body, the etymology, the derived forms, the linked and similar entries, the entry information, and the previous and next navigation. Every ``btd--`` class found inside those regions is either mapped to a model field or listed in the ADR's ignore list. The ignore list is: ``svg`` icons, buttons, the "Show examples" toggle, the length-indication links (``Á``, ``Ā``, ``A``), and the examples and compact mode links. The Full form and word-wheel widgets are on the list too, until a page is found where they carry data the model lacks.

A test parses every page in ``reconcile/cache/`` and asserts that none raises, and that no class in those regions is neither mapped nor ignored. An unknown class at run time is kept as plain text with a warning, so a site change is visible, but the corpus test is what fails the build. The cache is gitignored, so that test skips when the directory is absent. A small set of pages, chosen to cover a flat entry, a deep sense tree, an irregular label, etymology, derived forms, and an empty category list, is copied into ``tests/`` as fixtures and always runs.

6. Out of scope
~~~~~~~~~~~~~~~

The export command to JSON or YAML, and its schema, are a later ADR. The model is built so that ``model_dump`` is enough for it.

Finding site lemmas that ``oe_bt.txt`` lacks needs a way to enumerate entries, such as the alphabet pages. The cache holds only search-hit entry pages. That is a later ADR.

``resolve`` moves onto the parser in the same change that adds it, not later. The change adds a test showing that the Entry preview, examples body, and search snippet regions ``resolve`` reads from a page equal what the parser yields for the same page across all 494 cached pages, then deletes the region code in ``fetch.py``. If any region cannot be read from the model, the model gains it. ``resolve`` reads the regions through a public ``regions`` method on the parser, which does not require a complete entry page: ``resolve``'s existing tests build minimal pages with no headword or body, and a full parse would reject them.

The previous and next entries on every page give a way to walk the whole dictionary one entry at a time. That is the likely route to the lemmas the site has and ``oe_bt.txt`` lacks, and a later ADR should weigh it against the alphabet pages.

Consequences
------------

``review`` can show the page as a sense tree, with the sense whose examples match the flag's neighborhood marked. An export command later needs only a serializer.

``lxml`` adds a compiled dependency. It ships wheels for the platforms this project runs on.

A site redesign breaks the parser loudly, through a parse error or a warning, and not through a quiet wrong entry.

Considered options
------------------

Stripping tags and keeping the text was rejected. It loses the sense tree, the language tags, and the citation spans, and an export needs all three.

Modelling only the fields ``review`` shows was rejected. Widening the model later reshapes every caller.

Parsing ``data-num`` into integers and letters was rejected. About one label in nine is irregular, and a repair would change what the site prints.

Leaving every acute in the model, and converting at the comparison, was the first decision and was reversed. The review screen shows the model's text next to the file's, and the reviewer asked for macrons in Old English only. The conversion is limited to fields the parser knows to be Old English; the cache keeps the page as the site printed it.

``BeautifulSoup`` and the standard library parser were rejected. ``lxml`` is faster, reads the processing instruction, and gives XPath.
