# storm-re — Phase 1 spec

Status: implemented and live-tested 2026-10-19
Depends on: Phase 0 (`resolve`, symbol index, decompile cache)
Repo: `~/Documents/storm-re`

## Goal

Make the hot path **zero-latency and cross-build aware**:

1. Pre-decompile the functions that rollback netcode and story porting actually
   touch, so `show` answers from SQLite with no Ghidra call.
2. Build a deterministic cross-build map (1.09 ↔ 1.06 ↔ 1.07, and the rest)
   from the **precomputed BSim TSVs** already on fedora, not by re-running BSim.
3. Make `diff` and `resolve` use that map when a name moved or is ambiguous.

Phase 1 adds no new Ghidra analysis and never writes to the BSim DB.

## Why this is cheap

`~/ghidra/match/out/*.bsim.tsv` already contains 1.6M query→target rows.
Validated examples:

| 1.09 | 1.06 | similarity |
|---|---|---|
| `0x7AB468` `ChangeAction` | `0x84B2F8` | 0.6804 |
| `0x7E10E0` `UpdatePadState` | `0x884228` | 1.0000 |
| `0x788B4C` `OnDamageGuardHit` | `0x827E00` | 1.0000 |

The 1.09 TSV has 328k direct 1.09→1.06 edges and 76k 1.09→Trilogy edges. The
other builds mostly map to Trilogy, which mediates pairs with no direct edge.

## Non-goals

- No live BSim client, no Ghidra headless job, no new signatures.
- No semantic/LLM summaries; summaries stay deterministic.
- No Phase 3 semantic tools (`state_surface`, `input_path`, ...).
- No automatic renaming or writes to `~/ghidra/match`.

## Inputs

| input | path | use |
|---|---|---|
| BSim TSVs | `~/ghidra/match/out/*.bsim.tsv`, `out/win/*.bsim.tsv` | cross-build edges |
| nucc symbols | `~/nucc-symbols/...` | names for target RVAs |
| hot set | `hot.json` in the repo | what to pre-decompile |
| Ghidra MCP | `pyghidra-mcp` | only for `index` misses |

TSV columns: `query_rva, query_name, target_exe, target_rva, target_name,
similarity, significance`.

Target executables are normalized to build aliases (`NSUNS4_debug_1.06` →
`s4-debug`, `main-69612a` → `trilogy`, ...). Unknown targets are stored with
`target_build='unknown'` and never used for a map.

## Data model

```sql
bsim_edge(
  build_alias TEXT, rva INTEGER,
  target_exe TEXT, target_build TEXT, target_rva INTEGER, target_name TEXT,
  similarity REAL, significance REAL,
  PRIMARY KEY(build_alias, rva, target_exe, target_rva)
);
build_map(
  name TEXT, from_build TEXT, from_rva INTEGER,
  to_build TEXT, to_rva INTEGER,
  method TEXT, confidence TEXT, score REAL, created_at INTEGER,
  PRIMARY KEY(name, from_build, to_build)
);
index_entry(
  topic TEXT, build_alias TEXT, rva INTEGER, name TEXT,
  sha256 TEXT, name_version TEXT, signature TEXT,
  summary TEXT, text TEXT, raw_chars INTEGER, summary_chars INTEGER,
  status TEXT, created_at INTEGER,
  PRIMARY KEY(topic, build_alias, rva)
);
```

`index_entry.text` is the rendered bounded summary, so `show` is a SELECT.
`status` is `ok`, `missing`, or `error:<message>`.

## BSim ingestion

`storm-re bsim ingest [--root PATH] [--top 3] [--min-sim 0.5]`

- Parse every TSV, map filename → build alias.
- Keep the top `K` targets per `(build, rva)` by similarity then significance.
  `K=3` by default: enough to survive one common-library false positive.
- Normalize `target_rva` to an RVA using the target build's image base
  (Trilogy `0x7100000000`, PC `0x140000000`, 32-bit `0x400000`).
- Idempotent: replace rows for a build, keep others.
- Report rows read, kept, unknown targets, and elapsed time.

## Mapping algorithm

`map(name, from_build, to_build)`:

1. Resolve `name` in `from_build` → `A`.
2. **bsim-direct**: edges from `A` whose `target_build == to_build`; score =
   similarity.
3. **bsim-trilogy**: collect Trilogy target keys from `A`; find `to_build`
   edges with the same keys; score = `min(sim_A, sim_B)`.
4. **name**: resolve `name` in `to_build`; score = confidence
   (high 0.9, medium 0.7, low 0.5).
5. **rva**: a symbol exists at `A.rva` in `to_build`; score = 0.4.
6. Pick the highest score; tie-break `bsim-direct > bsim-trilogy > name > rva`.
   Confidence: `>=0.85 high`, `>=0.65 medium`, else `low`.
7. Attach the target build's nucc name at the winning RVA. Persist in
   `build_map`; `--refresh` recomputes.

`map` with no `--to` maps to every present PC build. Missing builds are listed,
not silently omitted.

## Hot set

`hot.json`:

```json
{
  "default_builds": ["s4", "s4-debug", "s4-107"],
  "topics": {
    "input":  {"targets": ["ccPlayer::ChangeAction", "ccPlayerLeader::UpdatePadState", "0x7E0214"]},
    "frame":  {"targets": ["0xA0C290", "ccPlayer::ChangeAction"]},
    "combat": {"targets": ["ccPlayer::OnDamageGuardHit", "0x7824B8"]},
    "net":    {"targets": ["ccNetSessionXPT::GetVoiceChatMute", "0x5B8088"]},
    "story":  {"targets": ["0xABD020", "0x871310"]},
    "replay": {"targets": ["0x5B8088"]},
    "render": {"targets": ["0x19F400", "0xA40150", "0xA40060"]}
  }
}
```

Each target is a name, RVA or VA. A target that does not resolve is recorded as
`missing` with the reason; it never aborts the index run.

## Commands

### `storm-re index [--topic T] [--build B] [--limit N] [--refresh]`

For every topic/build/target: resolve, decompile (cache-first), summarize, and
upsert `index_entry`. Sequential by default; `--jobs` is deferred. Output:
topic, build, name, rva, status, saved %.

### `storm-re show <topic|name> [--build B] [--limit N]`

SELECT from `index_entry`; no MCP. `show input` prints every entry for the topic.
`show ChangeAction` matches topic or name substring. `--json` returns entries.

### `storm-re map <name> [--from B] [--to B[,B...]] [--refresh]`

Print one row per target build: rva, name, method, score, confidence. Also used
by `diff --map` to choose the counterpart RVA.

### `storm-re diff ... --map`

Use `build_map` to pick the counterpart RVA when the target name is missing or
duplicated in the other build; print which method chose it.

### `storm-re stat`

Adds `bsim_edges`, `build_maps`, `index_entries`, and indexed savings.

## Tests

Unit (no network):
- TSV parsing, target-exe normalization, top-K selection.
- RVA normalization for 64-bit, 32-bit and Trilogy bases.
- map precedence: direct beats trilogy beats name beats RVA; ties resolve.
- confidence thresholds.
- hot.json parse and missing-target handling.
- index idempotency with a fake client (second run makes no MCP call).

Live (fedora):
- `bsim ingest` reads all TSVs in < 60 s and stores ≥ 300k edges.
- `map ccPlayer::ChangeAction --from s4 --to s4-debug` → `0x84B2F8`,
  score ≥ 0.65.
- `map ccPlayerLeader::UpdatePadState --from s4 --to s4-debug` → `0x884228`,
  score 1.0.
- `map ccPlayer::OnDamageGuardHit --from s4 --to s4-debug` → `0x827E00`,
  score 1.0.
- `index --topic input --build s4 --limit 3` → 3 entries, then `show input`
  without a backend call.
- Second `index` makes zero MCP calls and changes no rows.
- `diff ccPlayer::ChangeAction --from s4 --to s4-debug --map` still reports
  133→174 lines and similarity ~0.195.

## Acceptance criteria

- `show` for indexed topics is a local SQLite read (< 50 ms).
- The three validated BSim pairs above map correctly.
- A name missing in the target build maps via BSim before falling back to RVA.
- No index run aborts on one missing target; failures are visible.
- Unit and live tests pass; `git status` clean; no writes outside
  `~/.local/share/storm-re` and `~/storm-re`.
- `stat` reports measured savings, not an estimate.

## Phase 1 results (2026-10-19)

Built on fedora against the existing BSim exports.

- `bsim ingest`: 674,733 edges from 1,895,650 rows in 5.4 s; 9 builds.
  JJASBR and X360 exports skipped (no build alias). DB 216 MB.
- Validated maps:
  - `ccPlayer::ChangeAction` `0x7AB468` -> `0x84B2F8` (score 0.700; direct
    BSim edge 0.6804 confirms the ambiguous 1.06 name).
  - `ccPlayerLeader::UpdatePadState` -> `0x884228`, `bsim-direct`, 1.000.
  - `ccPlayer::OnDamageGuardHit` -> `0x827E00`, `bsim-direct`, 1.000.
  - `0xABD020` -> `0x1A4FE0` `ccMessageManager::GetMessageParam` by name; the
    Trilogy-mediated `luaB_yield` 1.0 candidate was correctly rejected.
- `index`: 42 attempts -> 26 ok, 16 missing, 0 errors. `show input` is a
  local read (0.07 s including interpreter start) and works with a dead MCP URL.
- Second `index` run is all `cached` and succeeds with a dead MCP URL: zero
  backend calls.
- Unit: 64 tests. Live: 19/19 across Phase 0 and Phase 1.
- `diff --map` still reports 133 -> 174 lines and similarity 0.195.

Known limits confirmed: `s4-107` has no nucc symbols and no BSim export, so it
is mostly `missing`; several net names are absent in 1.06 and the 1.06 BSim
export is partial; address targets are build-specific and only map when BSim
has an edge.

## Risks

- BSim TSVs contain many 1.0 matches to common library functions; top-K plus a
  direct-edge preference reduces, but does not eliminate, false positives.
- The 1.06 TSV does not cover every function (e.g. `0x84B2F8` is absent), so
  some pairs only work through the 1.09 direct edges.
- 1.07 has no BSim export; it will usually map by name/RVA at low confidence.
- TSV filenames and target-exe names can drift; normalization is a single table.
- DB grows by ~100–200 MB; `bsim ingest` is replace-per-build, not append.
