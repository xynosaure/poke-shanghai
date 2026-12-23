from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import logging
import random
import re
import time
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup, FeatureNotFound
import requests

logger = logging.getLogger(__name__)

_PC_BASE = "https://www.pricecharting.com"
_PC_SEARCH_URL = "https://www.pricecharting.com/search-products"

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
    "verify you are human",
    "g-recaptcha",
    "h-captcha",
    "access denied",
    "too many requests",
)

_VOLUME_LINE_RE = re.compile(
    r"(?:volume\s*[:\-]?\s*)?(?:(\d+(?:[.,]\d+)?)\s+sales?\s+per\s+(day|week|month|year)|rare|very\s+rare|daily|weekly|monthly)",
    re.IGNORECASE,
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
    if "captcha" in lower and "used_price" not in lower and "games_table" not in lower:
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
            "Accept-Language": "en-US,en;q=0.9",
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
                logger.warning("PriceCharting returned 429 (attempt %d/%d)", attempt + 1, retries + 1)
                if attempt < retries:
                    time.sleep(wait)
                    continue
                return None, resp.url, "blocked", "HTTP 429 Too Many Requests"

            if code == 403:
                logger.warning("PriceCharting returned 403 Forbidden (attempt %d/%d)", attempt + 1, retries + 1)
                if attempt < retries:
                    time.sleep((1.2 * (2**attempt)) + random.uniform(0.2, 0.5))
                    continue
                return None, resp.url, "blocked", "HTTP 403 Forbidden"

            if code >= 500:
                last_error = f"HTTP {code}"
                logger.warning("PriceCharting returned %d (attempt %d/%d)", code, attempt + 1, retries + 1)
                if attempt < retries:
                    time.sleep((1.0 * (2**attempt)) + random.uniform(0.1, 0.4))
                    continue
                return None, resp.url, "error", last_error

            if code != 200:
                return None, resp.url, "error", f"HTTP {code}"

            if _is_blocked_html(resp.text, code):
                logger.warning("PriceCharting bot-wall/captcha detected (attempt %d/%d)", attempt + 1, retries + 1)
                if attempt < retries:
                    time.sleep((1.2 * (2**attempt)) + random.uniform(0.2, 0.6))
                    continue
                return None, resp.url, "blocked", "Bot-wall or captcha detected"

            return resp.text, resp.url, "ok", None

        except requests.Timeout as exc:
            last_error = f"Timeout: {exc}"
            logger.warning("PriceCharting request timeout (attempt %d/%d)", attempt + 1, retries + 1)
        except requests.RequestException as exc:
            last_error = f"Request error: {exc}"
            logger.warning("PriceCharting request error (attempt %d/%d): %s", attempt + 1, retries + 1, exc)

        if attempt < retries:
            time.sleep((1.0 * (2**attempt)) + random.uniform(0.1, 0.4))

    return None, url, "error", last_error or "Unknown request error"


def _is_product_page(soup: BeautifulSoup, final_url: str) -> bool:
    if soup.select_one("#used_price, #manual_only_price"):
        return True
    return "/game/" in final_url and not soup.select_one("table#games_table")


def _pick_best_result_url(soup: BeautifulSoup, card: dict[str, Any]) -> str | None:
    rows = soup.select("table#games_table tbody tr, table#games_table tr")
    links = [r.select_one("a[href*='/game/']") for r in rows] if rows else []
    anchors = [a for a in links if a is not None]
    if not anchors:
        anchors = soup.select("a[href*='/game/']")

    tokens: list[str] = []
    for key in ("set_code", "card_number", "number", "code", "name"):
        val = card.get(key)
        if isinstance(val, str) and val.strip():
            tokens.extend(t.lower() for t in re.split(r"[\s/]+", val.strip()) if len(t) >= 2)

    candidates: list[tuple[int, str]] = []
    seen_hrefs: set[str] = set()

    for a in anchors:
        href = a.get("href")
        if not href or not isinstance(href, str) or href in seen_hrefs:
            continue
        seen_hrefs.add(href)

        row = a.find_parent("tr")
        context = (row.get_text(" ", strip=True) if row else a.get_text(" ", strip=True)).lower()
        combined = f"{href.lower()} {context}"

        score = 0
        if "pokemon" in combined:
            score += 2
        if "chinese" in combined or "s-chinese" in combined:
            score += 6
        for tok in tokens:
            if tok in combined:
                score += 4

        candidates.append((score, urljoin(_PC_BASE, href)))

    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def _parse_usd_price(text: str | None) -> float | None:
    if not text:
        return None
    cleaned = text.strip()
    if not cleaned or cleaned in ("-", "--", "N/A", "n/a"):
        return None
    match = re.search(r"\$?\s*(\d[\d,]*\.?\d*)", cleaned)
    if not match:
        return None
    try:
        val = float(match.group(1).replace(",", ""))
        return val if val > 0 else None
    except ValueError:
        return None


def _extract_price_by_id(soup: BeautifulSoup, element_id: str) -> float | None:
    el = soup.select_one(f"#{element_id} .price, #{element_id}")
    if el is None:
        return None
    return _parse_usd_price(el.get_text(" ", strip=True))


def _estimate_volume_score(soup: BeautifulSoup) -> str | None:
    candidates: list[str] = []
    for el in soup.select("#volume, .volume, td.details, p, span, td"):
        txt = " ".join(el.get_text(" ", strip=True).split())
        if txt and len(txt) <= 120:
            lower = txt.lower()
            if any(k in lower for k in ("sale per", "sales per", "volume", "rare", "daily", "weekly", "monthly")):
                candidates.append(txt)

    if not candidates:
        candidates.append(" ".join(soup.get_text(" ", strip=True).split()))

    for text in candidates:
        match = _VOLUME_LINE_RE.search(text)
        if not match:
            continue
        raw_full = match.group(0).lower()
        count_str = match.group(1)
        unit = (match.group(2) or "").lower()

        if unit == "day" or "daily" in raw_full:
            return "Élevée"
        if unit == "week" or "weekly" in raw_full:
            try:
                count = float(count_str.replace(",", ".")) if count_str else 1.0
            except ValueError:
                count = 1.0
            return "Élevée" if count >= 4 else "Moyenne"
        if unit == "month" or "monthly" in raw_full:
            try:
                count = float(count_str.replace(",", ".")) if count_str else 1.0
            except ValueError:
                count = 1.0
            return "Moyenne" if count >= 3 else "Faible"
        if unit == "year" or "rare" in raw_full:
            return "Faible"

    return None


def scrape_pricecharting(
    card: dict[str, Any],
    fx: dict[str, Any],
    timeout: int = 12,
) -> dict[str, Any]:
    """Scrape PriceCharting Ungraded (raw) and PSA 10 prices in EUR plus volume score."""
    try:
        query = str(
            card.get("pricecharting_query")
            or card.get("search_query")
            or card.get("name")
            or ""
        ).strip()
        if not query:
            return {
                "raw_eur": None,
                "psa10_eur": None,
                "volume_score": None,
                "status": "error",
                "error": "Missing search query",
            }

        with requests.Session() as session:
            html, final_url, status, error = _fetch_html_with_retry(
                session,
                _PC_SEARCH_URL,
                timeout=timeout,
                params={"type": "prices", "q": query},
                retries=2,
            )
            if status != "ok" or html is None:
                return {
                    "raw_eur": None,
                    "psa10_eur": None,
                    "volume_score": None,
                    "status": status,
                    "error": error,
                }

            soup = _make_soup(html)
            if not _is_product_page(soup, final_url):
                product_url = _pick_best_result_url(soup, card)
                if not product_url:
                    return {
                        "raw_eur": None,
                        "psa10_eur": None,
                        "volume_score": None,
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
                        "raw_eur": None,
                        "psa10_eur": None,
                        "volume_score": None,
                        "status": prod_status,
                        "error": prod_error,
                    }
                soup = _make_soup(prod_html)

        usd_eur = float((fx or {}).get("USD_EUR", 0.935) or 0.935)
        raw_usd = _extract_price_by_id(soup, "used_price")
        psa10_usd = _extract_price_by_id(soup, "manual_only_price")

        raw_eur = round(raw_usd * usd_eur, 2) if raw_usd is not None else None
        psa10_eur = round(psa10_usd * usd_eur, 2) if psa10_usd is not None else None
        volume_score = _estimate_volume_score(soup)

        return {
            "raw_eur": raw_eur,
            "psa10_eur": psa10_eur,
            "volume_score": volume_score,
            "status": "ok",
            "error": None,
        }
    except Exception as exc:
        logger.exception("Unexpected error scraping PriceCharting: %s", exc)
        return {
            "raw_eur": None,
            "psa10_eur": None,
            "volume_score": None,
            "status": "error",
            "error": str(exc),
        }
