"""Storm 1 battle pause (ccPauseMenuDuel::StepIndex -> ccStartMenuObj), 1P vs COM.
Code (NSUNS1): items DAT_1406c8f20.. (startmenu ids, branch for 1P vs COM), selection
marker = ccDispSprite #30 xcmn_choicebar00 (cmn/PLAT/cmn.xfbin), bar width max(208, w+92),
text RGB 0.1 normal / 0.6 red selected (DAT_1407cdd6c/70), help strip width 800.
Measured on a live capture 2026-10-19: glyph advance x 0.89, rows 44 px (28 + 16 gap) centred on
y=360, window = text + 60 px each side x rows + 34 px top/bottom, help strip at y~610."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from storm_re import config  # noqa: E402
from storm_re.ui import compose, text  # noqa: E402
R = config.assets_root() / "storm1/data/disc/dataRegion"
# usage: s1_pause.py [selected_row] [out.json] [background.png]
FONT, TRACK = "data/interface/font/xfgame_cmn.fnt.xfbin", 0.89
rows = text.load(R.parents[3], "storm1")
ids = ["start_top_16", "start_top_18", "start_top_10", "start_top_22", "start_top_23"]
helps = ["top_help_11", "top_help_13", "top_help_25", "top_help_16", "top_help_17"]
labels = [text.search(rows, i, 1)[0]["text"] for i in ids]
sel = int(sys.argv[1]) if len(sys.argv) > 1 else 0
help_txt = text.search(rows, helps[sel], 1)[0]["text"]
A = compose.Assets(lambda f: str(R / f))
bf = A.font(FONT)
widths = [bf.measure(t, tracking=TRACK)[0] for t in labels]
W, H = max(widths) + 2 * 60, 28 * len(labels) + 16 * (len(labels) - 1)
cx, cy = 640, 360
layers = [{"name": "battle", "image": sys.argv[3]} if len(sys.argv) > 3 else {"name": "bg", "rect": [0, 0, 1280, 720], "color": "#3a6a50"},
          {"name": "tint", "rect": [0, 0, 1280, 720], "color": "#1e5a7850"},
          {"name": "window", "file": "data/interface/window/window.xfbin", "sprite": "xwindow_han01",
           "at": [cx, cy], "size": [W, H + 68]}]
y = cy - H / 2
for i, (t, w) in enumerate(zip(labels, widths)):
    yc = y + 14
    if i == sel:
        layers.append({"name": "choicebar", "file": "data/interface/cmn/WIN64/cmn.xfbin",
                       "sprite": "xcmn_choicebar00", "at": [cx, yc + 4], "size": [max(208, w + 92), None]})
    layers.append({"name": f"item{i}", "text": t, "game_font": FONT, "tracking": TRACK, "at": [cx, yc],
                   "anchor": "mm", "color": "#a02828" if i == sel else "#181818"})
    y += 44
layers += [{"name": "help_strip", "file": "data/interface/cmn/WIN64/cmn.xfbin", "sprite": "xcmn_hwindow00",
            "at": [cx, 610], "size": [800, None]},
           {"name": "help_text", "text": help_txt, "game_font": FONT, "tracking": TRACK, "at": [cx - 400 + 12, 610],
            "anchor": "lm", "color": "#ffffff", "clip": [cx - 400, 590, 800, 40]}]
spec = {"game": "s1", "title": "Storm 1 pause (1P vs COM)", "layers": layers}
Path(sys.argv[2] if len(sys.argv) > 2 else "s1_pause.json").write_text(json.dumps(spec, indent=1))
print(W, H, labels, help_txt)
