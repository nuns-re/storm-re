"""Storm 1: `s1` must be the exe players run, never the modded Ghidra import."""

import tempfile
import unittest
from pathlib import Path

from storm_re import config
from storm_re.db import DB

STEAM_SHA = "a68ea53d"
IMAGE_END = 0xC67000


class Storm1Target(unittest.TestCase):
    def test_s1_is_the_steam_exe(self):
        self.assertIn(STEAM_SHA, config.BUILDS["s1"]["program"])

    def test_old_clean_names_still_reach_the_steam_exe(self):
        for name in ("s1-clean", "s1-steam", "storm1", "storm1-clean"):
            self.assertEqual(config.canonical_build(name), "s1")

    def test_modded_stays_reachable_for_patch_diff(self):
        self.assertEqual(config.canonical_build("s1-mod"), "s1-modded")
        self.assertEqual(config.BUILDS["s1-modded"]["program"], "/NSUNS1.exe-a9fe00")

    def test_mod_section_addresses_are_not_in_the_steam_image(self):
        self.assertFalse(config.in_image("s1", IMAGE_END))
        self.assertTrue(config.in_image("s1", IMAGE_END - 1))
        self.assertTrue(config.in_image("s1-modded", 0xC77490))


class InheritedNames(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = DB(Path(self.tmp.name) / "t.db")
        self.db.init_schema()

    def tearDown(self):
        self.db.conn.close()
        self.tmp.cleanup()

    def test_names_keep_confidence_and_stop_at_the_image_end(self):
        rows = [
            (0x326198, "ccPlayer::RequestSoundId", "RequestSoundId", "ccPlayer",
             "high", 3, "nucc", 2, 100, ""),
            (0xC77490, "ccPlayer::RequestSoundId", "RequestSoundId", "ccPlayer",
             "medium", 2, "nucc", 2, 238, ""),
        ]
        self.db.add_symbols(rows, "s1-modded")
        self.assertEqual(self.db.copy_symbols("s1-modded", "s1", image_end=IMAGE_END), 1)
        got = self.db.conn.execute(
            "SELECT rva, confidence, source FROM symbol WHERE build_alias='s1'"
        ).fetchall()
        self.assertEqual([tuple(r) for r in got], [(0x326198, "high", "nucc")])


if __name__ == "__main__":
    unittest.main()
