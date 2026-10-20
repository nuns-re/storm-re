"""Storm 2 battle pause (ccScenePauseDuel::Activated -> ccUiSelectWindowNS2 "pausemenu"), Free Battle 1P vs COM.
Code (NSUNS2): items = table 0x1408405b0 {label, help, result} x6 -> battlestartmenu_053/055/025/048/046/021
(FUN_140469dc0). ccUiSelectWindowNS2::CreateUiObject 0x14050FFBC: window xwindow_han01 + marker xcmn_choicebar00
(data/ui/cmn/cmn.xfbin), font xfgame_cmn. Initialize 0x140510C28: centre (screen_w/2, 350). CtrlDesign 0x14051073C:
W = max(250, widest item) + 180 (no title), H = n*fh + (n-1)*12 + 80, text top = cy + 40 - H/2,
marker y = top + (fh+12)*sel + 15, marker x = cx + 15, marker width = max(170, w_sel + 120).
Measured on a live capture 2026-10-20 (1280x720): font drawn at 0.9 (445 px advance -> 400, W = 580 exactly),
fh = 25, rows 37 px apart from y=257.5, window x 350..929 y 210..489, selected text dark red with a drop shadow.
Backdrop: the battle frame under a grey veil (x 0.46 + 108); the game also blurs the 3D scene (not the HUD), which
this recipe does not. Help text at native glyph scale, centred at y 574 on a dark band; key help (B Back, A Confirm, xcmn_button03 patterns
0/1) on a right-hand black bar y 622..665. Label ids for "Back"/"Confirm" are not traced (literal text)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from storm_re import config  # noqa: E402
from storm_re.ui import compose, text  # noqa: E402
R = config.assets_root() / "storm2/data/disc/dataRegion"
# usage: s2_pause.py [selected_row] [out.json] [background.png]
FONT, SCALE, FH, GAP = "data/ui/font/xfgame_cmn.fnt.xfbin", 0.9, 25, 12
GLYPH = 0.93  # drawn glyph scale (measured ink 406 px vs 395 at 0.9); layout keeps SCALE
CMN = "data/ui/cmn/cmn.xfbin"
rows = text.load(R.parents[3], "storm2")
ids = ["053", "055", "025", "048", "046", "021"]
helps = ["054", "056", "027", "019", "076", "061"]
labels = [text.search(rows, f"battlestartmenu_{i}", 1)[0]["text"] for i in ids]
sel = int(sys.argv[1]) if len(sys.argv) > 1 else 0
help_txt = text.search(rows, f"battlestartmenu_{helps[sel]}", 1)[0]["text"]
bf = compose.Assets(lambda f: str(R / f)).font(FONT)
widths = [bf.measure(t, SCALE)[0] for t in labels]
n = len(labels)
W, H = max(250, max(widths)) + 180, n * FH + (n - 1) * GAP + 80
cx, cy = 640, 350
top = cy + 40 - H / 2
layers = [{"name": "battle", "image": sys.argv[3]} if len(sys.argv) > 3 else {"name": "bg", "rect": [0, 0, 1280, 720], "color": "#5a6070"},
          {"name": "veil", "rect": [0, 0, 1280, 720], "color": "#c8c8c88a"},
          {"name": "window", "file": CMN, "sprite": "xwindow_han01", "at": [cx, cy], "size": [W + 12, H]},
          {"name": "choicebar", "file": CMN, "sprite": "xcmn_choicebar00", "at": [cx + 15, top + (FH + GAP) * sel + 15],
           "size": [max(170, widths[sel] + 120), None]}]
for i, t in enumerate(labels):
    layers.append({"name": f"item{i}", "text": t, "game_font": FONT, "scale": GLYPH, "at": [cx, top + (FH + GAP) * i + FH / 2 - 2],
                   "anchor": "mm", "color": "#6e1a0e" if i == sel else "#000000", "shadow": i == sel})
BTN = "data/ui/cmn/WIN64/xcmn_button00.xfbin"  # xcmn_button03 patterns: 0 = B, 1 = A
layers += [{"name": "help_band", "rect": [0, 553, 1280, 44], "color": "#00000080", "fade": [160, 160]},
           {"name": "help_text", "text": help_txt, "game_font": FONT, "at": [cx, 573],
            "anchor": "mm", "color": "#ffffff"},
           {"name": "keyhelp_bar", "rect": [880, 622, 400, 43], "color": "#000000a0", "fade": [60, 0]},
           {"name": "key_b", "file": BTN, "sprite": "xcmn_button03", "pattern": 0, "scale": 0.64, "at": [956.5, 644]},
           {"name": "key_b_label", "text": "Back", "game_font": FONT, "scale": 0.74, "at": [980, 641], "anchor": "lm", "color": "#ffffff"},
           {"name": "key_a", "file": BTN, "sprite": "xcmn_button03", "pattern": 1, "scale": 0.64, "at": [1070.5, 644]},
           {"name": "key_a_label", "text": "Confirm", "game_font": FONT, "scale": 0.74, "at": [1093, 641], "anchor": "lm", "color": "#ffffff"}]
spec = {"game": "s2", "title": "Storm 2 pause (Free Battle)", "layers": layers}
Path(sys.argv[2] if len(sys.argv) > 2 else "s2_pause.json").write_text(json.dumps(spec, indent=1))
print(W, H, top, labels, help_txt)
