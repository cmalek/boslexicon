"""
Tests for :mod:`boslexicon.reconcile.query`.

These exercise the examples in
``doc/source/adr/0002-resolve-flags-by-a-main-run-and-a-manual-fix-ledger.rst``
and the matching steps of the implementation plan. A tiny, made-up set of
opening tokens stands in for ``data/oe_bt.txt``; the unit tests never read
the real file.
"""

import pytest

from boslexicon.reconcile.query import (
    Query,
    choose_query,
    is_marked,
    normalize_candidate,
    select_field,
    to_acute,
)

#: A tiny key list, standing in for the opening tokens of ``data/oe_bt.txt``.
KEYS = {
    "abilgan",
    "folgian",
    "helan",
    "bisceop",
    "werian",
    # Present so a test can show that a key being a *prefix* of a candidate
    # does not mark it: "grafan" must not be marked just because "graf" is
    # a key.
    "graf",
}


class TestNormalizeCandidate:
    """``normalize_candidate`` strips hyphens and macrons, then lowercases."""

    def test_strips_macron_and_hyphen_and_lowercases(self):
        assert normalize_candidate("ā-bilgan") == "abilgan"


class TestIsMarked:
    """``is_marked`` decides whether a candidate word is Old English."""

    def test_abilgan_matches_candidate_a_bilgan(self):
        # The printed headword carries a macron and a hyphen; stripping
        # both and lowercasing it reaches the opening token "abilgan".
        assert is_marked("ā-bilgan", KEYS) is True

    def test_folgode_is_marked_via_folgian_opening_token(self):
        # "-ode" is rewritten to "-ian": folg + ian == folgian.
        assert is_marked("folgode", KEYS) is True

    def test_helende_is_marked_via_helan_opening_token(self):
        # "-ende" is rewritten to "-an": hel + an == helan.
        assert is_marked("Helende", KEYS) is True

    def test_bisceopum_is_marked_via_bisceop_opening_token(self):
        # "-um" is a bare stem ending: bisceop + "" == bisceop.
        assert is_marked("bisceopum", KEYS) is True

    def test_werod_is_not_marked_bare_od_is_not_an_ending(self):
        # Only "-ode" is an ending; bare "-od" is not, so "werod" does not
        # reach "werian" even though it is the only relevant key.
        assert is_marked("werod", KEYS) is False

    def test_grafan_is_not_marked_graf_is_only_a_prefix(self):
        # "-an" is deliberately not one of the recognized endings, and a
        # key being a prefix of the candidate is not a match.
        assert is_marked("grafan", KEYS) is False

    def test_anne_is_tried_before_ne(self):
        # Stripping "-anne" and rewriting to "-an" must win over stripping
        # the shorter "-ne", which would leave the wrong stem.
        assert is_marked("tellanne", {"tellan"}) is True
        assert is_marked("tellanne", {"tellann"}) is False

    def test_special_characters_mark_without_any_key(self):
        for word in ("ðēod", "þing", "ȝear", "æt", "sōna"):
            assert is_marked(word, set()) is True

    def test_plain_editorial_word_is_not_marked(self):
        assert is_marked("passage", KEYS) is False

    def test_exact_headword_match_does_not_mark_without_an_ending(self):
        # ADR 0002, rejected options: marking a word just because it is an
        # exact headword was rejected. An ending is required.
        assert is_marked("cennan", {"cennan"}) is False
        assert is_marked("grindan", {"grindan"}) is False

    def test_only_the_longest_matching_ending_is_tried(self):
        # "fremenne" ends with both "enne" (4 letters) and "ne" (2
        # letters). The longest is "enne", which strips and rewrites to
        # "freman". When "freman" is not a key, the word is not marked by
        # falling through to the shorter "ne", which would otherwise
        # wrongly reach "fremen".
        assert is_marked("fremenne", {"fremen"}) is False
        # When the longest ending's stem *is* the key, the word is marked.
        assert is_marked("fremenne", {"freman"}) is True


class TestToAcute:
    """``to_acute`` converts macrons to acutes; ``ð``/``þ`` are untouched."""

    def test_minum_is_the_query_form_of_minum(self):
        assert to_acute("mīnum") == "mínum"

    def test_capital_macron_is_converted(self):
        assert to_acute("Āc") == "Ác"

    def test_eth_is_not_folded_to_thorn(self):
        result = to_acute("ðonne")
        assert result == "ðonne"
        assert "þ" not in result

    def test_ash_without_macron_is_unchanged(self):
        # Only the macron vowel ǣ converts (to ǽ); plain æ has no acute
        # form here and stays as it is.
        assert to_acute("þæt") == "þæt"

    def test_macron_ash_converts(self):
        assert to_acute("ǣc") == "ǽc"

    @pytest.mark.parametrize(
        ("macron", "site"),
        [
            ("hēafod", "heáfod"),
            ("hīo", "hió"),
            ("sēon", "seón"),
            ("hīe", "hié"),
            ("Ēadgar", "Eádgar"),
            ("Īo", "Ió"),
            ("ĒAC", "EÁC"),
            ("ēO", "eÓ"),
        ],
    )
    def test_long_diphthongs_take_the_acute_on_the_second_vowel(
        self, macron, site
    ):
        # The site writes eá, ió, eó and ié, not éa, íó, éo and íe.
        assert to_acute(macron) == site

    def test_other_macron_vowels_still_take_the_acute_where_they_stand(self):
        assert to_acute("ēce") == "éce"
        assert to_acute("cwīðan") == "cwíðan"
        assert to_acute("ān-līpig") == "án-lípig"
        assert to_acute("hēr") == "hér"

    def test_a_site_diphthong_spelling_is_unchanged(self):
        assert to_acute("heáfod") == "heáfod"


class TestSelectField:
    """``examples`` unless a ``<B>`` sits between the nearest ``:--`` and the flag."""

    def test_no_bold_between_colon_dash_and_flag_is_examples(self):
        line = "foo :-- bar UNCERTAIN baz"
        assert select_field(line, line.index("UNCERTAIN")) == "examples"

    def test_bold_between_colon_dash_and_flag_is_fulltext(self):
        line = "foo :-- <B>bar</B> UNCERTAIN baz"
        assert select_field(line, line.index("UNCERTAIN")) == "fulltext"

    def test_no_colon_dash_at_all_is_fulltext(self):
        line = "foo bar UNCERTAIN baz"
        assert select_field(line, line.index("UNCERTAIN")) == "fulltext"


class TestChooseQuery:
    """``choose_query`` picks the window, marks words, ranks, and pairs."""

    def test_two_marked_words_outrank_longer_editorial_words(self):
        # This is the line 250 example from the ADR: the two-character
        # marked words "ǣc" and "āc" are chosen, not the longer editorial
        # English "passage" and "given".
        line = (
            "<B>āc</B>. <I>Take here the passage given under</I> ǣc "
            "UNCERTAIN <I>and add: dat.</I> ǣc (āc)"
        )
        query = choose_query(line, line.index("UNCERTAIN"), KEYS)

        assert query is not None
        assert set(query.words) == {"ǣc", "āc"}
        assert "passage" not in query.words
        assert "given" not in query.words

    def test_two_marked_words_of_at_least_four_letters(self):
        line = "þunresdæg ofer mōna UNCERTAIN bar"
        query = choose_query(line, line.index("UNCERTAIN"), KEYS)

        assert query is not None
        assert set(query.words) == {"þunresdæg", "mōna"}
        # þunresdæg has no macron, so it is sent unchanged; mōna's macron
        # becomes an acute.
        assert set(query.acute_words) == {"þunresdæg", "móna"}

    def test_long_diphthongs_are_sent_in_the_sites_spelling(self):
        line = "hēafod ēadig UNCERTAIN bar"
        query = choose_query(line, line.index("UNCERTAIN"), KEYS)

        assert query is not None
        assert set(query.words) == {"hēafod", "ēadig"}
        assert set(query.acute_words) == {"heáfod", "eádig"}

    def test_one_marked_word_pairs_with_longest_other_word(self):
        # "þing" is the only marked word. It must be kept and paired with
        # the single longest other word ("extraordinarily"), not with the
        # two longer editorial words searched together.
        line = "the extraordinarily passage UNCERTAIN þing hider"
        query = choose_query(line, line.index("UNCERTAIN"), KEYS)

        assert query is not None
        assert set(query.words) == {"þing", "extraordinarily"}
        assert "passage" not in query.words

    def test_marked_word_outside_the_window_is_not_chosen(self):
        # "þunresdæg" is marked but more than 60 characters from the flag,
        # so it is not a candidate at all, however long it is.
        far_marked_word = "þunresdæg"
        padding = "." * 70
        line = f"{far_marked_word}{padding} deorc UNCERTAIN wulf"
        flag_at = line.index("UNCERTAIN")

        assert flag_at - len(far_marked_word) > 60

        query = choose_query(line, flag_at, KEYS)

        assert query is not None
        assert far_marked_word not in query.words
        assert set(query.words) == {"deorc", "wulf"}

    def test_glued_flag_still_yields_the_right_hand_word(self):
        # The flag's own characters are not a word, and a letter glued
        # directly to the flag is still inside the right-hand window.
        line = "foo UNCERTAINdeorc bar"
        query = choose_query(line, line.index("UNCERTAIN"), KEYS)

        assert query is not None
        assert query.words == ("deorc",)
        for word in query.words:
            assert "UNCERTAIN" not in word

    def test_glued_flag_does_not_swallow_a_following_capital_letter(self):
        # The flag is exactly "UNCERTAIN". The following "H" is not part
        # of it, even though it is uppercase too, so the right-hand word
        # is "Hēr", not "ēr".
        line = "foo UNCERTAINHēr bar"
        query = choose_query(line, line.index("UNCERTAIN"), KEYS)

        assert query is not None
        assert "Hēr" in query.words
        assert "ēr" not in query.words
        assert "Hér" in query.acute_words

    def test_hyphen_before_the_flag_is_not_glued_to_the_prior_word(self):
        # The character right after the hyphen is the first character of
        # the flag, not a letter continuing the word, so "word-" must not
        # become a candidate.
        line = "word-UNCERTAIN nextword"
        query = choose_query(line, line.index("UNCERTAIN"), KEYS)

        assert query is not None
        assert "word-" not in query.words
        assert "word" in query.words

    def test_unrecognized_flag_raises_value_error(self):
        line = "foo BOGUSFLAG bar"
        with pytest.raises(ValueError):
            choose_query(line, line.index("BOGUSFLAG"), KEYS)

    def test_no_usable_word_returns_none(self):
        line = "x y UNCERTAIN z w"
        query = choose_query(line, line.index("UNCERTAIN"), KEYS)
        assert query is None

    def test_result_is_a_query(self):
        line = "the extraordinarily passage UNCERTAIN þing hider"
        query = choose_query(line, line.index("UNCERTAIN"), KEYS)
        assert isinstance(query, Query)
