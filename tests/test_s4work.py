"""Storm 4 work products: Switch decomp names, PC<->Switch pairs, role labels.

Why these tests exist:
- Excluded material (configured unit prefixes, a source tag, name patterns)
  must never enter the DB, even through a pair or a label.
- A Switch name may cross to the PC build only through a byte-verified pair
  (BYTES_EXACT / RELOC_ONLY); a DIFF pair is a hint, not a name.
- `storm-re init` rebuilds symbols from scratch, so all of this must come back
  from the source files, and a matched-decomp name must outrank a BSim guess.
"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from support import make_db

from storm_re import config, s4work
from storm_re.db import DB
from storm_re.mapper import map_name
from storm_re.resolve import resolve


def _git(repo, *args, cwd=None):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    subprocess.run(["git", *args], cwd=cwd or repo, check=True, env=env,
                   capture_output=True)


class Fixture(unittest.TestCase):
    def setUp(self):
        self._env = {k: os.environ.get(k) for k in
                     ("STORM_RE_EXCLUDE_UNITS", "STORM_RE_EXCLUDE_NAMES", "STORM_RE_EXCLUDE_TAG")}
        os.environ["STORM_RE_EXCLUDE_UNITS"] = "src/vendor/"
        os.environ["STORM_RE_EXCLUDE_NAMES"] = "Vendor"
        os.environ["STORM_RE_EXCLUDE_TAG"] = "Provenance: third-party-derived"
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        work = root / "work"
        (work / "src/core").mkdir(parents=True)
        (work / "src/vendor").mkdir(parents=True)
        (work / "src/core/Engine.cpp").write_text("// ok\n")
        (work / "src/core/Tainted.cpp").write_text("// Provenance: third-party-derived\n")
        (work / "src/vendor/Render.cpp").write_text("// sf\n")
        _git(work, "init", "-q", "-b", "main")
        _git(work, "add", ".")
        _git(work, "commit", "-q", "-m", "c1")
        self.repo = root / "repo.git"
        _git(root, "clone", "-q", "--bare", str(work), str(self.repo), cwd=root)

        sw = root / "swmerge"
        sw.mkdir()
        (sw / "counted.tsv").write_text(
            "src/core/Engine.cpp\t_ZN6Engine4InitEv=0x101000\n"
            "src/core/Engine.cpp\t_ZN6Engine4TickEf=0x102000\n"
            "src/core/Engine.cpp\t_ZN6Engine6BrokenEv=0x103000\n"
            "src/core/Tainted.cpp\t_ZN7Tainted3RunEv=0x200000\n"
            "src/vendor/Render.cpp\t_ZN6Render4DrawEv=0x300000\n"
            "src/core/Gone.cpp\t_ZN4Gone3RunEv=0x400000\n"
            "src/core/Engine.cpp\t_ZN6Vendor6Render4InitEv=0x500000\n"
        )
        (sw / "merged.tsv").write_text(
            "w-Engine-r1\tf4d4a74b4\tsrc/core/Engine.cpp\t"
            "_ZN6Engine4InitEv\t0x101000\t285cf2a4f\n"
        )
        (sw / "baseline-broken.tsv").write_text(
            "src/core/Engine.cpp\t_ZN6Engine6BrokenEv=0x103000\n"
        )
        self.sw = sw

        self.worklist = root / "worklist.tsv"
        hdr = "key\tlib\tname\tsw_addr\tpc_rva\tpair_via\tpair_conf\ts1_unit\tpc_state\tpc_bytes_class\n"
        self.worklist.write_text(hdr + "".join([
            "sw:0x101000\tcore\tEngine::Init\t0x101000\t0x2000\tname-unique\tname\tsrc/core/Engine.cpp\tmap-after-sw\tDIFF\n",
            "sw:0x102000\tcore\tEngine::Tick\t0x102000\t0x3000\tbytes\tstrong\tsrc/core/Engine.cpp\tmap-after-sw\tBYTES_EXACT\n",
            "sw:0x600000\tcore\tThing::Run\t0x600000\t0x4000\tname\tstrong\t\tmap-after-sw\tRELOC_ONLY\n",
            "sw:0x700000\tvendor\tVendor::Render::Draw\t0x700000\t0x5000\tname\tstrong\t\tproven\tBYTES_EXACT\n",
            "pc:0x6000\tcore\tPcOnly::Run\t\t0x6000\t\t\t\ttodo\t\n",
        ]))
        self.judged = root / "judged.tsv"
        self.judged.write_text(
            "# comment line\nkey\tv6_class\nsw:0x600000\tDIFF\n"
        )

        self.db = make_db(self.tmp.name)
        self.db.upsert_build("s4sw", "/s4_switch.elf", sha256="d" * 64,
                             base=0x7100000000, arch="file", source="file", present=1)

    def tearDown(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.db.conn.close()
        self.tmp.cleanup()

    def ingest(self):
        state = s4work.repo_state(self.repo)
        rows, skipped = s4work.load_matched(self.sw, state)
        s4work.ingest_matched(self.db, rows, state["head"])
        pairs = s4work.load_pairs(self.worklist, self.judged)
        return rows, skipped, s4work.ingest_pairs(self.db, pairs)


class SwitchNames(Fixture):
    def test_only_clean_matched_units_become_names(self):
        rows, skipped, _ = self.ingest()
        self.assertEqual(
            sorted(r["name"] for r in rows),
            ["Engine::Init", "Engine::Tick"],
        )
        self.assertEqual(skipped, {"excluded": 3, "baseline_broken": 1, "not_in_main": 1})

    def test_every_name_carries_provenance_and_commit(self):
        self.ingest()
        res = resolve(self.db, "Engine::Init", "s4sw")
        self.assertEqual(res.source, "s4decomp")
        unit = res.matched_unit
        self.assertEqual(unit["unit"], "src/core/Engine.cpp")
        self.assertEqual(unit["provenance"], "merge MATCH w-Engine-r1@f4d4a74b4")
        self.assertTrue(unit["commit"])
        seed = resolve(self.db, "0x102000", "s4sw").matched_unit
        self.assertEqual(seed["provenance"], "seed-matched")

    def test_decomp_name_outranks_bsim_name(self):
        names = Path(self.tmp.name) / "names.csv"
        names.write_text("rva,name,confidence,method\n0x101000,Engine::Init,high,nx4-bsim\n")
        s4work.ingest_bsim_names(self.db, names)
        self.ingest()
        self.assertEqual(resolve(self.db, "0x101000", "s4sw").source, "s4decomp")

    def test_no_source_body_is_stored(self):
        self.ingest()
        cols = [r[1] for r in self.db.conn.execute("PRAGMA table_info(matched_unit)")]
        self.assertNotIn("source", cols)
        self.assertNotIn("body", cols)

    def test_strip_params_keeps_templates_and_call_operator(self):
        self.assertEqual(s4work.strip_params("a::B<int (*)(int)>::f(int) const"), "a::B<int (*)(int)>::f")
        self.assertEqual(s4work.strip_params("Fn::operator()(int)"), "Fn::operator()")


class Pairs(Fixture):
    def test_switch_names_cross_only_on_verified_pairs(self):
        _, _, counts = self.ingest()
        # 0x600000 is RELOC_ONLY in the worklist but judged DIFF under v6: not verified.
        self.assertEqual(counts["verified"], 1)
        pair_names = [r["name"] for r in self.db.conn.execute(
            "SELECT name FROM symbol WHERE build_alias='s4' AND source='s4sw-pair'")]
        self.assertEqual(pair_names, ["Engine::Tick"])

    def test_excluded_pairs_never_enter(self):
        self.ingest()
        n = self.db.conn.execute(
            "SELECT COUNT(*) FROM pair_map WHERE name LIKE '%Vendor%'").fetchone()[0]
        self.assertEqual(n, 0)

    def test_map_uses_pairs_both_ways_and_reports_method(self):
        self.ingest()
        fwd = map_name(self.db, "0x3000", "s4", "s4sw")
        self.assertEqual((fwd.to_rva, fwd.method, fwd.score), (0x102000, "pair-verified", 1.0))
        back = map_name(self.db, "Engine::Tick", "s4sw", "s4")
        self.assertEqual((back.to_rva, back.method), (0x3000, "pair-verified"))
        diff = map_name(self.db, "0x2000", "s4", "s4sw")
        self.assertEqual((diff.to_rva, diff.method), (0x101000, "pair-name"))

    def test_pc_function_links_to_switch_unit(self):
        self.ingest()
        unit = resolve(self.db, "0x3000", "s4").matched_unit
        self.assertEqual(unit["unit"], "src/core/Engine.cpp")
        self.assertEqual(unit["via"]["pair_verdict"], "BYTES_EXACT")

    def test_existing_pc_name_keeps_its_source(self):
        from support import add_symbol
        add_symbol(self.db, "s4", 0x3000, "Engine::Tick", source="manual")
        _, _, counts = self.ingest()
        self.assertEqual(counts["pc_names_new"], 0)
        self.assertEqual(resolve(self.db, "0x3000", "s4").source, "manual")


class Annotations(Fixture):
    def test_role_labels_need_evidence_and_land_as_symbols(self):
        f = Path(self.tmp.name) / "annot.tsv"
        f.write_text("# comment\nbuild\tmodule\taddr\tkind\tlabel\tevidence\tsource\n"
                     "s4\t\t0x140001000\tfunc\trole_texture_destroy\tcalled from the dtor\tnotes\n"
                     "s4\tCRT.dll\t0x2000\tthread-start\trole_render_thread_start\tthread entry\tnotes\n")
        rows = s4work.load_annotations(f)
        self.assertEqual(len(rows), 2)
        s4work.ingest_annotations(self.db, rows)
        res = resolve(self.db, "0x140001000", "s4")
        self.assertEqual((res.name, res.source), ("role_texture_destroy", "annot"))
        self.assertEqual(res.annotations[0]["evidence"], "called from the dtor")
        n = self.db.conn.execute("SELECT COUNT(*) FROM symbol WHERE name='role_render_thread_start'").fetchone()[0]
        self.assertEqual(n, 0)  # module rows stay in the annotation table

    def test_excluded_label_is_refused(self):
        bad = Path(self.tmp.name) / "bad.tsv"
        bad.write_text("build\tmodule\taddr\tkind\tlabel\tevidence\tsource\n"
                       "s4\t\t0x140001000\tfunc\tVendor::Render::Draw\tx\ty\n")
        with self.assertRaises(ValueError):
            s4work.load_annotations(bad)


class NewTools(Fixture):
    """storm_twins / storm_pair / storm_unit: the judge once graded a PC row
    against an unnamed byte-identical twin, so twins must list every function
    with the same bytes, with names and units, and keep shape-only matches apart."""

    def _arm(self, *words):
        import struct
        return struct.pack(f"<{len(words)}I", *words)

    def test_twins_exact_and_masked_are_kept_apart(self):
        self.ingest()
        ret = 0xD65F03C0
        leaf = self._arm(0x1E212800, ret)                     # fmul-ish leaf + ret
        call_a = self._arm(0x94000010, ret)                   # bl +0x40 ; ret
        call_b = self._arm(0x94000123, ret)                   # bl elsewhere ; ret
        data = leaf + leaf + call_a + call_b
        funcs = [(0x101000, 8), (0x102000, 8), (0x900000, 8), (0x900100, 8)]
        offs = {0x101000: 0, 0x102000: 8, 0x900000: 16, 0x900100: 24}
        s4work.ingest_func_hashes(self.db, {"s4sw": (data, funcs, offs.get)})
        got = s4work.twins(self.db, "s4sw", 0x101000)
        self.assertEqual([t["rva"] for t in got["twins"]], ["0x102000"])
        self.assertEqual(got["twins"][0]["name"], "Engine::Tick")
        self.assertEqual(got["twins"][0]["matched_unit"]["unit"], "src/core/Engine.cpp")
        self.assertEqual(got["masked_count"], 0)
        call = s4work.twins(self.db, "s4sw", 0x900000)
        self.assertEqual((call["count"], call["masked_count"]), (0, 1))

    def test_mask_ignores_targets_not_registers(self):
        a = self._arm(0x90000001, 0x91002021)   # adrp x1, p ; add x1, x1, #8
        b = self._arm(0x90001001, 0x91004021)   # adrp x1, q ; add x1, x1, #16
        c = self._arm(0x90000002, 0x91002042)   # same, but x2
        self.assertEqual(s4work.arm64_mask(a), s4work.arm64_mask(b))
        self.assertNotEqual(s4work.arm64_mask(a), s4work.arm64_mask(c))

    def test_pair_reports_both_names_method_and_verdict(self):
        self.ingest()
        rows = s4work.pairs_of(self.db, "s4sw", 0x102000)
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual((r["s4"], r["s4sw"], r["method"], r["verdict"]),
                         ("0x3000", "0x102000", "pair-verified", "BYTES_EXACT"))
        self.assertEqual(r["s4sw_name"], "Engine::Tick")
        self.assertEqual(s4work.pairs_of(self.db, "s4", 0x3000)[0]["s4sw"], "0x102000")

    def test_unit_gives_path_commit_and_judge_class(self):
        self.ingest()
        info = s4work.unit_info(self.db, "s4sw", 0x101000)
        self.assertEqual(info["unit"], "src/core/Engine.cpp")
        self.assertEqual(info["judge_class"], "DIFF")
        self.assertIsNone(s4work.unit_info(self.db, "s4sw", 0x700000))

    def test_mcp_tools_route_to_cli_verbs(self):
        from storm_re.mcp_server import TOOL_NAMES, build_argv
        for tool, verb in (("storm_twins", "twins"), ("storm_pair", "pair"), ("storm_unit", "unit")):
            self.assertIn(tool, TOOL_NAMES)
            argv = build_argv(tool, {"target": "0x101000", "build": "s4sw"}, None, None)
            self.assertIn(verb, argv)
            self.assertIn("s4sw", argv)


class Config(unittest.TestCase):
    def test_s4sw_alias(self):
        self.assertEqual(config.canonical_build("s4-switch"), "s4sw")
        self.assertIn("file", config.BUILDS["s4sw"])
        self.assertNotIn("/home/", config.BUILDS["s4sw"]["file"])
        self.assertGreater(config.SOURCE_RANK["s4decomp"], config.SOURCE_RANK["bsim"])


if __name__ == "__main__":
    unittest.main()
