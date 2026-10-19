# storm-re — Phase 3.2: `write_sites`

Status: implemented and live-tested 2026-10-19
Depends on: `state_surface` (offset scanning), Ghidra xrefs (address mode)

## Goal

For a field, answer **who writes it and when**, not just where it lives.

Two modes:

- **Offset**: `write_sites ccPlayer --offset 0xCC0` scans the class's functions
  and reports writers/readers with size, count, confidence and a sample line.
- **Address**: `write_sites 0x1416663c8` uses Ghidra `list_xrefs` and groups
  WRITE/READ/CALL/DATA references by function.

## Offset mode

1. Select seeds exactly like `state_surface` (`select_seeds`, priority list,
   `--limit`, optional `--seeds`).
2. Decompile cache-first, parse `param_1` accesses with `parse_surface`.
3. Keep accesses whose byte offset equals `--offset`.
4. Group by `(kind, function_rva)`: count, sizes, unknown flag, samples.
5. Default writes only; `--include-reads` adds readers.
6. Confidence: high if one known size and scale known; medium for multiple
   sizes; low if unknown size or unknown parameter scale.

## Address mode

1. `resolve` the target to a program + VA.
2. Call Ghidra `list_xrefs` on the VA.
3. Classify each reference: `WRITE`, `READ`, `UNCONDITIONAL_CALL`/`CALL`, `DATA`,
   other. Default writes only; `--include-reads` adds read/data;
   `--include-calls` adds calls.
4. Group by `(kind, function_name or from_address)`, count refs, keep two
   sample addresses.
5. `confirmed_by=ghidra-xref`, confidence high.

Data addresses can have thousands of refs (`DAT_1416663c8` has 4,988), so the
result is grouped and bounded by `--limit`.

## CLI

```sh
storm-re write_sites ccPlayer --offset 0xCC0 -b s4 --limit 20
storm-re write_sites ccPlayer --offset 0xC8C --include-reads
storm-re write_sites 0x1416663c8 --include-reads --limit 50
storm-re write_sites ccPlayer --offset 0xCC0 --seeds ccPlayer::ChangeAction
storm-re write_sites ... --json
```

`--root`, `--seeds`, `--param`, `--include-reads`, `--include-calls`, `--limit`.

## MCP

`storm_write_sites` (12 tools total):

```json
{"target": "ccPlayer", "offset": "0xCC0", "build": "s4", "limit": 20}
```

`offset` accepts a number or a hex string. The result carries `mode`, `root`,
`offset`, `sites`, `stats`, `warnings`.

## Tests

Unit:
- Address mode: writes-only default, `--include-reads`, `--include-calls`,
  grouping and counts.
- Offset mode: writer, reader, missing offset warning, size/confidence.
- MCP argv: hex-string offset, flags.

Live:
- `ccPlayer +0xCC0`: writer `ccPlayer::ChangeAction`, 4 bytes, high.
- `ccPlayer +0xC8C --include-reads`: readers include `ChangeAction`.
- `0x1416663c8`: 4,988 xrefs, grouped sites with writers and readers.
- Cached second run with a dead backend: `seeds_failed=0`.
- MCP `storm_write_sites` with `offset:"0xCC0"` and a dead backend.

## Results (2026-10-19)

- `write_sites ccPlayer --offset 0xCC0 --limit 20`: 20 seeds analyzed, 8 matched,
  0 failed; one writer, `ccPlayer::ChangeAction`, size 4, high confidence,
  sample `*(int *)(param_1 + 0x198) = param_2;`.
- `write_sites 0x1416663c8 --include-reads --limit 8`: 4,988 xrefs, 8 sites
  (2 writers, 6 readers); writers are `FUN_140a198b0` and `FUN_140a199f0`.
- All 39 live tests across Phases 0–3.2 pass; 125 unit tests.
- MCP tool count: 12.

## Risks

- Offset mode only sees functions in the selected seed set; raise `--limit` or
  pass `--seeds` for broader coverage.
- Ghidra xref types can be generic `DATA`; direction is unknown in that case.
- Address mode has no size information; use offset mode for field size.
- Static writes include init/teardown; runtime frequency still needs a probe.
