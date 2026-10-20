## Scope and conventions

Read-only analysis of TheLeonX's NSUNS4 Toolbox (`refs/NSUNS4-Toolbox`). Unless stated otherwise, every `path:LINE` is relative to
`/Users/henrybar-or/Documents/GitHub/storm-story/refs/NSUNS4-Toolbox/NSUNS4_Character_Manager/`.

- **[V]** = verified by reading the cited code.
- **[I]** = inference (my reading of intent, game semantics, or behaviour not directly provable from the cited lines).
- All `int` reads through `Main.b_ReadInt`/`b_byteArrayToInt` are little-endian (`Main.cs:287-291`); `b_ReadIntRev`/`b_byteArrayToIntRev` are big-endian (`Main.cs:300-303`). `b_ReplaceBytes(..., 1)` writes bytes reversed, i.e. writes an LE `BitConverter` value as big-endian (`Main.cs:388-405`). [V]
- `b_AddBytes(actual, src, reverse, index, count)` appends `src[index .. count)`: `count` is an **end index**, not a length (`Main.cs:465-493`). [V]

---

## 1. Program.cs, README.md, app identity

- `Program.Main` just runs `new Main()` (`Program.cs:8-14`). [V]
- The rest of `Program.cs` is static lookup tables used by the PRM tools [V]:
  - `HITEFF` (0x00 None .. 0x09 Fire) `Program.cs:16-28`; `DMGCOND` `Program.cs:30-38`; `COND` (trigger conditions) `Program.cs:40-66`; `LINK_COND` (index 0 = `0xFFFF` autolink, then 0x00..0x10) `Program.cs:67-87`; `S1_DAMAGE_NAMES` (15 entries) `Program.cs:88-104`.
  - Per-game motion-function ("ME_*") name tables, array index = function ID: `ME_S1_LIST` (`Program.cs:461`, 175 entries), `ME_JOJO_ASB_LIST` (`:641`, 278), `ME_JOJO_EOH_LIST` (`:922`, 508), `ME_S2_SG_LIST` (`:1434`, 167), `ME_HACK_VERSUS_LIST` (`:1606`, 220), `ME_REV_S3_LIST` (`:1829`, 266), **`ME_LIST` = Storm 4** (`:2098`, 289 entries, IDs 0x00-0x120), `ME_JOJO_ASBR_LIST` (`:2390`, 278). Counts are from my line count of the array bodies. [V]
  - Selected Storm 4 IDs used by the tools (`ME_LIST[i]`): 0x5E `ME_BUNSHIN_ATKHIT_ON`, 0x83 `ME_DAMAGE_VALUE_SET_SPSKILL`, 0x8A `ME_DAMAGE_SET_DIRECT`, 0x96 `ME_SET_CAPTION`, 0xA0 `ME_ENTRY_PROJECTILE` .. 0xA6 `ME_ENTRY_SKILL_ANY_COORD`, 0xC1/C3/C6/C8/CA `ME_CAPCEL_ATKHIT1..5_ON`, 0xD1/D3/D5/D7/D9 `ME_ATKHIT_ON`, `ME_ATKHIT2..5_ON`. [V, by indexing the array]
  - `LANG` = `arae, chi, eng, esmx, fre, ger, ita, kokr, pol, por, rus, spa, jpn` (`Program.cs:2677-2692`), which drives `message\WIN64\<lang>\messageInfo.bin.xfbin` handling. [V]
- `README.md` (repo root) is only `# ns4charactermanager` / `Naruto: Storm 4 - Character Manager`. [V]
- Window title: `"Naruto: Storm 4 Toolbox v6.4.1b (TheLeonX's build)"` (`Main.cs:1580`). About box: `"...made by Zealot Tormunds and was edited by TheLeonX"` (`Main.cs:678`). [V]

---

## 2. Main.cs: configuration and game paths

### 2.1 Config file

- `ConfigPath = AppDomain.CurrentDomain.BaseDirectory + "\\config.txt"` (`Main.cs:33`). The constructor creates it (24 lines of `[null]`) if missing, else `LoadConfig()` (`Main.cs:110-153`). [V]
- `SaveConfig`/`LoadConfig` use a fixed line order (`Main.cs:155-214`). Line index → field [V]:

| line | field | line | field |
|---|---|---|---|
| 0 | `datawin32Path` | 12 | `appearanceAnmPath` |
| 1 | `chaPath` | 13 | `stageInfoPath` |
| 2 | `dppPath` | 14 | `battleParamPath` |
| 3 | `pspPath` | 15 | `episodeParamPath` |
| 4 | `unlPath` | 16 | `episodeMovieParamPath` |
| 5 | `cspPath` | 17 | `messageInfoPath` (a directory) |
| 6 | `iconPath` | 18 | `cmnparamPath` |
| 7 | `awakeAuraPath` | 19 | `effectprmPath` |
| 8 | `ougiFinishPath` | 20 | `damageeffPath` |
| 9 | `skillCustomizePath` | 21 | `conditionprmPath` |
| 10 | `spSkillCustomizePath` | 22 | `damageprmPath` |
| 11 | `afterAttachObjectPath` | 23 | `spTypeSupportParamPath` |

- A sample `bin/Debug/config.txt` (from the author's machine) shows the same order with absolute `E:\Steam(2)\...\data_win32\...` paths (`../bin/Debug/config.txt`). [V]

### 2.2 Static paths and default relative locations

All are `public static string ... = "[null]"` at `Main.cs:34-57`. "Options → Set default path to data_win32" (`setDefaultPathsToolStripMenuItem_Click`, `Main.cs:1851-1883`) uses a folder picker and then sets every path relative to `<data_win32>` and calls `SaveConfig()` [V]:

| static field | default relative to `data_win32` |
|---|---|
| `chaPath` | `spc\characode.bin.xfbin` |
| `dppPath` | `spc\duelPlayerParam.xfbin` |
| `pspPath` | `spc\WIN64\playerSettingParam.bin.xfbin` |
| `unlPath` | `duel\WIN64\unlockCharaTotal.bin.xfbin` |
| `cspPath` | `ui\max\select\WIN64\characterSelectParam.xfbin` |
| `iconPath` | `spc\WIN64\player_icon.xfbin` |
| `awakeAuraPath` | `spc\WIN64\awakeAura.xfbin` |
| `ougiFinishPath` | `rpg\param\WIN64\OugiFinishParam.bin.xfbin` |
| `skillCustomizePath` | `spc\WIN64\skillCustomizeParam.xfbin` |
| `spSkillCustomizePath` | `spc\WIN64\spSkillCustomizeParam.xfbin` |
| `afterAttachObjectPath` | `spc\WIN64\afterAttachObject.xfbin` |
| `appearanceAnmPath` | `spc\WIN64\appearanceAnm.xfbin` |
| `stageInfoPath` | `stage\WIN64\StageInfo.bin.xfbin` |
| `battleParamPath` | `rpg\WIN64\battleParam.xfbin` |
| `episodeParamPath` | `rpg\param\WIN64\episodeParam.bin.xfbin` |
| `episodeMovieParamPath` | `rpg\param\WIN64\episodeMovieParam.bin.xfbin` |
| `messageInfoPath` | `message` (directory) |
| `cmnparamPath` | `sound\cmnparam.xfbin` |
| `effectprmPath` | `spc\effectprm.bin.xfbin` |
| `damageeffPath` | `spc\damageeff.bin.xfbin` |
| `conditionprmPath` | `spc\conditionprm.bin.xfbin` |
| `damageprmPath` | `spc\damageprm.bin.xfbin` |
| `spTypeSupportParamPath` | `spc\WIN64\spTypeSupportParam.xfbin` |

Other hard-coded locations used elsewhere [V]:
- `<game>\data\ui\flash\OTHER\**\charsel\charsel.gfx` (via `datawin32Path.Replace("data_win32", "data\\ui\\flash\\OTHER")`, `Functions/Tool_ImportCharacter.cs:213-216,463-467`).
- `<data_win32>\sound\PC\btlcmn.xfbin` and `<data_win32>\sound\separam.xfbin` (`Functions/Tool_ImportCharacter.cs:1526,1579`).
- `<game>\moddingapi\mods\<code>\` (`Functions/Tool_ImportCharacter.cs:513-543`).
- `<data_win32>\spc\<costume>bod1.xfbin` for `.ns4` costume import (`Main.cs:1659`).
- `<cwd>\systemFiles\*` vanilla copies (see §4.6).

Quirks [V]:
- `SetPath(...)` and the `set...DefaultPath...ToolStripMenuItem_Click` handlers (`Main.cs:681-740,1776-1779`) are dead code: the menu only contains `setDefaultPathsToolStripMenuItem` (`Main.cs:964-965`).
- If the folder picker is cancelled in `setDefaultPaths...`, `datawin32Path` keeps its old value but every derived path is still rebuilt and saved (`Main.cs:1855-1882`).
- "Export character" (`button12_Click`, `Main.cs:1885-1915`) asks for a **mod** `data_win32` folder and overwrites the static paths in memory with a subset (no `unlPath`, `ougiFinishPath`, `stageInfoPath`, `battleParamPath`, `episode*`). It does **not** call `SaveConfig`. The export and import dialogs call `Main.LoadConfig()` on close to restore the configured paths (`Functions/Tool_ExportCharacter.cs:1357-1359`, `Functions/Tool_ImportCharacter.cs:1597-1599`).

### 2.3 Menus and every tool reachable from Main

Menus (`Main.cs:950-1024`) [V]:
- **Options** → "Set default path to data_win32".
- **Tools** → "Add new costume (Experimental)" (`Tool_AddCostume`; requires dpp/psp/csp/icon/cha paths, `Main.cs:217-227`) and "Add new character (Experimental)" (`Tool_AddCharacter`; requires dpp/psp/csp/cha, `Main.cs:229-239`).
- **Info** → "Adding Character w/o replacing", which shows `"...you need to add entries in Characode, playerSettingParam, duelPlayerParam, skillCustomizeParam, spSkillCustomizeParam and characterSelectParam, but you also need to install ModdingAPI for it!"` (`Main.cs:1847-1849`).
- **About...**

Tabs. "For modders" contains four sub-tabs; "For players" is the second top-level tab (`Main.cs:1177-1501`) [V]:

| Tab | Button (text) | Opens | Handler |
|---|---|---|---|
| Character Managment | Character ID Manager (Characode.bin.xfbin) | `Tool_CharacodeEditor` | `Main.cs:241-245` |
| | Character Setting Editor (DuelPlayerParam.xfbin) | `Tool_DuelPlayerParamEditor` | `Main.cs:783-787` |
| | Costume Editor (PlayerSettingParam.xfbin) | `Tool_PlayerSettingParamEditor` | `Main.cs:253-257` |
| | Character Roster Manager (CharacterSelectParam.xfbin) | `Tool_RosterEditor` | `Main.cs:259-263` |
| | Character Unlocks Editor (UnlockCharaTotal.xfbin) | `Tool_UnlockCharaTotalEditor` | `Main.cs:247-251` |
| | Player Icon Editor (player_icon.xfbin) | `Tool_IconEditor` | `Main.cs:1701-1705` |
| | Aura Editor (awakeAura.xfbin) | `Tool_AwakeAuraEditor` | `Main.cs:1713-1717` |
| | Ninjutsu editor (SkillCustomizeParam.xfbin) | `Tool_SkillCustomizeParamEditor_new` | `Main.cs:1707-1711` |
| | Ultimate Jutsu Editor (SpSkillCustomizeParam.xfbin) | `Tool_SpSkillCustomizeParamEditor` | `Main.cs:1719-1723` |
| | appearanceAnm Editor | `Tool_appearenceAnmEditor` | `Main.cs:1781-1785` (wired at `:1153`) |
| | Finish Scene Editor (OugiFinishParam.xfbin) | `Tool_OugiFinishParamEditor` | `Main.cs:1759-1763` |
| | Spcload Editor | `Tool_SpcloadEditor` | `Main.cs:1600-1604` |
| | Prm Moveset Editor | `Tools.Tool_MovesetCoder` | `Main.cs:1695-1699` |
| | afterAttachObject Editor | `Tool_afterAttachObject` | `Main.cs:1748-1752` |
| | Player Sound Settings (cmnparam.xfbin editor) | `Tool_cmnparamEditor` | `Main.cs:1929-1932` |
| | Hit Effect Editor (damageeff.bin.xfbin) | `Tool_damageeffEditor` | `Main.cs:1934-1937` |
| | Hit Effect List Editor (effectprm.bin.xfbin) | `Tool_effectprmEditor` | `Main.cs:1939-1942` |
| | Character Condition Editor (conditionprm.bin.xfbin) | `Tool_conditionprmEditor` | `Main.cs:1944-1947` |
| | DamagePrm Editor | `Tool_damageprmEditor` | `Main.cs:1981-1984` (wired at `:1266`) |
| | spTypeSupportParam Editor | `Tool_spTypeSupportParamEditor` | `Main.cs:2006-2009` |
| Stage Managment | StageInfo/AdvStageInfo editor | `Misc.Tool_StageInfoEditor` | `Main.cs:1742-1746` |
| Story Mode Managment | StoryMode Editor (battleParam.xfbin) | `Tool_battleParamEditor` | `Main.cs:1834-1837` |
| | Episode Editor / Episode Movie Editor | none: `Visible = false`, no Click handler | `Main.cs:1335-1353` |
| Other tools | MessageInfo Editor | `Tool_MessageInfoEditor` | `Main.cs:1824-1828` |
| | Sound editor [NUS3BANK] | `Misc.Tool_nus3bankEditor_v2` (after a 16-bit WAV warning) | `Main.cs:1735-1740` |
| | Link labels: ACE, 010 Editor, 010 xfbin template, NUT Tools, NUT Tools GUI, xfbin_lib, CPK Repacker, YACpkTool | external URLs | `Main.cs:1949-1988` |
| For players | Import (.ns4) costume | `ImportCostume` (§4.5) | `Main.cs:1614-1681` |
| | Export (.ns4) costume | `Functions.Tool_ExportCostume` | `Main.cs:1607-1611` |
| | Export character | `Functions.Tool_ExportCharacter` | `Main.cs:1885-1915` |
| | Import character | `Functions.Tool_ImportCharacter` | `Main.cs:1917-1927` |
| (form) | Discord / ModdingAPI (`github.com/zealottormunds/ns4moddingapi/releases`) / "CC2's game Files" links | URLs | `Main.cs:1839-1845,1973-1975` |

Sub-tools opened from other editors: `Tool_DSP_ItemList`, `Tool_DuelPlayerParamEditor_settings`, `Tool_DuelPlayerParamEditor_Costumes` (from DPP editor, `Tools/Tool_DuelPlayerParamEditor.cs:2600,2614,3343,3354`), `Tool_RosterEditor_PositionData` (`Tools/Tool_RosterEditor.cs:1012`), `Tool_playerCollisionEditor`, `Tool_PortPRM`, `PRMEditorInfo` (from the moveset coder, `Tools/Tool_MovesetCoder.cs:2304,2324,2330`). [V]

Unreachable from the UI [V]: `Misc.Tool_PathList` ("Xfbin Path List Viewer") is only created in `button14_Click` (`Main.cs:1689-1693`), but `button14` is wired to `button14_Click_1` (`Main.cs:1153`). `Misc.Tool_TextureReplacer` is only in `button13_Click` (`Main.cs:1683-1687`), while `button13` is wired to `button13_Click_1` (`Main.cs:1266`).

### 2.4 Misc/Tool_PathList.cs

Opens any `.xfbin` and lists `XfbinParser.GetPathList` in `listBox1` and `XfbinParser.GetNameList` in `listBox2` (`Misc/Tool_PathList.cs:25-46`). Read-only, with no save path. [V]

### 2.5 Shared helpers worth knowing (Main.cs, XfbinParser.cs)

- `XfbinParser` [V]: header size `0x44` (`XfbinParser.cs:14`). Big-endian fields: `0x1C` chunk-type count, `0x20` chunk-type section size, `0x24` path count (+1), `0x28` path section size, `0x2C` name count, `0x30` name section size, `0x38` "bin1" (chunk-map) size, `0x40` "anim weird" size (`XfbinParser.cs:28-36,62-70,96-104,132-135,153-156`). The path and name lists start at section index **+1**, skipping the leading `\0` (`:77,111`). "Bin1" is 4-aligned after the names. "Bin2" size = `pathCount*0x10`. The file (chunk) section follows (`:125-163`). Mapping these to nucc "chunk map / chunk map indices" is [I].
- `Main.crc32(string)` [V]: MSB-first table, poly `0x4c11db7`, init `0xffffffff`, final `~crc`, returned as LE bytes (`Main.cs:1787-1816`). That parameter set is CRC-32/BZIP2 [I]. It hashes message IDs when filtering `messageInfo`.
- Bugs in helpers [V]:
  - `b_ReadString(actual, index, count)` loops `x = index; x < count`, so `count` acts as an end index. It is only correct when `index == 0` (`Main.cs:349`). `b_ReadString2` is the correct variant (`Main.cs:379`).
  - `b_FindBytes`, `b_FindBytesBool` and `b_FindString` use `a < actual.Length - bytes.Length` and never test the last possible offset (`Main.cs:567,600,633`).

---

## 3. Functions: costume / character add, export, import

Common building blocks (each tool opens the real editor forms headlessly and drives their public lists):

- **Characode** (`Tools/Tool_CharacodeEditor.cs:80-117`) [V]. Valid when the file starts with `NUCC`, is longer than 0x44, and its first name is `characode`. Count = LE int at `fileStart+0x1C`. Entries are 8-byte ASCII codes at `fileStart+0x20+8*i`. **IDs are 1-based**: the list shows `(x+1):X2`. `AddID` appends and increments the count.
- **PSP `AddID`** (`Tools/Tool_PlayerSettingParamEditor.cs:214-256`) [V]. New **PresetID** = smallest positive int not used by any existing entry (`do new_presetID++ while (contains)`). The other fields come from the UI controls (`cid0`, `opta`, `cname`, `optb`, `optc`, `cchaa`, `cchab`, `optd`, `opte`), which `ListBox1_SelectedIndexChanged` fills from the selected entry (e.g. `cid0.Value = CharacodeList[x]` at `:908`). Selecting the base entry and calling `AddID()` therefore clones it [I: relies on WinForms firing `SelectedIndexChanged` on a never-shown form].
- **Roster `AddEntry`** (`Tools/Tool_RosterEditor.cs:932-956`) [V]: clones UI fields (`t_charid`, `t_rosterpage`, `t_positionroster`, `t_costid`, `t_chaid`, `t_accs`, `t_unkid`) plus the selected entry's 168-byte `GibberishBytes` (`new byte[168]` if nothing is selected).
- **DPP `AddEntry`** (`Tools/Tool_DuelPlayerParamEditor.cs:1110-1937`, mostly a 760-byte literal default) [V]: appends `Data[selected]` by **reference** (`:1118`). It also reuses the selected entry's `SettingList`/`Setting2List`/`AwaSettingList` arrays by reference (`:1919-1934`), so later in-place edits of either entry would alias [I: harmless in AddCharacter because it reassigns strings, not those arrays]. Costume arrays are deep-copied (20 slots each).
- **UnlockCharaTotal `AddID_Importer(PresetID, type)`** (`Tools/Tool_UnlockCharaTotalEditor.cs:151-170`) [V] appends a 12-byte entry: `{presetID[0], presetID[1], 0, 0, 1, 0, 0, 0, (byte)type, 0, 0, 0}`.

### 3.1 Tool_AddCharacter (`Functions/Tool_AddCharacter.cs`)

Inputs (UI, `Functions/Tool_AddCharacter.Designer.cs`): `w_chara` ("Characode ID (Example: 1abc)"), `w_basechar` ("Character to use as a base (Example: 1nrt)"), `w_model` ("Character model (Leave empty if same as Characode)"), and `w_page` / `w_pos` (roster page and position; `NumericUpDown`, Minimum 1, Value 1, default Maximum 100) (`Designer.cs:60-144`). [V]

Algorithm (`Functions/Tool_AddCharacter.cs:22-185`) [V]:
1. Open `Main.chaPath`. If `w_chara` already exists, abort (`:32-48`).
2. `cc.AddID(character)`. Then `charaindex = cc.CharacterCount`, i.e. the new **1-based** characode ID = old count + 1 (`:51-52`).
3. Open `Main.dppPath` and find the base by exact `CharaList == basechar` (`:55-72`). Select it, `AddEntry()`, then set on the new last entry: `CharaList = character`, `CostumeList[0] = model` (or `character` if empty), `BinPath = "Z:/param/player/Converter/bin/" + character + "prm_bas.bin"`, `BinName = character + "prm_bas"` (`:75-86`).
4. Open `Main.pspPath` and find the first entry whose name starts with `basechar` (`:92-106`). Select it and `AddID()` (new PresetID, clone of the base).
5. PSP name. `maxNum` = max of `int.Parse(last 2 chars)` over entries starting with `character`, then `+1`. Name = `character + ("0" + maxNum.ToString("X2"))` if `maxNum < 0xF`, else `character + maxNum.ToString("X2")` (`:114-127`). Set `OptValueA = 0` (costume slot) and `CharacodeList = BitConverter.GetBytes(charaindex)` (`:129-131`).
6. Open `Main.cspPath`, find the first roster entry starting with `basechar`, select it, `AddEntry()`. Set `CharacterList = <psp name>`, `PageList = w_page`, `PositionList = w_pos`. Costume = 1 + max `CostumeList` among other entries at the same page/pos (excludes the new entry) (`:134-176`).
7. Save characode, DPP, PSP and CSP in place (`:179-182`).
8. Show: `"Finished adding character. Install ModdingAPI for NSUNS4, add prm_load file and add an entry to SkillCustomizeParam and SpSkillCustomizeParam manually for your character to work. Otherwise, it will not work."` (`:184`).

Left for the user to do manually [V, from the message plus what the code does not touch]: install ModdingAPI; create `<chara>prm_load.bin.xfbin` (spcload); add skillCustomizeParam and spSkillCustomizeParam entries. The tool also never touches `unlockCharaTotal`, `player_icon`, `awakeAura`, `appearanceAnm`, `afterAttachObject`, `cmnparam`, `messageInfo` or the PRM itself. The roster `ChaList`/`AccessoryList`/`NewIdList`/168-byte blob stay the base character's.

Bugs [V]:
- **Suffix formatting**: for `maxNum` 1..14 the name gets **three** digits, e.g. `1abc` + `"0"` + `"01"` = `1abc001`. For ≥ 15 it gets two hex digits. The comment intends `3obt00, 3obt01...` (`:113,126-127`). A brand-new character always gets `<chara>001`, because no names match before the rename.
- **Hex/decimal mismatch**: names are written as hex (`X2`) but parsed with decimal `int.Parse` (`:119`). Any existing suffix such as `0A` throws `FormatException`, and `10` (hex 16) reads back as 10.
- **Substring crashes**: `psp.CharacterList[x].Substring(0, basechar.Length)` / `(0, character.Length)` and `csp.CharacterList[x].Substring(0, basechar.Length)` throw `ArgumentOutOfRangeException` on any shorter name, e.g. an empty roster or PSP name (`:96,117,141`).
- If the DPP base is missing it returns after the characode `AddID` but before saving, so nothing is written (`:68-72`). Same for the PSP and CSP checks: all saves happen at the end, so there are no partial writes. [V]

### 3.2 Tool_AddCostume (`Functions/Tool_AddCostume.cs`)

Inputs: `w_base` ("Base character (Example: 2nrt)"), `w_model` ("Model to use:"), `awaModel` ("Awakening model to use:") (`Functions/Tool_AddCostume.Designer.cs:47-98`). Return codes: 0 ok, 1 base not in DPP, 2 costumes full, 3 not in PSP, 4 not in CSP. [V]

Algorithm (`Functions/Tool_AddCostume.cs:24-191`) [V]:
1. Open DPP and find `CharaList == base` (`:31-49`). Take the first empty of the 20 `CostumeList` slots, write `model` there and `awamodel` to `AwkCostumeList` at the same index. `dpp_costId` = that 0-based slot (`:52-68`).
2. Open PSP, find the first name starting with `base`, `AddID()` (clone with a new PresetID). Rename with the same suffix logic and bugs as §3.1 (`:71-110`). Set `OptValueA = dpp_costId` (`:113`). The characode stays the base's (cloned).
3. Open CSP, find the first entry starting with `base`, `AddEntry()`, rename it to the PSP name. Keep the cloned page/pos and set costume = 1 + max costume at that page/pos (the loop includes the new entry, which equals the base's value) (`:116-161`).
4. Open characode and set `iconID` = 1-based index of `base` (`:164-175`). Open `player_icon` and call `AddID_costume(iconID, dpp_costId)` (`:177-179`), which appends a copy of the **first** icon entry with that characode, using costume = `dpp_costId` (`Tools/Tool_IconEditor.cs:264-287`).
5. Save DPP, PSP, CSP and icon (`:182-185`).

Notes [V]: the same Substring and suffix bugs as AddCharacter (`:79,100,109,123`). `iconID` stays 0 if the base is not in characode, and `AddID_costume` then silently adds nothing. The icon costume field is the raw 0-based slot here, while the icon editor's own `AddID` writes `opta+1` (`Tools/Tool_IconEditor.cs:292-298`). Export matches icon costume against PSP `OptValueA` (`Functions/Tool_ExportCharacter.cs:1078`), so AddCostume and Export agree with each other [I: which convention the game expects is unverified].

### 3.3 Tool_ExportCostume and the `.ns4` costume format

Export (`Functions/Tool_ExportCostume.cs:24-79`) [V]: pick a costume `.xfbin` and fill `w_base` ("Base character:") and `w_model` ("Costume name:"). The file written is:

```
"NS4CS" 00 | <base ASCII> 00 | <costume ASCII> 00 | u32 LE length | <xfbin bytes>
```

Import (`Main.cs:1614-1681`) [V]: multi-select files. Magic = `b_ReadString(file, 0)` must equal `"NS4CS"`. Parse from offset 6. Write the payload to `datawin32Path + "/spc/" + costname + "bod1.xfbin"`. Then construct `Tool_AddCostume`, set `w_base`/`w_model` (awakening model left empty) and call `AddCostume()`. Return codes 1-4 map to error boxes.

Bugs [V]: `errors` is never incremented, so the summary always reports 0 errors (`Main.cs:1620,1639`). There is no check that `datawin32Path` is set before writing (`Main.cs:1659`). The awakening costume slot is set to `""`.

### 3.4 Tool_ExportCharacter (`Functions/Tool_ExportCharacter.cs`)

Entry: "Export character" asks for the **mod's** `data_win32` and rebinds the static paths (`Main.cs:1885-1912`). The form lists every code in `Main.chaPath`, falling back to `systemFiles\characode.bin.xfbin` (`:22-32`). [V]

Selection (`:34-56`) [V]. `CharacodeID = listIndex + 1`. If the code is **not** in vanilla `systemFiles\characode.bin.xfbin`, it requires `chaPath`, `dppPath`, `pspPath`, `skillCustomizePath` and `spSkillCustomizePath` to exist, otherwise it shows the "Unable to export..." box (`:44-49`).

Output layout (`:59-63,1336-1342`) [V]:

```
<chosen>\<code> - MOD\
    Description.txt      ("")
    ModdingAPI.txt       ("true")
    Author.txt           ("Unknown")
    Icon.png             (copy of systemFiles\template_icon.png)
    <code>\
        characode.txt    (decimal 1-based characode ID, e.g. "123")
        data_win32\...   (filtered param files + copied assets, see below)
        moddingapi\mods\<code>\   (created EMPTY at :63)
```

This matches what NSUNS4-ModManager reads. It enumerates `characode.txt`, then reads `Description.txt`/`Author.txt` from the **grandparent** of `characode.txt` (`refs/NSUNS4-ModManager/MainWindow.xaml.cs:177-179,269-278`). [V]

Algorithm. File discovery runs `Main.datawin32Path` with `GetFiles("*.xfbin", AllDirectories)`, then substring `Contains` matches (`:65-335`) [V]:
- `spcload\<code>prm_load.bin.xfbin`, `<code>prm.bin.xfbin`, `<code>_ev.xfbin`, `<code>_ev_spl.xfbin`, and each fixed param path (`spc\duelPlayerParam.xfbin`, `spc\damageeff.bin.xfbin`, `spc\effectprm.bin.xfbin`, `ui\max\select\WIN64\characterSelectParam.xfbin`, `spc\WIN64\playerSettingParam.bin.xfbin`, `spc\WIN64\skillCustomizeParam.xfbin`, `spc\WIN64\spSkillCustomizeParam.xfbin`, `spc\WIN64\player_icon.xfbin`, `spc\WIN64\awakeAura.xfbin`, `spc\WIN64\appearanceAnm.xfbin`, `spc\WIN64\afterAttachObject.xfbin`, `sound\cmnparam.xfbin`, `spc\damageprm.bin.xfbin`, `sound\PC\btlcmn.xfbin`, `message\WIN64\<lang>\messageInfo.bin.xfbin`, `spc\WIN64\spTypeSupportParam.xfbin`). The prm_load search is duplicated (`:118-128` and `:159-168`).

Per-file processing. Each step writes under `<code>\data_win32\` at the same relative path [V]:
1. **PRM → damageeff/effectprm** (`:336-417`). Load the PRM with `Tool_MovesetCoder`. For each movement entry longer than 0x40, read the u16 at **+0x82** (hit ID). Keep the mod `damageeff` entries whose `HitId` is not in vanilla `systemFiles\damageeff.bin.xfbin`. Write the reduced `damageeff.bin.xfbin`, then the `effectprm` entries referenced by those (`EffectPrmId`).
2. **Message IDs from PRM** (`:418-427`). Every movement with function `0x96` (`ME_SET_CAPTION`) contributes the string at its offset 0 to `CharacterMessageIds`.
3. **btlcmn** (`:429-531`). Scan `_ev`/`_ev_spl` for the bytes `00 53 5F` ("\0S_") and collect the following strings. Keep `btlcmn` TONE entries with index **≥ 3000**, a matching name, non-empty data and `SectionType == 0`. Write `sound\PC\btlcmn.xfbin` if any. [I: 3000 is assumed to be the vanilla TONE count.]
4. **prm_load assets** (`:532-643`). For each spcload entry, replace placeholders and copy `<data_win32>\<path>\<name>.xfbin` if it exists. Placeholders: `<code>`, `<codeMotion>` → code. `<codeModel>` → each of the 20 DPP `CostumeList` slots. `<codeAwakeModel>` and `<codeAwake2Model>` → each `AwkCostumeList` slot. `<codeAwake>` and `<codeAwake2>` → `AwkCostumeList[0]`. Only one placeholder per name is honoured (if/else chain).
5. **damageprm** (`:644-686`). Start from `systemFiles\damageprm.bin.empty.xfbin`. Add mod entries whose `NameID` is not vanilla, or (with "Export damageprm duplicate sections", `checkBox1`) entries whose value differs from vanilla. Without the checkbox, a changed entry is added only if its NameID occurs exactly once in vanilla.
6. **DPP** (`:687-733`). Keep entries whose `BinName.Contains(code)`. If there is no prm_load, also copy `spc\<CostumeList[0][i]>bod1.xfbin` and `AwkCostumeList` equivalents for `i` < 20.
7. **PSP** (`:734-765`). Keep entries whose characode == `CharacodeID`. Add their `c_cha_a`/`c_cha_b` to the message IDs.
8. **CSP** (`:766-815`). Keep roster entries whose name equals an exported PSP name (re-reading the just-written PSP). Add `ChaList` to the message IDs.
9. **skillCustomizeParam / spSkillCustomizeParam / spTypeSupportParam** (`:816-999`). Keep entries with characode == `CharacodeID`, and add every skill name to the message IDs.
10. **cmnparam** (`:1000-1031`). Keep `Player_Characode_List == code`.
11. **awakeAura** (always written, falling back to systemFiles) (`:1032-1057`). Keep `CharacodeList == code` (a string).
12. **player_icon** (always written) (`:1059-1115`). Keep icon entries whose characode == `CharacodeID` and whose costume == the `OptValueA` of an exported PSP entry. Then copy any `ui\flash\OTHER\**` xfbin whose file name contains an icon/awa-icon/name/ExNinjutsu string.
13. **appearanceAnm** (int characode) and **afterAttachObject** (string `characode1`) (`:1116-1181`). Always written.
14. **messageInfo** (`:1182-1243`). For each language, keep entries whose CRC32 equals `Main.crc32(id)` for a collected ID, with `ACBFile`/`CueID` forced to `-1`. Write `message\WIN64\<lang>\...` via `SaveFilesAs`.
15. **Copy every `*.xfbin` under the mod `data_win32` whose file name contains the code** (`:1245-1251`).
16. **ModdingAPI files** (`:1253-1335`). `moddingAPIPath = datawin32Path.Replace(d.Name, "moddingapi\\mods")`. In each `specialCondParam.xfbin` / `partnerSlotParam.xfbin`, scan 0x20-byte records: ASCII name at +0, characode u16 LE at **+0x17**. The first record matching `CharacodeID` becomes a single 0x20-byte file. Also copy `*.cpk` files whose path contains the code, plus their `.cpk.info`.

ModdingAPI record format, confirmed from the bundled sample: `bin/Debug/systemFiles/specialCondParam.xfbin` = 2944 bytes = 92 × 0x20, e.g. `COND_2SIK` with byte `0x0a` at +0x17; `partnerSlotParam.xfbin` = 256 bytes = 8 × 0x20, e.g. `PARTNER_TYPE_2PAR` with byte `0x2b` at +0x17. [V, `xxd`]

Bugs and caveats [V]:
- **ModdingAPI output goes to the wrong folder.** It writes to `f.SelectedPath + "\\" + code + "\\moddingapi\\mods\\" + code` (`:1290-1326`), but the mod root is `f.SelectedPath\<code> - MOD\<code>\...` (`:61-63`). The created `moddingapi\mods\<code>` inside the mod stays empty. specialCondParam, partnerSlotParam and CPKs therefore land outside the package and are lost on import.
- Each param file keeps only the **first** matching 0x20 record, and multiple source files overwrite the same output (`:1278-1296`).
- Non-xfbin assets (`.cpk`, `.usm`, `.acb/.awb`, `.nus3bank` outside xfbin, `.gfx`) under `data_win32` are never exported, because enumeration is `*.xfbin` only (`:68`). The Help menu tells users to pack sounds in a CPK named with the code inside the moddingapi folder (`:1374-1376`).
- If the folder dialog is cancelled, `SelectedPath == ""` and it writes to `\<code> - MOD\...` on the current drive (`:59-63`).
- `DPP` matching uses `BinName.Contains(code)` (substring) (`:691`).
- Requires a `systemFiles\` directory next to the **current working directory**: `characode.bin.xfbin`, `damageeff.bin.xfbin`, `damageprm.bin.xfbin`, `damageprm.bin.empty.xfbin`, `duelPlayerParam.xfbin`, `playerSettingParam.bin.xfbin`, `awakeAura.xfbin`, `player_icon.xfbin`, `appearanceAnm.xfbin`, `afterAttachObject.xfbin` and `template_icon.png` (`:28,341,547,646-648,773,1036,1065,1069,1121,1153,1340`). These ship in `../bin/Debug/systemFiles/` (28 files including `btlcmn.xfbin`, `separam.xfbin`, `specialCondParam.xfbin`, `partnerSlotParam.xfbin`, `unlockCharaTotal.bin.xfbin`, `message/`). [V, `ls`]

### 3.5 Tool_ImportCharacter (`Functions/Tool_ImportCharacter.cs`), the reverse of Export

Gate: `Main.button25` opens it if `Directory.Exists(datawin32Path) || (datawin32Path != "[null]" && != "")` (`Main.cs:1917-1927`). [V]

**Load character** (`:66-157`) [V]:
- The user picks the `<code>` folder, i.e. `...\<code> - MOD\<code>`. `d.Name` **is** the characode string, and `characode.txt` must exist in it.
- **Replace mode**: if any `Main.chaPath` entry (else `systemFiles\characode`) `.Contains(d.Name)`, it shows "This character will replace exist character", sets replace = true and disables page/slot (`:86-93`).
- **Add mode**: page/slot default to 0. Without `data_win32\ui\max\select\WIN64\characterSelectParam.xfbin` in the mod, it shows "...you can't add him in roster" and disables the roster controls (`:94-99`).
- Page/slot are set per character with `numericUpDown1` / `numericUpDown2` + Save (`:188-194`).
- The dialog's own static path fields (`:42-65`) are unused shadows of `Main`'s.

**Import all characters** (`button1_Click`, `:203-1595`). For each loaded mod [V]:
1. **Discovery** over the mod folder: `*.txt`, `*.xfbin`, `*.cpk`. Only the **first** CPK containing the code is taken (`:426-432`). `charsel.gfx` is searched under `<game>\data\ui\flash\OTHER`. For messages, `messagePathList` keeps only the **last** language path found (`:476-486`).
2. **Characode ID** (`:488-512`). `OldCharacode` = `characode.txt`. Add mode: `AddID(d.Name)` into `<data_win32>\spc\characode.bin.xfbin` (or systemFiles), save, and set `CharacodeID` = 1-based index of the first entry `Contains(d.Name)`. Replace mode: `CharacodeID = OldCharacode`, which assumes the user's game has the same ID.
3. **ModdingAPI** (`:513-543`). `root_path = datawin32Path.Replace("data_win32", "")`. Copy `specialCondParam.xfbin` / `partnerSlotParam.xfbin` to `<game>\moddingapi\mods\<code>\` and patch **4 bytes LE `CharacodeID` at 0x17**, which only touches the first record. Copy CPK + `.info`. Write `info.txt` = `"Exported character <code>| |Unknown"` [I: ModdingAPI `name|description|author` format].
4. **Raw copy** (`:544-549`) of every mod `*.xfbin` into `<data_win32>\<same rel path>`, except names containing `characode, cmnparam, duelPlayerParam, awakeAura, appearanceAnm, afterAttachObject, characterSelectParam, playerSettingParam, skillCustomizeParam, spSkillCustomizeParam, player_icon, damageeff, effectprm, conditionprm, damageprm, unlockCharaTotal, messageInfo, btlcmn, spTypeSupportParam` and anything under `moddingapi`.
5. **DPP** (`:550-611`). Add mode appends mod entry `[0]`. Replace mode intends to overwrite the matching entry (see bug).
6. **PSP** (`:612-725`). Add mode: for each mod entry, allocate PresetID = smallest unused positive int. Remap any mod `OptValueE == oldPreset` to the new one [I: OptValueE references another preset]. Append with characode = `CharacodeID`. Add `unlockCharaTotal` `AddID_Importer(newPreset, 1)` and save `<data_win32>\duel\WIN64\unlockCharaTotal.bin.xfbin`. Replace mode: overwrite by matching name, else append as above.
7. **CSP** (`:726-787`). Add mode appends every mod roster entry with the user-chosen page/slot, keeping the mod's costume index and blob. Replace mode overwrites by name or appends. Afterwards, if `charsel.gfx` exists, find the 16-byte pattern `02 68 F7 06 5E F8 06 24 03 68 F8 06 5E F9 06 24` and write `(byte)maxPage` at `pattern+0x10`, i.e. patch the page count in the Scaleform bytecode (`:780-786`).
8. **skillCustomizeParam / spSkillCustomizeParam / spTypeSupportParam** (`:788-1089`). Add mode appends mod `[0]` with characode = `CharacodeID`. Replace mode overwrites the entry whose characode equals mod `[0]`'s.
9. **awakeAura / player_icon / appearanceAnm / afterAttachObject** (`:1090-1291`). Delete the game entries for this character, then append the mod's entries. For the int-keyed files, mod entries are filtered by `OldCharacode` and rewritten to `CharacodeID`; awakeAura and afterAttachObject are keyed by the code string.
10. **cmnparam** (`:1292-1368`). Replace mode overwrites the first entry `Contains(code)` or appends; add mode appends mod `[0]`.
11. **effectprm / damageeff / PRM** (`:1369-1470`). Only when both the PRM and damageeff are present.
    - **effectprm**: each mod effect gets `newID = max(existing)+1`, sequentially, since max is recomputed after each add.
    - **damageeff**: references are remapped to the new effect IDs. Each mod entry gets `HitId = max+1`.
    - **PRM**: every movement with u16 at **+0x82** equal to an old HitId is rewritten to the new HitId. The patched PRM is saved over the copied one.
12. **damageprm** (`:1471-1496`). Append new NameIDs; for existing NameIDs whose values differ, overwrite with the mod's values.
13. **messageInfo** (`:1497-1521`). Append **all** mod entries per language (no dedupe) and save under `<data_win32>\message`.
14. **btlcmn + separam** (`:1522-1580`). Append mod TONE entries whose names are not in the game's `btlcmn`, then save. **Regenerate `<data_win32>\sound\separam.xfbin`** from `systemFiles\separam.xfbin`:
    - bytes `[0, 0xE2A)`
    - BE u32 `count*0x20+6`
    - `00 00 00 01 00 79 00 00`
    - BE u32 `count*0x20+2`
    - **LE u16** `count`
    - `count` × 0x20 ASCII names, each truncated to 31
    - the template tail `[0x815C, 0xDF0E)`

    The template file is exactly 0xDF0E = 57102 bytes [V, `ls`]. Mixing the BE size fields with an LE count looks wrong [I].
15. **Deletes every `*.backup` file under `data_win32`, recursively** (`:1581-1586`). This removes `.backup` files written by the PRM editor's Save and AutoSave (`Tools/Tool_MovesetCoder.cs:1671-1672,1684-1685`), which is a destructive side effect.
16. The final message says `"Finished exporting."` (`:1594`).

Bugs [V]:
- **DPP replace uses the wrong index**: the loop variable is `c`, but it tests and writes `DppOriginalFile.BinName[i]` (`i` = position in the import list) (`:560-581`). It overwrites entry `i` repeatedly, or none.
- **PSP replace copies from itself**: it assigns `PspOriginalFile.X[z] = PspOriginalFile.X[y]` instead of `PspModFile.X[y]` (`:626-633`).
- **spTypeSupportParam replace duplicates**: the `else` append sits inside the per-entry loop, so the mod entry is appended once per non-matching game entry (`:992-1054`).
- **damageeff ExtraHitId remap**: it assigns every `NewHitIds[s]`, so the last one wins, and in that branch it does not append to `ExtraHitId_List`, which desynchronises list lengths (`:1426-1433`).
- **charsel.gfx**: if the pattern is not found, `b_FindBytes` returns -1 and the code writes to byte **15** of the gfx (`:783-785`).
- `originalspTypeSupportParamPath` points to `systemFiles\spTypeSupport.xfbin`, but the shipped file is `spTypeSupportParam.xfbin` (`:41`).
- `GetFiles` on the gfx directory throws if `<game>\data\ui\flash\OTHER` is missing (`:214-216`).
- **Round-trip loss**: because of the Export folder bug (§3.4), Import normally finds no `specialCondParam`/`partnerSlotParam`/CPK inside the mod.

### 3.6 Summary: what the export/import "mod format" is

- **Package**: `<code> - MOD\{Description.txt, Author.txt, ModdingAPI.txt("true"), Icon.png, <code>\{characode.txt, data_win32\..., moddingapi\mods\<code>\...}}`. [V]
- **Identity**: the folder name `<code>` is the characode string. `characode.txt` holds the **source game's** 1-based numeric ID. That ID is used to filter int-keyed tables on export, and is remapped to the target's ID on import (add mode) or reused as-is (replace mode). [V]
- **Param files** inside the package are **partial** xfbins containing only that character's rows. Import merges them into the user's files; it never overwrites whole tables, except PRM/assets which are copied directly. [V]

---

## 4. PRM moveset files (`Tools/Tool_MovesetCoder.cs`)

### 4.1 What the file is

`<chara>prm.bin.xfbin` (found by `Contains(code + "prm.bin.xfbin")`, e.g. in `spc\`) holds several nucc binary chunks [V for the code, I for the chunk naming]:
- **"ver" sections**: each binary payload begins with the ASCII string `ver0.000`. These are the PL_ANM moveset tables, located by text search, with the BE u32 at `verPos-4` as the payload length (`Tools/Tool_MovesetCoder.cs:99-126`).
- **`prm_sklslot`** chunk = "Effect Section" (skill-slot list), parsed at `:128-213`.
- **`prm_hit`** chunk = player collision/hurtbox list (`:214-307`).
- Presence of names containing `prm_motcmn` ("Damage animations"), `prm_awa` ("Awakening") and `prm_boss` decides the human names of the ver sections (`:320-430`): Awakening / Base / [Damage animations] / Jutsu / Ultimate Jutsu / Expansion A..I. Names are assigned purely by order [I]. The `motDMG == -1 && awaSec == -1` list omits "Expansion F" (`:396-412`). Boss files (with `prm_boss` and `BossIndex <= 8`) get "Expansion A..L" (`:414-430`). More ver sections than names throws `IndexOutOfRange` (`:433`).
- The info menu says: "Find prm file of your character in data/spc folder" (`:2336`). [V]

Chunk location technique [V]: the tool finds the 1-based index `k` of the first name containing `prm_sklslot` / `prm_hit` in `XfbinParser.GetNameList`. It then searches for the 8-byte pattern `00 00 00 k 00 63 00 00`, falling back to the 6-byte `00 00 00 k 00 63`, `00 00 00 k 00 79` and `00 00 00 k 00 7A` (`:130-185`, `:215-272`). That pattern matches the chunk header's BE map-index + version (`0x63` / `0x79` / `0x7A`) [I: nucc chunk header = BE `size`, BE `mapIndex`, u16 `version`, u16]. Payload = `match + 12` (effect) or `+16` (collision, which has a leading BE count). Treating the name index as the chunk-map index is [I] and is fragile.

### 4.2 Ver section layout

```
ver header (0x40 bytes): "ver0.000" @0x00, PL_ANM count = u8 @0x30 (rest not parsed)        [:436-438]
then PL_ANM count × { PL_ANM header 0xD4 bytes, then movCount × movement entries }          [:446-547]
```

**PL_ANM header (0xD4)**. Offsets from `ReadPlAnm` (`:626-729`) and `t_saveanm_Click` (`:935-1023`). UI labels are from the Designer, matched to controls by position [V]:

| off | size | meaning (UI label) |
|---|---|---|
| 0x00 | 0x20 | PL_ANM name (e.g. `PL_ANM_ATK00`) |
| 0x20 | 0x20 | animation name ("Animation:") |
| 0x40 | 0x10 | not parsed |
| 0x50 | u8 | movement-entry count (PortPRM treats as u16) |
| 0x54 | u16 | "Frame skip" |
| 0x56 | u8 | "ID of file in prm_load" (`t_loadsection`; PortPRM: u16 `ID_PRMFile`) |
| 0x58 | u8 | "Use cubeman" (==1) |
| 0x5A | u8 | "Enable face anim" (**on = 2**) |
| 0x5C | u8 | "Fix backward facing" (PortPRM `reverseEnemy`) |
| 0x5E | u8 | "No frame skip in next attack" |
| 0x60 | u8 | "Animation position fix" |
| 0x62 | 6 | "Distance (2C01 = small, 5E01 = medium, 9001 = large, FFFF = random)": not editable, and PortPRM writes `FF×6` |
| 0x68 | u8 | "Direction" (00 neutral, 01 all, 02 up, 03 down, 04 side) |
| 0x6A | u16 | "Link condition" (`FF FF` = autolink; else `LINK_COND` index-1) |
| 0x6C | u8 | "Trigger state condition 1 (main)" (`COND`) |
| 0x6E | u16 | "Next press start" (`t_length`) |
| 0x70 | u16 | "Next press end" (`t_btnpress`) |
| 0x72 | u16 | "Trigger state condition 2 (secondary)" |
| 0x74 | 0x20 | "Previous PL_ANM 1" |
| 0x94 | 0x20 | "Next PL_ANM 2" |
| 0xB4 | 0x20 | "PL_ANM_DMG section" |

**Movement entry**: 0x40 bytes, or 0xA0 with a damage block (`ReadMovementSection` `:760-848`, `t_savesec_Click` `:1025-1161`) [V]:

| off | size | meaning |
|---|---|---|
| 0x00 | 0x20 | "Hitbox ID" (bone/hitbox string) |
| 0x20 | u16 | "Funct. timing" (frame) |
| 0x22 | u16 | "Function" = Storm 4 `ME_LIST` index |
| 0x24 / 0x26 / 0x28 | i16 | Param 1 / 2 / 3 |
| 0x2C | f32 | "Param 4 (float)" |
| 0x40 | 0x20 | DAMAGE_ID string (0xA0 only) |
| 0x82 | u16 | "Hit effect". Export/Import treat it as the **damageeff HitId**. The coder writes only the low byte (`:1126`) but reads 2 bytes (`:825`). |
| 0x84 | u16 | (sound effect; PortPRM writes `FF FF`) [I] |
| 0x86 | u8 | "Damage condition" (`DMGCOND`) |
| 0x88 | f32 | damage |
| 0x8C | f32 | guard damage |
| 0x90 | f32 | push away |
| 0x94 | f32 | vertical push |
| 0x98 | u8 | hit count |
| 0x9A | u8 | "Hit frequency" (`t_unknown`) |
| 0x9C | u8 | "Freeze time" |

**Entry-length rule** (the length is not stored; it is a heuristic) (`:470-532`) [V]. An entry is 0xA0 when any of these holds:
- function ∈ {`0x5E,0x8A,0xC1,0xC3,0xC6,0xC8,0xCA,0xD1,0xD3,0xD5,0xD7,0xD9`};
- function `0x83` and the string at +0x40 == `"SPSKILL_END"`;
- function `0xA0..0xA6` and the string at +0x40 starts with `"SKL_ATK"`;
- the string at +0x40 starts with `"DMG"` or `"DAM"` (length > 3).

On save, an entry becomes 0x40 when DAMAGE_ID is empty and the rule says 0x40. Otherwise it is padded to 0xA0 (`:1063-1120`). [I: the game decides by function ID, so data that does not fit the heuristic will misparse every following entry.]

**prm_sklslot entry** (0x81 bytes, count = payloadLen / 0x81, no count field) [V]: section name `@0x00` (read 0x20), skill file `@0x40` (0x20), skill entry `@0x60` (0x20), u8 value `@0x80` (`:191-212`, writer `:1224-1247`).

**prm_hit entry** (0x5C bytes; payload = BE u32 count + entries) [V]:
- type u8 `@0x00`, state u8 `@0x04`, enabler-bone u8 `@0x08`, order u8 `@0x0C` (written as `index+1`), bone name `@0x10` (read 0x20; written only when enabler == 0);
- radius `@0x50`, Y `@0x54`, Z `@0x58`, each read as raw LE u32 [I: these are floats];
- reader `:277-306`, writer `:1504-1661`.

### 4.3 Encoding: GenerateFile (`:1163-1665`) [V]

1. Copy `fileBytes[0 .. verList[0])`.
2. For each ver section, emit a **new 0x40 header** containing only `ver0.000` and the u8 count at 0x30; all other header bytes are zeroed [I: any non-zero bytes in the original header are lost]. Then emit the PL_ANM headers and movement entries.
3. Patch the BE sizes: `totalLen` at `start-4` (payload size) and `totalLen+4` at `start-0x10` (chunk size).
4. Copy the original bytes between this section's old end and the next section's start.
5. Effect chunk. **Rebuild the payload at a hard-coded map index**: 7 if (no `prm_motcmn` & `prm_awa`) or (`prm_motcmn` & no `prm_awa`), 8 if both, 6 if neither (`:1248-1474`). This is inconsistent with `OpenFile`, which computes the index from names. If the pattern is not found, `newEffectPos = -1`, so the code patches at offset 11 and corrupts the file header [V path; I impact]. Sizes: BE `0x81*n` at payload-4 and `+4` at payload-16.
6. Collision chunk. Only when `collisionChanged`, at hard-coded map index **3**. Writes BE count, BE `n*0x5C+4` and BE `n*0x5C+8` (`:1504-1661`).
7. Save makes `filePath.backup` first (`:1667-1687`).

Other editing ops [V]:
- Add/duplicate/delete PL_ANM and movement entries, keeping header byte 0x50 in sync (`:850-933,1716-1885`).
- Cubeman ON/OFF for all entries (`:2026-2050`).
- Clipboard "Copy to buffer" exports a hex string of a PL_ANM header plus its entries (`:2339-2366`) or of one entry (`:2481-2511`). "Add from buffer" / "Replace from buffer" parse it back (`:2368-2479,2513-2711`). The paste parser **omits 0x5E** from the 0xA0 list (inconsistent with `OpenFile`) (`:2416-2428`).

### 4.4 PRMEditorInfo (`Tools/PRMEditorInfo.cs`)

An empty form class (`Tools/PRMEditorInfo.cs:13-19`). Its content is a read-only textbox in `Tools/PRMEditorInfo.resx` (`textBox1.Text`, `:120`): **774 `PL_ANM_*` names in 12 groups**. The groups are:
- Regular Movement
- Regular moveset ("B")
- Damage for regular moveset
- Regular Air ("B" in air)
- Projectiles ("X")
- Tilt
- Grab ("RT"+"B")
- Awakening start (hold "Y")
- Support moveset
- Ninjutsu ("Y"+"B": `PL_ANM_SKL01_ACT_1..15`, `SKA01..`, `*_DEMO_ATK/DMG_1..3` …)
- Ultimate Jutsu ("Y"+"Y"+"B")
- Team ultimate jutsu

The "Search" button has no Click handler (`Tools/PRMEditorInfo.Designer.cs`, no `Click +=`). It is opened from the moveset coder and PortPRM help menus. [V]

---

## 5. Tool_PortPRM: porting PL_ANM code from other CC2 games

Opened from the moveset coder ("PRM Port tool"). It receives the coder, `fileOpen`, and the ver-section names for the target combo (`Tools/Tool_PortPRM.cs:18-30`). [V]

- **Source games** (`comboBox1`, `Tools/Tool_PortPRM.Designer.cs:68-78`): Naruto Storm 1, Storm 2/Gen, Storm 3 old, Storm 3 HD, Storm Rev(olution), Storm 4, Hack Versus (.hack//Versus), JoJo ASB, JoJo EOH, JoJo ASBR. **Targets** (`comboBox2`, `:365-367`): Naruto Storm 4, JoJo ASBR. Storm Connections is **not** supported. [V]
- **Input**: a hex dump of one or more consecutive PL_ANM blocks in the source game's layout (`textBox5`). The do/while loop consumes blocks while enough bytes remain. [V]
- **Function mapping is by name**: source ID → name via the source `ME_*_LIST` → index of the same string in `ME_LIST` (Storm 4) (`:1838-1855`) or `ME_JOJO_ASBR_LIST` (`:2476-2478`). Unmatched IDs (→ -1) are **dropped**, `sectionCount` is decremented, and their IDs are listed in an optional warning (`:2314-2406`). [V]
- **Options**: "Remove sound sections" drops source-specific sound function IDs (`:1857-1890`). "Remove BG off and on functions" (`:1892-1910`). "Fill timings with FF FF values if it has 00 00 values" (start/end = `0xFFFF`) (`:1794-1799`). [V]
- **Play condition**: for S1, S2/Gen and Hack Versus it remaps 0x03→0x04, 0x06→0x03, 0x05→0x02; anything else becomes 0 (`:1765-1785`). [V]

Source layouts parsed. The header size is the PL_ANM header; entry sizes are base/with-damage [V]:

| Source | header | count @ | entry base / dmg | names (anim / PL_ANM / prev / next / dmg) | header fields | damage block (relative to entry) | lines |
|---|---|---|---|---|---|---|---|
| Storm 1 | 0x58 | u16 0x30 | 0x40 / 0x60 | anim 0x00(0x10), PL_ANM 0x10(0x20); prev = **numeric index** u16 0x36 mapped to names (0xFFFF→`PL_ANM_ANY`, 0xFFFE→"") | start 0x38, end 0x3A, dir 0x3C, link 0x3E, play 0x40, cube 0x44, face 0x46, noFS 0x4C, posfix 0x4E, reverse 0x50 | entry: timing +0, func +2, hitbox +4, params +0x24/26/28, f32 +0x2C; dmg = `S1_DAMAGE_NAMES[u16 +0x40]`, hit +0x42, hpush f32 +0x4C, dmg f32 +0x50, hits +0x54, freq +0x56; 0x60 if func ∈ {09,30,32,34,36,3B} or sentinel `"PTRR012345678901"` at +0x90 | `:136-332` |
| Storm 2/Gen | 0xB4 | u16 0x30 | 0x40 / 0xA0 | 0x20(0x10) / 0x00 / 0x54 / 0x74 / 0x94 | fs 0x34, prmID 0x36, cube 0x38, face 0x3A, rev 0x3C, noFS 0x3E, posfix 0x40, dir 0x48, link 0x4A, play 0x4C, start 0x4E, end 0x50, trig 0x52 | name +0x40, cond +0x84, hit +0x82, hpush +0x8C, vpush +0x9C, dmg +0x90, hits +0x94, freeze +0x96, freq +0x98; 0xA0 funcs {17,19,1F,2D,74}, 7B+SPSKILL_END, {2A,2B,2C,32,33,7F,80}+SKL_ATK, prefixes DMG/DAM/SPS | `:333-513` |
| Hack Versus | 0xB4 | 0x30 | 0x40 / 0xA4 | as S2 | as S2 | as S2; 0xA4 funcs {12,14,16,18,1A,1E}, 20+SPSKILL_END, {2C,2D}+SKL_ATK | `:514-670` |
| Storm 3 old | 0xC4 | 0x40 | 0x40 / 0xA0 | 0x20(0x20) / 0x00 / 0x64 / 0x84 / 0xA4 | fs 0x44, prmID 0x46, cube 0x48, face 0x4A, rev 0x4C, noFS 0x4E, posfix 0x50, dir 0x58, link 0x5A, play 0x5C, start 0x5E, end 0x60, trig 0x62 | as S2; funcs {20,22,24,26,28,34,95,B3,B5}, 2D+SPSKILL_END, 37..3D+SKL_ATK | `:671-837` |
| Storm 3 HD | 0xC4 | 0x40 | **0x48 / 0xA8** | as S3 old | as S3 old | name +0x48, cond +0x8C, hit +0x8A, hpush +0x94, vpush +0xA4, dmg +0x98, hits +0x9C, freeze +0x9E, freq +0xA0 | `:838-1004` |
| Storm Rev | 0xD4 | 0x50 | 0x40 / **0xA4** | 0x20 / 0x00 / 0x74 / 0x94 / 0xB4 | same offsets as S4 (fs 0x54 … trig 0x72) | cond +0x84, hit +0x82, hpush +0x8C, **guard +0x94**, dmg +0x90, vpush +0xA0, hits +0x98, freeze +0x9A, freq +0x9C; extra 0xA4 funcs D4/D6/D8, SKL_ATK funcs E4/E5 | `:1005-1177` |
| JoJo ASB / EOH | 0x9C | 0x6C | 0xC0 / 0x298 | 0x20 / 0x00 / none | fs 0x58, prmID 0x70, face 0x40, noFS 0x48, posfix 0x4C (dir fixed 1) | entry: hitbox +0x08, timing +0x30, func +0x34, params +0x38/3C/40/44/48, f32 +0x4C; dmg name +0xD0, dmg +0x11C, hits +0x140, freq +0x144, freeze +0x148 (hit, push fixed 1); EOH also keeps raw 0x1D8 bytes @+0xC0 | `:1178-1358` |
| JoJo ASBR | 0x9C | 0x6C | 0xC8 / 0x2B8 | as ASB | as ASB | dmg name +0xE0, dmg +0x12C, hits +0x150, freq +0x154, freeze +0x158 | `:1359-1494` |
| Storm 4 | 0xD4 | 0x50 | 0x40 / 0xA0 | 0x20 / 0x00 / 0x74 / 0x94 / 0xB4 | fs 0x54, prmID 0x56, cube 0x58, face 0x5A, rev 0x5C, noFS 0x5E, posfix 0x60, dir 0x68, link 0x6A, play 0x6C, start 0x6E, end 0x70, trig 0x72 | cond +0x86, hit +0x82, dmg +0x88, guard +0x8C, hpush +0x90, vpush +0x94, hits +0x98, **freeze +0x9A, freq +0x9C** | `:1495-1653` |

**Storm 4 output** (`GenerateStorm4Code`, `:1677-2413`) [V]:
- A 0xD4 header using the §4.2 offsets, all u16 writes; `FF×6` at 0x62.
- 0x40 entries; for damage entries, a 0x60 block is appended (`:1987`), so the entry is 0xA0.
- Damage block writes: name `+0x40`, hit `+0x82`, `FF FF` `+0x84`, condition `+0x86`, damage `+0x88`, guard `+0x8C` (default `00 00 80 BF` = -1.0f unless the source is Rev), hpush `+0x90`, vpush `+0x94` (S1 default `00 00 80 3F` = 1.0f), hits `+0x98`, **frequency `+0x9A`, freeze `+0x9C`**.
- The section count goes to 0x50.

**JoJo ASBR output** (`GenerateJoJoASBRCode`, `:2415-2965`): a 0x9C header and 0xC8 entries plus a 0x1F0 damage block with constants (`11 00`@0, `07 00`@0x5C, `3C 00`@0x68, `15 00`@0x6C, `0B 00`@0x7C, `04 00`@0x80, `06 00`@0x94). Only partially checked. [V lines, I semantics]

**"Add to PRM file"** (`button2_Click`, `:2988-3177`) parses the generated hex back into the open coder's chosen ver section (only for target Storm 4). Blocks whose name contains `SCENE_BEGIN` or `LOSE` are parsed and then removed (`:2998,3083-3161`). [V]

Bugs [V]:
- **Storm 4 as source does not work for target Storm 4**: `GenerateStorm4Code` has no `Naruto Storm 4` branch for the name lookup (`:1838-1849`) or the damage block (`:1947-2312`). Every function becomes -1 and is dropped, with no warning, because `codeWasRemoved` has no S4 branch (`:2337-2378`).
- **S4 reader swaps freeze and frequency** (reads freeze @0x9A, freq @0x9C, `:1563-1564`) relative to its own writer and the coder UI (freq @0x9A, freeze @0x9C).
- **"Add to PRM file" reads the function at a fixed offset** `Main.b_ReadIntFromTwoBytes(actualSection, 0x22)` instead of `index+0x22` (`:3022,3105`), so the function-based 0xA0 detection is wrong and only the string-prefix heuristic (DMG/DAM/SKL/SPS) works.
- Storm 1 prev-name for `PRJ_AIR1..9` uses `prev_index - 0x33` instead of `- 0x3D` (`:226-229`).
- Storm 1 `S1_DAMAGE_NAMES` has 15 entries, so any damage index ≥ 15 throws (`:176`).
- The "Generate S2-SGen list" button copies `ME_S1_LIST` (`:3179-3187`).
- Function names must match exactly across lists. Empty strings in `ME_S1_LIST` (e.g. `Program.cs:468-484`) never match, so they are dropped.

---

## 6. Tool_SpcloadEditor: `<chara>prm_load.bin.xfbin` (spcload)

**What it is**: the per-character asset load list (`spcload\<code>prm_load.bin.xfbin`, the path Export searches, `Functions/Tool_ExportCharacter.cs:119`). Each entry names a folder plus a file stem. The game loads `<data_win32>\<path>\<name>.xfbin` with placeholders such as `<code>`, `<codeModel>`, `<codeAwake>` (§3.4 step 4; the UI example is "Filename (Example: <codeModel>bod1)", `Tools/Tool_SpcloadEditor.Designer.cs:168`). The PL_ANM header byte 0x56 ("ID of file in prm_load") selects one of these entries [I: inferred from the label plus PortPRM's `ID_PRMFile`].

**Read** (`Tools/Tool_SpcloadEditor.cs:31-85`) [V]:
- Requires the `NUCC` magic.
- `prmName` = first xfbin name minus its last 8 chars (`prm_load`).
- `entryCount` = **u8** at `fileSection+0x1C`. Entry `x` is read relative to `fileIndex = fileSection + 0x1C + 0x50*x`:
  - path string `@ +0x08` (0x20)
  - name `@ +0x28` (0x20)
  - type u8 `@ +0x48`
  - load condition u16 `@ +0x50`

**Write** (`SaveFile`, `:108-222`) [V]. It makes a `.bak`, then rebuilds the whole xfbin:
- **Header**: original bytes `[0, pathSectionIndex+1)` (keeps the old header counts and chunk-type strings).
- **Path string**: `"Z:/param/player/converter/bin/" + prm + "/" + prm + "prm_load.bin"`.
- **Names**: `""`, `<prm>prm_load`, `Page0`, `index`. The size is computed with `"Index"` but `"index"` is written; same length.
- 4-byte alignment padding.
- **"Bin1"**: 0x30 zero bytes with `01` at +0x0F, +0x13, +0x17, `02` at +0x1B, +0x23 and `03` at +0x27, +0x2F [I: chunk-map triples].
- **"Bin2"**: `00 00 00 00 00 00 00 01 00 00 00 02 00 00 00 03`.
- **Chunk headers**: `00×8 00 63 00 00` (null chunk) + `00 00 08 78 | 00 00 00 01 | 00 63 00 00 | 00 00 08 74` (chunk 1 header with placeholder sizes).
- **Payload**: u8 count + `00 00 00`, then per entry 0x50 bytes:
  - `3F 00 00 00`
  - path padded to 0x20
  - name padded to 0x20
  - u8 type
  - `00 00 00 FF FF FF FF`
  - u16 load condition
  - `00 00`
- **Trailer**: `00 00 00 08 00 00 00 02 00 63 00 00 00 00 00 04 00 00 00 00` [I: nuccChunkPage, map index 2].
- **Size fixes**: BE `pathLen+1` at header 0x28; BE name-section size at 0x30; BE `4 + n*0x50` at payload-4; BE `8 + n*0x50` at payload-0x10.

UI [V]:
- Type combo: 0 "Empty", 1 "Spc file (0x1)", 0xB "Effect file (0xB)", 0xE "Skill file (0xE)", others are raw hex values (`Designer.cs:182-198`).
- "Add entry" defaults: `spc` / `filename`, type 1, load condition `03 00` (`:272-282`).
- "Character ID (Example: 1nrt)" + Save ID renames `prmName` (`:323-328`).

Bugs [V]:
- No length check on path/name: anything over 0x20 chars makes the entry longer than 0x50 and breaks the layout (`:196,200`).
- Entry count is a single byte on both read and write (`:61,188`).
- The header fields 0x24 (path count), 0x2C (name count) and 0x38 (bin1 size) are copied, not recomputed. This only works if the source already had the standard 1-path / 4-name / 0x30 layout [I].
- `OpenFile` does not reset the lists. If called twice without `CloseFile`, entries accumulate. The menu path calls `CloseFile` first; Export creates a fresh instance (`:237-242`; `Functions/Tool_ExportCharacter.cs:533-534`).
