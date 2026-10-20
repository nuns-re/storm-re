"""storm-re ui: format decoders (unit) and recreation checks against extracted data (live).

Live tests skip when ~/storm-cpk-extracted is absent. The Storm 1 pause numbers come from a
live capture (NSUNS1 1P vs COM, 2026-10-19): window x 277..1000, y 223..496 at 1280x720,
rows 44 px apart; the recreation must stay within a few pixels of them.
"""

import json
import struct
import unittest
from pathlib import Path

from storm_re.ui import font, scene, sprite, text
from storm_re.ui.xfbin import Chunk, read as read_xfbin

ROOT = Path("~/storm-cpk-extracted").expanduser()
S1 = ROOT / "storm1/data/disc/dataRegion"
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


if __name__ == "__main__":
    unittest.main()
