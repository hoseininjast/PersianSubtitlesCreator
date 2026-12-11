from __future__ import annotations

import re
import unicodedata

ZWNJ = "\u200c"

_DIGIT_TRANSLATION = str.maketrans(
    {
        **{str(index): "۰۱۲۳۴۵۶۷۸۹"[index] for index in range(10)},
        **{chr(0x0660 + index): "۰۱۲۳۴۵۶۷۸۹"[index] for index in range(10)},
        **{chr(0x06F0 + index): "۰۱۲۳۴۵۶۷۸۹"[index] for index in range(10)},
    }
)

_PERSIAN_LETTER = r"\u0621-\u063A\u0641-\u064A\u066E-\u06D3\u06FA-\u06FF"
_PUNCTUATION = "،؛؟!.:…"

_ZWNJ_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(rf"(?<![{_PERSIAN_LETTER}{ZWNJ}])می\s+(?=[{_PERSIAN_LETTER}])"), f"می{ZWNJ}"),
    (re.compile(rf"(?<![{_PERSIAN_LETTER}{ZWNJ}])نمی\s+(?=[{_PERSIAN_LETTER}])"), f"نمی{ZWNJ}"),
    (
        re.compile(
            rf"(?<![{_PERSIAN_LETTER}{ZWNJ}])([{_PERSIAN_LETTER}]{{2,}})\s+ها(?=\s|$|[{_PUNCTUATION}])"
        ),
        rf"\1{ZWNJ}ها",
    ),
    (
        re.compile(
            rf"(?<![{_PERSIAN_LETTER}{ZWNJ}])([{_PERSIAN_LETTER}]{{2,}})\s+های(?=\s|$|[{_PUNCTUATION}])"
        ),
        rf"\1{ZWNJ}های",
    ),
    (
        re.compile(
            rf"(?<![{_PERSIAN_LETTER}{ZWNJ}])([{_PERSIAN_LETTER}]{{2,}})\s+تر(?=\s|$|[{_PUNCTUATION}])"
        ),
        rf"\1{ZWNJ}تر",
    ),
    (
        re.compile(
            rf"(?<![{_PERSIAN_LETTER}{ZWNJ}])([{_PERSIAN_LETTER}]{{2,}})\s+ترین(?=\s|$|[{_PUNCTUATION}])"
        ),
        rf"\1{ZWNJ}ترین",
    ),
    (
        re.compile(
            rf"(?<![{_PERSIAN_LETTER}{ZWNJ}])(به|هم)\s+"
            r"(صورت|دلیل|عنوان|همراه|منظور|طور|اندازه|زمان|چنین|چنان|اکنون|دیگر|"
            r"کاری|راه|نوعی|مرور|ترتیب|خوبی|سادگی|ویژه)(?=\s|$|"
            rf"[{_PUNCTUATION}])"
        ),
        rf"\1{ZWNJ}\2",
    ),
    (
        re.compile(
            rf"(?<![{_PERSIAN_LETTER}{ZWNJ}])(آن|این|همه|هیچ|هیچ‌|کدام|همان)\s+"
            rf"(ها|گاه|کس|کدام|گونه)(?=\s|$|[{_PUNCTUATION}])"
        ),
        rf"\1{ZWNJ}\2",
    ),
    (
        re.compile(
            rf"(?<![{_PERSIAN_LETTER}{ZWNJ}])(کتاب|خانه|مدرسه|دانشجو|دانش‌آموز|"
            rf"معلم|استاد|کار|برنامه|فایل|زیرنویس)\s+"
            rf"(ها|های|هایی|هایم|هایت|هایش|هایمان|هایتان|هایشان)(?=\s|$|[{_PUNCTUATION}])"
        ),
        rf"\1{ZWNJ}\2",
    ),
)

_COMMON_HALLUCINATIONS = (
    "ممنون از تماشای شما",
    "از تماشای شما متشکرم",
    "لطفا کانال را سابسکرایب کنید",
    "زیرنویس توسط",
    "ترجمه شده توسط",
)


def _to_persian_digits(text: str, digit_style: str = "persian") -> str:
    if digit_style == "latin":
        return text.translate(
            {
                **{ord(chr(0x06F0 + index)): str(index) for index in range(10)},
                **{ord(chr(0x0660 + index)): str(index) for index in range(10)},
            }
        )
    return text.translate(_DIGIT_TRANSLATION)


def normalize_characters(text: str, digit_style: str = "persian") -> str:
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\u064a", "\u06cc").replace("\u0643", "\u06a9")
    text = text.replace("\u0649", "\u06cc").replace("\u06c0", "\u0647\u0654")
    text = text.replace("\u200d", ZWNJ)
    text = _to_persian_digits(text, digit_style)
    return text


def normalize_punctuation(text: str) -> str:
    text = text.replace(",", "،").replace("?", "؟").replace(";", "؛")
    text = text.replace("...", "…")
    text = re.sub(r"\s+([،؛؟!.:…])", r"\1", text)
    text = re.sub(r"([،؛؟!.:…])(?=[^\s\d])", r"\1 ", text)
    text = re.sub(r"([،؛؟!.:…])\s+", r"\1 ", text)
    text = re.sub(r"\s{2,}", " ", text)
    return text.strip()


def fix_zwnj(text: str) -> str:
    for pattern, replacement in _ZWNJ_PATTERNS:
        text = pattern.sub(replacement, text)
    text = re.sub(rf"{ZWNJ}+", ZWNJ, text)
    return text


def _collapse_adjacent_repeated_tokens(text: str) -> str:
    tokens = text.split()
    if not tokens:
        return text
    output: list[str] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        end = index + 1
        while end < len(tokens) and tokens[end].casefold() == token.casefold():
            end += 1
        if end - index >= 3 and len(token.strip(_PUNCTUATION)) >= 2:
            output.append(token)
        else:
            output.extend(tokens[index:end])
        index = end
    return " ".join(output)


def _collapse_repeated_phrases(text: str) -> str:
    previous = None
    while previous != text:
        previous = text
        for word_count in range(2, 7):
            pattern = re.compile(
                rf"(?<!\S)(?P<phrase>(?:\S+\s+){{{word_count - 1}}}\S+)"
                r"(?:\s+(?P=phrase)){2,}(?!\S)",
                flags=re.IGNORECASE,
            )
            text = pattern.sub(r"\g<phrase>", text)
    return text


def _collapse_repeated_sentences(text: str) -> str:
    parts = re.split(r"(?<=[.!؟])\s+", text.strip())
    if len(parts) < 2:
        return text
    output: list[str] = []
    previous_key = ""
    for part in parts:
        key = re.sub(r"\s+", " ", part.strip()).casefold()
        if key and key == previous_key:
            continue
        output.append(part.strip())
        previous_key = key
    return " ".join(output)


def remove_hallucination_loops(text: str) -> str:
    text = _collapse_adjacent_repeated_tokens(text)
    text = _collapse_repeated_phrases(text)
    text = _collapse_repeated_sentences(text)
    for phrase in _COMMON_HALLUCINATIONS:
        repeated = re.compile(rf"(?:{re.escape(phrase)}[\s.!،؟]*){{2,}}", re.IGNORECASE)
        text = repeated.sub(phrase, text)
    return text.strip()


def clean_text(text: str, digit_style: str = "persian") -> str:
    if not text:
        return ""
    text = normalize_characters(text, digit_style=digit_style)
    text = re.sub(r"\s+", " ", text)
    text = fix_zwnj(text)
    text = normalize_punctuation(text)
    text = remove_hallucination_loops(text)
    text = normalize_punctuation(text)
    return text


def clean_words(words: list[str], digit_style: str = "persian") -> list[str]:
    return [clean_text(word, digit_style=digit_style) for word in words]
