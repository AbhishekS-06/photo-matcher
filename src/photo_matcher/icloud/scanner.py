"""Scan the local Photos library with osxphotos.

READ-ONLY. This module only calls osxphotos *query* APIs (PhotosDB, photos(),
PhotoInfo attributes). It must never call export, AppleScript or PhotoKit
mutation APIs, and must never open Photos.sqlite for writing. osxphotos reads
the database directly (or a temp copy of it while Photos holds the lock).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

from ..models import Kind, MediaAsset, Source

DEFAULT_LIBRARY = Path.home() / "Pictures" / "Photos Library.photoslibrary"


def _file_size(path: str | None) -> int | None:
    if not path:
        return None
    try:
        return os.path.getsize(path)
    except OSError:
        return None


def photo_to_asset(p: Any) -> MediaAsset:
    """Convert an osxphotos PhotoInfo (or any object with the same attributes) to a MediaAsset."""
    kind = Kind.VIDEO if p.ismovie else Kind.PHOTO

    # original_filesize comes from the DB. It is 0/None for some assets (mostly
    # cloud-only originals), so fall back to stat'ing the local file.
    size = p.original_filesize or _file_size(p.path)

    duration = None
    if kind is Kind.VIDEO:
        exif = p.exif_info
        duration = exif.duration if exif and exif.duration else None

    live_size = _file_size(p.path_live_photo) if p.live_photo else None

    return MediaAsset(
        source=Source.ICLOUD,
        id=p.uuid,
        filename=p.original_filename or p.filename,
        kind=kind,
        date_taken=p.date,
        width=p.original_width or p.width or None,
        height=p.original_height or p.height or None,
        duration_s=duration,
        size_bytes=size or None,
        path=p.path if p.path and not p.ismissing else None,
        is_live=bool(p.live_photo),
        live_video_size_bytes=live_size,
        is_screenshot=bool(p.screenshot),
        is_burst=bool(p.burst),
    )


def _with_burst_frames(photos: Iterable[Any]) -> Iterator[Any]:
    """Yield every photo, adding the non-selected burst frames osxphotos hides by default.

    Google Takeout exports every burst frame, so the matcher needs to see them too.
    """
    seen: set[str] = set()
    for p in photos:
        if p.uuid not in seen:
            seen.add(p.uuid)
            yield p
        if p.burst:
            for frame in p.burst_photos:
                if frame.uuid not in seen:
                    seen.add(frame.uuid)
                    yield frame


def scan_library(
    library: Path | str = DEFAULT_LIBRARY,
    *,
    include_hidden: bool = True,
    on_progress: Callable[[int, int], None] | None = None,
) -> list[MediaAsset]:
    """Return every non-trashed asset in the Photos library as MediaAssets."""
    import osxphotos  # deferred import: slow, and macOS-only

    library = Path(library).expanduser()
    if not library.exists():
        raise FileNotFoundError(f"Photos library not found: {library}")

    db = osxphotos.PhotosDB(dbfile=str(library))
    photos = list(_with_burst_frames(db.photos(intrash=False)))
    if not include_hidden:
        photos = [p for p in photos if not p.hidden]

    assets: list[MediaAsset] = []
    total = len(photos)
    for i, p in enumerate(photos, 1):
        assets.append(photo_to_asset(p))
        if on_progress:
            on_progress(i, total)
    return assets
