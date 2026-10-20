# Recreating Storm 1/2/3 UI elements

`storm-re ui_*` turns a request like "Storm 1's pause menu" into a rendered
replica (PNG + HTML + layout JSON) built from the game's own textures, sprites,
3D UI scenes, fonts and text. Code under `src/storm_re/ui/`.

## Workflow

1. **Find**: `storm-re ui_find s1 "pause menu"` (MCP `storm_ui_find`).
   It returns UI xfbins ranked by chunk-name hits (rare query tokens weigh more,
   per-language copies collapse), code classes (CamelCase of the query), exe
   strings, xfbin path strings with the functions that load them (FUN_ names
   resolved to storm-re symbols), and matching in-game text.
   Build the index once with `storm-re ui_index` (about 12 s, all games).
2. **Read the code that composes it.** The assets carry the pieces. The
   layout lives in the class that draws them (item list, spacing, colors,
   which sprite is the highlight). Use `storm_explain` / `decomp` on the
   classes `ui_find` names.
3. **Look at the pieces**: `storm-re ui_render s1 <xfbin>` writes a contact
   sheet of every sprite (S1) or clump/model (S2+). `ui_dump` prints decoded
   chunks as JSON, and `ui_text` resolves labels.
4. **Compose**: write a spec (layers of sprites, clumps, anm layouts,
   game-font text, rects, images) and run `storm-re ui_render s1 --spec spec.json`.
   Outputs go to `~/storm-ui/<game>/<name>/`: `screen.png`, `layers/*.png`,
   `index.html` (absolutely positioned layers, text as real HTML) and
   `layout.json`. Add `--frames N` for an `anim.gif` of anm-driven layers.
5. **Verify against the live game** when possible. Use a test copy, the s1o input
   pipe, and in-process screenshots (see "Live capture" below). Then measure and
   fix the recipe.

## Formats (big-endian unless noted)

| Chunk | Decoder | Source of truth |
|---|---|---|
| table, pages, references | `ui/xfbin.py` | header u32 @0x10 undercounts when "extra" references exist; anm targets index the page's (name, map) references |
| `nuccChunkTexture` (NTP3) | `ui/texture.py` | DXT1/3/5 + raw formats via a DDS header |
| `nuccChunkSprite` | `ui/sprite.py` | NSUNS1 `nuccChunkSprite::Parse` 0x4FE660, `_DrawType2` 0x4AF7F0 |
| `nuccChunkSpriteAnm` | `ui/sprite.py` | `nuccChunkSpriteAnm::Parse` 0x4FEC70, `nuccSpriteAnm::Animate` 0x4B7390 |
| `nuccChunkFont` (NFH) | `ui/font.py` | `nuccChunkFont::Parse` 0x509370; width rule from `nuccFont2::GetStringWidthAndHeightCore` 0x4ADDF0 |
| Coord / Clump / Model (NUD) / Material | `ui/scene.py` | MIT xfbin_lib layouts, checked on S3 HD `duel_cmn00.xfbin` |
| `nuccChunkAnm`, `nuccChunkCamera` | `ui/scene.py` | community anm notes; curve formats 5–29 |
| messageInfo (S2/S3), message.bin (S1) | `ui/text.py` | key = CRC-32/BZIP2 of the message id, stored LE |

Sprite part (28 bytes): u32 ARGB, u8 pattern count, u8 dummy count, u8, u8 texture
ref, u16 uv w, u16 uv h, s16 pivot x/y, u16 vertex index ×4, u32 flags (bits 8/10 =
hidden, bits 11–12 = blend). Quad corners: v0=(u,v) v1=(u+w,v) v2=(u,v+h).
Screen space is 1280×720 with y pointing down. Sprites authored as screen layouts
(e.g. `xbattle_strmenu_itembase`) carry absolute coordinates.

S2/S3 UI scenes are authored in screen pixels. Clump coords carry the −180° X flip,
camera2d sits at (640, 360, −320) with fov 45, and the renderer projects
orthographically (`camera: "perspective"` is available).

## Storm 1 specifics

- **Sprite registry**: `ccDispSprite::Create(i)` (0x19F838) and `ccDispFont::Create(i)`
  (0x19F5B4) index a table of {xfbin path, chunk name} at **0x14065fb30**
  (16-byte entries). For example #30 = `cmn/PLAT/cmn.xfbin | xcmn_choicebar00`. A
  second table at 0x140661020 holds other entries; do not confuse the two.
- **`ccStartMenuObj`** (pause and other small menus): parchment window
  `xwindow_han01`, text in `xfgame_cmn` at RGB 0.1 (selected: about (160, 40, 40)
  measured; the 0.6 constant is its red), the `xcmn_choicebar00` swirl marker behind the selected row, sized
  `max(208, w + 92)`, and a help strip 800 wide. Constants live at
  0x1407cdd48..0x1407cdd9c.
- **Menu text width** is about glyph advance × 0.89 (measured; the engine sums
  size × scale + spacing per character).
- `PLAT` in exe paths = `WIN64`; `LANG` = `eng` / `fre` / …

## Storm 2 specifics

- Pause = `ccScenePauseDuel::Activated` (0x140468D58) → `ccUiSelectWindowNS2`
  ("pausemenu"). There is no chunk named "pause": the window is the 2D sprite
  `xwindow_han01` and the marker `xcmn_choicebar00`, both in `data/ui/cmn/cmn.xfbin`
  (`CreateUiObject` 0x14050FFBC), text in `xfgame_cmn`. `ccScenePauseDuel::Initialize`
  draws the captured battle frame through `xbattle_back` (`data/ui/duel/battlecmn.xfbin`).
- Free-battle items: table 0x1408405B0 of {label, help, result}
  (`FUN_140469dc0`): `battlestartmenu_053/055/025/048/046/021`, helps
  `054/056/027/019/076/061`.
- Layout (`CtrlDesign` 0x14051073C, `Initialize` 0x140510C28): centre
  (screen_w/2, 350); W = max(250, widest item) + 180 (+100 instead of +180 with a
  title); H = n·fh + (n−1)·12 + 80; text top = cy + 40 − H/2; marker at
  (cx + 15, top + (fh + 12)·sel + 15), width max(170, item width + 120).
- Measured: item widths use the font at 0.9 (445 px advance → 400, W = 580
  exactly), glyphs draw at about 0.93, fh = 25. The sprite needs W + 12 to show
  the parchment at x 354..925. Selected text is dark red (≈ #6e1a0e) with a drop
  shadow; normal text black. The help line draws at native glyph scale (y 574);
  the backdrop is the frame under a grey veil (×0.46 + 108) with the 3D scene
  blurred (the HUD is not; the recipe does not blur).

- **S2 menus are anm instances.** `ccUi*` objects load "file + anm name": the anm poses a
  subset of a shared clump's models (xcmn_index_exp = one model of xcmn_index). Compose with
  `{"file", "anm_object": name | [names], "frame", "at", "scale", "rot", "with": [extra xfbins]}`
  (a list draws several anms of one clump in a single depth sort: xcmn_index + xcmn_index_exp keep the
  help band behind the sun); material entries (anm format 4, curves 0/1 = UV offset, 8..11 = colour) step
  atlases such as `adv_face` (face icon = anm frame) and `hkg_chapter` (chapter title = frame). Clump layers
  also take `"anm"` + `"frame"` for bone poses and material state.
- **anm bones are coord chunks, not display names.** Two coords can share a display name (xcmn_index:
  the sun ring hed02 and the flash hed07 are both "xcmn_indexhed02"); keying by name drew the ring at the
  flash's opacity 0. The anm `parents` table can also re-parent bones (the ring hangs under the sun disc);
  `anm_object` folds those links into the child's local matrix.
- **anm quaternions are 3ds Max quaternions** and turn the other way: `entry_state` conjugates them
  (kibaku_fuda: rest euler z −90.26°, anm key z +0.7087 / w 0.7055). Recipe `rot` values tuned on the old
  sign flip by 180° (xcmn_arrow_a/b).
- **Sprite part colours multiply the texture** (`xcmn_button_bar` parts are 0xB4000000: black at 70 %).
  `"part_scale": {part: [sx, sy, px, py]}` scales one part about a pivot, as `ccUiKeyHelpNS2` stretches its
  bar's gradient part.
- **Text `"filter": "bilinear"`** samples each glyph quad from the atlas with plain bilinear filtering
  (the GPU path) instead of an area-filtered downscale of the whole string; same box and placement.
- **Retry Main Battle** (Hokage's Room → "Challenge Main Battle Again", `ccSceneMissionSelect` →
  `ccMenuMissionSelect`): recipe `docs/ui-recipes/s2_main_battle_retry.py MODE [chapter] [row]` with
  modes `chapters`, `battles`, `confirm`, `details`. Battle table 0x1407FD1B0 (49 × {MISSION_SLCT_nn,
  BATTLE_MAIN_nnn, number, chapter, boss}); battleParam in `data/rpg/rpgCommonParam.xfbin` (record 0x178:
  stage +0x18, ryo/SP +0x1c/+0x20, items +0x24/+0x2c with counts +0x44/+0x48, pc +0x9c/+0xa4, enemy
  +0xfc/+0x104, supports +0xdc/+0x13c, battle conditions +0x50..0x60, bonus +0x68..0x78); condition texts
  from `duelSettingParam` (id → `battlecondition_NNN`, own "\\n" breaks, `<color rrggbbaa>` spans drawn as
  separate runs); item names from ItemInfo (id → `c_adv_NNN` title), item icons from table 0x14098A010
  (`docs/ui-recipes/data/s2_item_icons.json`); face cell from table 0x14084CAA0.
  Traced: list rows (`ccUiMissionBattleSelect` FUN_1404f355c / FUN_1404f3bc4: bonus stars at dmy_hkg_star
  +16 / +8,+24, lit when cleared; adv_new at dmy_new; boss star), background panels attached with the
  dummy's whole matrix (`hkg_bgp_base` "matrix" mode), the scroll bar (cmn sprites scrollbar00/01, length
  380), key help (`ccUiKeyHelpNS2::Ctrl` 0x1404E4E98: X0/Y0 1280/644, items leftwards from X0 − 100, bar
  `xcmn_button_bar` gradient × total/300, minimum 470), the help line's plate `xcmn_scrollhelp00`
  (`ccUiScrollFontNS2`), the details window (`FUN_1404f1440`: `adv_mark_lead` at the player plate's
  dmy_pc_icon, `hkg_bns_cond` rows at dmy_cond_txt − 70; no dimming; the list's conditions window stays
  drawn underneath). Measured: text scales and 1–3 px nudges (`NUDGE` table), crest opacities (0.25 list,
  0.1 details), scroll knob geometry, loop phases of the live captures (hkg_bg_obj 196, adv_new, kunai).
  Save-dependent state (NEW marks, cleared bonus stars) is read off the captures for chapter 1 only.
  Mean |live − recreation| per pixel: chapter select 3.2, battle list 3.4 / 3.2, details 2.7, prompt 2.7
  (from 11–21). Residual: glyph antialiasing, the emblem's additive-glow overlap, animated petals.
  Live captures stay outside the repo (`~/storm-ui/s2/main_battle_retry/`).

## Storm 3 specifics

- Pause = `ccUiAppSelectWindow` over `data/ui/duel/duel_cmn00.xfbin` with the window
  prefix `duel_window00` (anms `_inout` / `_loop`; `dummy_%s_inout` is played forward
  to open and backward to close). Items per mode come from
  `ccUiPauseMenu<Mode>` (free battle: vtables at 0x1408c7ec0.., labels
  `battlestartmenu_011/013/002/007/006`, `MSG_ReturnToModeSel`; helps
  `012/014/003/001/036/038`, each stored next to its label in .rdata).
- `ccUiWindow::Initialize` (0x14073DC20) looks for `<prefix>_inout` and a
  `<prefix>` clump in the given xfbin and falls back to `xcmn_window00` in
  `data/ui/cmn/xcmn00.xfbin`. duel_cmn00 has only the `duel_window00` anms, so the
  frame is the 9-part `xcmn_window00` clump (`_lup/_up/_rup/_left/_center/_right/
  _ldown/_down/_rdown`, table 0x140B6CC10, plus `design_lup/rdown` children).
  `ccUiWindow::SetSize` (0x14073E740) keeps corners and scales edges by
  (size − fixed) / centre. Compose: clump layers take `"size": [w, h]`.
- Rows: `ccUiSelectList` (font `xfgame_cmn`, gap +0x80 = 12.0, `DrawList`
  0x140760320: selected row colour 0xff0000ff, marker `xcmn_choicebar00` clump
  from xcmn00, head/centre/tail, 9-sliced like the window).
  `ccUiAppSelectWindow` lays out in a 1280×720 virtual screen.
- Measured: glyphs at native scale, rows 40 px apart, frame = widest advance + 161
  by list height + 120 centred on (640, 360) (x 354..925, y 194..525); selected
  text (244, 0, 0); marker visible width = advance + 108; backdrop ×0.36; help line
  letter-spaced (advance ×1.07) at y 591 on a black band; key help bar y 629..671.
- The `duel_pauseplate00/01` clumps in duel_cmn00 are not part of this pause.

## Renderer notes (S2/S3)

- S2/S3 `nuccChunkFont` glyph records store bearing y as the ascent (22 for a
  capital); S1 stores 0. `BitmapFont` places glyphs on a baseline at the font's
  max ascent.
- NUD mesh `dst_factor` 1 = plain alpha blend (backgrounds, `_sdw` shadows),
  2 = additive (`*_eff` glows only). Treating 1 as additive washed decorations to white.
- Triangles of one model, and parts of one clump in the same depth layer, are
  rasterised into a shared layer by replacement and blended once; blending each
  triangle darkened the seams between a quad's triangles and between 9-slice parts.
- Sprite layers take `"pattern": n` (all parts) or `{part: n}`; rect layers take
  `"fade": [left, right]` px for the help / key-help bars.

## Live capture (Storm 1)

The storm1-online dinput8 has a test pipe (`[test] input_pipe=1`, `ignore_physical=1`,
`[input] block_physical=1`): `\\.\pipe\s1o-<pid>` accepts `pad <side> <hex>`
(START 0x8, A 0x4000, B 0x2000, Up 0x10, Down 0x40) and `screenshot <path>`
(in-process BMP). Do **not** enable `[determinism]` for UI captures: its
`afterInputPoll` rewrites the battle pad records every tick, so START never
reaches `ccGameDuel::CallStartMenu`. Use short presses (about 0.1 s), because
held input auto-repeats in menus. The mode-select screen saves on START, so
avoid it there.

## Live capture (Storm 2 / Storm 3 HD)

Use isolated copies (`F:\dev\agent-<x>`: exe + dlls copied, `data` a junction to
the Steam folder) with the perf proxies (`xinput9_1_0.dll` from storm2perf /
storm3perf). `[test] block_real_pads=1 block_keyboard=1 no_focus=1 vpads=2
private_saves=1` (the save is seeded read-only from Steam into `private_saves\`),
and `[replay] enabled=1 ui=0 auto_record=0`, `[training] enabled=0`: without the
replay module the game never calls `XInputGetState` and the virtual pad does
nothing; ui/training off keeps the pause menu stock. Drive with
`storm<N>perf.cmd` (`until_scene`, `press <pad> <hex> <ms> <gap>`, `shot x.bmp` =
in-process back buffer). XInput bits: START 0x10, A 0x1000, B 0x2000, Y 0x8000,
Down 0x2. Free Battle to a battle: S2 scenes 174 → 106 → 166 → 28; S3 14 → 19 →
23 → 347 → 22 (Y = random select). Launch only with ≥ 12 GB free commit.

## Recipes

`docs/ui-recipes/s1_pause.py` writes the Storm 1 1P-vs-COM pause spec.
`tests/test_ui.py` checks the spec against the live capture's geometry: window
x 277..1000, y 223..496, rows 44 px apart.

`docs/ui-recipes/s2_pause.py` and `s3_pause.py` write the Free Battle pause
(`[selected_row] [out.json] [background.png]`). Against the 2026-10-20 captures
the frame, all six rows and the marker land within 1–2 px for every cursor row,
as do help and key-help text. Mean absolute error inside the frame is 1.7–3.0
levels (S3) and 8.5–9.3 (S2, glyph antialiasing). `tests/test_ui.py` checks
frame edges and row tops: S2 x 354..925 y 211..488, rows from 246; S3 x 354..925
y 194..525, rows from 252, 40 apart.
