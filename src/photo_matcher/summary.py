"""Pure aggregation over MediaAssets (no I/O)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from .models import Kind, MediaAsset


@dataclass(slots=True)
class Bucket:
    count: int = 0
    known_bytes: int = 0
    unknown_size: int = 0  # assets whose size we couldn't determine
    local: int = 0  # original downloaded to this Mac

    def add(self, a: MediaAsset) -> None:
        self.count += 1
        size = a.total_size_bytes
        if size is None:
            self.unknown_size += 1
        else:
            self.known_bytes += size
        if a.is_local:
            self.local += 1


@dataclass(slots=True)
class LibrarySummary:
    total: Bucket = field(default_factory=Bucket)
    photos: Bucket = field(default_factory=Bucket)
    videos: Bucket = field(default_factory=Bucket)
    live_photos: int = 0
    screenshots: int = 0
    burst_frames: int = 0
    video_seconds: float = 0.0


def summarize(assets: Iterable[MediaAsset]) -> LibrarySummary:
    s = LibrarySummary()
    for a in assets:
        s.total.add(a)
        (s.videos if a.kind is Kind.VIDEO else s.photos).add(a)
        s.live_photos += a.is_live
        s.screenshots += a.is_screenshot
        s.burst_frames += a.is_burst
        if a.duration_s:
            s.video_seconds += a.duration_s
    return s


def human_bytes(n: int) -> str:
    """Decimal units (GB = 10^9) to match how Apple reports iCloud storage."""
    value = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1000:
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1000
    return f"{value:.2f} TB"
