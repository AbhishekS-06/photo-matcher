"""Read duration, creation time and Live Photo content ID from an MP4/MOV header ('moov' box).

Works on any readable stream, including a member inside a zip, so nothing is extracted.
"""

from __future__ import annotations

import io
import re
import struct
from datetime import datetime, timedelta, timezone
from typing import IO

_EPOCH_1904 = datetime(1904, 1, 1, tzinfo=timezone.utc)
_UUID = re.compile(rb"[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}")


def _boxes(f: IO[bytes]):
    """Yield (type, payload_size) for each box, leaving f at the start of its payload."""
    while True:
        header = f.read(8)
        if len(header) < 8:
            return
        size, kind = struct.unpack(">I4s", header)
        header_len = 8
        if size == 1:  # 64-bit size follows
            size = struct.unpack(">Q", f.read(8))[0]
            header_len = 16
        elif size == 0:  # box runs to end of file
            yield kind, None
            return
        start = f.tell()
        yield kind, size - header_len
        f.seek(start + size - header_len)


def _parse_moov(moov: bytes) -> tuple[float | None, datetime | None, str | None]:
    duration = created = None
    m = io.BytesIO(moov)
    for kind, _ in _boxes(m):
        if kind == b"mvhd":
            if m.read(4)[0] == 1:
                secs, _mod, scale, length = struct.unpack(">QQIQ", m.read(28))
            else:
                secs, _mod, scale, length = struct.unpack(">IIII", m.read(16))
            duration = length / scale if scale else None
            created = _EPOCH_1904 + timedelta(seconds=secs) if secs else None
            break
    # shortcut: Live Photo videos carry exactly one UUID (com.apple.quicktime.content.identifier);
    # parse the keys/ilst boxes properly if other UUID-bearing videos ever show up.
    ids = set(_UUID.findall(moov))
    content_id = ids.pop().decode() if len(ids) == 1 else None
    return duration, created, content_id


def video_info(f: IO[bytes]) -> tuple[float | None, datetime | None, str | None]:
    """(duration_s, created_utc, content_id); each None if missing or unreadable."""
    try:
        for kind, size in _boxes(f):
            if kind == b"moov" and size is not None:
                return _parse_moov(f.read(size))
    except (struct.error, OSError, ValueError, IndexError):  # truncated or odd file: unknown, keep scanning
        pass
    return None, None, None
