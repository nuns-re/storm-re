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

**Engine side.** Characters beyond the vanilla count need the **ModdingAPI** (`d3dcompiler_47.dll` proxy). Its `essentials_expandcharacterlimit_v2` plugin ships four `.ns4p` byte patches (files named `7220C2`, `7F3EB7`, `7F4139`, `8553DB`, each `FF FF`; the names are `.text` file offsets that patch four 1.09 characode-count immediates to 0xFFFF, see [Character limit patches](#character-limit-patches-essentials_expandcharacterlimit_v2)); skillslotexpander and MovesetPlus come with it. specialCondParam/partnerSlotParam live in `moddingapi\mods\base_game\`, not in data_win32.

**What each tool does with this**

- Toolbox **Add Character** only does characode → DPP (cloned from a base character) → PSP → roster. It tells the user to add ModdingAPI, prm_load, skillCustomizeParam and spSkillCustomizeParam by hand. Bug: the PSP suffix formatting (`maxNum < 0xF`) yields `<code>001`.
- Toolbox **Import Character** and the **ModManager** take an exported package (`<code> - MOD\<code>\{characode.txt, data_win32\…}`) and merge its *partial* param files. Each one either replaces the existing character (characode already present) or appends one, remapping characode, PresetID, effect and hit IDs. The ModManager writes merged files to `data_win32_modmanager\data` and packs them into CPKs in `moddingapi\mods\base_game` (load priorities 0x21/0x20); it never patches the exe on disk.

## Relevance to our projects

- storm-story / s3-kabuto / boss01-phases: when adding a new playable or boss character, characode + DPP + PSP + unlock + roster + skill tables is the minimum set. ModdingAPI's character-limit patches mark the exe sites that cap the count (four in 1.09, see [Character limit patches](#character-limit-patches-essentials_expandcharacterlimit_v2)). The FreeBGM `.ns4p` offsets did not resolve to a meaningful table in our release/1.07 exes (see modmanager.md §4).
- Every save path rewrites the xfbin header from a template or rebuilds sizes. Several editors zero unmodelled bytes on save, so prefer our own round-trip-safe writers over re-saving through these tools.

## Character limit patches (`essentials_expandcharacterlimit_v2`)

Resolved 2026-10-19 against S4 1.09 (`s4` = `NSUNS4_release.exe`, sha1 `75912bf647d4`) with storm-re plus a byte/disassembly check of the exe. Nothing was run in-game.

**Plugin contents** [V]. `moddingapi\mods\essentials_expandcharacterlimit_v2\` holds `info.txt` (`Character Limit Expander v2.0|This mod expands the limit to add new characters.|Zealot Tormunds`) and four 2-byte files, `7220C2.ns4p`, `7F3EB7.ns4p`, `7F4139.ns4p`, `8553DB.ns4p`, each `FF FF`.

**How a `.ns4p` is applied** [V] (`refs/ns4moddingapi/d3dcompiler_47_og/PatchManager.h`, `xinput9_1_0.cpp:44`):
- The file name (before the extension) is parsed with `strtol(…, 16)`. The raw file bytes are copied to `moduleBase + name`.
- `moduleBase = GetModuleHandle(NULL) + 0xC00`. So the name is **not** an RVA. It is the **file offset in `.text`**: S4 `.text` has raw 0x400 → RVA 0x1000, delta 0xC00. VA = `0x140000C00 + name`. Names outside `.text` would land 0x400 (1.09 `.rdata`/`.data` delta 0x1000) or more off; the source has commented-out `+0x400` fixups for that.
- The shipped `bin/Debug/moddingAPI_files/d3dcompiler_47.dll` carries the same `ns4p` / `Patched .exe at` strings. [I] It uses the same +0xC00 base. All four names hit exactly the expected immediates in 1.09, which supports this.
- The file is read in text mode until EOF and `count-1` bytes are written, i.e. the whole file. With `FF FF` it overwrites only the **low word of a 32-bit immediate**. The high word is already `00 00`, so each limit becomes `0x0000FFFF` (65535).

**The four sites (1.09)** [V]

| ns4p name | VA (1.09) | Instruction (orig bytes) | Function | Meaning |
|---|---|---|---|---|
| `7220C2` | `0x140722CC2` | `81 F9 E6 00 00 00` `cmp ecx,0xE6` / `ja` → `cmp ecx,0xFFFF` | `FUN_140722cbc(uint id)`, 10 callers (`0x140722ce8`…`0x14073c19c`) | Characode-ID bounds check: `if (id < 0xE7) return FUN_14073bf64(DAT_141610160, ccGetCharCode(id)); return 0;`. The lookup walks a tree at `+0x2138` keyed by a hash of the characode string. [I] Per-character record lookup; IDs > 230 return null without the patch. |
| `7F3EB7` | `0x1407F4AB7` | `B9 E7 00 00 00` `mov ecx,0xE7` → `mov ecx,0xFFFF` | `FUN_1407f4a90` (ccPlayerLoadParam builder: assert path `ccPlayerLoadParam.cpp`; caller `ccAdvManager::CreateCmn`) | Table size: `this->count = 0xE7; this->entries = alloc(0x10 * count)`. Patched, it allocates 65535 × 0x10 bytes (~1 MiB). |
| `7F4139` | `0x1407F4D39` | `81 FE E7 00 00 00` `cmp esi,0xE7` / `jl` → `cmp esi,0xFFFF` | same `FUN_1407f4a90` | Loop bound over IDs 0..0xE6. Each ID with a non-null `ccGetCharCode(id)` loads `data/spcload/<code>prm_load.bin.xfbin` (chunk `<code>prm_load`) into a 0x10-byte entry. |
| `8553DB` | `0x140855FDB` | `81 FF E7 00 00 00` `cmp edi,0xE7` / `jl` → `cmp edi,0xFFFF` | `FUN_140855ee4` = `ccGameRootStateMachine::CreateCmnParam` (nucc, low confidence) | Loop over IDs 1..0xE6 that queues each `data/spcload/<code>prm_load.bin.xfbin` for the common-param load (`FUN_140a05470`), before the `duelPlayerParam`/`damageprm` list. |

- `ccGetCharCode` = `FUN_1405295fc` (nucc, medium). The loops skip IDs where it returns null, so raising the bound to 0xFFFF is safe but costs ~65k lookups per pass.
- 0xE6 = 230 = the vanilla 1.09 characode count (matches the bundled `characode.bin.xfbin`). The 0xE7 bounds are "count + 1" for 1-based IDs.
- **Net effect.** Without these patches, a characode ID ≥ 231 is rejected by the bounds check and never gets its `prm_load` read or queued. The other limits (roster pages, PresetIDs, skill slots) are separate: charsel.gfx, `skillslotexpander`.

**Version notes** [V]
- The patch is **1.09-only**. In 1.07 (`NSUNS4_1.07.exe`) and debug 1.06, the same four names land in unrelated code (e.g. 1.07 `7220C2` = operand bytes of `mov rcx,[rcx+0x98]`). Applying v2 there corrupts code.
- The wiki tutorial (`ns4moddingapi.wiki/[2B]-Patches:-Patching-with-file.md`) describes **v1**: two patches, `7EF18D` and `8505BF`, `DA 00` → `FF FF`. In 1.07 these are exactly the two loop bounds (`cmp esi,0xDA` at `0x1407EFD8D`, `cmp edi,0xDA` at `0x1408511BD`). v1 left the 1.07 bounds check (`cmp ecx,0xD9` at name `71DD5A`, VA `0x14071E95A`) and the table size (`mov ecx,0xDA` at name `7EEF0B`, VA `0x1407EFB0B`) unpatched. In 1.09, the v1 names hit unrelated code (a `call` rel32 and `mov rcx,rbx`).
- 1.07 vanilla count is 0xD9 = 217 (bounds 0xDA = 218, the wiki's "218").

**For our projects.** To add a character to 1.09 without ModdingAPI, patch the low words at the four VAs above in-memory, or in our own proxy. Re-find them in another build with these byte patterns: `81 F9 ?? 00 00 00 77 18 E8`, `B9 ?? 00 00 00 48 C7 C7 FF FF FF FF`, `81 FE ?? 00 00 00 0F 8C C0 FD FF FF`, `81 FF ?? 00 00 00 0F 8C 48 FF FF FF`. Each matches once in both 1.07 and 1.09.
