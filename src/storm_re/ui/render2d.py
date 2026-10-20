"""Compose nuccChunkSprite parts onto a canvas with PIL."""

from __future__ import annotations

from PIL import Image, ImageChops, ImageDraw

from .sprite import Sprite


def _inv_affine(p0, p1, p2, w, h):
    """Inverse affine (output px -> crop px) for crop (0,0)->p0, (w,0)->p1, (0,h)->p2."""
    ax, ay = (p1[0] - p0[0]) / w, (p1[1] - p0[1]) / w
    bx, by = (p2[0] - p0[0]) / h, (p2[1] - p0[1]) / h
    det = ax * by - bx * ay
    if abs(det) < 1e-9:
        return None
    ia, ib, ic, id_ = by / det, -bx / det, -ay / det, ax / det
    return (ia, ib, -(ia * p0[0] + ib * p0[1]), ic, id_, -(ic * p0[0] + id_ * p0[1]))


def _clamp_crop(tex: Image.Image, u: int, v: int, w: int, h: int) -> Image.Image:
    """Crop with a 1 px edge-replicated border so bilinear stretch never samples outside."""
    c = tex.crop((u, v, u + w, v + h))
    out = Image.new("RGBA", (w + 2, h + 2))
    out.paste(c, (1, 1))
    out.paste(c.crop((0, 0, w, 1)), (1, 0))
    out.paste(c.crop((0, h - 1, w, h)), (1, h + 1))
    col_l, col_r = out.crop((1, 0, 2, h + 2)), out.crop((w, 0, w + 1, h + 2))
    out.paste(col_l, (0, 0))
    out.paste(col_r, (w + 1, 0))
    return out


def draw_sprite(canvas: Image.Image, spr: Sprite, textures: dict, at=(0.0, 0.0),
                y_up: bool = False, pattern: dict | None = None, part_state: dict | None = None,
                opacity: float = 1.0) -> list[dict]:
    """Draw every visible part; returns per-part placement records."""
    out = []
    for i, part in enumerate(spr.parts):
        st = (part_state or {}).get(i, {})
        if part.hidden or not part.patterns:
            continue
        tex_key = spr.textures[part.tex] if part.tex < len(spr.textures) else None
        tex = textures.get(tex_key[1] if tex_key else None)
        if tex is None:
            continue
        pi = (pattern or {}).get(i, st.get("pattern", 0))
        u, v = part.patterns[min(pi, len(part.patterns) - 1)]
        w, h = max(part.uv_w, 1), max(part.uv_h, 1)
        crop = _clamp_crop(tex, u, v, w, h)
        a = ((part.argb >> 24) & 0xFF) / 255 * opacity * st.get("alpha", 1.0)
        if a < 1:
            al = crop.getchannel("A").point(lambda x, a=a: int(x * a))
            crop.putalpha(al)
        rgb = part.argb & 0xFFFFFF
        if rgb != 0xFFFFFF:  # the part colour multiplies the texture (xcmn_button_bar: 0xB4000000 = black)
            cr, cg, cb = (rgb >> 16) & 0xFF, (rgb >> 8) & 0xFF, rgb & 0xFF
            r_, g_, b_, a_ = crop.split()
            crop = Image.merge("RGBA", (r_.point(lambda v: v * cr // 255), g_.point(lambda v: v * cg // 255),
                                        b_.point(lambda v: v * cb // 255), a_))
        ox, oy = st.get("offset", (0.0, 0.0))
        sx, sy = st.get("scale", (1.0, 1.0))
        sgn = -1 if y_up else 1
        pts = []
        for vi in part.verts[:3]:
            x, y = spr.verts[vi]
            pts.append((at[0] + (x * sx + ox), at[1] + sgn * (y * sy + oy)))
        m = _inv_affine(pts[0], pts[1], pts[2], w, h)
        if m is None:
            continue
        m = (m[0], m[1], m[2] + 1, m[3], m[4], m[5] + 1)  # into the bordered crop
        # mask to the destination quad so the border never draws
        qmask = Image.new("L", canvas.size, 0)
        p3 = (pts[1][0] + pts[2][0] - pts[0][0], pts[1][1] + pts[2][1] - pts[0][1])
        ImageDraw.Draw(qmask).polygon([pts[0], pts[1], p3, pts[2]], fill=255)
        layer = crop.transform(canvas.size, Image.AFFINE, m, resample=Image.BILINEAR)
        layer.putalpha(ImageChops.multiply(layer.getchannel("A"), qmask))
        canvas.alpha_composite(layer)
        out.append({"part": i, "uv": [u, v, w, h], "quad": [list(map(round, p)) for p in pts],
                    "blend": part.blend})
    return out
