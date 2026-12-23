"""Import user-supplied S-Chinese card scans from cards_import/ into assets/cards/*.webp,
sync data.json (images + spots coordinates), and refresh sw.js precache manifest.

Usage:
    python -m scripts.import_custom_images
"""

from __future__ import annotations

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


def _update_service_worker(sw_path: Path, card_image_paths: list[str], bump_version: bool = True) -> str:
    """Update CARD_ASSETS list in sw.js and optionally bump CACHE_NAME so Safari refreshes assets."""
    text = sw_path.read_text(encoding="utf-8")

    if bump_version:
        match = re.search(r"const CACHE_NAME = 'pkm-sh-v(\d+)';", text)
        if match:
            current_v = int(match.group(1))
            next_name = f"pkm-sh-v{current_v + 1}"
            text = re.sub(
                r"const CACHE_NAME = 'pkm-sh-v\d+';",
                f"const CACHE_NAME = '{next_name}';",
                text,
                count=1,
            )

    assets_lines = ",\n".join(f"  './{path}'" for path in card_image_paths)
    replacement_block = f"const CARD_ASSETS = [\n{assets_lines}\n];"

    if re.search(r"const CARD_ASSETS = \[[\s\S]*?\];", text):
        text = re.sub(r"const CARD_ASSETS = \[[\s\S]*?\];", replacement_block, text, count=1)
    elif re.search(r"const CARD_ASSETS = .*?;", text):
        text = re.sub(r"const CARD_ASSETS = .*?;", replacement_block, text, count=1)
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

    results_by_id: dict[str, dict[str, Any]] = {}
    ordered_assets: list[str] = []
    imported: list[str] = []
    cached: list[str] = []
    missing: list[str] = []

    for card in watchlist.get("cards", []):
        card_id = str(card.get("id", "")).strip()
        if not card_id:
            continue
        info = ensure_card_image(
            card,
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
        results_by_id[card_id] = normalized
        ordered_assets.append(rel_img)

        if normalized["status"] == "webp_custom":
            imported.append(f"{card_id} ({normalized['bytes'] / 1024:.1f} Ko)")
        elif normalized["status"] in ("webp_cached", "webp_downloaded"):
            cached.append(f"{card_id} ({normalized['bytes'] / 1024:.1f} Ko)")
        else:
            missing.append(card_id)

    # Sync images and spots (with lat/lng/maps_query) into data.json
    for card in data.get("cards", []):
        cid = str(card.get("id", ""))
        if cid in results_by_id:
            card["image"] = results_by_id[cid]["image"]
            card["fallback_image"] = results_by_id[cid]["fallback_image"]
            card["image_status"] = results_by_id[cid]["status"]

    if watchlist.get("spots"):
        data["spots"] = watchlist["spots"]

    _atomic_write_text(data_path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    cache_name = _update_service_worker(sw_path, ordered_assets, bump_version=bump_sw_version)

    return {
        "total": len(ordered_assets),
        "imported": imported,
        "cached": cached,
        "missing": missing,
        "cache_name": cache_name,
    }


def main() -> int:
    summary = sync_custom_images()
    real_count = len(summary["imported"]) + len(summary["cached"])
    print(f"Visuels WebP actifs : {real_count}/{summary['total']} (cache SW: {summary['cache_name']})")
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
