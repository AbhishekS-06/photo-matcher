from datetime import datetime, timezone
from types import SimpleNamespace

from photo_matcher.icloud.scanner import _with_burst_frames, photo_to_asset
from photo_matcher.models import Kind, Source


def fake_photo(**overrides):
    base = dict(
        uuid="U1",
        original_filename="IMG_0001.HEIC",
        filename="U1.heic",
        ismovie=False,
        date=datetime(2024, 1, 1, 12, tzinfo=timezone.utc),
        original_width=4032,
        original_height=3024,
        width=4032,
        height=3024,
        original_filesize=2_000_000,
        path="/lib/originals/U1.heic",
        ismissing=False,
        exif_info=None,
        live_photo=False,
        path_live_photo=None,
        screenshot=False,
        burst=False,
        burst_photos=[],
        hidden=False,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def test_photo_conversion():
    a = photo_to_asset(fake_photo())
    assert a.source is Source.ICLOUD
    assert a.kind is Kind.PHOTO
    assert a.filename == "IMG_0001.HEIC"
    assert (a.width, a.height) == (4032, 3024)
    assert a.size_bytes == 2_000_000
    assert a.duration_s is None
    assert a.is_local


def test_video_duration_from_exif():
    p = fake_photo(ismovie=True, exif_info=SimpleNamespace(duration=12.5))
    a = photo_to_asset(p)
    assert a.kind is Kind.VIDEO
    assert a.duration_s == 12.5


def test_cloud_only_asset_has_unknown_size_and_no_path():
    a = photo_to_asset(fake_photo(original_filesize=0, path=None, ismissing=True))
    assert a.size_bytes is None
    assert a.total_size_bytes is None
    assert not a.is_local


def test_size_falls_back_to_local_file(tmp_path):
    f = tmp_path / "x.heic"
    f.write_bytes(b"x" * 1234)
    a = photo_to_asset(fake_photo(original_filesize=None, path=str(f)))
    assert a.size_bytes == 1234


def test_live_photo_video_size_added(tmp_path):
    mov = tmp_path / "x.mov"
    mov.write_bytes(b"x" * 500)
    a = photo_to_asset(fake_photo(live_photo=True, path_live_photo=str(mov)))
    assert a.is_live
    assert a.total_size_bytes == 2_000_500


def test_burst_frames_expanded_without_duplicates():
    f2, f3 = fake_photo(uuid="B2", burst=True), fake_photo(uuid="B3", burst=True)
    pick = fake_photo(uuid="B1", burst=True, burst_photos=[f2, f3])
    other_pick = fake_photo(uuid="B4", burst=True, burst_photos=[f2])
    uuids = [p.uuid for p in _with_burst_frames([pick, other_pick, fake_photo(uuid="X")])]
    assert uuids == ["B1", "B2", "B3", "B4", "X"]
