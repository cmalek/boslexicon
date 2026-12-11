"""
Language names as Bosworth-Toller's list of abbreviations prints them.

Some records of the list describe no work but a language (``Icel.`` is
``Icelandic; the forms are taken from ...``). :data:`LANGUAGE_NAMES` maps the
names those records begin with to the language of the forms cited under
them. Both the abbreviation index (which labels are foreign languages) and
the source-language classifier (which records are language names) read it.
"""

from __future__ import annotations

import re

from ..models.abbreviation import SourceLanguage

#: A language name at the start of a record's text, then the language it
#: names. Longer names come first so ``Old High German`` is not read as
#: ``German``. Built from the records of the list that are language names.
LANGUAGE_NAMES: tuple[tuple[re.Pattern[str], SourceLanguage], ...] = (
    (re.compile(r"Old High German\b"), SourceLanguage.OHG),
    (re.compile(r"Old Low German\b"), SourceLanguage.OTHER_GERMANIC),
    (re.compile(r"Old Frisian\b"), SourceLanguage.OTHER_GERMANIC),
    (re.compile(r"Old Saxon\b"), SourceLanguage.OSAX),
    (re.compile(r"Old Norse\b"), SourceLanguage.ON),
    (re.compile(r"Icelandic\b"), SourceLanguage.ON),
    (re.compile(r"Gothic\b"), SourceLanguage.GOTH),
    (re.compile(r"Scottish\b"), SourceLanguage.OTHER),
    (re.compile(r"West-Saxon\b"), SourceLanguage.OE),
)

#: What may follow a language name for the record to be only a name: the
#: end of the text or ``;``, ``,`` or ``.`` and the source of the forms.
_NAME_END = re.compile(r"\s*(?:[;,.]|$)")


def language_name(text: str) -> SourceLanguage | None:
    """
    Read a record's text as a language name.

    Args:
        text: A record's unescaped text, such as ``Icelandic; the forms ...``.

    Returns:
        The language named, or ``None`` when the text does not begin with a
        language name followed by punctuation or the end.

    """
    stripped = text.strip()
    for pattern, language in LANGUAGE_NAMES:
        match = pattern.match(stripped)
        if match and _NAME_END.match(stripped, match.end()):
            return language
    return None
