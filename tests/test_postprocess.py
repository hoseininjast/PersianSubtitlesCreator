from __future__ import annotations

from persian_subtitles_creator.postprocess import (
    ZWNJ,
    clean_text,
    normalize_characters,
    normalize_punctuation,
    remove_hallucination_loops,
)


def test_normalizes_arabic_yeh_and_kaf() -> None:
    assert normalize_characters("يكي كتاب") == "یکی کتاب"


def test_normalizes_ascii_and_arabic_indic_digits_to_persian() -> None:
    assert normalize_characters("سال 1403 و ١٤٠٤") == "سال ۱۴۰۳ و ۱۴۰۴"


def test_can_keep_latin_digits() -> None:
    assert normalize_characters("نسخه ۱۲ و 12", digit_style="latin") == "نسخه 12 و 12"


def test_normalizes_persian_punctuation_spacing() -> None:
    assert normalize_punctuation("سلام,خوبي؟  بله;") == "سلام، خوبي؟ بله؛"


def test_fixes_conservative_zwnj_patterns() -> None:
    text = clean_text("می شود کتاب ها به دلیل هم زمان آن ها")
    assert f"می{ZWNJ}شود" in text
    assert f"کتاب{ZWNJ}ها" in text
    assert f"به{ZWNJ}دلیل" in text
    assert f"هم{ZWNJ}زمان" in text
    assert f"آن{ZWNJ}ها" in text


def test_keeps_meaningful_two_word_repetition() -> None:
    assert clean_text("خیلی خیلی خوب") == "خیلی خیلی خوب"


def test_collapses_obvious_repeated_tokens() -> None:
    assert remove_hallucination_loops("سلام سلام سلام دنیا") == "سلام دنیا"


def test_collapses_obvious_repeated_phrase() -> None:
    text = "این یک آزمایش است این یک آزمایش است این یک آزمایش است"
    assert remove_hallucination_loops(text) == "این یک آزمایش است"


def test_does_not_remove_one_plausible_closing_phrase() -> None:
    text = "بحث تمام شد. ممنون از تماشای شما"
    assert clean_text(text) == text


def test_removes_duplicate_common_loop_at_end() -> None:
    text = "ممنون از تماشای شما ممنون از تماشای شما ممنون از تماشای شما"
    assert clean_text(text) == "ممنون از تماشای شما"
