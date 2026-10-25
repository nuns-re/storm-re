"""Storm 3 HD training / practice settings menu (ccUiPractice over duel_setting00.xfbin).

Code (NSUNS3.exe-a7124b):
 ccScenePracticeMatchSelect::Activated 0x14042968C pushes scene 0x15d from ccStateBtlModeSel.
 ccUiPractice::Initialize 0x140252D5C builds two tabs of setting rows from the binary chunk
 duel_practice00 inside data/ui/duel/duel_setting00.xfbin. Tab 0 (Common) base = this+0x3f0,
 9 items (indices 0..8); tab 1 (COM) base = this+0xaf8, 20 items (indices 9..28). Each row is a
 200-byte record with 7 sub-parts at stride 0x18: B_PLATE, B_ARROW_L, B_ARROW_R, B_SETTING_ITEM,
 B_ADJUST_ITEM, B_ACT, B_DOWN. CtrlKeyPadVertical 0x140252498 scrolls an 8-item viewport via
 FUN_140779ac0; SetActiveParam 0x140252F60 highlights the selected row (colour 0xff0000ff vs
 0xffffffff) and positions the choice frame. Description text comes from the scroll-font string
 table at VA 0x140aacec0 indexed by record+0xbc.

Assets: duel_setting00.xfbin carries 24 clumps, 25 animations and 5 textures. The window frame
is duel_practice_window00 [93,101,1187,619]; tabs are duel_practice_tab_common00 and
duel_practice_tab_com00 (both [120,147,1160,579]); item rows use duel_setting_plate02; the
description area is duel_setting_plate03; arrows are duel_setting_arrow00; the highlight frame
is duel_setting_choice_frame00. Animations: duel_base_practice00 (base pose),
duel_practice_tab_switch00 (tab change), duel_setting_plate02 / _plate03 / _arrow00_loop /
_choice_frame00_loop for per-row state.

Usage: s3_training.py [tab] [selected_row] [out.json]
 tab: 0 = Common (default), 1 = COM
 selected_row: 0-based index within the tab (default 0)
"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from storm_re import config  # noqa: E402
from storm_re.ui import compose, text  # noqa: E402

R = config.assets_root() / "storm3hd/data/disc/dataRegion"
DUEL = "data/ui/duel/duel_setting00.xfbin"
FONT = "data/ui/font/xfgame_cmn.fnt.xfbin"

# String table at VA 0x140aacec0 (verified via Ghidra read_bytes on NSUNS3.exe-a7124b).
# Indices 0..8 = Common tab, 9..28 = COM tab, 29..31 = reset/confirm prompts.
STRING_TABLE = [
    # Common (tab 0)
    "Life Gauge",            # 0 practice_scrFontCmnLife
    "Support Life",          # 1 practice_scrFontCmnSupLife
    "Chakra",                # 2 practice_scrFontCmnChakra
    "Support Gauge",         # 3 practice_scrFontCmnSupGauge
    "Team",                  # 4 practice_scrFontCmnTeam
    "Dodge",                 # 5 practice_scrFontCmnDodge
    "Awake",                 # 6 practice_scrFontCmnAwake
    "Item",                  # 7 practice_scrFontCmnItem
    "Reset Common Settings", # 8 practice_scrFontCmnReset
    # COM (tab 1)
    "Enemy Action",          # 9 practice_scrFontComEnemyAction
    "Throw",                 # 10 practice_scrFontComThrow
    "Projectile",            # 11 practice_scrFontComProj
    "Chakra Projectile",     # 12 practice_scrFontComChakraProj
    "Skill",                 # 13 practice_scrFontComSkill
    "Special Skill",         # 14 practice_scrFontComSpSkill
    "Team Special Skill",    # 15 practice_scrFontComTeamSpSkill
    "",                      # 16 MSG_practice_001 (message ref, resolved at runtime)
    "",                      # 17 MSG_practice_000
    "Guard",                 # 18 practice_scrFontComGaurd (typo in game)
    "Ninja Move",            # 19 practice_scrFontComNinjaMove
    "Ninja Dash",            # 20 practice_scrFontComNinjaDash
    "Chakra Dash",           # 21 practice_scrFontComChakraDash
    "Dodge",                 # 22 practice_scrFontComDodge
    "Recover",               # 23 practice_scrFontComRecover
    "Support Skill",         # 24 practice_scrFontComSupSkill
    "Support Attack",        # 25 practice_scrFontComSupAttack
    "Support Rescue",        # 26 practice_scrFontComSupRescue
    "Support Drive",         # 27 practice_scrFontComSupDrive
    "Reset COM Settings",    # 28 practice_scrFontComReset
]

# Bounding boxes from storm_ui_render contact sheet (1280x720 virtual screen).
WINDOW_BB = (93, 101, 1187, 619)    # duel_practice_window00
TAB_BB = (120, 147, 1160, 579)      # both tab clumps share this extent
PLATE02_BB = (148, 340, 1132, 380)  # single item row plate
PLATE03_BB = (148, 340, 1132, 380)  # description area (same slot, different content)
ARROW_BB = (616, 339, 665, 380)     # left/right navigation arrow
CHOICE_BB = (143, 334, 1137, 456)   # highlight frame around active value
FRAME00_BB = (138, 229, 1142, 391)  # 1P setting frame
PLATE01_BB = (139, 284, 1145, 437)  # header / title plate

# Item row vertical layout: 8 visible rows, evenly spaced inside the tab area.
ROW_TOP = 244   # first row centre y (measured from tab top + padding)
ROW_GAP = 40    # vertical distance between row centres
MAX_VISIBLE = 8


def build_spec(tab: int = 0, sel: int = 0) -> dict:
    """Build a compose spec for the practice menu in the given tab/selection state."""
    base_idx = 0 if tab == 0 else 9
    items = STRING_TABLE[base_idx : base_idx + (9 if tab == 0 else 20)]
    n_visible = min(len(items), MAX_VISIBLE)

    layers: list[dict] = [
        # Background fill (no separate bg xfbin identified yet; use dark slate).
        {"name": "bg", "rect": [0, 0, 1280, 720], "color": "#1a1e2e"},

        # Main window frame.
        {"name": "window", "file": DUEL, "clump": "duel_practice_window00",
         "at": [(WINDOW_BB[0] + WINDOW_BB[2]) / 2, (WINDOW_BB[1] + WINDOW_BB[3]) / 2]},

        # Active tab background.
        {"name": "tab", "file": DUEL,
         "clump": "duel_practice_tab_common00" if tab == 0 else "duel_practice_tab_com00",
         "at": [(TAB_BB[0] + TAB_BB[2]) / 2, (TAB_BB[1] + TAB_BB[3]) / 2]},

        # Header plate.
        {"name": "header_plate", "file": DUEL, "clump": "duel_setting00_plate01",
         "at": [(PLATE01_BB[0] + PLATE01_BB[2]) / 2, (PLATE01_BB[1] + PLATE01_BB[3]) / 2]},

        # 1P frame.
        {"name": "frame", "file": DUEL, "clump": "duel_setting00_frame00",
         "at": [(FRAME00_BB[0] + FRAME00_BB[2]) / 2, (FRAME00_BB[1] + FRAME00_BB[3]) / 2]},
    ]

    # Visible item rows.
    scroll_offset = max(0, min(sel - MAX_VISIBLE // 2, len(items) - MAX_VISIBLE))
    for vi in range(n_visible):
        idx = scroll_offset + vi
        if idx >= len(items):
            break
        cy = ROW_TOP + vi * ROW_GAP
        is_sel = (idx == sel)

        # Row plate (highlighted when selected).
        layers.append({
            "name": f"row{vi}_plate", "file": DUEL,
            "clump": "duel_setting_plate02",
            "at": [(PLATE02_BB[0] + PLATE02_BB[2]) / 2, cy],
            "color": "#ff0000ff" if is_sel else "#ffffffff",
        })

        # Left / right arrows (only for the selected row).
        if is_sel:
            layers.append({
                "name": f"row{vi}_arrow_l", "file": DUEL,
                "clump": "duel_setting_arrow00",
                "at": [PLATE02_BB[0] + 16, cy],
                "anm": "duel_setting_arrow00_loop",
            })
            # Right arrow: same clump, no mirror (compose renderer only accepts
            # scalar scale/rot). The asset's native orientation is fine here.
            layers.append({
                "name": f"row{vi}_arrow_r", "file": DUEL,
                "clump": "duel_setting_arrow00",
                "at": [PLATE02_BB[2] - 16, cy],
                "anm": "duel_setting_arrow00_loop",
            })

        # Choice frame around the value area of the selected row.
        if is_sel:
            layers.append({
                "name": "choice_frame", "file": DUEL,
                "clump": "duel_setting_choice_frame00",
                "at": [(CHOICE_BB[0] + CHOICE_BB[2]) / 2, cy],
                "anm": "duel_setting_choice_frame00_loop",
            })

        # Item label text (left-aligned within the row plate).
        label = items[idx] if idx < len(items) else ""
        if label:
            layers.append({
                "name": f"row{vi}_label", "text": label,
                "game_font": FONT, "at": [PLATE02_BB[0] + 24, cy],
                "anchor": "lm", "scale": 0.9,
                "color": "#ff0000" if is_sel else "#ffffff",
            })

    # Description area at the bottom of the window.
    desc_idx = base_idx + sel
    desc_text = ""
    if 0 <= desc_idx < len(STRING_TABLE):
        desc_text = STRING_TABLE[desc_idx]
    layers.append({
        "name": "desc_plate", "file": DUEL, "clump": "duel_setting_plate03",
        "at": [(PLATE03_BB[0] + PLATE03_BB[2]) / 2, 540],
    })
    if desc_text:
        layers.append({
            "name": "desc_text", "text": desc_text,
            "game_font": FONT, "at": [640, 540],
            "anchor": "mm", "scale": 0.85, "color": "#ffffff",
        })

    return {
        "game": "s3",
        "title": f"Storm 3 HD Practice Menu ({'Common' if tab == 0 else 'COM'} tab, row {sel})",
        "layers": layers,
    }


if __name__ == "__main__":
    tab = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    sel = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    out = sys.argv[3] if len(sys.argv) > 3 else "s3_training.json"
    spec = build_spec(tab, sel)
    Path(out).write_text(json.dumps(spec, indent=1))
    print(f"Wrote {out}: tab={tab} sel={sel} items={len(STRING_TABLE[0 if tab == 0 else 9:0 if tab == 0 else 9:][:9 if tab == 0 else 20])}")