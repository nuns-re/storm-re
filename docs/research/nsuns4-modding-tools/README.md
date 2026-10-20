# NSUNS4 community modding tools (TheLeonX): research notes

Static analysis of the two main open-source Storm 4 PC modding tools. The goal is to know exactly what they do to game data: the add-character pipeline, every param-file format they parse, and their bugs. Use these notes instead of re-reading 60k lines of C#.

Sources (cloned on the Mac at `~/Documents/GitHub/storm-story/refs/`):

| Tool | Repo | HEAD analysed |
|---|---|---|
| NSUNS4-Toolbox (a.k.a. "NSUNS4 Character Manager", WinForms) | github.com/TheLeonX/NSUNS4-Toolbox | `9c44a19` (2022-11-14) |
| NSUNS4-ModManager (WPF) | github.com/TheLeonX/NSUNS4-ModManager | `9c312db` (2023-09-04) |

Not covered: NSC-Toolbox (the Connections successor, same author), which sits beside them in `refs/`.

Analysed 2026-10-19 from source only. Nothing was run in-game. Claims carry `[V]`/`[verified]` (read from code or bundled files) or `[I]`/`[inference]`. Citations are `file:LINE`. In the format docs `TB/` means `NSUNS4-Toolbox/NSUNS4_Character_Manager/` and `MM/` means `NSUNS4-ModManager/ToolBoxCode/`. Unprefixed `Tools/…`, `Functions/…`, `Main.cs` are relative to `TB/`. In `modmanager.md`, `L123` means `NSUNS4-ModManager/MainWindow.xaml.cs:123`.

## Files

| File | Contents |
|---|---|
| [toolbox-functions.md](toolbox-functions.md) | Toolbox app, config paths and menus. Add Character / Add Costume / Export / Import character and costume, step by step. The export "mod package" format. PRM moveset file (`<code>prm.bin.xfbin`) layout, MovesetCoder, PortPRM (cross-game PL_ANM porting), prm_load (spcload). |
| [modmanager.md](modmanager.md) | ModManager end to end: UI, mod folder layout, compile flow, per-file merge rules, characode/PresetID allocation, stage-mod flow (select_stage, st_img, stagesel gfx, BGM `.ns4p` patches), ModdingAPI bundle and how output reaches the game, 20 bugs. |
| [formats-character.md](formats-character.md) | Binary formats of characode, duelPlayerParam, playerSettingParam, characterSelectParam, unlockCharaTotal, skillCustomizeParam, spSkillCustomizeParam, spTypeSupportParam, player_icon, messageInfo, awakeAura, appearanceAnm, afterAttachObject, OugiFinishParam, and how they link to define a character. |
| [formats-battle-stage-sound.md](formats-battle-stage-sound.md) | XFBIN/NUCC container (header, chunk table, pages). cmnparam, conditionprm, damageeff, damageprm, effectprm, privateCamera, battleParam (story), `prm_hit` collision, StageInfo, NUS3BANK, nuccChunkTexture/NTP3/DDS. ID cross-reference summary. |

## Add a new character: what it actually takes

Summarised from the four files (see them for citations).

**Identity keys**

1. **Characode string** (≤8 chars, e.g. `2nrt`). Its 1-based position in `spc/characode.bin.xfbin` is the numeric **characode ID**. The ModManager's bundled vanilla `characode.bin.xfbin` has 230 entries (`0xE6`), so the first added character is 231.
   - Numeric ID consumers: playerSettingParam, skillCustomizeParam, spSkillCustomizeParam, spTypeSupportParam, player_icon, appearanceAnm, OugiFinishParam, privateCamera (indexed ID−1), and the ModdingAPI files specialCondParam/partnerSlotParam (u32 at byte 0x17 of each 0x20-byte record).
   - String consumers: duelPlayerParam, awakeAura, afterAttachObject, cmnparam.
2. **duelPlayerParam** entry `<code>prm_bas` (bin path `Z:/param/player/Converter/bin/<code>prm_bas.bin`). It holds stats, assists, items, partner, awakening action, and 20 costume plus 20 awakening model slots.
3. **playerSettingParam** row per playable costume. Its CharacterID is `<code>` + 2 hex digits (`2nrt00`). PresetID is the smallest unused value, skipping `0x14` in the ModManager. `OptA` = costume slot; `OptE` references the main PresetID.
4. **unlockCharaTotal** needs an entry for the new PresetID, or the costume stays locked.
5. **characterSelectParam** (roster) row keyed by the PSP CharacterID, with (page, position, costume). A new costume gets max costume + 1 at the same slot. Adding pages also needs the max-page byte patched in `charsel.gfx`; the ModManager locates it by a 16-byte pattern.
6. **Moveset/assets**: `<code>prm.bin.xfbin` (ver0.000 PL_ANM sections, `prm_sklslot`, `prm_hit`), `<code>prm_load.bin.xfbin` (0x50-byte load entries), models/textures/sounds (`*_pl` nus3bank, renumbered from FileID 0x325 by the ModManager), messageInfo strings (keyed by CRC-32/BZIP2 of the message ID), player_icon and charicon_s.gfx icons.

**Engine side.** Characters beyond the vanilla count need the **ModdingAPI** (`d3dcompiler_47.dll` proxy). Its `essentials_expandcharacterlimit_v2` plugin ships four `.ns4p` byte patches (files named `7220C2`, `7F3EB7`, `7F4139`, `8553DB`, each `FF FF`; the names are presumably module-relative offsets [I]); skillslotexpander and MovesetPlus come with it. specialCondParam/partnerSlotParam live in `moddingapi\mods\base_game\`, not in data_win32.

**What each tool does with this**

- Toolbox **Add Character** only does characode → DPP (cloned from a base character) → PSP → roster. It tells the user to add ModdingAPI, prm_load, skillCustomizeParam and spSkillCustomizeParam by hand. Bug: the PSP suffix formatting (`maxNum < 0xF`) yields `<code>001`.
- Toolbox **Import Character** and the **ModManager** take an exported package (`<code> - MOD\<code>\{characode.txt, data_win32\…}`) and merge its *partial* param files. Each one either replaces the existing character (characode already present) or appends one, remapping characode, PresetID, effect and hit IDs. The ModManager writes merged files to `data_win32_modmanager\data` and packs them into CPKs in `moddingapi\mods\base_game` (load priorities 0x21/0x20); it never patches the exe on disk.

## Relevance to our projects

- storm-story / s3-kabuto / boss01-phases: when adding a new playable or boss character, characode + DPP + PSP + unlock + roster + skill tables is the minimum set. ModdingAPI's character-limit patches are the reference for which exe sites cap the count; cross-check `7220C2` etc. against S4 1.09 with `storm-re resolve`. The FreeBGM `.ns4p` offsets did not resolve to a meaningful table in our release/1.07 exes (see modmanager.md §4).
- Every save path rewrites the xfbin header from a template or rebuilds sizes. Several editors zero unmodelled bytes on save, so prefer our own round-trip-safe writers over re-saving through these tools.
