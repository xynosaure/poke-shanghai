"""Listing filtering and normalization rules for Pokémon S-Chinese arbitrage."""

from __future__ import annotations

import math
import re
from typing import Any

# Counterfeit / proxy / unlicensed exclusions (EN + CN)
_FAKE_PATTERN = re.compile(
    r"(?:"
    r"\bproxy\b|\borica\b|\bcustom\b|\breplica\b|\bfake\b|\breprint\b|"
    r"fan\s*art|metal\s*card|\bdiy\b|\bunlicensed\b|"
    r"假|自制|高仿|复刻"
    r")",
    re.IGNORECASE,
)

# Damaged / played condition exclusions (HP is handled separately to avoid false positives on "280HP" / "130 HP")
_DAMAGED_PATTERN = re.compile(
    r"(?:"
    r"\bdamaged\b|\bdmg\b|"
    r"\bheavy(?:ly)?\s*played\b|\bmod(?:erately)?\s*played\b|\bplayed\b|"
    r"\bcreased?\b|\bbent\b|\bpoor\b|\bpl\b|\bmp\b|"
    r"(?<![a-z0-9])ex-(?![a-z0-9])"
    r")",
    re.IGNORECASE,
)

_HP_TOKEN_PATTERN = re.compile(r"\bhp\b", re.IGNORECASE)
_TRAILING_DIGIT_PATTERN = re.compile(r"\d\s*$")
_HP_CONDITION_SUFFIX_PATTERN = re.compile(r"^\s*(?:cond(?:ition)?|grade|state|quality)\b", re.IGNORECASE)

# Lots / bundles / accessories / sealed product exclusions
_LOT_ACCESSORY_PATTERN = re.compile(
    r"(?:"
    r"\blot\b|\bbundle\b|\bplayset\b|\bx[2-9]\b|\b[2-9]x\b|"
    r"booster\s*box|display\s*box|\bempty\b|\bsleeves?\b|\bframe\b|"
    r"acrylic\s*case|\bstand\b|\bbinder\b|deck\s*box|code\s*card"
    r")",
    re.IGNORECASE,
)

# Explicit Simplified Chinese markers
_SIMPLIFIED_CN_MARKER = re.compile(
    r"(?:simplified\s*chinese|s[\s-]*chinese|s[\s-]*cn|简体|简中)",
    re.IGNORECASE,
)

# Traditional Chinese / TW / HK markers (excluded when Simplified Chinese is absent)
_TRADITIONAL_CN_PATTERN = re.compile(
    r"(?:traditional\s*chinese|t[\s-]*chinese|t[\s-]*cn|繁中|繁体|\btaiwan\b|hong\s*kong)",
    re.IGNORECASE,
)

# Other language markers (excluded when Simplified Chinese marker is absent)
_OTHER_LANG_PATTERN = re.compile(
    r"(?:\bjapanese\b|\bjpn?\b|\benglish\b|\bkorean\b|\bkor\b|\bfrench\b|\bgerman\b|\bitalian\b|\bspanish\b)",
    re.IGNORECASE,
)

# Strict grading separation patterns
_RAW_SLAB_PATTERN = re.compile(
    r"(?:"
    r"\bpsa\d*\b|\bbgs(?:\d+(?:\.\d+)?)?\b|\bcgc(?:\d+(?:\.\d+)?)?\b|"
    r"\bccic(?:\d+(?:\.\d+)?)?\b|\bpcg(?:\d+(?:\.\d+)?)?\b|\bace(?:\d+(?:\.\d+)?)?\b|"
    r"\bsgc(?:\d+(?:\.\d+)?)?\b|\btag(?:\d+(?:\.\d+)?)?\b|"
    r"\bgraded\b|\bslab\b|\bbeckett\b|gem\s*mint\s*10|pristine\s*10"
    r")",
    re.IGNORECASE,
)

_PSA10_REQUIRED_PATTERN = re.compile(r"\bpsa\s*10\b", re.IGNORECASE)

_PSA10_OTHER_GRADER_PATTERN = re.compile(
    r"(?:"
    r"\bbgs(?:\s*\d+(?:\.\d+)?)?\b|\bcgc(?:\s*\d+(?:\.\d+)?)?\b|"
    r"\bccic(?:\s*\d+(?:\.\d+)?)?\b|\bpcg(?:\s*\d+(?:\.\d+)?)?\b|"
    r"\bace(?:\s*\d+(?:\.\d+)?)?\b|\bsgc(?:\s*\d+(?:\.\d+)?)?\b|"
    r"\btag(?:\s*\d+(?:\.\d+)?)?\b|\bccc\b|\bpca\b|"
    r"\bpsa\s*[1-9]\b(?!0)|\bpsa\s*[1-9]\.\d+\b|"
    r"cgc\s*china|black\s*label"
    r")",
    re.IGNORECASE,
)


def _has_hp_condition(text: str) -> bool:
    """Return True if 'HP' appears as a condition grade rather than card hit points (e.g. '280HP', '130 HP')."""
    for match in _HP_TOKEN_PATTERN.finditer(text):
        prefix = text[: match.start()]
        suffix = text[match.end() :]
        if _HP_CONDITION_SUFFIX_PATTERN.search(suffix):
            return True
        if not _TRAILING_DIGIT_PATTERN.search(prefix):
            return True
    return False


def _get_fallback_price(card: dict[str, Any], mode: str) -> float | None:
    key = "fallback_psa10_eur" if mode == "psa10" else "fallback_raw_eur"
    value = card.get(key)
    if value is None:
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num) or num <= 0:
        return None
    return num


def filter_listing(
    title: str,
    price_eur: float,
    card: dict[str, Any],
    mode: str = "raw",
) -> tuple[bool, str]:
    """Validate a marketplace listing for S-Chinese Pokémon arbitrage.

    Returns ``(True, "ok")`` if the listing passes all rules, else ``(False, reason)``.
    """
    if mode not in ("raw", "psa10"):
        return False, f"invalid_mode:{mode}"

    if not isinstance(title, str) or not title.strip():
        return False, "empty_title"

    try:
        price = float(price_eur)
    except (TypeError, ValueError):
        return False, "invalid_price"

    if not math.isfinite(price) or price <= 0:
        return False, "invalid_price"

    fallback = _get_fallback_price(card or {}, mode)
    if fallback is not None:
        if price < fallback * 0.20:
            return False, "price_too_low"
        if price > fallback * 4.00:
            return False, "price_too_high"

    normalized = " ".join(title.split())

    if _FAKE_PATTERN.search(normalized):
        return False, "counterfeit_or_proxy"

    if _DAMAGED_PATTERN.search(normalized) or _has_hp_condition(normalized):
        return False, "damaged_or_played"

    if _LOT_ACCESSORY_PATTERN.search(normalized):
        return False, "lot_or_accessory"

    has_simplified = bool(_SIMPLIFIED_CN_MARKER.search(normalized))
    if not has_simplified:
        if _TRADITIONAL_CN_PATTERN.search(normalized):
            return False, "wrong_language_traditional"
        if _OTHER_LANG_PATTERN.search(normalized):
            return False, "wrong_language"

    if mode == "raw":
        if _RAW_SLAB_PATTERN.search(normalized):
            return False, "graded_listing_in_raw_mode"
    else:
        if not _PSA10_REQUIRED_PATTERN.search(normalized):
            return False, "missing_psa10"
        if _PSA10_OTHER_GRADER_PATTERN.search(normalized):
            return False, "other_grader_or_grade"

    return True, "ok"
