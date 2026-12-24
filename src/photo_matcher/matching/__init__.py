"""Cross-library matching engine. Pure: takes MediaAssets, does no I/O."""

from .l2 import Match, MatchResult, match

__all__ = ["Match", "MatchResult", "match"]
