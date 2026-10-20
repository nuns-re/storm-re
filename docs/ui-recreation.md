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

## Storm 3 specifics

- Pause = `ccUiAppSelectWindow` over `data/ui/duel/duel_cmn00.xfbin` with the window
  prefix `duel_window00` (anms `_inout` / `_loop`; `dummy_%s_inout` is played forward
  to open and backward to close). Items per mode come from
  `ccUiPauseMenu<Mode>` (free battle: vtables at 0x1408c7ec0.., labels
  `battlestartmenu_011/013/002/007/006`, `MSG_ReturnToModeSel`).
- The generic select-window row layout (`source\ui\ccUiSelectWindow.cpp`) is
  not traced yet, and no live S3 pause capture exists. Treat S3 compositions as
  unverified until one is taken.

## Live capture (Storm 1)

The storm1-online dinput8 has a test pipe (`[test] input_pipe=1`, `ignore_physical=1`,
`[input] block_physical=1`): `\\.\pipe\s1o-<pid>` accepts `pad <side> <hex>`
(START 0x8, A 0x4000, B 0x2000, Up 0x10, Down 0x40) and `screenshot <path>`
(in-process BMP). Do **not** enable `[determinism]` for UI captures: its
`afterInputPoll` rewrites the battle pad records every tick, so START never
reaches `ccGameDuel::CallStartMenu`. Use short presses (about 0.1 s), because
held input auto-repeats in menus. The mode-select screen saves on START, so
avoid it there.

## Recipes

`docs/ui-recipes/s1_pause.py` writes the Storm 1 1P-vs-COM pause spec.
`tests/test_ui.py` checks the spec against the live capture's geometry: window
x 277..1000, y 223..496, rows 44 px apart.
