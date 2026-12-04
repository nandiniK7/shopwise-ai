"""``RuleBasedParser`` (``rules-v1``): regex + lexicon extraction (ADR-011,
docs/architecture.md §7.6).

Pipeline for every candidate item:

1. split the text into items (newlines, ``;``, bullets, commas that are not a
   decimal comma), drop list markers, discard empty/heading/noise lines;
2. find a known brand (longest alias first) and cut it out;
3. find a quantity + unit (``5kg``, ``2 x 500 g``, ``½ kg``, ``x2``, ``12 eggs`` ...)
   and cut it out; units are resolved by ``app.domain.units`` only;
4. what remains is the product name; infer a category hint from keywords;
5. attach warnings and a confidence level.

The parser never invents a value: anything it cannot identify confidently is
``None`` with a warning explaining what to fill in.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from decimal import Decimal, InvalidOperation

from app.domain.units import (
    UnitError,
    canonical_decimal,
    normalize_quantity,
    unit_spellings,
    validate_pack_count,
)
from app.parsing.base import (
    Confidence,
    DiscardedLine,
    DiscardReason,
    ParsedItem,
    ParseResult,
    ParseWarning,
    WarningCode,
)
from app.parsing.lexicons import (
    BRANDS,
    CATEGORY_PHRASES,
    CATEGORY_WORDS,
    COUNT_NOUNS,
    UNICODE_FRACTIONS,
    UNSUPPORTED_UNITS,
    WORD_QUANTITIES,
)

PARSER_VERSION = "rules-v1"
MAX_ITEMS = 100  # same cap as the bulk-save endpoint
MAX_RAW_TEXT = 500  # shopping_list_items.raw_text
MAX_NAME = 200  # shopping_list_items.normalized_name


def _alternation(words: object) -> str:
    # Longest first, so "kgs" wins over "kg" and "tata sampann" over "tata".
    return "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))  # type: ignore[arg-type]


_I = re.IGNORECASE
_NUM = r"\d+\s+\d+/\d+|\d+/\d+|\d+(?:[.,]\d+)?|\.\d+"
_UNIT = rf"(?P<unit>{_alternation(unit_spellings())})\.?(?![a-z])"
_SPLIT = re.compile(r"[\n\r;•·▪●◦|]+|,(?!\d)|(?<!\d),")
_LIST_MARKER = re.compile(r"^\s*(?:[-*–—+>]+|\(?\d{1,2}[.)])\s+")
_HAS_LETTER = re.compile(r"[^\W\d_]")

_MULTI_COUNT_FIRST = re.compile(
    rf"(?<![\w.])(?P<count>\d+)\s*[x×*]\s*(?P<num>{_NUM})\s*{_UNIT}", _I
)
_MULTI_COUNT_LAST = re.compile(
    rf"(?<![\w.])(?P<num>{_NUM})\s*{_UNIT}\s*[x×*]\s*(?P<count>\d+)(?![\w.])", _I
)
_QUANTITY = re.compile(rf"(?<![\w.])(?P<num>{_NUM})\s*{_UNIT}", _I)
_WORD_QUANTITY = re.compile(
    rf"(?<![\w])(?P<word>{_alternation(WORD_QUANTITIES)})\s+(?:a\s+)?{_UNIT}", _I
)
_UNSUPPORTED = re.compile(
    rf"(?<![\w.])(?P<num>{_NUM})\s*(?P<unit>{_alternation(UNSUPPORTED_UNITS)})\.?(?![a-z])"
    r"(?:\s+of(?![\w]))?",
    _I,
)
_GLUED_UNKNOWN = re.compile(r"(?<![\w.])(?P<num>\d+(?:[.,]\d+)?)(?P<unit>[a-z]{1,5})(?![\w])", _I)
_TIMES_COUNT = re.compile(r"(?<![\w.])(?:[x×]\s*(?P<a>\d+)|(?P<b>\d+)\s*[x×])(?![\w.])", _I)
_LEADING_COUNT = re.compile(r"^\s*(?P<count>\d+)\s+(?P<noun>[a-z]+)", _I)
_TRAILING_COUNT = re.compile(r"(?P<noun>[a-z]+)\s*[-:]?\s*(?P<count>\d+)\s*$", _I)
_DOZEN_ALONE = re.compile(r"(?<![\w])(?:a\s+)?dozen(?![\w])", _I)
_BARE_NUMBER = re.compile(rf"(?<![\w./])(?P<num>{_NUM})(?![\w./])")


def _brand_matcher(brands: Mapping[str, Iterable[str]]) -> tuple[dict[str, str], re.Pattern[str]]:
    """alias -> display name, and one regex matching any alias as a whole word."""
    aliases: dict[str, str] = {}
    for brand, names in brands.items():
        for alias in (brand, *names):
            aliases[alias.strip().lower()] = brand
    aliases.pop("", None)
    if not aliases:
        return {}, re.compile(r"(?!x)x")  # matches nothing
    return aliases, re.compile(rf"(?<![\w])(?:{_alternation(aliases)})(?![\w])", _I)


_EDGE_JUNK = " \t-–—:;,.()[]{}*•\"'/"
_FILLER_EDGE_WORDS = ("of",)


# ------------------------------------------------------------------ helpers
def _parse_number(text: str) -> Decimal | None:
    """'5' / '1.5' / '1,5' / '1,000' / '.5' / '1/2' / '1 1/2' -> exact Decimal, else None."""
    text = text.strip()
    try:
        if "/" in text:
            whole = Decimal(0)
            if " " in text:
                whole_text, text = text.split(None, 1)
                whole = Decimal(whole_text)
            numerator, denominator = (Decimal(part) for part in text.split("/"))
            if denominator == 0 or (numerator * 1000) % denominator != 0:
                return None  # 1/3 is not exact to 3 decimal places
            return whole + numerator / denominator
        if "," in text:
            # "1,000" is a thousands separator; "1,5" a decimal comma.
            text = (
                text.replace(",", "")
                if re.fullmatch(r"\d+,\d{3}", text)
                else text.replace(",", ".")
            )
        return Decimal(text)
    except InvalidOperation:
        return None


def _cut(text: str, match: re.Match[str]) -> str:
    return f"{text[: match.start()]} {text[match.end() :]}"


def _clean_name(text: str) -> str:
    words = text.split()
    while words and words[0].lower() in _FILLER_EDGE_WORDS:
        words.pop(0)
    while words and words[-1].lower() in _FILLER_EDGE_WORDS:
        words.pop()
    return " ".join(words).strip(_EDGE_JUNK).lower()


def _category_for(name: str) -> str | None:
    words = re.findall(r"[a-z]+", name.lower())
    for first, second in zip(reversed(words[:-1]), reversed(words[1:]), strict=True):
        if (hint := CATEGORY_PHRASES.get(f"{first} {second}")) is not None:
            return hint
    for word in reversed(words):
        for candidate in (word, word.removesuffix("es"), word.removesuffix("s")):
            if (hint := CATEGORY_WORDS.get(candidate)) is not None:
                return hint
    return None


def infer_category(name: str) -> str | None:
    """Category slug hinted by an item name ("toor dal" -> "pulses"), or None."""
    return _category_for(name)


class _Quantity:
    """What the quantity step found (all None when nothing was found)."""

    __slots__ = ("quantity", "text", "unit", "warning")

    def __init__(
        self,
        quantity: Decimal | None = None,
        unit: str | None = None,
        warning: ParseWarning | None = None,
        text: str = "",
    ) -> None:
        self.quantity, self.unit, self.warning, self.text = quantity, unit, warning, text


def _invalid(text: str) -> _Quantity:
    return _Quantity(
        warning=ParseWarning(
            WarningCode.INVALID_QUANTITY,
            f"'{text.strip()}' couldn't be used as a quantity. Please check it.",
        )
    )


def _measured(number: str, unit: str, matched: str, count: str | None = None) -> _Quantity:
    value = _parse_number(number)
    if value is None:
        return _invalid(matched)
    if count is not None:
        try:
            value *= validate_pack_count(int(count))  # "2 x 500 g" means 1000 g in total
        except UnitError:
            return _invalid(matched)
    return _Quantity(quantity=value, unit=unit, text=matched)


def _extract_quantity(text: str) -> tuple[str, _Quantity]:
    """Find the first quantity expression; return (text without it, result)."""
    for pattern in (_MULTI_COUNT_FIRST, _MULTI_COUNT_LAST):
        if match := pattern.search(text):
            return _cut(text, match), _measured(
                match["num"], match["unit"], match[0], count=match["count"]
            )
    if match := _QUANTITY.search(text):
        return _cut(text, match), _measured(match["num"], match["unit"], match[0])
    if match := _WORD_QUANTITY.search(text):
        number = WORD_QUANTITIES[match["word"].lower()]
        return _cut(text, match), _measured(number, match["unit"], match[0])
    for pattern in (_UNSUPPORTED, _GLUED_UNKNOWN):
        if match := pattern.search(text):
            return _cut(text, match), _Quantity(
                warning=ParseWarning(
                    WarningCode.UNKNOWN_UNIT,
                    f"'{match['unit']}' isn't a unit ShopWise understands yet. "
                    "Please choose a unit (g, kg, ml, l, pc or dozen).",
                )
            )
    if match := _TIMES_COUNT.search(text):
        return _cut(text, match), _measured(match["a"] or match["b"], "pc", match[0])
    for pattern in (_LEADING_COUNT, _TRAILING_COUNT):
        match = pattern.search(text)
        if match and match["noun"].lower() in COUNT_NOUNS:
            remaining = text[: match.start("count")] + " " + text[match.end("count") :]
            return remaining, _measured(match["count"], "pc", match["count"])
    if match := _DOZEN_ALONE.search(text):
        return _cut(text, match), _measured("1", "dozen", match[0])
    if match := _BARE_NUMBER.search(text):
        return _cut(text, match), _Quantity(
            warning=ParseWarning(
                WarningCode.MISSING_UNIT,
                f"Found '{match['num']}' but no unit. Please choose a unit.",
            )
        )
    return text, _Quantity(
        warning=ParseWarning(
            WarningCode.MISSING_QUANTITY, "No quantity found. Add one if you need a set amount."
        )
    )


def _confidence(warnings: list[ParseWarning]) -> Confidence:
    codes = {warning.code for warning in warnings}
    if codes - {WarningCode.MISSING_QUANTITY}:
        return Confidence.LOW
    return Confidence.MEDIUM if codes else Confidence.HIGH


# ------------------------------------------------------------------ parser
class RuleBasedParser:
    """``brands`` maps a display name to its aliases. The API passes the brands
    table (Sprint 6); without it the static lexicon in ``lexicons.py`` is used."""

    version = PARSER_VERSION

    def __init__(self, brands: Mapping[str, Iterable[str]] | None = None) -> None:
        self._brand_aliases, self._brand = _brand_matcher(BRANDS if brands is None else brands)

    def parse(self, text: str) -> ParseResult:
        result = ParseResult(parser_version=self.version)
        for line in _SPLIT.split(text):
            raw = line.strip()
            if not raw:
                continue
            if len(raw) > MAX_RAW_TEXT:
                result.discarded_lines.append(
                    DiscardedLine(raw[:MAX_RAW_TEXT], DiscardReason.TOO_LONG)
                )
                continue
            if len(result.items) >= MAX_ITEMS:
                result.discarded_lines.append(DiscardedLine(raw, DiscardReason.TOO_MANY_ITEMS))
                continue
            outcome = self._parse_item(raw)
            if isinstance(outcome, DiscardedLine):
                result.discarded_lines.append(outcome)
            else:
                result.items.append(outcome)
        return result

    def _parse_item(self, raw: str) -> ParsedItem | DiscardedLine:
        if raw.endswith(":"):
            return DiscardedLine(raw, DiscardReason.HEADING)  # "Groceries:"
        if not _HAS_LETTER.search(raw):
            return DiscardedLine(raw, DiscardReason.NO_ITEM_NAME)  # "----", "12"

        work = _LIST_MARKER.sub(" ", raw, count=1)
        for symbol, fraction in UNICODE_FRACTIONS.items():
            # "1½" -> "1 1/2", "½" -> "1/2"
            work = re.sub(rf"(\d)\s*{symbol}", rf"\1 {fraction}", work).replace(
                symbol, f" {fraction}"
            )
        warnings: list[ParseWarning] = []

        # 2. brand
        brand: str | None = None
        found = {self._brand_aliases[m[0].lower()] for m in self._brand.finditer(work)}
        if len(found) == 1:
            brand = found.pop()
            work = self._brand.sub(" ", work)
        elif len(found) > 1:
            names = ", ".join(sorted(found))
            warnings.append(
                ParseWarning(
                    WarningCode.AMBIGUOUS_BRAND,
                    f"Several brands mentioned ({names}). Please choose one.",
                )
            )

        # 3. quantity + unit
        work, found_quantity = _extract_quantity(work)
        quantity = unit = dimension = base = None
        if found_quantity.warning is not None:
            warnings.append(found_quantity.warning)
        if found_quantity.quantity is not None and found_quantity.unit is not None:
            try:
                normalized = normalize_quantity(found_quantity.quantity, found_quantity.unit)
            except UnitError:
                warnings.append(_invalid(found_quantity.text).warning)  # type: ignore[arg-type]
            else:
                quantity = canonical_decimal(normalized.quantity)
                unit = normalized.unit.code
                dimension = normalized.dimension.value
                base = normalized.base_quantity

        # A second amount ("rice 1 kg 500 g", "1.5kg+500g"): don't guess how to
        # combine them; flag it and keep the extra amount out of the name.
        if found_quantity.quantity is not None and (extra := _QUANTITY.search(work)):
            work = _cut(work, extra).replace("+", " ")
            warnings.append(
                ParseWarning(
                    WarningCode.MULTIPLE_QUANTITIES,
                    f"Found more than one amount ('{found_quantity.text.strip()}' and "
                    f"'{extra[0].strip()}'). Please check the quantity.",
                )
            )

        # 4. name
        name = _clean_name(work)
        if not name:
            if brand is None:
                return DiscardedLine(raw, DiscardReason.NO_ITEM_NAME)  # e.g. "5 kg"
            name = brand.lower()
            warnings.append(
                ParseWarning(
                    WarningCode.POSSIBLE_NOISE,
                    "Only a brand was found. Please add what the product is.",
                )
            )
        elif len(name) < 2 or not _HAS_LETTER.search(name):
            warnings.append(
                ParseWarning(WarningCode.POSSIBLE_NOISE, "This may not be a grocery item.")
            )
        if len(name) > MAX_NAME:
            name = name[:MAX_NAME].rstrip()
            warnings.append(
                ParseWarning(
                    WarningCode.POSSIBLE_NOISE, "The name was very long and was shortened."
                )
            )

        return ParsedItem(
            raw_text=raw,
            name=name,
            brand=brand,
            quantity=quantity,
            unit=unit,
            unit_dimension=dimension,
            base_quantity=base,
            category_hint=_category_for(name),
            confidence=_confidence(warnings),
            warnings=tuple(warnings),
        )
