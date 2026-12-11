"""
Keyword rules for the language of the works Bosworth-Toller cites.

The rules read a record's description and decide the language of the texts
the abbreviation cites, never the language the description is written in
(many are German). They were built by reading every record of
``data/bosworth_and_toller_abbreviations.json``. :class:`KeywordRules`
applies them in tiers: the first tier with a match decides, and a strong
match of another language in any tier lowers the confidence.

Two readings of the data are deliberate. ``Old English`` alone (``An Old
English Miscellany``, ``Old English Homilies``) and German ``altenglisch``
meant early Middle English to the 19th-century editors, so they count as
weak Middle English evidence; only ``Old English version``, ``Old-English``
and ``Oldest English`` count as Old English. And ``E.E.T.S.`` counts as
Middle English only when nothing marks the work as Anglo-Saxon, because the
society printed both.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from ..models.abbreviation import SourceLanguage

#: Shorthand for the Old English language value in the rule tables.
OE = SourceLanguage.OE
#: Shorthand for the Middle English language value in the rule tables.
ME = SourceLanguage.ME


@dataclass(frozen=True)
class KeywordRule:
    """
    One keyword pattern and the language it is evidence for.

    Args:
        name: A short name for the evidence list.
        pattern: The pattern searched for.
        language: The language a match is evidence for.
        conflicts: Whether a match lowers the confidence of a verdict for
            another language. Publisher and editor rules do not.

    """

    #: A short name for the evidence list.
    name: str
    #: The pattern searched for.
    pattern: re.Pattern[str]
    #: The language a match is evidence for.
    language: SourceLanguage
    #: Whether a match lowers the confidence of a verdict for another
    #: language.
    conflicts: bool = True


def _rule(
    name: str,
    pattern: str,
    language: SourceLanguage,
    *,
    flags: int = 0,
    conflicts: bool = True,
) -> KeywordRule:
    """
    Build a rule from a pattern string.

    Args:
        name: The evidence name.
        pattern: The regular expression.
        language: The language a match is evidence for.

    Keyword Args:
        flags: Regular expression flags.
        conflicts: Whether a match lowers the confidence of other verdicts.

    Returns:
        The rule.

    """
    return KeywordRule(name, re.compile(pattern, flags), language, conflicts)


#: Shorthand for case-insensitive matching in the rule tables.
_I = re.IGNORECASE

#: Ælfric as the author (not the Ælfric Society, a publisher): Old English.
AUTHOR_RULES: tuple[KeywordRule, ...] = (
    _rule("Ælfric", r"Ælfric(?:'s|o|i)?\b(?! Society)", OE),
)

#: Journals, series and reference works. Searched only in the first two
#: clauses of the description (its title), because descriptions of texts
#: often mention where else they are printed.
REFERENCE_RULES: tuple[KeywordRule, ...] = tuple(
    _rule(name, pattern, SourceLanguage.NOT_A_TEXT, flags=flags, conflicts=False)
    for name, pattern, flags in (
        (
            "dictionary",
            (
                r"(?<!the )(?<!Grein's )Dictionar|\bDict\.|Lexicon|W[öo]rterbuch"
                r"|Sprachschatz|Catholicon|Promptorium|Etymologicum"
            ),
            _I,
        ),
        ("vocabulary", r"Vocabularium|Vocabulorum|Thesaurus", _I),
        ("grammar", r"Grammati[kc]|\bgrammar\b", _I),
        ("glossary (reference)", r"\bGlossar\b|Glossary of words", 0),
        (
            "journal",
            r"^(?:(?!\bin\b).)*?(?:Zeitschrift|Studien|Beiträge|Language Notes)",
            0,
        ),
        ("catalogue", r"\bCatalogue\b", 0),
        ("series", r"^The publications of the|Dialect Society", _I),
        ("dialect study", r"dialect of Mid-Yorkshire|Kenticisms", _I),
        ("study", r"\bA History of\b|Commonwealth|Village Community|\bstudy\b", 0),
        ("study", r"Saxons in England", 0),
        ("study", r"Antiquities|Literature\b|Biographia|treatise on the", 0),
        ("study", r"Mythologie|Rechtsalterth|Geschichte der|Ortsnamen", 0),
        ("study", r"Commentatio|Untersuchung|dissertatio|Komposition und", _I),
        ("study", r"^The first edition of", 0),
    )
)

#: Texts in another early Germanic language, named by their title.
SPECIFIC_RULES: tuple[KeywordRule, ...] = (
    _rule("Old Saxon", r"H[eé]liand|Old Saxon", SourceLanguage.OSAX),
    _rule(
        "Old High German",
        r"Otfrid|Tatian|Notker|\bKero\b|Alemannic",
        SourceLanguage.OHG,
    ),
    _rule("Old Norse", r"\bSaga\b|\bEdda\b|Old Norse", SourceLanguage.ON),
    _rule("Gothic", r"Ulfilas", SourceLanguage.GOTH),
    _rule("Frisian", r"Friesian poet", SourceLanguage.OTHER_GERMANIC),
)

#: Positive evidence of an Anglo-Saxon work.
OE_RULES: tuple[KeywordRule, ...] = (
    _rule(
        "Anglo-Saxon",
        r"Anglo-? ?Saxon|Angels[aä]chs|Anglosax|(?<!Old )\bSaxon|\bAnglice\b",
        OE,
        flags=_I,
    ),
    _rule(
        "Old English version",
        r"Old[- ]English version|Old-English|Oldest English",
        OE,
        flags=_I,
    ),
    _rule("Exeter Book", r"Codex Exoniensis|Exeter|\bExon\b", OE),
    _rule("Vercelli Book", r"Codex Vercellen|Vercelli", OE),
    _rule("Thwaites' Heptateuch", r"Heptateuch|Thw\. Hept", OE),
    _rule("Cædmon", r"C(?:æ|ae)dmon", OE),
    _rule("Alfred", r"\bAlfred|Ælfred|Aluredo", OE),
    _rule("Chronicle", r"\bthe Chronicle\b", OE),
    _rule(
        "gloss",
        r"\bgloss(?:es|ary|aries)?\b|\bGlossen\b|\bGlossae\b|interlinear|Vocabularies",
        OE,
        flags=_I,
    ),
    _rule("charters", r"\bcharters?\b|Diplomat|Cartularium|Chartularium", OE, flags=_I),
    _rule(
        "laws",
        r"\bLaws? (?:of|and)\b|\bthe Laws\b|\bLeges\b|Gesetze der Angelsachsen",
        OE,
    ),
    _rule("Leechdoms", r"Leechdoms|Lchdm|Herbarium", OE),
    # An E.E.T.S. volume of an Old English text: Morris's Legends of the Holy
    # Rood prints the Old English history of the Rood-tree.
    _rule("Old English E.E.T.S. text", r"Holy Rood", OE),
    _rule(
        "Old English text",
        r"Blickling|Wulfstan|Lindisfarne|Rushworth|Dunelmensis|Lambeth Psalter",
        OE,
    ),
    _rule("Grein's list of poems", r"contractions used in Grein", OE),
    _rule("Kentish glosses", r"Kentische Glossen", OE),
    _rule(
        "Old English poem",
        r"Beowulf|Byrhtnoth|Maldon|Finn(?:e)?sburg|\bJudith\b|Menologium|Waldere"
        r"|St\. Andrew|Guthlac|Ph[oö]e?nix|Cynewulf|Azarias|Versus gnomici"
        r"|Salomo(?:n)? (?:und|and) Saturn|Runenlied|Runic poem|Riddles"
        r"|Hymnen und Gebete|Vídsíð|Widsith|\bWanderer\b|\bAndreas\b|\bElene\b",
        OE,
    ),
)

#: Positive evidence of a Middle English work.
ME_RULES: tuple[KeywordRule, ...] = (
    _rule("Middle English", r"Middle English", ME),
    _rule(
        "E.E.T.S.",
        r"E\. ?E\. ?T\. ?S\.|Early English Text Society",
        ME,
        conflicts=False,
    ),
    _rule("Early English", r"\bEarly English\b(?! Text)", ME, conflicts=False),
    _rule("Harley 2253", r"H[aä]rl\.? 2253", ME),
    _rule(
        "Middle English work",
        r"Ancren Riwle|Ayenbite|Ormulum|La(?:ȝ|3|y)amon|Chaucer|Wycl?iff?e?\b|Wyclif"
        r"|Piers|Plowman|Ploughman|Gower|Romances?\b|Cursor Mundi|Robert of"
        r"|Robert Manning|Langtoft|Rolle\b|Hampole|Trevisa|Maundeville|Havelok|Gawayne"
        r"|Morte Arthure|Arthour|King Horn|Story of Genesis and Exodus"
        r"|Owl and the Nightingale|Hali Meidenhad|Liflade|Seinte|Saint Katherine"
        r"|Minot|Myrc|Shoreham|Political Songs|Religious Songs|Lyric Poetry"
        r"|Political, Religious|English Gilds|Alliterative|Metrical Homilies"
        r"|Castel off Love|Pricke of Conscience|Husbondrie|Partenay|Gamelin"
        r"|Ferumbras|Beves|Floriz|Octovian|Alisaunder|Amis and Amiloun"
        r"|Richard Coer|Gregorlegende|Altenglische Legenden|Proclamation of Henry"
        r"|Destruction of Troy|Richard the Redeles|Joseph of Arimathie"
        r"|Chronicon Vilodunense",
        ME,
    ),
)

#: Texts in Latin, and English works later than Middle English.
OTHER_RULES: tuple[KeywordRule, ...] = (
    _rule(
        "Latin work",
        r"\bLatin Poems\b|\bOpera\b|Chronicon Monasterii",
        SourceLanguage.LAT,
    ),
    _rule(
        "Early Modern English", r"Tyndal|Apocryphal New Testament", SourceLanguage.OTHER
    ),
)

#: Weak evidence: decides only when no tier above matched, at low confidence.
WEAK_RULES: tuple[KeywordRule, ...] = (
    _rule(
        "Old English (= early Middle English)", r"\bOld English\b", ME, conflicts=False
    ),
    _rule("altenglisch", r"[Aa]ltenglisch", ME, conflicts=False),
    _rule("Gospel", r"Gospel of St\.", OE, conflicts=False),
    _rule("psalter", r"Psalter|Psalms|psalm\b", OE, conflicts=False),
    _rule("editor of Anglo-Saxon texts", r"Thorpe|Kemble|Grein", OE, conflicts=False),
)

#: The tiers in order, with the part of the description each searches.
TIERS: tuple[tuple[str, tuple[KeywordRule, ...], Literal["title", "all"]], ...] = (
    ("author", AUTHOR_RULES, "all"),
    ("reference work", REFERENCE_RULES, "title"),
    ("other Germanic", SPECIFIC_RULES, "all"),
    ("Old English", OE_RULES, "all"),
    ("Middle English", ME_RULES, "all"),
    ("other", OTHER_RULES, "all"),
    ("weak", WEAK_RULES, "all"),
)

#: A first clause this short is a name (``Anglia``) and the title goes on.
_SHORT_TITLE_WORDS = 2

#: Where a description's clauses end, for finding its title.
_CLAUSE_BREAK = re.compile(r"[,.;:](?:\s|$)")


@dataclass(frozen=True)
class RuleOutcome:
    """
    What the keyword rules decided for one description.

    Args:
        language: The language decided.
        evidence: The matches, as ``tier: rule ('text')``.
        confidence: ``low`` for a weak decision or conflicting evidence.

    """

    #: The language decided.
    language: SourceLanguage
    #: The matches, as ``tier: rule ('text')``.
    evidence: tuple[str, ...]
    #: ``low`` for a weak decision or conflicting evidence.
    confidence: Literal["high", "low"]


class KeywordRules:
    """
    Decide a work's language from keywords in its description.

    Stateless: one instance can be shared.

    """

    def decide(self, text: str) -> RuleOutcome | None:
        """
        Apply the tiers to a description.

        Args:
            text: A record's unescaped description.

        Returns:
            The outcome of the first tier with a match, or ``None`` when no
            rule matches.

        """
        title = self.title(text)
        hits: list[tuple[str, KeywordRule, str]] = []
        for tier, rules, scope in TIERS:
            target = title if scope == "title" else text
            for rule in rules:
                match = rule.pattern.search(target)
                if match:
                    hits.append((tier, rule, match.group()))
        if not hits:
            return None
        tier, decider, _ = hits[0]
        decided = [h for h in hits if h[0] == tier]
        conflicts = {
            rule.language
            for t, rule, _ in hits
            if rule.conflicts and t != "weak" and rule.language is not decider.language
        }
        low = tier == "weak" or bool(conflicts)
        evidence = tuple(f"{t}: {r.name} ({m!r})" for t, r, m in decided)
        evidence += tuple(
            f"conflict: {r.name} ({m!r})"
            for t, r, m in hits
            if r.language in conflicts and r.conflicts and t != "weak"
        )
        return RuleOutcome(decider.language, evidence, "low" if low else "high")

    @staticmethod
    def title(text: str) -> str:
        """
        Cut a description down to its title.

        Args:
            text: A record's description.

        Returns:
            The text up to the end of its first clause, or of its second when
            the first has at most two words (``Anglia, Zeitschrift ...``).

        """
        ends = [m.start() for m in _CLAUSE_BREAK.finditer(text)] + [len(text)]
        first = text[: ends[0]]
        if len(first.split()) <= _SHORT_TITLE_WORDS and len(ends) > 1:
            return text[: ends[1]]
        return first
