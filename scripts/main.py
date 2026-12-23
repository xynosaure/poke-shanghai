"""Main data pipeline orchestrator for Pokémon S-Chinese (Shanghai) arbitrage."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import json
import logging
import os
from pathlib import Path
import sys
import time
from typing import Any

# Ensure project root is on sys.path when invoked via `python scripts/main.py`
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from scripts.clean_and_price import (  # noqa: E402
    CUSTOMS_ALLOWANCE_EUR,
    CUSTOMS_VAT_RATE,
    GRADING_COST_EUR,
    NEGOTIATE_MIN_MARGIN,
    PSA9_FACTOR,
    PSA10_HIT_RATE,
    RESALE_FEE_RATE,
    TARGET_NET_MARGIN,
    price_card,
)
from scripts.fetch_images import ensure_card_image  # noqa: E402
from scripts.scraper_cardmarket import scrape_cardmarket  # noqa: E402
from scripts.scraper_ebay import scrape_ebay_sold  # noqa: E402
from scripts.scraper_fx import fetch_fx_rates  # noqa: E402
from scripts.scraper_pricecharting import scrape_pricecharting  # noqa: E402

logger = logging.getLogger("poke.pipeline")

_SHANGHAI_TZ = timezone(timedelta(hours=8), name="CST")


def configure_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def load_watchlist(watchlist_path: Path) -> dict[str, Any]:
    if not watchlist_path.is_file():
        raise FileNotFoundError(f"Watchlist file not found: {watchlist_path}")
    with watchlist_path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or not isinstance(data.get("cards"), list):
        raise ValueError("Invalid watchlist.json structure: expected root object with 'cards' list")
    return data


def _to_relative_posix(path_str: str, root: Path) -> str:
    """Normalize local asset paths to relative POSIX paths (e.g. 'assets/cards/<id>.webp')."""
    if not path_str:
        return ""
    candidate = Path(path_str)
    try:
        if candidate.is_absolute():
            return candidate.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        pass
    return candidate.as_posix().lstrip("./")


def _resolve_local_image_only(card: dict[str, Any], cards_dir: Path, root: Path) -> dict[str, Any]:
    """Inspect existing local WebP/SVG assets without performing network downloads."""
    card_id = str(card.get("id", "")).strip()
    webp_file = cards_dir / f"{card_id}.webp"
    svg_file = cards_dir / f"{card_id}.svg"
    svg_rel = _to_relative_posix(str(svg_file), root)
    webp_rel = _to_relative_posix(str(webp_file), root)

    if webp_file.is_file() and 0 < webp_file.stat().st_size <= 80_000:
        return {
            "image": webp_rel,
            "fallback_image": svg_rel,
            "bytes": webp_file.stat().st_size,
            "status": "webp_cached",
        }
    return {
        "image": svg_rel,
        "fallback_image": svg_rel,
        "bytes": svg_file.stat().st_size if svg_file.is_file() else 0,
        "status": "svg_local",
    }


def _process_single_card(
    index: int,
    card: dict[str, Any],
    fx: dict[str, Any],
    cards_dir: Path,
    root: Path,
    dry_run: bool = False,
    skip_images: bool = False,
) -> tuple[int, dict[str, Any]]:
    card_id = str(card.get("id", f"card-{index}"))
    t0 = time.perf_counter()

    ebay_raw_res: dict[str, Any] = {"prices_eur": [], "count": 0, "status": "skipped", "error": None}
    ebay_psa10_res: dict[str, Any] = {"prices_eur": [], "count": 0, "status": "skipped", "error": None}
    cm_res: dict[str, Any] = {"status": "skipped", "error": None}
    pc_res: dict[str, Any] = {"status": "skipped", "error": None}

    if not dry_run:
        try:
            ebay_raw_res = scrape_ebay_sold(card, fx, mode="raw")
        except Exception as exc:
            logger.warning("[%s] eBay raw scraper error: %s", card_id, exc)
            ebay_raw_res = {"prices_eur": [], "count": 0, "status": "error", "error": str(exc)}

        try:
            ebay_psa10_res = scrape_ebay_sold(card, fx, mode="psa10")
        except Exception as exc:
            logger.warning("[%s] eBay PSA 10 scraper error: %s", card_id, exc)
            ebay_psa10_res = {"prices_eur": [], "count": 0, "status": "error", "error": str(exc)}

        try:
            cm_res = scrape_cardmarket(card)
        except Exception as exc:
            logger.warning("[%s] Cardmarket scraper error: %s", card_id, exc)
            cm_res = {"status": "error", "error": str(exc)}

        try:
            pc_res = scrape_pricecharting(card, fx)
        except Exception as exc:
            logger.warning("[%s] PriceCharting scraper error: %s", card_id, exc)
            pc_res = {"status": "error", "error": str(exc)}

    if dry_run or skip_images:
        img_info = _resolve_local_image_only(card, cards_dir, root)
    else:
        try:
            raw_img_info = ensure_card_image(card, output_dir=str(cards_dir))
            img_info = {
                **raw_img_info,
                "image": _to_relative_posix(str(raw_img_info.get("image", "")), root),
                "fallback_image": _to_relative_posix(str(raw_img_info.get("fallback_image", "")), root),
            }
        except Exception as exc:
            logger.warning("[%s] Image pipeline error: %s", card_id, exc)
            img_info = _resolve_local_image_only(card, cards_dir, root)

    priced = price_card(
        card=card,
        fx=fx,
        ebay_raw=ebay_raw_res,
        ebay_psa10=ebay_psa10_res,
        cardmarket=cm_res,
        pricecharting=pc_res,
        image_info=img_info,
    )

    elapsed = time.perf_counter() - t0
    logger.info(
        "[%s] raw=%.2f EUR (max %d CNY) | psa10=%.2f EUR (x%.2f, EV=%.2f EUR) | live_src=%d | %.2fs",
        card_id,
        priced["raw_eur"],
        priced["max_buy_cny"],
        priced["psa10_eur"],
        priced["psa10_multiplier"],
        priced["psa10_ev_net_eur"],
        priced["sources"]["live_sources_count"],
        elapsed,
    )
    return index, priced


def atomic_write_json(output_path: Path, payload: dict[str, Any]) -> None:
    """Write JSON atomically via `<output_path>.tmp` followed by `os.replace`."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_name(f"{output_path.name}.tmp")
    serialized = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    try:
        with tmp_path.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(serialized)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, output_path)
    except Exception:
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass
        raise


def build_dataset(
    watchlist: dict[str, Any],
    root: Path = _PROJECT_ROOT,
    dry_run: bool = False,
    skip_images: bool = False,
    max_workers: int = 6,
) -> dict[str, Any]:
    now_utc = datetime.now(timezone.utc).replace(microsecond=0)
    updated_at = now_utc.isoformat().replace("+00:00", "Z")
    updated_at_shanghai = now_utc.astimezone(_SHANGHAI_TZ).strftime("%Y-%m-%d %H:%M CST")

    fx_fallback = watchlist.get("fx_fallback") or {
        "EUR_CNY": 7.17,
        "USD_CNY": 6.71,
        "USD_EUR": 0.935,
    }

    if dry_run:
        fx = {
            "EUR_CNY": float(fx_fallback.get("EUR_CNY", 7.17)),
            "USD_CNY": float(fx_fallback.get("USD_CNY", 6.71)),
            "USD_EUR": float(fx_fallback.get("USD_EUR", 0.935)),
            "source": "dry-run-fallback",
            "updated_at": updated_at,
        }
        logger.info("Dry-run enabled: using static FX rates EUR_CNY=%.4f", fx["EUR_CNY"])
    else:
        fx = fetch_fx_rates()
        logger.info(
            "FX rates ready (source=%s): EUR_CNY=%.4f | USD_CNY=%.4f | USD_EUR=%.4f",
            fx.get("source"),
            fx.get("EUR_CNY", 0.0),
            fx.get("USD_CNY", 0.0),
            fx.get("USD_EUR", 0.0),
        )

    cards_input: list[dict[str, Any]] = list(watchlist.get("cards", []))
    cards_dir = root / "assets" / "cards"
    indexed_results: list[tuple[int, dict[str, Any]]] = []

    logger.info(
        "Starting parallel pricing for %d cards (max_workers=%d, dry_run=%s, skip_images=%s)",
        len(cards_input),
        max_workers,
        dry_run,
        skip_images,
    )

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(
                _process_single_card,
                idx,
                card,
                fx,
                cards_dir,
                root,
                dry_run,
                skip_images,
            ): (idx, card)
            for idx, card in enumerate(cards_input)
        }

        for future in as_completed(futures):
            idx, card = futures[future]
            card_id = str(card.get("id", f"card-{idx}"))
            try:
                res_idx, priced_card = future.result()
                indexed_results.append((res_idx, priced_card))
            except Exception as exc:
                logger.exception("[%s] Worker failed unexpectedly; falling back to reference pricing: %s", card_id, exc)
                fallback_card = price_card(
                    card=card,
                    fx=fx,
                    ebay_raw={},
                    ebay_psa10={},
                    cardmarket={},
                    pricecharting={},
                    image_info=_resolve_local_image_only(card, cards_dir, root),
                )
                indexed_results.append((idx, fallback_card))

    indexed_results.sort(key=lambda pair: pair[0])
    priced_cards = [card_obj for _, card_obj in indexed_results]

    for card_obj in priced_cards:
        card_obj["updated_at"] = updated_at

    stats = {
        "total_cards": len(priced_cards),
        "discovery_cards": sum(1 for c in priced_cards if c.get("is_discovery")),
        "budget_under_500_cny": sum(1 for c in priced_cards if int(c.get("max_buy_cny", 0)) < 500),
        "psa10_profitable_count": sum(1 for c in priced_cards if c.get("psa10_profitable")),
        "live_priced_cards": sum(
            1 for c in priced_cards if int(c.get("sources", {}).get("live_sources_count", 0)) > 0
        ),
    }

    return {
        "schema_version": str(watchlist.get("schema_version", "1.0.0")),
        "updated_at": updated_at,
        "updated_at_shanghai": updated_at_shanghai,
        "fx": {
            "EUR_CNY": float(fx.get("EUR_CNY", 7.17)),
            "USD_CNY": float(fx.get("USD_CNY", 6.71)),
            "USD_EUR": float(fx.get("USD_EUR", 0.935)),
            "source": str(fx.get("source", "fallback-static")),
            "updated_at": str(fx.get("updated_at", updated_at)),
        },
        "params": {
            "resale_fee_rate": RESALE_FEE_RATE,
            "target_net_margin": TARGET_NET_MARGIN,
            "negotiate_min_margin": NEGOTIATE_MIN_MARGIN,
            "grading_cost_eur": GRADING_COST_EUR,
            "psa10_hit_rate": PSA10_HIT_RATE,
            "psa9_factor": PSA9_FACTOR,
            "customs_allowance_eur": CUSTOMS_ALLOWANCE_EUR,
            "customs_vat_rate": CUSTOMS_VAT_RATE,
        },
        "stats": stats,
        "spots": list(watchlist.get("spots", [])),
        "cards": priced_cards,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Update Pokémon S-Chinese arbitrage dataset (data.json)."
    )
    parser.add_argument(
        "--watchlist",
        type=Path,
        default=_PROJECT_ROOT / "watchlist.json",
        help="Path to watchlist.json (default: ./watchlist.json)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=_PROJECT_ROOT / "data.json",
        help="Path to output data.json (default: ./data.json)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run pipeline offline using fallback prices without overwriting data.json",
    )
    parser.add_argument(
        "--skip-images",
        action="store_true",
        help="Skip remote image downloads and use cached WebP / local SVG visuals",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=6,
        help="Maximum ThreadPoolExecutor workers (default: 6)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable debug logging",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    configure_logging(verbose=args.verbose)

    start = time.perf_counter()
    watchlist = load_watchlist(args.watchlist)
    workers = max(1, min(int(args.workers), 16))

    dataset = build_dataset(
        watchlist=watchlist,
        root=_PROJECT_ROOT,
        dry_run=args.dry_run,
        skip_images=args.skip_images,
        max_workers=workers,
    )

    if args.dry_run:
        logger.info(
            "Dry-run completed in %.2fs (data.json not modified). Stats: %s",
            time.perf_counter() - start,
            dataset["stats"],
        )
        return 0

    atomic_write_json(args.output, dataset)
    logger.info(
        "Wrote %s atomically in %.2fs. Stats: %s",
        args.output,
        time.perf_counter() - start,
        dataset["stats"],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
