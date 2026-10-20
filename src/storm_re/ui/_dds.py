"""NUT texture -> DDS (DX9 legacy header)."""
import struct

FOURCC = {0: b"DXT1", 1: b"DXT3", 2: b"DXT5"}
# fmt -> (bitcount, R, G, B, A masks) for little-endian pixel words
MASKS = {
    8:  (16, 0xF800, 0x07E0, 0x001F, 0),        # B5G6R5
    6:  (16, 0x7C00, 0x03E0, 0x001F, 0x8000),   # B5G5R5A1
    7:  (16, 0x0F00, 0x00F0, 0x000F, 0xF000),   # B4G4R4A4
    14: (32, 0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000),  # B8G8R8A8
    17: (32, 0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000),
}

def swap16(b):
    a = bytearray(b); a[0::2], a[1::2] = b[1::2], b[0::2]; return bytes(a)

def swap32(b):
    a = bytearray(b)
    a[0::4], a[1::4], a[2::4], a[3::4] = b[3::4], b[2::4], b[1::4], b[0::4]
    return bytes(a)

def build(t, data, swap=None):
    fmt, w, h, mips = t["fmt"], t["w"], t["h"], max(t["mips"], 1)
    flags = 0x1 | 0x2 | 0x4 | 0x1000 | (0x20000 if mips > 1 else 0)
    caps = 0x1000 | ((0x8 | 0x400000) if mips > 1 else 0)
    caps2 = t["cube"] & 0xFE00
    if caps2:
        caps |= 0x8
    if fmt in FOURCC:
        pf = struct.pack("<II4s5I", 32, 0x4, FOURCC[fmt], 0, 0, 0, 0, 0)
        bs = 8 if fmt == 0 else 16
        pitch = max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * bs
        flags |= 0x80000
    elif fmt in MASKS:
        bits, r, g, b, a = MASKS[fmt]
        pf = struct.pack("<II4s5I", 32, 0x40 | (0x1 if a else 0), b"\0" * 4, bits, r, g, b, a)
        pitch = w * bits // 8
        flags |= 0x8
        if swap is None:
            swap = True
        if swap:
            data = swap16(data) if bits == 16 else swap32(data)
    else:
        raise ValueError(f"unsupported NUT pixel format {fmt}")
    hdr = struct.pack("<4s7I44x", b"DDS ", 124, flags, h, w, pitch, 0, mips) + pf + \
        struct.pack("<4I4x", caps, caps2, 0, 0)
    assert len(hdr) == 128
    return hdr + data
