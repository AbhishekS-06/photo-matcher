import io
import json
import zipfile
from datetime import datetime, timezone

import struct

import pytest
from PIL import Image

from photo_matcher.models import Kind, MediaAsset, Source
from photo_matcher.takeout.scanner import apple_content_id, join_live_photos, scan_takeout, taken_time

D = "Takeout/Google Photos/Photos from 2026/"


def sidecar(title, ts):
    return json.dumps({"title": title, "photoTakenTime": {"timestamp": str(ts)}})


def make_zip(path, files):
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in files.items():
            zf.writestr(D + name, data)


def test_scan_reads_across_zips(tmp_path):
    # photo in zip 1, its sidecar in zip 2: Takeout splits files across zips arbitrarily
    make_zip(tmp_path / "takeout-x-001.zip", {"IMG_1.HEIC": b"x" * 100, "clip.MOV": b"v" * 50, "notes.txt": b"?"})
    make_zip(tmp_path / "takeout-x-002.zip", {"IMG_1.HEIC.supplemental-metadata.json": sidecar("IMG_1.HEIC", 1700000000)})

    assets, skipped = scan_takeout(tmp_path)
    by_name = {a.id.removeprefix(D): a for a in assets}

    photo = by_name["IMG_1.HEIC"]
    assert photo.source is Source.GOOGLE and photo.kind is Kind.PHOTO
    assert photo.size_bytes == 100
    assert photo.date_taken == datetime.fromtimestamp(1700000000, timezone.utc)
    assert photo.path is None

    video = by_name["clip.MOV"]
    assert video.kind is Kind.VIDEO and video.date_taken is None  # no sidecar
    assert video.filename == "clip.MOV"

    assert skipped == [D + "notes.txt"]


def image_bytes(fmt, size):
    buf = io.BytesIO()
    Image.new("RGB", size).save(buf, fmt)
    return buf.getvalue()


def test_image_dimensions(tmp_path):
    make_zip(tmp_path / "takeout-x-001.zip", {
        "a.png": image_bytes("PNG", (30, 20)),
        "b.heic": image_bytes("HEIF", (64, 48)),
        "broken.jpg": b"not an image",
        "clip.mp4": b"v",
    })
    dims = {a.id.removeprefix(D): (a.width, a.height) for a in scan_takeout(tmp_path)[0]}
    assert dims == {"a.png": (30, 20), "b.heic": (64, 48), "broken.jpg": (None, None), "clip.mp4": (None, None)}


def makernote(content_id: bytes) -> bytes:
    # "Apple iOS\0", version, "MM", 1 entry: tag 0x11, ASCII, len, offset to the string (right after the entry)
    s = content_id + b"\0"
    return b"Apple iOS\0\x00\x01MM" + struct.pack(">HHHII", 1, 0x11, 2, len(s), 28) + s


def test_apple_content_id():
    assert apple_content_id(makernote(b"ABC-123")) == "ABC-123"
    assert apple_content_id(b"Canon makernote") is None


def asset(id, kind, size=10):
    return MediaAsset(Source.GOOGLE, id, id, kind, None, None, None, None, size, None)


def test_join_live_photos():
    still, video, other = asset("a.heic", Kind.PHOTO, 100), asset("a.mp4", Kind.VIDEO, 7), asset("b.mov", Kind.VIDEO)
    out = join_live_photos([still, video, other], {"a.heic": "ID1", "a.mp4": "ID1"})
    assert [a.id for a in out] == ["a.heic", "b.mov"]
    assert out[0].is_live and out[0].live_video_size_bytes == 7 and out[0].total_size_bytes == 107


def test_live_video_without_still_stays():
    out = join_live_photos([asset("a.mp4", Kind.VIDEO)], {"a.mp4": "ID1"})
    assert [a.id for a in out] == ["a.mp4"] and not out[0].is_live


def test_no_zips(tmp_path):
    with pytest.raises(FileNotFoundError):
        scan_takeout(tmp_path)


def test_taken_time_missing_or_zero():
    assert taken_time({}) is None
    assert taken_time({"photoTakenTime": {"timestamp": "0"}}) is None
