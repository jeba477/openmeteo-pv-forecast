"""Generate custom_components/openmeteo_pv_forecast/brand/icon.png.

HACS's brands check queries the home-assistant/brands repository via its
API — it has no notion of a brand/icon.png shipped inside the integration
itself. This file is raw material for the eventual home-assistant/brands
PR, not a substitute for it. Until that PR lands, the HACS brands check is
ignored in validate.yml (`ignore: brands`).

Standard library only (zlib + struct), so this runs with no extra deps:

    python3 scripts/make_icon.py
"""
import math
import struct
import zlib
from pathlib import Path

SIZE = 256
CX = CY = (SIZE - 1) / 2
SUN = (255, 176, 32, 255)   # amber
BG = (0, 0, 0, 0)           # transparent

CORE_RADIUS = 62
RAY_INNER = 78
RAY_LENGTH = 40
RAY_COUNT = 8

OUT = (
    Path(__file__).resolve().parent.parent
    / "custom_components" / "openmeteo_pv_forecast" / "brand" / "icon.png"
)


def _pixel(x: int, y: int) -> tuple[int, int, int, int]:
    dx, dy = x - CX, y - CY
    radius = math.hypot(dx, dy)
    if radius <= CORE_RADIUS:
        return SUN
    angle = math.atan2(dy, dx)
    # cos() swings -1..1 across each ray; rescale to 0..1 so ray tips
    # taper smoothly back to the inner radius between them.
    ray = (math.cos(angle * RAY_COUNT) + 1) / 2
    if RAY_INNER <= radius <= RAY_INNER + RAY_LENGTH * ray:
        return SUN
    return BG


def _chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def main() -> None:
    raw = bytearray()
    for y in range(SIZE):
        raw.append(0)  # PNG per-scanline filter type 0 (None)
        for x in range(SIZE):
            raw.extend(_pixel(x, y))

    png = (
        b"\x89PNG\r\n\x1a\n"
        # 8-bit depth, colour type 6 (RGBA), no interlace
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0))
        + _chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + _chunk(b"IEND", b"")
    )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(png)
    print(f"wrote {OUT} ({len(png)} bytes)")


if __name__ == "__main__":
    main()
