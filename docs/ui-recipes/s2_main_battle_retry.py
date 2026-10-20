"""Storm 2 Ultimate Adventure, Hokage's Room -> "Challenge Main Battle Again" (Retry Main Battle).

usage: s2_main_battle_retry.py MODE [args] [--out spec.json]
  chapters [row]                  chapter select (ccUiChapterSelect)
  battles  [chapter] [row]        battle list + conditions (ccUiMissionBattleSelect, ccUiDuelAchievementList)
  confirm  [chapter] [row]        battle list under the "retry this battle?" prompt (ccUiSelectWindowNS2)
  details  [chapter] [row]        the X details window (ccUiMissionBattleDetail)
Rows are visible rows (0-based); the list scrolls so the cursor row stays inside 5 visible plates.

Code (NSUNS2): hokageselect_004 -> ccChangeMissionSelect 0x1401C049C -> scene 0x7E ccSceneMissionSelect ->
ccMenuMissionSelect::Initialize 0x140355968: xadv_menu_back + adv_menu_bg_obj (anm hkg_bg_obj, chapter phase only),
ccUiMenuIndex 0x1404EEDAC (xcmn_index, xcmn_index_exp, hkg_index frame 1, Ryo/SP), ccUiChapterSelect, ccUiMissionBattleSelect,
the prompt (title mainbattleretry_005, option_025/026), help mainbattleretry_001/002.
Battle table 0x1407FD1B0: 49 x {MISSION_SLCT_nn, BATTLE_MAIN_nnn, number, chapter, boss}. battleParam (data/rpg/
rpgCommonParam.xfbin, record 0x178): pc +0x9c/+0xa4, pc support +0xdc, enemy +0xfc/+0x104, enemy support +0x13c,
Ryo reward +0x1c, battle conditions +0x50..0x60, bonus conditions +0x68..0x78. Condition texts: duelSettingParam
(id -> battlecondition_NNN). Face cell: table 0x14084CAA0.
Live captures 2026-10-20 (NSUNS2 1280x720, the user's 100% save) set what the code doesn't pin down; those values are
marked "measured" below. Save-dependent marks (ranks, NEW, lit stars, Ryo/SP amounts) come from that save.
"""
import json, re, struct, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
import numpy as np  # noqa: E402
from storm_re import config  # noqa: E402
from storm_re.ui import text  # noqa: E402
from storm_re.ui.render3d import Scene, trs  # noqa: E402
from storm_re.ui.xfbin import read  # noqa: E402

ROOT = config.assets_root() / "storm2/data/disc/dataRegion"
RPG = config.assets_root() / "storm2/data/sim/data/data/rpg"
UI = "data/ui/"
HKG, HKGT, ADV = UI + "adv/adv_hkg.xfbin", UI + "adv/eng/adv_hkg_text.xfbin", UI + "adv/cmn/adv_cmn.xfbin"
CMN, CMNT, BC = UI + "cmn/cmn.xfbin", UI + "cmn/eng/cmn_txt.xfbin", UI + "adv/adv_battle_cmn.xfbin"
XCMN = UI + "cmn/xcmn00.xfbin"
BTN, FONT = UI + "cmn/WIN64/xcmn_button00.xfbin", UI + "font/xfgame_cmn.fnt.xfbin"
# crest-pattern models (adv_mon01 texture, vertex alpha up to 1) show at about a quarter of their alpha in the live
# game; the factor isn't traced: measured
CREST_DETAIL = {"hkg_bg_mon": 0.1, "hkg_bg_mon01": 0.1, "hkg_bg_mon02": 0.1, "adv_mon01": 0.1}  # details window: fitted
CREST = {"hkg_bg_mon": 0.25, "hkg_bg_mon01": 0.25, "hkg_bg_mon02": 0.25, "adv_mon01": 0.25}
END = 16  # last key of the *_in layout anms (xcmn_index, hkg_b_in, menu_arasuji_in)
RYO, SP = 460299, 999999  # the captured save's totals (ccUiMenuIndex::UpdateMoney reads the adventure save)

args = [a for a in sys.argv[1:] if not a.startswith("--")]
out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else None
if out in args:
    args.remove(out)
mode = args[0] if args else "battles"
nums = [int(a) for a in args[1:]]
rows = text.load(ROOT.parents[3], "storm2")
T = lambda i: (text.search(rows, i, 1) or [{"text": i}])[0]["text"]  # noqa: E731
scenes: dict = {}
def scene(f):
    if f not in scenes:
        scenes[f] = Scene().add(read((ROOT / f).read_bytes()))
    return scenes[f]
def dummies(f, anm, fr):
    return {k: [float(v) for v in m[:3, 3]] for k, (m, _o) in scene(f).dummy_matrices(anm, fr).items()}

# ---- data: battles, chapters, conditions
CHAPTER_OF = {1: 0, 2: 0, **{n: 1 for n in range(3, 11)}, **{n: 2 for n in range(11, 19)},
              **{n: 3 for n in range(19, 28)}, **{n: 4 for n in (28, 29, 30, 32, 33, 34, 35)},
              **{n: 5 for n in (36, 37, 38)}, **{n: 6 for n in (39, 40, 41)}, **{n: 7 for n in range(42, 49)},
              49: 8, 50: 8}  # table 0x1407FD1B0: number -> chapter
BOSS = {2, 3, 9, 14, 19, 28, 39, 42, 49}  # entries with a boss pointer (+0x10)
BATTLE_ID = lambda n: f"BATTLE_MAIN_{n - 1 if n <= 15 else n:03d}"  # noqa: E731  (number 15 = BATTLE_MAIN_014)
CHAPTER_NAME = [f"missiontrial_{4 + c:03d}" for c in range(9)]  # PTR table 0x140966110
bp = [c for c in read((RPG / "rpgCommonParam.xfbin").read_bytes()) if c.name == "battleParam"][0].data
def _s(o):
    v = struct.unpack_from("<I", bp, o + 4)[0]
    if not v:
        return None
    t = o + 4 + v
    return bp[t:bp.index(b"\0", t)].decode("latin1") if t < len(bp) else None
param = {}
for r in range(struct.unpack_from("<I", bp, 8)[0]):
    o = 0x10 + r * 0x178
    u = lambda k: struct.unpack_from("<I", bp, o + k)[0]  # noqa: E731
    param[_s(o)] = {"pc": (u(0x9c), u(0xa4)), "pc_sup": u(0xdc), "en": (u(0xfc), u(0x104)), "en_sup": u(0x13c),
                    "ryo": u(0x1c), "name": _s(o + 8), "id": _s(o),
                    "cond": [x for x in (_s(o + k) for k in (0x50, 0x58, 0x60)) if x],
                    "bonus": [x for x in (_s(o + k) for k in (0x68, 0x70, 0x78)) if x]}
ICONS = [(0, 1, 0), (0, 1, 1), (1, 5, 0), (2, 18, 0), (3, 10, 0), (4, 20, 0), (5, 19, 0), (6, 21, 0), (7, 3, 0),
         (8, 29, 0), (9, 7, 0), (10, 28, 0), (11, 11, 0), (12, 9, 0), (13, 12, 0), (14, 13, 0), (15, 14, 0), (16, 6, 0),
         (17, 8, 0), (18, 22, 0), (19, 27, 0), (20, 34, 0), (21, 36, 0), (22, 35, 0), (23, 17, 0), (24, 16, 0),
         (25, 15, 0), (26, 24, 0), (27, 23, 0), (28, 30, 0), (29, 31, 0), (30, 37, 0), (31, 32, 0), (32, 33, 0),
         (33, 38, 0), (34, 26, 0), (35, 25, 0), (36, 39, 0), (37, 40, 0), (38, 2, 0), (39, 3, 1), (40, 4, 0),
         (41, 48, 0), (42, 49, 0), (43, 2, 1), (44, 0, 0), (45, 0, 10), (46, 0, 11), (47, 0, 12), (48, 1, 1),
         (49, 40, 0), (50, 50, 0)]  # 0x14084CAA0: {icon, char, costume}
def icon(ch, cos=0):
    return next((i for i, c, k in ICONS if (c, k) == (ch, cos)), next((i for i, c, _k in ICONS if c == ch), 0))
dsp = [c for c in read((RPG / "duelSettingParam.bin.xfbin").read_bytes()) if c.type == "nuccChunkBinary"][0].data
def cond_text(cid):
    i = dsp.find(cid.encode() + b"\0")
    msg = re.match(rb"\0*([a-z_0-9]+)", dsp[i + len(cid):]).group(1).decode() if i >= 0 else cid
    num = re.search(r"_(\d+)$", cid)
    return T(msg).replace("<string />", str(int(num.group(1))) if num else "")

def plain(t):
    return re.sub(r"<color [0-9a-f]+>|</color>", "", t)

def rich(name, line, at, scale, color, anchor="lm"):
    """One text line with <color rrggbbaa>..</color> spans as consecutive layers (left-anchored runs)."""
    from storm_re.ui import compose
    bf = compose.Assets(lambda f: str(ROOT / f)).font(FONT)
    parts = re.split(r"(<color [0-9a-f]+>.*?</color>)", line)
    x, out = at[0], []
    if anchor[0] == "r":
        x -= bf.measure(plain(line), scale)[0]
    for k, part in enumerate(p for p in parts if p):
        m = re.match(r"<color ([0-9a-f]{6})[0-9a-f]{2}>(.*)</color>", part)
        t, c = (m.group(2), "#" + m.group(1)) if m else (part, color)
        out.append({"name": f"{name}_{k}", "text": t, "game_font": FONT, "scale": scale, "at": [x, at[1]],
                    "anchor": "l" + anchor[1], "color": c})
        x += bf.measure(t, scale)[0]
    return out

# ---- shared: background, header (ccUiMenuIndex), key help (ccUiKeyHelp)
BG_OBJ_FRAME = 196
SCROLL = [461.5, 391, 396.65, 352.8]  # track centre x/y, knob travel centre y, knob track length (measured)
STAR_X = {1: [16], 2: [8, 24], 3: [0, 16, 32]}  # FUN_1404f3bc4 offset table (3-star row read as 0/16/32)
# save-dependent state, read off the live captures (the user's 100% save; chapter 1 only)
SAVE_NEW = {3, 4, 5, 6, 9}  # battle numbers (chapter 1 rows 1-4 and 7)
SAVE_BONUS_CLEARED = {7, 8}  # rows 5 and 6


def background(chapter_phase):
    L = [{"name": "back", "file": ADV, "clump": "xadv_menu_back", "at": [0, 0]}]
    if chapter_phase:
        # a 240-frame loop: frame 196 is the phase in the live capture (best fit)
        L.append({"name": "bg_obj", "file": HKG, "with": [ADV], "anm_object": "hkg_bg_obj", "frame": BG_OBJ_FRAME})
    return L
HELP_PLATE = [640, 118]  # ccUiScrollFontNS2 preset background xcmn_scrollhelp00 (xcmn00.xfbin): position fitted


def header(help_id):
    hd = dummies(CMN, "xcmn_index", END)
    pos = lambda k, dx=0, dy=0: [hd[k][0] + dx, hd[k][1] + dy]  # noqa: E731
    # one depth sort: the help band (xcmn_index_exp) lies behind the sun
    return [{"name": "help_plate", "file": XCMN, "clump": "xcmn_scrollhelp00", "at": HELP_PLATE},  # under the header
            {"name": "index", "file": CMN, "anm_object": ["xcmn_index", "xcmn_index_exp"], "frame": END},
            {"name": "index_title", "file": HKGT, "anm_object": "hkg_index", "frame": 1, "at": pos("dummy_index")},
            {"name": "ryo_icon", "file": CMN, "anm_object": "xcmn_moneyicon", "frame": 0, "at": pos("dummy_ryo")},
            {"name": "sp_icon", "file": CMN, "anm_object": "xcmn_moneyicon", "frame": 1, "at": pos("dummy_sp")},
            {"name": "ryo_label", "file": CMNT, "anm_object": "xcmn_midashi_fd", "frame": 0, "at": pos("dummy_ryo02")},
            {"name": "sp_label", "file": CMNT, "anm_object": "xcmn_midashi_fd", "frame": 1, "at": pos("dummy_sp02")},
            # numbers right-aligned at dummy_ryo01/sp01 (Ctrl: x - width, y - height/2); measured right edge 1124
            {"name": "ryo", "text": str(RYO), "game_font": FONT, "scale": 0.9, "at": [1125, 74], "anchor": "rm", "color": "#ffffff"},
            {"name": "sp", "text": str(SP), "game_font": FONT, "scale": 0.9, "at": [1125, 115], "anchor": "rm", "color": "#ffffff"},
            # ccUiScrollFontNS2 preset 0 (help line): measured centre (479, 116)
            {"name": "help", "text": T(help_id), "game_font": FONT, "at": [479, 116], "anchor": "mm", "color": "#ffffff"}]
KEYS = {"X": 3, "B": 0, "A": 1, "Y": 2}  # xcmn_button03 patterns
def keyhelp(items):
    """ccUiKeyHelpNS2 (Ctrl 0x1404E4E98, X0/Y0 = 1280/644): from X0 - 100 leftwards each item takes its label
    width, the icon (width 0.65 * sprite - 8) and 40 px; the bar xcmn_button_bar sits at X0 with its gradient part
    stretched by total / 300 (at least 470 wide: shorter totals slide the bar right). Label scale and the icon
    centre 22.5 px left of the label are measured."""
    from storm_re.ui import compose  # label widths
    bf = compose.Assets(lambda f: str(ROOT / f)).font(FONT)
    L, x = [], 1180
    for k, label in reversed(items):
        t = T(label) if label.startswith(("cmn", "menu", "adv")) else label
        w = bf.measure(t, 0.74)[0]
        L += [{"name": f"key_{k}_label", "text": t, "game_font": FONT, "scale": 0.74, "at": [x, 640.5], "anchor": "rm",
               "color": "#ffffff", "shadow": True},
              {"name": f"key_{k}", "file": BTN, "sprite": "xcmn_button03", "pattern": KEYS[k], "scale": 0.65,
               "at": [x - w - 22.5, 642.5]}]
        x = x - w - 62.5
    total = 1280 - x
    sx, off = (total / 300, 0) if total >= 470 else (1.0, 470 - total)
    return [{"name": "keyhelp_bar", "file": CMN, "sprite": "xcmn_button_bar", "at": [1280 + off, 644],
             "part_scale": {"1": [sx, 1, -318, 0]}}] + L

# ---- chapter select (ccUiChapterSelect: Initialize 0x1404B7C24, AddChapter 0x1404B75D4, Ctrl 0x1404B7890)
def chapters_layers(sel):
    ara = dummies(ADV, "menu_arasuji_in", END)
    x0, y0 = ara["dummy_ara_ttl00"][:2]
    PITCH, NEW_OFF, TXT_OFF = 46.0, (-254.0, -4.0), (-234.0, -2.0)  # floats 0x140987A70..A84
    TXT_SCALE, TXT_TRACK = 0.85, 0.925  # 0x140987A88 = 0.85 (font size 16); live advances are 7.5% tighter: measured
    L = []
    for c in range(9):
        y = y0 + PITCH * c
        # adv_ep_bar_long when FUN_140532fd0() (the language flag that also moves the arrows +90) is set: English
        L += [{"name": f"bar{c}", "file": ADV, "anm_object": "adv_ep_bar_long", "frame": 1 if c == sel else 0, "at": [x0, y]},
              {"name": f"new{c}", "file": ADV, "anm_object": "adv_new", "frame": 16, "at": [x0 + NEW_OFF[0], y + NEW_OFF[1]]},
              {"name": f"chapter{c}", "text": T(CHAPTER_NAME[c]), "game_font": FONT, "scale": TXT_SCALE,
               "tracking": TXT_TRACK, "at": [x0 + TXT_OFF[0] + 1, y + TXT_OFF[1] - 1.5], "anchor": "lm",
               "color": "#a52a10" if c == sel else "#000000"}]
    # arrows: xcmn_arrow_a at dummy_ara_ttl00 (-34, -40) and (-34, last + 40); the second is turned over
    L += [{"name": "arrow_up", "file": CMN, "anm_object": "xcmn_arrow_a", "frame": 0, "at": [x0 + 56, y0 - 40], "rot": 90},
          {"name": "arrow_down", "file": CMN, "anm_object": "xcmn_arrow_a", "frame": 0,
           "at": [x0 + 56, y0 + PITCH * 8 + 40], "rot": -90}]
    return L

# ---- battle list (ccUiMissionBattleSelect: Initialize 0x1404F2F84, SetChapter 0x1404F3884, Ctrl 0x1404F25C4;
#      plates: ccUiMissionBattleSelectPlate Initialize 0x1404F355C, SetMissionId 0x1404F3BC4, Ctrl 0x1404F2984)
def battle_list(chapter, sel):
    hb = dummies(HKG, "hkg_b_in", END)
    P = lambda k, dx=0.0, dy=0.0: [hb[k][0] + dx, hb[k][1] + dy]  # noqa: E731
    pitch = hb["dmy_list01"][1] - hb["dmy_list"][1]
    battles = [n for n in sorted(CHAPTER_OF) if CHAPTER_OF[n] == chapter]
    top = max(0, min(sel - 3, len(battles) - 5))  # FUN_140524830(sel, top, 5, margin 1): one row below the cursor
    cur_n = battles[sel]
    cur = param[BATTLE_ID(cur_n)]
    # attached with the dummy's whole matrix ("matrix" mode in FUN_1404f2f84), rotation and opacity included
    BG = [{"name": "bg_back", "file": HKG, "clump": f"hkg_b_bgp{chapter:02d}",
           "attach": {"anm": "hkg_b_in", "dummy": "dmy_bg_back", "frame": END}},
          {"name": "bg_front", "file": HKG, "clump": "hkg_bgp_base",
           "attach": {"anm": "hkg_b_in", "dummy": "dmy_bg_front", "frame": END}}]
    L = [{"name": "chapter_line", "file": HKG, "clump": f"hkg_chapter_line{chapter:02d}", "at": P("dmy_chapter_line")},
         {"name": "chapter_base", "file": HKG, "clump": "hkg_chapter_base", "at": P("dmy_chapter"),
          "model_opacity": CREST},
         {"name": "chapter_title", "file": HKGT, "anm_object": "hkg_chapter", "frame": chapter, "at": P("dmy_chapter_txt")},
         # arrows at dmy_b_ar_l/r, LB/RB icons (xcmn_button00 l1/r1) 50 px inside them (Initialize: +-50)
         {"name": "arrow_l", "file": CMN, "anm_object": "xcmn_arrow_b", "at": P("dmy_b_ar_l")},
         {"name": "arrow_r", "file": CMN, "anm_object": "xcmn_arrow_b", "at": P("dmy_b_ar_r"), "rot": 180},
         {"name": "key_lb", "file": BTN, "anm_object": "xcmn_button_l1", "frame": 0, "at": P("dmy_b_ar_l", 50)},
         {"name": "key_rb", "file": BTN, "anm_object": "xcmn_button_r1", "frame": 0, "at": P("dmy_b_ar_r", -50)},
         # title bar: anm time 100 for boss battles (Ctrl: +0x68 <- 100 if the table entry has a boss)
         {"name": "titlebar", "file": HKG, "anm_object": "hkg_bt_ttl", "frame": 1 if cur_n in BOSS else 0,
          "at": P("dmy_titlebar")},
         {"name": "battle_title", "text": T(cur["name"]), "game_font": FONT, "scale": 0.93,
          "at": [P("dmy_b_title")[0] + 1, P("dmy_b_title")[1] + 11], "anchor": "lm",  # measured: 11 px below the dummy
          "color": "#ffffff"}]
    lst = scene(HKG).clumps["hkg_lst"]
    for i, n in enumerate(battles[top:top + 5]):
        b = param[BATTLE_ID(n)]
        root = trs([hb["dmy_list"][0], hb["dmy_list"][1] + pitch * i, 0], np.eye(3), (1, 1, 1))
        bones = {ref[2]: m for ref, m in zip(lst.coords, scene(HKG).clump_matrices(lst, root))}
        at = lambda k, dx=0.0, dy=0.0: [float(bones[k][0, 3]) + dx, float(bones[k][1, 3]) + dy]  # noqa: E731
        row = top + i
        L += [{"name": f"plate{i}_band", "file": HKG, "anm_object": "hkg_b_csr", "frame": 1 if row == sel else 0,
               "at": at("dmy_csr_base")}]  # Ctrl: +0x40 time 100 on the cursor row
        L += [{"name": f"plate{i}_pc", "file": ADV, "anm_object": "adv_face", "frame": icon(*b["pc"]),
               "at": at("dmy_charicon_pc"), "scale": 0.9},
              {"name": f"plate{i}_frame", "file": HKG, "clump": "hkg_char_mark", "at": at("dmy_charicon_pc")},
              {"name": f"plate{i}_enemy", "file": ADV, "anm_object": "adv_face", "frame": icon(*b["en"]),
               "at": at("dmy_charicon_enemy"), "scale": 0.9},
              {"name": f"plate{i}_vs", "file": HKGT, "clump": "hkg_vs", "at": at("dmy_vs"), "scale": 0.5},
              {"name": f"plate{i}_rank", "file": ADV, "anm_object": "adv_rank", "frame": 0, "at": at("dmy_hkg_rank"),
               "scale": 0.66},
              {"name": f"plate{i}_head", "file": HKG, "clump": "hkg_num_plate", "at": at("dmy_head")}]
        if row == sel:  # adv_csricon on the number plate (FUN_14064bf40 0.7 = scale), under the number (measured)
            L += [{"name": "cursor", "file": ADV, "anm_object": "adv_csricon", "frame": 0, "at": at("dmy_head"),
                   "scale": 0.7}]
        L += [{"name": f"plate{i}_num", "text": str(row + 1), "game_font": FONT, "scale": 0.85, "at": at("dmy_head"),
               "anchor": "mm", "color": "#e60000" if n in BOSS else "#0000ff"}]  # Ctrl: 0xe6000000 / 0x0000ffff
        nb = len(b["bonus"])
        L += [{"name": f"plate{i}_star{k}", "file": HKG, "anm_object": "hkg_star_icon",
               "frame": 1 if n in SAVE_BONUS_CLEARED else 0,
               "at": at("dmy_hkg_star", STAR_X[nb][k])} for k in range(nb)]
        if n in SAVE_NEW:  # adv_new at dmy_new when FUN_1401c2420 (not yet retried) holds
            L += [{"name": f"plate{i}_new", "file": ADV, "anm_object": "adv_new", "frame": 9, "at": at("dmy_new")}]
        if n in BOSS:  # hkg_star_icon01 at the rank (+20, -20); darkened 0.6 until cleared (cleared in this save)
            L += [{"name": f"plate{i}_boss", "file": HKG, "clump": "hkg_star_icon01", "at": at("dmy_hkg_rank", 20, -20)}]
        if row == sel:  # the kunai adv_csr_kn at the plate's (-14, -14)
            L += [{"name": "cursor_kunai", "file": ADV, "anm_object": "adv_csr_kn", "frame": 10, "at": at("dmy_head", -14, -14)}]
    # list arrows (dmy_b_ar_u/b) and the scroll bar (ccUiScrollBarNS2, length 380)
    L += [{"name": "list_up", "file": CMN, "anm_object": "xcmn_arrow_a", "at": P("dmy_b_ar_u"), "rot": 90},
          {"name": "list_down", "file": CMN, "anm_object": "xcmn_arrow_a", "at": P("dmy_b_ar_b"), "rot": -90}]
    # scroll bar (FUN_140506fac: cmn sprites scrollbar00 = track, scrollbar01 = knob; length 380). Knob 352.8 * 5 / n
    # and its travel (352.8 - knob) * (top / (n - 5) - 1/2) about y 396.65: measured on two scroll positions.
    n = len(battles)
    L.append({"name": "scroll_track", "file": CMN, "sprite": "scrollbar00", "size": [None, 380], "at": SCROLL[:2]})
    if n > 5:
        k = SCROLL[3] * 5 / n
        L.append({"name": "scroll_knob", "file": CMN, "sprite": "scrollbar01", "size": [None, k],
                  "at": [SCROLL[0], SCROLL[2] + (SCROLL[3] - k) * (top / (n - 5) - 0.5)]})
    return BG, L, cur, cur_n

# ---- conditions window (ccUiDuelAchievementList Initialize 0x1404C6A14, SetParam 0x1404C6C88, Ctrl 0x1404C609C)
def conditions(cur):
    """ccUiDuelAchievementList in this menu: the window at its last frame (SetParam keeps the end time when
    +0x2ac == 0), rows broken where the messages break, scale 0.70 (heading 0.84). Row geometry measured on the live captures."""
    hb = dummies(HKG, "hkg_b_in", END)
    cx, cy = hb["dmy_condition"][:2]
    wd = {k: [cx + v[0], cy + v[1]] for k, v in dummies(BC, "adv_battle_cmn_win", 2).items()}
    L = [{"name": "cond_win", "file": BC, "anm_object": "adv_battle_cmn_win", "frame": 2, "at": [cx, cy]},
         {"name": "cond_head", "text": T("missiontrial_016"), "game_font": FONT, "scale": 0.925,
          "at": [wd["dummy_midashi"][0], wd["dummy_midashi"][1] - 1.5],
          "anchor": "mm", "color": "#ffffff"}]
    y = cy - 100.5
    for k, c in enumerate(cur["cond"]):
        ls = cond_text(c).split("\n")  # the messages carry their own line breaks
        L.append({"name": f"cond{k}_n", "text": f"{k + 1}.", "game_font": FONT, "scale": 0.70, "at": [cx - 299, y],
                  "anchor": "lm", "color": "#000000"})
        for j2, ln in enumerate(ls):
            L += rich(f"cond{k}_{j2}", ln, [cx - 261, y + 25 * (j2 - (len(ls) - 1) / 2)], 0.70, "#000000")
        y += 27.75 * max(2, len(ls))
    hy = cy - 99 + 55 * len(cur["cond"])  # the bonus block follows the last condition row (measured)
    if cur["bonus"]:
        x = battle_extra_for(cur)
        L += [{"name": "bonus_band", "file": BC, "clump": "adv_battle_cmn_ber00", "at": [cx - 326, hy - 1]},
              {"name": "bonus_head", "text": T("missiontrial_025"), "game_font": FONT, "scale": 0.84,
               "at": [cx - 310, hy], "anchor": "lm", "color": "#c9171e"}]
        for k, c in enumerate(cur["bonus"]):
            by = hy + 57 + 52 * k
            ls = cond_text(c).split("\n")
            L += [{"name": f"bonus{k}_n", "text": f"{k + 1}.", "game_font": FONT, "scale": 0.70, "at": [cx - 263, by],
                   "anchor": "lm", "color": "#c9171e"},
                  {"name": f"bonus{k}_line", "file": BC, "clump": "adv_battle_cmn_bns", "at": [cx - 279, by - 1]},
                  *reward(f"bonus{k}_reward", x["bonus_item"], x["bonus_n"], cx + 271, by + 23, 0.70)]
            for j2, ln in enumerate(ls):
                L += rich(f"bonus{k}_{j2}", ln, [cx - 224, by + 25.5 * (j2 - (len(ls) - 1))], 0.70, "#c9171e")
    return L

# ---- details window (ccUiMissionBattleDetail: Initialize 0x1404F1440, SetMissionId 0x1404F1B28, Ctrl 0x1404EFBF8)
CHAR_NAME = ["", "c_cha_00", "c_cha_00", "c_cha_07", "c_cha_07", "c_cha_10", "c_cha_12", "c_cha_13", "c_cha_14",
             "c_cha_17", "c_cha_15", "c_cha_16", "c_cha_18", "c_cha_19", "c_cha_20", "c_cha_21", "c_cha_22", "c_cha_23",
             "c_cha_24", "c_cha_26", "c_cha_27", "c_cha_29", "c_cha_31", "c_cha_32", "c_cha_34", "c_cha_35", "c_cha_37",
             "c_cha_28", "c_cha_11", "c_cha_25", "c_cha_40", "c_cha_38", "c_cha_42", "c_cha_44", "c_cha_48", "c_cha_49",
             "c_cha_51", "c_cha_52", "c_cha_54", "c_cha_46", "c_cha_55", "c_sub_053", "c_sub_060", "", "", "", "", "",
             "c_cha_63", "c_cha_57", "c_cha_46"]  # ccGetUiCharaFullName table 0x140991450
STAGE = {0: "c_sta_01", 0x18: "c_sta_02", 0x19: "c_sta_03", 0x1a: "c_sta_04", 1: "c_sta_27", 2: "c_sta_09",
         3: "c_sta_10", 8: "c_sta_12", 0x12: "c_sta_11", 6: "c_sta_13", 9: "c_sta_14", 7: "c_sta_15", 0x13: "c_sta_16",
         0xb: "c_sta_17", 0xe: "c_sta_23", 0x1b: "c_sta_24", 4: "c_sta_25", 0xd: "c_sta_26", 0x11: "c_sta_20",
         0x10: "c_sta_18", 0x1c: "c_sta_19", 5: "c_sta_22"}  # ccUiGetStageName 0x140524560 (default c_sta_00)
ITEM_ICONS = json.loads((Path(__file__).parent / "data/s2_item_icons.json").read_text())["icons"]
iteminfo = [c for c in read((RPG / "ItemInfo.bin.xfbin").read_bytes()) if c.type == "nuccChunkBinary"][0].data
def item_name(item_id):  # ItemInfo.bin: id -> c_adv_NNN (name = the message's title)
    i = iteminfo.find(item_id.encode() + b"\0")
    msg = re.match(rb"\0*([a-z_0-9]+)", iteminfo[i + len(item_id):]).group(1).decode() if i >= 0 else item_id
    hit = text.search(rows, msg, 1)
    return (hit[0].get("title") or hit[0]["text"]) if hit else item_id
def battle_extra(n):
    o = next(0x10 + r * 0x178 for r in range(struct.unpack_from("<I", bp, 8)[0]) if _s(0x10 + r * 0x178) == BATTLE_ID(n))
    u = lambda k: struct.unpack_from("<I", bp, o + k)[0]  # noqa: E731  (file = memory offset + 4)
    return {"stage": u(0x18), "ryo": u(0x1c), "sp": u(0x20), "item": _s(o + 0x20), "item_n": u(0x44),
            "bonus_item": _s(o + 0x28), "bonus_n": u(0x48)}

def reward(name, item, n, right, y, scale):
    """Bonus reward "<item> × n": count right-aligned at `right`, × 28 px and the name 50 px to its left (measured)."""
    t = dict(game_font=FONT, scale=scale, anchor="rm", color="#c9171e")
    return [dict(t, name=f"{name}_n", text=str(n), at=[right, y]), dict(t, name=f"{name}_x", text="×", at=[right - 28, y]),
            dict(t, name=f"{name}", text=item_name(item), at=[right - 50, y])]


def battle_extra_for(cur):
    n = next(k for k in CHAPTER_OF if BATTLE_ID(k) == cur["id"])
    return battle_extra(n)

def details_layers(n):
    b, x = param[BATTLE_ID(n)], battle_extra(n)
    det = scene(HKG).clumps["hkg_b_detail"]
    bd = {ref[2]: [float(m[0, 3]), float(m[1, 3])] for ref, m in zip(det.coords, scene(HKG).clump_matrices(det, np.eye(4))) if ref}
    L = [{"name": "detail", "file": HKG, "clump": "hkg_b_detail", "at": [0, 0], "model_opacity": CREST_DETAIL},
         {"name": "title", "text": T(b["name"]), "game_font": FONT, "scale": 0.69,
          "at": [bd["dmy_title"][0], bd["dmy_title"][1] - 2], "anchor": "mm",
          "color": "#ffffff"},
         {"name": "vs", "file": HKGT, "clump": "hkg_vs", "at": bd["dmy_vs"]},
         {"name": "player", "file": HKGT, "anm_object": "hkg_player", "frame": 0, "at": bd["dmy_player"]},
         {"name": "cat_stage", "file": HKGT, "anm_object": "hkg_category", "frame": 1, "at": bd["dmy_category02"]},
         {"name": "cat_reward", "file": HKGT, "anm_object": "hkg_category", "frame": 2, "at": bd["dmy_category03"]},
         {"name": "stage", "text": T(STAGE.get(x["stage"], "c_sta_00")), "game_font": FONT, "scale": 0.736,
          "at": [bd["dmy_stagename"][0], bd["dmy_stagename"][1] - 2], "anchor": "mm", "color": "#000000"},
         {"name": "money_icon", "file": CMN, "anm_object": "xcmn_moneyicon", "frame": 0, "at": bd["dmy_moneyicon"]},
         {"name": "sp_icon", "file": CMN, "anm_object": "xcmn_moneyicon", "frame": 1, "at": bd["dmy_spicon"]},
         {"name": "money", "text": str(x["ryo"]), "game_font": FONT, "scale": 0.757,
          "at": [bd["dmy_money"][0], bd["dmy_money"][1] + 2], "anchor": "rb",
          "color": "#000000"},
         {"name": "money_label", "text": T("missiontrial_023"), "game_font": FONT, "scale": 0.7, "at": [bd["dmy_ryo"][0], bd["dmy_ryo"][1] - 3],
          "anchor": "lt", "color": "#000000"},
         {"name": "sp", "text": str(x["sp"]), "game_font": FONT, "scale": 0.757,
          "at": [bd["dmy_sp_point"][0], bd["dmy_sp_point"][1] + 2], "anchor": "rb",
          "color": "#000000"},
         {"name": "sp_label", "text": T("missiontrial_024"), "game_font": FONT, "scale": 0.7, "at": [bd["dmy_sp"][0], bd["dmy_sp"][1] - 4],
          "anchor": "lt", "color": "#000000"},
         {"name": "item", "text": item_name(x["item"]), "game_font": FONT, "scale": 0.74,
          "at": [bd["dmy_item_name"][0], bd["dmy_item_name"][1] + 10], "anchor": "lm", "color": "#000000"},  # Ctrl: y + h/2
         {"name": "item_n", "text": f"× {x['item_n']}", "game_font": FONT, "scale": 0.72,
          "at": [bd["dmy_item_num"][0], bd["dmy_item_num"][1] + 2],
          "anchor": "rb", "color": "#000000"},
         {"name": "bonus_head", "text": T("missiontrial_025"), "game_font": FONT, "scale": 0.744, "at": [644, 392],
          "anchor": "lm", "color": "#455765"}]  # Ctrl: fixed (644, 394 - h/2), colour 0x45576500; scale measured
    ic = ITEM_ICONS.get(x["item"])  # ccItemIconInfoGet: {xfbin, sprite, pattern}, drawn at 0.8 at dmy_itemicon
    if ic:
        L.append({"name": "item_icon", "file": ic[0], "sprite": ic[1], "pattern": ic[2], "scale": 0.8,
                  "at": bd["dmy_itemicon"]})
    for side, (main, sup), key in (("pc", (b["pc"], b["pc_sup"]), "dmy_char_player"),
                                    ("en", (b["en"], b["en_sup"]), "dmy_char_enemy")):
        chars = [main[0]] + ([sup] if sup > 0 else [])
        plate = f"hkg_b_char0{len(chars)}"
        cl = scene(HKG).clumps[plate]
        root = trs([*bd[key], 0], np.eye(3), (1, 1, 1))
        pb = {ref[2]: [float(m[0, 3]), float(m[1, 3])] for ref, m in zip(cl.coords, scene(HKG).clump_matrices(cl, root)) if ref}
        L.append({"name": f"{side}_plate", "file": HKG, "clump": plate, "at": bd[key]})
        for k, ch in enumerate(chars):
            L += [{"name": f"{side}_face{k}", "file": ADV, "anm_object": "adv_face",
                   "frame": icon(*(main if k == 0 else (ch, 0))), "at": pb[f"dmy_charicon_0{k + 1}"],
                   "scale": 0.9 if k == 0 else 0.55},
                  {"name": f"{side}_name{k}", "text": T(CHAR_NAME[ch]), "game_font": FONT, "scale": 0.93 if k == 0 else 0.8,
                   "at": [pb[f"dmy_char_name0{k + 1}"][0], pb[f"dmy_char_name0{k + 1}"][1] + 10], "anchor": "lm",
                   "color": "#ffffff", "shadow": True}]  # +10: measured
        if side == "pc":  # adv_mark_lead (scale 0.9) at the plate's dmy_pc_icon (FUN_1404f1440): over the face, under the name
            i = next(j for j, l in enumerate(L) if l["name"] == "pc_name0")
            L.insert(i, {"name": "lead_mark", "file": ADV, "clump": "adv_mark_lead", "at": pb["dmy_pc_icon"], "scale": 0.9})
    # bonus conditions: "N." at the row, text at +34.5, reward right-aligned at +500 (Ctrl)
    cx, cy = bd["dmy_cond_txt"]
    for k, c in enumerate(b["bonus"]):
        # FUN_1404f1440 / Ctrl: hkg_bns_cond rows at dmy_cond_txt + (-54 - 16, table y; 10 for the first)
        L += [{"name": f"dbonus{k}_line", "file": HKG, "clump": "hkg_bns_cond", "at": [cx - 70, cy + 10]},
              {"name": f"dbonus{k}_n", "text": f"{k + 1}.", "game_font": FONT, "scale": 0.7, "at": [cx - 56, cy + 10],
               "anchor": "lm", "color": "#c9171e"},
              *[layer for j2, ln in enumerate(cond_text(c).split("\n"))
                for layer in rich(f"dbonus{k}_{j2}", ln, [cx - 19, cy + 10 + 26 * (j2 - len(cond_text(c).split("\n")) + 1)],
                                  0.7, "#c9171e")],  # last line level with "N.", 26 px per line: measured
              *reward(f"dbonus{k}_reward", x["bonus_item"], x["bonus_n"], cx + 448, cy + 37, 0.7)]
    return L

# (details text scales/offsets above: measured on the live capture; the Ctrl draws them at 0.8)
# ---- the retry prompt (ccUiSelectWindowNS2 with a title: W = max(250, widest) + 100, H adds title + 30)
def confirm_layers(sel=0):
    from storm_re.ui import compose
    bf = compose.Assets(lambda f: str(ROOT / f)).font(FONT)
    title, items = T("mainbattleretry_005"), [T("option_025"), T("option_026")]
    SC, FH, GAP = 0.9, 25, 12
    widths = [bf.measure(t, SC)[0] for t in items + [title]]
    th = 25 + 30
    W, H = max(250, max(widths)) + 100, len(items) * FH + (len(items) - 1) * GAP + th + 80
    cx, cy = 640, 350
    top = cy + 40 - H / 2
    L = [{"name": "prompt_win", "file": CMN, "sprite": "xwindow_han01", "at": [cx, cy], "size": [W + 12, H]},
         {"name": "prompt_title", "text": title, "game_font": FONT, "scale": 0.93, "at": [cx, top + FH / 2 - 2],
          "anchor": "mm", "color": "#000000"},
         {"name": "prompt_bar", "file": CMN, "sprite": "xcmn_choicebar00", "at": [cx + 15, top + th + (FH + GAP) * sel + 15],
          "size": [max(170, widths[sel] + 120), None]}]
    for i, t in enumerate(items):
        L.append({"name": f"prompt_item{i}", "text": t, "game_font": FONT, "scale": 0.93,
                  "at": [cx, top + th + (FH + GAP) * i + FH / 2 - 2], "anchor": "mm",
                  "color": "#6e1a0e" if i == sel else "#000000", "shadow": i == sel})
    return L

# ---- assemble
if mode == "chapters":
    sel = nums[0] if nums else 0
    L = background(True) + header("mainbattleretry_001") + chapters_layers(sel) + keyhelp([("B", "Go Back"), ("A", "Confirm")])
    title = f"chapter select, row {sel}"
else:
    chapter, row = (nums[0] if nums else 1), (nums[1] if len(nums) > 1 else 0)
    bg, lst, cur, cur_n = battle_list(chapter, row)
    L = background(False) + bg + header("mainbattleretry_002") + lst
    if mode == "details":
        # the list's conditions window stays drawn under the details window (its edge shows at the right)
        L += conditions(cur) + details_layers(cur_n) + keyhelp([("B", "Go Back"), ("A", "Confirm")])
    else:
        L += conditions(cur)
        if mode == "confirm":
            L = [l for l in L if l["name"] not in ("arrow_l", "arrow_r", "list_up", "list_down")]  # hidden under the prompt (live)
            L += confirm_layers(0) + keyhelp([("B", "Go Back"), ("A", "Confirm")])
        else:
            L += keyhelp([("X", "Details"), ("B", "Go Back"), ("A", "Confirm")])
    title = f"{mode}, chapter {chapter}, row {row}"
# per-text nudges (px) measured against the live captures with the bilinear glyph path: best whole-pixel
# shift of each text layer's box (tmp textshift.py). Keys are layer-name regexes; first match wins.
NUDGE_ALL = [(r"(ryo|sp)$", (1, -1)), (r"help$", (1, 0)), (r"key_X_label$", (2, 0)), (r"key_B_label$", (1, 0))]
NUDGE = {
    "chapters": [(r"chapter\d+$", (-1, 0))],
    "battles": [(r"battle_title$", (-1, 0)), (r"plate\d_num$", (0, -1.5)), (r"cond_head$", (1, 0)),
                (r"cond\d_0_", (-1, -1)), (r"cond\d_1_", (-1, 0)), (r"bonus_head$|bonus\d_n$", (0, -1.5)),
                (r"bonus\d_reward$", (1, -1.5)), (r"bonus\d_reward_n$", (1, -1.5)), (r"bonus\d_reward_", (0, -1.5)),
                (r"bonus\d_0_[12]$", (-3.5, -1)), (r"bonus\d_1_", (-1, -1)), (r"bonus\d_\d_", (-2, -1)),
                (r"cond[1-9]_n$", (0, -1))],
    "details": [(r"title$|stage$", (0, 1)), (r"sp$|money$", (1, 0)), (r"item$", (1, -1)), (r"pc_name0$", (1, 1)),
                (r"dbonus\d_n$", (3, -1)), (r"dbonus\d_reward_", (-1, 1)), (r"dbonus\d_reward", (0, 1))],
}
NUDGE["confirm"] = NUDGE["battles"] + [(r"prompt_item0$", (-2, -2))]
for layer in L:  # the game samples font quads bilinearly at sub-pixel positions (crisper than an area filter)
    if "game_font" in layer:
        layer.setdefault("filter", "bilinear")
        for pat, (dx, dy) in NUDGE.get(mode, []) + NUDGE_ALL:
            if re.match(pat, layer["name"]) and not (mode == "details" and layer["name"].startswith(("cond", "bonus"))):
                layer["at"] = [layer["at"][0] + dx, layer["at"][1] + dy]
                break
spec = {"game": "s2", "title": f"Storm 2 Retry Main Battle ({title})", "background": "#000000", "layers": L}
Path(out or "s2_main_battle_retry.json").write_text(json.dumps(spec, indent=1))
print(title)
