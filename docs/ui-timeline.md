# Storm 3 HD Ninja World Timeline

The Ninja World Timeline is Storm 3 HD's chronology board: Ultimate Adventure → Start Menu →
Ninja World Timeline. The recipe is `docs/ui-recipes/s3_timeline.py`. It recreates the board
(any scroll position or selection) and the event detail window from the game's own data.
`tests/test_ui_timeline.py` checks it against live captures. Captures and side-by-sides are on
fedora in `~/storm-ui/storm3hd/timeline/` (`live/`, `side_*.png`).

```text
python3 docs/ui-recipes/s3_timeline.py --chapter 3 --select 30 --out spec.json   # board
python3 docs/ui-recipes/s3_timeline.py --chapter 1 --select 10 --window --out w.json
storm-re ui_render s3 --spec spec.json
```

`--t`, `--t-right`, `--pen-t` and `--glow-t` set the phase (in frames) of the looping left arrow, right
arrow, pen marker and selected-plate glow. The two arrows loop independently (live offsets of 5 and 16 frames), and the pen loop restarts
when the selection moves.

## Where things are (NSUNS3.exe, HD)

| Piece | Source |
|---|---|
| Loader | `ccStateAdvStartMenuChronology::EnterLoad` loads `data/ui/nnp/nnp_base00` (board), `nnp_window00` (window), `nnp/LANG/nnp_text00`, `face/nnp/nnp_icon00` (icons, scene thumbnails) and `rpg/param/chronologyParam` |
| Event positions | `nnp_base00_in` anm dummies `dummy_pos_%02d_%03d` (chapter, slot) on a board about 42,000 px wide, center line y = 366 |
| Background | `nnp_base00_bg_bg` / `greenline` / `yogosi` / `centerline` strips (positioned by their own coords, so draw at `-scroll`) plus about 150 illustration instances in `nnp_base00_in` (opacity 0.4) |
| Per-event layout | `nnp_base00_line_<u1..d3,goketu,eiyu>` anm: brush plate, character icon, VS, checkbox (star dummy), DCS badge, image, 200×70 title box |
| Fixed HUD | `nnp_kotei00_in`: jump bar (section name), fire bar ("Scenes experienced n/132"), scroll arrows, title dummy |

`chronologyParam` record (192 bytes, table `chronologyParam` in `chronologyParam.xfbin`):
- +0x04 id
- +0x0c chapter, +0x10 slot
- +0x14 line variant, +0x18 kind
- +0x1c character code (for kind 0, the event image number)
- +0x24 outline message id

The ids skip numbers (025, 028, 029…), so always select events by id, not by list index.

`ccUiChronologyItemChild::Initialize` (0x216B94) and the static initializer at 0x1400b998c..0x1400b9b62 define:
- **Line variant:** 0–5 = U1 U2 U3 D1 D2 D3, 6 = GOKETU, 7 = EIYU, 8 = SINGLE (red D2), 9 = GOKETU-only.
- **Color:** kind 0 → blue (story event), kind 1 → green (free battle), kind ≥ 2 → red (boss), 3 = gray (locked). Brush plates `nnp_base00_fude{blue,green,red,gray}`.
- **Kind 0:** a scene thumbnail `nnp_event_<NN>` in a teal frame, and no checkbox.
- **Kinds 1–4:** character icon `nnp_icon_battle_<code>` (a 360×152 texture on a 240×100 quad), a VS mark and a checkbox. Kinds 2 and 3 also get the Legend/Hero badge.
- **Title:** the message's first text (that is what all four captures show).

Live behaviour the data alone doesn't give you:
- Every branch line is black. Only the selected event's line is drawn in its color, on top of its plate.
- Unselected events are darkened. Their plate is the `fude<color>_dark` clump, and their character icon
  and scene image are drawn at 50 % brightness.
- The selected plate also gets `nnp_base00_fude<color>_eff_loop`: an additive copy whose opacity pulses
  0 → 1 → 0 over 30 frames.
- The VS mark and the window tabs ignore their dummy's scale (0.8 and 0.7). Both are drawn unscaled at the
  dummy position.
- The right scroll arrow's dummy is rotated 180° about Y, so it's a mirror image of the left arrow, not
  the left arrow turned 180°.
- Long section names shrink to fit the jump bar, at about 410 px.
- The selected event's coloured line comes from the `nnp_line_<color>_<variant>` anm (end pose, frame 14).
  It poses the line clump's two bones, the line and its dot, and is drawn above every branch line.
- A brush-pen marker rests on the selected dot.
- RB/LB jump by chapter (the first dot lands at x ≈ 180–197).
- Section names: Boyhood Section, Shippuden - First Half, Prologue: Nine Tails Attacks, then Chapter 1–9 and the Final Chapter (board chapters 0–12; 13 and 14 not identified yet).

Detail window:
- `nnp_window00` places three sub-layouts: frame (`_sotowaku00`), tabs (`_tabu00`, end pose frame 5)
  and content (`_arasuji00`).
- The frame clump's own coord is 9 px off the anm pose, so pose it through the anm.
- uzu (the title swirl) and gazofuti (the image's torn border) are bones of clump `nnp_window00`.
- Tab clumps: `tab1_arasuji` (Summary, slot 1) and `tab_battle1` (battle, slot 2). The tabs sit behind
  the inner panel.
- The synopsis is the outline message's second text, keeping its own line breaks.
- The scene image is `data/ui/image/card_l/card%04d.xfbin` (`ccUiChronologyOutLineWindow::SetTexLoad`), with the card number at +0x14 of `chronologyOutLineParam` (24-byte records).

## Verification

Every element is within 2 px of the live captures: a per-layer offset fit (±3 px) finds no layer that
moves further to lower its error. Mean absolute pixel difference (0–255 per channel):

| Capture | Mean diff | Bad 8×8 blocks |
|---|---|---|
| open (chapter 0) | 4.29 | 1.5 % |
| rb (chapter 1) | 3.71 | 1.3 % |
| c2 (boss branch) | 3.86 | 1.8 % |
| c3 (story events) | 3.85 | 1.5 % |
| window | 2.64 | 1.8 % |

Recipe arguments for each capture (scroll fitted to 0.1 px; the phases are fitted too):

```text
tl_open  --scroll 0      --select 0  --t 3 --glow-t 8
tl_rb    --scroll 2650.2 --select 10 --t 6 --glow-t 14
tl_c2    --scroll 6427.2 --select 26 --t 6 --glow-t 2
tl_c3    --scroll 8225.8 --select 30 --t 9 --t-right 25 --pen-t 1 --glow-t 2
tl_win   --scroll 2650.2 --select 10 --t 6 --t-right 8 --glow-t 14 --window
```

## Known gaps

What still differs (accepted: rendering, not placement):
- **Text.** Glyphs are placed at whole pixels and the game's drop shadow differs, which leaves about 1 px
  of edge differences.
- **Window card.** Texture resampling only: the game uses mipmapped bilinear sampling.
- **Pen marker.** The kunai is lit in 3D; the renderer draws it flat.
- **Board illustration `kamejima001`.** It's scaled 0.8 × 0.7, and clump layers take a uniform scale
  (no capture includes it).

Not drawn yet: the new-icon and star states, and the battle/boss window tabs other than the
free-battle pair.

## Reusing it in Storm 4 ports

The timeline assets are standard CC2 xfbin chunks (clump/model/anm/texture), the same family
Storm 4 loads. Two routes:
1. **Native data:** ship `nnp_base00` / `nnp_window00` / `nnp_icon00` (or edited copies) and drive them from the port's runtime. Use the anm dummies above for positions, and the variant/kind/color tables for which clumps to show.
2. **Overlay:** render frames with this recipe (or its `index.html` layer export), where Storm 4 has no clump UI path.

For a different story (other ports), the inputs are a new `chronologyParam`-style table (chapter, slot, variant, kind, icon code, title/outline ids) and new event images. The board layout, colors and HUD logic carry over unchanged.
