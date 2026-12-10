# Bosworth-Toller Entry Model and Parser Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Parse a bosworthtoller.com entry page into a typed `BTEntry`, then move `resolve` onto that parser and delete the old region code in `fetch.py`.

**Architecture:** Pydantic models in `boslexicon/models/bt_entry.py`; one stateless parser class, `BTEntryParser`, in `boslexicon/services/bt_parser.py`, built on `lxml.html` + XPath. The parser takes page text and an entry id and does no I/O. The three regions `resolve` compares (preview, examples, search) are moved verbatim into the parser module, so equivalence is by construction and proven by golden hashes captured from the old code first.

**Tech Stack:** Python, Pydantic, `lxml` (new core dependency), pytest.

**Spec:** `doc/source/adr/0003-parse-bosworthtoller-entry-pages-into-a-typed-entry-model.rst`

## Global Constraints

- Run tools as `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`. Add packages with `uv add <pkg>` (core) or `uv add --group=dev <pkg>`.
- Models live in `boslexicon.models`; business logic in `boslexicon.services`. Settings, if any, in `boslexicon.settings`.
- Methods and functions are 60 lines or fewer. One responsibility per class. Constructor injection.
- Docstrings per AGENTS.md: class docstrings state the contract and have constructor `Args:` when there are any; function docstrings carry only applicable `Side Effects:`, `Args:`, `Keyword Args:`, `Raises:`, `Returns:`/`Yields:`; Napoleon `#:` comments on class attributes and module globals.
- After implementation: `ruff` and `.venv/bin/mypy` on touched files, then `make napoleon-gate`. Report gate failures that are pre-existing separately.
- The parser keeps text as the site prints it: acutes stay acutes, `data-num` labels stay verbatim strings, whitespace in a text node collapses to single spaces, no other change.
- An unknown element inside a parsed region is kept as plain text and recorded in `BTEntry.warnings`. A page that is not an entry page, or lacks the headword or the body, raises `BTParseError`.
- The entry id is a six-digit string such as `"000465"`. The parser is given it; it is the URL path or cache file stem.

## Review Focus

- A page that is not an entry page (a search-results JSON body, an error page, empty text) must raise `BTParseError`, never return a half-built entry. Tested in Task 2.
- A page missing a region (6 of the 494 cached pages; fixture `053802`) must parse with `regions=None` and not raise. Tested in Task 7.
- Irregular sense labels (`¶.`, `Ia.`, `α.`, `VI..`) must come back byte-for-byte. Tested in Task 3.
- The markup variants (several definition divs with loose text between, bare definition, bare reference list, bare and translation-only examples, loose `Add:` text) must each parse without losing text. Tested in Task 3.
- Acute accents (`hálig`, `ðǽre`) must stay acutes; nothing is converted to macrons. Tested in Task 3.
- An element the parser does not know is kept as plain text and recorded in `warnings`, never dropped. Tested in Task 3.
- `resolve`'s own tests feed it minimal pages with no headword or body; they must keep passing. Tested in Task 9.

---

## File Structure

- Create `boslexicon/models/bt_entry.py`: all Pydantic models.
- Create `boslexicon/services/bt_parser.py`: `BTEntryParser`, `BTParseError`, and the moved region helpers.
- Create `tests/bt/fixtures/<id>.html` (10 cached pages, below), `tests/bt/fixtures/region_hashes.json`. No `__init__.py`: `tests/reconcile` has none, so test module basenames must stay unique across `tests/`.
- Create `tests/bt/test_bt_entry_models.py`, `tests/bt/test_bt_parser.py`, `tests/bt/test_bt_corpus.py`.
- Modify `boslexicon/reconcile/fetch.py` (delete region code), `boslexicon/reconcile/resolve.py` (`_joined_regions`), `tests/reconcile/test_fetch.py`, `CONTEXT.md`, the ADR status.

Fixture pages, copied from `reconcile/cache/`, each named for what it covers. Every value below was read from the page on 10 December 2026.

| id | headword | covers |
|---|---|---|
| `000465` | `æfter-genga` | flat entry; grammar with variant `an`/`æftergengan`; Wright link `§567;`; one linked entry `-genga`; previous `/464`, next `/466`; entry information |
| `048274` | `ge-hende` | two categories; bare-text definitions, references; `Add:` preface; translation `in articulo mortis` |
| `054891` | `lytel` | deep tree, 40 senses; equivalent and citation spans |
| `026847` | `scipe` | irregular label `¶.`; etymology with 5 items; linked entry `byrd-scype` |
| `055718` | `myrre` | plain-text etymology `[From Latin.]`; a translation-only example; no categories |
| `011037` | `flýma` | derived form `here-flýma` |
| `051655` | `háls` | one similar entry `healsed` (`/018439`) |
| `039903` | `bell` | bare-text example `Þǽr nǽron ǽr búton` |
| `051647` | `hálig-ern` | empty word-category list |
| `053802` | `icge` | missing region; the notice in the category list |

The corpus test reads `reconcile/cache/`, which is gitignored, and skips when it is absent. Edge variants that no fixture shows cleanly (several definition divs, translation-only example with references, an unknown element) are tested on tiny inline pages built by an `entry_page(body_html)` helper in the test module, so no further 180 KB pages are copied.

---

### Task 1: Dependency and models

**Files:**
- Create: `boslexicon/models/bt_entry.py`, `tests/bt/test_bt_entry_models.py`

**Interfaces:**
- Produces (all `pydantic.BaseModel`, `model_config = ConfigDict(frozen=True)`):
  - `BTInline(text: str, kind: Literal["plain","equivalent","cognate","citation"] = "plain")`
  - `BTExample(original: list[BTInline], original_lang: str | None, translation: str | None, references: list[str])`
  - `BTSense(label: str, definition: list[BTInline], examples: list[BTExample], children: list[BTSense])` (self-referencing; call `model_rebuild()`)
  - `BTWordCategory(pos: str, detail: str | None)`
  - `BTVariant(text: str, full: str)`; `BTGrammar(text: str, variants: list[BTVariant])`
  - `BTLink(name: str, url: str)`; `BTEntryRef(entry_id: str, headword: str | None)`
  - `BTEtymologyItem(sources: list[str], forms: list[str])`; `BTEtymology(text: str, items: list[BTEtymologyItem])`
  - `BTInformation(citation: str | None, checked: str | None, scanned_page: str | None)`
  - `BTRegions(preview: str, examples: str, search: str)`
  - `BTEntry(entry_id: str, headword: str, categories: list[BTWordCategory], grammar: BTGrammar | None, wright: list[BTLink], preface: str | None, senses: list[BTSense], etymology: BTEtymology | None, derived_forms: list[str], linked: list[BTEntryRef], similar: list[BTEntryRef], dictionary_links: list[BTLink], information: BTInformation | None, previous: BTEntryRef | None, next: BTEntryRef | None, regions: BTRegions | None, warnings: list[str])`. Every list defaults to `[]`, every optional to `None`.

- [ ] **Step 1: `uv add lxml` and `uv add --group=dev lxml-stubs`.** Expected: both appear in `pyproject.toml`; `.venv/bin/python -c "import lxml.html"` exits 0.
- [ ] **Step 2: Write `test_nested_sense_round_trips`.** Build a `BTSense` with one child sense and one example; assert `BTSense.model_validate(s.model_dump()) == s` and `s.children[0].label` is preserved. Add `test_models_are_frozen`: assigning `s.label = "x"` raises `pydantic.ValidationError`.
- [ ] **Step 3: Run `.venv/bin/pytest tests/bt/test_bt_entry_models.py -v`.** Expected: FAIL, import error.
- [ ] **Step 4: Implement the models above in `boslexicon/models/bt_entry.py`.** Follow the Documentation Contract: class docstrings plus `#:` comments on every attribute.
- [ ] **Step 5: Run the test; expect PASS. Run `.venv/bin/mypy boslexicon/models/bt_entry.py`.**
- [ ] **Step 6: Commit** `feat: add Bosworth-Toller entry models`.

### Task 2: Parser skeleton, header, and non-entry pages

**Files:**
- Create: `boslexicon/services/__init__.py` (the directory exists but is empty and has no `__init__.py`; `boslexicon/models/` has one), `boslexicon/services/bt_parser.py`, `tests/bt/test_bt_parser.py`, `tests/bt/fixtures/*.html` (the ten pages), a `fixture(entry_id)` helper in the test module.

**Interfaces:**
- Consumes: Task 1 models.
- Produces: `BTParseError(ValueError)`; `class BTEntryParser` with `parse(self, document: str, entry_id: str) -> BTEntry`. Internal helpers `_has_class(name: str) -> str` (XPath fragment, whole-token match), `_text(element) -> str` (whitespace-collapsed `text_content()`), `_inline(element) -> list[BTInline]`.

- [ ] **Step 1: Copy the ten fixture pages** from `reconcile/cache/<id>.html` to `tests/bt/fixtures/<id>.html`.
- [ ] **Step 2: Write tests.**
  - `test_header_000465`: `headword == "æfter-genga"`, `categories == [BTWordCategory(pos="noun", detail="masculine")]`, `entry_id == "000465"`.
  - `test_two_categories_048274`: `[c.pos for c in categories] == ["adjective", "preposition"]`.
  - `test_empty_categories_051647`: `categories == []`.
  - `test_notice_category_053802`: `categories == [BTWordCategory(pos="This might be a link to, a part of or a variant of another entry.", detail=None)]`.
  - `test_not_an_entry_page_raises`: parametrize over `""`, `"<html><body><p>x</p></body></html>"`, and `'{"data": []}'`; each raises `BTParseError`.
- [ ] **Step 3: Run; expect FAIL.**
- [ ] **Step 4: Implement `BTEntryParser.parse`** with `lxml.html.fromstring`. Read the headword from `h1.btd--entry-headword` and categories from `ul.btd--entry-word-categories` (the `pos` is the leading text, `detail` the `btd--entry-word-category-detail` span text with brackets removed). Raise `BTParseError` when the headword or `section.btd--entry-body` is missing. Other fields stay at defaults for now.
- [ ] **Step 5: Run; expect PASS.**
- [ ] **Step 6: Commit** `feat: parse entry headword and categories`.

### Task 3: Sense tree, definitions, examples, preface

**Files:**
- Modify: `boslexicon/services/bt_parser.py`, `tests/bt/test_bt_parser.py`

**Interfaces:**
- Consumes: Task 2 helpers.
- Produces: `BTEntryParser._senses(parent) -> list[BTSense]` (recursive), `_definition(sense) -> list[BTInline]`, `_example(li) -> BTExample`, `_preface(body) -> str | None`.

- [ ] **Step 1: Write tests.** Add an `entry_page(body_html: str) -> str` helper to the test module: a minimal valid page (an `h1.btd--entry-headword`, an empty word-category `ul`, and `section.btd--entry-body > div` holding `body_html`), so edge variants need no fixture.
  - `test_flat_senses_000465`: one sense; `definition[0].text` starts with `"One who goes or follows after"`; three examples; `examples[1].references == ["Ælfc. Gr. 47; Som. 48, 32"]` (the trailing `.` is separator text outside the `li`, and is dropped).
  - `test_bare_text_variants_048274`: `[s.label for s in senses] == ["I.", "II.", "III."]`; `senses[0].definition[0].text == "local"` (bare-text definition); `preface == "Add:"` (the tail of the leading `<?xml?>` comment node); `senses[0].examples[0].references == ["Hml. Th. ii. 506, 26."]` (bare reference list); `senses[1].examples[0].translation == "in articulo mortis"`; `senses[1].examples[1].references == ["Ll. Th. i. 374, 17 : Wlfst. 75, 8."]`.
  - `test_bare_example_039903`: the second example of the page has `original_lang is None` and `original[0].text == "Þǽr nǽron ǽr búton"`.
  - `test_translation_only_example_with_references`: on an `entry_page` holding `<li class="btd--entry-sense-example">Cf. <p class="translation lang-lat" lang="lat">Si fur</p> <ul class="btd--entry-sense-references"><li class="btd--entry-sense-reference">L. Ath. iii. 6</li>;<li class="btd--entry-sense-reference"> Th. i. 218, 30.</li></ul></li>` inside a sense: `original[0].text == "Cf."`, `translation == "Si fur"`, `references == ["L. Ath. iii. 6", "Th. i. 218, 30."]`.
  - `test_several_definition_divs_with_loose_text`: on an `entry_page` holding one sense `II.` with `[breóst <div class="btd--entry-definition"><span class="equivalent lang-eng">the heart, mind</span>,</div> gehygd <div class="btd--entry-definition">thought</div>] <div class="btd--entry-definition">cogitatio</div>`: the joined definition text contains `breóst`, `the heart, mind`, `gehygd`, `thought`, and `cogitatio`, in that order, and one inline has `kind="equivalent"`.
  - `test_unknown_element_is_kept_and_warned`: a definition holding `<blink class="btd--new">odd</blink>`: `"odd"` is in the definition text and `warnings` has one entry naming `blink` and `btd--new`.
  - `test_acutes_preserved_048274`: `"hálig"` appears in the joined text of `senses[0].examples[0].original`, and no `ā`, `ē`, `ī`, `ō`, `ū`, `ȳ`, `ǣ` appears in any example text on that page.
  - `test_irregular_labels_026847`: `[s.label for s in senses] == ["I.", "II.", "¶."]`.
  - `test_deep_tree_054891`: counting recursively, exactly 40 senses; max depth 3 or more.
  - `test_citation_and_equivalent_spans`: on `054891` some definition contains a `BTInline(kind="equivalent")` and some example original contains `kind="citation"`.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement `_senses`** over `section.btd--entry-sense` direct children, with `label=@data-num` verbatim. `_definition` walks the sense's direct children and text in document order and stops at the first `ul.btd--entry-sense-examples`, `div.btd--entry-examples-button-container`, or child sense: each `div.btd--entry-definition` and each non-blank loose text run (the sense's own leading text and every child's tail) becomes inlines. Examples are `ul.btd--entry-sense-examples/li.btd--entry-sense-example`. `_example` walks the `li`'s children in order: `p.original` gives the original (lang from `@lang`), `p.translation` gives the translation, `ul.btd--entry-sense-references` gives references (`li.btd--entry-sense-reference` texts, or, when the `ul` has none, its own text as one reference), and every other non-blank text or element becomes original text with `original_lang=None`. Separator text such as `:`, `;`, `,`, `.` between items is dropped. Inline spans map `span.equivalent`, `span.cognate`, `span.citation` to their kinds. An element not covered by any rule is kept as plain inline text and appends `"<tag>.<class>"` to a warnings list the parser holds for the page. The preface is the tail of the body wrapper's leading comment node (`lxml.html` reads the `<?xml?>` marker as a comment), stripped, or `None` when blank.
- [ ] **Step 4: Run; expect PASS.**
- [ ] **Step 5: Commit** `feat: parse sense tree and examples`.

### Task 4: Grammar and Wright references

**Files:**
- Modify: `boslexicon/services/bt_parser.py`, `tests/bt/test_bt_parser.py`

- [ ] **Step 1: Write `test_grammar_and_wright_000465`:** `grammar.variants == [BTVariant(text="an", full="æftergengan")]`; `"genga goer" in grammar.text`; `wright == [BTLink(name="§567;", url="/000465#wright-pp318")]`. Add `test_no_grammar_is_none` on a fixture without a grammar box (`051647`).
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement `_grammar(header) -> BTGrammar | None`** from `section.btd--entry-grammar` (text via `_text`; variants from `span.variant` with `@data-full`) and `_wright(header) -> list[BTLink]` from the `a.btd--link` inside the section titled "Wright's OE grammar".
- [ ] **Step 4: Run; expect PASS.**
- [ ] **Step 5: Commit** `feat: parse grammar and Wright references`.

### Task 5: Etymology, derived forms, linked and similar entries

**Files:**
- Modify: `boslexicon/services/bt_parser.py`, `tests/bt/test_bt_parser.py`

- [ ] **Step 1: Write tests.**
  - `test_plain_etymology_055718`: `etymology == BTEtymology(text="[From Latin.]", items=[])`.
  - `test_structured_etymology_026847`: `len(etymology.items) == 5`; every item has a non-empty `sources`; some item has a non-empty `forms`; `etymology.text` starts with `"[O. Frs."`.
  - `test_no_etymology_is_none_000465`.
  - `test_derived_forms_011037`: `derived_forms == ["here-flýma"]`.
  - `test_linked_entries_026847_and_000465`: `linked == [BTEntryRef(entry_id="005586", headword="byrd-scype")]` on `026847`; `linked == [BTEntryRef(entry_id="049045", headword="-genga")]` on `000465`; `similar == []` on both.
  - `test_similar_entries_051655`: `similar == [BTEntryRef(entry_id="018439", headword="healsed")]` and `linked == []`.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement.** Etymology: the `section.btd--entry-etymology` text is `text`; each `div.btd--entry-etymology-item` inside it gives `sources` from `span.btd--entry-etymology-source` and `forms` from `span.cognate`; a page with several etymology sections joins their texts with a space. Derived forms: `span.btd--entry-derived-form` texts. Linked and similar: each `section.btd--entry-linked` is "linked" when it holds its own `div.btd--entry-section-title` (the text `Linked entries`) and "similar" when its immediately preceding sibling is a `div.btd--entry-section-title` (the text `Similar entries`); a section matching neither adds a warning and is skipped. Each `a[href]` in it becomes a `BTEntryRef`, with the id zero-padded to six digits from the href's last path segment (`/49045` gives `049045`) and the link text as the headword.
- [ ] **Step 4: Run; expect PASS.**
- [ ] **Step 5: Commit** `feat: parse etymology, derived forms, and cross references`.

### Task 6: Dictionary links, entry information, previous and next

**Files:**
- Modify: `boslexicon/services/bt_parser.py`, `tests/bt/test_bt_parser.py`

- [ ] **Step 1: Write `test_links_information_navigation_000465`:** `[l.name for l in dictionary_links] == ["oed","ned","med","doe","doec","pie"]`; `information.citation` starts with `"Bosworth, Joseph."`; `information.checked == "1"`; `information.scanned_page == "/images-dictionary/bt_b0011.jpg"`; `previous == BTEntryRef(entry_id="000464", headword=None)`; `next == BTEntryRef(entry_id="000466", headword=None)`. Add `test_navigation_048274`: previous `048273`, next `048275`.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement.** Dictionary links from `a.btd--entry-database-link` (`name` the text, `url` the href). Information: the first `<p>` inside `section.btd--entry-information` is the citation, the text that follows `<strong>Checked: </strong>` is `checked`, the `img` inside `div.btd--image-pin-pan` is `scanned_page`. Previous and next: inside `div.btd--entry-navigation`, the `a[href]` whose href is a path and not a `#` anchor, first is previous and last is next (the previous link has empty text, the next link's text is `Next`, so text cannot identify them); a page with only one such link sets only the one it can tell, by position of its parent `div`. Ids are zero-padded to six digits (`/464` gives `000464`) and the headword stays `None`.
- [ ] **Step 4: Run; expect PASS.**
- [ ] **Step 5: Commit** `feat: parse links, information, and navigation`.

### Task 7: Regions, moved from `fetch.py`

**Files:**
- Modify: `boslexicon/services/bt_parser.py`, `tests/bt/test_bt_parser.py`
- Create: `tests/bt/fixtures/region_hashes.json`, `tests/bt/test_bt_corpus.py` (region test only here)

**Interfaces:**
- Consumes: the existing `fetch.py` helpers `_nuxt_script`, `_first_js_value`, `_extract_js_string`, `_decode_js_string`, `_examples_region`, `_BODY_MARKER`, `_SEARCH_MARKER`, `_EXAMPLE_OPEN`, `_LI_OPEN_RE`, `_LI_CLOSE_RE`.
- Produces: `BTEntryParser.regions(self, document: str) -> BTRegions | None`, public, needing no headword or body (it returns `None` when the copied code would raise `MissingRegionError`); `BTEntry.regions` is `regions(document)` from `parse`.

- [ ] **Step 1: Capture golden hashes from the old code, before moving anything.** Write a throwaway script that, for every `reconcile/cache/*.html`, calls `fetch.entry_regions` and records `sha256("\x00".join([preview, examples, search]))` per entry id, or `null` on `MissingRegionError`. Save to `tests/bt/fixtures/region_hashes.json`. Expected: 488 hashes and 6 nulls.
- [ ] **Step 2: Write tests.**
  - `test_regions_none_when_missing_053802`: parse returns `regions is None` and no exception.
  - `test_regions_present_000465`: `regions` has all three non-empty strings.
  - in `test_bt_corpus.py`, `test_regions_match_golden_hashes`: for every page in `reconcile/cache/`, the parser's regions hash equals the golden value, or `regions is None` where the golden value is `null`. Skip when the cache directory is absent.
- [ ] **Step 3: Run; expect FAIL.**
- [ ] **Step 4: Copy the region code verbatim.** Copy (do not cut) the listed helpers and constants from `fetch.py` into `bt_parser.py`; do not change their bodies. `BTEntryParser.regions(document) -> BTRegions | None` returns `None` when the copied code would raise. `fetch.py` is untouched, so `resolve` still works and every commit stays green; Task 9 deletes the originals.
- [ ] **Step 5: Run the new tests and `tests/reconcile/test_fetch.py`.** Expected: all PASS.
- [ ] **Step 6: Commit** `feat: read entry regions in the parser`.

### Task 8: Corpus test and the mapped/ignored class check

**Files:**
- Modify: `tests/bt/test_bt_corpus.py`, `boslexicon/services/bt_parser.py`

**Interfaces:**
- Produces: module constants in `bt_parser.py`, `MAPPED_CLASSES: frozenset[str]`, `IGNORED_CLASSES: frozenset[str]`, and `PLAIN_TAGS: frozenset[str]`. The class sets cover every `btd--` class inside the parsed regions. Ignored per the ADR: `svg`-related classes, the button classes, `btd--entry-examples-button`, `btd--entry-examples-button-container`, `btd--entry-length-ind`, `btd--entry-examples`, `btd--entry-mode`, the Citation select widget (`btd--label-to-select`, `btd--select`, `btd--cite-select`, `btd--input`, `btd--entry-button`), and the word-wheel and Full-form widget classes. `PLAIN_TAGS` holds formatting tags with no class (`b`, `i`, `u`, `sup`, `sub`, `br` and whatever the corpus shows, such as the `<u>` and `<b>` seen inside examples) whose text is kept without a warning. The model does not record emphasis; an export that needs it adds an inline kind later.

- [ ] **Step 1: Write tests (all skip when `reconcile/cache/` is absent).**
  - `test_every_cached_page_parses`: none raises; total senses across pages equals `3955`.
  - `test_no_unlisted_classes`: for every page, every `btd--` class on a descendant of the parsed regions is in `MAPPED_CLASSES | IGNORED_CLASSES`.
  - `test_no_warnings_on_cached_pages`: `entry.warnings == []` on all pages.
- [ ] **Step 2: Run.** Expected: FAIL listing the unlisted classes.
- [ ] **Step 3: Fill `MAPPED_CLASSES`, `IGNORED_CLASSES`, and `PLAIN_TAGS`** from the failure output (`test_no_warnings_on_cached_pages` also lists the tags it saw). Put a class in `MAPPED_CLASSES` only if the parser reads it; otherwise decide per the ADR whether it is ignorable. A class that carries data the model lacks stops this task: add a model field and parser step first.
- [ ] **Step 4: Run; expect PASS.** Also run `test_header_000465` through `test_links_information_navigation_000465` to confirm nothing regressed.
- [ ] **Step 5: Commit** `test: prove the parser against all cached entry pages`.

### Task 9: Migrate `resolve` and delete the old region code

**Files:**
- Modify: `boslexicon/reconcile/resolve.py` (`_joined_regions`), `boslexicon/reconcile/fetch.py`, `tests/reconcile/test_fetch.py`, `tests/reconcile/test_resolve_cli.py` if it imports removed names

**Interfaces:**
- Consumes: `BTEntryParser.regions`.
- Produces: `resolve._joined_regions(pages: Sequence[EntryPage]) -> tuple[list[str], str | None]` unchanged in signature; it raises `MissingRegionError` (still defined in `fetch.py`) when `regions(page.document)` is `None`.

`_joined_regions` must call `regions`, not `parse`: `tests/reconcile/test_resolve_cli.py::_entry_document` builds minimal pages with a `window.__NUXT__` script and an example `li` but no headword and no body, and `parse` would raise `BTParseError` on every one of them.

- [ ] **Step 1: Write `test_joined_regions_raises_missing_region`:** run fixture `053802` through `_joined_regions` and assert `MissingRegionError`. Add `test_joined_regions_preserves_order` using fixture `000465`: the list is `[preview, examples, search]` for the page. Add `test_joined_regions_accepts_a_minimal_page`: the `_entry_document` helper's output yields three non-empty regions.
- [ ] **Step 2: Run; expect FAIL or error.**
- [ ] **Step 3: Rewrite `_joined_regions`** to build one `BTEntryParser` (constructor-injected where `resolve` already injects collaborators) and raise `MissingRegionError` when `regions` returns `None`.
- [ ] **Step 4: Delete `entry_regions`, `EntryRegions`, and anything only they used from `fetch.py`.** Move `TestEntryRegions` in `tests/reconcile/test_fetch.py` to assert the same fixture values through the parser.
- [ ] **Step 5: Run `.venv/bin/pytest tests/reconcile tests/bt -v`.** Expected: all PASS, including the golden-hash test.
- [ ] **Step 6: Commit** `refactor: resolve reads entry regions through the parser`.

### Task 10: Glossary, ADR status, and the quality gate

**Files:**
- Modify: `CONTEXT.md`, `doc/source/adr/0003-parse-bosworthtoller-entry-pages-into-a-typed-entry-model.rst`

- [ ] **Step 1: Add to `CONTEXT.md` under Canonical Terms:** `entry page` (one bosworthtoller.com page for one entry, keyed by a six-digit id), `BTEntry` (the parsed model of an entry page, a faithful copy that keeps acutes and printed sense labels), and `entry region` (preview, examples, or search text of an entry page, read by `resolve`).
- [ ] **Step 2: Set the ADR's status to `accepted`** and remove the sentence in section 6 saying the claim "is not yet true".
- [ ] **Step 3: Run the gate:** `.venv/bin/ruff check boslexicon tests/bt`, `.venv/bin/mypy boslexicon/models/bt_entry.py boslexicon/services/bt_parser.py boslexicon/reconcile/resolve.py boslexicon/reconcile/fetch.py`, then `make napoleon-gate`. Expected: clean, or only pre-existing failures reported separately.
- [ ] **Step 4: Run `graphify update .`.**
- [ ] **Step 5: Commit** `docs: accept ADR 0003 and add entry-page terms`.

---

## Self-review notes

- Every ADR 0003 section maps to a task: model (1), parser and errors (2), tree and bare variants (3), grammar to navigation (4 to 6), regions and migration (7, 9), corpus gate and ignore list (8), out of scope (none).
- Type names are consistent across tasks: `BTEntry`, `BTSense`, `BTExample`, `BTInline`, `BTRegions`, `BTEntryRef`, `BTLink`.
- Every fixture value in the tests was read from the cached page on 10 December 2026 during a review of this plan against the pages. That review found and fixed: the wrong expected reference string in `000465` (trailing `.` is outside the `li`), the previous-link rule (its text is empty), `055718` having plain-text etymology while `026847` holds the items, the model's etymology shape, the linked/similar title positions, multi-div definitions, translation-only examples, and the `053802` category notice.
- Not yet verified by running: nothing here has been run. The parser is untested code described by tests; expect the first run of each task to adjust details.
