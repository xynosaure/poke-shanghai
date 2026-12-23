from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import logging
import random
import time
from typing import Any

import requests

logger = logging.getLogger(__name__)

FALLBACK_FX: dict[str, float] = {
    "EUR_CNY": 7.17,
    "USD_CNY": 6.71,
    "USD_EUR": 0.935,
}

_FRANKFURTER_URL = "https://api.frankfurter.app/latest?from=EUR&to=CNY,USD"
_ER_API_URL = "https://open.er-api.com/v6/latest/EUR"

_USER_AGENTS: tuple[str, ...] = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_7_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36 Edg/130.0.0.0",
)


def _utc_iso_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _parse_retry_after(header_value: str | None) -> float | None:
    if not header_value:
        return None
    raw = header_value.strip()
    try:
        seconds = float(raw)
        return min(max(seconds, 0.5), 15.0)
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


def _request_json_with_retry(
    url: str,
    timeout: int,
    retries: int = 2,
) -> dict[str, Any] | None:
    for attempt in range(retries + 1):
        headers = {
            "User-Agent": random.choice(_USER_AGENTS),
            "Accept": "application/json,text/plain;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,fr;q=0.8",
        }
        try:
            resp = requests.get(url, headers=headers, timeout=timeout)
            status = resp.status_code

            if status == 200:
                data = resp.json()
                if isinstance(data, dict):
                    return data
                logger.warning("Unexpected non-dict JSON from %s", url)
                return None

            if status == 429:
                wait = _parse_retry_after(resp.headers.get("Retry-After"))
                if wait is None:
                    wait = (1.0 * (2**attempt)) + random.uniform(0.1, 0.5)
                logger.warning("FX endpoint %s returned 429; attempt %d/%d", url, attempt + 1, retries + 1)
                if attempt < retries:
                    time.sleep(wait)
                    continue
                return None

            if status == 403:
                logger.warning("FX endpoint %s returned 403 Forbidden", url)
                return None

            if status >= 500:
                logger.warning("FX endpoint %s returned %d; attempt %d/%d", url, status, attempt + 1, retries + 1)
                if attempt < retries:
                    time.sleep((0.8 * (2**attempt)) + random.uniform(0.1, 0.4))
                    continue
                return None

            logger.warning("FX endpoint %s returned unexpected HTTP %d", url, status)
            return None

        except (requests.RequestException, ValueError) as exc:
            logger.warning("FX request error for %s (attempt %d/%d): %s", url, attempt + 1, retries + 1, exc)
            if attempt < retries:
                time.sleep((0.8 * (2**attempt)) + random.uniform(0.1, 0.4))
                continue
            return None

    return None


def _compute_fx_from_eur_rates(rates: dict[str, Any], source: str) -> dict[str, Any] | None:
    try:
        eur_cny = float(rates["CNY"])
        usd_per_eur = float(rates["USD"])
        if eur_cny <= 0 or usd_per_eur <= 0:
            return None
        usd_eur = 1.0 / usd_per_eur
        usd_cny = eur_cny / usd_per_eur
        return {
            "EUR_CNY": round(eur_cny, 6),
            "USD_CNY": round(usd_cny, 6),
            "USD_EUR": round(usd_eur, 6),
            "source": source,
            "updated_at": _utc_iso_now(),
        }
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
        logger.warning("Invalid FX rates payload from %s: %s", source, exc)
        return None


def fetch_fx_rates(timeout: int = 10) -> dict[str, Any]:
    """Fetch EUR/USD/CNY exchange rates with multi-provider fallback."""
    try:
        # Priority 1: Frankfurter
        frankfurter_data = _request_json_with_retry(_FRANKFURTER_URL, timeout=timeout, retries=2)
        if frankfurter_data and isinstance(frankfurter_data.get("rates"), dict):
            parsed = _compute_fx_from_eur_rates(frankfurter_data["rates"], source="frankfurter")
            if parsed is not None:
                return parsed

        # Priority 2: ExchangeRate-API
        er_data = _request_json_with_retry(_ER_API_URL, timeout=timeout, retries=2)
        if er_data and isinstance(er_data.get("rates"), dict):
            parsed = _compute_fx_from_eur_rates(er_data["rates"], source="er-api")
            if parsed is not None:
                return parsed
    except Exception as exc:
        logger.exception("Unexpected error while fetching FX rates: %s", exc)

    # Priority 3: Static fallback
    logger.warning("All FX providers failed; using static fallback rates")
    return {
        "EUR_CNY": FALLBACK_FX["EUR_CNY"],
        "USD_CNY": FALLBACK_FX["USD_CNY"],
        "USD_EUR": FALLBACK_FX["USD_EUR"],
        "source": "fallback-static",
        "updated_at": _utc_iso_now(),
    }
