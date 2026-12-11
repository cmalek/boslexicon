"""
Collect the stems known to follow the ``ge-`` prefix with a long vowel.

A form printed with its hyphen and a marked first vowel (``ge-āgnian`` in
``data/oe_bt.txt``, ``ge-ágnian`` on the site) shows that ``ge`` + ``ā`` in
that word is the prefix and a long vowel, not the diphthong ``eā``.
:class:`GeStemCollector` reads such forms from a list (one entry's headword,
variants, derived forms and cross-references), and :class:`GePrefixLexicon`
reads them from every headword of the data file.
"""

from __future__ import annotations

import re
import unicodedata
from functools import cached_property
from typing import TYPE_CHECKING

from ..models.ge_prefix import GeStem, GeStemKind
from .folding import fold_text
from .ge_stem_matcher import skeleton

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from pathlib import Path

#: A first vowel that is marked long: a macron (the file) or an acute (the
#: site). Only ``a``, ``o`` and ``æ`` matter, as the site's ``eá``/``eó``.
_MARKED = frozenset("āōǣáóǽĀŌǢÁÓǼ")

#: The same vowels unmarked, for the file's unmarked ``ge-axian``.
_UNMARKED = frozenset("aoAO")

#: A ``ge-`` form: the prefix, a hyphen and one word.
_GE_FORM = re.compile(r"[gG][eE]-([^\W\d_]+)")

#: The first bold headword of a data line and the text after it.
_BOLD = re.compile(r"<B>(.*?)</B>([^<]*)")

#: Separators between the forms of a headword list.
_SEPARATORS = re.compile(r"[,;]\s*")

#: Punctuation around a form.
_AROUND = " .:;?()[]"


class GeStemCollector:
    """
    Read the ``ge-`` + long-vowel stems from a list of printed forms.

    Stateless. A form ``-X`` right after a ``ge-`` form whose stem begins
    with the same letter is the variant ``ge-X`` (``ge-āgnian, -āhnian``).
    """

    def collect(self, forms: Iterable[str]) -> dict[str, GeStem]:
        """
        Collect the stems of forms printed ``ge-`` + a marked long vowel.

        Args:
            forms: Printed forms in order; each may hold several separated
                by commas or semicolons.

        Returns:
            Folded stem to its evidence, first evidence kept.

        """
        stems: dict[str, GeStem] = {}
        for form, kind in self.ge_forms(forms):
            stem = form[3:]
            if stem[0] in _MARKED:
                stems.setdefault(fold_text(stem), GeStem(form=form, kind=kind))
        return stems

    def ge_forms(self, forms: Iterable[str]) -> list[tuple[str, GeStemKind]]:
        """
        List every ``ge-`` form, with variants expanded.

        Args:
            forms: Printed forms in order, as for :meth:`collect`.

        Returns:
            ``(form, kind)`` pairs in NFC: ``marked`` for a form as printed,
            ``variant`` for an expanded ``-X``. The first letter is not
            checked.

        """
        found: list[tuple[str, GeStemKind]] = []
        base: str | None = None
        for raw in forms:
            for part in _SEPARATORS.split(unicodedata.normalize("NFC", raw)):
                form = part.strip(_AROUND)
                if not form:
                    continue
                kind = GeStemKind.MARKED
                if form.startswith("-") and base and len(form) > 1:
                    if fold_text(form[1]) != fold_text(base[0]):
                        continue
                    form, kind = "ge" + form, GeStemKind.VARIANT
                match = _GE_FORM.fullmatch(form)
                base = match.group(1) if match else None
                if match:
                    found.append((form, kind))
        return found


class GePrefixLexicon:
    """
    The ``ge-`` + long-vowel stems of every headword in ``data/oe_bt.txt``.

    Reads the file once, on first use, and never writes it. Besides the
    marked forms, an unmarked ``ge-`` form (``ge-axian``) counts when its
    stem is marked in another headword (``āxian``) and has at least two
    consonants, which leaves out ``ge-an`` and ``ge-orn``.

    Args:
        data_file: The data file.
        collector: Reads stems from a line's forms; a default one when
            ``None``.

    """

    def __init__(
        self, data_file: Path, collector: GeStemCollector | None = None
    ) -> None:
        """
        Hold the file path; nothing is read yet.

        Args:
            data_file: The data file.
            collector: The stem collector, or ``None`` for a default one.

        """
        #: The data file the stems are read from.
        self._data_file = data_file
        #: Reads stems from a headword's forms.
        self._collector = collector or GeStemCollector()

    @cached_property
    def stems(self) -> Mapping[str, GeStem]:
        """
        The stems, read from the file on first use.

        Returns:
            Folded stem to its evidence, marked stems first, then unmarked,
            then variants.

        """
        marked: dict[str, GeStem] = {}
        unmarked: dict[str, GeStem] = {}
        parts: set[str] = set()
        with self._data_file.open(encoding="utf-8") as lines:
            for line in lines:
                bold = _BOLD.search(line)
                if bold is None:
                    continue
                forms = [bold.group(1), bold.group(2)]
                parts.update(self._marked_parts(forms))
                for stem, found in self._collector.collect(forms).items():
                    if stem not in marked or marked[stem].kind is GeStemKind.VARIANT:
                        marked[stem] = found
                for form, _ in self._collector.ge_forms(forms):
                    if form[3] in _UNMARKED:
                        unmarked.setdefault(
                            fold_text(form[3:]),
                            GeStem(form=form, kind=GeStemKind.UNMARKED),
                        )
        accepted = {
            stem: found
            for stem, found in unmarked.items()
            if stem in parts and len(skeleton(stem)) >= 2  # noqa: PLR2004
        }
        return dict(
            sorted(
                (accepted | marked).items(),
                key=lambda item: list(GeStemKind).index(item[1].kind),
            )
        )

    @staticmethod
    def _marked_parts(forms: list[str]) -> set[str]:
        """
        Fold every hyphen-separated part of a line's forms that is marked.

        Args:
            forms: The bold headword list and the text after it.

        Returns:
            The folded parts whose first letter is a marked long vowel, such
            as ``axian`` from ``āxian`` or ``of-āxian``.

        """
        found: set[str] = set()
        for raw in forms:
            for part in _SEPARATORS.split(unicodedata.normalize("NFC", raw)):
                for piece in part.strip(_AROUND).split("-"):
                    if piece and piece[0] in _MARKED:
                        found.add(fold_text(piece))
        return found
