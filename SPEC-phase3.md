# storm-re — Phase 3 roadmap (ongoing)

Status: living backlog. Not a single build.
Depends on: Phase 0–2 (resolver, BSim map, hot index, MCP server)

## Purpose

Phase 3 turns the resolver into **Storm-specific analysis tools**: the questions
that rollback netcode and story porting ask over and over. Each tool ships as a
small, tested increment: CLI command → index entry → MCP tool → docs.

## Rules for every Phase 3 tool

1. **Evidence first.** Every result carries `rva`, `build`, `sha256`, `method`,
   `confidence` (`high|medium|low`), and `evidence` (what produced it).
2. **Never claim `CONFIRMED` from static analysis alone.** Static output is
   `inferred`; runtime probes (local session, replay `trace`/`watch`) are what
   promote a claim.
3. **Read-only.** No renames, retypes, comments or saves in the shared project.
4. **Bounded output.** Default summaries, hard caps, no raw decompiler dumps.
5. **Deterministic where possible.** Heuristics are allowed, but they must be
   labelled and reproducible.
6. **Cache by `(sha, rva, name_version, tool_version)`.** New names invalidate
   derived analysis.

## Candidate tools

| priority | tool | question it answers | primary use |
|---|---|---|---|
| P0 | `symbolize` (done) | replace `FUN_`/`DAT_` in decompiled code with nucc/manual names | every task, immediate token win |
| P0 | `state_surface` (done) | what mutable state must a rollback snapshot capture? | rollback netcode |
| P1 | `write_sites` (done) | who writes this offset/address, and when? | rollback, input, combat |
| P1 | `input_path` (done) | pad poll → `ccPlayerPad` → `ChangeAction`, with gates | rollback, input delay |
| P1 | `frame_tick` (done) | per-frame update entries and timer idioms | rollback determinism |
| P1 | `net_session` (done) | Steam matchmaking/networking vtable and call sites | rollback transport |
| P2 | `scene_dispatch` (done) | story scene/boss root dispatch and transition points | story porting |
| P2 | `patch_diff` (done) | functions changed between a clean exe and a mod | story/mod verification |
| P2 | `export` (done) | compact markdown report for a topic | docs/research handoff |
| P3 | `string_anchors` | strings → functions → call sites | RE discovery |
| P3 | `vtable_map` | RTTI/vtable class → methods | UI, net, story |

## P0 — `symbolize`

**Goal:** given a decompile (or a whole function range), rewrite Ghidra's
`FUN_1407ab468`/`DAT_1416663c8` into `ccPlayer::ChangeAction`/known data names.

**Algorithm**
1. Resolve the function and decompile (cached).
2. Build a name map for the build: `rva → name` from `symbol`.
3. Regex-replace `FUN_([0-9a-fA-F]+)` and `DAT_([0-9a-fA-F]+)` where the
   address is a VA; convert to RVA with the build base.
4. Leave unknown names as-is and append `/* FUN_... */` only on request.
5. Output the rewritten code plus a `renamed` count.

**Why first:** it makes every later analysis readable and shrinks the need for
the agent to cross-reference addresses by hand.

**Tests:** `ChangeAction` contains `ccPlayer::ResetBunshinState` already; add a
fixture with a `FUN_` callee that maps to a nucc name. Assert no false rename
when the address is below the image base.

## P0 — `state_surface`

**Goal:** produce a rollback snapshot manifest for a root object
(`ccPlayer`, `ccBattle`, or an address).

**Algorithm**
1. Start from the root type/address and a depth (default 2).
2. Decompile accessor/update functions that take the root pointer; extract
   `param_1 + 0xNNN` reads/writes with operand sizes when visible.
3. Aggregate offsets: `offset`, `size?`, `read_count`, `write_count`,
   `functions`, `sample_line`.
4. Follow pointer fields one level (`*(param_1 + 0xNNN)`) as child surfaces,
   marked `deref`.
5. Flag offsets written in `ChangeAction`/`UpdatePadState` as input/state
   candidates; flag offsets with no writes as read-only.
6. Output a manifest: `offset`, `kind` (`scalar|pointer|array?`), `r/w`,
   `confidence`, `evidence`.

**Explicitly out of scope:** proving that two runs diverge. That is a runtime
probe; the tool only proposes the surface.

**Tests:** `ccPlayer` surface includes `+0xcc0/+0xcc4` (action), `+0xc8c`
(char id), `+0x218` (pad) with the functions that touch them. Unknown pointer
targets stay `unknown`, never guessed.

## P0 — `write_sites`

**Goal:** for an address or a `(root, offset)` pair, list the instructions and
functions that write it.

**Algorithm**
1. Use `list_xrefs`/decompile xrefs for the address; for offsets, scan
   decompiled functions in the hot index and `state_surface` candidates.
2. Classify `WRITE`, `READ`, `CALL`, `DATA`; keep the containing function and
   the source line.
3. Output bounded, deduplicated, with `confirmed_by` = `xref|decompiled-pattern`.

**Tests:** `ccPlayer+0xcc0` writes come from `ChangeAction`; `ccPlayer+0xc8c`
is written at spawn/init, not every frame.

## P1 — `input_path`

**Goal:** one graph: XInput poll → pad edges → `ccPlayerPad` → `CtrlInputPad` →
`ChangeAction`, including gates (`IsEnableInput`, `+0xd50`, chakra-dash gate).

**Algorithm:** start at the known input functions, walk callers/callees two
levels, annotate known addresses from `RE-REFERENCE.md`, and mark each edge
`verified` only if the decompiled call exists.

**Tests:** the chain contains `0x1407e10e0` → `0x1407e0214` → `0x1407ad3f8`
and `0x1407ad12c`; missing edges are reported, not invented.

## P1 — `frame_tick`

**Goal:** list per-frame entry points and the timer idiom
`-(3000/fps)` / `N/(30/fps)`.

**Algorithm:** scan the hot index for functions called once per frame (from the
callers of the main loop), detect the idiom in decompiled code, and report the
constant sites. Flag per-frame `+=c`/`*=k` constants that break at 60 FPS.

**Tests:** `nuccSys::ResetFrame` and the FPS setter appear; the 30/fps scaling
site is reported with its function.

## P1 — `net_session`

**Goal:** map the Steam matchmaking/networking surface and
`ccNetFreeBattleSync` input/send/receive functions.

**Algorithm:** use the indexed `ccNet*` functions, resolve Steam interfaces from
imports/RTTI, and emit a call graph with direction (`send|recv|tick`). Mark
transport vs game-sync layers.

**Tests:** `ccNetFreeBattleSync::CtrlFighting`, `AddNetDataToInputBuffer`,
`AnalysisFrameDataFromFighter`, `ccNetInputBuffer::Add` appear with their
callers; Steam symbols are marked `import|rtti`.

## P2 — `scene_dispatch`

**Goal:** story-mode scene/boss dispatch: root scene ids, transition functions,
message lookup.

**Algorithm:** resolve `0x5300`/`0x5301` roots, `ccMessageManager` lookup, and
the scene-manager vtable; emit `scene id → function → next`.

**Tests:** boss root `0x5300`, boss IA `0x5301`, message lookup `0xABD020` are
present and marked `inferred` until a runtime probe confirms.

## P2 — `patch_diff`

**Goal:** compare a clean exe and a modded exe (e.g. `NSUNS1` mod vs clean) and
list changed functions.

**Algorithm:** match functions by name/RVA/BSim; compare normalized instruction
or line hashes; output added/removed/changed with confidence. Reuse the Phase 1
map for cross-build matching.

**Tests:** the 4 extra sections and ~80 call patches in the modded `NSUNS1` are
reported; unchanged functions are not.

## P2 — `export`

**Goal:** one command that writes `docs/research/<topic>.md` with addresses,
names, confidence and evidence, ready to commit.

**Tests:** the report contains only indexed facts, no invented prose; every
address is backticked; `inferred` vs `confirmed` is explicit.

## Data model additions

```sql
surface(root_build, root_rva, offset, size, kind, rw, functions, evidence,
        confidence, tool_version, sha256, created_at,
        PRIMARY KEY(root_build, root_rva, offset, tool_version));
write_site(build_alias, target_rva, offset, function_rva, kind, line,
           method, confidence, sha256);
analysis(topic, build_alias, rva, tool, payload, confidence, created_at,
         PRIMARY KEY(topic, build_alias, rva, tool));
```

## Cadence

1. Add the tool to `hot.json` / a new `analysis.json` seed.
2. Implement CLI + index + MCP tool.
3. Unit tests + one live test against a known function.
4. Commit with the measured token/time delta.
5. Update `RE-REFERENCE.md` only for `CONFIRMED` runtime facts.

## Metrics

- Time to answer a real netcode/story question.
- Tokens of Ghidra output per answer.
- False-positive rate on the known `ChangeAction`/`UpdatePadState` set.
- Number of `inferred` claims later confirmed or rejected.

## Near-term order

1. `symbolize` (done).
2. `state_surface` for `ccPlayer` (done).
3. `write_sites` for `+0xcc0`, `+0xc8c`, `+0x218` (done).
4. `input_path`, `frame_tick` and `net_session` (done).
5. `scene_dispatch` and `export` for story work.
