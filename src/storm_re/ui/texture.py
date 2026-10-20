"""nuccChunkTexture (NTP3/NUT) -> PIL image."""

from __future__ import annotations

import io
import struct

from PIL import Image

from . import _dds


def parse_nut(d: bytes, off: int) -> list[dict]:
    if d[off:off + 4] != b"NTP3":
        return []
    count = struct.unpack_from(">H", d, off + 6)[0]
    p = off + 0x10
    out = []
    for _ in range(count):
        total, _p1, data_size, hsize = struct.unpack_from(">IIIH", d, p)
        mips, fmt = d[p + 0x11], d[p + 0x13]
        w, h = struct.unpack_from(">HH", d, p + 0x14)
        cube = struct.unpack_from(">I", d, p + 0x1C)[0]
        out.append(dict(w=w, h=h, fmt=fmt, mips=mips, cube=cube,
                        data_off=p + hsize, data_size=data_size))
        p += total
    return out


def decode(chunk_data: bytes) -> Image.Image | None:
    """First surface of a texture chunk as RGBA, or None (empty/unsupported)."""
    if len(chunk_data) < 12 or not struct.unpack_from(">I", chunk_data, 8)[0]:
        return None
    texs = parse_nut(chunk_data, 12)
    if not texs:
        return None
    t = texs[0]
    raw = chunk_data[t["data_off"]:t["data_off"] + t["data_size"]]
    try:
        im = Image.open(io.BytesIO(_dds.build(t, raw)))
        im.load()
    except Exception:
        return None
    return im.convert("RGBA")
