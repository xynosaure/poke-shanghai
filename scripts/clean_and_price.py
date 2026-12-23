"""Quantitative cleaning, pricing, PSA 10 EV, boutique deal checker, and French customs engine."""

from __future__ import annotations

from datetime import datetime, timezone
import math
import statistics
from typing import Any
from urllib.parse import quote_plus

# Exact quantitative constants
RESALE_FEE_RATE: float = 0.12
TARGET_NET_MARGIN: float = 0.30
NEGOTIATE_MIN_MARGIN: float = 0.15
GRADING_COST_EUR: float = 28.0
PSA10_HIT_RATE: float = 0.65
PSA9_FACTOR: float = 1.15
CUSTOMS_ALLOWANCE_EUR: float = 430.0
CUSTOMS_VAT_RATE: float = 0.20

SOURCE_WEIGHTS: dict[str, float] = {
    "ebay_sold": 0.55,
    "cardmarket": 0.30,
    "pricecharting": 0.15,
}


def _utc_iso_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _percentile_linear(sorted_values: list[float], p: float) -> float:
    """Compute percentile ``p`` in [0.0, 1.0] via linear interpolation on a non-empty sorted list."""
    n = len(sorted_values)
    if n == 1:
        return sorted_values[0]
    pos = p * (n - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_values[lo]
    frac = pos - lo
    return sorted_values[lo] + frac * (sorted_values[hi] - sorted_values[lo])


def filter_outliers_iqr_with_count(values: list[float]) -> tuple[list[float], int]:
    """Filter outliers outside [Q1 - 1.5*IQR, Q3 + 1.5*IQR] and return (filtered_values, removed_count)."""
    clean_input = [float(v) for v in values if isinstance(v, (int, float)) and math.isfinite(float(v))]
    if len(clean_input) < 4:
        return list(clean_input), 0

    sorted_vals = sorted(clean_input)
    q1 = _percentile_linear(sorted_vals, 0.25)
    q3 = _percentile_linear(sorted_vals, 0.75)
    iqr = q3 - q1
    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr
    eps = 1e-12

    filtered = [v for v in clean_input if (lower - eps) <= v <= (upper + eps)]
    if not filtered:
        return list(clean_input), 0
    return filtered, len(clean_input) - len(filtered)


def remove_outliers_iqr(values: list[float]) -> list[float]:
    """Remove statistical outliers using the 1.5 * IQR fence (linear interpolation for Q1/Q3).

    If ``len(values) < 4``, returns a shallow copy ``list(values)``.
    """
    if len(values) < 4:
        return [float(v) for v in values]
    filtered, _ = filter_outliers_iqr_with_count(values)
    return filtered


def weighted_median(samples: list[tuple[float, float]]) -> float:
    """Compute the weighted median of ``(value, weight)`` pairs.

    Sorts samples by ascending value, normalizes positive weights to sum to 1.0,
    and returns the first value whose cumulative normalized weight reaches >= 0.5.
    Raises ``ValueError`` if ``samples`` is empty or has no positive finite weights.
    """
    if not samples:
        raise ValueError("samples cannot be empty")

    valid: list[tuple[float, float]] = []
    for val, weight in samples:
        v = float(val)
        w = float(weight)
        if not (math.isfinite(v) and math.isfinite(w)):
            raise ValueError("sample values and weights must be finite numbers")
        if w < 0:
            raise ValueError("sample weights cannot be negative")
        if w > 0:
            valid.append((v, w))

    if not valid:
        raise ValueError("samples must contain at least one positive weight")

    valid.sort(key=lambda pair: pair[0])
    total_weight = sum(w for _, w in valid)
    cumulative = 0.0
    for v, w in valid:
        cumulative += w / total_weight
        if cumulative >= 0.5 - 1e-12:
            return v
    return valid[-1][0]


def compute_max_buy(resale_eur: float, eur_to_cny: float) -> dict[str, float | int]:
    """Compute net proceeds (-12% fees) and maximum buy ceiling (-30% target net margin)."""
    resale = max(0.0, float(resale_eur))
    fx_rate = float(eur_to_cny)
    if fx_rate <= 0 or not math.isfinite(fx_rate):
        raise ValueError("eur_to_cny must be a positive finite number")

    net_factor = round(1.0 - RESALE_FEE_RATE, 6)  # 0.88
    buy_factor = round((1.0 - RESALE_FEE_RATE) * (1.0 - TARGET_NET_MARGIN), 6)  # 0.616

    net_proceeds_eur = round(resale * net_factor, 2)
    max_buy_eur = round(resale * buy_factor, 2)
    max_buy_cny = int(round(max_buy_eur * fx_rate))

    return {
        "net_proceeds_eur": net_proceeds_eur,
        "max_buy_eur": max_buy_eur,
        "max_buy_cny": max_buy_cny,
    }


def compute_psa10_ev(
    raw_eur: float,
    psa10_eur: float,
    max_buy_raw_eur: float,
) -> dict[str, float | bool]:
    """Compute expected value (EV) and profitability of grading a raw S-Chinese card with PSA."""
    raw = max(0.0, float(raw_eur))
    psa10 = max(0.0, float(psa10_eur))
    buy_raw = max(0.0, float(max_buy_raw_eur))

    psa9_miss_rate = round(1.0 - PSA10_HIT_RATE, 6)  # 0.35
    ev_gross_eur = (PSA10_HIT_RATE * psa10) + (psa9_miss_rate * (raw * PSA9_FACTOR))
    ev_net_eur = round(ev_gross_eur * (1.0 - RESALE_FEE_RATE) - GRADING_COST_EUR, 2)
    expected_profit_eur = round(ev_net_eur - buy_raw, 2)
    psa10_multiplier = round(psa10 / raw, 2) if raw > 0 else 0.0
    is_profitable = bool(psa10_multiplier >= 1.9 and expected_profit_eur >= 25.0)

    return {
        "ev_gross_eur": round(ev_gross_eur, 2),
        "ev_net_eur": ev_net_eur,
        "expected_profit_eur": expected_profit_eur,
        "psa10_multiplier": psa10_multiplier,
        "is_profitable": is_profitable,
    }


def evaluate_deal(
    ask_cny: float,
    resale_eur: float,
    eur_to_cny: float,
) -> dict[str, float | int | str]:
    """Evaluate a boutique asking price in CNY against EU resale fair value."""
    ask = float(ask_cny)
    resale = float(resale_eur)
    fx_rate = float(eur_to_cny)
    if fx_rate <= 0 or not math.isfinite(fx_rate):
        raise ValueError("eur_to_cny must be a positive finite number")
    if ask < 0:
        raise ValueError("ask_cny cannot be negative")

    buy_eur = ask / fx_rate
    net_proceeds_eur = resale * (1.0 - RESALE_FEE_RATE)
    net_profit_eur = net_proceeds_eur - buy_eur

    if net_proceeds_eur > 0:
        net_margin_pct = (net_profit_eur / net_proceeds_eur) * 100.0
    else:
        net_margin_pct = -100.0 if buy_eur > 0 else 0.0

    target_cny = int(round(max(0.0, net_proceeds_eur) * (1.0 - TARGET_NET_MARGIN) * fx_rate))

    eps = 1e-9
    if net_proceeds_eur > 0 and net_margin_pct + eps >= TARGET_NET_MARGIN * 100.0:
        verdict = "ACHAT VALIDÉ"
        color = "green"
    elif net_proceeds_eur > 0 and net_margin_pct + eps >= NEGOTIATE_MIN_MARGIN * 100.0:
        verdict = "À NÉGOCIER"
        color = "orange"
    else:
        verdict = "PASSER"
        color = "red"

    return {
        "ask_cny": round(ask, 2),
        "buy_eur": round(buy_eur, 2),
        "resale_eur": round(resale, 2),
        "net_proceeds_eur": round(net_proceeds_eur, 2),
        "net_profit_eur": round(net_profit_eur, 2),
        "net_margin_pct": round(net_margin_pct, 2),
        "verdict": verdict,
        "color": color,
        "target_cny": target_cny,
    }


def compute_french_customs(
    items_eur: list[float],
    allowance_eur: float = CUSTOMS_ALLOWANCE_EUR,
    vat_rate: float = CUSTOMS_VAT_RATE,
) -> dict[str, Any]:
    """Compute French air-traveler customs duty/VAT (430 EUR allowance + indivisible > 430 EUR rule).

    - If total basket <= ``allowance_eur``: everything is exempt, VAT = 0.
    - If total basket > ``allowance_eur``:
      * Any single item strictly exceeding ``allowance_eur`` is indivisible and excluded from the allowance.
      * Among items <= ``allowance_eur``, exact integer-cent subset-sum DP maximizes the exempt subset <= ``allowance_eur``.
      * ``taxable_base_eur = round(total_eur - exempt_eur, 2)`` and ``vat_eur = round(taxable_base_eur * vat_rate, 2)``.
    """
    if allowance_eur < 0 or not math.isfinite(allowance_eur):
        raise ValueError("allowance_eur must be a non-negative finite number")
    if vat_rate < 0 or not math.isfinite(vat_rate):
        raise ValueError("vat_rate must be a non-negative finite number")

    cap_cents = int(round(float(allowance_eur) * 100))
    cents_list: list[int] = []
    for raw_item in items_eur:
        val = float(raw_item)
        if not math.isfinite(val) or val < 0:
            raise ValueError("all item amounts in items_eur must be non-negative finite numbers")
        item_cents = int(round(val * 100))
        if item_cents > 0:
            cents_list.append(item_cents)

    total_cents = sum(cents_list)
    total_eur = round(total_cents / 100.0, 2)
    has_indivisible_over_limit = any(c > cap_cents for c in cents_list)

    if total_cents <= cap_cents:
        return {
            "total_eur": total_eur,
            "allowance_eur": round(float(allowance_eur), 2),
            "exempt_eur": total_eur,
            "taxable_base_eur": 0.0,
            "vat_rate": float(vat_rate),
            "vat_eur": 0.0,
            "has_indivisible_over_limit": False,
            "over_allowance": False,
            "item_count": len(items_eur),
        }

    eligible_cents = [c for c in cents_list if c <= cap_cents]

    if not eligible_cents or cap_cents == 0:
        best_exempt_cents = 0
    elif cap_cents <= 250_000:
        # Exact bitset subset-sum DP in integer cents (43,000 bits ~= 5.4 KB, C-speed bit shifts)
        reachable = 1
        mask = (1 << (cap_cents + 1)) - 1
        for c in eligible_cents:
            reachable = (reachable | (reachable << c)) & mask
        best_exempt_cents = reachable.bit_length() - 1
    else:
        # Memory-safe sparse set DP fallback for arbitrarily huge custom allowances
        reachable_sums: set[int] = {0}
        for c in eligible_cents:
            next_sums = {s + c for s in reachable_sums if s + c <= cap_cents}
            reachable_sums |= next_sums
        best_exempt_cents = max(reachable_sums)

    exempt_eur = round(best_exempt_cents / 100.0, 2)
    taxable_base_eur = round((total_cents - best_exempt_cents) / 100.0, 2)
    vat_eur = round(taxable_base_eur * float(vat_rate), 2)

    return {
        "total_eur": total_eur,
        "allowance_eur": round(float(allowance_eur), 2),
        "exempt_eur": exempt_eur,
        "taxable_base_eur": taxable_base_eur,
        "vat_rate": float(vat_rate),
        "vat_eur": vat_eur,
        "has_indivisible_over_limit": has_indivisible_over_limit,
        "over_allowance": True,
        "item_count": len(items_eur),
    }


def _safe_positive_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num) or num <= 0:
        return None
    return round(num, 2)


def _within_sanity_band(price: float | None, fallback: float | None) -> float | None:
    """Guard against mismatched search hits (< 20% or > 400% of reference fair value)."""
    if price is None:
        return None
    if fallback is None or fallback <= 0:
        return price
    if price < fallback * 0.20 or price > fallback * 4.00:
        return None
    return price


def _build_marketplace_links(card: dict[str, Any]) -> dict[str, str]:
    ebay_q = str(card.get("ebay_query") or card.get("search_query") or card.get("name_en") or "").strip()
    cm_q = str(card.get("cardmarket_query") or card.get("search_query") or card.get("name_en") or "").strip()
    pc_q = str(card.get("pricecharting_query") or card.get("search_query") or card.get("name_en") or "").strip()
    return {
        "ebay": f"https://www.ebay.com/sch/i.html?_nkw={quote_plus(ebay_q)}&LH_Sold=1&LH_Complete=1",
        "ebay_sold": f"https://www.ebay.com/sch/i.html?_nkw={quote_plus(ebay_q)}&LH_Sold=1&LH_Complete=1",
        "cardmarket": f"https://www.cardmarket.com/en/Pokemon/Products/Search?searchString={quote_plus(cm_q)}",
        "pricecharting": f"https://www.pricecharting.com/search-products?q={quote_plus(pc_q)}&type=prices",
    }


def price_card(
    card: dict[str, Any],
    fx: dict[str, Any],
    ebay_raw: dict[str, Any],
    ebay_psa10: dict[str, Any],
    cardmarket: dict[str, Any],
    pricecharting: dict[str, Any],
    image_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Combine scraped marketplace data, IQR outlier filtering, weighted median, and fallback protection
    into the canonical ``data.json`` card object.
    """
    card_id = str(card.get("id", "")).strip()
    eur_to_cny = float((fx or {}).get("EUR_CNY", 7.17) or 7.17)
    fallback_raw = _safe_positive_float(card.get("fallback_raw_eur")) or 0.0
    fallback_psa10 = _safe_positive_float(card.get("fallback_psa10_eur")) or 0.0

    # 1. eBay Sold listings (IQR outlier removal + median)
    raw_listings = [
        p for p in (_safe_positive_float(x) for x in (ebay_raw or {}).get("prices_eur", [])) if p is not None
    ]
    psa10_listings = [
        p for p in (_safe_positive_float(x) for x in (ebay_psa10 or {}).get("prices_eur", [])) if p is not None
    ]

    clean_ebay_raw, outliers_raw = filter_outliers_iqr_with_count(raw_listings)
    clean_ebay_psa10, outliers_psa10 = filter_outliers_iqr_with_count(psa10_listings)
    outliers_removed = outliers_raw + outliers_psa10

    ebay_raw_eur = round(float(statistics.median(clean_ebay_raw)), 2) if clean_ebay_raw else None
    ebay_psa10_eur = round(float(statistics.median(clean_ebay_psa10)), 2) if clean_ebay_psa10 else None
    ebay_count_raw = len(clean_ebay_raw)
    ebay_count_psa10 = len(clean_ebay_psa10)

    # 2. Cardmarket metrics (with sanity band against wrong edition matches)
    cm_trend = _within_sanity_band(_safe_positive_float((cardmarket or {}).get("trend_30d_eur")), fallback_raw)
    cm_avg7 = _within_sanity_band(_safe_positive_float((cardmarket or {}).get("avg_7d_eur")), fallback_raw)
    cm_low_nm = _within_sanity_band(_safe_positive_float((cardmarket or {}).get("low_eu_nm_eur")), fallback_raw)
    cm_composite = _within_sanity_band(_safe_positive_float((cardmarket or {}).get("composite_eur")), fallback_raw)

    if cm_composite is None:
        cm_parts: list[tuple[float, float]] = []
        if cm_trend is not None:
            cm_parts.append((cm_trend, 0.5))
        if cm_avg7 is not None:
            cm_parts.append((cm_avg7, 0.3))
        if cm_low_nm is not None:
            cm_parts.append((cm_low_nm, 0.2))
        if cm_parts:
            w_sum = sum(w for _, w in cm_parts)
            cm_composite = round(sum(v * w for v, w in cm_parts) / w_sum, 2)

    # 3. PriceCharting metrics (with sanity band)
    pc_raw_eur = _within_sanity_band(_safe_positive_float((pricecharting or {}).get("raw_eur")), fallback_raw)
    pc_psa10_eur = _within_sanity_band(_safe_positive_float((pricecharting or {}).get("psa10_eur")), fallback_psa10)
    pc_volume = (pricecharting or {}).get("volume_score")

    # 4. Fair-value weighted median (Raw)
    raw_samples: list[tuple[float, float]] = []
    active_weights: dict[str, float] = {}
    if ebay_raw_eur is not None:
        raw_samples.append((ebay_raw_eur, SOURCE_WEIGHTS["ebay_sold"]))
        active_weights["ebay_sold"] = SOURCE_WEIGHTS["ebay_sold"]
    if cm_composite is not None:
        raw_samples.append((cm_composite, SOURCE_WEIGHTS["cardmarket"]))
        active_weights["cardmarket"] = SOURCE_WEIGHTS["cardmarket"]
    if pc_raw_eur is not None:
        raw_samples.append((pc_raw_eur, SOURCE_WEIGHTS["pricecharting"]))
        active_weights["pricecharting"] = SOURCE_WEIGHTS["pricecharting"]

    if raw_samples:
        raw_eur = round(weighted_median(raw_samples), 2)
        total_w = sum(active_weights.values())
        weights_used = {k: round(v / total_w, 4) for k, v in active_weights.items()}
    else:
        raw_eur = round(fallback_raw, 2)
        weights_used = dict(SOURCE_WEIGHTS)

    # 5. Fair-value weighted median (PSA 10)
    psa10_samples: list[tuple[float, float]] = []
    if ebay_psa10_eur is not None:
        psa10_samples.append((ebay_psa10_eur, SOURCE_WEIGHTS["ebay_sold"]))
    if pc_psa10_eur is not None:
        psa10_samples.append((pc_psa10_eur, SOURCE_WEIGHTS["pricecharting"]))

    if psa10_samples:
        psa10_eur = round(weighted_median(psa10_samples), 2)
    else:
        psa10_eur = round(fallback_psa10, 2)

    # 6. Quantitative arbitrage ceilings & PSA 10 EV
    raw_buy = compute_max_buy(raw_eur, eur_to_cny)
    psa10_buy = compute_max_buy(psa10_eur, eur_to_cny)
    psa_ev = compute_psa10_ev(raw_eur, psa10_eur, float(raw_buy["max_buy_eur"]))

    raw_cny = int(round(raw_eur * eur_to_cny))
    psa10_cny = int(round(psa10_eur * eur_to_cny))

    # 7. Liquidity, sample count & confidence rating
    live_sales_total = ebay_count_raw + ebay_count_psa10
    fallback_sales = int(card.get("sales_analyzed", 0) or 0)
    sales_analyzed = live_sales_total if live_sales_total > 0 else fallback_sales

    if ebay_count_raw >= 18:
        liquidity = "Élevée"
    elif ebay_count_raw >= 8:
        liquidity = str(card.get("liquidity") or "Moyenne")
    elif isinstance(pc_volume, str) and pc_volume in ("Élevée", "Moyenne", "Faible") and not card.get("liquidity"):
        liquidity = pc_volume
    else:
        liquidity = str(card.get("liquidity") or "Moyenne")

    if len(raw_samples) >= 2 or ebay_count_raw >= 8:
        confidence = "Haute"
    elif len(raw_samples) == 1:
        confidence = "Moyenne"
    else:
        confidence = "Haute" if fallback_sales >= 18 else "Moyenne"

    # 8. Visual paths & reference
    default_svg = f"assets/cards/{card_id}.svg"
    img_payload = image_info or {}
    image_path = str(img_payload.get("image") or default_svg)
    fallback_image_path = str(img_payload.get("fallback_image") or default_svg)
    image_status = str(img_payload.get("status") or "svg_local")

    ref_str = str(card.get("reference") or card.get("ref") or "").strip()
    now_iso = _utc_iso_now()

    return {
        "id": card_id,
        "name_fr": str(card.get("name_fr", "")),
        "name_en": str(card.get("name_en", "")),
        "name_cn": str(card.get("name_cn", "")),
        "set_name": str(card.get("set_name", "")),
        "set_code": str(card.get("set_code", "")),
        "card_number": str(card.get("card_number", "")),
        "ref": ref_str,
        "reference": ref_str,
        "category": str(card.get("category", "")),
        "rarity": str(card.get("rarity", "")),
        "is_discovery": bool(card.get("is_discovery", False)),
        "tags": list(card.get("tags", [])),
        "raw_eur": raw_eur,
        "raw_cny": raw_cny,
        "psa10_eur": psa10_eur,
        "psa10_cny": psa10_cny,
        "net_proceeds_raw_eur": float(raw_buy["net_proceeds_eur"]),
        "net_proceeds_psa10_eur": float(psa10_buy["net_proceeds_eur"]),
        "max_buy_eur": float(raw_buy["max_buy_eur"]),
        "max_buy_cny": int(raw_buy["max_buy_cny"]),
        "psa10_max_buy_eur": float(psa10_buy["max_buy_eur"]),
        "psa10_max_buy_cny": int(psa10_buy["max_buy_cny"]),
        "psa10_multiplier": float(psa_ev["psa10_multiplier"]),
        "psa10_ev_net_eur": float(psa_ev["ev_net_eur"]),
        "psa10_ev_eur": float(psa_ev["ev_net_eur"]),
        "psa10_expected_profit_eur": float(psa_ev["expected_profit_eur"]),
        "psa10_profit_eur": float(psa_ev["expected_profit_eur"]),
        "psa10_profitable": bool(psa_ev["is_profitable"]),
        "liquidity": liquidity,
        "sales_analyzed": sales_analyzed,
        "confidence": confidence,
        "image": image_path,
        "fallback_image": fallback_image_path,
        "image_status": image_status,
        "search_query": str(card.get("search_query", "")),
        "links": _build_marketplace_links(card),
        "sources": {
            "ebay_sold_raw_eur": ebay_raw_eur if ebay_raw_eur is not None else round(fallback_raw, 2),
            "ebay_sold_psa10_eur": ebay_psa10_eur if ebay_psa10_eur is not None else round(fallback_psa10, 2),
            "ebay_count_raw": ebay_count_raw if ebay_raw_eur is not None else fallback_sales,
            "ebay_count_psa10": ebay_count_psa10,
            "cardmarket_trend_30d_eur": cm_trend,
            "cardmarket_avg_7d_eur": cm_avg7,
            "cardmarket_low_nm_eur": cm_low_nm,
            "cardmarket_composite_eur": cm_composite,
            "pricecharting_raw_eur": pc_raw_eur,
            "pricecharting_psa10_eur": pc_psa10_eur,
            "ebay": {
                "raw_median_eur": ebay_raw_eur if ebay_raw_eur is not None else round(fallback_raw, 2),
                "raw_count": ebay_count_raw if ebay_raw_eur is not None else fallback_sales,
                "psa10_median_eur": ebay_psa10_eur if ebay_psa10_eur is not None else round(fallback_psa10, 2),
                "psa10_count": ebay_count_psa10,
                "outliers_removed": outliers_removed,
            },
            "cardmarket": {
                "trend_30d_eur": cm_trend,
                "avg_7d_eur": cm_avg7,
                "low_eu_nm_eur": cm_low_nm,
                "composite_eur": cm_composite,
            },
            "pricecharting": {
                "raw_eur": pc_raw_eur,
                "psa10_eur": pc_psa10_eur,
            },
            "live_sources_count": len(raw_samples),
            "weights_used": weights_used,
            "outliers_removed": outliers_removed,
        },
        "undervalued_note": str(card.get("undervalued_note", "")),
        "updated_at": now_iso,
    }
