"""Compose a UI screen from decoded game assets and write PNG/HTML/JSON.

Spec (JSON):
{
  "game": "s3", "size": [1280, 720], "background": "#101018" | null,
  "lang": "eng",
  "layers": [
    {"rect": [x, y, w, h], "color": "#000000a0"},
    {"image": "/abs/or/rel.png", "at": [x, y]},
    {"file": "data/ui/duel/duel_cmn00.xfbin", "clump": "duel_pauseplate00",
     "at": [640, 300], "scale": 1.0, "opacity": 1.0, "rot": 0,
     "attach": {"anm": "duel_base", "dummy": "dummy_base_time00", "frame": 0},
     "anm": "adv_face", "frame": 3,                  # material anm (UV/colour) at a frame: atlas icons
     "size": [w, h],                                 # 9-slice a part-per-bone frame clump
     "model_opacity": {"model": 0.3}},               # per-model opacity (measured fudge, document why)
    {"file": "...xfbin", "layout": "duel_base", "frame": 0, "map": {"dummy_x": "clump_y"}},
    {"file": "...xbattle_startmenu.xfbin", "sprite": "xbattle_strmenu_win01",
     "at": [640, 360], "scale": 1, "anm": "xbattle_strmenu_ar00", "frame": 0,
     "size": [w, h]},                                 # optional 9-slice stretch
    {"file": "...xfbin", "texture": "duel_cmn00", "crop": [u, v, w, h], "at": [x, y]},
    {"text": "Return to Battle", "at": [640, 300], "size": 22, "color": "#ffffff",
     "anchor": "mm", "font": null, "stroke": 2, "stroke_color": "#000000"},
    {"msg": "80166fa7", ...text layer keys...}       # text looked up by crc / id
    {"text": "RETRY", "game_font": "data/interface/font/xfgame_cmn.fnt.xfbin",
     "at": [640, 300], "anchor": "mm", "color": "#ffffff", "scale": 1.0,
     "tracking": 0.89, "clip": [x, y, w, h]}          # advance multiplier; clip box
  ]
}
"at" for clumps is added to the clump/dummy origin (screen px, y down).
Every layer may carry "name" and "frame_offset" (for animated exports), "layer_opacity" (alpha
multiplier) and "layer_tint" ([r, g, b] or one number: RGB multiplier on the rendered layer).
"""

from __future__ import annotations

import base64
import html
import io
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFont

from . import render2d, render3d, sprite as spr
from . import text as msgtext
from .render3d import Scene, euler_matrix, trs
from .xfbin import read as read_xfbin

FONT_FALLBACKS = ("/usr/share/fonts/liberation-sans-fonts/LiberationSans-Bold.ttf",
                  "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf")


class Assets:
    """Per-compose cache: xfbin path -> chunks, 2D sprites, 3D scene."""

    def __init__(self, resolve):
        self.resolve = resolve  # (path) -> local Path
        self._chunks: dict[str, list] = {}
        self._scenes: dict[str, Scene] = {}
        self._tex2d: dict[str, dict] = {}
        self.sources: dict[str, str] = {}

    def chunks(self, f: str):
        if f not in self._chunks:
            p = self.resolve(f)
            self.sources[f] = str(p)
            self._chunks[f] = read_xfbin(Path(p).read_bytes())
        return self._chunks[f]

    def scene(self, f: str) -> Scene:
        if f not in self._scenes:
            self._scenes[f] = Scene().add(self.chunks(f))
        return self._scenes[f]

    def textures(self, f: str) -> dict:
        if f not in self._tex2d:
            from . import texture
            self._tex2d[f] = {c.path: texture.decode(c.data) for c in self.chunks(f)
                              if c.type == "nuccChunkTexture"}
            self._tex2d[f] = {k: v for k, v in self._tex2d[f].items() if v is not None}
        return self._tex2d[f]

    def font(self, f: str):
        if not hasattr(self, "_fonts"):
            self._fonts = {}
        if f not in self._fonts:
            from .font import BitmapFont
            ch = next((c for c in self.chunks(f) if c.type == "nuccChunkFont"), None)
            if ch is None:
                raise ValueError(f"no nuccChunkFont in {f}")
            self._fonts[f] = BitmapFont(ch.data)
        return self._fonts[f]

    def chunk(self, f: str, typ: str, name: str):
        for c in self.chunks(f):
            if c.type == typ and c.name == name:
                return c
        names = sorted({c.name for c in self.chunks(f) if c.type == typ})
        raise ValueError(f"{typ} {name!r} not in {f}; have: {', '.join(names[:40])}")


def _color(s, default=(255, 255, 255, 255)):
    if s is None:
        return default
    if isinstance(s, (list, tuple)):
        return tuple(list(s) + [255] * (4 - len(s)))[:4]
    s = s.lstrip("#")
    if len(s) in (6, 8):
        v = [int(s[i:i + 2], 16) for i in range(0, len(s), 2)]
        return tuple(v + [255] * (4 - len(v)))
    raise ValueError(f"bad color {s!r}")


def _font(path, size):
    for p in ([path] if path else []) + list(FONT_FALLBACKS):
        try:
            return ImageFont.truetype(p, int(size))
        except OSError:
            continue
    return ImageFont.load_default()


def auto_map(scene: Scene, dummies: list[str]) -> dict[str, str]:
    """dummy name -> clump name by suffix: dummy_base_time00 -> duel_time00."""
    out = {}
    clumps = list(scene.clumps)
    for d in dummies:
        rest = d[6:] if d.startswith("dummy_") else d
        best, best_len = None, 0
        for c in clumps:
            tail = c.split("_", 1)[1] if "_" in c else c
            for cand in (c, tail):
                if (rest == cand or rest.endswith("_" + cand) or rest.endswith(cand)) and len(cand) > best_len:
                    best, best_len = c, len(cand)
        if best and best_len >= 4:
            out[d] = best
    return out


def nine_slice_bones(scene: Scene, clump_name: str, width: float | None, height: float | None) -> dict:
    """Bone overrides that stretch a part-per-bone frame clump to width x height (clump px).

    CC2 UI frames (S3 xcmn_window00 _lup/_up/.../_rdown, xcmn_choicebar00 _head/_center/_tail) have one root
    bone per part. ccUiWindow::SetSize (NSUNS3 0x14073E740) keeps the corner parts, moves them out by half the
    size change and scales the edge/centre parts by (size - fixed) / centre. Parts are classified by where their
    model sits relative to the centre part's model; child bones (decorations) follow their parent.
    """
    clump = scene.clumps[clump_name]
    boxes = {}
    for mref in [m for m in clump.models if m]:
        model = scene.models.get((mref[1], mref[2]))
        if model is None or not (0 <= model.coord_index < len(clump.coords)) or clump.parents[model.coord_index] >= 0:
            continue
        ref = clump.coords[model.coord_index]
        loc = scene.coord_local(ref)
        pts = np.array([(loc @ np.array([*p, 1.0]))[:2] for _g, ms in model.groups for me in ms for p in me.positions])
        if len(pts):
            boxes[ref[2]] = (loc, pts.min(0), pts.max(0))
    centre = next((k for k in boxes if k.endswith("_center")), None)
    if centre is None:
        raise ValueError(f"clump {clump_name} has no *_center part to nine-slice around")
    c0, c1 = boxes[centre][1], boxes[centre][2]
    lo = np.min([b[1] for b in boxes.values()], 0)
    hi = np.max([b[2] for b in boxes.values()], 0)
    want = [width, height]
    scale, shift = [1.0, 1.0], [0.0, 0.0]
    for ax in (0, 1):
        if want[ax] is None:
            continue
        mid = c1[ax] - c0[ax]
        fixed = (hi[ax] - lo[ax]) - mid
        scale[ax] = max(want[ax] - fixed, 0.0) / mid if mid else 1.0
        shift[ax] = (want[ax] - (hi[ax] - lo[ax])) / 2
    cx, cy = (c0 + c1) / 2
    out = {}
    for name, (loc, b0, b1) in boxes.items():
        t, k = [0.0, 0.0], [1.0, 1.0]
        for ax in (0, 1):
            if b1[ax] <= c0[ax] + 1e-3:
                t[ax] = -shift[ax]
            elif b0[ax] >= c1[ax] - 1e-3:
                t[ax] = shift[ax]
            else:  # spans the centre column/row: stretch about the centre
                k[ax] = scale[ax]
        m = np.eye(4)
        m[0, 0], m[1, 1] = k
        m[0, 3] = t[0] + cx * (1 - k[0])
        m[1, 3] = t[1] + cy * (1 - k[1])
        out[name] = m @ loc
    return out


def render_layer(L: dict, A: Assets, size, frame: float, lang: str, game: str, text_rows) -> tuple[Image.Image, dict]:
    canvas = Image.new("RGBA", size, (0, 0, 0, 0))
    info: dict = {"kind": None}
    fr = frame + float(L.get("frame", 0)) + float(L.get("frame_offset", 0))
    at = list(L.get("at", [0, 0])) + [0.0] * (3 - len(L.get("at", [0, 0])))
    sx, sy = size[0] / render3d.SCREEN[0], size[1] / render3d.SCREEN[1]

    if "rect" in L:
        x, y, w, h = L["rect"]
        ImageDraw.Draw(canvas).rectangle([x * sx, y * sy, (x + w) * sx, (y + h) * sy], fill=_color(L.get("color"), (0, 0, 0, 160)))
        if L.get("fade"):  # [left, right] px: alpha ramps in from the rect edges (help / key-help bars)
            fl, fr_ = L["fade"]
            ramp = np.ones(size[0], np.float32)
            xs = np.arange(size[0]) / sx
            if fl:
                ramp *= np.clip((xs - x) / fl, 0, 1)
            if fr_:
                ramp *= np.clip((x + w - xs) / fr_, 0, 1)
            a = np.asarray(canvas.getchannel("A"), np.float32) * ramp[None, :]
            canvas.putalpha(Image.fromarray(a.astype(np.uint8)))
        info["kind"] = "rect"
    elif "image" in L:
        im = Image.open(L["image"]).convert("RGBA")
        canvas.alpha_composite(im, (int(at[0]), int(at[1])))
        info["kind"] = "image"
    elif "texture" in L:
        f = L["file"]
        tex = next((im for p, im in A.textures(f).items() if Path(p).stem == L["texture"] or p == L["texture"]), None)
        if tex is None:
            raise ValueError(f"texture {L['texture']!r} not in {f}: {', '.join(A.textures(f))}")
        u, v, w, h = L.get("crop", [0, 0, *tex.size])
        crop = tex.crop((u, v, u + w, v + h))
        s = float(L.get("scale", 1.0))
        crop = crop.resize((max(1, int(w * s * sx)), max(1, int(h * s * sy))))
        canvas.alpha_composite(crop, (int(at[0] * sx - crop.width / 2), int(at[1] * sy - crop.height / 2)))
        info.update(kind="texture", crop=[u, v, w, h], tex_size=list(tex.size))
    elif "sprite" in L:
        f = L["file"]
        sp = spr.parse_sprite(A.chunk(f, "nuccChunkSprite", L["sprite"]))
        if L.get("size"):
            sp = spr.nine_slice(sp, *L["size"])
        if L.get("part_scale"):  # {part: [sx, sy, pivot x, pivot y]}: the game scaling one part (ccUiKeyHelpNS2 bar)
            verts = list(sp.verts)
            for k, (psx, psy, px, py) in L["part_scale"].items():
                for vi in set(sp.parts[int(k)].verts):
                    x, y = verts[vi]
                    verts[vi] = (px + (x - px) * psx, py + (y - py) * psy)
            sp = spr.Sprite(sp.name, sp.center, sp.parts, verts, sp.textures)
        state = {}
        if L.get("anm"):
            anm = spr.parse_sprite_anm(A.chunk(f, "nuccChunkSpriteAnm", L["anm"]))
            k = int(fr) % max(anm["frames"], 1)
            for tr in anm["tracks"]:
                st = state.setdefault(tr["part"], {})
                for key in ("offset", "scale", "pattern"):
                    if key in tr:
                        st[key] = tr[key][min(k, len(tr[key]) - 1)]
                if "color" in tr:
                    st["alpha"] = ((tr["color"][min(k, len(tr["color"]) - 1)] >> 24) & 0xFF) / 255
        s = float(L.get("scale", 1.0))
        tmp = Image.new("RGBA", (int(size[0] / s) + 1, int(size[1] / s) + 1), (0, 0, 0, 0)) if s != 1 else canvas
        pat = L.get("pattern")  # int = every part, or {part: pattern} (JSON keys are strings)
        pat = {i: pat for i in range(len(sp.parts))} if isinstance(pat, int) else             {int(k): v for k, v in pat.items()} if pat else None
        placed = render2d.draw_sprite(tmp, sp, A.textures(f), at=(at[0] * sx / s, at[1] * sy / s),
                                      pattern=pat, part_state=state,
                                      opacity=float(L.get("opacity", 1.0)))
        if s != 1:
            canvas.alpha_composite(tmp.resize((int(tmp.width * s), int(tmp.height * s)))
                                   .crop((0, 0, *size)))
        info.update(kind="sprite", parts=placed, bounds=list(sp.bounds()))
    elif "anm_object" in L:  # an anm instance: the clump models it references, posed and tinted at a frame
        f = L["file"]
        sc = A.scene(f)
        if L.get("with"):
            key = "|".join([f, *L["with"]])
            if key not in A._scenes:
                A._scenes[key] = Scene().add(A.chunks(f))
                for g in L["with"]:
                    A._scenes[key].add(A.chunks(g))
            sc = A._scenes[key]
        scale = float(L.get("scale", 1.0))
        root = trs(at, euler_matrix(0, 0, float(L.get("rot", 0))), (scale, scale, scale))
        # a list draws several anm instances of one clump in a single depth sort (xcmn_index + xcmn_index_exp:
        # the subtitle band lies behind the sun, which separate layers would cover)
        names = L["anm_object"] if isinstance(L["anm_object"], list) else [L["anm_object"]]
        tris = []
        for j, an in enumerate(names):
            mat = sc.material_state(an, fr)
            for k, (cname, models, loc, bop) in enumerate(sc.anm_object(an, fr)):
                tris += render3d.collect_clump(sc, cname, root, opacity=float(L.get("opacity", 1.0)), size=size,
                                               order=(j * 10 + k) * 100, overrides=loc, mat_anim=mat, only_models=models,
                                               bone_opacity=bop, model_opacity=L.get("model_opacity"))
        canvas = render3d.draw(tris, size)
        info.update(kind="anm_object", triangles=len(tris))
    elif "clump" in L or "layout" in L:
        f = L["file"]
        sc = A.scene(f)
        if L.get("with"):  # anms in one xfbin that drive clumps from others (S2 hkg_bg_obj -> adv_cmn)
            key = "|".join([f, *L["with"]])
            if key not in A._scenes:
                A._scenes[key] = Scene().add(A.chunks(f))
                for g in L["with"]:
                    A._scenes[key].add(A.chunks(g))
            sc = A._scenes[key]
        tris = []
        cam = None
        if L.get("camera") == "perspective":
            cam = {"perspective": True, "pos": (640, 360, -320), "fov": 45}
        scale = float(L.get("scale", 1.0))
        rot = euler_matrix(0, 0, float(L.get("rot", 0)))
        offset = trs(at, rot, (scale, scale, scale))
        if "layout" in L:
            dm = sc.dummy_matrices(L["layout"], fr)
            mapping = auto_map(sc, list(dm))
            mapping.update(L.get("map", {}))
            placed = []
            # a dummy whose anm target IS the clump's root coord poses that bone: override it rather than
            # stacking the anm pose on the coord's own rest pose (which applies a 180 deg X flip twice)
            targets = {e["target"][0]: e["target"][1] for e in sc.anms[L["layout"]]["entries"]
                       if e["format"] == 1 and e["target"] and e["target"][0] != "other"}
            for k, (dname, cname) in enumerate(sorted(mapping.items())):
                if dname not in dm or cname not in sc.clumps:
                    continue
                m, op = dm[dname]
                clump = sc.clumps[cname]
                ref = targets.get(dname)
                if ref and clump.coords and clump.parents[0] < 0 and tuple(ref) == tuple(clump.coords[0]):
                    root, over = offset, {clump.coords[0][2]: m}
                else:
                    root, over = offset @ m, None
                tris += render3d.collect_clump(sc, cname, root, opacity=op * float(L.get("opacity", 1)),
                                               cam=cam, size=size, order=k * 100, overrides=over)
                placed.append({"dummy": dname, "clump": cname,
                               "pos": [round(float(v), 2) for v in m[:3, 3]], "opacity": round(op, 3)})
            info.update(kind="layout", anm=L["layout"], placed=placed,
                        unplaced_dummies=sorted(set(dm) - set(mapping)))
        else:
            root = np.eye(4)
            op = float(L.get("opacity", 1.0))
            if L.get("attach"):
                at_ = L["attach"]
                dm = sc.dummy_matrices(at_["anm"], fr + float(at_.get("frame", 0)))
                if at_["dummy"] not in dm:
                    raise ValueError(f"dummy {at_['dummy']!r} not in anm {at_['anm']}: {', '.join(dm)}")
                root, dop = dm[at_["dummy"]]
                op *= dop
            over = sc.bone_locals(L["anm"], fr) if L.get("anm") else {}
            if L.get("size"):
                over.update(nine_slice_bones(sc, L["clump"], *L["size"]))
            over = over or None
            mat = sc.material_state(L["anm"], fr) if L.get("anm") else None
            tris = render3d.collect_clump(sc, L["clump"], offset @ root, opacity=op, cam=cam, size=size,
                                          overrides=over, mat_anim=mat, model_opacity=L.get("model_opacity"))
            if not tris and L["clump"] not in sc.clumps:
                raise ValueError(f"clump {L['clump']!r} not in {f}; have: {', '.join(sc.clumps)}")
            info.update(kind="clump")
        canvas = render3d.draw(tris, size)
        info["triangles"] = len(tris)
    elif "text" in L or "msg" in L:
        txt = L.get("text")
        if txt is None:
            hit = msgtext.search(text_rows(), str(L["msg"]), 1)
            if not hit:
                raise ValueError(f"message {L['msg']!r} not found for {game}/{lang}")
            txt = hit[0]["text"]
        gf = L.get("game_font")
        if gf:
            bf = A.font(gf)
            ax, ay = L.get("anchor", "mm")[:2]
            sc_ = float(L.get("scale", 1.0)) * sy
            if L.get("filter") == "bilinear":  # GPU-like glyph sampling (no area filter); same box as render()
                im = bf.render_bilinear(txt, _color(L.get("color")), sc_, advance=L.get("advance"),
                                        tracking=float(L.get("tracking", 1.0)))
                x = at[0] * sx - {"l": 0, "m": im.width / 2, "r": im.width}[ax]
                y = at[1] * sy - {"t": 0, "m": im.height / 2, "b": im.height, "a": 0, "s": im.height}[ay]
            else:
                im = bf.render(txt, _color(L.get("color")), sc_,
                               advance=L.get("advance"), tracking=float(L.get("tracking", 1.0)))
                x = at[0] * sx - {"l": 0, "m": im.width / 2, "r": im.width}[ax]
                y = at[1] * sy - {"t": 0, "m": im.height / 2, "b": im.height, "a": 0, "s": im.height}[ay]
            if L.get("shadow"):
                sh = im.copy()
                sh.putalpha(sh.getchannel("A").point(lambda v: v * 3 // 4))
                blk = Image.new("RGBA", sh.size, (0, 0, 0, 0))
                blk.putalpha(sh.getchannel("A"))
                canvas.alpha_composite(blk, (int(x) + 2, int(y) + 2))
            canvas.alpha_composite(im, (int(x), int(y)))
            info.update(kind="text", text=txt, font=bf.name)
        else:
            size_px = float(L.get("size", 22)) * sy
            font = _font(L.get("font"), size_px)
            d = ImageDraw.Draw(canvas)
            d.text((at[0] * sx, at[1] * sy), txt, font=font, fill=_color(L.get("color")),
                   anchor=L.get("anchor", "mm"), stroke_width=int(L.get("stroke", 0)),
                   stroke_fill=_color(L.get("stroke_color"), (0, 0, 0, 255)), align=L.get("align", "center"))
            info.update(kind="text", text=txt)
        if L.get("clip"):  # [x, y, w, h] in screen px: marquee/help strips
            cx0, cy0, cw, chh = L["clip"]
            m = Image.new("L", size, 0)
            ImageDraw.Draw(m).rectangle([cx0 * sx, cy0 * sy, (cx0 + cw) * sx, (cy0 + chh) * sy], fill=255)
            canvas.putalpha(ImageChops.multiply(canvas.getchannel("A"), m))
    else:
        raise ValueError(f"layer needs one of rect/image/texture/sprite/clump/layout/text/msg: {L}")
    tint = L.get("layer_tint")
    if tint is not None:  # RGB multiplier on the finished layer: [r, g, b] or one number (S3 timeline: unselected 0.5)
        f = [float(tint)] * 3 if isinstance(tint, (int, float)) else [float(v) for v in tint]
        r, g, b, a = canvas.split()
        canvas = Image.merge("RGBA", [c.point(lambda v, k=k: min(255, int(v * k))) for c, k in zip((r, g, b), f)] + [a])
    op = L.get("layer_opacity")
    if op is not None:
        a = canvas.getchannel("A").point(lambda v: int(v * float(op)))
        canvas.putalpha(a)
    info["bbox"] = list(canvas.getbbox() or (0, 0, 0, 0))
    return canvas, info


def render(spec: dict, resolve, frame: float = 0, assets: Assets | None = None, rows_cache=None):
    size = tuple(spec.get("size", render3d.SCREEN))
    A = assets or Assets(resolve)
    lang, game = spec.get("lang", "eng"), spec.get("game", "")
    cache = rows_cache if rows_cache is not None else {}

    def text_rows():
        if "rows" not in cache:
            from .. import config
            cache["rows"] = msgtext.load(config.assets_root(), config.asset_game(game), lang)
        return cache["rows"]

    base = Image.new("RGBA", size, _color(spec["background"]) if spec.get("background") else (0, 0, 0, 0))
    layers = []
    for i, L in enumerate(spec.get("layers", [])):
        im, info = render_layer(L, A, size, frame, lang, game, text_rows)
        base.alpha_composite(im)
        layers.append((L.get("name") or f"layer{i:02d}_{info['kind']}", im, info, L))
    return base, layers, A


def export(spec: dict, resolve, out_dir: Path, frames: int = 0, step: float = 1.0) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    flat, layers, A = render(spec, resolve)
    flat.save(out_dir / "screen.png")
    html_layers, layout = [], []
    (out_dir / "layers").mkdir(exist_ok=True)
    for name, im, info, L in layers:
        bb = im.getbbox()
        rec = {"name": name, **{k: v for k, v in info.items() if k != "parts"}, "spec": L}
        if "parts" in info:
            rec["parts"] = info["parts"]
        if bb:
            crop = im.crop(bb)
            fn = f"layers/{name}.png"
            crop.save(out_dir / fn)
            rec["png"] = fn
            if info["kind"] == "text":
                Ls = L
                html_layers.append(
                    f'<div class="t" style="left:{bb[0]}px;top:{bb[1]}px;width:{bb[2]-bb[0]}px;height:{bb[3]-bb[1]}px;'
                    f'font-size:{float(Ls.get("size", 22))}px;color:{_css(Ls.get("color"))};'
                    f'{_stroke_css(Ls)}">{html.escape(info["text"])}</div>')
            else:
                html_layers.append(f'<img src="{fn}" style="left:{bb[0]}px;top:{bb[1]}px" alt="{html.escape(name)}">')
        layout.append(rec)
    gif = None
    if frames > 1:
        imgs = []
        rows_cache: dict = {}
        for k in range(frames):
            im, _l, _a = render(spec, resolve, frame=k * step, assets=A, rows_cache=rows_cache)
            bg = Image.new("RGBA", im.size, (24, 24, 32, 255))
            bg.alpha_composite(im)
            imgs.append(bg.convert("P", palette=Image.ADAPTIVE))
        gif = out_dir / "anim.gif"
        imgs[0].save(gif, save_all=True, append_images=imgs[1:], duration=int(1000 / 60 * step * 2), loop=0)
    w, h = flat.size
    bgcss = _css(spec.get("background")) if spec.get("background") else "#1a1a22"
    doc = f"""<!doctype html><html><head><meta charset="utf-8"><title>{html.escape(spec.get('title', 'UI replica'))}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
body{{margin:0;background:#0d0d12;display:flex;justify-content:center;padding:16px;font-family:'Liberation Sans',Arial,sans-serif}}
.stage{{position:relative;width:{w}px;height:{h}px;background:{bgcss};overflow:hidden;transform-origin:top left}}
.stage img,.stage .t{{position:absolute}}
.t{{display:flex;align-items:center;justify-content:center;font-weight:700;white-space:pre}}
</style></head><body><div class="stage">
{chr(10).join(html_layers)}
</div></body></html>"""
    (out_dir / "index.html").write_text(doc, encoding="utf-8")
    manifest = {"size": [w, h], "screen": "screen.png", "html": "index.html",
                "gif": gif.name if gif else None, "sources": A.sources, "layers": layout}
    (out_dir / "layout.json").write_text(json.dumps(manifest, indent=2, default=_jsonable), encoding="utf-8")
    return {"out": str(out_dir), **{k: v for k, v in manifest.items() if k != "layers"},
            "layers": [{k: r.get(k) for k in ("name", "kind", "bbox", "png", "triangles", "placed", "unplaced_dummies", "text")
                        if r.get(k) is not None} for r in layout]}


def _jsonable(o):
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, set):
        return sorted(o)
    return str(o)


def _css(c) -> str:
    r, g, b, a = _color(c)
    return f"rgba({r},{g},{b},{a / 255:.3f})"


def _stroke_css(L) -> str:
    w = int(L.get("stroke", 0))
    if not w:
        return ""
    c = _css(L.get("stroke_color", "#000000"))
    return f"-webkit-text-stroke:{w}px {c};paint-order:stroke fill;"


def sheet(A: Assets, f: str, cell=(320, 200), cols: int = 4, frame: float = 0) -> tuple[Image.Image, list[dict]]:
    """Contact sheet of every sprite (S1) or clump (S2+) in one xfbin."""
    chunks = A.chunks(f)
    items: list[tuple[str, str]] = [("sprite", c.name) for c in chunks if c.type == "nuccChunkSprite"]
    sc = A.scene(f)
    items += [("clump", n) for n in sc.clumps]
    clumped = {m[2] for cl in sc.clumps.values() for m in cl.models if m}
    items += [("model", k[1]) for k in sc.models if k[1] not in clumped]
    rows = max(1, math.ceil(len(items) / cols))
    out = Image.new("RGBA", (cols * cell[0], rows * cell[1]), (40, 40, 52, 255))
    d = ImageDraw.Draw(out)
    font = _font(None, 12)
    meta = []
    for i, (kind, name) in enumerate(items):
        size = render3d.SCREEN
        if kind == "sprite":
            im, info = render_layer({"file": f, "sprite": name, "at": [640, 360]}, A, size, frame, "eng", "", lambda: [])
        elif kind == "clump":
            im, info = render_layer({"file": f, "clump": name, "at": [640, 360]}, A, size, frame, "eng", "", lambda: [])
        else:
            mdl = next(m for k, m in sc.models.items() if k[1] == name)
            tmp = Scene(textures=sc.textures, coords=sc.coords, models={("", name): mdl}, materials=sc.materials)
            tmp.clumps = {name: render3d.sc.Clump(name, [None], [-1], [("nuccChunkModel", "", name)])}
            root = np.eye(4)
            root[:3, 3] = [640, 360, 0]
            im = render3d.draw(render3d.collect_clump(tmp, name, root), size)
            info = {"kind": "model"}
        bb = im.getbbox()
        x0, y0 = (i % cols) * cell[0], (i // cols) * cell[1]
        if bb:
            crop = im.crop(bb)
            crop.thumbnail((cell[0] - 8, cell[1] - 24))
            out.alpha_composite(crop, (x0 + (cell[0] - crop.width) // 2, y0 + 18 + (cell[1] - 22 - crop.height) // 2))
        d.text((x0 + 4, y0 + 3), f"{kind}: {name}", fill=(255, 220, 90, 255), font=font)
        meta.append({"kind": kind, "name": name, "cell": i, "bbox_at_center": list(bb) if bb else None})
    return out, meta
