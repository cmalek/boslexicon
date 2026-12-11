"""
Build the read-only lexicon services from the settings.

The abbreviations list, its source-language classifier and the parser that
uses them read files the :class:`~boslexicon.settings.Settings` name.
:class:`LexiconResources` resolves those paths (a relative path is read from
the repository root, as the setting descriptions say) and builds each
service once.
"""

from __future__ import annotations

import logging
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING

from .abbreviation_index import AbbreviationIndex
from .bt_parser import BTEntryParser
from .ge_prefix_lexicon import GePrefixLexicon
from .source_language import SourceLanguageClassifier

#: Where the override warnings of a parser's classifier are logged.
logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from ..settings import Settings

#: The repository root: ``boslexicon/services/`` is two levels below it.
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


class LexiconResources:
    """
    The lexicon services one command uses, built lazily from settings.

    Args:
        settings: The application settings.

    Keyword Args:
        abbreviations_file: Overrides the ``abbreviations_file`` setting.
        languages_file: Overrides the ``abbreviation_languages_file``
            setting.

    """

    def __init__(
        self,
        settings: Settings,
        *,
        abbreviations_file: Path | None = None,
        languages_file: Path | None = None,
    ) -> None:
        """
        Resolve the file paths.

        Args:
            settings: The application settings.

        Keyword Args:
            abbreviations_file: Overrides the abbreviations setting.
            languages_file: Overrides the language-overrides setting.

        """
        #: The abbreviations list JSON file.
        self.abbreviations_file = abbreviations_file or self.resolve(
            settings.abbreviations_file
        )
        #: The source-language overrides JSON file.
        self.languages_file = languages_file or self.resolve(
            settings.abbreviation_languages_file
        )

    @staticmethod
    def resolve(path: str) -> Path:
        """
        Resolve a path setting.

        Args:
            path: The setting's value.

        Returns:
            `path` itself when absolute, else `path` under the repository
            root.

        """
        candidate = Path(path)
        return candidate if candidate.is_absolute() else REPOSITORY_ROOT / candidate

    @cached_property
    def abbreviations(self) -> AbbreviationIndex:
        """
        The loaded abbreviations list.

        Returns:
            The index, loaded on first use.

        """
        return AbbreviationIndex(self.abbreviations_file)

    @cached_property
    def source_languages(self) -> SourceLanguageClassifier:
        """
        The source-language classifier over the abbreviations list.

        Returns:
            The classifier, built on first use with the overrides file.

        """
        return SourceLanguageClassifier(self.abbreviations, self.languages_file)

    def entry_parser(self, data_file: Path | None = None) -> BTEntryParser:
        """
        Build an entry parser that uses the abbreviation services.

        Args:
            data_file: The dictionary text file whose ``ge-`` + long-vowel
                headwords tell the prefix from a diphthong, or ``None`` to
                use only each entry's own forms.

        Returns:
            A parser that converts an untagged example only when nothing in
            its text marks it as not Old English, and reads ``ge`` + ``á``
            with the stems of `data_file`.

        Raises:
            LexiconDataError: A lexicon data file is missing or malformed.

        Side Effects:
            Logs each warning of the source-language classifier (such as an
            override that matches no heading) once.

        """
        for warning in self.source_languages.warnings:
            logger.warning(warning)
        return BTEntryParser(
            abbreviations=self.abbreviations,
            source_languages=self.source_languages,
            ge_lexicon=GePrefixLexicon(data_file) if data_file else None,
        )
