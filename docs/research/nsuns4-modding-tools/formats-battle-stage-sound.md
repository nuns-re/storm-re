## Scope, sources, citation legend

Read-only analysis of TheLeonX's NSUNS4 Toolbox (C#, WinForms) plus the trimmed parser copies in the NSUNS4 ModManager. Both repos untouched.

Citation prefixes (all under `/Users/henrybar-or/Documents/GitHub/storm-story/refs/`):

| Prefix | Path |
|---|---|
| `TB/` | `NSUNS4-Toolbox/NSUNS4_Character_Manager/` |
| `MM/` | `NSUNS4-ModManager/ToolBoxCode/` |
| `MMW/` | `NSUNS4-ModManager/MainWindow.xaml.cs` (merge logic; used only for cross-reference evidence) |
| `XL/` | `xfbin_lib/xfbin/structure/br/` (SutandoTsukai181 xfbin_lib, used only to corroborate container semantics) |
| `NSC/` | `NSC-Toolbox/` (TheLeonX's later toolbox; one corrected helper cited) |

Tags: **[V]** = verified directly from the cited code (including decoding the hardcoded header byte arrays). **[I]** = inference (meaning, intent or game behaviour not proven by the code). **[X]** = from an external reference (xfbin_lib), not from the Toolbox.

Header arrays were decoded by dumping every `new byte[N]{...}` literal; offsets below are file offsets unless marked "rel".

---

## 1. Helper semantics (endianness, byte splicing)

Toolbox helpers live in `TB/Main.cs`; ModManager copies are in `MM/MainFunctions.cs`. Same names and behaviour except where noted.

| Helper | Semantics | Cite |
|---|---|---|
| `b_ReadByteArray(a, idx, n)` | Copies `a[idx..idx+n)`. | `MM/MainFunctions.cs:10-16`, `TB/Main.cs:265` |
| `b_byteArrayToInt` | **LE** u32: `a0 + a1<<8 + a2<<16 + a3<<24` (signed int result). | `MM/MainFunctions.cs:28-31`, `TB/Main.cs:287-291` |
| `b_byteArrayToIntRev` | **BE** u32: `a3 + a2<<8 + a1<<16 + a0<<24`. | `MM/MainFunctions.cs:38-40`, `TB/Main.cs:300-303` |
| `b_byteArrayToIntTwoBytes` | LE u16. | `MM/MainFunctions.cs:32-34` |
| `b_byteArrayToIntRevTwoBytes` | **Bug:** indexes `[3]` and `[2]` of a 2-byte array, so `b_ReadIntRevFromTwoBytes` always throws `IndexOutOfRange`. | `MM/MainFunctions.cs:35-37,48-50`, `TB/Main.cs:296-299,313-316` |
| `b_ReadInt` / `b_ReadIntRev` | Read 4 bytes then LE / BE convert. | `MM/MainFunctions.cs:42-53` |
| `b_ReadFloat` | `BitConverter.ToSingle`, which is host-endian (LE on x86). | `MM/MainFunctions.cs:55-58` |
| `b_ReadString(a, idx, count=-1)` | `count==-1` reads up to NUL. **Bug:** with a count it loops `x=idx; x<count`, so `count` acts as an absolute end index and NULs are not skipped. | `MM/MainFunctions.cs:60-80` (loop `:73`), `TB/Main.cs:328-357` (loop `:349`) |
| `b_ReadString2(a, idx, count=-1)` | Same, but the count path is correct (`x < idx+count`). With a count it still copies NULs into the string. | `MM/MainFunctions.cs:81-101` (`:94`), `TB/Main.cs:358-387` (`:379`) |
| `b_ReplaceBytes(a, src, idx, Invert=0[, Count])` | In-place overwrite of `a[idx..]` with `src`. `Invert!=0` writes `src` reversed, which is how LE `BitConverter` output becomes **BE** (all xfbin size fields are written this way). ModManager adds an optional `Count` (limits the bytes written; with Invert it reads from the end of `src`). The Toolbox version has no `Count`. | `MM/MainFunctions.cs:102-119`, `TB/Main.cs:388-405` |
| `b_ReplaceString(a, s, idx, Count)` | Writes ASCII chars and pads with 0 up to `Count`. | `MM/MainFunctions.cs:121-136` |
| `b_AddBytes(a, src, Reverse=0, index=0, count=-1)` | Returns a new array, `a` followed by `src[index .. count)`. **`count` is an END index, not a length**; the `index+count` version is commented out. `Reverse=1` appends `src[len-1-x]` for `x=index..count`, i.e. reversed (BE). `count=-1` means `src.Length`. | `MM/MainFunctions.cs:160-182` (`:168`,`:177`), `TB/Main.cs:465-494` (`:475`,`:487`) |
| `b_AddInt` / `b_AddFloat` | Append LE 4 bytes. | `MM/MainFunctions.cs:184-191,228-235` |
| `b_AddString(a, s, count=-1)` | Appends ASCII (no NUL), then zero-pads up to `count` total chars. | `MM/MainFunctions.cs:217-226` |
| `b_StringToBytes(hex)` | Hex string to bytes, ignoring spaces. | `MM/MainFunctions.cs:193-215` |
| `b_FindBytes(a, pat, idx=0)` | Linear search, first match index or -1. Loop bound `a < actual.Length - bytes.Length`, so a match ending exactly at EOF is missed (off-by-one). | `MM/MainFunctions.cs:237-263`, `TB/Main.cs:559-590` |
| `b_FindBytesBool` / `b_FindString` | Bool and string variants with the same off-by-one. | `MM/MainFunctions.cs:264-319` |
| `b_FindBytesList` | All matches; next search starts at `last+1` (overlapping matches allowed). | `MM/MainFunctions.cs:320-334`, `TB/Main.cs:657-673` |
| `crc32(str)` | MSB-first CRC-32, poly `0x4C11DB7`, init `0xFFFFFFFF`, final NOT (CRC-32/BZIP2 parameters [I]). Returns **LE** bytes. Used for messageInfo CRC IDs. | `MM/MainFunctions.cs:335-359`, `TB/Main.cs:1787-1817`; usage `TB/Tools/Tool_MessageInfoEditor.cs:396`, `MMW:831` |
| `XfbinParser.FindBytes` | Separate implementation without the EOF off-by-one. | `TB/XfbinParser.cs:187-224` |

Convention [V]: every xfbin container field (header, chunk table, chunk sizes) is **big-endian**. Every payload field inside the Storm 4 binaries documented here is **little-endian**, except the NUT/NTP3 texture data (BE) and the moveset `prm_hit` count (BE, section 9).

---

## 2. XFBIN / NUCC container (`XfbinParser.cs`)

### 2.1 Header (0x44 bytes, BE)

| Off | Size | Meaning | Evidence |
|---|---|---|---|
| 0x00 | 4 | Magic `NUCC` (`4E 55 43 43`) | header arrays, e.g. `TB/Tools/Tool_cmnparamEditor.cs:430`; nus3bank checks `"NUCC"` at `TB/Misc/Tool_nus3bankEditor_v2.cs:111` [V] |
| 0x04 | 4 | NUCC version: `0x79` (121) in cmnparam, battleParam, StageInfo, nus3bank; `0x63` (99) in conditionprm/damageeff/damageprm/effectprm/privateCamera | decoded arrays [V] |
| 0x08 | 8 | zero | [V] |
| 0x10 | 4 | Chunk-table size, counted from 0x1C to the end of the chunk-map-indices array | checked arithmetically against every template (e.g. cmnparam `0x1C+0x110=0x12C`) [V]; same meaning in `XL/br_xfbin.py:112` [X] |
| 0x14 | 4 | `3` ("min page size") | [V] value; name from `XL/br_xfbin.py:113` [X] |
| 0x18 | 2 | Version repeated (`0x0079` / `0x0063`) | [V] |
| 0x1A | 2 | unk: cmnparam `0x4500`, 0x63 files `0x4000`, battleParam `0x0000` | [V] verbatim |
| 0x1C | 4 | Chunk-type count | `TB/XfbinParser.cs:28-31` [V] |
| 0x20 | 4 | Chunk-type string block size | `TB/XfbinParser.cs:33-36` [V] |
| 0x24 | 4 | File-path count, **including** the leading empty string | `TB/XfbinParser.cs:67-70` (subtracts 1) [V] |
| 0x28 | 4 | File-path block size | `TB/XfbinParser.cs:62-65` [V] |
| 0x2C | 4 | Chunk-name count, including the leading empty string | `TB/XfbinParser.cs:101-104` [V] |
| 0x30 | 4 | Chunk-name block size | `TB/XfbinParser.cs:96-99` [V] |
| 0x34 | 4 | Chunk-map count | decoded templates [V]; not read by XfbinParser |
| 0x38 | 4 | Chunk-map block size (count×12) | `TB/XfbinParser.cs:132-135` ("Bin1") [V] |
| 0x3C | 4 | Chunk-map-indices count | templates [V]; read only by `NSC/XfbinParser.cs:150-152` |
| 0x40 | 4 | Chunk-map-references count (8-byte entries) | read as "AnimWierd" at `TB/XfbinParser.cs:153-156` but never used. Meaning per `XL/br_xfbin.py:156,175-176` [X] |

### 2.2 Chunk table (begins 0x44)

1. **Chunk types**: NUL-terminated ASCII strings, `count = hdr[0x1C]`, starting at `0x44` (`GetNuccSectionIndex`, `TB/XfbinParser.cs:23-26,38-53`). Templates contain `nuccChunkNull`, `nuccChunkBinary`, `nuccChunkPage`, `nuccChunkIndex` [V].
2. **File paths**: block at `0x44 + typeSize` (`:57-60`). The first string is empty (a single `00`); `GetPathList` skips one byte and reads `count-1` strings (`:72-87`) [V]. Example paths: `bin/pair_spl_snd.bin`, `bin/player_snd.bin` (cmnparam), `D:/NSW/param/player/Converter/bin/conditionprm.bin`, `D:/user/narutoNext4_trunk/param/player/Converter/bin/damageeff.bin`, `bin_le/x64/battleParam.bin` [V, from the templates].
3. **Chunk names**: block at `pathIdx + pathSize` (`:91-94`), again with a leading empty string. **Bug [V]:** `GetNameList` skips the empty string but still reads the full `count` (`:106-121`), so the list ends with one extra string read from padding or the chunk maps (usually `""`). `GetPathList` subtracts 1 correctly.
4. Pad to a 4-byte boundary (`GetBin1SectionIndex`, `:125-130`) [V].
5. **Chunk maps**: `count = hdr[0x34]`, 12 bytes each, `{u32 typeIdx, u32 pathIdx, u32 nameIdx}`. Decoded from the cmnparam template: `(0,0,0)` Null, `(1,1,1)` Binary `pair_spl_snd`, `(2,0,2)` Page `Page0`, `(3,0,3)` Index `index`, `(1,2,4)` Binary `player_snd` [V by decoding; field names agree with `XL/br_xfbin.py:261-265`].
6. **Chunk-map references**: `count = hdr[0x40]` × 8 bytes `{u32 nameIdx, u32 mapIdx}` [X `XL/br_xfbin.py:272-275`]. All Toolbox templates have count 0.
7. **Chunk-map indices**: `count = hdr[0x3C]` × u32. One slice per page. cmnparam: `0,1,2,3, 0,4,2,3` [V].

**`GetBin2SectionSize` heuristic [V]:** "Bin2" (items 6 and 7) is computed as `GetPathCount × 0x10` (`TB/XfbinParser.cs:145-148`), not from the header. That only holds when each path has its own page with exactly 4 map indices and there are no references. TheLeonX's later `NSC/XfbinParser.cs:150-157` (`GetBin2SectionSize2` = `hdr[0x3C]×4`) fixes the indices part but still ignores references. `GetFileSectionIndex = Bin2Index + Bin2Size` (`TB/XfbinParser.cs:160-163`) is meant to be the first chunk. Consumers: TextureReplacer (`TB/Misc/Tool_TextureReplacer.cs:110,115`), PathList (`TB/Misc/Tool_PathList.cs:39-44`), PlayerSettingParam (`TB/Tools/Tool_PlayerSettingParamEditor.cs:332-371`).

### 2.3 Chunks and pages

Chunk header, 12 bytes BE: `u32 size` (payload size, header excluded), `u32 mapIndex`, `u16 version`, `u16 unk` [V from templates; layout matches `XL/br_xfbin.py:284-290`].

- `mapIndex` is **page-local**: it indexes the current page's slice of the chunk-map-indices array. In the cmnparam template both binary chunks carry `mapIndex=1` but resolve to maps 1 and 4 [V by decoding; semantics `XL/br_xfbin.py:186-188`].
- The 2-byte `unk` after the version is not constant. 0x63 templates use `0x0063 0x4200` on Null/Binary chunks; 0x79 templates use `0x0079 0x0000`. Page chunks use `…0x1900` (0x63) or `…0x1800` (0x79) [V verbatim].
- **nuccChunkNull**: `00000000 00000000 0079 0000`. 0x79 templates (cmnparam, battleParam) start with **two** Null chunks (one file-level and one starting page 0); 0x63 templates have one [V]. xfbin_lib also writes the extra first-page null (`XL/br_xfbin.py:39-42`) [X].
- **nuccChunkBinary** payload: `u32 BE innerSize` followed by `innerSize` bytes of game data. Chunk `size = innerSize + 4` [V; see the per-file tables below].
- **nuccChunkPage** ends each page: `00000008 00000002 00{ver} {18|19}00` followed by an 8-byte payload `00000004 00000000`. The payload is (page map-index count incl. Index = 4, reference count = 0) [V bytes; meaning `XL/br_nucc.py:62-71`]. **nuccChunkIndex is never written as a chunk**; it exists only in the map [V; `XL/br_xfbin.py:60-61`].

Every single-page PRM writer ends the file with these exact 20 bytes:

- 0x63 files: `00 00 00 08 00 00 00 02 00 63 19 00 00 00 00 04 00 00 00 00`, e.g. `TB/Tools/Tool_conditionprmEditor.cs:446-452`
- 0x79 files: `00 00 00 08 00 00 00 02 00 79 18 00 00 00 00 04 00 00 00 00`, e.g. `TB/Tools/Tool_battleParamEditor.cs:1840-1846`, StageInfo `TB/Misc/Tool_StageInfoEditor.cs:3164`, nus3bank `TB/Misc/Tool_nus3bankEditor_v2.cs:1183`

### 2.4 Other XfbinParser functions

- `GetHeader`: first 0x44 bytes (`TB/XfbinParser.cs:16-19`).
- `GetNuccPackList`: chunk-type names (`:38-53`).
- `WriteStringSection` emits `00 str 00` per string (`:166-178`). That is **not** the on-disk layout (on disk: one leading `00`, then `str 00`), and it is unused in the Toolbox [V by grep].
- `FindString` / `FindBytes`: ASCII / byte search, used by MovesetCoder to locate chunks by header bytes (`:181-224`).

ModManager differences: `MM/XfbinParser.cs` is byte-for-byte the same logic (namespace `NSUNS4_ModManager.ToolBoxCode`, calls `MainFunctions.*`, no `System.Windows.Forms`) [V by diff].

### 2.5 Shared save pattern of the PRM editors [V]

All PRM editors except StageInfo **do not copy the file's own header on save**. They emit a hardcoded template (header, chunk table, Null chunk(s), binary chunk header, first payload bytes), zero-fill `count × entrySize`, write the fields, patch the BE sizes and the LE count, and append the 20-byte Page chunk. So the paths and names in the output always come from TheLeonX's template, and bytes the editor does not model are written as zero.

Save always deletes and recreates `<file>.backup` first, e.g. `TB/Tools/Tool_conditionprmEditor.cs:253-264`.

| File | NUCC ver | Template len | Chunk size @ (BE) | Inner size @ (BE) | Count @ | Entries @ | Entry size | Template count / inner (consistent?) |
|---|---|---|---|---|---|---|---|---|
| cmnparam page 1 (`pair_spl_snd`) | 0x79 | 0x156 | 0x144 | 0x150 | 0x154 u16 LE | 0x156 | 0xA4 | 0x2E / 0x1D7A = 2+46×0xA4 ✓ |
| cmnparam page 2 (`player_snd`) | 0x79 | +0x32 block | P−0x12 | P−0x6 | P−0x2 u16 LE | P | 0x3E4 | 0xE4 / 0x37712 = 2+228×0x3E4 ✓ |
| conditionprm | 0x63 | 0x130 | 0x11C | 0x128 | 0x12C u32 LE | 0x130 | 0xB0 | 0x1DC / 0x14744 = 4+476×0xB0 ✓ |
| damageeff | 0x63 | 0x13C | 0x128 | 0x134 | 0x138 u32 | 0x13C | 0x24 | 0xA2 / 0x16CC ✓ |
| effectprm | 0x63 | 0x13C | 0x128 | 0x134 | 0x138 u32 | 0x13C | 0x88 | 0x1C6 / 0xF134 ✓ |
| damageprm | 0x63 | 0x128 | 0x114 | 0x120 | 0x124 u32 | 0x128 | 0xA0 | 0x51C / 0x33380, which is **0x200 more** than 4+1308×0xA0 [V arithmetic]. Probably trailing data that this editor drops on save [I] |
| privateCamera (ModManager) | 0x63 | 0x144 | 0x130 | 0x13C | 0x140 u32 | 0x144 | 0x2C | 0xE6 / 0x278C ✓ |
| battleParam | 0x79 | 0x12C | 0x10C | 0x118 | 0x120 u32 | 0x12C | 0x110 + heap | 0x202 / 0x71F50 (variable) |
| StageInfo | from file | file prefix | FilePos−0x10 | FilePos−0x4 | FilePos+0x4 u32 | FilePos+0x10 | 0x130 + heap | n/a |

(P = start of the player_snd entries.)

---

## 3. `sound/cmnparam.xfbin` (Tool_cmnparamEditor)

Game path `data_win32\sound\cmnparam.xfbin` (`TB/Main.cs:1875`). Two pages, two `nuccChunkBinary` chunks: `bin/pair_spl_snd.bin` ("Team UJ sound settings") and `bin/player_snd.bin` ("Player sound settings") (tab labels `TB/Tools/Tool_cmnparamEditor.Designer.cs:184,232`) [V].

Read path [V]:
- TUJ count is a u16 LE at **340 (0x154)**; entries start at 342 (0x156) (`TB/Tools/Tool_cmnparamEditor.cs:159-162`).
- Player block: `PlayerSPosition = end of last TUJ entry + 0x30`, u16 count there, entries at `+2` (`:178-184`). **Bug:** if the TUJ count is 0, `PlayerSPosition` stays 0 and the parse is wrong [V].
- Strings are read with `b_ReadString2(idx)`, NUL-terminated and unbounded (`:165-169,186-201`).

### 3.1 `pair_spl_snd` entry (0xA4), "TUJ" = Team Ultimate Jutsu [I]

| Rel | Type | Field / UI label | Cite |
|---|---|---|---|
| 0x00 | f32 | value, UI "ID" (a float stored as an ID) | `:164`, Designer `:280` |
| 0x04 | char[0x20] | `_ev` sound file name | `:165`, Designer `:297` |
| 0x24 | char[0x20] | CutIn section name inside the `_ev` file | `:166`, Designer `:306` |
| 0x44 | char[0x20] | Atk section name | `:167`, Designer `:323` |
| 0x64 | char[0x20] | "Name of TUJ 1 (?)" | `:168`, Designer `:340` |
| 0x84 | char[0x20] | "Name of TUJ 2 (?)" | `:169`, Designer `:357` |

### 3.2 `player_snd` entry (0x3E4)

| Rel | Type | Field / UI label | Read | Write |
|---|---|---|---|---|
| 0x000 | char[0x20] | characode (e.g. `1nrt` [I]) | `:186` | `:496-504`. Empty or `"NULL"` makes the **whole entry stay zero** (`continue`) |
| 0x020 | char[0x20] | Pl sound file name | `:187` | `:506-519`, **also copied to 0x040**; empty → `"NULL"` |
| 0x040 | char[0x20] | duplicate of 0x020 | not read | `:510,517` |
| 0x060 | char[0x20] | Pl sound file for awakening | `:188` | `:521-531` |
| 0x080 | char[0x20] | Pl sound file for awakening 2 | `:189` | `:532-542` |
| 0x0A0…0x1E0 | 11 × char[0x20] | unknown | not read | forced to `"NULL"` (`:543-556`), so **original data is lost** |
| 0x200 | char[0x20] | Player SFX `_ev` sound file | `:190` | `:557-569`, duplicated to 0x220 |
| 0x220 | char[0x20] | duplicate of 0x200 | – | `:561,567` |
| 0x240, 0x260 | char[0x20] | unknown | – | forced `"NULL"` (`:570-573`) |
| 0x280 | char[0x20] | Ult SFX `_ev` file | `:191` | `:574-584` |
| 0x2A0 / 0x2C0 | char[0x20] | Ult 1 CutIn / Atk section | `:192-193` | `:585-606` |
| 0x2E0 / 0x300 | char[0x20] | Ult 2 CutIn / Atk | `:194-195` | `:607-628` |
| 0x320 / 0x340 | char[0x20] | Ult 3 CutIn / Atk | `:196-197` | `:629-650` |
| 0x360 / 0x380 | char[0x20] | Ult Alt CutIn / Atk | `:198-199` | `:651-672` |
| 0x3A0 | char[0x20] | Partner characode sound | `:200` | `:673-683` |
| 0x3C0 | char[0x20] | Partner awakening characode sound | `:201` | `:684-694` |
| 0x3E0 | 4 | unknown | – | left zero |

Strings are written with no length check; anything over 0x20 chars overflows into the next field [V `:498-499` etc.].

### 3.3 Save layout (`ConvertToFile`, `:426-730`)

- 342-byte template (`:428-431`), which contains two Null chunks (0x12C, 0x138), Binary chunk header @0x144, inner size @0x150, count @0x154.
- TUJ zero-fill and writes (`:435-479`).
- 0x32-byte inter-page block (`:481-487`): Page chunk + payload `(4,0)`, Null chunk, Binary chunk header (`00 03 77 16`, local map idx 1, `0079 0000`), inner size `00 03 77 12`, count `E4 00`.
- Player zero-fill and writes (`:488-695`).
- Sizes patched BE: TUJ chunk = `2+n×0xA4+4` @0x144, inner @0x150, count u16 @0x154. Player chunk @P−0x12, inner @P−6, count @P−2 (`:696-720`).
- Trailer `00000008 00000002 0079 1800 00000004 00000000` (`:722-728`).

Editor features [V]:

| Action | TUJ | Player |
|---|---|---|
| "Copy" (append a copy of the form values at the end) | `:78-94` | `:266-291` |
| "Save" (in place) | `:63-76` | `:304-327` |
| "Delete" | `:46-61` | `:329-354` |
| Search | `:96-105` | `:293-302` |

On form load it auto-opens `Main.cmnparamPath` (`:732-736`).

Cross-refs:
- Player entries are keyed by **characode string**. ModManager merges mod entries by matching `Player_Characode_List[c].Contains(characodeName)` (`MMW:2214-2230`), otherwise appends (`MMW:2238`) [V].
- The `*FileName` fields name per-character sound xfbins (`sound/PC/<name>.xfbin`, i.e. the `_pl` nus3bank banks) and the `_ev` cut-in banks [I].

---

## 4. `spc/conditionprm.bin.xfbin` (Tool_conditionprmEditor), status conditions

Game path `data_win32\spc\conditionprm.bin.xfbin` (`TB/Main.cs:1878`). Count u32 LE @0x12C, entries @0x130, 0xB0 each (`TB/Tools/Tool_conditionprmEditor.cs:107-109`) [V].

| Rel | Type | Field / UI label | Cite (read; write) |
|---|---|---|---|
| 0x00 | char[0x40] | Condition name (matched by the exe; "Sections which aren't listed in exe will not work") | `:111`; `:307-309`; label Designer `:228` |
| 0x40 | i32 | Duration ("works for awakening/effect") | `:112`; `:310-313` |
| 0x44 | f32 | ATK | `:113`; `:314-317` |
| 0x48 | f32 | DEF | `:114`; `:318` |
| 0x4C | f32 | SPD | `:115`; `:322` |
| 0x50 | f32 | Support ATK (`SPT_ATK`) | `:116`; `:326` |
| 0x54 | f32 | HP Recover | `:117`; `:330` |
| 0x58 | f32 | Poison | `:118`; `:334` |
| 0x5C | f32 | Chakra recover | `:119`; `:338` |
| 0x60 | f32 | Chakra shave | `:120`; `:342` |
| 0x64 | f32 | Chakra revival | `:121`; `:346` |
| **0x68** | 4 | **not modelled**, zeroed on save | gap between `:121` and `:122` |
| 0x6C | f32 | Chakra drain | `:122`; `:350` |
| 0x70 | f32 | Chakra | `:123`; `:354` |
| 0x74 | f32 | Chakra usage | `:124`; `:358` |
| 0x78 | f32 | Support | `:125`; `:362` |
| 0x7C | f32 | Team | `:126` |
| 0x80 | f32 | Guard break | `:127`; `:370-373` |
| 0x84 | f32 | Dodge | `:128`; `:374-377` |
| 0x88 | u16 bool | Projectile resistance | `:129`; `:378-381` |
| 0x8A | u16 bool | Auto-dodge | `:130`; `:382` |
| 0x8C | u16 bool | Seal | `:131`; `:386` |
| 0x8E | u16 bool | Sleep | `:132`; `:390` |
| 0x90 | u16 bool | Stun | `:133`; `:394` |
| 0x92 | u16 | Flashing type: 0 = disable, 2 = enable flashy effect, 3 = "Disable Flashy Effect, but leave color" | `:135`; `:398-401`; UI map `:535-540,492-500`; items Designer `:758-761` |
| 0x94/0x98/0x9C | f32×3 | Flash colour R/G/B (0–255 values held as floats; colour picker casts them to byte) | `:136-138`; `:402-413`; picker `:55-84` |
| 0xA0 | f32 | unk 1 | `:139`; `:414` |
| 0xA4 | f32 | Flashing interval | `:140`; `:418` |
| 0xA8 | f32 | unk 2 | `:141`; `:422` |
| 0xAC | f32 | Opacity | `:142`; `:426-429` |

Save: template 0x130 (`:293-296`), zero-fill (`:300-302`), `Section_size = 4 + n×0xB0`. Chunk size BE @0x11C, inner @0x128, count LE @0x12C (`:433-444`), trailer (`:446-452`).

Editor bugs [V]:
- **"Copy"** (`button1`, `:504-549`) never appends to `ConditionR/G/B_channel_List`, so the next save throws `ArgumentOutOfRange` in `ConvertToFile` (`:402`).
- **"Delete"** (`:551-588`) does not remove those three lists either, so colours shift onto the wrong entries.

Cross-ref: names must match strings the exe looks up. These are presumably referenced by name from moveset/skill data [I].

---

## 5. `spc/damageeff.bin.xfbin` (Tool_damageeffEditor), hit effects

Game path `data_win32\spc\damageeff.bin.xfbin` (`TB/Main.cs:1877`). Count u32 @0x138, entries @0x13C, 0x24 each (`TB/Tools/Tool_damageeffEditor.cs:71-73`) [V].

| Rel | Type | Field (UI label) | Cite |
|---|---|---|---|
| 0x00 | i32 | Hit ID (primary key) | `:75`; `:200-203` |
| 0x04 | i32 | Extra Hit ID (refers to another damageeff Hit ID) | `:76` |
| 0x08 | i32 | Extra Sound: −1 = "No sound", else index into a fixed list of 51 names `S_book`…`S_omoideChange` (combobox index − 1) | `:77`; `:264-267,281,301`; list Designer `:229-280` |
| 0x0C | i32 | EffectPrm ID (→ effectprm 0x00) | `:78` |
| 0x10 | i32 | Sound ID | `:79` |
| 0x14 | i32 | unk1 ("optional") | `:80` |
| 0x18 | i32 | unk2 ("optional") | `:81` |
| 0x1C | i32 | Extra EffectPrm ID ("don't work") | `:82`; label Designer `:410` |
| 0x20 | 4 | **not modelled**, zeroed on save | – |

Save: template 316 B (`:186-189`), `Section_size=4+n×0x24`, chunk @0x128, inner @0x134, count @0x138 (`:235-246`), trailer (`:250-256`). "Copy" appends (`:276-294`), "Save" edits (`:296-310`), "Delete" (`:30-47`), "Hex values" toggles hex display (`:331-350`) [V].

Cross-refs [V from ModManager merge]:
- **Hit ID** is what moveset `*prm.bin.xfbin` movement entries reference via a **u16 LE at entry offset 0x82** (entries longer than 0x40 bytes). ModManager renumbers mod Hit IDs to `max+1` and patches those bytes (`MMW:2335-2369`).
- **EffectPrm ID** references `effectprm.EffectPrmID`. ModManager renumbers effectprm IDs to `max+1` and rewrites damageeff `EffectPrmId` (`MMW:2305-2330`).
- Sound ID most likely indexes the `btlcmn` nus3bank TONE table [I]. The S_ name list probably comes from a system sound bank [I].

---

## 6. `spc/damageprm.bin.xfbin` (Tool_damageprmEditor)

Game path `data_win32\spc\damageprm.bin.xfbin` (`TB/Main.cs:1879`). Count u32 @0x124, entries @0x128 (296), 0xA0 each (`TB/Tools/Tool_damageprmEditor.cs:49-52`) [V].

| Rel | Type | Field | Cite |
|---|---|---|---|
| 0x00 | char[0x40] | Damage name/ID string (key) | `:53`; `:120-122` |
| 0x40 | byte[0x60] | Values, **opaque** (kept as raw bytes) | `:54`; `:123-125` |

Behaviour [V]:
- OpenFile drops entries whose name is `""` (`:55-58`), but then populates the listbox for the **original** count (`:61-64`), which throws if any name was empty.
- Save writes `count = list.Count`, chunk @0x114, inner @0x120, count @0x124 (`:128-140`), trailer `:141-147`.
- **UI only wires "Open"**. Save, Save As and Close exist in the menu but have no handlers (Designer `:63` is the only `Click +=`); there are no field editors.

The 0x200-byte template discrepancy is noted in §2.5.

Cross-ref: ModManager merges by name, adding new names and overwriting values when the name already exists (`MMW:2394-2406`) [V]. Moveset hits reference these names [I].

---

## 7. `spc/effectprm.bin.xfbin` (Tool_effectprmEditor), hit-effect list

Game path `data_win32\spc\effectprm.bin.xfbin` (`TB/Main.cs:1876`). Count u32 @0x138, entries @0x13C, 0x88 each (`TB/Tools/Tool_effectprmEditor.cs:91-93`) [V].

| Rel | Type | Field | Cite |
|---|---|---|---|
| 0x00 | i32 | Effect ID (key; referenced by damageeff 0x0C) | `:95`; `:208-211` |
| 0x04 | i32 | Effect Type (UI max 65535) | `:96`; `:212-215`; Designer `:189-196` |
| 0x08 | char[0x40] | Effect path (xfbin path; UI `MaxLength=63`) | `:97`; `:216-218`; Designer `:203` |
| 0x48 | char[0x40] | Animation name inside that xfbin | `:98`; `:219-221` |

Save: template 316 B (`:194-197`), chunk @0x128, inner @0x134, count @0x138 (`:226-237`), trailer (`:241-247`). "Copy" (`:26-39`), "Save" (`:41-53`), "Delete" (`:55-68`), search (`:266-275`) [V].

---

## 8. `spc/privateCamera.bin.xfbin` (ModManager `Tool_privateCamera_code.cs`)

Path `data_win32\spc\privateCamera.bin.xfbin` (`MMW:329`). There is no Toolbox editor.

- Count u32 @0x140, entries @0x144, 0x2C each, made of 11 × f32 `unk1..unk11` (`MM/Tool_privateCamera_code.cs:59-75`) [V]. Meaning unknown; per-character camera parameters [I].
- Save: 0x144-byte template (path `D:/user/narutoNext4_trunk/param/player/Converter/bin/privateCamera.bin`, name `privateCamera`) (`:107-110`). Inner size BE @0x13C = `file.Length − 0x140`, chunk BE @0x130 = inner+4, count LE @0x140 (`:132-140`), 0x63 trailer (`:142-148`) [V].
- Cross-ref [V]: **the entry index is `characodeID − 1`**. ModManager replaces `privateCameraParam[CharacodeID-1]` for replacement mods and appends otherwise. A missing mod file appends a default entry with all fields −1 (`MMW:1734-1750`; defaults `MM/Tool_privateCamera_code.cs:19-29`).

---

## 9. `rpg/WIN64/battleParam.xfbin` (Tool_battleParamEditor, "Story Mode Editor")

Game path `data_win32\rpg\WIN64\battleParam.xfbin` (`TB/Main.cs:1871`). Form title "Story Mode Editor" (Designer `:2221`).

Binary payload layout from the template (`TB/Tools/Tool_battleParamEditor.cs:1175-1178`) [V]:
- inner size BE @0x118
- `u32 0x3F0` (1008, a format version [I]) @0x11C
- `u32 count` @0x120
- `u64 8` @0x124: relative offset to the first entry, so entries start at 0x12C

Count is read @0x120 (`:190`). Entry `i` is at `0x12C + 0x110·i` (`:192`).

**Pointer encoding [V]:** each pointer is a u64 slot whose low 4 bytes hold a signed LE offset **relative to the slot's own address**. Read as `slot + value` (`:194,206,221,233,257,270,293,316,340,367`); written as `target − slotAddr` (`:1410-1602`). An empty string leaves the slot 0.

### 9.1 Main entry (0x110)

| Rel | Type | Field / UI | Cite (read; write) |
|---|---|---|---|
| 0x00 | ptr→str | Battle name (key, listbox label) | `:194-204`; `:1408-1415` |
| 0x08 | ptr→str | Description ("Message code") | `:206-216`; `:1416-1423` |
| 0x10 | u32 | not read; **always written `FFFFFFFF`** | `:1603-1606` |
| 0x14 | i32 | Timer ("0x64 = Infinite") | `:217`; `:1607-1610`; label Designer `:358` |
| 0x18 | u32 (read u8) | Game-over state, 0x00–0x13 (labelled list: `01` auto win after dying, `0A`/`0E` Hagoromo game over, …) | `:218`; `:1611-1614`; list Designer `:2150-2171` |
| 0x1C | 4 | unmodelled (zero) | – |
| 0x20 | ptr→str | Stage name (→ StageInfo stage name [I]) | `:221-231`; `:1424-1431` |
| 0x28 | 8 | unmodelled (zero) | – |
| 0x30 | ptr→Costume block (0xA8) | Costume material section | `:233`; `:1432-1436` |
| 0x38 + 8k (k = 0..13) | ptr→str | 14 condition strings. UI labels: Main Goal, Tasks ×6, Passive effects ×7 | `:255-268`; `:1437-1548`; labels Designer `:1708-1839` |
| 0xA8 | ptr→Player (0x58) | | `:270`; `:1549-1553` |
| 0xB0, 0xB8 | ptr→PlayerSupport[2] (0x28 each) | | `:293`; `:1554-1563` |
| 0xC0 | ptr→Enemy (0x60) | | `:316`; `:1564-1568` |
| 0xC8, 0xD0 | ptr→EnemySupport[2] (0x2C each) | | `:340`; `:1569-1578` |
| 0xD8, 0xDC, 0xE0 | bool (u8 in a u32) | Alternative win animation: player, support 1, support 2 | `:362-364`; `:1615-1626` |
| 0xE4 | 4 | unmodelled | – |
| 0xE8, 0xF0, 0xF8 | ptr→str | Win quote message ID: player, support 1, support 2 | `:366-401`; `:1579-1602`; labels Designer `:685,899,1085` |
| 0x100 | i32 | BGM ID ("1000/0x3E8 – default BGM") | `:402`; `:1627-1630`; Designer `:2109` |
| 0x104 | i32 | Battle quotes ID (`situationVoice.bin.xfbin`; field named `BattleCondition`) | `:403`; `:1631-1634`; label `:2144` positioned above `numericUpDown38` (`:2127,2140`) bound at `:477` |
| 0x108 | 8 | unmodelled | – |

### 9.2 Sub-blocks

**Costume (0xA8)** [V]:
- 0x00: i32 `CostumeValue` (`:234`; `:1636-1639`)
- 0x08 + 8j (j < 7): ptr→material string, relative to its own slot (`:240-249`; `:1640-1666`)
- 0x48 + 4j: u32 material value (read only as u8, `:251`; written u32 only when the string is non-empty, `:1644-1648`)
- The UI tab is "Costume material (unknown)" (Designer `:1889`).

**Player (0x58)** [V `:271-280`; `:1668-1713`]:

| Rel | Field |
|---|---|
| 0x00 | i32 player ID (character ID; characode index [I]) |
| 0x04 | Skill (0–5; else written −1 = "Default skill") |
| 0x08 | Ult (0–3; else −1 = "Default Ultimate") |
| 0x0C | bool disable true awakening |
| 0x10 | bool alt texture |
| 0x14 | bool unk1 |
| 0x18 | bool unk2 |
| 0x1C | bool armor-break model |
| 0x20 | bool unk3 |
| 0x24 | bool awakening from start ("Mode": Normal/Awakening) |
| 0x28–0x57 | unmodelled |

**Read bug [V]:** Skill and Ult are read as the **sum of the 4 bytes** (`:272-273`), so −1 reads as 1020. The UI then clamps it to "Default" (`:515-524`).

**PlayerSupport (0x28)** [V `:294-303`; `:1715-1748`]: ID, skill, ult (ult written −1 if > **5**, while the UI clamps at 3), then bools at 0x0C, 0x10, 0x14, 0x18 (disable armor break 1), 0x1C, 0x20 (disable armor break 2), 0x24 (awakening from start).

**Enemy (0x60)** [V `:317-327`; `:1750-1785`]:

| Rel | Field |
|---|---|
| 0x00 | ID |
| 0x04 | skill |
| 0x08 | ult |
| 0x0C | i32 unk1 |
| 0x10 | disable true awakening |
| 0x14 | alt texture |
| 0x18 | unmodelled |
| 0x1C | unk2 |
| 0x20 | armor-break model |
| 0x24 | disable substitution |
| 0x28 | awakening from start |
| 0x2C | u8 level |

**EnemySupport (0x2C)** [V `:341-350`; `:1787-1824`]:

| Rel | Field |
|---|---|
| 0x00 | ID |
| 0x04 | skill |
| 0x08 | ult |
| 0x0C | disable true awakening |
| 0x10 | always written `FFFFFFFF` (`:1808-1811`) |
| 0x14 | alt texture |
| 0x18 | unk1 |
| 0x1C | disable armor break 1 |
| 0x20 | disable substitution |
| 0x24 | disable armor break 2 |
| 0x28 | awakening from start |

### 9.3 Save order (`:1173-1847`) [V]

1. 300-byte template.
2. All entries (n×0x110).
3. All costume blocks (n×0xA8, `:1185-1190`).
4. Player blocks (n×0x58, `:1191-1196`).
5. Player-support pairs (n×2×0x28, `:1197-1207`).
6. Enemy blocks (n×0x60, `:1208-1213`).
7. Enemy-support pairs (n×2×0x2C, `:1214-1224`).
8. Per entry, strings appended in order: name, description, stage, 14 conditions, 3 quotes (`:1245-1405`), then that entry's 7 costume-material strings (`:1640-1655`). No alignment.

Sizes:
- inner = `file.Count − 284` (0x11C), written BE @280 (0x118)
- chunk = inner+4, BE @268 (0x10C)
- count LE @288 (0x120) (`:1826-1839`)
- The unused `FileSize2` (`:1828`) is dead code.
- Trailer 0x79/0x18 (`:1840-1846`).

Editor [V]:
- "Copy entry" appends with `_COPY` suffix (`:703-892`).
- "Save entry" (`:894-1040`).
- "Delete entry" (`:1042-1108`).
- Search (`:684-701`).
- "Hex values" (`:641-683`).
- `SaveFileAs` ignores the basepath and always shows a dialog (`:1151-1171`).

---

## 10. Player collision (`Tool_playerCollisionEditor` + MovesetCoder), `prm_hit` in a character's moveset xfbin

This is a sub-dialog of the Moveset Coder (`TB/Tools/Tool_MovesetCoder.cs:2304`) that edits in-memory lists. Binary I/O lives in MovesetCoder [V].

### 10.1 Locating the chunk (`TB/Tools/Tool_MovesetCoder.cs:214-279`)

- `HitIndex` = 1-based position of the first chunk name containing `"prm_hit"` in `XfbinParser.GetNameList` (`:215-221`).
- The code then searches for the chunk-header byte pattern `00 00 00 HitIndex 00 63 00 00`, falling back to `00 00 00 HitIndex 00 63`, `…00 79`, `…00 7A` (`:222-272`). That pattern is the `mapIndex` + `version` fields of the chunk header.
- `CollisionPos = match + 16` (`:277`) is the first entry. `match + 8` is the inner size, `match + 12` the u32 count.
- This conflates the global **name** index with the page-local **chunk-map** index. It works only when they coincide (typical single-page layouts) [I, see §2.3].

### 10.2 Payload

`u32 BE innerSize, u32 BE count`, then `count × 0x5C` entries. On read, `count = innerSize / 0x5C` (integer division absorbs the 4-byte count) (`:278-279`). On write, the count is BE @pos−4, inner = n×0x5C+4 BE @pos−8, chunk = n×0x5C+8 BE @pos−20 (`:1647-1659`) [V].

| Rel | Type | Field (UI) | Read / Write |
|---|---|---|---|
| 0x00 | u8 (in u32) | Type: 0 = collision ("creates collisions for model"), 1 = hurtbox, 2 = tracker ("fixes looking for model") | `:291` / `:1513-1517`; Designer `:72-74` |
| 0x04 | u8 | State: 2 = normal mode, 3 = awakening mode | `:292` / `:1519-1523` |
| 0x08 | u8 | Use bone: 0 = yes, 1 = no | `:293` / `:1525-1529` |
| 0x0C | u8 | Order, written `z+1`, not read | `/ :1531-1535` |
| 0x10 | char[] | Bone name (read as 0x20 bytes via `b_ReadString2`, which keeps NULs; written only if use-bone=0) | `:297` / `:1537-1542` |
| 0x50 | u32 LE | Radius (handled as an integer; may actually be float bits [I]) | `:294` / `:1543-1551` |
| 0x54 | u32 LE | Y position | `:295` / `:1552-1560` |
| 0x58 | u32 LE | Z position | `:296` / `:1561-1569` |

Unmodelled bytes are zero because each section is rebuilt from `new byte[0x5C]` (`:1511`).

Write: the new sections are spliced over the old range (`:1627-1645`). The write-side lookup uses map index **3** with the same 0x63/0x79/0x7A fallbacks (`:1576-1626`), not `HitIndex`. That is an inconsistent assumption [V].

Dialog [V]:
- Add (`TB/Tools/Tool_playerCollisionEditor.cs:98-158`); bone name is required when "Use bone" = Yes (`:104-110`).
- Save section (`:160-217`).
- Remove (`:219-239`).
- "Save and close" copies the lists back and sets `collisionChanged=true` (`:241-253`).

---

## 11. `stage/WIN64/StageInfo.bin.xfbin` (Misc/Tool_StageInfoEditor)

Game path `data_win32\stage\WIN64\StageInfo.bin.xfbin` (`TB/Main.cs:1870`), auto-opened on load (`TB/Misc/Tool_StageInfoEditor.cs:330-335`).

Wrapper [V]: unlike the PRM editors, **the original file's prefix is kept**.
- `FilePos` = first `F2 03 00 00` (u32 0x3F2 = 1010, a format version [I]).
- `header = file[0 .. FilePos+16)` (`:352-353`).
- `count` = u32 LE @FilePos+4 (`:354`). FilePos+8 is presumably a u64 offset of 8 [I, mirrors battleParam].
- Entries at `FilePos + 0x10 + 0x130·i` (`:356`).
- Save patches: BE inner = `len − H − 4` @H−0x14 (= FilePos−4), BE chunk = `len − H` @H−0x20, LE count @H−0xC (`:3166-3185`), where `H = header.Length`.
- These sizes are computed *after* appending the 0x14-byte trailer (`:3164`). The arithmetic still yields the correct inner size because `0x14 − 4 = 0x10` [V by arithmetic].

Pointers [V]: u64 slots holding a low-4-byte signed LE offset relative to the slot's own address (e.g. `:359-361,447-448,452,476-479`).

### 11.1 Stage entry (0x130)

The raw 0x130 bytes are kept (`:358`) and re-emitted (`:2871`), so **unmodelled bytes survive**. Write offsets are expressed as `len − k`, i.e. `0x130 − k`.

| Rel | Type | Field / UI | Read | Write |
|---|---|---|---|---|
| 0x00 | ptr→str | Stage name (key, e.g. `STAGE_…` [I]) | `:359-368` | `:3131-3134` |
| 0x08 | ptr→str | `c_sta_xx` (optional) | `:370-379` | `:3135-3146`, 0 if len ≤ 1 |
| 0x10 | ptr→str | `BTL_NSX_XXXXX` (optional) | `:381-390` | `:3147-3161` |
| 0x18 | u32 | File-path count | `:391` | `:2872` |
| 0x20 | ptr→ptr[] | File-path pointer table | `:393` | `:2924` |
| 0x28 | u32 | Mesh-entry count | `:392` | `:2873` |
| 0x30 | ptr→MeshEntry[] (0xB0 each) | | `:394` | `:2956` (also briefly `LengthOfStuff`, `:2915`) |
| 0x38 | u32 | Weather: 0 none, 1 snow, 2 rain | `:399` | `:2874`; buttons `:1911-1973` |
| 0x3C | rgba[4] | "Ground effect" colour | `:404` | `:2875` |
| 0x40 | rgba | colour unknown2 (UI "Modelhit shadow color" [I]) | `:405` | `:2876` |
| 0x44 | rgba | "Character light" colour | `:406` | `:2877` |
| 0x58 | u32 | lensFlare enable | `:400` | `:2878` |
| 0x5C | u32 | lensFlare kind: 0 `uviolet_lensFlare`, 1 `oprism_lensFlare`, 2 `phalo_lensFlare`, 3 `gpurpose_lensFlare`, 4 `mlight_lensFlare`, 5 `sunset_lensFlare` | `:401` | `:2879`; `:1974-2044` |
| 0x64/0x68/0x6C | f32×3 | Light (lensFlare) point position | `:414-417` | `:2880-2882` |
| 0x70 | rgba | Light colour | `:407` | `:2883` |
| 0x74 | rgba | colour unknown | `:412` | `:2884` |
| 0x78/0x7C/0x80 | f32×3 | Shadow point position | `:418-420` | `:2885-2887` |
| 0x84 | u32 | Shadow value 1 | `:402` | `:2888` |
| 0x88 | rgba | Shadow colour | `:408` | `:2889` |
| 0x8C | u32 | Shadow value 2 | `:403` | `:2890` |
| 0x90 | f32 | unk1 | `:415` | `:2891` |
| 0x94 | f32 | Light strength | `:424` | `:2892` |
| 0x98 | f32 | "Fog strength" (`PowerSkyColor`) | `:413` | `:2893` |
| 0x9C | rgba | "Fog palette" (`ColorSky`) | `:411` | `:2894` |
| 0xA4/0xA8/0xAC | f32×3 | Unknown values 1–3 (UI also shows "Screen tone/transparency/saturation" [I mapping]) | `:441-443` | `:2903-2905` |
| 0xC8 | f32 | Blur ("not glare effect") | `:426` | `:2895` |
| 0xCC | u8/u32 | Glare 1 enable | `:427` | `:2899` |
| 0xD4/0xD8/0xDC | f32×3 | "Unknown position" | `:435-437` | `:2896-2898` |
| 0xE0 | u32 | Glare 2 enable | `:428` | `:2900` |
| 0xE4 | u32 | "Glare with color" (1 = enabled) | `:429-434` | `:2901` |
| 0xE8 | f32 | unknown glare value 3 | `:440` | `:2902` |
| 0xEC | f32 | unknown glare value 1 | `:438` | `:2906` |
| 0xF0 | f32 | Glare strength | `:425` | `:2907` |
| 0xF4 | rgba | Glare colour | `:409` | `:2908` |
| 0xF8/0xFC/0x100 | f32×3 | Glare colour position | `:421-423` | `:2909-2911` |
| 0x104 | f32 | Glare vagueness | `:444` | `:2912` |
| 0x108 | f32 | unknown glare value 2 | `:439` | `:2913` |
| 0x10C | rgba | "Rock" colour | `:410` | `:2914` |

Colour byte order [V `:580-598`]: stored as bytes `[A, B, G, R]`, so a LE u32 reads as `0xRRGGBBAA`.

### 11.2 File-path table

Per stage there are `CountFile` u64 slots, each relative to itself and pointing at a path string (e.g. `data/...xfbin` [I]). On save each string is followed by **8 zero bytes** (`:2930-2941`). The pointer value `8·count + Σ previous lengths` works out relative to each slot only because the 8-byte pad cancels the `−8j` slot shift [V arithmetic].

### 11.3 Mesh entry (0xB0)

Rebuilt from zero on save (`:2948`), so **unmodelled bytes are lost**. All strings are written as `str + 4 zero bytes`, unaligned.

| Rel | Type | Field / UI | Read | Write |
|---|---|---|---|---|
| 0x00 | ptr→str | Path of loaded xfbin | `:447,476` | `:2970-2973` |
| 0x08 | ptr→str | Mesh/animation name inside it | `:453,477` | `:2975-2978` |
| 0x10 | ptr→str | Path of file for position (optional, dmy) | `:454,478` | `:2982-2985`, always written ("CC2 … BUG CAMERA VALUE" comment `:2980`) |
| 0x18 | ptr→str | Position bone (optional) | `:455,479` | `:2994-2997` |
| 0x20 | u8/u32 | Entry type (`Program.TypeSectionList`): 00 Static mesh, 01 Animation, 04 Tree object?, 07 Breakable wall, 0A Rigid Body, 0B "Rigid Body Animation" (the code treats 0B as **breakable object**), others Unknown | `:456` | `:3004`; list `TB/Program.cs:2707-2725` |
| 0x24 | f32 | Animation speed (forced 0 for types 0 and 4) | `:463` | `:3006-3013` |
| 0x28 | u32 | Camera value ("Hide mesh for camera?") | `:457` | `:3015` |
| 0x2C | u32 | RigidBody / "mysterious" value | `:458` | `:3017` |
| 0x38 | ptr→str | Breakable-object path (type 0x0B) | `:468,492` | `:3022-3025`, else 0 `:3079` |
| 0x40 / 0x48 | ptr→str / f32 | BO effect 1 / speed 1 | `:469,472` | `:3027-3042` |
| 0x50 / 0x58 | ptr / f32 | BO effect 2 / speed 2 | `:470,473` | `:3043-3058` |
| 0x60 / 0x68 | ptr / f32 | BO effect 3 / speed 3 | `:471,474` | `:3059-3074` |
| 0x70 | u32 | constant written `0x3C` | `:459` | `:3081` |
| 0x74 | u32 | constant written `0x78` | `:460` | `:3082` |
| 0x78 | ptr→str | Breakable-wall effect 1 (type 7) | `:464,488` | `:3091-3094` |
| 0x80 / 0x84 | u32 | Breakable-wall values 1/2 (written for every type) | `:461-462` | `:3084-3085` |
| 0x88 | ptr→str | BW effect 2 | `:465,489` | `:3101-3104` |
| 0x90 | ptr→str | BW effect 3 | `:466,490` | `:3107-3110` |
| 0x98 | f32 | BW sound volume | `:475` | `:3113` |
| 0xA0 | ptr→str | BW sound name | `:467,491` | `:3116-3119` |

### 11.4 Save order and editor features

Save order (`:2855-3186`): header prefix → stage entries → per-stage path tables + strings → all mesh entries → mesh strings → stage name/c_sta/BTL strings → trailer.

Stage strings: a `BTL_NSX` value of exactly 1 char keeps the stale pointer from the original raw bytes (neither branch handles length 1, `:3147-3161`) [V].

Features [V]:
- Add stage copied from the selection with `_DUB` suffix (`:2390-2647`); remove stage (`:2748-2766` → `RemoveIDStage :2651`).
- Add/remove path (`:1411`, `:1459` → `RemoveID :1434`); add/remove mesh entry (`:1727`, `:1883` → `RemoveIDMesh :1837`); save entry (`:1487`).
- Colour pickers and defaults (`:569-635` …); copy/paste all settings (`:3295`, `:3418`); search (`:3257`).
- **Export stage** (`:3941-4069`): builds a one-stage StageInfo from `systemFiles\stageInfo.bin.empty.xfbin`, copies every referenced path file, and writes a ModdingAPI mod skeleton (`stage_tex.png`, `BGM_ID.txt`="69", `stageMessage.txt` in 12 languages, `Author.txt`, `ModdingAPI.txt`, `Description.txt`, `Icon.png`).

Cross-ref [V]: ModManager merges stages by **stage-name string** (adds a mod stage only if `StageNameList` doesn't already contain it) (`MMW:587-593`). battleParam 0x20 stores a stage name [I that it is the same key].

---

## 12. NUS3BANK sound banks (Misc/Tool_nus3bankEditor_v2)

Files: raw `.nus3bank`, or xfbin-wrapped (`sound\PC\btlcmn.xfbin`, `sound\PC\*_pl.xfbin`; `MMW:1100,2478-2490`). Supported audio formats per the About text: BNSF, BNSG, WAV/RIFF, (I)VAG, IPCM, AAC, IDSP, IS14, IS22, IMA4, XMA(2), OGG, CAF, AIFF (`TB/Misc/Tool_nus3bankEditor_v2.cs:86-88`).

### 12.1 Parse (`:94-247`) [V]

- `XfbinHeader = (first 4 bytes == "NUCC")` (`:111-114`).
- Section magics are found with `b_FindBytes`: `NUS3` from 0, then `PROP`, `BINF`, `GRP ` (`47 52 50 20`), `DTON`, `TONE`, `JUNK`, `PACK`, each searched from `NUS3+0x50` (`:115-122`).
- Each section is `magic(4) + u32 LE size + body`. PROP, BINF, GRP, DTON and JUNK are kept as **opaque blobs** (`:124-128`).
- **FileID / bank ID** = last u32 LE of the BINF section (`:130`).
- **TONE** layout: `u32 count` @TONE+8. The table @TONE+0xC holds `count × {u32 offset (relative to TONE+8), u32 size}` (`:132-137`).

TONE entry at `E = TONE+8+offset`:

| Rel | Field | Cite |
|---|---|---|
| +0x00 | 4 bytes, written 0 | `:1095` |
| +0x04 | u16 type tag: `FF FF` = PlaySound (0), `7F 00` = Randomizer (1), anything else = Empty (2) | `:47-49,141-148` |
| +0x06 | 6 bytes "type values" (opaque, preserved). Import presets: `27 84 9F 38 00 00` (with data), `27 84 80 18 00 00` (deleted data) | `:142,476,498` |
| +0x0C | u8 name length incl. NUL | `:1099` |
| +0x0D | ASCII name, NUL, padded to 4 (if already aligned, 4 extra zero bytes) | `:151,1100-1110` |

**PlaySound** (`:179-194`): scan forward from `E+0x0D` for the first u32 == **8** (fragile marker search). From that marker M:
- `M+4` u32 PACK-relative offset
- `M+8` u32 size
- `M+0xC` f32 volume
- `M+0x10` settings blob, length `TONE_size − (pos+0x10) − 4`
- last u32 = overlay flag, stored **inverted** (0 → overlay on)

Audio bytes are `PACK+8+offset .. +size`. On write: `u32 0, u32 8, offset, size, volume, settings, bool(!overlay)+3 zero` (`:1111-1124`). Entries without data write 12 zero bytes instead of offset/size/volume (`:1119-1121`).

**Randomizer** (`:195-222`): scan for u32 == **1**. Then:
- type (=1), length, unk1, `sectionCount`
- `sectionCount × {u32 sectionID, u32 unk, f32 playChance, u32 soundID}`; `soundID` is a TONE index in the same bank
- 5 × f32 unk2..6, u32 overlay

On write (`:1126-1156`):
- length is written as the **low byte only** of `count×0x10+8`
- `sectionID` is rewritten as a linked chain `1,2,…,n−1,0`
- the overlay flag is **dropped** and `4+3` zero bytes are written, leaving the entry unaligned [V]

**Empty**: `00000000 01000000 FF000000` (4 zero bytes + `01 00 00 00 FF 00 00 00`, `:1158-1160`).

### 12.2 Save (`ConvertToFile`, `:1062-1186`) [V]

1. If xfbin and saving as `.xfbin`, copy `file[0 .. NUS3pos)` verbatim (`:1064-1065`).
2. Write `NUS3` + size, then the original 0x30 bytes from `NUS3+8`. That is the `BANKTOC ` magic, toc size, count and the first four TOC entries; the code assumes they are PROP, BINF, GRP, DTON [I] (`:1066-1069`).
3. Append TOC entries `TONE`+size, the original `JUNK` 8-byte header, and `PACK`+size (`:1070-1076`).
4. Append PROP, BINF, GRP and DTON blobs; the rebuilt TONE; the JUNK blob; and `PACK` + concatenated audio (`:1077-1172`).
5. FileID is written into the last 4 bytes of BINF (`GRP_pos−4`, which assumes BINF immediately precedes GRP) (`:1173-1174`).
6. PACK, TONE and NUS3 sizes are patched (`:1175-1178`).
7. Xfbin case: BE inner size @NUS3pos−4, BE chunk size (+4) @NUS3pos−0x10, then the 0x79/0x18 trailer (`:1179-1184`).
   - **Bug:** the Toolbox first writes FileID @NUS3pos−4 (`:1180`), which the inner-size write on the next line overwrites. ModManager comments this line out (`MM/Tool_nus3bankEditor_code.cs:420`).

### 12.3 Features [V]

- Play: decodes to WAV with `vgmstream\vgmstream.exe` unless the data is already RIFF; uses NAudio (`:361-463`).
- Raw import keeps the bytes and sets a 136-byte settings preset (`:484-503`).
- WAV→BNSF import (`:665-768`):
  - NAudio resamples to 48 kHz/16-bit/mono, then the PCM is extracted from the `data` chunk.
  - `encode.exe 0 in out 48000 14000` produces the IS14 payload.
  - A 48-byte BNSF header is prepended (`42 4E 53 46 … 49 53 31 34 73 66 6D 74 … 73 64 61 74`, i.e. `BNSF`,`IS14`,`sfmt`,`sdat`), with BE sizes @4 and @44, BE sample rate @24, BE sample count @28.
- Delete sound data (`:469-482`); copy slot (`:571-652`); delete row (`:505-542`). Delete row decrements every randomizer `soundID` > the removed index.
- Randomizer: add sub-section (`:807-836`) and remove (`:838-866`). The renumber loops use `c > Count` and therefore never run (`:819,851`).
- Batch import (`:963-996`); export original/WAV (`:906-961`).
- "Create list for separam" (`:1197-1231`, btlcmn only, FileID 1):
  - copies `systemFiles\separam.xfbin[0..0xE2A)`
  - then BE chunk size `n×0x20+6`, `00000001 0079 0000`, BE inner `n×0x20+2`, u16 LE count, and n × 32-byte names (≤ 31 chars)
  - then template bytes `[0x815C, 0xDF0E)`

Cross-refs:
- **btlcmn TONE index i ↔ separam name slot i** [V by construction; game semantics I].
- ModManager merges btlcmn TONE entries by sound name (`MMW:2437-2464`).
- ModManager renumbers `*_pl.xfbin` bank FileIDs to `0x325 + s` so banks don't collide (`MMW:2478-2490`). The **FileID in BINF is the bank's global ID** [I strong].

ModManager differences [V by diff]: identical parsing. FileID comes from the field instead of the UI (`MM/Tool_nus3bankEditor_code.cs:414`), and the clobbered FileID write is removed (`:420`).

---

## 13. Textures: `nuccChunkTexture` / NTP3 / DDS (Misc/Tool_TextureReplacer + DxtUtil)

### 13.1 Discovery (`TB/Misc/Tool_TextureReplacer.cs:98-200`) [V]

- `fileStart = XfbinParser.GetFileSectionIndex`; every `"NTP3"` after it is collected with `b_FindBytesList` (`:110-112`).
- Display names: every path ending in `"nut"`, taking the last path segment (`:114-125`). This assumes path order == NTP3 order [I].

### 13.2 `nuccChunkTexture` payload, relative to the NTP3 offset N [V write offsets `:331-339`; field names X `XL/br_nucc.py:79-88`]

| Off from N | Field |
|---|---|
| N−0x18 | chunk size BE (= nutSize + 0xC) |
| N−0x14 | chunk mapIndex |
| N−0x10 | version/unk |
| N−0xC | u16 field00 [X] |
| N−0xA | u16 BE width (copied from texture 0's header 0x14) |
| N−0x8 | u16 BE height |
| N−0x6 | u16 field06 [X] |
| N−0x4 | u32 BE nutSize |
| N | NTP3 data |

### 13.3 NTP3 header (0x10)

`"NTP3"`; byte +7 = texture count (`:136`; written `:323`). Per [X `XL/br_nut.py:13-17`]: +4 u16 version, +6 u16 count, +8 2×u32.

### 13.4 Per-texture header (the tool calls it "GIDX"; header + data, BE)

| Rel | Field | Cite |
|---|---|---|
| 0x00 | u32 total size (header + data) | `:155`; write `:347` |
| 0x08 | u32 data size | `:350`; also used as DDS linear size `:281-291` |
| 0x0D | u8 header size (low byte of a u16 @0x0C [X]) | `:150,174` |
| 0x11 | mipmap count [X `XL/br_nut.py:31-34`] | not used |
| 0x13 | u8 pixel format: **0 = DXT1, 1 = "DXT3/DXT5 with mipmaps", 2 = "DXT3/DXT5", 8 = RGB565** | `:220-233,255-269,409-431` |
| 0x14 | u16 width | `:240-241,387-390` |
| 0x16 | u16 height | `:242-243,392-395` |

Data follows at `header + headersize` (`:163,182`).

### 13.5 DDS export (`:250-305`)

Headers are chosen by format (`:34-58`):
- `header_dxt1`: FourCC `DXT1`, flags `0x00081007`, linear size
- `header_dxt35`: `DXT5`
- `header_dxt35m`: FourCC `DXT3`, flags `0x000A1007`, mipMapCount 0x0A, caps `0x00401008`
- `header_565`: `DDPF_RGB`, 16 bpp, masks `F800/07E0/001F`

The exporter writes LE height @0x0C, width @0x10 and linear size @0x14, then the raw data, plus one extra 0 byte for 565 (`:289-294`).

Format-code caveat: the NUT spec defines code 1 = DXT3 and 2 = DXT5 [X/I]. The exporter writes a `DXT3` FourCC for 1 but **previews both 1 and 2 with the DXT5 decoder** (`:419-426`), so DXT3 previews are wrong.

### 13.6 DDS import (`:202-248`)

- FourCC @0x54 selects the format: DXT1→0; DXT3/DXT5→1 if DDS byte 0x0A == 0x0A (mipmap flags), else 2; anything else→8.
- Width/height are taken from DDS 0x10/0x0C (low 16 bits) and written BE.
- Data = `dds[0x80..]` (assumes no DX10 header).
- Mip count and data size in the texture header are not updated until save.

### 13.7 Save (`:307-367`)

- Splices the original file: bytes before each NTP3, the NTP3 header with the new count, patched width/height @N−0xA, nutSize BE @N−4, chunk size BE @N−0x18.
- Each texture header is updated: total size @+0, data size @+8.
- The rest of the file is copied after `N + old nutSize`.
- Xfbin header fields are untouched, which is fine since the chunk table holds no sizes.
- Only the first texture's resolution goes into the chunk header (`:332-333`).

Other features: per-texture export (`:520-530`) and export-all to `textureN.dds` (`:532-557`).

### 13.8 `DxtUtil` (MonoGame-derived, Ms-PL, `TB/Misc/DxtUtil.cs:1-46`)

- `DecompressDxt1/3/5(byte[]|Stream, w, h)` decode 4×4 blocks (`:48-73,162-187,310-335`).
- DXT1 uses 1-bit alpha when `c0 <= c1` (`:94-146`). DXT3 uses explicit 4-bit alpha (`:189-308`). DXT5 uses interpolated 8-bit alpha with a 48-bit index mask (`:337-428`).
- RGB565→888 uses rounding (`:430-441`).
- **Output order is BGRA** (`:153-156,301-304,421-424`), modified from upstream MonoGame's RGBA so it can feed `PixelFormat.Format32bppArgb` directly (`TB/Misc/Tool_TextureReplacer.cs:435-438`) [V code; "modified" is I].
- There is no RGB565 preview; format 8 shows a black image (`:427-430`).

---

## 14. Cross-reference summary

| From (file.field) | To | Strength |
|---|---|---|
| moveset `*prm.bin.xfbin` movement entry, u16 LE @0x82 | damageeff `HitId` | [V] `MMW:2361-2369` |
| damageeff `ExtraHitId` | damageeff `HitId` | [V] `MMW:2340-2345` |
| damageeff `EffectPrmId` | effectprm `EffectID` | [V] `MMW:2326-2330` |
| damageeff `ExtraSoundId` | index into the fixed `S_*` list (−1 = none) | [V] UI; target bank [I] |
| damageeff `SoundId` | btlcmn TONE index | [I] |
| btlcmn TONE index | separam.xfbin name slot (32 B) | [V] by construction `:1197-1214` |
| nus3bank randomizer `soundID` | TONE index in the same bank | [V] `:534-540` |
| nus3bank BINF last u32 (FileID) | global bank ID (`_pl` banks renumbered from 0x325) | [V] write; meaning [I] |
| cmnparam player entry characode | characode strings (e.g. characode.bin) | [V] merge key `MMW:2215` |
| cmnparam file-name fields | `sound/PC/<name>.xfbin` banks | [I] |
| privateCamera entry index | characode ID − 1 | [V] `MMW:1739` |
| battleParam Player/Support/Enemy ID | characode ID | [I] |
| battleParam stage name | StageInfo stage name | [I] |
| battleParam 0x104 | situationVoice.bin.xfbin ID | [V] UI label |
| battleParam strings (description, conditions, quotes) | messageInfo IDs (hashed with `crc32`) | [I]; crc32 usage `TB/Tools/Tool_MessageInfoEditor.cs:396` |
| conditionprm name | names hardcoded in the exe | [V] UI warning; [I] usage |
| StageInfo mesh/path strings | xfbin paths/chunk names under `data/` | [V] export copies them `:4031-4034` |

---

## 15. Toolbox vs ModManager trimmed copies [V by normalized diff]

- cmnparam, conditionprm, damageeff, damageprm, effectprm, stageInfo: **identical binary logic**. The ModManager copies drop the WinForms UI (listboxes, add/delete handlers) and keep `OpenFile` / `SaveFileAs` / `ConvertToFile`. Line anchors: `MM/Tool_cmnparamEditor_code.cs:87,112`, `MM/Tool_conditionprmEditor_code.cs:65,67`, `MM/Tool_damageeffEditor_code.cs:42,44`, `MM/Tool_damageprmEditor_code.cs:40,43`, `MM/Tool_effectprmEditor_code.cs:38,40`, `MM/Tool_stageInfoEditor_code.cs:322,326`.
- nus3bank: same parser. Save uses the `FileID` field (`:414`) and comments out the FileID write that was immediately overwritten (`:420`).
- `XfbinParser`: same logic.
- `MainFunctions` vs `Main`: same helpers; `b_ReplaceBytes` gains an optional `Count` argument (`MM/MainFunctions.cs:102`).
- privateCamera exists only in ModManager.

---

## 16. Gotchas / bugs worth knowing before reusing these layouts

1. Most PRM writers emit a fixed template header (§2.5). Any original path/name strings and any unmodelled bytes are lost:
   - conditionprm 0x68
   - damageeff 0x20
   - cmnparam 0x0A0–0x1E0, 0x240, 0x260 (forced `"NULL"`)
   - battleParam 0x10 and enemy-support 0x10 forced to `FFFFFFFF`
   - StageInfo mesh entries rebuilt from zero
2. `b_AddBytes`'s 5th argument is an end index, not a length (`MM/MainFunctions.cs:168`). `b_ReadString(idx, count)` treats count as an end index (`:73`).
3. `XfbinParser.GetNameList` returns one extra trailing string. `GetBin2SectionSize` is a heuristic (`TB/XfbinParser.cs:106-121,145-148`).
4. Chunk-header mapIndex is page-local. MovesetCoder's `prm_hit` lookup by name index works only by coincidence (§10).
5. conditionprm Copy/Delete desync the RGB lists (§4). The damageprm UI cannot save (§6). battleParam reads Skill/Ult as a byte sum (§9).
6. nus3bank TONE parsing relies on scanning for the first u32 equal to 8 or 1 after the name. The randomizer write drops the overlay flag and misaligns the entry (§12).
7. StageInfo detection is "first `F2 03 00 00` in the file" (`TB/Misc/Tool_StageInfoEditor.cs:352`), which would misfire if that byte pattern appeared earlier.
