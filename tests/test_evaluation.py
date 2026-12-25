from photo_matcher.evaluation import precision_by_level, sample_matches
from photo_matcher.matching import Match
from photo_matcher.models import Kind, MediaAsset, Source


def m(i, confidence, kind=Kind.PHOTO):
    a = MediaAsset(Source.ICLOUD, f"i{i}", "f", kind, None, None, None, None, None, None)
    b = MediaAsset(Source.GOOGLE, f"g{i}", "f", kind, None, None, None, None, None, None)
    return Match(a, b, "L2", confidence, 0.0, False)


def test_sample_caps_each_level_and_skips_videos():
    matches = [m(k, "high") for k in range(10)] + [m(10, "low"), m(11, "low", Kind.VIDEO)]
    s = sample_matches(matches, per_level=3)
    assert [x.confidence for x in s] == ["high"] * 3 + ["low"]


def test_sample_is_repeatable():
    matches = [m(k, "high") for k in range(50)]
    assert sample_matches(matches, 5) == sample_matches(matches, 5)


def test_precision_ignores_unsure():
    labels = [
        {"confidence": "high", "label": "same"},
        {"confidence": "high", "label": "same"},
        {"confidence": "low", "label": "same"},
        {"confidence": "low", "label": "different"},
        {"confidence": "low", "label": "unsure"},
    ]
    assert precision_by_level(labels) == {"high": (2, 2), "medium": (0, 0), "low": (1, 2)}
