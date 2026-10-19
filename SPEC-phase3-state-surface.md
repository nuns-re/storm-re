# storm-re — Phase 3.1: `state_surface`

Status: implemented and live-tested 2026-10-19
Depends on: Phase 0 (symbols, decompile cache), Phase 3.0 (`symbolize`)

## Goal

Produce a **rollback snapshot manifest** for a root object: every offset that
seeded functions read or write, with size, direction, evidence and confidence.

Example: `state_surface ccPlayer -b s4` should surface `+0xCC0/+0xCC4`
(current/previous action), `+0xC8C` (char id), `+0x218` (pad) and the rest of
the mutable surface, with the functions that touch them.

This is **static inference**, not proof. It proposes the snapshot; a replay
probe or in-game test is what promotes a field to `CONFIRMED`.

## Scope

- Roots: a class prefix (`ccPlayer`, `ccBattle`), a function name
  (`ccPlayer::ChangeAction`), or an address.
- Seeds: functions from the class namespace, prioritised by name/size, bounded
  by `--limit` (default 40); `--seeds` overrides with explicit functions.
- Parses the first parameter (`--param`, default `param_1`) as the object.
- No pointer chasing in v1. Child surfaces are a later increment.

## Pointer scaling (critical)

Ghidra's text mixes three forms; they must normalise to real byte offsets:

| form | example | scale |
|---|---|---|
| index | `param_1[0x198]` | element size from the parameter type |
| pointer arithmetic | `param_1 + 0x198` | element size from the parameter type |
| byte cast | `(longlong)param_1 + 0xcc4` | 1 |
| byte pointer cast | `(char *)param_1 + 0xcc4` | 1 |

Parameter element sizes: `longlong*`/`undefined8*`/`double*` = 8, `int*`/
`undefined4*`/`float*` = 4, `short*`/`undefined2*` = 2, `char*`/`byte*`/
`undefined1*`/`void*` = 1. An unknown struct pointer (`ccPlayer *`) has an
unknown scale: only the byte-cast forms are accepted, and those fields are
marked low confidence.

Access size comes from the nearest `*(type *)` cast (`int` 4, `undefined4` 4,
`byte` 1, `longlong` 8, pointer 8, ...). Without a cast, use the element size;
if neither is known, `size=null` and `confidence=low`.

## Read/write classification

After the offset expression:

- `=`, `+=`, `-=`, `*=`, `/=`, `|=`, `&=`, `^=`, `<<=`, `>>=`, `++`, `--` →
  write.
- `==`, `!=`, `<=`, `>=`, `) -`, `);`, `,` → read.
- Parentheses/brackets between the expression and the operator are skipped.

## Seed selection

`db.symbols_prefix(build, "ccPlayer::")` deduplicated by RVA, then sorted by:

1. exact hot names (`ChangeAction`, `UpdatePadState`, `CtrlInputPad`) +100
2. `Update` 20, `Ctrl` 18, `Change` 16, `Init` 14, `Reset` 12, `Set` 10,
   `On` 8, `Action` 6, `State` 4
3. symbol size descending
4. name

Take `--limit`. A single decompile failure is recorded and does not abort.

## CLI

`storm-re state_surface <root> [-b BUILD] [--limit N] [--max-offset 0x40000]
[--param param_1] [--seeds a,b,c] [--min-writes N] [--json]`

Output: summary + table sorted by writes desc, then offset:

```
offset   size  r/w   funcs  conf    sample
0xCC0    4     rw    7      high    ccPlayer::ChangeAction: *(int *)((longlong)param_1 + 0xcc4) = ...
```

`--json` returns `root`, `build`, `seeds`, `fields`, `stats`,
`warnings` (unknown scale, failed seeds).

## MCP

`storm_state_surface` with the same args. Tool count becomes 11.

## Tests

Unit (synthetic code, no backend):
- `param_1[0x198]` with `longlong*` -> `0xCC0`, size 8.
- `*(int *)(param_1 + 0x198)` -> `0xCC0`, size 4.
- `(longlong)param_1 + 0xcc4` -> `0xCC4`, size 4.
- `param_1 + 0x199` -> `0xCC8`.
- `*(byte *)((longlong)param_1 + 0x942)` -> `0x942`, size 1.
- `int* param_1` + `param_1[0x1a]` -> `0x68`.
- `ccPlayer *param_1` bare arithmetic is skipped; byte cast is accepted.
- `==` read vs `=`/`+=` write.
- Aggregation: two functions touching `0xCC0` -> high confidence.
- Prefix query dedupes RVAs and respects the limit.

Live:
- `state_surface ccPlayer -b s4 --limit 20 --json`:
  - `seeds_analyzed >= 10`.
  - fields include `0xCC0`, `0xCC4`, `0xC8C`.
  - `0xCC0` is touched by `ccPlayer::ChangeAction`; `writes > 0`.
- `--seeds ccPlayer::ChangeAction` produces `0xCC0`/`0xCC4` only from that
  function.
- Second run with a dead backend succeeds (all seeds cached).
- MCP `storm_state_surface` with `limit=5` and a dead backend returns fields.

## Acceptance

- Offsets are real byte offsets, never raw index units.
- Unknown-scale arithmetic is skipped, not guessed.
- Every field lists at least one function and a sample line.
- One failed seed does not abort the run; failures are visible.
- No writes, no Ghidra project changes; `git status` clean.
- Unit and live tests pass.

## Results (2026-10-19)

- `state_surface ccPlayer -b s4 --limit 20`: 20 seeds analyzed, 0 failed,
  222 fields (80 writable, 142 read-only), 553 reads / 140 writes in 2.0 s.
- Known fields confirmed:
  - `0xCC0`: size 4, `rw`, high; 21 reads, 1 write; touched by
    `ccPlayer::ChangeAction`, `ccPlayer::Ctrl`, `ccPlayer::CtrlAct_*`.
  - `0xCC4`: size 4, `rw`, medium; previous action.
  - `0xC8C`: size 4, read-only, medium; char id (42 reads).
  - `0x218`: size unknown, read-only, low; passed as `param_1 + 0x43` to a
    helper (pointer/struct argument, not a scalar).
- Mixed 8-byte slot reads and 4-byte writes now report the write size (4) and
  keep `read_sizes`/`write_sizes` in JSON; `0xCC0` is high instead of low.
- Second run with a dead backend succeeds: all 20 seeds cached.
- MCP `storm_state_surface` (11 tools total) returns fields with a dead backend.
- Unit: 118 tests. Live: 34/34 across Phases 0–3.

## Risks

- Ghidra's decompiler can inline/alias accesses; some fields are missed.
- A function may take the object in `param_2`; `--param` is the escape hatch.
- Offsets from void/struct pointer arithmetic are only accepted in byte-cast
  form; coverage is lower there, not wrong.
- Static writes include initialization and teardown; a rollback snapshot should
  include them, but frequency must be measured at runtime.
