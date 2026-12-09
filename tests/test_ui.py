"""storm-re ui: format decoders (unit) and decode/render checks against extracted data (live).

Live tests skip when the configured assets_root has no extracted game data.
"""

import json
import struct
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from storm_re.ui import font, scene, sprite, text
from storm_re.ui.xfbin import Chunk, read as read_xfbin

from storm_re import config  # noqa: E402

ROOT = config.assets_root()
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


@unittest.skipUnless((S2 / "data/ui/cmn/cmn.xfbin").is_file(), "extracted Storm 2 assets not present")
class Storm2AnmObjectTests(unittest.TestCase):
    """S2 menus are anm instances over shared clumps (ccUiMenuIndex xcmn_index_exp, adv_face icons)."""

    def _layer(self, L):
        from storm_re.ui import compose
        return compose.render_layer(L, compose.Assets(lambda f: str(S2 / f)), (1280, 720), 0, "eng", "s2", lambda: [])

    def test_anm_object_draws_only_the_models_its_anm_references(self):
        # xcmn_index_exp uses one model of the xcmn_index clump; the whole clump also draws the header bar
        _im, sub = self._layer({"file": "data/ui/cmn/cmn.xfbin", "anm_object": "xcmn_index_exp", "frame": 15})
        _im, whole = self._layer({"file": "data/ui/cmn/cmn.xfbin", "anm_object": "xcmn_index", "frame": 15})
        self.assertLess(sub["triangles"], whole["triangles"])
        self.assertGreater(sub["bbox"][1], whole["bbox"][1])

    def test_material_anm_frame_picks_an_atlas_cell(self):
        # adv_face frames step the face atlas by UV offset: different frames, different pixels, same placement
        a, ia = self._layer({"file": "data/ui/adv/cmn/adv_cmn.xfbin", "anm_object": "adv_face", "frame": 0, "at": [640, 360]})
        b, ib = self._layer({"file": "data/ui/adv/cmn/adv_cmn.xfbin", "anm_object": "adv_face", "frame": 1, "at": [640, 360]})
        self.assertEqual(ia["bbox"], ib["bbox"])
        self.assertNotEqual(a.crop(ia["bbox"]).tobytes(), b.crop(ib["bbox"]).tobytes())


@unittest.skipUnless((S2 / "data/ui/cmn/cmn.xfbin").is_file(), "extracted Storm 2 assets not present")
class Storm2RendererFixTests(unittest.TestCase):
    """Renderer behaviour pinned by the Retry Main Battle comparison against live captures."""

    def _assets(self):
        from storm_re.ui import compose
        return compose.Assets(lambda f: str(S2 / f))

    def _layer(self, L):
        from storm_re.ui import compose
        return compose.render_layer(L, self._assets(), (1280, 720), 0, "eng", "s2", lambda: [])

    def test_bones_sharing_a_display_name_keep_their_own_opacity(self):
        # xcmn_index: hed02 (sun ring, opacity 1) and hed07 (flash, 0) are both named "xcmn_indexhed02" in the anm
        sc = self._assets().scene("data/ui/cmn/cmn.xfbin")
        (_c, _m, _loc, op), = sc.anm_object("xcmn_index", 16)
        self.assertEqual(op["xcmn_indexhed02"], 1.0)
        self.assertEqual(op["xcmn_indexhed07"], 0.0)

    def test_anm_parent_links_carry_the_child(self):
        # the anm hangs the ring hed02 under the sun disc hed00: the ring lands on the disc, not at the origin
        sc = self._assets().scene("data/ui/cmn/cmn.xfbin")
        (_c, _m, loc, _op), = sc.anm_object("xcmn_index", 16)
        self.assertGreater(loc["xcmn_indexhed02"][0, 3], 50)  # disc x 72 + ring 0.7

    def test_anm_quaternions_turn_like_the_rest_eulers(self):
        # kibaku_fuda: rest euler z -90.26, anm key quaternion z +0.7087 w 0.7055 (3ds Max sign): same rotation
        from storm_re.ui import render3d
        from storm_re.ui.render3d import Scene
        A = self._assets()
        sc = Scene().add(A.chunks("data/ui/adv/adv_hkg.xfbin")).add(A.chunks("data/ui/adv/cmn/adv_cmn.xfbin"))
        e = next(e for e in sc.anms["hkg_bg_obj"]["entries"] if e["target"] and e["target"][0] == "kibaku_fuda")
        rest = next(co for k, co in sc.coords.items() if k[1] == "kibaku_fuda")
        np.testing.assert_allclose(render3d.entry_state(e, 0)["rot"], render3d.euler_matrix(*rest.rot), atol=1e-3)

    def test_sprite_part_colour_tints_the_texture(self):
        # xcmn_button_bar parts are argb 0xB4000000: black at 70 %, whatever the texture colour
        im, _ = self._layer({"file": "data/ui/cmn/cmn.xfbin", "sprite": "xcmn_button_bar", "at": [1280, 360]})
        px = np.asarray(im)[360, 1100]
        self.assertGreater(px[3], 0)
        self.assertLess(int(px[:3].max()), 8)

    def test_part_scale_stretches_one_part_about_its_pivot(self):
        L = {"file": "data/ui/cmn/cmn.xfbin", "sprite": "xcmn_button_bar", "at": [1280, 360]}
        _a, base = self._layer(L)
        _b, wide = self._layer(dict(L, part_scale={"1": [1.5, 1, -318, 0]}))
        quad = lambda info, i: [q for q in info["parts"] if q["part"] == i][0]["quad"]  # noqa: E731
        self.assertEqual(quad(wide, 0), quad(base, 0))  # the solid part stays put
        xs = lambda info: [p[0] for p in quad(info, 1)]  # noqa: E731
        self.assertEqual(max(xs(wide)), max(xs(base)))  # the gradient keeps its shared edge
        self.assertAlmostEqual(min(xs(base)) - min(xs(wide)), (586 - 318) * 0.5, delta=1)

    def test_bilinear_text_keeps_the_box_of_the_area_filtered_text(self):
        bf = self._assets().font("data/ui/font/xfgame_cmn.fnt.xfbin")
        a = bf.render("Battle Conditions", scale=0.7)
        b = bf.render_bilinear("Battle Conditions", scale=0.7)
        self.assertEqual(a.size, b.size)
        cy = lambda im: (np.asarray(im)[..., 3].sum(1) * np.arange(im.height)).sum() / np.asarray(im)[..., 3].sum()  # noqa: E731
        self.assertLess(abs(cy(a) - cy(b)), 1.0)  # same glyph placement; only the filter differs


if __name__ == "__main__":
    unittest.main()
