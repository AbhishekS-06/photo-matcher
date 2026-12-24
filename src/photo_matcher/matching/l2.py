"""L2: pair iCloud and Google assets by capture time + shape, one-to-one.

Rules (from measuring a real library):
- Google stores capture time truncated to whole seconds, so compare against floor(iCloud time).
- Some Google times are local wall-clock read as UTC (mostly screenshots), so also try the
  iCloud time shifted by its own UTC offset.
- Burst/rapid shots share a second, so ties are broken by identical file size, then time distance.
  What's still ambiguous is marked low confidence for L3 (perceptual hash) to settle.
"""

from __future__ import annotations

import bisect
import math
from collections import Counter
from dataclasses import dataclass, field

from ..models import Kind, MediaAsset

TIME_WINDOW_S = 2
ASPECT_TOLERANCE = 0.02  # relative; allows Google downscaling, rotation is ignored
DURATION_TOLERANCE_S = 0.5


@dataclass(frozen=True, slots=True)
class Match:
    icloud: MediaAsset
    google: MediaAsset
    layer: str  # which check produced it, e.g. "L2"
    confidence: str  # "high" (same size), "medium" (only candidate both ways), "low" (ambiguous)
    time_diff_s: float
    tz_shifted: bool


@dataclass(slots=True)
class MatchResult:
    matches: list[Match] = field(default_factory=list)
    icloud_only: list[MediaAsset] = field(default_factory=list)
    google_only: list[MediaAsset] = field(default_factory=list)


def same_shape(a: MediaAsset, b: MediaAsset) -> bool:
    """Compatible dimensions (photos) or duration (videos); unknown values don't rule a pair out."""
    if a.kind is Kind.VIDEO:
        return a.duration_s is None or b.duration_s is None or abs(a.duration_s - b.duration_s) <= DURATION_TOLERANCE_S
    if None in (a.width, a.height, b.width, b.height) or 0 in (a.width, a.height, b.width, b.height):
        return True
    ra = max(a.width, a.height) / min(a.width, a.height)
    rb = max(b.width, b.height) / min(b.width, b.height)
    return abs(ra - rb) / ra <= ASPECT_TOLERANCE


def _same_size(a: MediaAsset, b: MediaAsset) -> bool:
    return a.size_bytes is not None and a.size_bytes == b.size_bytes


def match(icloud: list[MediaAsset], google: list[MediaAsset]) -> MatchResult:
    timeline = sorted((g.date_taken.timestamp(), gi) for gi, g in enumerate(google) if g.date_taken)
    times = [t for t, _ in timeline]

    # (rank, icloud index, google index, time diff, shifted)
    candidates: list[tuple[tuple, int, int, float, bool]] = []
    for ii, a in enumerate(icloud):
        if a.date_taken is None:
            continue
        t = math.floor(a.date_taken.timestamp())
        offset = a.date_taken.utcoffset()
        targets = [(t, False)] + ([(t + offset.total_seconds(), True)] if offset else [])
        for target, shifted in targets:
            lo = bisect.bisect_left(times, target - TIME_WINDOW_S)
            hi = bisect.bisect_right(times, target + TIME_WINDOW_S)
            for gt, gi in timeline[lo:hi]:
                b = google[gi]
                if b.kind is a.kind and same_shape(a, b):
                    diff = gt - target
                    candidates.append(((not _same_size(a, b), abs(diff), shifted), ii, gi, diff, shifted))

    per_icloud = Counter(c[1] for c in candidates)
    per_google = Counter(c[2] for c in candidates)

    result = MatchResult()
    used_i: set[int] = set()
    used_g: set[int] = set()
    for rank, ii, gi, diff, shifted in sorted(candidates, key=lambda c: c[0]):
        if ii in used_i or gi in used_g:
            continue
        used_i.add(ii)
        used_g.add(gi)
        a, b = icloud[ii], google[gi]
        if _same_size(a, b):
            confidence = "high"
        elif per_icloud[ii] == 1 and per_google[gi] == 1:
            confidence = "medium"
        else:
            confidence = "low"
        result.matches.append(Match(a, b, "L2", confidence, diff, shifted))

    result.icloud_only = [a for ii, a in enumerate(icloud) if ii not in used_i]
    result.google_only = [b for gi, b in enumerate(google) if gi not in used_g]
    return result
