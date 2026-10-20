"""Storm 3 HD Ninja World Timeline (adventure start menu -> chronology board).

Code (NSUNS3.exe, HD): ccStateAdvStartMenuChronology::EnterLoad loads data/ui/nnp/*
(nnp_base00 board, nnp_window00 detail window, nnp_text00, face/nnp/nnp_icon00 icons).
ccUiChronologyBase places event i at anm dummy `dummy_pos_%02d_%03d` (chapter, slot) of
nnp_base00_in; the board scrolls horizontally. ccUiChronologyItemChild::Initialize builds
each event from its chronologyParam record:
  file record (192 B, data/rpg/param/chronologyParam.xfbin, table chronologyParam):
    +0x04 id, +0x0c chapter, +0x10 slot, +0x14 line variant, +0x18 kind,
    +0x1c chara code (kind 0: event image number), +0x24 title message id
  line variant 0..9 = U1 U2 U3 D1 D2 D3 GOKETU EIYU SINGLE GOKETUONLY (layout anm
    nnp_base00_line_<v> places the sub-dummies; NNP_ICON00_LINE_* descriptor order)
  colour = 0 blue (kind 0 story event), 1 green (kind 1 free battle), 2 red (other battles),
    3 gray (locked); line art table 0x140b85c00 [variant][colour], brush plates
    NNP_BASE00_LINE_FUDE_{BLUE,GREEN,RED,GRAY} (static init 0x1400b998c..0x1400b9b62)
  kind 0 shows image nnp_event_<atoi(chara)> in a frame; kinds 1-4 show VS + the
    character icon nnp_icon_battle_<chara>; kinds 2/3 add the goketu/eiyu DCS badge.
  title = first text of the message (FUN_14075d980) for chapter <2 or 14, else second.
The fixed HUD is nnp_kotei00_in (title bar, jump bar, cursors, completion bar).

usage: s3_timeline.py [--chapter N | --scroll X] [--select N] [--locked-after N] [--completed N] [--out spec.json]
"""
import argparse
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from storm_re import config  # noqa: E402
from storm_re.ui import compose, text  # noqa: E402
from storm_re.ui.xfbin import read as read_xfbin  # noqa: E402
import numpy as np

ROOT = config.assets_root() / "storm3hd"
DR = ROOT / "data/disc/dataRegion"
BASE = "data/ui/nnp/nnp_base00.xfbin"
ICONS = "data/ui/face/nnp/nnp_icon00.xfbin"
FONT = "data/ui/font/xfgame_cmn.fnt.xfbin"
TEXTS = "data/ui/nnp/eng/nnp_text00.xfbin"
ADV_TEXT = "data/ui/adv/eng/adv_text00.xfbin"
ADV_CMN = "data/ui/adv/adv_cmn00.xfbin"
BTN = "data/ui/cmn/WIN64/cmn_button00.xfbin"   # ringed A/B and outlined LB/RB (the key help's art)
PARAM = ROOT / "data/sim/data/data/rpg/param/chronologyParam.xfbin"
VARIANTS = ["u1", "u2", "u3", "d1", "d2", "d3", "goketu", "eiyu", "d2", "goketu"]
COLOURS = ["blue", "green", "red", "gray"]
# colour line anm per (variant, colour index); None = that combination does not exist
LINE_ANM = {**{(v, c): f"nnp_line_{COLOURS[c]}_{VARIANTS[v]}" for v in range(6) for c in (0, 1)},
            (6, 2): "nnp_line_red_goketu", (7, 2): "nnp_line_red_eiyu", (8, 2): "nnp_line_red_d2",
            (9, 2): "nnp_line_red_goketuonly"}


def _cstr(d: bytes, o: int):
    e = d.find(b"\0", o)
    if e <= o:
        return None
    s = d[o:e]
    return s.decode() if all(31 < c < 127 for c in s) else None


def load_events() -> list[dict]:
    ch = next(c for c in read_xfbin(PARAM.read_bytes()) if c.name == "chronologyParam")
    d = ch.data
    n = struct.unpack_from("<I", d, 8)[0]
    out = []
    for k in range(n):
        b = 0x10 + 192 * k

        def s(o):
            q = struct.unpack_from("<Q", d, b + o)[0]
            return _cstr(d, b + o + q) if 0 < q < len(d) else None
        chapter, slot, variant, kind = struct.unpack_from("<4i", d, b + 0x0c)
        out.append({"id": s(0x04), "chapter": chapter, "slot": slot, "variant": variant, "kind": kind,
                    "chara": s(0x1c), "title_id": s(0x24)})
    return out


def title_of(rows, ev) -> str:
    hit = text.search(rows, ev["title_id"], 1) if ev["title_id"] else []
    if not hit:
        return ""
    first, second = hit[0].get("title") or "", hit[0].get("text") or ""
    use_first = ev["chapter"] < 2 or ev["chapter"] == 14
    return (first if use_first else second) or first or second


# Section names shown on the jump bar, by board chapter (live-verified: 0, 1, 2, 3).
# 13/14 are not identified yet and render without a name.
SECTIONS = ["Boyhood Section", "Shippuden - First Half", "Prologue: Nine Tails Attacks",
            "Chapter 1: The Five Kage Summit", "Chapter 2: Team 7 Assembles", "Chapter 3: Two Jinchuriki",
            "Chapter 4: The Birth of Naruto", "Chapter 5: Plotting Behind the Scenes",
            "Chapter 6: The Outbreak of War", "Chapter 7: Mortal Combat on the Coast", "Chapter 8: Two Suns",
            "Chapter 9: Fight of the Kage", "Final Chapter: The Way to Peace"]
TITLE_SCALE, SECTION_SCALE, COUNT_SCALE = 0.712, 0.851, 0.642   # fitted to the live captures (pixel diff)
SECTION_MAX_W = 410                                             # jump-bar text width limit (fitted)
LINE_H = 26                                                     # title line spacing (live)
GAZO_SCALE, GAZOWAKU_SCALE = 0.676, 1.247   # live frame 167x92 px
DIM = 0.5                                   # unselected icon/image RGB factor


def wrap(font, s: str, width: float, scale: float) -> list[str]:
    lines, cur = [], ""
    for word in s.split():
        cand = f"{cur} {word}".strip()
        if cur and font.measure(cand)[0] * scale > width:
            lines.append(cur)
            cur = word
        else:
            cur = cand
    return lines + ([cur] if cur else [])


def chapter_scroll(sc, chapter: int) -> float:
    board = sc.dummy_matrices("nnp_base00_in", sc.anms["nnp_base00_in"]["frames"] - 1)
    x0 = float(board[f"dummy_pos_{chapter:02d}_000"][0][0, 3])
    return max(0.0, x0 - 180)


def build(scroll: float, select: int, locked_after: int | None, completed: int | None = None,
          t: int = 0, pen_t: int = 0, t_right: int | None = None, glow_t: int = 15) -> dict:
    """Loop phases (frames): t = left scroll arrow, t_right = right arrow (default t + 5; the arrows loop
    independently, live offsets 5 and 16), pen_t = pen marker (restarts when the selection moves),
    glow_t = selected plate glow (15 = full brightness)."""
    t_right = t + 5 if t_right is None else t_right
    A = compose.Assets(lambda f: str(DR / f) if not f.startswith("/") else f)
    sc = A.scene(BASE)
    font = A.font(FONT)
    rows = text.load(config.assets_root(), "storm3hd")
    msg = lambda q: (text.search(rows, q, 1) or [{"text": ""}])[0]["text"]  # noqa: E731
    board = sc.dummy_matrices("nnp_base00_in", sc.anms["nnp_base00_in"]["frames"] - 1)
    inst = {}
    for c in sc.anms["nnp_base00_in"]["clumps"]:
        if c["clump"]:
            name, ref = c["clump"]
            if ref[0] == "nuccChunkClump" and ref[2] in sc.clumps:
                inst[name] = ref[2]
    strips = ("nnp_base00_bg_bg", "nnp_base00_bg_greenline", "nnp_base00_bg_yogosi", "nnp_base00_bg_centerline")
    # outside the paper the start-menu background stays visible, darkened (live: x0.30 -> overlay ~72 % near-black)
    layers = [{"name": "startmenu_bg", "file": ADV_CMN, "clump": "adv_start_menu_bg", "anm": "adv_start_menu_bg_in",
               "frame": 16, "at": [0, 0]},
              {"name": "startmenu_dim", "rect": [0, 0, 1280, 720], "color": "#010103b8"}]
    layers += [{"name": n, "file": BASE, "clump": n, "at": [-scroll, 0]} for n in strips]
    lo, hi = scroll - 1200, scroll + 1280 + 1200
    for name, (m, op) in sorted(board.items(), key=lambda kv: float(kv[1][0][2, 3]), reverse=True):
        x, y = float(m[0, 3]), float(m[1, 3])
        clump = inst.get(name)
        if not clump or "dummy_pos" in name or clump in strips or not (lo <= x <= hi):
            continue
        sx, sy = float(np.linalg.norm(m[:3, 0])), float(np.linalg.norm(m[:3, 1]))   # instance scale (konohaiwa 1.7)
        layers.append({"name": name, "file": BASE, "clump": clump, "at": [x - scroll, y], "opacity": op, "scale": sx})
    events = load_events()
    sel_dot = None
    for ev in events:
        i = int(ev["id"].rsplit("_", 1)[1])   # CHRONOLOGY_ID number (the table skips some ids)
        key = f"dummy_pos_{ev['chapter']:02d}_{ev['slot']:03d}"
        if key not in board:
            continue
        px, py = float(board[key][0][0, 3]) - scroll, float(board[key][0][1, 3])
        if not (-400 <= px <= 1680):
            continue
        v, kind = ev["variant"], ev["kind"]
        colour = 0 if kind == 0 else 1 if kind == 1 else 2
        locked = locked_after is not None and i > locked_after
        selected = i == select
        sub = {k: (float(m[0, 3]), float(m[1, 3]), float(m[0, 0])) for k, (m, _o)
               in sc.dummy_matrices(f"nnp_base00_line_{VARIANTS[v]}", 0).items()}
        at = lambda k, dx=0.0, dy=0.0: [px + sub[k][0] + dx, py + sub[k][1] + dy]  # noqa: E731
        if v in (6, 9):   # boss branch point: "Boss" bubble at the dot
            layers.append({"name": f"ev{i:03d}_boss", "file": BASE, "clump": "nnp_base00_fukidasii",   # sic: the game names it fukidasii
                           "at": [px + 0.7, py - 24.6], "scale": 0.9})
            layers.append({"name": f"ev{i:03d}_boss_text", "text": msg("chronologicaltable_system_034"), "game_font": FONT,
                           "at": [px - 1.5, py - 27.2], "anchor": "mm", "scale": 0.6, "color": "#c02020"})
        # unselected plates use the _dark variant (live: about half brightness); gray has none
        fude = ("nnp_base00_fudegray" if locked or colour == 3 else
                f"nnp_base00_fude{COLOURS[colour]}" + ("" if selected else "_dark"))
        if selected and not locked and colour < 3:
            # selected plate: nnp_base00_fude<colour>_eff_loop adds an additive copy whose opacity pulses
            # 0 -> 1 -> 0 over 30 frames. One layout layer, so the glow adds onto the plate.
            layers.append({"name": f"ev{i:03d}_fude", "file": BASE, "layout": f"nnp_base00_fude{COLOURS[colour]}_eff_loop",
                           "frame": glow_t % 30, "at": at("dummy_nnp_fude")})
        else:
            layers.append({"name": f"ev{i:03d}_fude", "file": BASE, "clump": fude, "at": at("dummy_nnp_fude")})
        # live: every line is black; the selected event's line is drawn in its colour instead
        line_anm = LINE_ANM.get((v, colour))
        coloured = selected and line_anm and not locked
        if not coloured:
            layers.append({"name": f"ev{i:03d}_line", "file": BASE, "clump": "nnp_base00_line_black_" + VARIANTS[v], "at": [px, py]})
        if coloured:
            # nnp_line_<colour>_<variant> (15 frames) poses the line clump's two bones, the line and its dot
            # ("maru"); end pose
            layers.append({"name": f"ev{i:03d}_colour", "file": BASE,
                           "clump": line_anm.replace("nnp_line_", "nnp_base00_line_").replace("_goketuonly", "_goketu"),
                           "anm": line_anm, "frame": 14, "at": [px, py]})
        if kind == 0:   # story event: scene image in a teal frame, no checkbox
            if ev["chara"] and ev["chara"].isdigit():
                # image first, then the teal frame on top (its middle is transparent); live frame ~166 px wide
                tex = f"nnp_event_{int(ev['chara']):02d}"
                # unselected scene images are darkened like the battle icons
                layers.append({"name": f"ev{i:03d}_gazo", "file": ICONS, "texture": tex, "at": at("dummy_nnp_gazo", 0, 0.5),
                               "scale": GAZO_SCALE, **({} if selected else {"layer_tint": DIM})})
                layers.append({"name": f"ev{i:03d}_gazowaku", "file": BASE, "clump": "nnp_base00_gazoicon",
                               "at": at("dummy_nnp_gazo", 0, 0), "scale": GAZOWAKU_SCALE})
        else:
            if ev["chara"]:   # 360x152 icon on the 240x100 nnp_icon_chara quad; unselected = 50 % brightness
                # unselected: RGB x0.5 (SetTextureActive)
                layers.append({"name": f"ev{i:03d}_chara", "file": ICONS, "texture": f"nnp_icon_battle_{ev['chara']}",
                               "at": at("dummy_nnp_chara", 0, 1), "scale": 240 / 360,
                               **({} if selected else {"layer_tint": DIM})})
            layers.append({"name": f"ev{i:03d}_vs", "file": BASE, "clump": "nnp_base00_vs", "at": at("dummy_nnp_vs"),
                           "scale": 1.0})   # live: unscaled (the dummy's 0.8 does not apply)
            checked = completed is None or i <= completed     # nnp_base00_checkbox anm: frame 1 = checked (UV +0.063)
            layers.append({"name": f"ev{i:03d}_check", "file": BASE, "clump": "nnp_base00_checkbox",
                           "anm": "nnp_base00_checkbox", "frame": 1 if checked else 0,
                           "at": at("dummy_nnp_staron"), "scale": sub["dummy_nnp_staron"][2]})   # dummy scale as-is (fit: 1.01)
            if kind in (2, 3):   # Legend (goketu) / Hero (eiyu) badge
                badge = "nnp_window00_sf00_dcstext_goketu" if kind == 2 else "nnp_window00_sf00_dcstext_eiyu"
                layers.append({"name": f"ev{i:03d}_dcs", "file": TEXTS, "clump": badge, "at": at("dummy_nnp_dcs"),
                               "scale": sub["dummy_nnp_dcs"][2]})
        title = title_of(rows, ev).replace("\n", " ")
        if title:
            tx, ty, _ = sub["text_nnp_subtitle"]
            left, top = px + tx - 100, py + ty - 35          # 200 x 70 text box, text top-left aligned
            for k, ln in enumerate(wrap(font, title, 200, TITLE_SCALE)[:2]):
                layers.append({"name": f"ev{i:03d}_title{k}", "text": ln, "game_font": FONT,
                               "at": [left + 0.5, top + 9 + LINE_H * k], "anchor": "lm", "scale": TITLE_SCALE,
                               "color": "#9a9a9a" if locked else "#ffffff", "shadow": True})   # live: dark drop shadow
        if selected:
            sel_dot = (px, py, ev)
    # the selected coloured line sits above every branch line (live c2: the Hero branch's black line shares
    # the Legend branch's dot and must not cover it)
    col = [k for k, L in enumerate(layers) if L["name"].endswith("_colour")]
    if col:
        last_line = max(k for k, L in enumerate(layers) if L["name"].endswith("_line"))
        if last_line > col[0]:
            layers.insert(last_line, layers.pop(col[0]))
    if sel_dot:   # brush pen marker resting on the selected dot (nnp_base00_knimarker_loop)
        layers.append({"name": "pen", "file": BASE, "clump": "nnp_base00_knimarker", "anm": "nnp_base00_knimarker_loop",
                       "frame": pen_t % 25, "at": [sel_dot[0], sel_dot[1]]})
    hud = sc.dummy_matrices("nnp_kotei00_in", 0)
    hx = lambda k: [float(hud[k][0][0, 3]), float(hud[k][0][1, 3])]  # noqa: E731
    # instance names (xcmn_scrollhelp001/002 = the side shades: the help-bar gradient turned 90 deg and
    # stretched x26 at both screen edges; xcmn_scrollhelp00 = the bar behind the top help text) map explicitly
    layers.append({"name": "hud", "file": BASE, "layout": "nnp_kotei00_in", "with": ["data/ui/cmn/xcmn00.xfbin"],
                   "map": {"xcmn_scrollhelp00": "xcmn_scrollhelp00", "xcmn_scrollhelp001": "xcmn_scrollhelp00",
                           "xcmn_scrollhelp002": "xcmn_scrollhelp00",
                           # these two are bones of their own clumps: posed below via anm (layout would
                           # apply the bone transform twice)
                           "nnp_base00_firebar": "-", "nnp_base00_jumpbar": "-"}})
    for c in ("nnp_base00_jumpbar", "nnp_base00_firebar"):
        layers.append({"name": f"hud_{c[11:]}", "file": BASE, "clump": c, "anm": "nnp_kotei00_in", "frame": 0, "at": [0, 0]})
    layers.append({"name": "hud_title", "file": ADV_TEXT, "clump": "adv_start_menu_nenpyo",
                   "at": hx("dummy_kotei00_title")})   # coord euler (180, 0, -10) gives the tilt
    chapter = sel_dot[2]["chapter"] if sel_dot else 0
    if chapter < len(SECTIONS):
        name = SECTIONS[chapter]   # long names shrink to the bar (live: 422 px name drawn x0.97)
        sscale = SECTION_SCALE * min(1.0, SECTION_MAX_W / font.measure(name, SECTION_SCALE)[0])
        layers.append({"name": "hud_section", "text": name, "game_font": FONT, "anchor": "mm",
                       "at": [hx("text_kotei00_jumpbar")[0] + 1, hx("text_kotei00_jumpbar")[1] - 2], "scale": sscale, "color": "#000000"})
    for k, ln in enumerate(msg("chronologicaltable_system_001").split("\n")):   # left-aligned (live x 673)
        layers.append({"name": f"hud_help{k}", "text": ln, "game_font": FONT, "anchor": "lm",
                       "at": [672.5 + k, 48.5 + 29 * k], "scale": SECTION_SCALE, "color": "#ffffff"})
    for nm, dummy, crop in (("hud_lb", "dummy_kotei00_jumpbar_l1", [4, 100, 102, 62]),
                            ("hud_rb", "dummy_kotei00_jumpbar_r1", [111, 100, 102, 62])):
        layers.append({"name": nm, "file": BTN, "texture": "cmn_button00", "crop": crop, "scale": 0.295,
                       "at": [hx(dummy)[0] + 3, hx(dummy)[1] - 1]})   # fitted to the live capture
    done = len(events) if completed is None else completed + 1
    layers.append({"name": "hud_count", "text": f"{msg('chronologicaltable_system_033')} {done}/{len(events)}",
                   "game_font": FONT, "anchor": "lm", "at": [874, 600], "scale": COUNT_SCALE, "color": "#ffffff"})
    if scroll > 0:
        layers.append({"name": "hud_cursor_l", "file": BASE, "clump": "nnp_base00_cursor", "anm": "nnp_base00_cursor_loop",
                       "frame": t % 30, "attach": {"anm": "nnp_kotei00_in", "dummy": "dummy_kotei00_cursor_l", "frame": -(t % 30)}})
    # the right dummy is rotated 180 deg about Y: a mirror image, not a 180 deg turn
    layers.append({"name": "hud_cursor_r", "file": BASE, "clump": "nnp_base00_cursor", "anm": "nnp_base00_cursor_loop",
                   "frame": t_right % 30, "attach": {"anm": "nnp_kotei00_in", "dummy": "dummy_kotei00_cursor_r",
                                                    "frame": -(t_right % 30)}})
    layers += [{"name": "keyhelp_bar", "rect": [810, 629, 470, 42], "color": "#000000a8", "fade": [80, 0]},
               {"name": "key_a", "file": BTN, "texture": "cmn_button00", "crop": [96, 0, 100, 100], "scale": 0.338, "at": [948, 652]},
               {"name": "key_a_label", "text": msg("MSG_Confirm") or "Confirm", "game_font": FONT, "scale": 0.842, "at": [960, 649],
                "anchor": "lm", "color": "#ffffff"},
               {"name": "key_b", "file": BTN, "texture": "cmn_button00", "crop": [0, 0, 100, 100], "scale": 0.338, "at": [1110, 652]},
               {"name": "key_b_label", "text": msg("MSG_Back") or "Back", "game_font": FONT, "scale": 0.867, "at": [1123, 648],
                "anchor": "lm", "color": "#ffffff"}]
    return {"game": "s3", "title": "Storm 3 HD Ninja World Timeline", "background": "#000000", "layers": layers}


WINDOW = "data/ui/nnp/nnp_window00.xfbin"


def load_outlines() -> dict:
    """OUT_LINE_ID -> (message id, card number); chronologyOutLineParam, 24-byte records."""
    ch = next(c for c in read_xfbin(PARAM.read_bytes()) if c.name == "chronologyOutLineParam")
    d = ch.data
    out = {}
    for k in range(struct.unpack_from("<I", d, 8)[0]):
        b = 0x10 + 24 * k
        oid = _cstr(d, b + 4 + struct.unpack_from("<Q", d, b + 4)[0])
        mid = _cstr(d, b + 0xc + struct.unpack_from("<Q", d, b + 0xc)[0])
        out[oid] = (mid, struct.unpack_from("<i", d, b + 0x14)[0])
    return out


def build_window(event_id: int, board: dict | None = None) -> dict:
    """Detail window (A on an event), Summary tab. ccUiChronologyOutLineWindow loads the scene
    image from data/ui/image/card_l/card%04d.xfbin (card number from chronologyOutLineParam)."""
    A = compose.Assets(lambda f: str(DR / f) if not f.startswith("/") else f)
    rows = text.load(config.assets_root(), "storm3hd")
    msg = lambda q: (text.search(rows, q, 1) or [{"text": "", "title": ""}])[0]  # noqa: E731
    ev = next(e for e in load_events() if int(e["id"].rsplit("_", 1)[1]) == event_id)
    outline_id = ev["title_id"].replace("main2_outline_", "OUT_LINE_ID_") if ev["title_id"] else None
    mid, card = load_outlines().get(outline_id, (ev["title_id"], None))
    m = msg(mid) if mid else {"title": "", "text": ""}
    # the window brings its own key help (Start Battle / Back): drop the board's
    layers = ([L for L in board["layers"] if not L["name"].startswith(("key_a", "key_b"))] if board
              else [{"name": "bg", "rect": [0, 0, 1280, 720], "color": "#1c1812"}])
    tabu = A.scene(WINDOW).dummy_matrices("nnp_window00_tabu00", 5)
    tab_at = lambda k: [float(tabu[k][0][0, 3]), float(tabu[k][0][1, 3])]  # noqa: E731  (dummy scale 0.7 not applied, live)
    layers += [{"name": "win_dim", "rect": [0, 0, 1280, 720], "color": "#000000b3"},
               {"name": "win_shadow", "file": WINDOW, "clump": "nnp_window00_sotowaku_shadow", "anm": "nnp_window00_sotowaku00",
                "frame": 0, "at": [0, 0]},
               # outer frame posed by nnp_window00_sotowaku00 (its own coord is 9 px off), free-battle variant
               {"name": "win_frame", "file": WINDOW, "clump": "nnp_window00_sotowaku_free", "anm": "nnp_window00_sotowaku00",
                "frame": 0, "at": [0, 0]},
               # tabs at nnp_window00_tabu00's slot dummies (end pose, frame 5): behind the inner panel
               # (live: the panel's top border runs under the tab heads); selected Summary tab in front
               {"name": "win_tab2", "file": WINDOW, "clump": "nnp_window00_tab_battle1", "at": tab_at("dummy_nnp_tabu2")},
               {"name": "win_tab1", "file": WINDOW, "clump": "nnp_window00_tab1_arasuji", "at": tab_at("dummy_nnp_tabu1")},
               {"name": "win_panel", "file": WINDOW, "clump": "nnp_window00_utiwaku", "anm": "nnp_window00_tabu00",
                "frame": 5, "at": [0, 0]},
               {"name": "win_kumo", "file": WINDOW, "clump": "nnp_window00_kumo", "anm": "nnp_window00_tabu00",
                "frame": 5, "at": [0, 0]},
               ]
    title = m.get("title") or ""
    layers.append({"name": "win_title", "text": title, "game_font": FONT, "at": [639.8, 114], "anchor": "mm",
                   "scale": 0.932, "color": "#ffffff", "shadow": True})
    layers.append({"name": "win_summary", "text": msg("chronologicaltable_system_002")["text"] and "Summary",
                   "game_font": FONT, "at": [265, 227], "anchor": "lm", "scale": 0.79, "color": "#503d16"})
    for k, ln in enumerate((m.get("text") or "").split("\n")):
        layers.append({"name": f"win_text{k}", "text": ln, "game_font": FONT, "at": [246, 266 + 24 * k],
                       "anchor": "lm", "scale": 0.639, "color": "#503d16"})
    if card:
        cf = f"data/ui/image/card_l/card{card:04d}.xfbin"
        layers.append({"name": "win_card", "file": cf, "texture": f"card{card:04d}", "at": [871, 438], "scale": 0.556})
    # uzu (title swirl) and gazofuti (the image's torn-paper border) are bones of clump nnp_window00, posed by
    # nnp_window00_arasuji00; hide the clump's other parts
    keep = {"nnp_window00_uzu", "nnp_window00_gazofuti"}
    hide = {mr[2]: 0.0 for mr in A.scene(WINDOW).clumps["nnp_window00"].models if mr and mr[2] not in keep}
    card_i = next((k for k, L in enumerate(layers) if L["name"] == "win_card"), len(layers))
    layers.insert(card_i, {"name": "win_card_shadow", "file": WINDOW, "clump": "nnp_window00_sotowaku_shadow",
                           "anm": "nnp_window00_arasuji00", "frame": 0, "at": [0, 0]})
    layers.insert(card_i + 2, {"name": "win_arasuji", "file": WINDOW, "clump": "nnp_window00", "anm": "nnp_window00_arasuji00",
                           "frame": 0, "at": [0, 0], "model_opacity": hide})
    # LB / RB on the tab row (dummy_nnp_tabu_l1 / _r1, scale 0.7)
    for nm, dummy, crop, dx in (("win_lb", "dummy_nnp_tabu_l1", [4, 100, 102, 62], 4),
                                ("win_rb", "dummy_nnp_tabu_r1", [111, 100, 102, 62], 1)):
        x, y = tab_at(dummy)
        layers.append({"name": nm, "file": BTN, "texture": "cmn_button00", "crop": crop, "scale": 0.295,
                       "at": [x + dx, y - 2]})   # fitted to the live capture
    layers += [{"name": "key_a", "file": BTN, "texture": "cmn_button00", "crop": [96, 0, 100, 100], "scale": 0.338, "at": [905, 652]},
               {"name": "key_a_label", "text": "Start Battle", "game_font": FONT, "scale": 0.82, "at": [917, 648],
                "anchor": "lm", "color": "#ffffff"},
               {"name": "key_b", "file": BTN, "texture": "cmn_button00", "crop": [0, 0, 100, 100], "scale": 0.338, "at": [1110, 652]},
               {"name": "key_b_label", "text": "Back", "game_font": FONT, "scale": 0.82, "at": [1124, 648],
                "anchor": "lm", "color": "#ffffff"}]
    return {"game": "s3", "title": "Storm 3 HD Ninja World Timeline - event window", "background": "#000000", "layers": layers}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--scroll", type=float, default=None, help="board x at the screen's left edge")
    ap.add_argument("--chapter", type=int, default=0, help="scroll to this chapter's first event (x - 180)")
    ap.add_argument("--select", type=int, default=0, help="selected CHRONOLOGY_ID number")
    ap.add_argument("--locked-after", type=int, default=None, help="ids above this draw locked (gray)")
    ap.add_argument("--completed", type=int, default=None, help="last completed id (default: all)")
    ap.add_argument("--window", action="store_true", help="add the detail window for --select over the board")
    ap.add_argument("--t", type=int, default=0, help="frames since the board opened (loop phase)")
    ap.add_argument("--t-right", type=int, default=None, help="right arrow loop phase (default t + 5)")
    ap.add_argument("--glow-t", type=int, default=15, help="selected plate glow loop phase (15 = brightest)")
    ap.add_argument("--pen-t", type=int, default=0, help="frames since the selection moved (pen loop phase)")
    ap.add_argument("--out", default="s3_timeline.json")
    a = ap.parse_args()
    if a.scroll is None:
        sc = compose.Assets(lambda f: str(DR / f)).scene(BASE)
        a.scroll = chapter_scroll(sc, a.chapter)
    spec = build(a.scroll, a.select, a.locked_after, a.completed, a.t, a.pen_t, a.t_right, a.glow_t)
    if a.window:
        spec = build_window(a.select, spec)
    Path(a.out).write_text(json.dumps(spec, indent=1))
    print(f"{len(spec['layers'])} layers -> {a.out}")
