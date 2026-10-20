## Scope, conventions, legend

Source analysed (read-only):

- **TB** = `/Users/henrybar-or/Documents/GitHub/storm-story/refs/NSUNS4-Toolbox/NSUNS4_Character_Manager` (TheLeonX NSUNS4 Toolbox, WinForms). Citations without a prefix (`Tools/…`, `Main.cs`, `XfbinParser.cs`, `Functions/…`, `Program.cs`) are relative to TB.
- **MM** = `/Users/henrybar-or/Documents/GitHub/storm-story/refs/NSUNS4-ModManager/ToolBoxCode` (trimmed copy). Cited as `MM/<file>:LINE`.

Legend: **[V]** = verified directly from the code at the cited line(s). **[I]** = inference (from field names, UI labels, patterns, or general xfbin knowledge) — not proven by the code.

Byte-order helpers used everywhere (all [V]):

| Helper | Meaning | Cite |
|---|---|---|
| `b_byteArrayToIntRev` / `b_ReadIntRev` | u32 **big-endian** | `Main.cs:300-303`, `Main.cs:317-320` |
| `b_ReadInt` / `b_byteArrayToInt` | u32 **little-endian** | `Main.cs:287-291`, `Main.cs:305-308` |
| `b_ReadIntFromTwoBytes` | u16 little-endian | `Main.cs:292-295`, `Main.cs:309-312` |
| `b_ReadFloat` | `BitConverter.ToSingle` (LE f32) | `Main.cs:322-326` |
| `b_ReplaceBytes(..., Invert=1)` | writes the array reversed ⇒ BE when fed `BitConverter.GetBytes` | `Main.cs:388-405` |
| `b_ReadString` | NUL-terminated, 1 byte → 1 `char` (ASCII/Latin-1) | `Main.cs:328-357` |
| `b_ReplaceString(…, Count)` | writes string then NUL-pads to `Count` (no terminator if `len == Count`) | `Main.cs:407-431` |

Game paths are all relative to the user-selected `data_win32` folder (`Main.cs:1856-1880`). Each editor auto-opens its default path on Load (e.g. `Tools/Tool_CharacodeEditor.cs:577-582`).

## Common xfbin wrapper (as these tools see it)

### NUCC header and chunk table

`XfbinParser` (`XfbinParser.cs:14-163`) is the only generic parser; all big-endian:

| Offset | Tool name / use | Real meaning [I] | Cite |
|---|---|---|---|
| 0x00 | magic `"NUCC"` (checked by Characode only) | magic | `Tools/Tool_CharacodeEditor.cs:80` |
| 0x04 | — (hard-coded `00 00 00 79`) | version 0x79 | header bytes, e.g. `Tools/Tool_DuelPlayerParamEditor.cs:2027-2153` |
| 0x10 | rewritten by DPP as `FullLength` | chunk-table size, counted from 0x1C | `Tools/Tool_DuelPlayerParamEditor.cs:2312-2315` |
| 0x1C | `GetNuccSectionCount` | chunk-type count (always 4) | `XfbinParser.cs:28-31` |
| 0x20 | `GetNuccSectionSize` | chunk-type section size (0x3B) | `XfbinParser.cs:33-36` |
| 0x24 | `GetPathCount` (value − 1) | file-path count (incl. leading empty) | `XfbinParser.cs:67-70` |
| 0x28 | `GetPathSectionSize` | file-path section size | `XfbinParser.cs:62-65` |
| 0x2C | `GetNameSectionCount` | chunk-name count | `XfbinParser.cs:101-104` |
| 0x30 | `GetNameSectionSize` | chunk-name section size | `XfbinParser.cs:96-99` |
| 0x34 | (DPP writes EntryCount+3) | chunk-map count | `Tools/Tool_DuelPlayerParamEditor.cs:2328-2330` |
| 0x38 | `GetBin1SectionSize` | chunk-map section size (12 B/map) | `XfbinParser.cs:132-135` |
| 0x3C | (DPP writes EntryCount*4) | chunk-map-index count | `Tools/Tool_DuelPlayerParamEditor.cs:2334-2336` |
| 0x40 | `GetAnimWierdSectionSize` | extra-index count | `XfbinParser.cs:153-156` |

Section order [V]: header 0x44 → chunk-type strings at 0x44 → paths → names → pad to 4 → chunk maps ("Bin1") → "Bin2" (sized `PathCount*0x10`, i.e. the 4 map indices of a 1-page file) → `GetFileSectionIndex` (= start of the first chunk) (`XfbinParser.cs:57-163`). The "Bin2 = PathCount*16" rule only matches single-page files [I].

Chunk-type string block is always the 59-byte literal `nuccChunkNull\0nuccChunkBinary\0nuccChunkPage\0nuccChunkIndex\0` [V] (e.g. `Tools/Tool_DuelPlayerParamEditor.cs:2027-2153`). Standard 1-page chunk maps are `(type,path,name)` = `(0,0,0) (1,1,1) (2,0,2) (3,0,3)` and map indices `0,1,2,3` [V] (hard-coded headers; DPP builder `Tools/Tool_DuelPlayerParamEditor.cs:2197-2283`). Names are `[<chunkName>, "Page0", "index"]` [V].

### Chunks before the payload, and the payload size fields

For every single-binary file the hard-coded header ends with: two 12-byte zero-size chunk headers `00000000 00000000 00790000` (map 0 = nuccChunkNull), then the nuccChunkBinary header `<size+4 BE> 00000001 00790000`, then `<size BE>`, then the payload [V] (decoded from e.g. the PSP header `Tools/Tool_PlayerSettingParamEditor.cs:388-703`; offsets 0x104…0x12C). Every writer rewrites exactly two BE size fields: **payload−0x10 = payloadSize+4** and **payload−0x04 = payloadSize** [V] (e.g. `Tools/Tool_SkillCustomizeParamEditor_new.cs:2063-2073`). Chunk header layout `u32 size, u32 mapIndex, u16 version(0x79), u16 flags` is [I].

### Payload common layout ("bin_le/x64/*.bin" files)

All files except characode and duelPlayerParam share [V for the offsets each tool uses; layout naming I]:

| Payload off | Type | Meaning |
|---|---|---|
| +0x00 | u32 LE | data version: `0x3E8` (1000) or `0x3E9` (1001) (from hard-coded headers) |
| +0x04 | u32 LE | entry count (every tool reads/writes this) |
| +0x08 | u64 LE | relative pointer to first entry, always `8` (points at +0x10) |
| +0x10 | entries | fixed stride |
| after entries | string pool | NUL-terminated ASCII (UTF-8 for messageInfo) |

**Pointers** [V]: every string field is a u64 LE *self-relative* offset: target = address-of-field + value (e.g. `Tools/Tool_PlayerSettingParamEditor.cs:148-151`, writer `:340-343`). Value `0` = null/empty (writers zero the field for empty strings, e.g. `Tools/Tool_IconEditor.cs:524-531`). Tools read/write only the low 4 bytes; the high 4 stay 0 because the entry area is freshly zeroed [V] (`Tools/Tool_SkillCustomizeParamEditor_new.cs:1033-1036`).

**Trailer** [V]: every writer appends 20 bytes `00 00 00 08 00 00 00 02 00 79 18 00 00 00 00 04 00 00 00 00` (nuccChunkPage, size 8, map 2) — e.g. `Tools/Tool_RosterEditor.cs:254`. Exceptions: characode and DPP use version byte `0x63` with flags `00 00` (`Tools/Tool_CharacodeEditor.cs:151-173`, `Tools/Tool_DuelPlayerParamEditor.cs:2461-2483`); messageInfo uses `… 00 79 77 77 …` (`Tools/Tool_MessageInfoEditor.cs:971`).

**Header strategy** [V]: Characode, PSP, Roster copy the original file's header bytes up to the payload; MessageInfo copies the first 300 bytes; DPP rebuilds the whole chunk table; every other editor writes a hard-coded vanilla header (so the path/name strings and therefore the payload offset are fixed).

### Quick reference

| File | Chunk path string | Payload @ | Count @ | Entries @ | Stride | Ver | Header source |
|---|---|---|---|---|---|---|---|
| characode.bin.xfbin | (copied) | FSI+0x1C | FSI+0x1C | FSI+0x20 | 8 | — | copied (`Tools/Tool_CharacodeEditor.cs:138-139`) |
| duelPlayerParam.xfbin | `Z:/param/player/Converter/bin/<id>prm_bas.bin` ×N | per page | hdr 0x24 −1 | 0x44+hdr[0x10] | 760 + 48 | — | rebuilt |
| playerSettingParam.bin.xfbin | `bin_le/x64/playerSettingParam.bin` | 0x12C | 0x130 | 0x13C | 0x38 | 1000 | copied |
| characterSelectParam.xfbin | `bin_le/x64/characterSelectParam.bin` | 0x130 | 0x134 | 0x140 | 0xD8 | 1000 | copied |
| unlockCharaTotal.bin.xfbin | `bin_le/x64/unlockCharaTotal.bin` | 0x128 | 0x12C | 0x138 | 0x0C | 1001 | hard-coded |
| skillCustomizeParam.xfbin | `bin_le/x64/skillCustomizeParam.bin` | 0x12C | 0x130 | 0x13C | 0x190 | 1001 | hard-coded |
| spSkillCustomizeParam.xfbin | `bin_le/x64/spSkillCustomizeParam.bin` | 0x130 | 0x134 | 0x140 | 0x70 | 1001 | hard-coded |
| spTypeSupportParam.xfbin | `bin_le/x64/spTypeSupportParam.bin` | 0x12C | 0x130 | 0x13C | 0xB0 | 1001 | hard-coded |
| player_icon.xfbin | `bin_le/x64/player_icon.bin` | 0x11C | 0x120 | 0x12C | 0x28 | 1001 | hard-coded |
| messageInfo.bin.xfbin | (copied) | 0x11C | 0x120 | 0x12C | 0x28 | — | first 300 B copied |
| awakeAura.xfbin | `bin_le/x64/awakeAura.bin` | 0x118 | 0x11C | 0x128 | 0x48 | 1001 | hard-coded |
| appearanceAnm.xfbin | `bin_le/x64/appearanceAnm.bin` | 0x120 | 0x124 | 0x130 | 0xA0 | 1001 | hard-coded |
| afterAttachObject.xfbin | `bin_le/x64/afterAttachObject.bin` | 0x128 | 0x12C | 0x138 | 0x68 | 1001 | hard-coded |
| OugiFinishParam.bin.xfbin | `bin_le/x64/OugiFinishParam.bin` | 0x124 | 0x128 | 0x134 | 0x90 | 1000 | hard-coded |

(Version values decoded from the hard-coded/legacy header byte arrays cited in each section; FSI = `XfbinParser.GetFileSectionIndex`.)

## characode.bin.xfbin — Tool_CharacodeEditor

- Game path: `data_win32\spc\characode.bin.xfbin` (`Main.cs:1858`).
- Validation: file > 0x44 bytes, starts `"NUCC"`, and first chunk name == `"characode"` (`Tools/Tool_CharacodeEditor.cs:80-86`).
- Wrapper: header copied verbatim up to FSI+0x20 (`:138-139`); rewritten: LE count at FSI+0x1C (`:141`), BE `count*8+4` at FSI+0x18 (`:142`), BE `count*8+8` at FSI+0x0C (`:143`); trailer `00000008 00000002 00630000 00000004 00000000` (`:151-175`). So only **one** 12-byte chunk precedes the binary header here [V by offsets].

| Payload off | Size | Type | Field | Cite |
|---|---|---|---|---|
| +0x00 (FSI+0x1C) | 4 | u32 LE | CharacterCount | `:89` |
| +0x04 + 8·i | 8 | char[8], NUL-padded | characode string (e.g. `2nrt`) | `:94`, writer `:145-149` |

- No version word, no pointers, no string pool. UI shows `(index+1).ToString("X2") = <code>` (`:96`): the **1-based position is the numeric "characode ID"** used by every other file (see link section).
- Add: appends to end, rejects duplicates/empty (`:111-117`, `:251-263`); UI MaxLength 8 (`:489`), so an 8-char code has no terminator [V].
- Remove: `RemoveAt` and renumbers (`:119-133`) — shifts every later characode ID [I: breaks all numeric references].
- New: `fileBytes = new byte[0]` (`:52-60`) then Save would index an empty array in `GetFileSectionIndex` [V: crash path].

## duelPlayerParam.xfbin — Tool_DuelPlayerParamEditor (+ _Costumes, _settings, Tool_DSP_ItemList)

- Game path: `data_win32\spc\duelPlayerParam.xfbin` (`Main.cs:1859`).
- **Multi-page xfbin**: one nuccChunkBinary per character, each in its own page. Chunk name `<id>prm_bas`, path `Z:/param/player/Converter/bin/<id>prm_bas.bin` (`Tools/Tool_DuelPlayerParamEditor.cs:1114-1115`, `:1985-1986`).

### Reading [V]
- EntryCount = BE u32 @0x24 − 1 (`:964`); paths read from fixed 128 (0x80 = 0x44+0x3B+1) (`:966-972`); names read `EntryCount+2` then `"Page0"`,`"index"` (positions 1,2) removed (`:974-981`).
- `StartOfFile = 0x44 + BE u32 @0x10` (`:982`); entry *x* data at `StartOfFile + x*(760+48)` (`:983-991`). The 48-byte gap is the inter-entry chunk headers; the first entry's prefix is 40 bytes [V: writer `:2339-2431`], which is why `0x44 + chunkTableSize(@0x10, counted from 0x1C)` lands exactly on entry 0's data [I].

### Writing [V] (`:2019-2484`)
- Header literal (127 B): `4E 55 43 43 00 00 00 79 00×8 00 00 49 D8 00 00 00 03 00 79 14 02 00 00 00 04 00 00 00 3B 00 00 00 DB 00 00 27 2F 00 00 00 DD 00 00 0A 47 00 00 00 DD 00 00 0A 5C 00 00 03 68 00 00 00 00` + type strings (`:2025-2154`).
- Paths: leading `\0` then each BinPath (`:2156-2163`); names: `\0`, BinName[0], `Page0`, `index`, BinName[1..] (`:2165-2183`); pad to 4 (`:2189-2193`).
- Chunk maps: 4 standard + `(1, 2+e, 4+e)` per extra entry (`:2197-2263`); map indices: `0,1,2,3` then per extra entry `0, 4+e, 2, 3` (`:2266-2305`).
- Header fixups (BE): 0x10 = total−0x44+0x28, 0x24 = N+1, 0x28 = path size, 0x2C = N+3, 0x30 = name size, 0x34 = N+3, 0x38 = map size, 0x3C = N·4 (`:2309-2336`).
- Per entry prefix: entry 0 = 40 B `00000000 00000000 00790000 | 00000000 00000000 00630000 | 000002FC 00000001 00630000 | 000002F8`; others = 48 B `00000008 00000002 00630000 00000004 00000000 | 00000000 00000000 00630000 | 000002FC 00000001 00630000 | 000002F8` (`:2339-2431`). 0x2F8 = 760.
- The original 760-byte blob is written back first (`:2432`), then known fields overwritten (`:2433-2459`) ⇒ **unknown bytes are preserved**.

### Entry layout (760 = 0x2F8 bytes)

| Off | Size | Type | Field (var / UI label) | Cite (read / write) |
|---|---|---|---|---|
| 0x000 | 8 | char[8] | characode string (`w_characodeid`, "Characode ID") | `:992` / `:2434` |
| 0x008 + 8i | 8 ×20 | char[8] | costume model IDs `CostumeList` ("Edit costume ids"); slot index *i* = costume slot | `:997` / `:2437` |
| 0x0A8 + 8i | 8 ×20 | char[8] | awakening costume model IDs `AwkCostumeList` | `:1007` / `:2438` |
| 0x148 | 8 | char[8] | `Partner` ("Partner:") | `:1038` / `:2459` |
| 0x153 | 1 | u8 | `EnableAwaSkillList` ("Enable awakening skill", 00 = off) | `:1032` / `:2441` |
| 0x1A4 | 8 | char[8] | default assist 1 | `:1013` / `:2445` |
| 0x1AC | 8 | char[8] | default assist 2 | `:1014` / `:2446` |
| 0x1B4 | 1 | u8 | `VictoryUnknownList` ("Unknown value") | `:1035` / `:2442` |
| 0x1B6 | 1 | u8 | "Victory camera pos (Y)" | `:1034` / `:2443` |
| 0x1B8 | 1 | u8 | "Victory camera angle" | `:1033` / `:2444` |
| 0x1C0 | 36 | f32×9 | `SettingList`: Speed, Chakra dash speed, Default guard damage, Unknown value 1, Attack, Defense, Assist damage (also strike-back / cover fire), Item buff duration, Chakra charge speed | `:1030`; decode `Tools/Tool_DuelPlayerParamEditor_settings.cs:37-120` |
| 0x1E4 | 16 | char[16] | awakening action ("from conditionparam") | `:1015` / `:2447` |
| 0x1F4 | 4 | f32 | "Required count of HP for awakening" (`Setting2List[0..3]`) | `:1031`; `_settings.cs:141-149` |
| 0x1F8 | 1 | u8 | Ninja (air, no-chakra) dash speed | `_settings.cs:159` |
| 0x1FA | 1 | u8 | Air dash duration | `_settings.cs:160` |
| 0x1FC | 1 | u8 | Grounded chakra dash duration | `_settings.cs:161` |
| 0x204 + 32i | 16 (of 32) | char[] | item *i* (i=0..3), e.g. `BATTLE_ITEM90` | `:1022` / `:2451-2457` |
| 0x222 + 32i | 1 | u8 | item *i* count | `:1023` / `:2452-2458` |
| 0x284 | 4 | f32 | awakening Speed (`AwaSettingList[0]`) | `:1037`; `_settings.cs:122-130` |
| 0x288 | 4 | f32 | awakening chakra dash speed | `_settings.cs:131-139` |
| 0x28C / 0x28E / 0x290 | 1 each | u8 | awakening air dash speed / air dash duration / grounded chakra dash duration | `_settings.cs:162-164` |
| 0x2C4 | 1 | u8 | "Enabled awakening debuff (AWAKE_REAC)" (1 = on) | `_settings.cs:165-172`, `:281-288` |
| 0x2D4 | 4 | f32 | "Recovering speed of D-Pad Actions" (`ExtraAbilityCD`) | `_settings.cs:150-158` |
| others | — | — | unknown, preserved via raw blob | `:2432` |

UI-label mapping for floats/bytes: `Tools/Tool_DuelPlayerParamEditor_settings.Designer.cs:105-590`. Vanilla template (used by New/Add without selection) decodes to: `2nrt`, costume[0]=`2nrt`, awakening action `AWAKE_2NRG`, assists `2skr`/`2kks`, items BATTLE_ITEM150/90/99/144, Speed 32.0, chakra dash 100.0, rest 1.0 [V: decoded from `:123-…` array].

### Features [V]
- **Add** ("Add new entry … using the selected entry as a base"): copies selected raw blob, settings, costume arrays; takes characode/assists/items/partner/prmbas from the UI (`:1110-1937`). Without a selection it uses the template but then indexes `CostumeList[-1]` (`:1891`) ⇒ crash.
- **Edit** (`:1980-2017`), **Costume editors** (20 slots each, `Tools/Tool_DuelPlayerParamEditor_Costumes.cs:30-100`), **Value Settings** dialog (`_settings.cs:189-389`), Item list = static text of `duel/WIN64/ItemInfo.xfbin` IDs (`Tools/Tool_DSP_ItemList.resx:120-…`).
- **Remove** (`:1939-1978`): removes path/name/data/strings but **not** `SettingList`, `Setting2List`, `AwaSettingList`, `EnableAwaSkillList`, `Victory*` ⇒ those lists desync after a delete [V: bug].
- Cannot delete the last entry (`:1941`, `:1976`).

## playerSettingParam.bin.xfbin — Tool_PlayerSettingParamEditor

- Game path: `data_win32\spc\WIN64\playerSettingParam.bin.xfbin` (`Main.cs:1860`).
- Read: count = LE u32 @304 (0x130) (`Tools/Tool_PlayerSettingParamEditor.cs:128`); entries @316 (0x13C), stride 0x38 (`:131`).
- Write (`:328-380`): copy original bytes `[0, FSI+0x2C)` (`:332`), append N·0x38 zero bytes + 0x0C zero bytes (`:333-334`), then string pool; BE size @FSI+0x24 and size+4 @FSI+0x18 where size = len−(FSI+0x28) (`:371-374`); count LE @FSI+0x2C, byte `08` @FSI+0x30 (first-entry pointer) (`:375-376`); standard trailer (`:377`). Legacy unused `__ConvertToFile` holds the vanilla 316-byte header (path `bin_le/x64/playerSettingParam.bin`, version 0x3E8, count 0x140) (`:382-703`).

| Off | Size | Type | Field (var / UI label) | Cite (read / write) |
|---|---|---|---|---|
| 0x00 | 4 (reads 2) | u16 used | **PresetID** (`pid0`, "Preset ID (Example: 7B 01)") — unique key | `:132-138` / `:362` |
| 0x04 | 4 (reads 2) | u16 used | **characode index** (`cid0`, "Characode ID (Example: C8 00)") | `:139-145` / `:363` |
| 0x08 | 4 | i32 | OptA = "Costume Slot ID" (DPP costume slot) | `:146` / `:364` |
| 0x10 | 8 | rel ptr | CharacterID (e.g. `2nrt00`), pool slot 8 B | `:148-161` / `:340-343` |
| 0x18 | 4 | i32 | OptB = "Default ninjutsu" | `:162` / `:365` |
| 0x1C | 4 | i32 | OptC = "Default ultimate jutsu" | `:163` / `:366` |
| 0x20 | 8 | rel ptr | c_cha_a "Identifier A for c_cha (Optional)", pool slot 16 B | `:165-178` / `:347-350` |
| 0x28 | 8 | rel ptr | c_cha_b "Identifier B for c_cha (Optional)", pool slot 16 B | `:180-193` / `:352-355` |
| 0x30 | 4 | i32 | OptD = "Optional Value D (could be DLC id)" | `:194` / `:367` |
| 0x34 | 4 | i32 | OptE = "Reference ID to main Preset ID" | `:195` / `:368` |

UI label ↔ control mapping by designer Y-position (`:1304`/`:1286`, `:1358`/`:1313`, `:1331`/`:1340`, `:1412`/`:1394`, `:1385`/`:1367`) [V].

- String pool [V]: per entry CharacterID NUL-padded to 8, then (entries ≥1 only) cha_a and cha_b padded to 16 (`:339-357`). Entry 0's +0x20/+0x28 stay 0 (`:345`). `new byte[8 - len]` throws if len > 8, and a len-8 name has no terminator [V].
- **Copy** (Add): new PresetID = smallest unused positive integer (`:214-226`); other fields from UI. **Save** (`:292-326`), **Delete** (`:258-290`).

## characterSelectParam.xfbin — Tool_RosterEditor (+ _PositionData)

- Game path: `data_win32\ui\max\select\WIN64\characterSelectParam.xfbin` (`Main.cs:1862`).
- Read: count = **Int16** @308 (0x134) (`Tools/Tool_RosterEditor.cs:175`); entries @0x140, stride 0xD8 (`:178-190`).
- Write (`:204-262`): `fileStart = FSI+0x28` (=payload, 0x130); copy `[0, fileStart+0x10)`; append N·0xD8 zeros, strings, trailer; count written as **short** @fileStart+4, BE size @fileStart−4, size+4 @fileStart−0x10 (`:257-259`). Legacy `C_onvertToFile` holds the 320-byte vanilla header (version 0x3E8, count 0x117) (`:264-874`).

| Off | Size | Type | Field (var / UI label) | Cite (read / write) |
|---|---|---|---|---|
| 0x00 | 8 | rel ptr | **Character ID** = PSP CharacterID (e.g. `2nrt00`), pool 8 B | `:179-180` / `:215-217` |
| 0x08 | 4 | i32 | "Roster page" | `:181` / `:243` |
| 0x0C | 4 | i32 | "Position on roster" | `:182` / `:244` |
| 0x10 | 4 | i32 | "Costume ID" (costume index within the page/pos slot) | `:183` / `:245` |
| 0x14 | 4 | — | not read; **zeroed** on save | `:210` |
| 0x18 | 8 | rel ptr | "Cha ID (Optional)", pool 16 B (null if empty) | `:184-185` / `:219-225` |
| 0x20 | 8 | rel ptr | "Accessory (Optional. Example: 5nrtacc1)", pool 16 B | `:186-187` / `:227-233` |
| 0x28 | 8 | rel ptr | `NewId` "Charsel file (Optional. Example: onrk)", pool 8 B | `:188-189` / `:235-241` |
| 0x30 | 168 | f32×42 | "position data" (`GibberishBytes`) | `:190` / `:248` |

Position block (`Tools/Tool_RosterEditor_PositionData.cs:15-58`, read `:85-94`, write `:111-120`), 42 LE floats in order: P1 not-selected X,Z,Y; P2 not-selected X,Z,Y; P1 selected X,Z,Y; P2 selected X,Z,Y; P1 VSLOAD X,Z,Y; P2 VSLOAD X,Z,Y; rotations (P1/P2 × not-selected, selected, VSLOAD); lighting A/B/C for P1/P2 not-selected and selected (12); UNKNOWN VALUE A–F.

- Labels: `Tools/Tool_RosterEditor.cs:1252-1455`. Slot search by (page, pos, costume) (`:94-131`).
- **Create** copies the selected entry's position block (zeros if none) (`:932-956`); **Save** (`:984-1005`); **Remove** (`:958-982`).

## unlockCharaTotal.bin.xfbin — Tool_UnlockCharaTotalEditor

- Game path: `data_win32\duel\WIN64\unlockCharaTotal.bin.xfbin` (`Main.cs:1861`).
- Read: count LE @300 (0x12C) (`Tools/Tool_UnlockCharaTotalEditor.cs:98`); entries 12 bytes from 312 (0x138) (`:100-115`), kept as raw 12-byte arrays.
- Write: hard-coded 312-byte header (path `bin_le/x64/unlockCharaTotal.bin`, version 0x3E9) (`:236-550`); BE `12N+20` @280, BE `12N+16` @292, LE N @300 (`:555-571`); entries; trailer (`:580-606`). No string pool.

| Off | Size | Type | Field | Cite |
|---|---|---|---|---|
| 0x00 | 2 | u16 LE | **PresetID** to unlock ("Preset ID for new unlock: (Example: 7B01)") | `:121-129`, label `:934` |
| 0x02 | 2 | — | 0 | `:130-135` |
| 0x04 | 4 | u32 | constant 1 when created by the tool (bytes `01 00 00 00`) [meaning I] | `:130-135` |
| 0x08 | 1 (+3 pad) | u8 | "Value" (`numericUpDown6`); importer passes 1 | `:136-139`, `:151-170` |

- Add one (`:119-150`), Add range starting at a preset ID for *Count* entries (`:171-217`), Remove (`:218-231`). The list just shows hex bytes (`:109-114`).

## skillCustomizeParam.xfbin — Tool_SkillCustomizeParamEditor_new

- Game path: `data_win32\spc\WIN64\skillCustomizeParam.xfbin` (`Main.cs:1866`).
- Read: count LE @0x130 (`Tools/Tool_SkillCustomizeParamEditor_new.cs:114`); entries @0x13C, stride 0x190 (400) (`:118`).
- Write (`:1022-2088`): hard-coded 316-byte header (path `bin_le/x64/skillCustomizeParam.bin`, version 0x3E9) (`:1025-1028`); zeroed entries (`:1033-1036`); BE size @296 (0x128), size+4 @284, LE count @304 (`:2063-2078`); trailer (`:2079-2086`).

| Off | Size | Type | Field | Cite (read / write) |
|---|---|---|---|---|
| 0x00 | 4 (reads 2) | u32 | **characode index** ("Characode") | `:472-477` / `:1971-1975` |
| 0x04 + 8k | 4 | f32 | Skill *k* "Chakra Usage Count" (k = 1..6, Awa) | `:435-447` / `:1976-2051` |
| 0x08 + 8k | 4 | f32 | Skill *k* "Chakra Usage Count (for cancelling)" | `:436-448` / `:1981-2056` |
| 0x3C | 4 | — | unknown, zeroed on save [V: not written] | — |
| 0x40 + 0x30k + 0x00 | 8 | rel ptr | Skill *k* "Ninjutsu" name (k = 0..5 = Skill 1..6, k = 6 = Awa) | `:120` etc. / `:1543-1967` |
| 0x40 + 0x30k + 0x08 | 2 (writes 4) | u16 | Skill *k* "Priority" | `:449-469` / `:1079-1083` |
| 0x40 + 0x30k + 0x10 | 8 | rel ptr | Skill *k* "Ex Ninjutsu" name | `:131` |
| 0x40 + 0x30k + 0x18 | 2 | u16 | Ex priority | `:450` |
| 0x40 + 0x30k + 0x20 | 8 | rel ptr | Skill *k* "Air Ninjutsu" name | `:146` |
| 0x40 + 0x30k + 0x28 | 2 | u16 | Air priority | `:451` |

Concrete slot bases: Skill1 0x40, Skill2 0x70, Skill3 0xA0, Skill4 0xD0, Skill5 0x100, Skill6 0x130, Awa 0x160 (`:120-390`). Bytes +0x0A..+0x0F of each 16-byte slot are not handled (zeroed) [V].

- String pool [V]: per entry, in order Skill1..6, Awa, then the 7 Ex names, then the 7 Air names; each packed with a single NUL, **no alignment** (`:1059-1540`). Priority is only written when the name is non-empty (`:1065-1085`). Empty name ⇒ ptr 0 (`:1546-1553`).
- Bug: Awa-air priority loaded from Skill6-air (`:535`).
- Copy (`:696-763`, needs a selected entry), Save (`:610-676`), Delete (`:784-863`), search by characode number (`:2090-2121`). Labels `Tools/Tool_SkillCustomizeParamEditor_new.Designer.cs:230-1050`.

## spSkillCustomizeParam.xfbin — Tool_SpSkillCustomizeParamEditor

- Game path: `data_win32\spc\WIN64\spSkillCustomizeParam.xfbin` (`Main.cs:1867`).
- Read: count LE @308 (0x134) (`Tools/Tool_SpSkillCustomizeParamEditor.cs:116`); entries @320 (0x140), stride 112 (0x70) (`:120`).
- Write (`:581-760`): hard-coded 320-byte header (path `bin_le/x64/spSkillCustomizeParam.bin`, version 0x3E9) (`:586`); BE size @300, size+4 @288, LE count @308 (`:733-745`).

| Off | Size | Type | Field | Cite (read / write) |
|---|---|---|---|---|
| 0x00 | 4 (reads 2) | u32 | **characode index** | `:121-127` / `:699-702` |
| 0x04/0x08/0x0C/0x10 | 4 each | f32 | Ult 1–4 "Chakra Usage Count" | `:128-159` / `:703-723` |
| 0x14 | 24 (read) / 28 (written) | ? | `WeirdValues`; on Add/Save replaced by constant floats `40.0, 40.0, 30.0, 30.0, 30.0, 30.0, 30.0` (`00 00 20 42 ×2, 00 00 F0 41 ×5`) | `:225-251` / `:410-413`, `:476-479`, `:724-728` |
| 0x30 | 8 | rel ptr | Ult 1 name | `:166-179` / `:666-671` |
| 0x38 | 2 (writes 4) | u16 | Ult 1 "Priority" | `:160` / `:611-616` |
| 0x40 / 0x48 | 8 / 2 | ptr / u16 | Ult 2 name / priority | `:161`, `:181` |
| 0x50 / 0x58 | 8 / 2 | ptr / u16 | Ult 3 name / priority | `:162`, `:196` |
| 0x60 / 0x68 | 8 / 2 | ptr / u16 | Ult 4 name / priority | `:163`, `:211` |

- Strings packed with 1 NUL, no alignment (`:600-664`).
- Bugs [V]: Ult 4 CUC byte list loaded from Ult 3 bytes (`:256`) and that byte list is what gets saved (`:720-723`) ⇒ Ult 4 CUC is overwritten with Ult 3's on any save; Add stores Ult 3's name as Ult 4 (`:427`); Save always overwrites `WeirdValues` with the constants (`:476-479`).
- Copy (`:388-450`), Save (`:452-520`), Delete (`:337-375`).

## spTypeSupportParam.xfbin — Tool_spTypeSupportParamEditor

- Game path: `data_win32\spc\WIN64\spTypeSupportParam.xfbin` (`Main.cs:1880`).
- Read: count LE @304 (0x130) (`Tools/Tool_spTypeSupportParamEditor.cs:72`); entries @316 (0x13C), stride 0xB0 (`:75`).
- Write (`:427-521`): hard-coded 316-byte header (path `bin_le/x64/spTypeSupportParam.bin`, version 0x3E9) (`:429-432`); strings 1-NUL packed (`:442-463`); BE size @296, size+4 @284, LE count @304 (`:511-514`).

| Off | Size | Type | Field (UI) | Cite (read / write) |
|---|---|---|---|---|
| 0x00 | 4 | i32 | **characode index** | `:76` / `:486` |
| 0x04 | 4 | i32 | `Mode` (comboBox2): 0 = "Left and Right arrows (regular)", 1 = "All arrows (like Kaguya or Madara Rikudo)" | `:77` / `:487`; `Tools/Tool_spTypeSupportParamEditor.Designer.cs:204-206` |
| 0x08 | 4 | i32 | `Type` (comboBox1): 0 = "Only Normal Mode", 1 = "Only Awakening Mode", 2 = "All modes" | `:78` / `:488`; `Tools/Tool_spTypeSupportParamEditor.Designer.cs:192-195` |
| 0x0C | 4 | — | unhandled, zeroed | — |
| 0x10 | 0x28 | block | **Up** arrow | `:80-86` / `:466-493` |
| 0x38 | 0x28 | block | **Down** arrow | `:88-94` |
| 0x60 | 0x28 | block | **Left** arrow | `:96-102` |
| 0x88 | 0x28 | block | **Right** arrow | `:104-110` |

Direction block (relative): +0x00 rel ptr name ("… Arrow name (message ID)"); +0x08 i32 bool "Unknown" (MM calls it EnableInGround); +0x0C i32 bool "Enable in Air"; +0x10 i32 — not handled here (MM: `unk4`); +0x14/+0x18/+0x1C i32 "Unknown 1/2/3"; +0x20..0x27 unhandled [V] (`:80-110`, `:486-508`; labels `Tools/Tool_spTypeSupportParamEditor.Designer.cs:226-670`).

- Copy (from UI fields, `:287-328`), Save (`:245-285`), Delete (`:330-370`). The +0x10 (+block) dword and +0x0C are **lost** on save (zeroed) in TB [V].

## player_icon.xfbin — Tool_IconEditor

- Game path: `data_win32\spc\WIN64\player_icon.xfbin` (`Main.cs:1863`).
- Read: count LE @288 (0x120) (`Tools/Tool_IconEditor.cs:62`); entries @300 (0x12C), stride 40 (`:66`).
- Write (`:428-648`): hard-coded 300-byte header (path `bin_le/x64/player_icon.bin`, version 0x3E9) (`:431-434`); BE size @280, size+4 @268, LE count @288 (`:603-619`).

| Off | Size | Type | Field (UI) | Cite (read / write) |
|---|---|---|---|---|
| 0x00 | 4 (reads 2) | u32 | **characode index** ("Characode") | `:67-73` / `:592-596` |
| 0x04 | 4 | u32 (UI uses low byte) | costume slot ("Costume Slot ID") = DPP costume slot | `:74-80` / `:597-601` |
| 0x08 | 8 | rel ptr | "Icon", pool 8 B | `:82-95` / `:521-539` |
| 0x10 | 8 | rel ptr | "Awake Icon", pool 16 B | `:97-110` / `:541-556` |
| 0x18 | 8 | rel ptr | "Name", pool 8 B | `:112-125` / `:557-572` |
| 0x20 | 8 | rel ptr | "Sub ninjutsu icon" (`ExNinjutsu`), pool 8 B | `:127-140` / `:573-589` |

- Pool order: Icon(8), AwaIcon(16), Name(8), ExNinjutsu(8), each NUL-padded (`:448-520`).
- Bug [V]: when ExNinjutsu is non-empty the code writes a stale `ptrBytes3` (last computed for Name/Awa/Icon) at +0x20 (`:573-589`). It resolves correctly only by coincidence when the preceding strings fit their pads [I].
- Create uses `costume = UI + 1` (`:294`) while Save uses the raw value (`:339`). `AddID_costume(chaID, costID)` clones the first entry with that characode for a new costume (`:264-287`; used by AddCostume).

## messageInfo.bin.xfbin — Tool_MessageInfoEditor (all languages)

- Game paths: `data_win32\message\WIN64\<lang>\messageInfo.bin.xfbin` for `arae, chi, eng, esmx, fre, ger, ita, kokr, pol, por, rus, spa, jpn` (`Tools/Tool_MessageInfoEditor.cs:87-97`, `Program.cs:2677-2692`, `Main.cs:1874`). All present languages are opened in parallel and edited index-aligned.
- Read: count LE @288 (0x120) (`:189`); entries @300 (0x12C), stride 40 (`:193`).
- Write (`:829-978`): first 300 bytes of the original file copied (`:833`); BE size @280, size+4 @268, LE count @288 (`:953-967`); trailer `00 00 00 08 00 00 00 02 00 79 77 77 00 00 00 04 00 00 00 00` (`:971`).

| Off | Size | Type | Field | Cite (read / write) |
|---|---|---|---|---|
| 0x00 | 4 | bytes | **CRC32 of the message ID string** (stored LE of the CRC value) | `:194` / `:931-935` |
| 0x04 | 4 | — | not read; zeroed on save | — |
| 0x08 | 8 | rel ptr | "Extra text" (UTF-8) | `:195-196` / `:907-924` |
| 0x10 | 8 | rel ptr | "Main text" (UTF-8) — what the list shows | `:197-198` / `:884-901` |
| 0x18 | 4 | — | zeroed on save | — |
| 0x1C | 2 | u16 | always written `FF FF` | `:936-940` |
| 0x1E | 2 | u16 | "ACB File" index; `0xFFFF` = none (list: `01 = v_win.acb`, `0A = v_ougiFinish.acb`, `0B = v_matching.acb`) | `:199` / `:941-945`; `Program.cs:2763-2780` |
| 0x20 | 2 | u16 | "Cue ID" (`0xFFFF` shown as −1) | `:200` / `:946-950`, `:367-370` |
| 0x22 | 1 (read as u16) | u8 | "Voice w/o subtitles" flag | `:201` / `:951` |

**Message-ID hashing** [V]: `Main.crc32` (`Main.cs:1787-1817`): MSB-first table, poly `0x04C11DB7`, init `0xFFFFFFFF`, update `crc = (crc<<8) ^ T[(crc>>24 ^ b) & 0xFF]`, final `~crc`; result stored via `BitConverter.GetBytes` (LE). These are the CRC-32/BZIP2 parameters; check value of `"123456789"` = `0xFC891918` (re-computed from this algorithm). Search-by-ID hashes the typed ID (`Tools/Tool_MessageInfoEditor.cs:396-404`); "Message ID (only for changes)" sets the CRC (`:578-579`). The plain ID string is **not** stored in the file.

- Pool: per entry Main then Extra, each 1 NUL, empty ⇒ ptr 0 (`:846-924`).
- Add: copy selected entry with CRC `FF FF FF FF` (`:492-511`) or blank entry (`:513-527`), applied to every open language; Remove index-wise across languages (`:540-567`); Save changes (`:569-690`); Save all / Save-as into `<dir>\WIN64\<lang>\` (`:752-828`).

## awakeAura.xfbin — Tool_AwakeAuraEditor

- Game path: `data_win32\spc\WIN64\awakeAura.xfbin` (`Main.cs:1864`).
- Read: count LE @284 (0x11C) (`Tools/Tool_AwakeAuraEditor.cs:65`); entries @296 (0x128), stride 0x48 (`:69`).
- Write (`:488-1012`): hard-coded 296-byte header (path `bin_le/x64/awakeAura.bin`, version 0x3E9) (`:493-788`); BE size @276, size+4 @264, LE count @284 (`:967-982`).

| Off | Size | Type | Field (UI) | Cite (read / write) |
|---|---|---|---|---|
| 0x00 | 8 | rel ptr | **characode string** ("Characode", e.g. `2nrt`), pool 16 B | `:71-84` / `:891-896`, pad `:818` |
| 0x08 | 4 | i32 | `AwakeModeValue_false` | `:145` / `:936-940` |
| 0x0C | 4 | i32 | `AwakeModeValue_true` — "Mode": Awake ⇒ (0,1), Non-Awake ⇒ (1,0) | `:146` / `:941-945`; `:374-381` |
| 0x10 | 8 | rel ptr | "Skill file", pool 32 B | `:86` / `:897-902`, pad `:835` |
| 0x18 | 8 | rel ptr | "Effect", pool 48 B | `:101` / `:903-908`, pad `:852` |
| 0x20 | 4 | i32 | `ConstantValue` (Add sets 1) | `:147` / `:946-950`; `:194` |
| 0x28 | 8 | rel ptr | "Main bone", pool 48 B | `:116` / `:909-914`, pad `:869` |
| 0x30 | 4 | i32 | `SecondBoneValue_1` (1 when second bone enabled) | `:148` / `:951-955` |
| 0x38 | 8 | rel ptr | "Second bone", pool 16 B; null if disabled | `:131` / `:916-933`, pad `:886` |
| 0x40 | 4 | i32 | `SecondBoneValue_2` (2 when enabled) | `:149` / `:956-960` |
| 0x44 | 4 | i32 | `SecondBoneValue_3` (1 when enabled) | `:150` / `:961-965` |

- "Enable Second bone" checkbox sets (1,2,1) or (0,0,0) and clears the name (`:1047-1063`); loader requires all three, writer uses OR (`:310`, `:916`) [V].
- Copy (`:184-224`), Save (`:357-391`), Delete (`:237-268`), search by characode string (`:1014-1046`).

## appearanceAnm.xfbin — Tool_appearenceAnmEditor

- Game path: `data_win32\spc\WIN64\appearanceAnm.xfbin` (`Main.cs:1869`).
- Read: count LE @292 (0x124) (`Tools/Tool_appearenceAnmEditor.cs:106`); entries @304 (0x130), stride 0xA0 (`:109`).
- Write (`:589-718`): hard-coded 304-byte header (path `bin_le/x64/appearanceAnm.bin`, version 0x3E9) (`:592-595`); names 1-NUL packed (`:605-624`); BE size @284, size+4 @272, LE count @292 (`:698-711`).

| Off | Size | Type | Field (UI) | Cite (read / write) |
|---|---|---|---|---|
| 0x00 | 4 (reads 2) | u32 | **characode index** ("Characode ID") | `:110-116` / `:643-647` |
| 0x08 | 8 | rel ptr | "Mesh/Material" name | `:129-142` / `:625-640` |
| 0x10 | 4 | bool32 | "Enable/disable mesh" | `:117` / `:651` |
| 0x14 | 4 | bool32 | "Affect normal state" | `:118` / `:653` |
| 0x18 | 4 | i32 | "Timing when mesh will appear/disappear in awakening cinematic" | `:119` / `:654-658` |
| 0x1C | 4 | bool32 | "Affect awakening state" | `:120` / `:660` |
| 0x20 | 4 | bool32 | Reverse "enable/disable mesh" after awakening | `:121` / `:668` |
| 0x24 | 4 | bool32 | … for `spl1_cut_nc` animation | `:122` / `:670` |
| 0x28 | 4 | bool32 | … for ultimate jutsu | `:123` / `:672` |
| 0x2C, 0x30 | 4+4 | u32 | always written `FFFFFFFF` | `:661-666` |
| 0x34 | 4 | bool32 | "Type of section": 0 = Mesh, 1 = Material | `:124` / `:674` |
| 0x38 | 4 | f32 | "Transparence of 2UV map" (forced 0 for Mesh, 1 default for Material) | `:125` / `:675-679`; `:196-211` |
| 0x3C | 4 | bool32 | … for win animation | `:126` / `:681` |
| 0x40–0x4B | 12 | — | unhandled, zeroed | — |
| 0x4C | 4 | bool32 | … after armor break | `:127` / `:683` |
| 0x50 + 4j | 4 ×20 | bool32 | "Costumes" slot *j* (j = 0..19) | `:144-148` / `:684-695` |

- Save section (`:268-341`), Duplicate (`:343-400`), Delete (`:414-450`), enable/disable all costume slots (`:452-499`). Labels `Tools/Tool_appearenceAnmEditor.Designer.cs:164-647`.

## afterAttachObject.xfbin — Tool_afterAttachObject

- Game path: `data_win32\spc\WIN64\afterAttachObject.xfbin` (`Main.cs:1868`).
- Read: count LE @0x12C (`Tools/Tool_afterAttachObject.cs:76`); entries @0x138, stride 0x68 (`:80`).
- Write (`:622-1005`): hard-coded 312-byte header (path `bin_le/x64/afterAttachObject.bin`, version 0x3E9) (`:625-628`); BE size @292, size+4 @280, LE count @300 (`:980-995`).

| Off | Size | Type | Field (UI) | Cite (read / write) |
|---|---|---|---|---|
| 0x00 | 8 | rel ptr | **characode string** ("Characode"), pool 8 B | `:82` / `:751-769` |
| 0x08 | 8 | rel ptr | "Costume ID" (a string, `characode2`), pool 8 B | `:97` / `:771-789` |
| 0x10 | 8 | rel ptr | "Bone 1", pool len+4 | `:112` / `:791-809` |
| 0x18 | 8 | rel ptr | "Path" (file), pool len+4 | `:127` / `:811-849` |
| 0x20 | 4 (reads 1) | u8 | "Type": 0 = Mesh, 1 = Animation | `:171` / `:892-902`; `Program.cs:2743-2747` |
| 0x28 | 8 | rel ptr | "Mesh/animation", pool len+4 | `:142` / `:851-869` |
| 0x30 | 8 | rel ptr | "Bone 2", pool len+4 | `:157` / `:871-889` |
| 0x38–0x40 | 12 | f32×3 | Position X/Y/Z | `:174-176` / `:903-920` |
| 0x44–0x4C | 12 | f32×3 | Rotation X/Y/Z | `:177-179` / `:921-938` |
| 0x50–0x58 | 12 | f32×3 | Scale X/Y/Z | `:180-182` / `:939-956` |
| 0x60 | 4 (reads 1) | u8 | "Condition of appearing": 0 "??? (related to state 03)", 1 "While you getting hit", 2 "All time" | `:172` / `:957-967`; `Program.cs:2757-2762` |
| 0x64 | 4 (reads 1) | u8 | "State": 0 Normal, 2 Awakening; 1/3/6/7 unknown | `:173` / `:968-978`; `Program.cs:2748-2756` |

- Pool order: characode(8), bone1(len+4), costume(8), path(len+4), mesh(len+4), bone2(len+4) (`:646-750`). Bugs [V]: bone1 and bone2 strings are only emitted when **mesh** is non-empty (`:665`, `:736`) but their pointers are written whenever the bone is non-empty (`:794-809`, `:874-889`); Copy duplicates bone1 into bone2 (`:312`); 0x24 and 0x5C unhandled/zeroed.
- Copy (`:302-349`), Save (`:370-437`), Delete (`:463-497`).

## OugiFinishParam.bin.xfbin — Tool_OugiFinishParamEditor

- Game path: `data_win32\rpg\param\WIN64\OugiFinishParam.bin.xfbin` (`Main.cs:1865`). (Ultimate-finish "collection" gallery data, per UI labels [I].)
- Read: count LE @296 (0x128) (`Tools/Tool_OugiFinishParamEditor.cs:79`); entries @308 (0x134), stride 144 (0x90) (`:81`); raw 144-byte copy kept (`:184`).
- Write (`:554-1018`): hard-coded 308-byte header (path `bin_le/x64/OugiFinishParam.bin`, version 0x3E8) (`:557-560`); **original 144-byte blobs written first** (`:565-571`) so unhandled bytes are preserved; strings 1-NUL packed; BE size @288, size+4 @276, LE count @296 (`:975-989`).

| Off | Size | Type | Field (UI) | Cite (read / write) |
|---|---|---|---|---|
| 0x00 | 8 | rel ptr | "Message ID of character name (only collection)" (`CharacterName`) | `:97` / `:612-630` |
| 0x08 | 8 | rel ptr | "Name Section (only collection)" | `:108` / `:649-665` |
| 0x10 | 8 | ? | not handled (preserved) | — |
| 0x18 | 8 | rel ptr | "Name of file (only collection)" | `:119` / `:684-699` |
| 0x20 | 8 | rel ptr | "Path of file (only collection)" | `:130` / `:718-733` |
| 0x28 | 8 | rel ptr | "Message ID of CutInScene (only collection)" | `:141` / `:752-767` |
| 0x30 | 8 | rel ptr | "Preview" | `:152` / `:786-801` |
| 0x38 | 4 | u32 | written `0x5DC` (1500) when Secondary | `:933` |
| 0x3C | 4 (reads 2) | u16 | "Section ID" | `:89-95` / `:948` |
| 0x40 | 4 | i32 | Type: 1 = "Main", else "Secondary"; writer only sets 1 for Main (Secondary keeps blob value) | `:185` / `:942` |
| 0x44, 0x48 | 4+4 | u32 | Secondary: `4`, `1`; Main: `0`, `0` | `:929`, `:940-941` |
| 0x4C | 4 (reads 2) | u16 | **characode index** ("Characode ID") | `:82-88` / `:947` |
| 0x58 | 4 | u32 | `1` if any costume material set, else 0 | `:954`, `:969` |
| 0x60 | 8 | rel ptr | "Costume material 1 (optional)" | `:163` / `:820-835` |
| 0x68 | 4 | u32 | `5` / 0 | `:958`, `:970` |
| 0x70 | 8 | rel ptr | "Costume material 2 (optional)" | `:174` / `:854-869` |
| 0x78 | 4 | u32 | `10` / 0 | `:962`, `:971` |
| 0x80–0x8F | 16 | ? | preserved | `:565-571` |

- Bugs [V]: field `FilePath` is shadowed by a local of the same name while reading (`:130-139`); the FileName string is emitted only if *FilePath* is non-empty (`:669`); Cost1/Cost2 strings emitted only if *Preview* is non-empty (`:805`, `:839`); Copy always clones blob **index 1** (`:379`); the computed Type byte `o_a` is never written (`:872-878`).
- Copy (`:354-414`), Save (`:285-321`), Delete (`:430-…`), search by file name (`:252-283`). Labels `Tools/Tool_OugiFinishParamEditor.Designer.cs:158-396`.

## How these files link together to define a playable character

Identifiers:

1. **Characode string** (≤8 chars, e.g. `2nrt`) — the canonical character code; position in `characode.bin.xfbin` defines the **characode index** = 1-based position. Verified in all three generators: AddCharacter uses `CharacterCount` after `AddID` (`Functions/Tool_AddCharacter.cs:51-52`, stored into PSP `:131`), AddCostume uses `i+1` (`Functions/Tool_AddCostume.cs:171`), ImportCharacter uses `z+1` (`Functions/Tool_ImportCharacter.cs:503-506`). The editor list displays `(x+1):X2` (`Tools/Tool_CharacodeEditor.cs:96`).
   - Numeric index consumers [V]: PSP +0x04, skillCustomize +0x00, spSkillCustomize +0x00, spTypeSupport +0x00, player_icon +0x00, appearanceAnm +0x00, OugiFinish +0x4C (importer rewrites these, `Functions/Tool_ImportCharacter.cs:698`, `:861`, `:957`, `:1056`, `:1161`, `:1207`).
   - String consumers [V]: DPP +0x000 (`Functions/Tool_AddCharacter.cs:78`), awakeAura +0x00 and afterAttachObject +0x00 (importer matches them to the characode folder name, `Functions/Tool_ImportCharacter.cs:1100`, `:1240`).
2. **duelPlayerParam entry** (`<code>prm_bas`) — battle stats, assists, items, and the **20 costume model slots** (+ 20 awakening models). Costume *slot index* (0..19) is referenced by PSP `OptA` "Costume Slot ID" (`Functions/Tool_AddCostume.cs:113`) and player_icon +0x04 (`Functions/Tool_AddCostume.cs:179` → `Tools/Tool_IconEditor.cs:264-287`). appearanceAnm's 20 "Costumes" flags line up with these 20 slots [I].
3. **PSP CharacterID** = characode + 2 hex digits (`2nrt00`, `2nrt01`, …), generated as max existing suffix + 1 (`Functions/Tool_AddCharacter.cs:113-129`, `Functions/Tool_AddCostume.cs:96-112`). It is the key that **characterSelectParam** +0x00 points to (`Functions/Tool_AddCharacter.cs:158-159`, `Functions/Tool_AddCostume.cs:140-141`).
4. **PresetID** (PSP +0x00, u16) — unique per PSP row (smallest unused, `Tools/Tool_PlayerSettingParamEditor.cs:216-226`). Referenced by **unlockCharaTotal** +0x00 (importer adds `AddID_Importer(new_presetID, 1)`, `Functions/Tool_ImportCharacter.cs:673`, `:714`) and by other PSP rows' `OptE` "Reference ID to main Preset ID" (importer remaps OptE when renumbering, `Functions/Tool_ImportCharacter.cs:649-653`).
5. **Roster slot** = (page, position, costume) in characterSelectParam; a new costume gets `max(costume at same page/pos) + 1` (`Functions/Tool_AddCharacter.cs:164-176`).
6. **Message IDs** — referenced by name strings in spTypeSupport ("Arrow name (message ID)", `Tools/Tool_spTypeSupportParamEditor.Designer.cs:236`) and OugiFinish (+0x00, +0x28 labels); messageInfo stores only CRC32(ID) (`Main.cs:1805-1817`) [link V by labels; game-side lookup I].
7. Skill-name strings in skillCustomize/spSkillCustomize and awakening action in DPP ("from conditionparam") refer into the character's own prm/condition data [I from labels; not cross-checked by the tools].

Minimum set the tool's "Add new character" touches [V]: characode (append) → DPP (clone base, set code, costume[0], prm_bas name) → PSP (clone base row, new PresetID, CharacterID `<code>NN`, OptA = 0, characode index) → characterSelectParam (clone, name = PSP ID, page/pos, costume index) (`Functions/Tool_AddCharacter.cs:22-182`). The tool then tells the user to also install ModdingAPI, add a prm_load file and add **skillCustomizeParam** and **spSkillCustomizeParam** entries manually (`Functions/Tool_AddCharacter.cs:184`). "Add costume" touches DPP (first empty slot of 20 + awakening model) → PSP (new row, OptA = slot) → characterSelectParam → player_icon (`Functions/Tool_AddCostume.cs:30-185`). The full importer additionally merges unlockCharaTotal, skill/spSkill/spTypeSupport, awakeAura, player_icon, appearanceAnm, afterAttachObject, messageInfo (per language) and patches `specialCondParam`/`partnerSlotParam` characode at byte 0x17 (`Functions/Tool_ImportCharacter.cs:489-1510`, `:517`, `:524`).

## Differences in NSUNS4-ModManager/ToolBoxCode

- Same parsers, ported to namespace `NSUNS4_ModManager.ToolBoxCode` with `MainFunctions` helpers; only Open / ConvertToFile / SaveFileAs / Close survive (no UI Add/Remove/Edit) except `Characode.AddID` (`MM/Tool_CharacodeEditor_code.cs:120-123`) and `UnlockCharaTotal.AddID_Importer` (`MM/Tool_UnlockCharaTotalEditor_code.cs:20`). Callers live outside this folder (e.g. `NSUNS4-ModManager/MainWindow.xaml.cs:339`).
- `XfbinParser` is logically identical (diff = formatting/namespace only).
- An automated offset-set comparison of every read/write offset found **no layout differences** for characode, DPP, PSP, roster, unlock, skill, spSkill, icon, messageInfo, awakeAura, appearanceAnm, afterAttachObject; differences are only removed legacy builders (PSP `__ConvertToFile`, roster `C_onvertToFile`, DPP 760-byte template).
- **spTypeSupportParam is improved in MM**: per direction it reads/writes the extra bool at block+0x10 (absolute +0x20/+0x48/+0x70/+0x98, `upSkill_unk4` …) and renames block+0x08 from "Unknown" to `EnableInGround` (`MM/Tool_spTypeSupportParamEditor_code.cs:81-83`, `:90-92`, `:99-101`, `:108-110`; writer `:222-245`). TB drops those dwords.
- Bugs carried over unchanged [V]: spSkill Ult-4 CUC from Ult-3 (`MM/Tool_SpSkillCustomizeParamEditor_code.cs:179`), Awa-air priority from Skill6-air (`MM/Tool_SkillCustomizeParamEditor_code.cs:426`), icon stale ExNinjutsu pointer (`MM/Tool_IconEditor_code.cs:263-273`), awakeAura OR condition (`MM/Tool_AwakeAuraEditor.cs:566`), afterAttach mesh-gated bone strings (`MM/Tool_afterAttachObject_code.cs:238`), messageInfo `79 77 77` trailer (`MM/Tool_MessageInfoEditor_code.cs:274`). MM's spSkill keeps `WeirdValues` at 24 bytes (`MM/Tool_SpSkillCustomizeParamEditor_code.cs:148`) and never overwrites it (no Save-entry path).
- MM has **no OugiFinishParam** parser.
