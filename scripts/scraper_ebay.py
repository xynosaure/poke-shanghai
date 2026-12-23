from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import logging
from pathlib import Path
import random
import re
import sys
import time
from typing import Any

from bs4 import BeautifulSoup, FeatureNotFound, Tag
import requests

try:
    from scripts.filters import filter_listing
except ImportError:
    _ROOT = Path(__file__).resolve().parent.parent
    if str(_ROOT) not in sys.path:
        sys.path.insert(0, str(_ROOT))
    try:
        from scripts.filters import filter_listing
    except ImportError:
        try:
            from filters import filter_listing  # type: ignore[no-redef]
        except ImportError:
            def filter_listing(title: str, price_eur: float, card: dict[str, Any], mode: str = "raw") -> bool:
                return bool(title and price_eur > 0)

logger = logging.getLogger(__name__)

_EBAY_SEARCH_URL = "https://www.ebay.com/sch/i.html"

_USER_AGENTS: tuple[str, ...] = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_7_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36 Edg/130.0.0.0",
)

_BLOCK_SIGNATURES: tuple[str, ...] = (
    "pardon our interruption",
    "splashui/captcha",
    "verify you are human",
    "checking your browser",
    "g-recaptcha",
    "h-captcha",
    "cf-browser-verification",
    "cf-challenge",
    "access denied",
    "security measure",
)

_AMBIGUOUS_RANGE_RE = re.compile(r"\b(?:to|à|bis)\b", re.IGNORECASE)
_DISALLOWED_DOLLAR_RE = re.compile(r"\b(?:CA|C|AU|A|HK|SG|NT|NZ|MX|B|R)\s*\$", re.IGNORECASE)
_NUMERIC_TOKEN_RE = re.compile(r"(\d[\d\s.,]*\d|\d)")


def _make_soup(html: str) -> BeautifulSoup:
    try:
        return BeautifulSoup(html, "lxml")
    except FeatureNotFound:
        return BeautifulSoup(html, "html.parser")


def _parse_retry_after(header_value: str | None) -> float | None:
    if not header_value:
        return None
    raw = header_value.strip()
    try:
        return min(max(float(raw), 0.5), 15.0)
    except ValueError:
        pass
    try:
        target_dt = parsedate_to_datetime(raw)
        if target_dt.tzinfo is None:
            target_dt = target_dt.replace(tzinfo=timezone.utc)
        delta = (target_dt - datetime.now(timezone.utc)).total_seconds()
        return min(max(delta, 0.5), 15.0)
    except (TypeError, ValueError):
        return None


def _is_blocked_html(html: str, status_code: int) -> bool:
    if status_code in (403, 429):
        return True
    lower = html.lower()
    if any(sig in lower for sig in _BLOCK_SIGNATURES):
        return True
    if ("captcha" in lower or "robot" in lower) and "s-item" not in lower and "s-card" not in lower:
        return True
    return False


def _fetch_html_with_retry(
    url: str,
    params: dict[str, str],
    timeout: int,
    retries: int = 2,
) -> tuple[str | None, str, str | None]:
    """Return (html, status, error_message) where status is 'ok', 'blocked', or 'error'."""
    last_error: str | None = None
    for attempt in range(retries + 1):
        headers = {
            "User-Agent": random.choice(_USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
            "Cache-Control": "no-cache",
            "Upgrade-Insecure-Requests": "1",
        }
        try:
            resp = requests.get(url, params=params, headers=headers, timeout=timeout)
            code = resp.status_code

            if code == 429:
                wait = _parse_retry_after(resp.headers.get("Retry-After"))
                if wait is None:
                    wait = (1.2 * (2**attempt)) + random.uniform(0.1, 0.6)
                logger.warning("eBay returned 429 (attempt %d/%d)", attempt + 1, retries + 1)
                if attempt < retries:
                    time.sleep(wait)
                    continue
                return None, "blocked", "HTTP 429 Too Many Requests"

            if code == 403:
                logger.warning("eBay returned 403 Forbidden (attempt %d/%d)", attempt + 1, retries + 1)
                if attempt < retries:
                    time.sleep((1.0 * (2**attempt)) + random.uniform(0.1, 0.5))
                    continue
                return None, "blocked", "HTTP 403 Forbidden"

            if code >= 500:
                last_error = f"HTTP {code}"
                logger.warning("eBay returned %d (attempt %d/%d)", code, attempt + 1, retries + 1)
                if attempt < retries:
                    time.sleep((0.9 * (2**attempt)) + random.uniform(0.1, 0.4))
                    continue
                return None, "error", last_error

            if code != 200:
                return None, "error", f"HTTP {code}"

            if _is_blocked_html(resp.text, code):
                logger.warning("eBay bot-wall/captcha detected (attempt %d/%d)", attempt + 1, retries + 1)
                if attempt < retries:
                    time.sleep((1.2 * (2**attempt)) + random.uniform(0.2, 0.6))
                    continue
                return None, "blocked", "Bot-wall or captcha detected"

            return resp.text, "ok", None

        except requests.Timeout as exc:
            last_error = f"Timeout: {exc}"
            logger.warning("eBay request timeout (attempt %d/%d)", attempt + 1, retries + 1)
        except requests.RequestException as exc:
            last_error = f"Request error: {exc}"
            logger.warning("eBay request error (attempt %d/%d): %s", attempt + 1, retries + 1, exc)

        if attempt < retries:
            time.sleep((0.9 * (2**attempt)) + random.uniform(0.1, 0.4))

    return None, "error", last_error or "Unknown request error"


def _parse_number(raw: str) -> float | None:
    cleaned = re.sub(r"[\s\u00a0]", "", raw.strip())
    if not cleaned:
        return None
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        parts = cleaned.split(",")
        if len(parts[-1]) in (1, 2):
            cleaned = "".join(parts[:-1]) + "." + parts[-1]
        else:
            cleaned = "".join(parts)
    elif "." in cleaned:
        parts = cleaned.split(".")
        if len(parts[-1]) == 3 and len(parts) > 1 and parts[0] != "0":
            cleaned = "".join(parts)
    try:
        val = float(cleaned)
        return val if val > 0 else None
    except ValueError:
        return None


def _extract_price_eur(price_text: str, fx: dict[str, Any]) -> float | None:
    text = " ".join(price_text.split())
    if not text:
        return None
    if _AMBIGUOUS_RANGE_RE.search(text):
        return None

    upper = text.upper()
    num_match = _NUMERIC_TOKEN_RE.search(text)
    if not num_match:
        return None
    amount = _parse_number(num_match.group(1))
    if amount is None:
        return None

    usd_eur = float(fx.get("USD_EUR", 0.935) or 0.935)
    eur_cny = float(fx.get("EUR_CNY", 7.17) or 7.17)
    gbp_eur = float(fx.get("GBP_EUR", 1.17) or 1.17)

    if "EUR" in upper or "€" in text:
        return amount
    if "GBP" in upper or "£" in text:
        return amount * gbp_eur
    if "CNY" in upper or "RMB" in upper or "CN¥" in upper or "CN ¥" in upper or "元" in text:
        return amount / eur_cny if eur_cny > 0 else None
    if "¥" in text and "JP" not in upper and "JPY" not in upper:
        return amount / eur_cny if eur_cny > 0 else None
    if _DISALLOWED_DOLLAR_RE.search(text):
        return None
    if "USD" in upper or "US $" in upper or "US$" in upper or "$" in text:
        return amount * usd_eur

    return None


def _extract_clean_title(item: Tag) -> str:
    title_el = item.select_one(".s-item__title, .s-card__title, [role='heading'], h3")
    if title_el is None:
        return ""
    clone = _make_soup(str(title_el))
    for noise in clone.select(".clipped, .LIGHT_HIGHLIGHT"):
        noise.decompose()
    text = " ".join(clone.get_text(" ", strip=True).split())
    text = re.sub(r"^(?:New Listing|Nouvelle annonce)\s*", "", text, flags=re.IGNORECASE).strip()
    return text


def _extract_price_text(item: Tag) -> str:
    price_el = item.select_one(".s-item__price, .s-card__price")
    if price_el is None:
        return ""
    return " ".join(price_el.get_text(" ", strip=True).split())


def scrape_ebay_sold(
    card: dict[str, Any],
    fx: dict[str, Any],
    mode: str = "raw",
    timeout: int = 12,
) -> dict[str, Any]:
    """Scrape eBay sold listings and return filtered EUR prices."""
    try:
        base_query = str(
            card.get("ebay_query")
            or card.get("search_query")
            or card.get("name")
            or ""
        ).strip()
        if not base_query:
            return {
                "prices_eur": [],
                "count": 0,
                "filtered_out": 0,
                "status": "error",
                "error": "Missing search query",
            }

        query = base_query
        if mode == "psa10" and "psa 10" not in query.lower():
            query = f"{query} PSA 10"

        params = {
            "_nkw": query,
            "LH_Sold": "1",
            "LH_Complete": "1",
            "rt": "nc",
        }

        html, status, error = _fetch_html_with_retry(_EBAY_SEARCH_URL, params=params, timeout=timeout, retries=2)
        if status != "ok" or html is None:
            return {
                "prices_eur": [],
                "count": 0,
                "filtered_out": 0,
                "status": status,
                "error": error,
            }

        soup = _make_soup(html)
        items = soup.select(".s-item, .s-card")

        prices_eur: list[float] = []
        filtered_out = 0
        fx_safe = fx if isinstance(fx, dict) else {}

        for item in items:
            title = _extract_clean_title(item)
            if not title or title.lower() == "shop on ebay":
                continue

            price_text = _extract_price_text(item)
            price_eur = _extract_price_eur(price_text, fx_safe)
            if price_eur is None:
                continue

            try:
                filter_res = filter_listing(title, price_eur, card, mode=mode)
                keep = bool(filter_res[0]) if isinstance(filter_res, tuple) else bool(filter_res)
            except Exception as exc:
                logger.warning("filter_listing failed for %r: %s", title, exc)
                keep = False

            if keep:
                prices_eur.append(round(price_eur, 2))
            else:
                filtered_out += 1

        return {
            "prices_eur": prices_eur,
            "count": len(prices_eur),
            "filtered_out": filtered_out,
            "status": "ok",
            "error": None,
        }
    except Exception as exc:
        logger.exception("Unexpected error scraping eBay sold listings: %s", exc)
        return {
            "prices_eur": [],
            "count": 0,
            "filtered_out": 0,
            "status": "error",
            "error": str(exc),
        }
