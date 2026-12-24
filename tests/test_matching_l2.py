from datetime import datetime, timedelta, timezone

from photo_matcher.matching import match
from photo_matcher.models import Kind, MediaAsset, Source

CDT = timezone(timedelta(hours=-5))
T = datetime(2025, 6, 1, 12, 0, 3, 979000, tzinfo=CDT)  # iCloud keeps milliseconds


def asset(source, id, when, kind=Kind.PHOTO, w=4032, h=3024, size=1000, dur=None):
    return MediaAsset(source, id, id, kind, when, w, h, dur, size, None)


def ic(id, when=T, **kw):
    return asset(Source.ICLOUD, id, when, **kw)


def gp(id, when=T.replace(microsecond=0), **kw):  # Google truncates to whole seconds
    return asset(Source.GOOGLE, id, when, **kw)


def ids(r):
    return {(m.icloud.id, m.google.id) for m in r.matches}


def test_same_second_same_size_is_high_confidence():
    r = match([ic("i")], [gp("g")])
    assert ids(r) == {("i", "g")} and r.matches[0].confidence == "high"
    assert not r.icloud_only and not r.google_only


def test_rotated_and_downscaled_still_matches():
    r = match([ic("i", w=4032, h=3024, size=5)], [gp("g", w=1512, h=2016, size=9)])
    assert ids(r) == {("i", "g")} and r.matches[0].confidence == "medium"


def test_different_aspect_ratio_does_not_match():
    r = match([ic("i", w=4032, h=3024)], [gp("g", w=1080, h=1920)])
    assert not r.matches and len(r.icloud_only) == 1 and len(r.google_only) == 1


def test_outside_time_window():
    r = match([ic("i")], [gp("g", when=T + timedelta(seconds=10))])
    assert not r.matches


def test_photo_never_matches_video():
    r = match([ic("i")], [gp("g", kind=Kind.VIDEO)])
    assert not r.matches


def test_video_duration_must_agree():
    r = match([ic("i", kind=Kind.VIDEO, dur=10.0, size=1)],
              [gp("a", kind=Kind.VIDEO, dur=30.0, size=2), gp("b", kind=Kind.VIDEO, dur=10.2, size=3)])
    assert ids(r) == {("i", "b")}


def test_local_time_read_as_utc_is_matched_as_tz_shift():
    # Google stored the local wall clock (12:00:03) as if it were UTC
    shifted = T.replace(microsecond=0, tzinfo=timezone.utc)
    r = match([ic("i")], [gp("g", when=shifted)])
    assert ids(r) == {("i", "g")} and r.matches[0].tz_shifted


def test_burst_prefers_identical_size_then_marks_rest_low():
    icloud = [ic("i1", size=111), ic("i2", size=222)]
    google = [gp("g1", size=999), gp("g2", size=222)]  # i2's file kept byte-identical size
    r = match(icloud, google)
    assert ids(r) == {("i2", "g2"), ("i1", "g1")}
    conf = {m.icloud.id: m.confidence for m in r.matches}
    assert conf == {"i2": "high", "i1": "low"}  # i1 had two candidates: ambiguous


def test_one_to_one():
    r = match([ic("i1"), ic("i2")], [gp("g")])
    assert len(r.matches) == 1 and len(r.icloud_only) == 1


def test_undated_google_item_is_google_only():
    r = match([], [gp("g", when=None)])
    assert [a.id for a in r.google_only] == ["g"]
