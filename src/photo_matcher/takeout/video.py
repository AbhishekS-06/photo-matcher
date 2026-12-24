"""Read duration and creation time from an MP4/MOV header (the 'mvhd' box).

Works on any readable stream, including a member inside a zip, so nothing is extracted.
"""

from __future__ import annotations

import struct
from datetime import datetime, timedelta, timezone
from typing import IO

_EPOCH_1904 = datetime(1904, 1, 1, tzinfo=timezone.utc)
_CONTAINERS = {b"moov"}


def _boxes(f: IO[bytes], end: int | None = None):
    """Yield (type, payload_size) for each box, leaving f at the start of its payload."""
    while end is None or f.tell() < end:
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


def video_info(f: IO[bytes]) -> tuple[float | None, datetime | None]:
    """(duration_s, created_utc) from the movie header; (None, None) if not found or unreadable."""
    try:
        for kind, size in _boxes(f):
            if kind != b"moov" or size is None:
                continue
            end = f.tell() + size
            for sub, _ in _boxes(f, end):
                if sub != b"mvhd":
                    continue
                version = f.read(4)[0]
                if version == 1:
                    created, _mod, scale, duration = struct.unpack(">QQIQ", f.read(28))
                else:
                    created, _mod, scale, duration = struct.unpack(">IIII", f.read(16))
                secs = duration / scale if scale else None
                when = _EPOCH_1904 + timedelta(seconds=created) if created else None
                return secs, when
    except (struct.error, OSError, ValueError, IndexError):  # truncated or odd file: unknown, keep scanning
        pass
    return None, None
