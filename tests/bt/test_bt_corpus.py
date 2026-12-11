"""Tests that run the parser over every cached entry page."""

import hashlib
import json
import sys
import unicodedata
from collections import Counter
from pathlib import Path

import lxml.html
import pytest

from boslexicon.models.bt_entry import BTEntry, BTSense
from boslexicon.services.bt_parser import (
    IGNORED_CLASSES,
    MAPPED_CLASSES,
    BTEntryParser,
)

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "reconcile" / "cache"
GOLDEN = Path(__file__).parent / "fixtures" / "region_hashes.json"
#: Labelled senses across the 494 cached pages (recount of 10 December 2026).
EXPECTED_SENSES = 3955

pytestmark = pytest.mark.skipif(
    not CACHE.is_dir(), reason="reconcile/cache/ is not present"
)


def test_regions_match_golden_hashes() -> None:
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    parser = BTEntryParser()
    for page in sorted(CACHE.glob("*.html")):
        if page.stem not in golden:
            continue  # fetched after the golden capture
        regions = parser.regions(page.read_text(encoding="utf-8"))
        expected = golden[page.stem]
        if expected is None:
            assert regions is None, page.stem
        else:
            assert regions is not None, page.stem
            parts = [regions.preview, regions.examples, regions.search]
            joined = "\x00".join(parts)
            assert hashlib.sha256(joined.encode()).hexdigest() == expected, page.stem


#: XPath for the elements whose subtrees the parser reads.
REGION_ROOTS = (
    "//h1[contains(@class,'btd--entry-headword')]",
    "//ul[contains(@class,'btd--entry-word-categories')]",
    "//section[contains(@class,'btd--entry-body')]",
    "//section[contains(@class,'btd--entry-grammar-box')]",
    "//section[contains(@class,'btd--entry-etymology')]",
    "//section[contains(@class,'btd--entry-derived-forms')]",
    "//section[contains(@class,'btd--entry-linked')]",
    "//section[contains(@class,'btd--entry-information')]",
    "//div[contains(@class,'btd--entry-navigation')]",
    "//a[contains(@class,'btd--entry-database-link')]",
    "//a[contains(@class,'btd--link')]/ancestor::section[1]",
)


def _pages() -> list[tuple[str, str]]:
    return [
        (p.stem, p.read_text(encoding="utf-8")) for p in sorted(CACHE.glob("*.html"))
    ]


def _known_pages() -> list[tuple[str, str]]:
    """Pages that were in the cache when the golden hashes were captured."""
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    return [(stem, doc) for stem, doc in _pages() if stem in golden]


def _count(senses: list[BTSense]) -> int:
    return sum((s.label != "") + _count(s.children) for s in senses)


def test_every_cached_page_parses() -> None:
    parser = BTEntryParser()
    total = sum(_count(parser.parse(doc, stem).senses) for stem, doc in _known_pages())
    assert total == EXPECTED_SENSES


def test_no_unlisted_classes() -> None:
    unseen: dict[str, str] = {}
    known = MAPPED_CLASSES | IGNORED_CLASSES
    for stem, doc in _pages():
        root = lxml.html.fromstring(doc)
        for xpath in REGION_ROOTS:
            for region in root.xpath(xpath):
                for element in region.iter():
                    if not isinstance(element.tag, str):
                        continue
                    for token in (element.get("class") or "").split():
                        if token.startswith("btd--") and token not in known:
                            unseen.setdefault(token, stem)
    assert unseen == {}


def test_no_warnings_on_cached_pages() -> None:
    parser = BTEntryParser()
    seen: dict[str, str] = {}
    for stem, doc in _pages():
        for warning in parser.parse(doc, stem).warnings:
            seen.setdefault(warning, stem)
    assert seen == {}


def _unmarked(word: str) -> str:
    """
    Strip the combining marks from a word, keeping its letters and case.

    The model spells Old English with macrons where the page has acutes, so
    the lost-words test compares words with their marks removed. A lost,
    split or altered word still shows up; an acute turned into a macron does
    not.
    """
    decomposed = unicodedata.normalize("NFD", word)
    kept = "".join(c for c in decomposed if not unicodedata.combining(c))
    return unicodedata.normalize("NFC", kept)


def _model_words(entry: BTEntry) -> Counter[str]:
    texts = [entry.preface or ""]

    def walk(sense: BTSense) -> None:
        texts.extend(i.text for i in sense.definition + sense.trailing)
        for example in sense.examples:
            texts.extend(i.text for i in example.original)
            texts.append(example.translation or "")
            texts.extend(example.references)
        for child in sense.children:
            walk(child)

    for sense in entry.senses:
        walk(sense)
    return Counter(_unmarked(w) for w in " ".join(texts).split())


def test_no_body_words_are_lost() -> None:
    skip = (
        "[not(ancestor::a[contains(@class,'btd--entry-examples-button')])"
        " and not(ancestor::svg)"
        " and not(ancestor::div[contains(@class,'btd--entry-section-title')])]"
    )
    lost: dict[str, Counter[str]] = {}
    for stem, doc in _pages():
        entry = BTEntryParser().parse(doc, stem)
        wrappers = lxml.html.fromstring(doc).xpath(
            "//section[contains(@class,'btd--entry-body')]/div[not(@class)]"
        )
        if not wrappers:  # linked-entries-only body (such as 000136)
            assert entry.senses == [], stem
            continue
        texts = wrappers[0].xpath(f".//text(){skip}")
        words = Counter(_unmarked(w) for t in texts for w in t.split())
        missing = words - _model_words(entry)
        missing = Counter(
            {w: n for w, n in missing.items() if any(c.isalnum() for c in w)}
        )
        if missing:
            lost[stem] = missing
    assert lost == {}


def test_pages_fetched_after_the_golden_capture_do_not_break_the_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixtures = Path(__file__).parent / "fixtures"
    (tmp_path / "000465.html").write_text(
        (fixtures / "000465.html").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (tmp_path / "999999.html").write_text(
        (fixtures / "048274.html").read_text(encoding="utf-8"), encoding="utf-8"
    )
    monkeypatch.setattr(sys.modules[__name__], "CACHE", tmp_path)
    test_regions_match_golden_hashes()
    assert [stem for stem, _ in _known_pages()] == ["000465"]
