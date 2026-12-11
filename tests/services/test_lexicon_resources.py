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
