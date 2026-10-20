"""storm-re ui: format decoders (unit) and recreation checks against extracted data (live).

Live tests skip when ~/storm-cpk-extracted is absent. The Storm 1 pause numbers come from a
live capture (NSUNS1 1P vs COM, 2026-10-19): window x 277..1000, y 223..496 at 1280x720,
rows 44 px apart; the recreation must stay within a few pixels of them. The Storm 2 and Storm 3 HD
pause numbers come from live Free Battle captures taken 2026-10-20 (in-process back-buffer shots at
1280x720), measured with the same detectors the tests apply to the recreation.
"""

import json
import struct
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from storm_re.ui import font, scene, sprite, text
from storm_re.ui.xfbin import Chunk, read as read_xfbin

ROOT = Path("~/storm-cpk-extracted").expanduser()
S1 = ROOT / "storm1/data/disc/dataRegion"
S2 = ROOT / "storm2/data/disc/dataRegion"
S3 = ROOT / "storm3hd/data/disc/dataRegion"
HAVE_ASSETS = (S1 / "data/interface/battle/eng/xbattle_startmenu.xfbin").is_file()


def sprite_chunk() -> Chunk:
    """One-part sprite as NSUNS1 nuccChunkSprite::Parse reads it (version >= 0x70)."""
    d = struct.pack(">3H", 1, 4, 1) + struct.pack(">2h", 13, 15)
    d += struct.pack(">I4B2H2h4HI", 0xFFFFFFFF, 1, 1, 0xFF, 0, 45, 37, 13, -15, 0, 1, 2, 3, 0)
    d += struct.pack(">2H", 411, 220) + struct.pack(">2h", 5, 6)
    d += b"".join(struct.pack(">2h", x, y) for x, y in ((-13, 15), (-13, -15), (12, 15), (12, -15)))
    d += struct.pack(">I", 2)
    return Chunk("nuccChunkSprite", "x/a.spr.xfbin", "a", 0x7A, d, 0,
                 refs=[None, None, ("nuccChunkTexture", "x/a.nut", "a")])


class SpriteFormatTests(unittest.TestCase):
    def test_sprite_fields_land_where_the_engine_reads_them(self):
        s = sprite.parse_sprite(sprite_chunk())
        self.assertEqual(s.center, (13, 15))
        p = s.parts[0]
        self.assertEqual((p.uv_w, p.uv_h), (45, 37))
        self.assertEqual(p.patterns, [(411, 220)])
        self.assertEqual(p.dummies, [(5, 6)])
        self.assertEqual(s.verts[3], (12, -15))
        self.assertEqual(s.textures, [("nuccChunkTexture", "x/a.nut", "a")])  # page-local ref 2

    def test_hidden_and_blend_come_from_flags(self):
        p = sprite.Part(0, 0, 1, 1, (0, 0), (0, 1, 2, 3), 0x100 | (2 << 11))
        self.assertTrue(p.hidden)
        self.assertEqual(p.blend, 2)

    def test_nine_slice_keeps_corners_and_grows_the_middle(self):
        s = sprite.Sprite("w", (0, 0), [], [(-128, -64), (-48, -14), (48, 14), (128, 64)], [])
        g = sprite.nine_slice(s, 456, 228)
        self.assertEqual(g.verts[0], (-228, -114))
        self.assertEqual(g.verts[1], (-148, -64))     # corner part edge moved with its corner
        self.assertEqual(g.bounds(), (-228, -114, 228, 114))

    def test_sprite_anm_offset_track(self):
        body = struct.pack(">HH", 0, 1) + struct.pack(">I", 1) + struct.pack(">4f", 0.0, 0.0, -0.5, 0.0)
        d = struct.pack(">IIHH", 1, 1, 4, len(body)) + body
        ch = Chunk("nuccChunkSpriteAnm", "x", "a", 0x7A, d, 0, refs=[None, ("nuccChunkSprite", "x", "a")])
        a = sprite.parse_sprite_anm(ch)
        self.assertEqual(a["frames"], 2)
        self.assertEqual(a["tracks"][0]["offset"], [[0.0, 0.0], [-0.5, 0.0]])


class FontFormatTests(unittest.TestCase):
    def test_glyphs_sit_on_the_baseline_when_bearing_y_is_an_ascent(self):
        # S2/S3 NFH glyph records store bearing y as the ascent (22 for a capital); drawing at y - by put
        # every glyph above the image and the S2/S3 pause text rendered empty.
        from storm_re.ui.font import BitmapFont, Glyph
        f = BitmapFont.__new__(BitmapFont)
        f.glyphs = {ord("A"): Glyph(0, 0, 4, 22, 0, 22, 5), ord("e"): Glyph(4, 0, 4, 16, 0, 16, 5)}
        f.cell, f.ascent = 28, 22.0
        f.atlas = Image.new("RGBA", (8, 22), (255, 255, 255, 255))
        im = f.render("Ae")
        a = np.asarray(im.getchannel("A"))
        self.assertGreater(a[:, :4].sum(), 0)
        self.assertEqual(int(np.nonzero(a[:, :4].any(1))[0].max()), int(np.nonzero(a[:, 5:9].any(1))[0].max()))


class RenderRuleTests(unittest.TestCase):
    def test_quad_has_no_diagonal_seam(self):
        # a half-transparent quad: blending its two triangles separately darkened the shared diagonal
        from storm_re.ui import render3d
        tex = Image.new("RGBA", (4, 4), (200, 100, 50, 128))
        pts = [(10, 10), (50, 10), (10, 40), (50, 40)]
        uv = [(0, 0), (1, 0), (0, 1), (1, 1)]
        tris = [render3d.Tri(0, 0, [pts[i] for i in ix], [uv[i] for i in ix], tex, (255, 255, 255, 255), False, "c/q")
                for ix in ((0, 1, 2), (2, 1, 3))]
        a = np.asarray(render3d.draw(tris, (64, 64)))[12:38, 12:48, 3]
        self.assertEqual(int(a.min()), int(a.max()))

    def test_nud_dst_factor_1_is_alpha_blend_and_2_is_additive(self):
        # S3 HD UI: dst 1 = backgrounds and *_sdw shadows (113 meshes), dst 2 = *_eff glows only. Treating 1 as
        # additive washed the S3 window's tinted corner decorations out to white.
        from storm_re.ui import render3d, scene
        sc = render3d.Scene()
        quad = dict(positions=[(0, 0, 0), (10, 0, 0), (0, 10, 0)], uvs=[(0, 0)] * 3, colors=[(255, 255, 255, 255)] * 3,
                    triangles=[(0, 1, 2)], src_factor=1)
        for name, dst in (("bg", 1), ("eff", 2)):
            sc.models[("p", name)] = scene.Model(name, None, -1, [], [("g", [scene.Mesh(**quad, dst_factor=dst)])])
        sc.clumps["c"] = scene.Clump("c", [], [], [("nuccChunkModel", "p", "bg"), ("nuccChunkModel", "p", "eff")])
        tris = render3d.collect_clump(sc, "c", np.eye(4))
        self.assertEqual({t.label.split("/")[1]: t.additive for t in tris}, {"bg": False, "eff": True})


class NineSliceClumpTests(unittest.TestCase):
    @unittest.skipUnless((S3 / "data/ui/cmn/xcmn00.xfbin").is_file(), "extracted Storm 3 HD assets not present")
    def test_window_frame_grows_to_the_requested_size_with_fixed_corners(self):
        from storm_re.ui import compose
        A = compose.Assets(lambda f: str(S3 / f))
        for w, h in ((300, 200), (588, 348)):
            _im, info = compose.render_layer({"file": "data/ui/cmn/xcmn00.xfbin", "clump": "xcmn_window00",
                                              "at": [640, 360], "size": [w, h]}, A, (1280, 720), 0, "eng", "s3", lambda: [])
            x0, y0, x1, y1 = info["bbox"]
            self.assertLessEqual(abs((x1 - x0) - w), 4, info["bbox"])
            self.assertLessEqual(abs((y1 - y0) - h), 4, info["bbox"])


class TextFormatTests(unittest.TestCase):
    def test_message_key_is_crc32_bzip2_little_endian(self):
        # Storm 3 HD messageInfo stores battlestartmenu_006 ("Return to Character Select") under e349046b
        self.assertEqual(text.message_key("battlestartmenu_006"), "e349046b")

    def test_message_info_pointers_are_field_relative(self):
        head = struct.pack(">I", 0) + struct.pack("<3I", 1001, 1, 8)
        entry = bytearray(0x28)
        entry[4:8] = bytes.fromhex("e349046b")
        t = b"Return to Character Select\0"
        base = 0x10
        str_off = base + 0x28
        struct.pack_into("<Q", entry, 0x14, str_off - (base + 0x14))
        rows = text.parse_message_info(bytes(head) + bytes(entry) + t)
        self.assertEqual(rows[0]["text"], "Return to Character Select")
        self.assertEqual(text.search(rows, "battlestartmenu_006")[0]["text"], "Return to Character Select")


@unittest.skipUnless(HAVE_ASSETS, "extracted Storm assets not present")
class LiveDecodeTests(unittest.TestCase):
    def test_storm1_startmenu_decodes_every_sprite(self):
        cs = read_xfbin((S1 / "data/interface/battle/eng/xbattle_startmenu.xfbin").read_bytes())
        sprites = [sprite.parse_sprite(c) for c in cs if c.type == "nuccChunkSprite"]
        self.assertEqual(len(sprites), 23)
        self.assertTrue(all(s.textures and s.textures[0][0] == "nuccChunkTexture" for s in sprites))

    def test_storm3_duel_ui_scene_parses_without_errors(self):
        from storm_re.ui.render3d import Scene
        sc = Scene().add(read_xfbin((S3 / "data/ui/duel/duel_cmn00.xfbin").read_bytes()))
        self.assertEqual(sc.errors, [])
        self.assertIn("duel_pauseplate00", sc.clumps)
        # anm references resolve by name through the page reference table, not to a shared dummy_
        names = [b[0] for c in sc.anms["duel_dummy_pauseplate00"]["clumps"] for b in c["bones"]]
        self.assertEqual(names, ["dummy_duel_pauseplate", "dummy_duel_pauseplate_text"])

    def test_storm1_font_decodes(self):
        ch = read_xfbin((S1 / "data/interface/font/xfgame_cmn.fnt.xfbin").read_bytes())[0]
        f = font.BitmapFont(ch.data)
        self.assertEqual(len(f.glyphs), 3684)            # 3683 records + the space fallback
        self.assertGreater(f.render("1P COMMAND CHART").getbbox()[2], 200)

    def test_text_ids_resolve_in_each_game(self):
        self.assertEqual(text.search(text.load(ROOT, "storm1"), "start_top_16", 1)[0]["text"], "1P COMMAND CHART")
        self.assertEqual(text.search(text.load(ROOT, "storm3hd"), "battlestartmenu_006", 1)[0]["text"],
                         "Return to Character Select")


@unittest.skipUnless(HAVE_ASSETS, "extracted Storm assets not present")
class Storm1PauseRecreationTests(unittest.TestCase):
    """The recipe must reproduce the live capture's geometry (see module docstring)."""

    def test_window_and_rows_match_the_live_capture(self):
        from storm_re.ui import compose
        spec = json.loads((Path(__file__).parent / "fixtures/s1_pause_spec.json").read_text())
        _flat, layers, _a = compose.render(spec, lambda f: str(S1 / f))
        by = {name: info for name, _im, info, _l in layers}
        x0, y0, x1, y1 = by["window"]["bbox"]
        for got, want in ((x0, 277), (x1, 1000), (y0, 223), (y1, 496)):
            self.assertLessEqual(abs(got - want), 8, by["window"]["bbox"])
        centers = [(by[f"item{i}"]["bbox"][1] + by[f"item{i}"]["bbox"][3]) / 2 for i in range(5)]
        self.assertTrue(all(abs((b - a) - 44) <= 2 for a, b in zip(centers, centers[1:])), centers)



def _frame(img: np.ndarray, y: int, x: int, thr: int) -> tuple[int, int, int, int]:
    """First pixel brighter than thr (RGB sum) scanning in from each side along row y / column x."""
    L = img[..., :3].astype(int).sum(2)
    row, col = L[y], L[:, x]
    return (next(i for i in range(300, x) if row[i] > thr), next(i for i in range(980, x, -1) if row[i] > thr),
            next(i for i in range(150, y) if col[i] > thr), next(i for i in range(560, y, -1) if col[i] > thr))


def _ink_row_tops(img: np.ndarray, box) -> list[int]:
    """Top y of each text row inside box: near-black or red ink, as measured on the live captures."""
    a = img[..., :3].astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    ink = ((r < 90) & (g < 90) & (b < 90)) | ((r > 150) & (g < 60) & (b < 60)) | ((r - g > 50) & (r < 140) & (g < 60))
    x0, y0, x1, y1 = box
    prof = ink[y0:y1, x0:x1].sum(1)
    tops, start = [], None
    for i, v in enumerate(list(prof) + [0]):
        if v > 2 and start is None:
            start = i
        if v <= 2 and start is not None:
            if i - start > 6:
                tops.append(start + y0)
            start = None
    return tops


def _render_fixture(name: str, root: Path) -> np.ndarray:
    from storm_re.ui import compose
    spec = json.loads((Path(__file__).parent / f"fixtures/{name}").read_text())
    flat, _layers, _a = compose.render(spec, lambda f: str(root / f))
    return np.asarray(flat.convert("RGB"))


@unittest.skipUnless((S2 / "data/ui/cmn/cmn.xfbin").is_file(), "extracted Storm 2 assets not present")
class Storm2PauseRecreationTests(unittest.TestCase):
    """docs/ui-recipes/s2_pause.py (cursor on row 0) against the live NSUNS2 Free Battle capture."""

    def test_window_matches_the_live_capture(self):
        # live: parchment inside x 354..925, y 211..488 (centre (640, 350) from ccUiSelectWindowNS2::Initialize)
        got = _frame(_render_fixture("s2_pause_spec.json", S2), 350, 640, 500)
        for g, want in zip(got, (354, 925, 211, 488)):
            self.assertLessEqual(abs(g - want), 3, got)

    def test_rows_match_the_live_capture(self):
        # live ink tops; rows are fh 25 + 12 apart (CtrlDesign), first row at cy + 40 - H/2
        tops = _ink_row_tops(_render_fixture("s2_pause_spec.json", S2), (400, 225, 880, 470))
        self.assertEqual(len(tops), 6, tops)
        for g, want in zip(tops, (246, 285, 322, 359, 395, 432)):
            self.assertLessEqual(abs(g - want), 2, tops)


@unittest.skipUnless((S3 / "data/ui/cmn/xcmn00.xfbin").is_file(), "extracted Storm 3 HD assets not present")
class Storm3PauseRecreationTests(unittest.TestCase):
    """docs/ui-recipes/s3_pause.py (cursor on row 0) against the live NSUNS3 Free Battle capture."""

    def test_window_matches_the_live_capture(self):
        # live: 9-slice xcmn_window00 frame x 354..925, y 194..525
        got = _frame(_render_fixture("s3_pause_spec.json", S3), 300, 640, 400)
        for g, want in zip(got, (354, 925, 194, 525)):
            self.assertLessEqual(abs(g - want), 3, got)

    def test_rows_match_the_live_capture(self):
        # live ink tops, 40 px apart (28 + ccUiSelectList gap 12)
        tops = _ink_row_tops(_render_fixture("s3_pause_spec.json", S3), (380, 230, 900, 490))
        self.assertEqual(len(tops), 6, tops)
        for g, want in zip(tops, (252, 292, 332, 372, 411, 451)):
            self.assertLessEqual(abs(g - want), 2, tops)


if __name__ == "__main__":
    unittest.main()
