"""Tests for building the lexicon services from settings."""

from __future__ import annotations

import json
from pathlib import Path

from boslexicon.services.lexicon_resources import REPOSITORY_ROOT, LexiconResources
from boslexicon.settings import Settings


def test_relative_setting_is_read_from_repository_root() -> None:
    resources = LexiconResources(Settings())
    assert resources.abbreviations_file == (
        REPOSITORY_ROOT / "data" / "bosworth_and_toller_abbreviations.json"
    )
    assert (
        resources.languages_file == REPOSITORY_ROOT / "data/abbreviation_languages.json"
    )


def test_absolute_setting_is_kept() -> None:
    assert LexiconResources.resolve("/x/y.json") == Path("/x/y.json")


def test_services_are_built_once(tmp_path: Path) -> None:
    path = tmp_path / "a.json"
    path.write_text(json.dumps([{"heading": "Orm.", "text": "The Ormulum."}]))
    resources = LexiconResources(
        Settings(), abbreviations_file=path, languages_file=tmp_path / "none.json"
    )
    assert resources.abbreviations is resources.abbreviations
    assert resources.source_languages.index is resources.abbreviations


def test_entry_parser_reads_ge_stems_from_the_data_file(tmp_path: Path) -> None:
    data_file = tmp_path / "oe_bt.txt"
    data_file.write_text("x@<B>ge-āhnian,</B> To own@x\n", encoding="utf-8")
    resources = LexiconResources(Settings())
    parser = resources.entry_parser(data_file)
    assert parser._ge_lexicon is not None
    assert "ahnian" in parser._ge_lexicon.stems
    assert resources.entry_parser()._ge_lexicon is None


def test_entry_parser_logs_override_warnings(tmp_path: Path, caplog) -> None:
    path = tmp_path / "a.json"
    path.write_text(json.dumps([{"heading": "Orm.", "text": "The Ormulum."}]))
    languages = tmp_path / "languages.json"
    languages.write_text(json.dumps({"Nope.": "oe"}))
    resources = LexiconResources(
        Settings(), abbreviations_file=path, languages_file=languages
    )
    with caplog.at_level("WARNING"):
        resources.entry_parser()
    assert [r.getMessage() for r in caplog.records if "Nope." in r.getMessage()]
