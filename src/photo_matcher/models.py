"""Source-agnostic data model shared by the scanners, matcher and reports."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class Source(str, Enum):
    ICLOUD = "icloud"
    GOOGLE = "google"


class Kind(str, Enum):
    PHOTO = "photo"
    VIDEO = "video"


@dataclass(frozen=True, slots=True)
class MediaAsset:
    """One photo or video from either library.

    Fields that a source can't provide are None. Callers must treat None as
    "unknown", not as zero.
    """

    source: Source
    id: str  # iCloud: Photos uuid. Google: path relative to the Takeout root.
    filename: str
    kind: Kind
    date_taken: datetime | None  # timezone-aware when the source knows the offset
    width: int | None
    height: int | None
    duration_s: float | None  # videos only
    size_bytes: int | None  # primary file only (the still, for a Live Photo)
    path: str | None  # local file path, None if not downloaded
    is_live: bool = False
    live_video_size_bytes: int | None = None  # paired .mov of a Live Photo
    is_screenshot: bool = False
    is_burst: bool = False

    @property
    def is_local(self) -> bool:
        return self.path is not None

    @property
    def total_size_bytes(self) -> int | None:
        """Primary file plus the Live Photo video when known; None if primary size unknown."""
        if self.size_bytes is None:
            return None
        return self.size_bytes + (self.live_video_size_bytes or 0)
