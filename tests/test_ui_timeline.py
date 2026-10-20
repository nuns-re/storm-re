"""Storm 3 HD Ninja World Timeline recipe (docs/ui-recipes/s3_timeline.py) against live captures.

Expected values come from in-process screenshots of NSUNS3.exe (HD) taken 2026-10-20 with a copy
of a 100 % save (fedora ~/storm-ui/storm3hd/timeline/live/): chapter 0 opened with "Survival
Drill" selected, chapter 2 with the Legend boss branch selected, chapter 3 with "Hero" selected.
Skips when the extracted Storm 3 HD data is absent.
"""

import importlib.util
import unittest
from pathlib import Path

from storm_re import config

RECIPE = Path(__file__).resolve().parents[1] / "docs/ui-recipes/s3_timeline.py"
PARAM = config.assets_root() / "storm3hd/data/sim/data/data/rpg/param/chronologyParam.xfbin"


def recipe():
    spec = importlib.util.spec_from_file_location("s3_timeline", RECIPE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@unittest.skipUnless(PARAM.is_file(), "extracted Storm 3 HD data not present")
class TimelineDataTests(unittest.TestCase):
    def setUp(self):
        self.t = recipe()

    def test_chronology_table_decodes_every_event_with_its_real_id(self):
        ev = self.t.load_events()
        ids = [int(e["id"].rsplit("_", 1)[1]) for e in ev]
        self.assertEqual(len(ev), 132)                       # the counter in the game reads n/132
        self.assertEqual(len(set(ids)), 132)
        self.assertNotIn(25, ids)                            # the table skips ids: select by id, not index
        self.assertEqual(sorted({e["chapter"] for e in ev}), list(range(15)))
        first = ev[0]
        self.assertEqual((first["chapter"], first["slot"], first["variant"], first["kind"], first["chara"]),
                         (0, 0, 1, 1, "1nrt"))               # Survival Drill: U2 line, free battle, Naruto

    def test_boss_branch_pairs_legend_and_hero(self):
        ev = {int(e["id"].rsplit("_", 1)[1]): e for e in self.t.load_events()}
        self.assertEqual((ev[26]["variant"], ev[26]["kind"]), (6, 2))   # goketu line, Legend badge
        self.assertEqual((ev[27]["variant"], ev[27]["kind"]), (7, 3))   # eiyu line, Hero badge
        self.assertEqual((ev[26]["chapter"], ev[26]["slot"]), (ev[27]["chapter"], ev[27]["slot"]))  # one dot


@unittest.skipUnless(PARAM.is_file(), "extracted Storm 3 HD data not present")
class TimelineLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        t = recipe()
        cls.open = {L["name"]: L for L in t.build(0, 0, None)["layers"]}
        cls.boss = {L["name"]: L for L in t.build(6427.2, 26, None)["layers"]}
        cls.story = {L["name"]: L for L in t.build(8225.8, 30, None)["layers"]}

    def near(self, got, want, tol):
        self.assertTrue(all(abs(g - w) <= tol for g, w in zip(got, want)), (got, want))

    def test_titles_sit_top_left_in_their_box_and_wrap_like_the_game(self):
        self.assertEqual(self.open["ev000_title0"]["text"], "Survival Drill")
        self.near(self.open["ev000_title0"]["at"], (221, 270), 4)          # live: x 221, centre y 270
        self.assertEqual([self.open[f"ev001_title{k}"]["text"] for k in (0, 1)],
                         ["Struggle in the", "Land of Waves"])                # live wraps here

    def test_only_the_selected_event_has_a_coloured_line(self):
        self.assertIn("ev000_colour", self.open)
        self.assertNotIn("ev001_colour", self.open)
        self.assertEqual(self.boss["ev026_colour"]["clump"], "nnp_base00_line_red_goketu")
        self.assertIn("ev026_boss", self.boss)                              # "Boss" bubble at the branch dot

    def test_story_event_shows_its_scene_image_in_a_frame(self):
        self.assertEqual(self.story["ev030_gazo"]["texture"], "nnp_event_04")
        self.near(self.story["ev030_gazo"]["at"], (374, 222), 4)           # live frame centre
        self.assertNotIn("ev030_check", self.story)                         # story events have no checkbox

    def test_unselected_events_are_darkened(self):
        # live: the selected plate is the plain brush plate (plus its pulsing glow), the others its _dark variant
        self.assertEqual(self.open["ev000_fude"]["layout"], "nnp_base00_fudegreen_eff_loop")  # plate + additive glow
        self.assertEqual(self.open["ev001_fude"]["clump"], "nnp_base00_fudegreen_dark")
        self.assertEqual(self.story["ev031_gazo"]["layer_tint"], 0.5)       # unselected scene image: dimmed
        self.assertNotIn("layer_tint", self.story["ev030_gazo"])            # the selected one is not

    def test_vs_mark_ignores_the_dummy_scale(self):
        self.assertEqual(self.open["ev000_vs"]["scale"], 1.0)              # dummy says 0.8; live is unscaled

    def test_right_arrow_is_mirrored_through_its_dummy(self):
        # dummy_kotei00_cursor_r is rotated 180 deg about Y (a mirror); a 180 deg turn would flip the spiral
        att = self.story["hud_cursor_r"]["attach"]
        self.assertEqual(att["dummy"], "dummy_kotei00_cursor_r")
        self.assertNotIn("rot", self.story["hud_cursor_r"])

    def test_long_section_names_shrink_to_the_bar(self):
        self.assertLess(self.story["hud_section"]["scale"], self.open["hud_section"]["scale"])

    def test_hud_texts(self):
        self.assertEqual(self.open["hud_section"]["text"], "Boyhood Section")
        self.assertEqual(self.story["hud_section"]["text"], "Chapter 1: The Five Kage Summit")
        self.assertEqual(self.open["hud_count"]["text"], "Scenes experienced 132/132")
        self.assertNotIn("hud_cursor_l", self.open)                         # no left arrow at the board start
        self.assertIn("hud_cursor_l", self.story)


@unittest.skipUnless(PARAM.is_file(), "extracted Storm 3 HD data not present")
class TimelineWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        t = recipe()
        cls.w = {L["name"]: L for L in t.build_window(10, t.build(2650.2, 10, None))["layers"]}

    def test_frame_is_posed_by_its_anm_not_its_own_coord(self):
        # the clump's coord sits 9 px right of where nnp_window00_sotowaku00 puts it (live)
        self.assertEqual(self.w["win_frame"]["anm"], "nnp_window00_sotowaku00")

    def test_free_battle_window_has_summary_and_battle_tabs(self):
        self.assertEqual(self.w["win_tab1"]["clump"], "nnp_window00_tab1_arasuji")
        self.assertEqual(self.w["win_tab2"]["clump"], "nnp_window00_tab_battle1")
        self.assertIn("win_lb", self.w)
        self.assertIn("win_rb", self.w)

    def test_window_replaces_the_board_key_help(self):
        self.assertEqual(self.w["key_a_label"]["text"], "Start Battle")
        names = list(self.w)
        self.assertEqual(names.count("key_a_label"), 1)


if __name__ == "__main__":
    unittest.main()
