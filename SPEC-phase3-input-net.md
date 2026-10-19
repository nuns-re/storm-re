# storm-re — Phase 3.3–3.5: `input_path`, `frame_tick`, `net_session`

Status: implemented and live-tested 2026-10-19

## Goal

Answer the three rollback-adjacent questions after `state_surface`/`write_sites`:

1. **`input_path`** — how does input reach `ChangeAction`?
2. **`frame_tick`** — what runs per frame, and which constants break at 60 FPS?
3. **`net_session`** — where are the send/recv/tick paths and the Steam surface?

All three are heuristics. They return verified direct edges plus explicit
"indirect / not proven" notes instead of inventing a chain.

## `input_path`

- Seeds: `ccPlayerLeader::UpdatePadState`, `ccPlayerLeader::CtrlInputPad`,
  `ccPlayer::ChangeAction` (resolved per build; mapped from s4 when missing).
- Edges: decompiled callees and CALL xrefs, all `verified=true` with
  `method=decompile|xref`.
- Gates: `0x7AD3F8` (chakra dash) and `0x7AD12C` (cancel frames), marked
  `vfunc+0xE88 (indirect; not a direct call)`; mapped per build.
- Also returns the button-bit table and the known chain from `RE-REFERENCE.md`.
- Reports `no direct call path` when the only link is the vfunc hop.

Live result (s4): 3 seeds, 80 nodes, 76 verified edges, 2 gates, no direct path.
s4-debug maps seeds to `0x884228`/`0x88323C`/`0x84B2F8` and gates to
`0x84D548`/`0x84D27C`, 93 edges.

## `frame_tick`

- Seeds: `0xA0C290` (`nuccSys::ResetFrame`), `ccPlayer::ChangeAction`, plus
  `nuccSys::`/`ccPlayer::` names matching `Update|Ctrl|Frame|Tick|Step`.
- Ids: `-(3000/fps)` state timer, `N/(30/fps)` scaling, `% timer`, and the
  `nuccSys+0x942` (30/60) byte.
- Per-frame `+=`/`*=` constants are flagged only inside a function that already
  shows a frame idiom.

Live result (s4, 20 seeds): 20 analyzed, 9 functions with idioms, 20 idioms;
`ccPlayer::ChangeAction` shows `state-timer-neg` (3000), `mod-timer` (3000) and
`scaled-thirty` (30.0). Notes restate that the state-timer idiom is correct at
60 and per-frame constants are the real risk.

## `net_session`

- Seeds: `ccNetFreeBattleSync::*` plus `ccNetInputBuffer::Add`,
  `ccNetConvertRTT`.
- Direction from the method name: send / recv / tick / init / buffer.
- Layer: `game-sync` (`FreeBattleSync`, `InputBuffer`) vs `transport`
  (`Steam`, `Session`, `Socket`, `P2P`, `Net`).
- Steam imports from Ghidra `list_imports` (query `Steam`), with the SDK
  versions note (`User016/Friends013/MatchMaking009/Networking005/UserStats011`).

Live result (s4, 20 seeds): 20 functions — send 7, recv 3, tick 4, init 2,
buffer 2, other 2; 17 Steam imports; verified edges only where a callee or
caller is a `ccNet`/`Steam`/`Socket` symbol.

## MCP

New tools: `storm_input_path`, `storm_frame_tick`, `storm_net_session`.
Tool count: **15**.

## Tests

Unit: `test_inputpath.py`, `test_frametick.py`, `test_netsession.py`.
Live: `test_live_phase3_inputpath.py`, `test_live_phase3_frametick.py`,
`test_live_phase3_netsession.py`.

Full suite at this point: 152 unit tests, 47 live tests (Phases 0–3.5).

## Limits

- `input_path` cannot follow vtable dispatch; the gate hop is knowledge-base
  inferred, not a verified edge.
- `frame_tick` idiom detection is a regex heuristic; it can miss or over-match.
- `net_session` direction is name-inferred; a net trace is the confirmation.
- All three report `warnings` rather than failing on missing seeds.
