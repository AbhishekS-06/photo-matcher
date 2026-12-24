"""Pair Google Takeout media files with their JSON sidecars.

Pure: works on archive member names only, no I/O. Quirks handled (all seen in real exports):
- "IMG.jpg"      -> "IMG.jpg.supplemental-metadata.json"
- "IMG(3).jpg"   -> "IMG.jpg.supplemental-metadata(3).json"   (the (N) moves before .json)
- long names     -> "<name>.supplemental-metadata" is cut to 46 chars before "(N).json"
- "IMG-edited.jpg" -> the original's sidecar
- Live Photo video half ("IMG.MP4" next to "IMG.HEIC") -> the still's sidecar
Videos left without a sidecar get their date from the file itself (scanner's job).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import PurePosixPath

SUFFIX = ".supplemental-metadata"
MAX_SIDECAR_STEM = 46
VIDEO_EXTS = {".mp4", ".mov"}
LIVE_STILL_EXTS = {".heic", ".jpg", ".jpeg"}
_NAME = re.compile(r"^(.*?)(\(\d+\))?(\.[^.]*)?$")


def _split(name: str) -> tuple[str, str, str]:
    """'IMG(3).jpg' -> ('IMG', '(3)', '.jpg')"""
    m = _NAME.match(name)
    return m.group(1), m.group(2) or "", m.group(3) or ""


def _candidates(path: PurePosixPath) -> list[str]:
    stem, dup, ext = _split(path.name)
    out = []
    for s in dict.fromkeys((stem, stem.removesuffix("-edited"))):
        full = s + ext + SUFFIX
        out += [f"{full}{dup}.json", f"{full[:MAX_SIDECAR_STEM]}{dup}.json"]
    return [str(path.parent / c) for c in out]


def pair_sidecars(names: Iterable[str]) -> dict[str, str | None]:
    """Map every media member name to its sidecar's member name, or None if it has none."""
    names = list(names)
    jsons = {n for n in names if n.endswith(".json")}
    media = [n for n in names if not n.endswith(".json") and not n.endswith("/")]

    pairs: dict[str, str | None] = {}
    stills: dict[tuple[str, str], list[str]] = {}  # (folder, stem+dup) -> sidecars of non-video files
    for n in media:
        p = PurePosixPath(n)
        pairs[n] = next((c for c in _candidates(p) if c in jsons), None)
        stem, dup, ext = _split(p.name)
        if pairs[n] and not dup and ext.lower() in LIVE_STILL_EXTS:
            stills.setdefault((str(p.parent), stem.lower()), []).append(pairs[n])

    for n, sidecar in pairs.items():
        p = PurePosixPath(n)
        stem, dup, ext = _split(p.name)
        # (N) counters run per extension, so "X(4).MP4" is not the video half of "X(4).heic": no name pairing.
        # Ambiguous (X.HEIC and X.JPG both present): don't guess, a wrong date means a wrong match.
        if sidecar is None and not dup and ext.lower() in VIDEO_EXTS:
            found = stills.get((str(p.parent), stem.lower()), [])
            pairs[n] = found[0] if len(found) == 1 else None
    return pairs
