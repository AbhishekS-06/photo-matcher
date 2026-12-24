"""Scan a Google Takeout export straight from its zip files (nothing is extracted).

READ-ONLY: zips are opened for reading only.
"""

from __future__ import annotations

import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import IO

from PIL import Image
from pillow_heif import register_heif_opener

from ..models import Kind, MediaAsset, Source
from .sidecars import pair_sidecars
from .video import video_info

register_heif_opener()

IMAGE_EXTS = {".jpg", ".jpeg", ".heic", ".png", ".gif", ".webp", ".avif", ".dng", ".tif", ".tiff", ".bmp"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".3gp", ".avi", ".mkv", ".mpg"}


def taken_time(sidecar: dict) -> datetime | None:
    """photoTakenTime is a UTC epoch string; missing or 0 means unknown."""
    ts = int(sidecar.get("photoTakenTime", {}).get("timestamp") or 0)
    return datetime.fromtimestamp(ts, timezone.utc) if ts else None


def image_size(f: IO[bytes]) -> tuple[int | None, int | None]:
    """Stored pixel size (EXIF rotation not applied). Unreadable images give (None, None)."""
    try:
        with Image.open(f) as im:
            return im.size
    except Exception:  # corrupt or unsupported file: unknown size, keep scanning
        return None, None


def scan_takeout(folder: Path | str) -> tuple[list[MediaAsset], list[str]]:
    """Return (assets, skipped) for every takeout-*.zip in folder. skipped = non-media files."""
    zips = sorted(Path(folder).expanduser().glob("takeout-*.zip"))
    if not zips:
        raise FileNotFoundError(f"No takeout-*.zip files in {folder}")

    # A sidecar can land in a different zip than its photo, so index every zip first.
    where: dict[str, Path] = {}
    sizes: dict[str, int] = {}
    for z in zips:
        with zipfile.ZipFile(z) as zf:
            for info in zf.infolist():
                if not info.is_dir():
                    where[info.filename] = z
                    sizes[info.filename] = info.file_size

    pairs = pair_sidecars(where)
    open_zips = {z: zipfile.ZipFile(z) for z in zips}
    try:
        assets, skipped = [], []
        for name, sidecar_name in pairs.items():
            ext = PurePosixPath(name).suffix.lower()
            if ext not in IMAGE_EXTS | VIDEO_EXTS:
                skipped.append(name)
                continue
            sidecar = json.loads(open_zips[where[sidecar_name]].read(sidecar_name)) if sidecar_name else {}
            width = height = duration = None
            date_taken = taken_time(sidecar)
            with open_zips[where[name]].open(name) as f:
                if ext in IMAGE_EXTS:
                    width, height = image_size(f)
                else:
                    duration, created = video_info(f)
                    date_taken = date_taken or created  # header date only when there's no sidecar
            assets.append(
                MediaAsset(
                    source=Source.GOOGLE,
                    id=name,
                    filename=sidecar.get("title") or PurePosixPath(name).name,
                    kind=Kind.VIDEO if ext in VIDEO_EXTS else Kind.PHOTO,
                    date_taken=date_taken,
                    width=width,
                    height=height,
                    duration_s=duration,
                    size_bytes=sizes[name],
                    path=None,  # lives inside a zip, not on disk
                )
            )
        return assets, skipped
    finally:
        for zf in open_zips.values():
            zf.close()
