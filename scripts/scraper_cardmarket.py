from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import logging
import random
import re
import time
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup, FeatureNotFound, Tag
import requests

logger = logging.getLogger(__name__)

_CARDMARKET_BASE = "https://www.cardmarket.com"
_CARDMARKET_SEARCH_URL = "https://www.cardmarket.com/en/Pokemon/Products/Search"

_USER_AGENTS: tuple[str, ...] = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_7_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36 Edg/130.0.0.0",
)

_BLOCK_SIGNATURES: tuple[str, ...] = (
    "just a moment...",
    "attention required! | cloudflare",
    "cf-browser-verification",
    "cf-challenge",
    "challenge-platform",
    "enable javascript and cookies to continue",
    "verify you are human",
    "g-recaptcha",
    "h-captcha",
    "access denied",
)

_FR_TOKENS: tuple[str, ...] = ("france", "item location: fr", "location: fr")
_EU_COUNTRIES: tuple[str, ...] = (
    "france",
    "germany",
    "deutschland",
    "italy",
    "italia",
    "spain",
    "españa",
    "netherlands",
    "belgium",
    "austria",
    "portugal",
    "poland",
    "sweden",
    "denmark",
    "finland",
    "ireland",
    "czech",
    "greece",
    "hungary",
    "romania",
    "slovakia",
    "slovenia",
    "croatia",
    "bulgaria",
    "luxembourg",
    "lithuania",
    "latvia",
    "estonia",
    "malta",
    "cyprus",
)

_SCHINESE_HINTS: tuple[str, ...] = (
    "s-chinese",
    "simplified chinese",
    "chinese",
    "chs",
)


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
    if "cloudflare" in lower and ("ray id" in lower or "captcha" in lower) and "price trend" not in lower:
        return True
    return False


def _fetch_html_with_retry(
    session: requests.Session,
    url: str,
    timeout: int,
    params: dict[str, str] | None = None,
    retries: int = 2,
) -> tuple[str | None, str, str, str | None]:
    """Return (html, final_url, status, error)."""
    last_error: str | None = None
    for attempt in range(retries + 1):
        headers = {
            "User-Agent": random.choice(_USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,fr;q=0.8",
            "Accept-Encoding": "gzip, deflate, br",
            "Upgrade-Insecure-Requests": "1",
        }
        try:
            resp = session.get(url, params=params, headers=headers, timeout=timeout, allow_redirects=True)
            code = resp.status_code

            if code == 429:
                wait = _parse_retry_after(resp.headers.get("Retry-After"))
                if wait is None:
                    wait = (1.5 * (2**attempt)) + random.uniform(0.2, 0.6)
                logger.warning("Cardmarket returned 429 (attempt %d/%d)", attempt + 1, retries + 1)
                if attempt < retries:
                    time.sleep(wait)
                    continue
                return None, resp.url, "blocked", "HTTP 429 Too Many Requests"

            if code == 403:
                logger.warning("Cardmarket returned 403 Forbidden (attempt %d/%d)", attempt + 1, retries + 1)
                if attempt < retries:
                    time.sleep((1.2 * (2**attempt)) + random.uniform(0.2, 0.5))
                    continue
                return None, resp.url, "blocked", "HTTP 403 Forbidden"

            if code >= 500:
                last_error = f"HTTP {code}"
                logger.warning("Cardmarket returned %d (attempt %d/%d)", code, attempt + 1, retries + 1)
                if attempt < retries:
                    time.sleep((1.0 * (2**attempt)) + random.uniform(0.1, 0.4))
                    continue
                return None, resp.url, "error", last_error

            if code != 200:
                return None, resp.url, "error", f"HTTP {code}"

            if _is_blocked_html(resp.text, code):
                logger.warning("Cardmarket Cloudflare/bot-wall detected (attempt %d/%d)", attempt + 1, retries + 1)
                if attempt < retries:
                    time.sleep((1.2 * (2**attempt)) + random.uniform(0.2, 0.6))
                    continue
                return None, resp.url, "blocked", "Cloudflare or anti-bot wall detected"

            return resp.text, resp.url, "ok", None

        except requests.Timeout as exc:
            last_error = f"Timeout: {exc}"
            logger.warning("Cardmarket request timeout (attempt %d/%d)", attempt + 1, retries + 1)
        except requests.RequestException as exc:
            last_error = f"Request error: {exc}"
            logger.warning("Cardmarket request error (attempt %d/%d): %s", attempt + 1, retries + 1, exc)

        if attempt < retries:
            time.sleep((1.0 * (2**attempt)) + random.uniform(0.1, 0.4))

    return None, url, "error", last_error or "Unknown request error"


def _parse_eur_price(text: str | None) -> float | None:
    if not text:
        return None
    match = re.search(r"(\d[\d.\s\u00a0,]*\d|\d)", text)
    if not match:
        return None
    cleaned = re.sub(r"[\s\u00a0]", "", match.group(1))
    if not cleaned:
        return None

    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            # European format: 1.234,56
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            # US format: 1,234.56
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
        return round(val, 2) if 0 < val < 1_000_000 else None
    except ValueError:
        return None


def _is_product_page(soup: BeautifulSoup, final_url: str) -> bool:
    if "/Products/Singles/" in final_url or "/Products/Sealed/" in final_url:
        return True
    text_lower = soup.get_text(" ", strip=True).lower()
    return "price trend" in text_lower or bool(soup.select_one(".article-table, .info-list-container"))


def _pick_best_product_url(soup: BeautifulSoup, card: dict[str, Any]) -> str | None:
    anchors = soup.select("a[href*='/Products/Singles/'], a[href*='/Pokemon/Products/']")
    candidates: list[tuple[int, str]] = []
    seen_hrefs: set[str] = set()

    ref_tokens: list[str] = []
    for key in ("set_code", "card_number", "number", "code", "name"):
        val = card.get(key)
        if isinstance(val, str) and val.strip():
            ref_tokens.extend(t.lower() for t in re.split(r"[\s/]+", val.strip()) if len(t) >= 2)

    for a in anchors:
        href = a.get("href")
        if not href or not isinstance(href, str):
            continue
        if "/Products/Search" in href or href in seen_hrefs:
            continue
        if "/Products/" not in href:
            continue
        seen_hrefs.add(href)

        row = a.find_parent(class_=re.compile(r"\brow\b")) or a.find_parent("tr")
        context = (row.get_text(" ", strip=True) if row else a.get_text(" ", strip=True)).lower()
        href_lower = href.lower()
        combined = f"{href_lower} {context}"

        score = 0
        if "/Products/Singles/" in href:
            score += 5
        if any(hint in combined for hint in _SCHINESE_HINTS):
            score += 10
        for tok in ref_tokens:
            if tok in combined:
                score += 3

        candidates.append((score, urljoin(_CARDMARKET_BASE, href)))

    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def _extract_dl_metrics(soup: BeautifulSoup) -> tuple[float | None, float | None]:
    trend_30d: float | None = None
    avg_7d: float | None = None

    for dt in soup.select("dt"):
        label = " ".join(dt.get_text(" ", strip=True).split()).lower()
        dd = dt.find_next_sibling("dd")
        if dd is None:
            continue
        price = _parse_eur_price(dd.get_text(" ", strip=True))
        if price is None:
            continue
        if "price trend" in label or "tendance" in label:
            trend_30d = price
        elif "7-days average" in label or "7-day" in label or "7 days" in label:
            avg_7d = price

    return trend_30d, avg_7d


def _row_text_attributes(row: Tag) -> str:
    parts: list[str] = [row.get_text(" ", strip=True)]
    for el in row.find_all(True):
        for attr in ("title", "data-bs-original-title", "data-original-title", "aria-label"):
            val = el.get(attr)
            if isinstance(val, str) and val.strip():
                parts.append(val.strip())
    return " ".join(parts).lower()


def _extract_low_eu_nm(soup: BeautifulSoup) -> float | None:
    rows = soup.select(".article-table .article-row, .table-body .article-row, .article-row")
    fr_nm_price: float | None = None
    eu_nm_price: float | None = None
    any_nm_price: float | None = None
    first_table_price: float | None = None

    for row in rows:
        price_el = row.select_one(".price-container, .color-primary")
        price_text = price_el.get_text(" ", strip=True) if price_el else row.get_text(" ", strip=True)
        price = _parse_eur_price(price_text)
        if price is None:
            continue

        if first_table_price is None:
            first_table_price = price

        meta = _row_text_attributes(row)
        cond_el = row.select_one(".product-condition, [data-bs-original-title*='Mint'], [title*='Mint']")
        cond_text = cond_el.get_text(" ", strip=True).lower() if cond_el else ""
        is_nm = "near mint" in meta or re.search(r"\bnm\b", cond_text) is not None

        if is_nm:
            if any_nm_price is None:
                any_nm_price = price
            if fr_nm_price is None and any(tok in meta for tok in _FR_TOKENS):
                fr_nm_price = price
            if eu_nm_price is None and any(country in meta for country in _EU_COUNTRIES):
                eu_nm_price = price

        if fr_nm_price is not None:
            break

    return fr_nm_price or eu_nm_price or any_nm_price or first_table_price


def _compute_composite(
    trend_30d: float | None,
    avg_7d: float | None,
    low_eu_nm: float | None,
) -> float | None:
    weighted_items: list[tuple[float, float]] = []
    if trend_30d is not None:
        weighted_items.append((trend_30d, 0.5))
    if avg_7d is not None:
        weighted_items.append((avg_7d, 0.3))
    if low_eu_nm is not None:
        weighted_items.append((low_eu_nm, 0.2))

    if not weighted_items:
        return None
    total_weight = sum(w for _, w in weighted_items)
    composite = sum(v * w for v, w in weighted_items) / total_weight
    return round(composite, 2)


def scrape_cardmarket(card: dict[str, Any], timeout: int = 12) -> dict[str, Any]:
    """Scrape Cardmarket price trend, 7d average, and low EU Near Mint price."""
    try:
        query = str(
            card.get("cardmarket_query")
            or card.get("search_query")
            or card.get("name")
            or ""
        ).strip()
        if not query:
            return {
                "trend_30d_eur": None,
                "avg_7d_eur": None,
                "low_eu_nm_eur": None,
                "composite_eur": None,
                "status": "error",
                "error": "Missing search query",
            }

        with requests.Session() as session:
            html, final_url, status, error = _fetch_html_with_retry(
                session,
                _CARDMARKET_SEARCH_URL,
                timeout=timeout,
                params={"searchString": query},
                retries=2,
            )
            if status != "ok" or html is None:
                return {
                    "trend_30d_eur": None,
                    "avg_7d_eur": None,
                    "low_eu_nm_eur": None,
                    "composite_eur": None,
                    "status": status,
                    "error": error,
                }

            soup = _make_soup(html)
            if not _is_product_page(soup, final_url):
                product_url = _pick_best_product_url(soup, card)
                if not product_url:
                    return {
                        "trend_30d_eur": None,
                        "avg_7d_eur": None,
                        "low_eu_nm_eur": None,
                        "composite_eur": None,
                        "status": "ok",
                        "error": None,
                    }

                prod_html, _, prod_status, prod_error = _fetch_html_with_retry(
                    session,
                    product_url,
                    timeout=timeout,
                    retries=2,
                )
                if prod_status != "ok" or prod_html is None:
                    return {
                        "trend_30d_eur": None,
                        "avg_7d_eur": None,
                        "low_eu_nm_eur": None,
                        "composite_eur": None,
                        "status": prod_status,
                        "error": prod_error,
                    }
                soup = _make_soup(prod_html)

        trend_30d, avg_7d = _extract_dl_metrics(soup)
        low_eu_nm = _extract_low_eu_nm(soup)
        composite = _compute_composite(trend_30d, avg_7d, low_eu_nm)

        return {
            "trend_30d_eur": trend_30d,
            "avg_7d_eur": avg_7d,
            "low_eu_nm_eur": low_eu_nm,
            "composite_eur": composite,
            "status": "ok",
            "error": None,
        }
    except Exception as exc:
        logger.exception("Unexpected error scraping Cardmarket: %s", exc)
        return {
            "trend_30d_eur": None,
            "avg_7d_eur": None,
            "low_eu_nm_eur": None,
            "composite_eur": None,
            "status": "error",
            "error": str(exc),
        }
