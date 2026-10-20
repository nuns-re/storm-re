## NSUNS4 Mod Manager (TheLeonX): behaviour reference

Source: `refs/NSUNS4-ModManager` (WPF, .NET Framework 4.7.2, `NSUNS4_ModManager.csproj:11`; HEAD `9c312db` "fixed spTypeSupportParam code", 2023-09-04). Unless another file is named, `L123` means `MainWindow.xaml.cs:123`. Binary layouts of the param files belong to the Toolbox parser classes in `ToolBoxCode/*.cs`. This section covers only how the manager uses them.

Markers: **[verified]** means I checked it against code or the bundled files. **[inference]** means it is my interpretation and not proven. Unmarked statements are direct readings of the cited lines.

### Runtime assets and paths

- **Vanilla templates.** `OriginalPath.Path.*` resolves to `Directory.GetCurrentDirectory()\systemFiles\...` (`ModManager/OriginalPath.cs:11-34`). This is the process working directory, not the exe directory. `config.txt` is different: it uses `AppDomain.CurrentDomain.BaseDirectory` (L62).
  - [inference] Starting the app from another working directory breaks every template lookup.
- **Bundled `systemFiles`.** [verified] The build output `bin/Debug/systemFiles/` contains:
  - Param files: `characode.bin.xfbin`, `duelPlayerParam.xfbin`, `playerSettingParam.bin.xfbin`, `characterSelectParam.xfbin`, `skillCustomizeParam.xfbin`, `spSkillCustomizeParam.xfbin`, `spTypeSupportParam.xfbin`, `awakeAura.xfbin`, `appearanceAnm.xfbin`, `afterAttachObject.xfbin`, `player_icon.xfbin`, `privateCamera.bin.xfbin`, `cmnparam.xfbin`, `btlcmn.xfbin`, `separam.xfbin`, `effectprm/damageeff/damageprm/conditionprm .bin.xfbin`, `unlockCharaTotal.bin.xfbin`, `StageInfo.bin.xfbin`.
  - `message\WIN64\<lang>\messageInfo.bin.xfbin` for 12 languages. `jpn` is **missing**.
  - Restore copies: `partnerSlotParam.xfbin` and `specialCondParam.xfbin` (ModdingAPI format), `nuccMaterial_dx11.nsh`.
  - GFX templates: `charsel.gfx`, `charicon_s.gfx`, `stagesel.gfx` (184 692 B, pre-patched), `stagesel.vanilla.gfx` (75 863 B), `stagesel_image.gfx` (byte-identical to `stagesel_image.vanilla.gfx`).
  - `select_stage.xfbin`, `st_img_l_10/100/1000.xfbin`, `template_icon.png`, `modmanager_assets.cpk`.
  - `conditionprm.bin.xfbin` is shipped but never used by `MainWindow.xaml.cs`.
- **ModdingAPI bundle.** `moddingAPI_files\` is copied verbatim into the game root by ExtractModdingAPI (L2861-2865). [verified] It contains:
  - `d3dcompiler_47.dll` (proxy) and `d3dcompiler_47_o.dll` (original).
  - `moddingapi\config.ini`: `[General] / EnableConsole=1 / EnableModList=1 / Lang=EN`.
  - `moddingapi\lang\EN.txt`.
  - `moddingapi\mods\base_game\{info.txt, partnerSlotParam.xfbin, specialCondParam.xfbin}`.
  - `mods\skillslotexpander\` (a DLL plus `skillSlotParam.xfbin`).
  - `mods\movesetplus\MovesetPlus.dll`.
  - `mods\essentials_expandcharacterlimit_v2\`: four `.ns4p` files (`7220C2`, `7F3EB7`, `7F4139`, `8553DB`), each containing `FF FF`. This is the character-limit expander.
  - Every `info.txt` is one line `Name|Description|Author`.
- **Language order** is `Program.LANG` (`ToolBoxCode/Program.cs:2670`): `arae, chi, eng, esmx, fre, ger, ita, kokr, pol, por, rus, spa, jpn` (13 entries).

### 1. UI and handlers

The window is defined in `MainWindow.xaml`:

- **Menu "Settings"**
  - "Set path to game" → `MenuItem_Click`
  - "Set path to mod folder" → `MenuItem_Click_1`
  - Checkbox "Clean game before compiling" (`GameCleanItem`) → `CheckBox_Checked`
- **Menu "Modding API"**
  - "Install" → `MenuItem_Click_2`
  - "Delete" → `MenuItem_Click_3`
- **Mod list** `ModsList` (ListView). It accepts file drops (`ModsList_Drop`, `ModsList_DragEnter`).
- **Buttons**
  - "Install Mod" → `Button_Click_4`. It also accepts drops.
  - "Delete mod" → `Button_Click_5`
  - "Compile mods" → `Button_Click_1`
  - "Clear game" → `Button_Click_2`
  - "Update mod list" (`Button_Click`) and "Start game" are commented out in the XAML.
- **Details pane:** `ModDescription`, `ModIcon`, `ModAuthor`, and checkbox `ModEnabler` ("Enable mod").

#### Startup and config

- **Constructor** (L42-55):
  - Deletes `<cwd>\temp`.
  - If `config.txt` is missing, writes `[null] / [null] / true` and shows "Config file created." (L98-107). Otherwise it loads the config.
  - Calls `RefreshModList()`.
- **`config.txt`** has three lines: `GameRootPath`, `GameModsPath`, `CleanGame` as a bool (L108-125). `LoadConfig` also sets the checkbox (L124).
- **Set path to game** (L74-87):
  - Uses a folder picker and stores `GameRootPath = "\\?\" + folder`, with the long-path prefix (L80).
  - Forces `GameModsPath = GameRootPath + "\modmanager"` and creates that directory (L81-82).
  - Saves, refreshes, and shows "Config file saved."
- **Set path to mod folder** (L88-97): sets `GameModsPath = "\\?\" + folder` and saves.
- **Clean-game checkbox** (L2944-2946): calls only `SaveConfig()`. It **never assigns `CleanGame`** from the checkbox; the only assignments are L65 and L122. Bug: toggling the box has no effect, and it re-saves the old value.

#### Mod list

- **`RefreshModList`** (L131-195) does recursive `GetFiles` under `GameModsPath` for `Description.txt`, `Author.txt`, `ModdingAPI.txt` and `Icon.png` (L135-138).
  - Each `Description.txt` defines one mod. Its directory goes into `ModName_List`, the folder name is shown in the list, and `EnableMod_List.Add(true)` is called (L149-156).
  - Icon, Author and ModdingAPI paths go into independent parallel lists (L157-171). They are matched to mods only by index.
  - `ImportedCharacodesList` collects the parent-folder names of every `characode.txt` and every `BGM_ID.txt` (L176-193). CleanGameAssets uses this list.
  - `EnableMod_List` is **never cleared**; it is appended on every refresh (L153 vs L140-147).
  - Enable flags are **not persisted**: every mod is enabled again after a restart.
- **Selecting a mod** (L196-214):
  - Shows `Description.txt` text, or "No description" if it is empty.
  - Copies `IconPaths[x]` to `<cwd>\temp\<mod>\Icon.png`, only the first time, and displays it.
  - Shows "Author: " + `Author.txt`.
  - Sets the checkbox from `EnableMod_List[x]`.
- **Enable toggle** (L2890-2895): `EnableMod_List[SelectedIndex] = IsChecked`. This is in memory only.
- **`ModdingAPI.txt`** paths are collected (L137, L169) but never read. The only other use is `RemoveAt` on delete (L2933). The "requirement" is not enforced.

#### Installing archives (`Button_Click_4`, `ModsList_Drop` → `InstallMod`, L2897-3020)

- **File dialog filter:** `*.NUS4` and `*.zip` (L2902). Drag-drop passes any file.
- **Steps in `InstallMod`:**
  1. Recreates `<cwd>\temp\<archive file name>` (L2988-2994).
  2. If the extension contains `"rar"`, shows "RAR Archives aren't supported!" (L2995). SharpCompress is imported (L5-7) but unused.
  3. If the extension contains `"zip"` or `"nus4"`, runs `ZipFile.ExtractToDirectory` into the temp folder (L2997-2998). **NUS4 is therefore a plain ZIP.**
  4. Immediately runs `CopyFilesRecursively(temp → GameModsPath)` (L2999), **before** any validation.
  5. Marks the mod as supported if any `Author.txt` exists anywhere in the extracted tree (L3003-3010). If supported, it copies to `GameModsPath` again (L3013) and returns `true`.
- **Bug: case-sensitive extension check.** `Contains("nus4")` is ordinal and case-sensitive on `Path.GetExtension` (L2997). A file named `*.NUS4`, which is the dialog's own default extension, is **not extracted**. It is then reported as "doesn't supported". Only a lower-case `.nus4` works.
- **Bug: unsupported mods are still copied.** Because of step 4, an archive that fails the `Author.txt` check has already been copied into the mods folder.
- The archive's top level is merged directly into `GameModsPath`. [inference] Archives are expected to contain the `<ModName>\...` folder at their root.

#### Delete mod (L2920-2942)

- Recursively deletes `ModName_List[x]`.
- Calls `RemoveAt(x)` on every parallel list (L2927-2934), including `ImportedCharacodesList` (indexed by characode or stage folder, not by mod) and `ModdingAPI_requirement_Paths`.
  - [inference] The latter throws `ArgumentOutOfRangeException` when fewer mods have `ModdingAPI.txt` than `x+1`.
- Then refreshes the list.

#### ModdingAPI menu

- **Install** (L2805-2812 → `ExtractModdingAPI`, L2861-2889). It runs only if `<root>\moddingapi` does **not** exist and `<cwd>\moddingAPI_files` exists. It:
  - Copies the bundle into the game root.
  - Rewrites `moddingapi\config.ini` as exactly four lines: line0 unchanged (`[General]`), `EnableConsole=0`, `EnableModList=0`, line3 unchanged (`Lang=EN`) (L2867-2886).
- **Delete** (L2824-2844):
  - If both `D3DCompiler_47.dll` and `d3dcompiler_47_o.dll` exist, it deletes the proxy, copies `_o` back to `D3DCompiler_47.dll`, and deletes `_o`.
  - If both `xinput9_1_0.dll` and `xinput9_1_0_o.dll` exist, it deletes **both** without restoring.
  - Recursively deletes `moddingapi\`.

#### Clear game (`Button_Click_2` → `CleanGameAssets(true)`, L2691-2803)

1. Asks for confirmation if `OpenMessage` is true.
2. Deletes `<root>\data_win32_modmanager\` (L2704). The deletion of `data_win32` is commented out (L2701-2703).
3. Deletes `moddingapi\mods\<name>` for every entry in `ImportedCharacodesList` (L2707-2712).
4. Deletes every folder under `moddingapi\mods\` that contains a `clean.txt` (L2713-2729). These are the stage BGM folders.
5. Deletes the following files (L2730-2745):
   - `base_game\modmanager_assets.cpk(.info)` and `base_game\data_win32_modmanager.cpk(.info)`
   - `moddingapi\mods\modmanager_assets.cpk`
   - `moddingapi\mods\modmanager_assets` (non-recursive `Directory.Delete`, which throws if the folder is non-empty)
   - `<root>\data_win32_modmanager.cpk(.info)`
6. If `base_game\partnerSlotParam.xfbin` and `base_game\specialCondParam.xfbin` exist, overwrites them with the `systemFiles` copies (L2746-2753).
7. Finds `charsel\charsel.gfx` and `charicon_s\charicon_s.gfx` under `<root>\data\ui\flash\OTHER` and overwrites them with the `systemFiles` copies (L2756-2786).
8. Unconditionally writes `systemFiles\stagesel.vanilla.gfx` → `data\ui\flash\OTHER\stagesel\stagesel.gfx` and `stagesel_image.vanilla.gfx` → `...\stagesel_image.gfx` (L2787-2790).
9. If it exists, restores `data\system\nuccMaterial_dx11.nsh` from `systemFiles` (L2792-2795).

### 2. Expected mod folder layout

```
<GameModsPath>\                      default <GameRoot>\modmanager  (L81)
  <ModName>\                         mod root = folder containing Description.txt (L152)
    Description.txt  Author.txt  Icon.png  [ModdingAPI.txt]
    <characode>\                     CHARACTER: folder name IS the characode string, e.g. "5kgy" (L276, d.Name everywhere)
      characode.txt                  ASCII decimal int: the characode ID the mod's own files use (L332, L1437)
      ...\data_win32\<path under data>\*.xfbin   (only *.xfbin are copied, L1122)
      ...\<anything containing the characode>*.cpk  (first match only, L1358-1364)
      ...\*.hlsl                     shader entries appended to nuccMaterial_dx11.nsh (L1124)
      ...\partnerSlotParam.xfbin, ...\specialCondParam.xfbin   (any depth; ModdingAPI format)
    <StageFolder>\                   STAGE: marked by BGM_ID.txt (L290)
      BGM_ID.txt                     ASCII decimal int (L767)
      stageMessage.txt               12 lines "<lang>=<text>" in Program.LANG order (L832)
      stage_tex.png                  real PNG, embedded raw into st_img_l_N.xfbin (L848)
      ...\data_win32\stage\WIN64\stageInfo.bin.xfbin   (lower-case "s" required, L504)
      ...\*.cpk (first whose path contains the folder name), *.hlsl, other *.xfbin
```

- **Depth rule.** The grandparent of `characode.txt` and of `BGM_ID.txt` must equal a mod root, because `ModName_List.IndexOf(ModPath)` is looked up (L271-273, L292-294). The `<characode>` or stage folder must therefore be a **direct child** of the folder containing `Description.txt`. Otherwise `IndexOf` returns -1 and `EnableMod_List[-1]` throws.
- **`data_win32` path mapping.**
  - The target is `data_win32_modmanager\data\` + the substring after the first `"data_win32\"` (L1136-1137, L1553). The name comes from `DirectoryInfo(<root>\data_win32).Name`.
  - Example: `...\5kgy\data_win32\spc\5kgyprm.bin.xfbin` → `data_win32_modmanager\data\spc\5kgyprm.bin.xfbin` → CPK path `data/spc/5kgyprm.bin.xfbin`.
  - If `data_win32\` is absent from a path, `IndexOf` returns -1 and `Substring(10)` yields a garbage target path.
- **All file-name matches use case-sensitive `string.Contains` on full paths.** The characode-folder detectors are:

| Role | Pattern (`FullName.Contains`) | Line |
|---|---|---|
| moveset prm | `<characode>prm.bin.xfbin` | L1189 |
| duelPlayerParam | `spc\duelPlayerParam.xfbin` | L1199 |
| damageprm | `spc\damageprm.bin.xfbin` | L1209 |
| damageeff | `spc\damageeff.bin.xfbin` | L1219 |
| effectprm | `spc\effectprm.bin.xfbin` | L1229 |
| characterSelectParam | `ui\max\select\WIN64\characterSelectParam.xfbin` | L1239 |
| playerSettingParam | `spc\WIN64\playerSettingParam.bin.xfbin` | L1249 |
| privateCamera | `spc\privateCamera.bin.xfbin` | L1259 |
| skillCustomizeParam | `spc\WIN64\skillCustomizeParam.xfbin` | L1269 |
| spSkillCustomizeParam | `spc\WIN64\spSkillCustomizeParam.xfbin` | L1279 |
| spTypeSupportParam | `spc\WIN64\spTypeSupportParam.xfbin` | L1289 |
| player_icon | `spc\WIN64\player_icon.xfbin` | L1299 |
| awakeAura | `spc\WIN64\awakeAura.xfbin` | L1309 |
| appearanceAnm | `spc\WIN64\appearanceAnm.xfbin` | L1319 |
| afterAttachObject | `spc\WIN64\afterAttachObject.xfbin` | L1329 |
| partnerSlotParam | `partnerSlotParam.xfbin` | L1339 |
| specialCondParam | `specialCondParam.xfbin` | L1349 |
| cmnparam | `sound\cmnparam.xfbin` | L1379 |
| btlcmn | `sound\PC\btlcmn.xfbin` | L1389 |
| messageInfo | `message\WIN64\<lang>\messageInfo.bin.xfbin` | L1423 |

- **GFX targets.** `charsel\charsel.gfx` and `charicon_s\charicon_s.gfx` are searched under the **game's** `<root>\data\ui\flash\OTHER`, not under the mod (L1126-1129, L1398-1417). Despite their names, the variables `Modgfx_charselPath` and `Modgfx_charsel_iconsPath` point at game files, which are then patched in place.
- **Non-xfbin assets.** Only `*.xfbin` files are copied from `data_win32`. DDS textures, `.gfx` files and anything else in a mod's `data_win32` are ignored. [inference] Non-xfbin assets, such as `<icon>_charicon_s.dds` and `stagesel_image_<STAGE>.dds`, must ship inside the mod's `.cpk`.

### 3. Compile flow (`Button_Click_1`, L225-2686)

#### 3.0 Preparation (L227-329)

1. If `moddingapi\mods\base_game\specialCondParam.xfbin` is missing, `ExtractModdingAPI()` runs (L227-229).
2. `<root>\moddingapi\modmanager_assets\` is created or wiped (L231-237).
3. `SkipCharacode` is created as an **empty** list (L239). `SkipPSP_PresetID = { 0x14 }` (L240-242).
4. If `CleanGame`, `CleanGameAssets(false)` runs (L245-246).
5. The global message tables are loaded from `modPath.messageInfo` if it exists, otherwise from `systemFiles\message` (L247-252).
6. Enabled characode folders are collected, along with the mod's `Description.txt` and `Author.txt` text and name (L265-284). Enabled stage folders are collected the same way (L286-305).
7. Output paths are set (L308-329):
   - `datawin32` = `<root>\data_win32_modmanager\data`.
   - `nuccMaterialDx11` = `<root>\data\system\nuccMaterial_dx11.nsh`. This is the live game file, not the staging folder.
8. **Every param file is opened "edited copy if it exists, else vanilla".** `data_win32_modmanager` is deleted at the end of every compile (L2678-2679), and by `CleanGameAssets`. [inference] So every compile starts from the `systemFiles` vanilla templates. "Merging with previous edits" happens only for files saved mid-run (characode, unlockCharaTotal, player_icon, effectprm, damageeff), which are re-opened per character.

#### 3.1 Replace vs add decision (L330-353)

- For each characode folder `c`, the code:
  - reads `characode.txt` into the member `CharacodeID` (only used here),
  - opens `modPath.characode`, falling back to vanilla. It **permanently reassigns the static `modPath.characode`** to the vanilla path (L336-338).
  - sets `replace = true` if any vanilla characode string `.Contains(folderName)` (L343-347).
- The result is appended to `ReplaceCharacterList`, which is **never cleared** (no `.Clear()` anywhere; only L57 and L350).
  - **Bug:** a second compile in the same session indexes stale entries from the first run (`ReplaceCharacterList[i]`, L1439ff).
- The match is a substring test against vanilla codes, for example `"2nrt".Contains(x)`.
  - [inference] A folder named with a substring of a vanilla code would be misclassified as a replace.
- Two "add" mods with the same new characode are both classified as add, because the decision is made before anything is added.

#### 3.2 Per character (L1116-2474)

Per-character setup:
- Builds file lists (`*.txt`, `*.xfbin`, `*.cpk`, `*.hlsl`) and runs the detectors in the table above.
- `originalChaExist` is set if `characode.txt` is found (L1368-1377). The body runs only if it exists (L1436).
- `OldCharacode` = the integer read from `characode.txt` (L1437).

**New characode ID (L1439-1465)**

- **Add path.**
  - Opens `data_win32_modmanager\data\spc\characode.bin.xfbin`, or vanilla if it does not exist.
  - `while SkipCharacode.Contains(Count+1) AddID("2nrt")`. This pads with dummy `2nrt` entries; [verified] `2nrt` is entry 1 of vanilla characode.
    - Dead code: `SkipCharacode` is never populated.
  - `AddID(folderName)` appends the 8-byte entry (`Tool_CharacodeEditor_code.cs:120-123`).
  - Saves the file back to the staging path.
  - `CharacodeID` = 1-based index of the first list entry that `.Contains(folderName)`.
  - [verified] The bundled template's count field (u32 at entries-start-4) is `0xE6` = 230. The first added character therefore gets ID 231, unless a substring collision returns an earlier index.
- **Replace path.** `CharacodeID = OldCharacode`, i.e. the value from `characode.txt` (L1464).

**Shaders.** Applies to both the character path (L1467-1481) and the stage path (L571-585).
- Reads `<root>\data\system\nuccMaterial_dx11.nsh` without an existence check.
- Takes the entry count as u16 LE at **0x0E**. [verified] The template has magic `NUP4`, size u32 LE at 0x04 = 0x124060 (equal to the file length), and count 0xA6 at 0x0E.
- Appends each `.hlsl` file's raw bytes, deduplicated by file name within this run only (`UsedShaders`).
- Writes the new count (2 bytes LE at 0x0E) and the new total length (4 bytes LE at **0x04**), then writes the file back in place.
- [inference] The `.hlsl` files must be pre-built NUP4 shader entries (the template entries start `00 F0 00 00 … DXBC`), not HLSL source.
- With `CleanGame` effectively stuck on (or off), repeated compiles without a clean append the shaders again.

**specialCondParam (L1482-1494) and partnerSlotParam (L1495-1509)**
- Reads the mod file and overwrites **4 bytes LE at 0x17** with `CharacodeID` (`b_ReplaceBytes(..., GetBytes(CharacodeID), 0x17)`, Invert=0).
- Appends the whole mod file to `moddingapi\mods\base_game\<same name>.xfbin`.
- [verified] These are ModdingAPI files, not real xfbin:
  - Records are 0x20 bytes: a type string (`COND_*` / `PARTNER_TYPE_*`) of up to 0x17 bytes, then the characode as u16 LE at +0x17.
  - Source: `ns4moddingapi/d3dcompiler_47_og/SpecialConditionManager.cpp:18-39` and `PartnerManager.cpp:107-128`.
  - Only the **first** record of the mod file is re-keyed.
- **Bug (L1504):** the partnerSlotParam existence check tests `specialCondParam.xfbin`, then reads `partnerSlotParam.xfbin`.
- Neither file is rebuilt from vanilla per compile; it is appended to. [inference] Only `CleanGameAssets` restores them, so with clean disabled, records accumulate.

**CPK (L1510-1525; stage path L747-762)**
- For the first `.cpk` whose path contains the folder name, runs `YaCpkTool.CPK_extract` into `<cpkdir>\<cpkname>\`. This is a side effect inside the user's mod folder.
- Copies the extracted tree into `moddingapi\modmanager_assets\`, overwriting, then deletes the extraction folder.

**Plain copy (L1527-1557)**
- Every `*.xfbin` whose **file name** contains none of the following strings is copied to the staging path, unless its full path contains `moddingapi`:
  `characode, cmnparam, duelPlayerParam, awakeAura, appearanceAnm, afterAttachObject, characterSelectParam, playerSettingParam, emizeParam` (covers skill/spSkillCustomizeParam)`, spSkillCustomizeParam, player_icon, damageeff, effectprm, conditionprm, damageprm, unlockCharaTotal, messageInfo, btlcmn, StageInfo, select_stage, privateCamera, spTypeSupportParam`.
- The stage path list (L542-562) is the same except it uses `skillCustomizeParam` and lacks `select_stage`.
- **Silently dropped** (excluded and never merged): `conditionprm`, a mod's `unlockCharaTotal`, a mod's `characode`, and character-side `StageInfo` / `select_stage`.
- `partnerSlotParam` and `specialCondParam` are not excluded by name. [inference] They usually live under a `moddingapi` path, which the full-path filter excludes.
- The moveset `*prm.bin.xfbin` is copied here, then overwritten later by the hit-ID remap.

#### 3.3 Per-file merge rules

**duelPlayerParam (L1558-1614)**
- Replace: every vanilla entry whose `BinName.Contains(folderName)` gets all fields from the mod's **entry 0**: BinPath, BinName, Data, CharaList, CostumeList, AwkCostumeList, DefaultAssist1/2, AwkAction, ItemList, ItemCount, Partner, SettingList, Setting2List, EnableAwaSkillList, VictoryAngle/Pos/Unknown, AwaSettingList.
- Add: appends entry 0 and increments `EntryCount`.

**playerSettingParam (L1615-1732)**
- Replace: for each mod entry `y`:
  - If a vanilla entry has the same `CharacterList` string, copies Characode, OptValueA-C, c_cha_a, c_cha_b, OptValueD and OptValueE. **PresetID is not copied.**
  - Otherwise (a costume addition) it is appended as described next.
- Append and add:
  - `new_presetID` = **smallest positive integer** not among the current PresetIDs and not `0x14` (L1640-1649, L1688-1696). `maxValue` is computed but unused (L1644).
  - In the mod's own list, `OptValueE == old_PresetID` is rewritten to the new ID (L1652-1655, L1699-1702).
  - Add mode also sets the appended entry's `CharacodeList = CharacodeID` (L1706). Replace mode keeps the mod's characode.
  - [inference] OptValueE links an alt costume to its base preset. Entries already appended earlier keep stale OptValueE values if they reference a later entry.
- **unlockCharaTotal**, for every appended preset:
  - Re-opens the staging copy, or vanilla.
  - `AddID_Importer(new_presetID, 1)` appends the 12-byte record `[presetID u16][00 00][01 00 00 00][01 00 00 00]` (`Tool_UnlockCharaTotalEditor_code.cs:20-38`).
  - Saves to `data\duel\WIN64\unlockCharaTotal.bin.xfbin` (L1669-1680, L1717-1728).

**privateCamera (L1734-1750)**
- Replace: `privateCameraParam[CharacodeID - 1] = mod[0]`. This assumes the file is a dense array indexed by characode-1.
- Add: appends `mod[0]`. If the mod has no privateCamera, it appends a default entry with 11 floats = -1.0 (`Tool_privateCamera_code.cs:18-30`) to keep the index alignment.

**characterSelectParam (L1752-1813)**
- `SearchMaxPositionAndPageIndex()` (`Tool_RosterEditor_code.cs:28-50`) returns `[maxPage, pos]`:
  - If the highest page has slot 27, it returns page+1, slot 1. Otherwise it returns max slot + 1 on that page. [inference] Pages hold 27 slots.
  - It is computed once per mod, before that mod's entries are added.
- Replace: entries matched by `CharacterList` string get Page, Position, Costume, Cha, Accessory, NewId and GibberishBytes from the mod. Unmatched entries are appended with the mod's own page and slot.
- Add: every mod entry (all costumes) is appended at the same `(maxPage, maxSlot)`.
- **charsel.gfx patch (L1807-1812)**, only when the mod has a characterSelectParam:
  - Finds `02 68 F7 06 5E F8 06 24 03 68 F8 06 5E F9 06 24` in the game's `charsel.gfx`.
  - Writes `(byte)maxPage` at match + 0x10 and saves the file in place.
  - [inference] This is AS3 bytecode: `pushbyte 2; initproperty #0x377; findproperty #0x378; pushbyte 3; initproperty #0x378; findproperty #0x379; pushbyte <N>`. The patched byte is the operand of the last `pushbyte`, i.e. the max page index.

**skillCustomizeParam (L1814-1943)**
- Replace: for vanilla entries whose characode equals the mod's **entry-0 characode**, copies all per-skill fields: Skill1-6, SkillAwa, the `_ex`, `_air`, `_CUC` and `_CUCC` variants, and the Priority, ex/air Priority lists. The mod file must carry the vanilla characode.
- Add: appends entry 0 with characode = `CharacodeID`.

**spSkillCustomizeParam (L1944-1993)**
- Same pattern: replace by entry-0 characode, or add with `CharacodeID`.
- Fields: spl1-4 `chUsageCountValue` (int and float), Name, Prior, and `WeirdValuesList`.

**spTypeSupportParam (L1994-2014)**
- Add: entry 0 with `.characode = CharacodeID`, appended.
- **Bug in replace mode (L2000-2006):** for every vanilla entry whose characode differs, the `else` branch **appends another copy** of the mod entry. Roughly `EntryCount-1` duplicates are added.

**awakeAura (L2015-2055)**
- Removes all vanilla entries whose characode **string** equals the folder name.
- Appends every mod entry whose characode string equals the folder name.
- There is no numeric remap, because the file is keyed by characode string.

**player_icon (L2056-2103)**
- Opens the staging copy or vanilla, plus a vanilla copy for reference.
- Removes entries whose numeric characode equals `CharacodeID`.
- Appends mod entries whose characode equals `OldCharacode`, re-keyed to `CharacodeID`.
- Any `IconList` name not in vanilla and not already queued is added to `player_icon_entries_list`. This list drives the charicon_s.gfx rebuild.
- Saves immediately to `data\spc\WIN64\player_icon.xfbin`.

**appearanceAnm (L2104-2150)**
- Removes entries with characode == `CharacodeID`.
- Appends mod entries with characode == `OldCharacode`, re-keyed to `CharacodeID`, with all 13 fields.

**afterAttachObject (L2151-2205)**
- Removes and re-adds entries keyed by the `characode1` string == folder name. There is no remap.

**cmnparam (L2206-2278)**
- Only the **Player** section is merged.
- Replace: the first entry whose `Player_Characode` `.Contains(folderName)` gets the mod's entry-0 fields: PlFileName, PlAwa, PlAwa2, EvName, UJEvName, UJ 1/2/3/Alt CutIn and Atk, PartnerCharacode, PartnerAwaCharacode. If none is found, the entry is appended.
- Add: appends.

**effectprm, damageeff and prm hit IDs (L2279-2391)**
- Runs **only when both the moveset prm and damageeff exist**, and the mod's damageeff has entries.
- **effectprm** (only if the mod has one): each mod entry gets ID `max(vanilla IDs)+1`, and the old→new map is recorded. Saved to `data\spc\effectprm.bin.xfbin`.
- **damageeff:**
  - The mod's `EffectPrmId` values are remapped through that map.
  - Each mod entry is appended with `HitId = max+1`, and old→new hit IDs are recorded.
  - `ExtraEffectPrmId` is **not** remapped.
  - **Bug (L2340-2346):** if `ExtraHitId` refers to an already-remapped hit, the loop sets it to the *last* `NewHitIds` value. It also **never adds `ExtraHitId` to the original list in that case**, which misaligns the parallel lists. Forward references are not detected.
  - Saved to `data\spc\damageeff.bin.xfbin`.
- **prm:**
  - For every movement record longer than 0x40 bytes, reads u16 LE at **0x82**. If it equals an old hit ID, writes the new one.
  - Saves to the prm's mapped `data_win32` path (L2384-2388).
- If the mod has an effectprm but no damageeff or prm, effectprm is not merged at all.

**damageprm (L2392-2410)**
- Mod entries whose `NameID` is absent are appended.
- Existing entries get their value bytes overwritten when they differ.

**messageInfo (L2411-2433)**
- `ModmessagePathList` holds the path of the **last** language found. Its prefix before `\WIN64` is passed to `OpenFilesStart`, which loads `<prefix>\WIN64\<lang>\messageInfo.bin.xfbin` for all 13 languages (`Tool_MessageInfoEditor_code.cs:31-39`).
- Every mod entry (CRC32, main text, extra text, ACB, cue, voice-only) is **appended without deduplication**. [inference] Mods must ship only new or overriding entries.
- Saved once at the end to `data\message\WIN64\<lang>\messageInfo.bin.xfbin` (L2656), only for languages opened from the base (vanilla templates have no `jpn`).

**btlcmn (nus3bank, L2435-2469)**
- Each TONE sound whose name is absent from the vanilla btlcmn is appended with all TONE fields.

**`_pl` sound banks (L2475-2492)**
- After all characters, every `*_pl.xfbin` under the staging `\sound\PC\` gets its nus3bank `FileID` (the BINF ID, `Tool_nus3bankEditor_code.cs:104,414`) set to `0x325 + s` and is re-saved.
- [inference] This avoids bank-ID collisions between mods.
- All `*.backup` files in staging are deleted (L2494-2498).

#### 3.4 Final saves (L2502-2606)

- **Always saved to staging:**
  - `spc\duelPlayerParam.xfbin`
  - `spc\WIN64\{playerSettingParam.bin, skillCustomizeParam, spSkillCustomizeParam, spTypeSupportParam, awakeAura, appearanceAnm, afterAttachObject}.xfbin`
  - `ui\max\select\WIN64\characterSelectParam.xfbin`
  - `sound\cmnparam.xfbin`
  - `spc\damageprm.bin.xfbin`
  - `sound\PC\btlcmn.xfbin`
  - `spc\privateCamera.bin.xfbin`
- **separam is rebuilt from vanilla** (L2589-2606):
  - `separam[0x000..0xE2A)`
  - BE u32 `count*0x20+6`
  - `00 00 00 01 00 79 00 00`
  - BE u32 `count*0x20+2`
  - u16 LE `count`
  - `count` × 0x20-byte records, each the ASCII TONE name (truncated to 31 chars, zero-padded)
  - `separam[0x815C..0xDF0E)`
  - Here `count` = the merged btlcmn TONE count. [verified] The vanilla file is 0xDF0E bytes. Note: `b_AddBytes(…, idx, count)` treats `count` as an **end index** (`MainFunctions.cs:160-183`).

#### 3.5 charicon_s.gfx rebuild (L2609-2654)

Runs if the game's `charicon_s.gfx` was found during the character loop. It rebuilds from `systemFiles\charicon_s.gfx`, split into four regions:
- header `[0,0xAB)`
- body1 `[0xAB,0x3714)`
- body2 `[0x3714,0x4634)`
- end `[0x4634,+0xA372)`

For each new icon name `N` (index `i`):
- **Header:** a Scaleform tag `(0x4C+len, 0xFC)`. [inference] This is tag 1009 DefineExternalImage2. Fields: id `4+i` (u16), then `09 00 0E 00 80 00 80 00 00` ([inference] format bytes, 128×128, empty export name), then the filename `"<N>_charicon_s.dds"` prefixed by a length byte.
- **Body1:** a 0x47-byte template.
  - It starts `0C FC`. [inference] Tag 1008 DefineSubImage: id `0x187+2i`, image `4+i`, rect 0,0,128,128.
  - It is followed by `BF 00 33 00 00 00`. [inference] DefineShape, long length 0x33: id `0x188+2i` at +0x14, fill bitmap `0x187+2i` at +0x29.
- **Body2:**
  - `FF 0A` + int32 `len+1` + `N` + `00`. [inference] FrameLabel = icon name.
  - Then `85 06 03 01 00 <0x188+2i u16>`. [inference] PlaceObject2 at depth 1.
  - Then `40 00`. [inference] ShowFrame.
- **Count fixups** (all u16 LE):
  - body2 +0x02 = `len-4`; body2 +0x06 = `0x187+2n`; body2 +0x08 = `0xC0+n`.
  - end +0x08 = `0x188+2n`; end +0x15 = `0x187+2n`; end +0x7D = `0x188+2n`; end +0xA2C4 = `0x187+2n`.
  - u32 at 0x04 = total length.
- The result is written over the game's `charicon_s.gfx`.

#### 3.6 Packing and output (L2658-2682)

- If `moddingapi\modmanager_assets\` is non-empty:
  - `CPK_repack` builds it into `moddingapi\modmanager_assets.cpk`.
  - The CPK settings are `ModeFilename`, `CodecDpk`, align 2048, with paths relative to the folder (`YaCpkTool.cs:51-80`).
  - It is copied to `moddingapi\mods\base_game\modmanager_assets.cpk`, along with a `.cpk.info` containing `20 00 00 00` (priority 32).
- If `data_win32_modmanager\` is non-empty:
  - It is repacked to `<root>\data_win32_modmanager.cpk`, with internal paths `data/...`.
  - It is copied to `base_game\data_win32_modmanager.cpk`, along with a `.cpk.info` containing `21 00 00 00` (priority 33).
- Temporary CPKs and both staging folders are deleted.
- Message box: "Finished compiling."

### 4. Stage mod flow (L475-1025)

#### 4.1 StageInfo merge (L476-806)

- Opens the staging StageInfo, or vanilla `systemFiles\StageInfo.bin.xfbin`.
- For each enabled stage folder, the code:
  - copies non-excluded `*.xfbin` files,
  - appends `.hlsl` shaders,
  - looks for `stage\WIN64\stageInfo.bin.xfbin`. The match is case-sensitive: a vanilla-cased `StageInfo.bin.xfbin` is **not found**, and it is also excluded from copy by the `StageInfo` name filter.
- **Only entry 0** of the mod's StageInfo is used (`x = 0`, L591):
  - If its name is **not in `StageOriginalList`**, all ~60 per-stage lists (MainStageSection, c_sta, BTL_NSX, lighting, glare, shadow, secondary/breakable-object sections, etc.) are appended. The stage is then queued for UI generation: stage name, `c_sta` message ID, the lines of `stageMessage.txt`, and the `stage_tex.png` path (L592-671).
  - Otherwise, the same fields overwrite the vanilla entry at `IndexOf(name)` (L672-746).
- `StageOriginalList` (L354-399) has 44 entries:
  `STAGE_SD62B, SD62A, SD01B, SD03B, SD03E, SD12A, SI00A, SD01D, SI06A, SD14A, SI01A, SI01A (duplicate), SD06A, SD07A, SD07B, SD10A, SI09A_NR, SI08A, SD13A, SD15A_NOSNOW, SD17A, SD16A, SD22A, SD25A, SD23A, SD21A, SD19A, SD33A, SD05D, SD04B, SI43A, SI35A, SI33A, SI42B, SI42A, SI44A, SI45A, SI50E, SD60A, SD05B, SI51C, SD70B, SI70A, SI71A`
  (each prefixed `STAGE_`). [verified] The bundled `select_stage.xfbin` lists 43 stages, ids 1-43, from `STAGE_SD62B` to `STAGE_SI71A`.
- CPK handling is the same as for characters (L747-762). It is nested inside the "StageInfo found" block, as is BGM.
- Saves `data\stage\WIN64\StageInfo.bin.xfbin` (L801-804).

#### 4.2 BGM patch via `FreeBGM_slot` (L404-474, L763-797)

- `FreeBGM_slot` holds **69** addresses, `0x1527840 … 0x1528780`, all 0x20-aligned with gaps.
- For every stage mod that has a StageInfo, whether it adds or replaces a stage:
  - `name` = folder name of `stage_tex.png`'s directory. [inference] This is the stage folder, expected to be named after the stage ID.
  - It creates `moddingapi\mods\<name>\` and writes `<FreeBGM_slot[0] as hex>.ns4p` containing 16 bytes:
    `crc32(name)` (4 bytes) ‖ `int32 LE BGM_ID` ‖ `FF FF FF FF` ‖ `00 00 00 00`
  - The slot is removed from the list. Once all 69 slots are used, no patch is written and nothing is reported.
  - `crc32` is CRC-32/BZIP2: poly 0x04C11DB7, MSB-first, init and xorout 0xFFFFFFFF. The value is serialised little-endian via `BitConverter` (`MainFunctions.cs:335-360`).
  - It also writes `info.txt` (`"<ModName> - <name>|<description>|<author>"`) and an empty `clean.txt`, so that CleanGameAssets deletes the folder.
  - Both branches of the `if` at L763 do the same thing. Copying the mod's own `moddingapi\mods\<name>` folder is commented out (L765).
- **Where the bytes land.** [verified] The ModdingAPI applies `.ns4p` files by parsing the file name as hex and `memcpy`-ing the file's bytes to `moduleBase + address`, i.e. an RVA in the **running NSUNS4.exe** (`ns4moddingapi/d3dcompiler_47_og/PatchManager.h:15-80`). The exe on disk is never modified.
  - The file is read with a text-mode `ifstream` and copies `count-1` bytes. [inference] CRC bytes `0x1A` or `0x0D 0x0A` could truncate or alter the patch.
  - [inference] The target is a BGM table in the exe's `.data` section, with 0x20-byte records `{u32 stageHash, i32 bgmId, -1, 0, …}`.
  - [verified] I could not confirm the target table in the available disassemblies. At RVA 0x1527840:
    - `NSUNS4_release.exe` (Ghidra project) holds unrelated `{id, 2, -1×4, char* "sub_xx_xx_snd"}` records.
    - `NSUNS4_1.07.exe` holds pointer + 0x0E records.
  - The offsets are therefore specific to an exe build not present there.
- **Missing `stage_tex.png`.** `mod_img_tex_path == ""` and `Path.GetDirectoryName("")` throws on .NET 4.7.2 (L763). [inference] A stage mod with a StageInfo but no `stage_tex.png` crashes the compile.

#### 4.3 New-stage UI generation (L808-1025, only if stages were added)

`st` is the 0-based index of the added stage. New stages get **XML id `44+st`** and **image index `43+st`**. [inference] Image index = id-1.

**select_stage.xfbin** (from `systemFiles`):
- The template is split into header `[0,0x144)`, body `[0x144,+0xBEB)` and end `[0xD39,+0x14)`. The 10 bytes in between are `\r\n</_root>`, which are dropped.
- One line is appended per stage:
  `\r\n\t<stage id="<44+st>" nameid="<msg>" stageid="<STAGE_ID>" hell="0"/>`
  where `msg` = `"c_modmanager_sta_" + st + 1` (string concatenation, giving `…_01`, `…_11`, `…_21` …) if `stageMessage.txt` has lines, else the StageInfo `c_sta` ID (L816-827).
- `\r\n</_root>` is re-appended.
- Sizes are written big-endian: body+add at **0x140** and body+add+4 at **0x134** (L1011-1014). [verified] The template has `0xBF5` and `0xBF9` there.
- Output: `data\ui\max\select\select_stage.xfbin` (L1019-1021). This is not under `WIN64`.

**Messages (L828-845)**
- For `l < 12` only, i.e. **`jpn` is skipped**, appends `crc32(msg)`, `UTF8(line[l] minus "<LANG[l]>=")` as main and extra text, `ACB = -1`, `cue = -1`, `voiceOnly = 0`.
- `stageMessage.txt` must have ≥12 lines in `Program.LANG` order. If it is missing, `ReadAllLines("")` throws (L669).

**st_img_l_<43+st>.xfbin (L846-875)**
- Template selection by index: 10-99 uses `st_img_l_10` (header 0x12C bytes), 100-999 uses `_100` (0x12C), and `>1000 && <10000` uses `_1000` (0x130). Exactly 1000 matches nothing.
- [verified] The template is an xfbin with one nuccChunkBinary, path `Z:/char/x/stagesel/tex_l/st_img_l_10.png`, payload = PNG (template 1428×588).
- New file = header + `stage_tex.png` bytes + 0x14-byte trailer `00 00 00 08 00 00 00 02 00 79 18 00 00 00 00 04 00 00 00 00`.
- Writes BE `pngLen` at header-4 (0x128) and BE `pngLen+4` at header-16 (0x11C).
- Replaces the chunk name found by searching `st_img_l_1` from 0xA8 with `st_img_l_<43+st>`. The path string is left unchanged.
- Output: `data\ui\flash\OTHER\stagesel\tex_l\st_img_l_<n>.xfbin`.

**stagesel_image.gfx (L878-923)**
- Built from the template split into header `[0,0x55)`, body1 `[0x55,+0xC0D)`, body2 `[0xC62,+0x45D)` and end `[0x10BF,+0x8DF)`.
- Per stage:
  - **DefineExternalImage2** [inference]: id `st+1`, `09 00 0E 00 A8 00 4C 00 00` (168×76), file `stagesel_image_<STAGE_ID>.dds`.
  - **DefineSubImage** [inference]: id `0x55+2(st+1)`, image `st+1`, rect 0,0,0xA8,0x4C.
  - **DefineShape**: id `0x56+2(st+1)`.
  - **FrameLabel** `img_s_<43+st>` + PlaceObject2 + ShowFrame.
- Count fixups (u16 LE):
  - end +0x11 = `0x57+2n`; end +0x48 = `0x2B+n`; end +0x53 and +0x8B8 = `0x58+2n`.
  - body2 +0x4C = `0x45B+len(add)`; body2 +0x50 = `0x58+2n`; body2 +0x52 = `0x2C+n`.
  - u32 at 0x04 = total length.
- Written **directly** to `<root>\data\ui\flash\OTHER\stagesel\stagesel_image.gfx`.

**stagesel.gfx (L925-1008)**
- Built from the **pre-patched** template, split into header `[0,0x2EF)`, body `[0x2EF,+0x5C1)` and end `[0x8B0,…)`.
- `stagesel_slot_posList` holds 40 PlaceObject2 templates (L926-967). [inference] Tag 26: flags `0x26`, depth, char 9, matrix.
- For `st = 1..n-1` (the **first added stage is skipped**; [inference] the template already contains slot 43), it takes template `(43+st)%40`, then:
  - sets the depth u16 to `0xDB+5st` (at +0x03 for short-header records, +0x07 for long),
  - appends the name `mc_stage_image<43+st>` + `00`,
  - adjusts the length byte by `len-16`, so the template lengths already include a 16-char name,
  - appends the record to the body.
- body +0x02 = `0x5BF + addLen` (u16).
- `pageCount = (43+n)/40` (integer division) is written as one byte at `find(68 B1 07 5E B2 07 24 02)+7`. [inference] This is the operand of `pushbyte`.
- u32 at 0x04 = length. Written directly to `<root>\data\ui\flash\OTHER\stagesel\stagesel.gfx`.

### 5. How the result reaches the game

| Output | Location | Loaded by |
|---|---|---|
| All merged/copied `data\...` xfbin | `moddingapi\mods\base_game\data_win32_modmanager.cpk` + `.cpk.info` = 33 | ModdingAPI CpkLoader (`NS4Framework.cpp:301-325`; priority = u32 LE from `.info`, default 13) |
| Extracted contents of mods' `.cpk` | `moddingapi\mods\base_game\modmanager_assets.cpk` + `.info` = 32 | same |
| special-condition / partner records | appended to `base_game\specialCondParam.xfbin` / `partnerSlotParam.xfbin` | ModdingAPI (`NS4Framework.cpp:327-334`) |
| Stage BGM | `moddingapi\mods\<stage>\<RVA>.ns4p` (+ `info.txt`, `clean.txt`) | ModdingAPI PatchManager, in-memory exe patch |
| Shaders | `<root>\data\system\nuccMaterial_dx11.nsh` (modified in place) | game, loose file |
| charsel / charicon_s / stagesel / stagesel_image `.gfx` | `<root>\data\ui\flash\OTHER\...` (overwritten in place) | game, loose files |

- **ModdingAPI dependency.**
  - [verified] The API only loads mod folders that contain an `info.txt` (`NS4Framework.cpp:142-170`). `base_game\info.txt` comes from the bundle.
  - The source in `refs/ns4moddingapi` reads `info.txt` line by line, whereas the manager and the bundled mods write a single `Name|Desc|Author` line. [inference] The shipped API binary parses `|`.
  - The manager never patches the exe on disk. Exe changes come only from the bundled character-limit `.ns4p` patches and the stage-BGM `.ns4p` patches.
- **Nothing is written to `data_win32\`.** That path is only used to derive the folder name `data_win32` for path mapping (L1132-1137).

### 6. Known limitations and bugs

1. **Clean checkbox does nothing.** `CheckBox_Checked` never updates `CleanGame` (L2944-2946).
2. **Stale replace flags.** `ReplaceCharacterList` is never cleared (L57, L350), so a second compile per session uses stale replace/add flags.
3. **Lists grow and flags are lost.** `EnableMod_List` is never cleared (L153) and enable states are not persisted.
4. **Parallel lists misalign.** The Icon, Author, Description and ModdingAPI lists are built by independent `GetFiles` calls (L135-171). A mod missing `Icon.png` or `Author.txt` shifts all later indices. Missing files throw in `ModsList_Selected` (L200-211) and in compile (L277-278).
5. **Delete mod.** Removes by mod index from `ImportedCharacodesList` and `ModdingAPI_requirement_Paths` (L2932-2933), which is the wrong index space and can go out of range.
6. **InstallMod.**
   - The `.NUS4` upper-case extension is not extracted (L2997).
   - Archives are copied before validation (L2999).
   - RAR is unsupported.
7. **Wrong existence check.** partnerSlotParam checks for `specialCondParam.xfbin` (L1504).
8. **Only the first ModdingAPI record is re-keyed.** specialCondParam/partnerSlotParam rewrite only the record at offset 0x17. Files are appended rather than rebuilt, so they accumulate when not cleaned.
9. **spTypeSupportParam duplicates.** Replace mode appends duplicates for every non-matching entry (L2000-2006).
10. **damageeff `ExtraHitId` remap is broken** (L2340-2346). Also, effectprm and damageeff merging is skipped unless both the prm and damageeff exist (L2279).
11. **Substring characode matching.**
    - Replace detection uses `.Contains` (L344), and the new-ID lookup uses `.Contains(d.Name)` (L1458).
    - `duelPlayerParam` and `cmnparam` matching also use `.Contains` (L1565, L2215).
    - [inference] These can match the wrong entry.
12. **`SkipCharacode` is always empty** (L239), so the `2nrt` padding is dead code. `maxValue` in the PSP code is unused (L1644).
13. **Stage messages.** `jpn` is skipped (`l < 12`, L828), and `jpn` messageInfo is never written because the vanilla templates lack it. The ID string concatenation `"c_modmanager_sta_" + st + 1` (L821, L831) works but is not what was intended.
14. **Stage mods.**
    - They need a lower-case `stageInfo.bin.xfbin` (L504), a `stage_tex.png` (crash otherwise, L763), and a 12-line `stageMessage.txt` (crash otherwise, L669).
    - Only StageInfo entry 0 is used.
    - At most 69 BGM slots are available, with no warning when they run out.
    - The image range check `>1000` excludes exactly 1000 (L859).
    - The stagesel slot loop skips the first added stage, which relies on the pre-patched template (L978).
15. **Shader appends are not idempotent** across compiles when the game is not cleaned. The file is read without an existence check (L573, L1469).
16. **Dropped mod files.** `conditionprm` and a mod's `unlockCharaTotal` and `characode` are never merged. Non-xfbin files in a mod's `data_win32` are never copied (L1122, L486).
17. **Persistent side effects on the game install.** The compile mutates the game's loose `data\` files in place (`charsel.gfx`, `charicon_s.gfx`, `stagesel*.gfx`, `nuccMaterial_dx11.nsh`). Only "Clear game" restores them.
18. **Template paths depend on the working directory** (`OriginalPath.cs`).
19. **The static `modPath.characode` is reassigned** to the vanilla path on fallback (L336-338). L310 resets it on each compile.
20. **`CleanGameAssets` uses a non-recursive `Directory.Delete`** on `moddingapi\mods\modmanager_assets` (L2740-2741), which throws if the folder is non-empty.
