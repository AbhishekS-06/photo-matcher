import json
import zipfile
from datetime import datetime, timezone

import pytest

from photo_matcher.models import Kind, Source
from photo_matcher.takeout.scanner import scan_takeout, taken_time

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


def test_no_zips(tmp_path):
    with pytest.raises(FileNotFoundError):
        scan_takeout(tmp_path)


def test_taken_time_missing_or_zero():
    assert taken_time({}) is None
    assert taken_time({"photoTakenTime": {"timestamp": "0"}}) is None
