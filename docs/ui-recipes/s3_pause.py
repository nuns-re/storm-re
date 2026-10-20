"""Storm 3 HD battle pause (ccUiAppSelectWindow, items from ccUiPauseMenuFreeBattle), Free Battle 1P vs COM.
Code (NSUNS3): ccUiWindow::Initialize 0x14073DC20 looks up "<prefix>_inout" and the "<prefix>" clump in the given
xfbin (data/ui/duel/duel_cmn00.xfbin, prefix duel_window00) and falls back to xcmn_window00 in data/ui/cmn/xcmn00.xfbin:
duel_cmn00 only carries the duel_window00 anms, so the frame is the 9-part xcmn_window00 clump, sized by
ccUiWindow::SetSize 0x14073E740 (corners fixed, edges/centre scaled). ccUiAppSelectWindow lays out in a 1280x720
virtual screen. Rows: ccUiSelectList (font data/ui/LANG_FONT/xfgame_cmn.fnt.xfbin, row gap +0x80 = 12.0,
DrawList 0x140760320: text colour 0x140B6CCB0 for normal rows, 0xff0000ff for the selected row, marker
xcmn_choicebar00 from xcmn00.xfbin behind the selected row).
Measured on a live capture 2026-10-20 (NSUNS3.exe, 1280x720): glyphs at native scale, rows 40 px apart (28 + 12),
window x 354..925 y 194..525 = widest label advance + 161 by list height + 120, centred on (640, 360);
normal text black, selected (244, 0, 0); marker visible width = label advance + 108, centred at x 636;
backdrop = battle frame x 0.36; help text centred at y 591, letter-spaced (advance x 1.07) on a black band (alpha 0.58, y 570..612);
key help (A Confirm, B Back) on a right-hand black bar (alpha 0.73, y 629..671)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from storm_re import config  # noqa: E402
from storm_re.ui import compose, text  # noqa: E402
R = config.assets_root() / "storm3hd/data/disc/dataRegion"
# usage: s3_pause.py [selected_row] [out.json] [background.png]
FONT, FH, GAP = "data/ui/font/xfgame_cmn.fnt.xfbin", 28, 12
CMN, BTN = "data/ui/cmn/xcmn00.xfbin", "data/ui/cmn/WIN64/xcmn_button00.xfbin"
rows = text.load(R.parents[3], "storm3hd")
ids = ["battlestartmenu_011", "battlestartmenu_013", "battlestartmenu_002", "battlestartmenu_007",
       "battlestartmenu_006", "MSG_ReturnToModeSel"]
helps = ["battlestartmenu_012", "battlestartmenu_014", "battlestartmenu_003", "battlestartmenu_001",
         "battlestartmenu_036", "battlestartmenu_038"]
labels = [text.search(rows, i, 1)[0]["text"] for i in ids]
sel = int(sys.argv[1]) if len(sys.argv) > 1 else 0
hit = text.search(rows, helps[sel], 1)
help_txt = hit[0]["text"] if hit else ""
bf = compose.Assets(lambda f: str(R / f)).font(FONT)
widths = [bf.measure(t)[0] for t in labels]
n = len(labels)
LH = n * FH + (n - 1) * GAP
W, H = max(widths) + 161, LH + 120
cx, cy = 640, 360
top = cy - LH / 2
layers = [{"name": "battle", "image": sys.argv[3]} if len(sys.argv) > 3 else {"name": "bg", "rect": [0, 0, 1280, 720], "color": "#304050"},
          {"name": "dim", "rect": [0, 0, 1280, 720], "color": "#000000a3"},
          {"name": "window", "file": CMN, "clump": "xcmn_window00", "at": [cx, cy], "size": [W, H]},
          {"name": "choicebar", "file": CMN, "clump": "xcmn_choicebar00", "at": [cx - 4, top + (FH + GAP) * sel + FH / 2 + 3],
           "size": [widths[sel] + 124, None]}]
for i, t in enumerate(labels):
    layers.append({"name": f"item{i}", "text": t, "game_font": FONT, "at": [cx, top + (FH + GAP) * i + FH / 2 + 1],
                   "anchor": "mm", "color": "#f40000" if i == sel else "#000000"})
layers += [{"name": "help_band", "rect": [0, 570, 1280, 42], "color": "#00000094"},
           {"name": "help_text", "text": help_txt, "game_font": FONT, "tracking": 1.07, "at": [cx, 590], "anchor": "mm", "color": "#ffffff"},
           {"name": "keyhelp_bar", "rect": [880, 629, 400, 42], "color": "#000000ba", "fade": [60, 0]},
           {"name": "key_a", "file": BTN, "texture": "xcmn_button00_xb", "crop": [77, 77, 70, 70], "scale": 0.42, "at": [944, 650]},
           {"name": "key_a_label", "text": "Confirm", "game_font": FONT, "scale": 0.85, "at": [958, 650], "anchor": "lm", "color": "#ffffff"},
           {"name": "key_b", "file": BTN, "texture": "xcmn_button00_xb", "crop": [0, 77, 70, 70], "scale": 0.42, "at": [1108, 651]},
           {"name": "key_b_label", "text": "Back", "game_font": FONT, "scale": 0.85, "at": [1119, 650], "anchor": "lm", "color": "#ffffff"}]
spec = {"game": "s3", "title": "Storm 3 HD pause (Free Battle)", "layers": layers}
Path(sys.argv[2] if len(sys.argv) > 2 else "s3_pause.json").write_text(json.dumps(spec, indent=1))
print(W, H, top, labels, help_txt)
