import io
import struct
from datetime import datetime, timezone

from photo_matcher.takeout.video import video_info

SECS_1904_TO_1970 = 2082844800


def box(kind: bytes, payload: bytes) -> bytes:
    return struct.pack(">I4s", 8 + len(payload), kind) + payload


def mvhd_v0(created: int, scale: int, duration: int) -> bytes:
    return box(b"mvhd", bytes(4) + struct.pack(">IIII", created, 0, scale, duration) + bytes(80))


def mvhd_v1(created: int, scale: int, duration: int) -> bytes:
    return box(b"mvhd", bytes([1, 0, 0, 0]) + struct.pack(">QQIQ", created, 0, scale, duration) + bytes(80))


def mp4(*moov_children: bytes, moov_first=False) -> io.BytesIO:
    ftyp, mdat, moov = box(b"ftyp", b"isom"), box(b"mdat", bytes(1000)), box(b"moov", b"".join(moov_children))
    return io.BytesIO(ftyp + (moov + mdat if moov_first else mdat + moov))


CID = b"570C0D84-7AE7-4528-B4C5-C6E215B18543"


def test_duration_and_date_moov_at_end():
    ts = 1_700_000_000
    dur, when, cid = video_info(mp4(box(b"udta", b"x"), mvhd_v0(ts + SECS_1904_TO_1970, 600, 1500)))
    assert dur == 2.5
    assert when == datetime.fromtimestamp(ts, timezone.utc)
    assert cid is None


def test_version1_header_and_moov_first():
    dur, when, _ = video_info(mp4(mvhd_v1(0, 1000, 12_345), moov_first=True))
    assert dur == 12.345
    assert when is None  # 0 = date blanked


def test_live_photo_content_id():
    meta = box(b"meta", b"mdtacom.apple.quicktime.content.identifier" + box(b"data", CID))
    assert video_info(mp4(mvhd_v0(0, 600, 600), meta))[2] == CID.decode()


def test_two_uuids_is_ambiguous():
    meta = box(b"meta", CID + b" " + CID.replace(b"570C", b"AAAA"))
    assert video_info(mp4(mvhd_v0(0, 600, 600), meta))[2] is None


def test_not_a_video():
    assert video_info(io.BytesIO(b"garbage")) == (None, None, None)
    assert video_info(io.BytesIO(box(b"moov", b"\x00\x00"))) == (None, None, None)
