# storm-re — Phase 3.0: `symbolize`

Status: implemented and live-tested 2026-10-19
Depends on: Phase 0 (symbol index, decompile cache), Phase 2 (MCP server)

## Goal

Turn Ghidra's placeholder names into Storm names in the text an agent reads:

```c
void FUN_1407ab468(longlong *param_1,int param_2)
{
  bVar1 = *(byte *)(DAT_1416663c8 + 0x942);
  ...
  FUN_14076b4b0();
  ccPlayer::ResetBunshinState(param_1);
}
```

becomes

```c
void ccPlayer::ChangeAction(longlong *param_1,int param_2)
{
  bVar1 = *(byte *)(DAT_1416663c8 + 0x942);
  ...
  FUN_14076b4b0();
  ccPlayer::ResetBunshinState(param_1);
}
```

No new analysis: it is a deterministic rewrite using `sha + rva + name_version`.

## Scope

- Rewrite `FUN_<hex>` and `SUB_<hex>` when the RVA has a real symbol.
- Keep `thunk_` as `thunk_<name>`.
- Rewrite `DAT_<hex>` only when a non-placeholder data symbol exists.
- Leave `LAB_`, `UNK_`, `PTR_FUN_`, `PTR_DAT_` untouched: replacing them changes
  semantics or is usually a local label.
- Leave unresolved tokens untouched and count them.

## Algorithm

1. Resolve the target and load the decompile from the Phase 0 cache.
2. `base = build.base`; for each token address `va`, `rva = va - base` when
   `va >= base`, else `rva = va` (32-bit / already-RVA fallback).
3. Look up the best symbol at `rva` (`manual` > `nucc` > `trilogy` > confidence).
4. Skip names that are still placeholders (`FUN_`, `SUB_`, `LAB_`).
5. Sanitize for display: keep `[A-Za-z0-9_:~]`, replace anything else with `_`
   (`_Call_func$catch$0` -> `_Call_func_catch_0`, `operator new` ->
   `operator_new`). The original name is retained in the JSON mapping.
6. Replace every occurrence; return the rewritten code and the mapping.

Strings and comments are not special-cased; a `FUN_` token inside a string is
rare and would be rewritten. Documented as a known limitation.

## CLI

`storm-re symbolize <target> [-b BUILD] [--max-bytes N] [--no-header] [--write PATH] [--json]`

- Default: header (build/sha/rva/name/renamed/unresolved) then code.
- `--max-bytes` default 16000, truncation marker appended.
- `--no-header` prints code only, for piping.
- `--write` writes the code to a file (never to the Ghidra project).
- `--json` returns `code`, `mapping`, `renamed`, `unresolved`, `truncated`.

## Index integration

`index_entry` gains `symbolized TEXT`. `index` fills it from the raw code, so
`show <topic> --symbolized` is a local read of readable code. `show` also gains
`--max-bytes` (default 12000).

## MCP

New tool `storm_symbolize`:

```json
{"target": "...", "build": "s4", "max_bytes": 16000}
```

Returns the same JSON as the CLI. `storm_show` gains `symbolized` (boolean) and
`max_bytes`. Tool count becomes 10.

## Tests

Unit:
- `FUN_` -> `ccPlayer::ChangeAction`; call -> `ccPlayer::ResetBunshinState`.
- unresolved `DAT_` untouched; `LAB_`/`PTR_FUN_` untouched.
- `thunk_FUN_...` keeps `thunk_`.
- 32-bit base: `FUN_00401234` -> RVA `0x1234`.
- manual name overrides nucc.
- sanitization of `$`, spaces, `<>`.
- truncation.

Live:
- `symbolize ccPlayer::ChangeAction -b s4 --json` contains
  `ccPlayer::ResetBunshinState`, has `renamed >= 1`, and does not contain
  `void FUN_1407ab468`.
- `index --topic input --build s4 --refresh` stores `symbolized`; `show input
  --symbolized` contains a `::` name and needs no backend.
- MCP `storm_symbolize` returns the same code with a dead backend (cache hit).

## Acceptance

- No invented names: only tokens with an exact RVA symbol are rewritten.
- Every rewrite reports its `from`, `to`, `rva`, `source`, `confidence`.
- `symbolize` needs no backend on a cache hit.
- Indexed `show --symbolized` is local and bounded.
- Unit and live tests pass; `git status` clean.

## Results (2026-10-19)

- `symbolize ccPlayer::ChangeAction -b s4`: 16 unique tokens renamed, 5
  unresolved, 4,553 chars, cache hit.
  Examples: `FUN_1407ab468` -> `ccPlayer::ChangeAction`,
  `FUN_14076cd2c` -> `ccTaskManagerSubThread::Shutdown`,
  `FUN_140794b08` -> `ccPlayer::DisableAttackHitAll`.
- A second validated pass promotes `Class__Method` to `Class::Method` only when
  the exact name exists. `ccPlayer__ResetBunshinState` stays unchanged because
  that name is not in the s4 symbol table; no guess is made.
- `index --topic input --build s4 --refresh` stores `symbolized`; `show input
  --symbolized` works with a dead backend.
- MCP `storm_symbolize` returns the same code with a dead backend (cache hit).
- Unit: 106 tests. Live: 30/30 across Phases 0–3.

## Risks

- Display names are not compilable C++ (`::`, `~`); this is for reading, not
  building.
- A wrong nucc name propagates into the text. The mapping exposes the source and
  confidence so it can be challenged.
- Data symbols are sparse on PC builds, so `DAT_` rarely rewrites.
- String/comment rewriting is possible; acceptable for this use.
