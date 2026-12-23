"""Card image fetch, optimization (WebP <= 80 KB), and local SVG fallback pipeline."""

from __future__ import annotations

import io
import os
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

try:
    from PIL import Image
except ImportError:  # pragma: no cover - optional dependency
    Image = None  # type: ignore[assignment]

_DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
    ),
    "Accept": "image/avif,image/webp,image/png,image/jpeg,*/*;q=0.8",
}

_QUALITY_STEPS = (85, 78, 70, 62, 55, 48)
_WIDTH_STEPS = (480, 360)


def _posix_path(path: Path) -> str:
    return path.as_posix()


def _download_bytes(url: str, timeout: float = 12.0, max_download_bytes: int = 8_000_000) -> bytes | None:
    if not isinstance(url, str) or not url.startswith(("http://", "https://")):
        return None
    req = urllib.request.Request(url, headers=_DEFAULT_HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            if status != 200:
                return None
            data = resp.read(max_download_bytes + 1)
            if not data or len(data) > max_download_bytes:
                return None
            return data
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None


def _encode_webp_under_limit(raw_bytes: bytes, max_bytes: int) -> bytes | None:
    if Image is None:
        return None
    try:
        with Image.open(io.BytesIO(raw_bytes)) as src:
            if src.mode in ("RGBA", "LA", "PA"):
                bg = Image.new("RGB", src.size, (11, 15, 23))
                alpha = src.convert("RGBA")
                bg.paste(alpha, mask=alpha.split()[-1])
                base_img = bg
            elif src.mode == "P":
                base_img = src.convert("RGBA")
                bg = Image.new("RGB", base_img.size, (11, 15, 23))
                bg.paste(base_img, mask=base_img.split()[-1])
                base_img = bg
            else:
                base_img = src.convert("RGB")

            resampling = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.BICUBIC)

            for target_width in _WIDTH_STEPS:
                if base_img.width > target_width:
                    ratio = target_width / float(base_img.width)
                    new_height = max(1, int(round(base_img.height * ratio)))
                    work_img = base_img.resize((target_width, new_height), resampling)
                else:
                    work_img = base_img

                for quality in _QUALITY_STEPS:
                    buf = io.BytesIO()
                    work_img.save(buf, format="WEBP", quality=quality, method=6)
                    encoded = buf.getvalue()
                    if 0 < len(encoded) <= max_bytes:
                        return encoded
    except Exception:
        return None
    return None


def _atomic_write_bytes(dest: Path, payload: bytes) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.stem}_", suffix=".tmp", dir=str(dest.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, dest)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def ensure_card_image(
    card: dict[str, Any],
    output_dir: str = "assets/cards",
    max_bytes: int = 80_000,
) -> dict[str, Any]:
    """Ensure a lightweight local card visual exists, preferring cached/optimized WebP over SVG fallback."""
    card_id = str(card.get("id", "")).strip()
    if not card_id:
        raise ValueError("card['id'] is required")

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    webp_path = out_dir / f"{card_id}.webp"
    svg_path = out_dir / f"{card_id}.svg"
    svg_str = _posix_path(svg_path)
    webp_str = _posix_path(webp_path)

    # 1. Reuse cached WebP if valid and within size budget
    if webp_path.is_file():
        size = webp_path.stat().st_size
        if 0 < size <= max_bytes:
            return {
                "image": webp_str,
                "fallback_image": svg_str,
                "bytes": size,
                "status": "webp_cached",
            }

    # 2. Try downloading and compressing candidate image URLs if Pillow is available
    image_urls = card.get("image_urls") or []
    if Image is not None and isinstance(image_urls, (list, tuple)):
        for url in image_urls:
            raw_bytes = _download_bytes(str(url))
            if not raw_bytes:
                continue
            optimized = _encode_webp_under_limit(raw_bytes, max_bytes=max_bytes)
            if optimized is not None:
                _atomic_write_bytes(webp_path, optimized)
                return {
                    "image": webp_str,
                    "fallback_image": svg_str,
                    "bytes": len(optimized),
                    "status": "webp_downloaded",
                }

    # 3. Clean fallback to local SVG visual
    svg_size = svg_path.stat().st_size if svg_path.is_file() else 0
    return {
        "image": svg_str,
        "fallback_image": svg_str,
        "bytes": svg_size,
        "status": "svg_fallback",
    }
