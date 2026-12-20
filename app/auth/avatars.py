"""Bounded raster avatar storage. No client-controlled path or MIME is served."""

from __future__ import annotations

import re
import uuid
from contextlib import suppress
from pathlib import Path
from zlib import crc32

MAX_BYTES = 5 * 1024 * 1024
_MIME_SUFFIXES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
}
# Historical names have an eight-digit UUID suffix. Keep their URLs valid.
_NAME = re.compile(r"[0-9]+_(?:[a-f0-9]{8}|[a-f0-9]{32})\.(?:jpe?g|png|gif|webp)", re.I)


def _jpeg_size(data: bytes) -> tuple[int, int]:
    """Find a valid start-of-frame marker, skipping length-delimited metadata."""
    pos = 2
    dimensions = None
    while pos + 4 < len(data) and data[pos] == 0xFF:
        marker = data[pos + 1]
        if marker == 0xFF:
            pos += 1
            continue
        length = int.from_bytes(data[pos + 2:pos + 4])
        if length < 2 or pos + length + 2 > len(data):
            break
        if marker == 0xDA:
            if dimensions and length >= 8 and pos + length + 4 < len(data):
                return dimensions
            break
        if 0xC0 <= marker <= 0xCF and marker not in {0xC4, 0xC8, 0xCC} and length >= 11:
            dimensions = (
                int.from_bytes(data[pos + 7:pos + 9]),
                int.from_bytes(data[pos + 5:pos + 7]),
            )
        pos += length + 2
    raise ValueError("Invalid JPEG header")


def _webp_size(data: bytes) -> tuple[int, int]:
    if len(data) >= 30 and int.from_bytes(data[4:8], "little") + 8 == len(data):
        chunk_size = int.from_bytes(data[16:20], "little")
        if chunk_size + 20 > len(data):
            raise ValueError("Truncated WebP chunk")
        if data[12:16] == b"VP8X" and chunk_size == 10 and len(data) > 38:
            return (
                int.from_bytes(data[24:27], "little") + 1,
                int.from_bytes(data[27:30], "little") + 1,
            )
        if data[12:16] == b"VP8L" and data[20] == 0x2F and chunk_size > 5:
            size = int.from_bytes(data[21:25], "little")
            return (size & 0x3FFF) + 1, ((size >> 14) & 0x3FFF) + 1
        if data[12:16] == b"VP8 " and data[23:26] == b"\x9d\x01\x2a" and chunk_size > 10:
            return (
                int.from_bytes(data[26:28], "little") & 0x3FFF,
                int.from_bytes(data[28:30], "little") & 0x3FFF,
            )
    raise ValueError("Invalid WebP header")


def _png_size(data: bytes) -> tuple[int, int]:
    """Require a complete image-data chunk, not the string IDAT in arbitrary text."""
    offset, has_pixels = 8, False
    while offset + 12 <= len(data):
        size = int.from_bytes(data[offset:offset + 4])
        kind = data[offset + 4:offset + 8]
        end = offset + size + 8
        if end + 4 > len(data) or crc32(data[offset + 4:end]) != int.from_bytes(data[end:end + 4]):
            break
        if kind == b"IEND":
            if has_pixels and not size and end + 4 == len(data):
                return int.from_bytes(data[16:20]), int.from_bytes(data[20:24])
            break
        has_pixels |= kind == b"IDAT" and size > 0
        offset = end + 4
    raise ValueError("Invalid PNG chunks")


def avatar_type(data: bytes) -> str:
    """Check file signature, declared dimensions and bounds without decompressing pixels."""
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("Avatar size outside limits")
    if data.startswith(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR"):
        mime = "image/png"
        width, height = _png_size(data)
    elif data.startswith((b"GIF87a", b"GIF89a")) and data.endswith(b"\0;") and b"," in data[13:-14]:
        mime = "image/gif"
        width, height = int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little")
    elif data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9"):
        mime = "image/jpeg"
        width, height = _jpeg_size(data)
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        mime = "image/webp"
        width, height = _webp_size(data)
    else:
        raise ValueError("Unsupported image header")
    if not width or not height or width * height > 32_000_000:
        raise ValueError("Invalid or excessive image dimensions")
    return mime


def save_avatar(directory: Path, user_id: int, data: bytes, mime: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    if directory.is_symlink() or directory.is_junction():
        raise OSError("Unexpected avatar directory link")
    target = directory / f"{user_id}_{uuid.uuid4().hex}{_MIME_SUFFIXES[mime]}"
    handle = target.open("xb")
    try:
        with handle:
            handle.write(data)
    except OSError:
        with suppress(OSError):
            target.unlink(missing_ok=True)
        raise
    return target


def load_avatar(directory: Path, filename: str) -> tuple[bytes, str] | None:
    """Read once so the bytes inspected and returned are identical."""
    if _NAME.fullmatch(filename) is None:
        return None
    path = directory / filename
    try:
        if (
            directory.is_symlink() or directory.is_junction() or path.is_symlink()
            or not path.is_file() or path.resolve().parent != directory.resolve()
        ):
            return None
        with path.open("rb") as file:
            data = file.read(MAX_BYTES + 1)
        return data, avatar_type(data)
    except (OSError, ValueError):
        return None
