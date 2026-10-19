# storm-re — Phase 3.6–3.8: `scene_dispatch`, `patch_diff`, `export`

Status: implemented and live-tested 2026-10-19

## `scene_dispatch`

Seeds: `Movie::Invoke`, `ccSceneManager::AssignSceneChange`/`Alt`/`ChangeScene`,
`0xABD020` message lookup, `0xAB93D0` stage-name lookup, plus
`ccSceneManager::*` names matching Change/Assign/Scene/Dispatch/Load.

Output: roles (`message|ui|scene|stage`), interesting strings
(`c_sta_*`, `.gfx`, option/message/scene), callers, verified direct edges,
`message_lookup`, and the known runtime ids `0x5300` (boss root) / `0x5301`
(boss IA).

Live (s4, 15 seeds): 15 functions, message lookup `0xABD020`, both ids, no
direct edges among the selected scene/message functions. `c_sta_*` strings were
not present in these seeds; the tool reports that instead of inventing stage
names.

## `patch_diff`

Batch function diff between two builds:

- common game symbols (`cc`, `Nucc`, `ns`, `mm`), independent RVA resolution
- signature equality, line similarity, symbolic callee delta
- `changed` if signature differs or similarity < 0.995
- `--seeds` for a targeted set; `--include-same` to keep unchanged pairs

Live (`s4` → `s4-debug`, 5): 5 compared, 5 changed, 0 failed. Example:
`ccUiOption::SetHelpKey`, `ccPlayer::ChangeAnm`, `ccUiAdvMiniMap::CalcMapScale`.

Clean-vs-modded NSUNS1 (`s1-clean` → `s1`): 8,708 common game symbols, 8,701
byte-compared, 37 changed, 8,664 same, 7 byte-read failures. Examples:
`ccPlayerRpg::CtrlAct_RPG_DASH`, `ccPlayerRpg::CtrlAct_RPG_JUMP`,
`ccAreaManager::CreateEffect`. `diff` shows the actual patch: calls redirected
from `FUN_14032...` to `FUN_141012590`/`FUN_141012670` in the mod's extra
sections.

The clean exe is the Windows install file
`E:\SteamLibrary\steamapps\common\QWANT\NSUNS1.exe` (SHA-256 `a68ea53d…`),
imported as `/NSUNS1_steam_a68ea53d.exe-92b38e`. Its symbols are inherited from
the modded `s1` import by RVA (medium confidence).

## `export`

Writes `storm-re-<topic>.md` (or `--out`) from SQLite index facts and cached
cross-build maps. No Ghidra call, no invented prose.

Live (`input`, 5): 3 ok entries, 2 skipped (missing 1.07 entries), cross-build
map for `ccPlayer::ChangeAction` → `0x84B2F8` (name, 0.70). Output includes
signature, caller/callee counts, caveats.

## MCP

New tools: `storm_scene_dispatch`, `storm_patch_diff`, `storm_export`.
Tool count: **18**.

## Tests

Unit: `test_scenedispatch.py`, `test_patchdiff.py`, `test_export.py`.
Live: `test_live_phase3_scenedispatch.py`, `test_live_phase3_patchdiff.py`,
`test_live_phase3_export.py`.

Full suite: 170 unit tests, 53 live tests (Phases 0–3.8).

## Limits

- `scene_dispatch`: vtable dispatch is not followed; ids are runtime, not exe.
- `patch_diff`: common-name matching only; missing names are skipped. Clean vs
  modded needs the clean exe imported.
- `export`: only indexed facts; run `index` first for a non-empty report.
