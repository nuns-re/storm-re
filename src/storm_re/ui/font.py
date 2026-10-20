"""nuccChunkFont bitmap fonts (Storm 1 xfgame_*.fnt.xfbin).

Layout from NSUNS1 nuccChunkFont::Parse (0x509370), big-endian:
  u32 header_size, u32 atlas_size, header 'NFH\\0' (+8 u32 glyph count,
  +0x50 u32[256] lead-byte table, +0x450 glyph records x 0x20), then an NTP3
  atlas. Glyph record: +4 u16 atlas x, +6 u16 atlas y (cells), +8 s16 bearing x
  and +0x0A s16 bearing y (1/64 px), +0x0C u16 advance (1/64 px), +0x14 u8 cell
  w, +0x15 u8 cell h, +0x16 u16 char code.
"""

from __future__ import annotations

import io
import math
import struct
from dataclasses import dataclass

from PIL import Image

from . import _dds, texture


@dataclass
class Glyph:
    x: int
    y: int
    w: int
    h: int
    bx: float
    by: float
    adv: float


class BitmapFont:
    def __init__(self, chunk_data: bytes):
        hs, ds = struct.unpack_from(">2I", chunk_data, 0)
        h = chunk_data[8:8 + hs]
        if h[:3] != b"NFH":
            raise ValueError("not an NFH font chunk")
        n = struct.unpack_from(">I", h, 8)[0]
        self.name = h[0x10:0x30].split(b"\0")[0].decode("latin1")
        self.glyphs: dict[int, Glyph] = {}
        for k in range(n):
            o = 0x450 + 0x20 * k
            if o + 0x20 > len(h):
                break
            x, y, bx, by, adv = struct.unpack_from(">HHhhH", h, o + 4)
            w, gh = h[o + 0x14], h[o + 0x15]
            code = struct.unpack_from(">H", h, o + 0x16)[0]
            self.glyphs.setdefault(code, Glyph(x, y, w, gh, bx / 64, by / 64, adv / 64))
        self.cell = max((g.h for g in self.glyphs.values()), default=28)
        # S2/S3 fonts store bearing y as the ascent above the baseline (S1 stores 0)
        self.ascent = max((g.by for g in self.glyphs.values()), default=0.0)
        # the atlas has no space glyph; 0.4 em is a visual fallback, not from the code
        self.glyphs.setdefault(0x20, Glyph(0, 0, 0, 0, 0, 0, round(self.cell * 0.4)))
        self.atlas = self._atlas(chunk_data[8 + hs:8 + hs + ds])

    @staticmethod
    def _atlas(blob: bytes) -> Image.Image:
        texs = texture.parse_nut(blob, 0)
        if not texs:
            raise ValueError("font atlas is not NTP3")
        t = texs[0]
        im = Image.open(io.BytesIO(_dds.build(t, blob[t["data_off"]:t["data_off"] + t["data_size"]])))
        return im.convert("RGBA")

    def measure(self, s: str, scale: float = 1.0, advance: float | None = None,
                tracking: float = 1.0) -> tuple[float, float]:
        """advance: fixed per-character width. nuccFont2::GetStringWidthAndHeightCore
        (NSUNS1 0x4ADDF0) sums count * size * scale + spacing per character rather than
        glyph advances, so in-game strings are effectively monospaced."""
        lines = s.split("\n")
        if advance:
            w = max(len(ln) for ln in lines) * advance
        else:
            w = max(sum(self._g(c).adv * tracking for c in ln) for ln in lines) if lines else 0
        return w * scale, self.cell * len(lines) * scale

    def _g(self, c: str) -> Glyph:
        return self.glyphs.get(ord(c)) or self.glyphs.get(ord("?")) or Glyph(0, 0, 0, 0, 0, 0, self.cell / 2)

    def render(self, s: str, color=(255, 255, 255, 255), scale: float = 1.0,
               advance: float | None = None, tracking: float = 1.0) -> Image.Image:
        """Text as an RGBA image; glyph alpha tinted by color (atlas is white-on-alpha).
        With advance, each glyph is centred in a fixed-width cell."""
        w, h = self.measure(s, 1.0, advance, tracking)
        img = Image.new("RGBA", (max(1, int(w) + self.cell), max(1, int(h) + 4)), (0, 0, 0, 0))
        y = 0
        for ln in s.split("\n"):
            x = 0.0
            for c in ln:
                g = self._g(c)
                pad = (advance - g.adv) / 2 if advance else 0.0
                if g.w and g.h:
                    cell = self.atlas.crop((g.x, g.y, g.x + g.w, g.y + g.h))
                    img.alpha_composite(cell, (max(0, int(round(x + pad + g.bx))), int(round(y + self.ascent - g.by))))
                x += advance or g.adv * tracking
            y += self.cell
        # keep the logical string box so callers anchor on the measured width
        img = img.crop((0, 0, max(1, int(w)), img.height))
        if color != (255, 255, 255, 255):
            r, g_, b, a = img.split()
            cr, cg, cb, ca = color
            img = Image.merge("RGBA", (r.point(lambda v: v * cr // 255), g_.point(lambda v: v * cg // 255),
                                       b.point(lambda v: v * cb // 255), a.point(lambda v: v * ca // 255)))
        if scale != 1.0:
            img = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.LANCZOS)
        return img

    def render_bilinear(self, s: str, color=(255, 255, 255, 255), scale: float = 1.0,
                        advance: float | None = None, tracking: float = 1.0) -> Image.Image:
        """render() with the GPU's sampling: the same box and glyph placement, but each glyph quad is drawn
        from the atlas with plain bilinear filtering instead of an area-filtered downscale of the whole
        string, so small text stays as crisp as in the game."""
        w1, h1 = self.measure(s, 1.0, advance, tracking)
        bw, bh = max(1, int(w1)), max(1, int(h1) + 4)
        ow, oh = (max(1, int(bw * scale)), max(1, int(bh * scale))) if scale != 1.0 else (bw, bh)
        kx, ky = ow / bw, oh / bh
        img = Image.new("RGBA", (ow, oh), (0, 0, 0, 0))
        y = 0
        for ln in s.split("\n"):
            x = 0.0
            for c in ln:
                g = self._g(c)
                pad = (advance - g.adv) / 2 if advance else 0.0
                if g.w and g.h:
                    dx, dy = max(0, int(round(x + pad + g.bx))) * kx, int(round(y + self.ascent - g.by)) * ky
                    x0, y0 = int(math.floor(dx)), int(math.floor(dy))
                    qw, qh = int(math.ceil(g.w * kx + dx - x0)) + 1, int(math.ceil(g.h * ky + dy - y0)) + 1
                    cell = self.atlas.crop((g.x - 1, g.y - 1, g.x + g.w + 1, g.y + g.h + 1))
                    m = (1 / kx, 0, (x0 - dx) / kx + 1, 0, 1 / ky, (y0 - dy) / ky + 1)
                    img.alpha_composite(cell.transform((qw, qh), Image.AFFINE, m, resample=Image.BILINEAR), (x0, y0))
                x += advance or g.adv * tracking
            y += self.cell
        if color != (255, 255, 255, 255):
            r, g_, b, a = img.split()
            cr, cg, cb, ca = color
            img = Image.merge("RGBA", (r.point(lambda v: v * cr // 255), g_.point(lambda v: v * cg // 255),
                                       b.point(lambda v: v * cb // 255), a.point(lambda v: v * ca // 255)))
        return img
