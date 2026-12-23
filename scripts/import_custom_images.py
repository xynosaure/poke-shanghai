"""Import user-supplied S-Chinese card scans from cards_import/ into assets/cards/*.webp,
sync data.json (including newly added watchlist cards + spots coordinates), and refresh sw.js.

Usage:
    python -m scripts.import_custom_images
"""

from __future__ import annotations

import html
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Any

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from scripts.clean_and_price import price_card  # noqa: E402
from scripts.fetch_images import ensure_card_image  # noqa: E402


def _atomic_write_text(dest: Path, content: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.stem}_", suffix=".tmp", dir=str(dest.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, dest)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _ensure_placeholder_svg(card: dict[str, Any], cards_dir: Path) -> None:
    """Create a minimalist typographic SVG fallback if it doesn't exist yet."""
    card_id = str(card.get("id", "")).strip()
    svg_path = cards_dir / f"{card_id}.svg"
    if svg_path.is_file():
        return

    set_code = html.escape(str(card.get("set_code", "")))
    rarity = html.escape(str(card.get("rarity", "")))
    name_fr = html.escape(str(card.get("name_fr", "")))
    ref = html.escape(str(card.get("reference", card.get("card_number", ""))))
    parts = str(card.get("name_cn", "")).split(" ", 1)
    cn_line1 = html.escape(parts[0])
    cn_line2 = html.escape(parts[1]) if len(parts) > 1 else ""

    cn_text_block = (
        f'<text x="160" y="214" text-anchor="middle" font-family="-apple-system, BlinkMacSystemFont, '
        f'\'PingFang SC\', \'Hiragino Sans GB\', \'Microsoft YaHei\', sans-serif" font-size="24" '
        f'font-weight="700" fill="#f2f3f5">{cn_line1}</text>'
        + (
            f'\n  <text x="160" y="246" text-anchor="middle" font-family="-apple-system, BlinkMacSystemFont, '
            f'\'PingFang SC\', \'Hiragino Sans GB\', \'Microsoft YaHei\', sans-serif" font-size="14" '
            f'font-weight="600" fill="#c4b08a">{cn_line2}</text>'
            if cn_line2
            else ""
        )
    )

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 448" width="320" height="448">
  <rect width="320" height="448" rx="16" fill="#181a1f"/>
  <rect x="10" y="10" width="300" height="428" rx="10" fill="none" stroke="#2d313a" stroke-width="1.5"/>
  <text x="26" y="38" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="12" font-weight="700" letter-spacing="0.8" fill="#a1a6b0">{set_code}</text>
  <text x="294" y="38" text-anchor="end" font-family="-apple-system, BlinkMacSystemFont, 'SF Pro Text', sans-serif" font-size="11" font-weight="600" fill="#6e7480">S-CN</text>
  <line x1="26" y1="52" x2="294" y2="52" stroke="#262932" stroke-width="1"/>
  <rect x="26" y="108" width="268" height="200" rx="8" fill="#131519" stroke="#262932" stroke-width="1"/>
  {cn_text_block}
  <text x="160" y="282" text-anchor="middle" font-family="-apple-system, BlinkMacSystemFont, 'SF Pro Text', sans-serif" font-size="10" font-weight="500" letter-spacing="0.4" fill="#6e7480">Visuel S-Chinese à importer</text>
  <line x1="26" y1="352" x2="294" y2="352" stroke="#262932" stroke-width="1"/>
  <text x="26" y="380" font-family="-apple-system, BlinkMacSystemFont, 'SF Pro Text', sans-serif" font-size="14" font-weight="700" fill="#f2f3f5">{name_fr}</text>
  <text x="26" y="402" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="12" font-weight="600" fill="#c4b08a">{ref}</text>
  <text x="294" y="402" text-anchor="end" font-family="-apple-system, BlinkMacSystemFont, 'SF Pro Text', sans-serif" font-size="10" font-weight="600" fill="#6e7480">{rarity}</text>
</svg>
'''
    _atomic_write_text(svg_path, svg)


def _update_service_worker(
    sw_path: Path,
    card_ids: list[str],
    card_image_paths: list[str],
    bump_version: bool = True,
) -> str:
    """Update CARD_IDS, CARD_ASSETS and CACHE_NAME in sw.js so Safari refreshes assets."""
    text = sw_path.read_text(encoding="utf-8")

    if bump_version:
        match = re.search(r"const CACHE_NAME = 'pkm-sh-v(\d+)';", text)
        if match:
            next_name = f"pkm-sh-v{int(match.group(1)) + 1}"
            text = re.sub(
                r"const CACHE_NAME = 'pkm-sh-v\d+';",
                f"const CACHE_NAME = '{next_name}';",
                text,
                count=1,
            )

    ids_lines = ",\n".join(f"  '{cid}'" for cid in card_ids)
    ids_block = f"const CARD_IDS = [\n{ids_lines}\n];"
    if re.search(r"const CARD_IDS = \[[\s\S]*?\];", text):
        text = re.sub(r"const CARD_IDS = \[[\s\S]*?\];", ids_block, text, count=1)

    assets_lines = ",\n".join(f"  './{path}'" for path in card_image_paths)
    assets_block = f"const CARD_ASSETS = [\n{assets_lines}\n];"
    if re.search(r"const CARD_ASSETS = \[[\s\S]*?\];", text):
        text = re.sub(r"const CARD_ASSETS = \[[\s\S]*?\];", assets_block, text, count=1)
    elif re.search(r"const CARD_ASSETS = .*?;", text):
        text = re.sub(r"const CARD_ASSETS = .*?;", assets_block, text, count=1)
    else:
        raise RuntimeError("Could not locate CARD_ASSETS declaration in sw.js")

    _atomic_write_text(sw_path, text)
    m_final = re.search(r"const CACHE_NAME = '([^']+)';", text)
    return m_final.group(1) if m_final else "unknown"


def sync_custom_images(
    root: Path = _PROJECT_ROOT,
    custom_dir_name: str = "cards_import",
    output_dir_name: str = "assets/cards",
    max_bytes: int = 80_000,
    bump_sw_version: bool = True,
) -> dict[str, Any]:
    watchlist_path = root / "watchlist.json"
    data_path = root / "data.json"
    sw_path = root / "sw.js"
    cards_dir = root / output_dir_name
    custom_dir = root / custom_dir_name

    watchlist = json.loads(watchlist_path.read_text(encoding="utf-8"))
    data = json.loads(data_path.read_text(encoding="utf-8"))
    fx = data.get("fx") or watchlist.get("fx_fallback") or {"EUR_CNY": 7.17, "USD_CNY": 6.71, "USD_EUR": 0.935}

    existing_by_id: dict[str, dict[str, Any]] = {
        str(c.get("id", "")): c for c in data.get("cards", []) if c.get("id")
    }

    ordered_ids: list[str] = []
    ordered_assets: list[str] = []
    ordered_cards: list[dict[str, Any]] = []
    imported: list[str] = []
    cached: list[str] = []
    missing: list[str] = []
    added_cards: list[str] = []

    for wl_card in watchlist.get("cards", []):
        card_id = str(wl_card.get("id", "")).strip()
        if not card_id:
            continue
        _ensure_placeholder_svg(wl_card, cards_dir)

        info = ensure_card_image(
            wl_card,
            output_dir=str(cards_dir),
            max_bytes=max_bytes,
            custom_dir=str(custom_dir),
        )
        img_abs = Path(info["image"])
        try:
            rel_img = img_abs.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            rel_img = f"{output_dir_name}/{img_abs.name}"
        fb_abs = Path(info["fallback_image"])
        try:
            rel_fb = fb_abs.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            rel_fb = f"{output_dir_name}/{fb_abs.name}"

        normalized = {
            "image": rel_img,
            "fallback_image": rel_fb,
            "bytes": int(info.get("bytes", 0)),
            "status": str(info.get("status", "svg_fallback")),
        }

        if card_id in existing_by_id:
            card_obj = existing_by_id[card_id]
            card_obj["image"] = normalized["image"]
            card_obj["fallback_image"] = normalized["fallback_image"]
            card_obj["image_status"] = normalized["status"]
        else:
            card_obj = price_card(
                card=wl_card,
                fx=fx,
                ebay_raw={},
                ebay_psa10={},
                cardmarket={},
                pricecharting={},
                image_info=normalized,
            )
            added_cards.append(card_id)

        ordered_ids.append(card_id)
        ordered_assets.append(rel_img)
        ordered_cards.append(card_obj)

        if normalized["status"] == "webp_custom":
            imported.append(f"{card_id} ({normalized['bytes'] / 1024:.1f} Ko)")
        elif normalized["status"] in ("webp_cached", "webp_downloaded"):
            cached.append(f"{card_id} ({normalized['bytes'] / 1024:.1f} Ko)")
        else:
            missing.append(card_id)

    data["cards"] = ordered_cards
    if watchlist.get("spots"):
        data["spots"] = watchlist["spots"]

    stats = data.setdefault("stats", {})
    stats["total_cards"] = len(ordered_cards)
    stats["discovery_cards"] = sum(1 for c in ordered_cards if c.get("is_discovery"))
    stats["budget_under_500_cny"] = sum(1 for c in ordered_cards if float(c.get("max_buy_cny", 0)) < 500)
    stats["psa10_profitable_count"] = sum(1 for c in ordered_cards if c.get("psa10_profitable"))

    _atomic_write_text(data_path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    cache_name = _update_service_worker(sw_path, ordered_ids, ordered_assets, bump_version=bump_sw_version)

    return {
        "total": len(ordered_assets),
        "imported": imported,
        "cached": cached,
        "missing": missing,
        "added_cards": added_cards,
        "cache_name": cache_name,
    }


def main() -> int:
    summary = sync_custom_images()
    real_count = len(summary["imported"]) + len(summary["cached"])
    print(f"Visuels WebP actifs : {real_count}/{summary['total']} (cache SW: {summary['cache_name']})")
    if summary["added_cards"]:
        print(f"Nouvelles cartes ajoutées à data.json : {', '.join(summary['added_cards'])}")
    if summary["imported"]:
        print("Nouveaux visuels importés depuis cards_import/ :")
        for item in summary["imported"]:
            print(f"  + {item}")
    if summary["cached"]:
        print("Visuels WebP déjà présents :")
        for item in summary["cached"]:
            print(f"  = {item}")
    if summary["missing"]:
        print(f"Cartes encore en placeholder minimaliste ({len(summary['missing'])}) :")
        for cid in summary["missing"]:
            print(f"  - {cid}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
