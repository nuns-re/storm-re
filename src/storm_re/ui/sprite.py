"""nuccChunkSprite / nuccChunkSpriteAnm (2D UI sprites, Storm 1 era).

Layouts from NSUNS1 nuccChunkSprite::Parse (0x4FE660), part swap 0x4FE580,
nuccSprite::_DrawType2 (0x4AF7F0), nuccChunkSpriteAnm::Parse (0x4FEC70) and
nuccSpriteAnm::Animate (0x4B7390). All fields big-endian.

Sprite:  u16 parts, u16 verts, u16 texrefs; [ver>=0x70: s16 cx, s16 cy]
         parts[] (28 B): u32 argb, u8 n_uv, u8 n_dummy, u8 ?, u8 tex,
                         u16 uv_w, u16 uv_h, s16 ?, s16 ?, u16 v[4], u32 flags
                  then n_uv*(u16 u, u16 v) patterns, n_dummy*(s16, s16)
         verts[]: s16 x, s16 y      texrefs[]: u32 page-local chunk ref
Quad corners: v0=(u,v) v1=(u+w,v) v2=(u,v+h) v3=(u+w,v+h).
flags bit8|bit10 = hidden; (flags>>11 & 3) = blend mode.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

TRACK_KEYS = [  # (mask bit, key, element size, element format)
    (0x01, "offset", 8, ">2f"),
    (0x02, "scale", 8, ">2f"),
    (0x04, "rotate", 2, ">h"),
    (0x08, "color", 4, ">I"),
    (0x20, "pattern", 2, ">H"),
    (0x40, "uv_offset", 8, ">2f"),
]


@dataclass
class Part:
    argb: int
    tex: int
    uv_w: int
    uv_h: int
    pivot: tuple[int, int]
    verts: tuple[int, int, int, int]
    flags: int
    patterns: list[tuple[int, int]] = field(default_factory=list)
    dummies: list[tuple[int, int]] = field(default_factory=list)

    @property
    def hidden(self) -> bool:
        return bool(self.flags & 0x500)

    @property
    def blend(self) -> int:
        return (self.flags >> 11) & 3


@dataclass
class Sprite:
    name: str
    center: tuple[int, int]
    parts: list[Part]
    verts: list[tuple[int, int]]
    textures: list[tuple[str, str, str] | None]

    def bounds(self) -> tuple[int, int, int, int]:
        xs = [v[0] for v in self.verts] or [0]
        ys = [v[1] for v in self.verts] or [0]
        return min(xs), min(ys), max(xs), max(ys)


def parse_sprite(chunk) -> Sprite:
    d = chunk.data
    n_parts, n_verts, n_tex = struct.unpack_from(">3H", d, 0)
    p = 6
    center = (0, 0)
    if chunk.version >= 0x70:
        center = struct.unpack_from(">2h", d, p)
        p += 4
    parts = []
    for _ in range(n_parts):
        argb, n_uv, n_dm, _u, tex, uw, uh, px, py, a, b, c, e, flags = \
            struct.unpack_from(">I4B2H2h4HI", d, p)
        p += 28
        pats = [struct.unpack_from(">2H", d, p + 4 * i) for i in range(n_uv)]
        p += 4 * n_uv
        dms = [struct.unpack_from(">2h", d, p + 4 * i) for i in range(n_dm)]
        p += 4 * n_dm
        parts.append(Part(argb, tex, uw, uh, (px, py), (a, b, c, e), flags, pats, dms))
    verts = [struct.unpack_from(">2h", d, p + 4 * i) for i in range(n_verts)]
    p += 4 * n_verts
    texrefs = [struct.unpack_from(">I", d, p + 4 * i)[0] for i in range(n_tex)]
    return Sprite(chunk.name, tuple(center), parts, verts, [chunk.ref(r) for r in texrefs])


def parse_sprite_anm(chunk) -> dict:
    d = chunk.data
    n_tracks, spr_ref, flags, _size = struct.unpack_from(">IIHH", d, 0)
    p = 12
    tracks = []
    frames = 0
    for _ in range(n_tracks):
        part, mask = struct.unpack_from(">HH", d, p)
        p += 4
        tr = {"part": part}
        for bit, key, esz, fmt in TRACK_KEYS:
            if not mask & bit:
                continue
            last = struct.unpack_from(">I", d, p)[0]
            p += 4
            vals = [struct.unpack_from(fmt, d, p + esz * i) for i in range(last + 1)]
            vals = [v[0] if len(v) == 1 else list(v) for v in vals]
            if key == "rotate":  # degrees, as nuccSpriteAnm::Animate converts
                if flags & 4:
                    vals = [v * 0.00012207031 * 57.29578 for v in vals]
                elif flags & 2:
                    vals = [(v & 0xFFFF) * 3.0517578e-05 * 57.29578 for v in vals]
            tr[key] = vals
            frames = max(frames, last + 1)
            p = (p + esz * (last + 1) + 3) & ~3
        tracks.append(tr)
    return {"name": chunk.name, "sprite": chunk.ref(spr_ref), "flags": flags,
            "frames": frames, "tracks": tracks}


def nine_slice(spr: Sprite, width: float | None, height: float | None) -> Sprite:
    """Stretch a multi-part frame sprite to width x height.

    Vertices right of / below the sprite centre move out by half the size
    change, left/top ones the other way: corner parts keep their size, edge
    and centre parts stretch. None keeps that axis. An approximation of how
    the game grows frame sprites (it moves parts with SetPartsOffset).
    """
    x0, y0, x1, y1 = spr.bounds()
    width = x1 - x0 if width is None else width
    height = y1 - y0 if height is None else height
    dx = (width - (x1 - x0)) / 2
    dy = (height - (y1 - y0)) / 2
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    verts = [(x + (dx if x > cx else -dx if x < cx else 0),
              y + (dy if y > cy else -dy if y < cy else 0)) for x, y in spr.verts]
    return Sprite(spr.name, spr.center, spr.parts, verts, spr.textures)
