from photo_matcher.models import Kind, MediaAsset, Source
from photo_matcher.summary import human_bytes, summarize


def asset(kind=Kind.PHOTO, size=1000, path="/x", **kw):
    return MediaAsset(
        source=Source.ICLOUD,
        id=kw.pop("id", "id"),
        filename="f",
        kind=kind,
        date_taken=None,
        width=None,
        height=None,
        duration_s=kw.pop("duration_s", None),
        size_bytes=size,
        path=path,
        **kw,
    )


def test_summarize_splits_photos_and_videos():
    s = summarize(
        [
            asset(size=100),
            asset(size=None, path=None),
            asset(kind=Kind.VIDEO, size=5000, duration_s=30.0),
            asset(size=200, is_live=True, live_video_size_bytes=50, is_screenshot=True),
        ]
    )
    assert s.total.count == 4
    assert s.photos.count == 3 and s.videos.count == 1
    assert s.photos.known_bytes == 350
    assert s.photos.unknown_size == 1
    assert s.total.known_bytes == 5350
    assert s.total.local == 3
    assert s.live_photos == 1 and s.screenshots == 1
    assert s.video_seconds == 30.0


def test_empty():
    s = summarize([])
    assert s.total.count == 0 and s.total.known_bytes == 0


def test_human_bytes():
    assert human_bytes(512) == "512 B"
    assert human_bytes(104_500_000_000) == "104.5 GB"
    assert human_bytes(2_000_000_000_000) == "2.00 TB"
