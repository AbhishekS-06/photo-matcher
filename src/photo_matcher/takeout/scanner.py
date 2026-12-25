"""Scan a Google Takeout export straight from its zip files (nothing is extracted).

READ-ONLY: zips are opened for reading only.
"""

from __future__ import annotations

import json
import struct
import zipfile
from dataclasses import replace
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
_EXIF_IFD, _MAKERNOTE, _APPLE_CONTENT_ID = 0x8769, 0x927C, 0x0011


def taken_time(sidecar: dict) -> datetime | None:
    """photoTakenTime is a UTC epoch string; missing or 0 means unknown."""
    ts = int(sidecar.get("photoTakenTime", {}).get("timestamp") or 0)
    return datetime.fromtimestamp(ts, timezone.utc) if ts else None


def apple_content_id(makernote: bytes) -> str | None:
    """Live Photo ID (tag 0x11) from an Apple MakerNote; the paired video carries the same ID."""
    if not makernote.startswith(b"Apple iOS\0"):
        return None
    order = ">" if makernote[12:14] == b"MM" else "<"
    (count,) = struct.unpack_from(order + "H", makernote, 14)
    for i in range(count):
        entry = 16 + 12 * i
        tag, typ, n, offset = struct.unpack_from(order + "HHII", makernote, entry)
        if tag == _APPLE_CONTENT_ID and typ == 2:  # type 2 = ASCII; offsets are from the MakerNote start
            raw = makernote[offset : offset + n] if n > 4 else makernote[entry + 8 : entry + 8 + n]
            return raw.rstrip(b"\0").decode("ascii", "replace") or None
    return None


def image_info(f: IO[bytes]) -> tuple[int | None, int | None, str | None]:
    """(width, height, Live Photo content ID). Stored pixel size, EXIF rotation not applied."""
    try:
        with Image.open(f) as im:
            note = im.getexif().get_ifd(_EXIF_IFD).get(_MAKERNOTE)
            return *im.size, apple_content_id(note) if isinstance(note, bytes) else None
    except Exception:  # corrupt or unsupported file: unknown, keep scanning
        return None, None, None


def join_live_photos(assets: list[MediaAsset], content_ids: dict[str, str]) -> list[MediaAsset]:
    """Fold each Live Photo video into its still (same content ID), matching how iCloud stores them."""
    stills: dict[str, str] = {}
    for a in assets:
        if a.kind is Kind.PHOTO and a.id in content_ids:
            stills.setdefault(content_ids[a.id], a.id)  # copies (e.g. -edited) share the ID: first one wins

    video_size: dict[str, int | None] = {}
    joined: set[str] = set()
    for a in assets:
        still = stills.get(content_ids.get(a.id, ""))
        if a.kind is Kind.VIDEO and still:
            video_size[still] = a.size_bytes
            joined.add(a.id)

    return [
        replace(a, is_live=True, live_video_size_bytes=video_size[a.id]) if a.id in video_size else a
        for a in assets
        if a.id not in joined
    ]


def zip_index(folder: Path | str) -> tuple[dict[str, Path], dict[str, int]]:
    """(member name -> zip it's in, member name -> uncompressed size) across every takeout-*.zip."""
    zips = sorted(Path(folder).expanduser().glob("takeout-*.zip"))
    if not zips:
        raise FileNotFoundError(f"No takeout-*.zip files in {folder}")
    where: dict[str, Path] = {}
    sizes: dict[str, int] = {}
    for z in zips:
        with zipfile.ZipFile(z) as zf:
            for info in zf.infolist():
                if not info.is_dir():
                    where[info.filename] = z
                    sizes[info.filename] = info.file_size
    return where, sizes


def scan_takeout(folder: Path | str) -> tuple[list[MediaAsset], list[str]]:
    """Return (assets, skipped) for every takeout-*.zip in folder. skipped = non-media files."""
    # A sidecar can land in a different zip than its photo, so index every zip first.
    where, sizes = zip_index(folder)
    pairs = pair_sidecars(where)
    open_zips = {z: zipfile.ZipFile(z) for z in set(where.values())}
    try:
        assets, skipped, content_ids = [], [], {}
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
                    width, height, content_id = image_info(f)
                else:
                    duration, created, content_id = video_info(f)
                    date_taken = date_taken or created  # header date only when there's no sidecar
            if content_id:
                content_ids[name] = content_id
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
        return join_live_photos(assets, content_ids), skipped
    finally:
        for zf in open_zips.values():
            zf.close()
