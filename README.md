# storm-re

Storm-aware resolver and decompile cache in front of `pyghidra-mcp`.

Ghidra knows how to decompile. It does not know that `/NSUNS4_release.exe-75912b`
is Storm 4 1.09, that image base is `0x140000000`, that `0x7AB468` is
`ccPlayer::ChangeAction`, or that the same function lives at a different RVA in
1.06. `storm-re` supplies that layer, caches the expensive output, and returns a
bounded summary instead of a raw xref/callee dump.

## Quick start

```sh
# on fedora (symbols + MCP are local)
rsync -a ~/storm-re-from-mac/ ~/storm-re/
cd ~/storm-re
PYTHONPATH=src python3 -m storm_re init --mcp http://127.0.0.1:8771/mcp
PYTHONPATH=src python3 -m storm_re bsim ingest
PYTHONPATH=src python3 -m storm_re index

# every day
bin/storm-re resolve ccPlayer::ChangeAction -b s4
bin/storm-re decomp ccPlayer::ChangeAction -b s4
bin/storm-re xrefs ccPlayer::ChangeAction -b s4 --limit 20
bin/storm-re diff ccPlayer::ChangeAction --from s4 --to s4-debug --map
bin/storm-re map ccPlayer::ChangeAction --from s4
bin/storm-re show input --symbolized
bin/storm-re symbolize ccPlayer::ChangeAction -b s4
bin/storm-re state_surface ccPlayer -b s4 --limit 20
bin/storm-re write_sites ccPlayer --offset 0xCC0 -b s4 --limit 20
bin/storm-re input_path -b s4
bin/storm-re frame_tick -b s4 --limit 20
bin/storm-re net_session -b s4 --limit 20
bin/storm-re scene_dispatch -b s4 --limit 15
bin/storm-re patch_diff --from s4 --to s4-debug --limit 5
bin/storm-re patch_diff --from s1-clean --to s1 --limit 10
bin/storm-re export input --out docs/research/input.md
bin/storm-re find ChangeAction
```

On the Mac, copy the DB once (`scp fedora:~/.local/share/storm-re/storm-re.db ...`)
so `resolve`, `find` and `stat` work offline; `decomp`/`xrefs` still use the
tailnet MCP.

## Commands

| command | purpose |
|---|---|
| `init` | discover programs, SHA-256 and image base; ingest nucc/manual/trilogy symbols |
| `builds` | alias → program, sha, base, symbol/cache counts |
| `resolve <va\|rva\|name>` | one build-verified symbol |
| `decomp <target>` | bounded decompile summary; cached |
| `xrefs <target>` | callers, callees, data refs; deduplicated |
| `diff <target> --from A --to B [--map]` | signature, similarity, symbolic callee delta |
| `bsim ingest` | load precomputed BSim TSVs (no Ghidra) |
| `map <name> [--from A] [--to B]` | cross-build RVA with method/score/confidence |
| `index [--topic T]` | pre-decompile the hot set into SQLite |
| `show <topic\|name> [--symbolized]` | read indexed entries / readable code with no backend call |
| `symbolize <target>` | rewrite `FUN_`/`SUB_`/`DAT_` to Storm names |
| `state_surface <root>` | static rollback field manifest (offsets, r/w, confidence) |
| `write_sites <target> --offset O` | who writes a root+offset (or address xrefs) |
| `input_path` | pad poll → CtrlInputPad → gates → ChangeAction |
| `frame_tick` | timer idioms and per-frame constants |
| `net_session` | Steam/net-session send/recv/tick surface |
| `scene_dispatch` | story scene/message dispatch and boss ids |
| `patch_diff --from A --to B` | batch function diff between builds |
| `export <topic> --out FILE` | markdown report from indexed facts |
| `find <query>` | symbol index, strings, or code search |
| `stat` | cache hit/size/savings |

Global: `--db`, `--mcp`, `--json`, `--quiet`, `--timeout`, `--no-cache`.
Exit codes: `0` ok, `1` usage, `2` not found/ambiguous, `3` backend, `4` diff
target missing, `5` database.

## Extracted CPK assets

Decrypted CPK trees live in `~/storm-cpk-extracted/<game>/<cpk dir>/<cpk name>/<entry>`
(games: `storm1 storm2 storm3hd storm3fb stormrev storm4 stormgen`; PC mirror
`F:\storm-cpk-extracted`). `CPKS.tsv` in that root lists the archives; files
outside them are loose disc files.

```sh
bin/storm-re asset_index                 # (re)index all games, ~2 s
bin/storm-re asset_index --game s4       # one game
bin/storm-re asset_find ""               # per-game/per-CPK overview
bin/storm-re asset_find 1nrtbod1 -g s2   # path substring; globs with * ? [
bin/storm-re asset_info s2 data/spc/1nrtbod1.xfbin   # paths, other games, xfbin chunks
```

Roots: `STORM_RE_ASSETS`, `STORM_RE_ASSETS_WIN`. Re-run `asset_index` after
re-extracting.

## MCP server

```sh
bin/storm-re-mcp --db ~/.local/share/storm-re/storm-re.db
```

Stdio by default, no third-party packages. 22 tools: the resolver/cache/index
surface plus `storm_explain` (one-call function explanation), `storm_batch`
(several read-only calls in one request) and `storm_asset_find`/`storm_asset_info`
(decrypted CPK files). Every tool runs the CLI with `--json`,
so MCP and CLI cannot drift.

MCP features:

- `initialize` returns Storm-specific server instructions and negotiates
  `2024-11-05` / `2025-03-26` / `2025-06-18`.
- Tool annotations (`readOnlyHint`, `idempotentHint`) and `structuredContent`.
- Resources: `storm-re://builds`, `storm-re://stats`, `storm-re://assets`,
  `storm-re://topic/{topic}`, `storm-re://function/{build}/{rva}`.
- Prompts: `rollback_audit`, `story_port`, `clean_vs_mod`, `function_explain`.
- Stdio progress notifications and cancellation; long calls run in a worker.
- Optional HTTP JSON endpoint: `bin/storm-re-mcp --http 127.0.0.1:8788`.
  Bearer token via `--token`/`STORM_RE_MCP_TOKEN`; non-loopback bind requires a
  token. HTTP has no SSE progress stream.
- Tool responses are capped at 48 KB; use resources for full reports/code.

Register it (do not restart a running Ghost Brain service just to load it):

```json
"storm-re": {
  "type": "stdio",
  "command": "/home/hbarorhp/storm-re/bin/storm-re-mcp",
  "args": ["--db", "/home/hbarorhp/.local/share/storm-re/storm-re.db"]
}
```

`resolve`, `show`, `stat`, and symbol `find` work with Ghidra down; `decomp`
and `xrefs` need it only on a cache miss.

## Ghost Brain agents

`STORM-RE.md` is the agent-facing context: tool selection, canonical rollback
and story workflows, traps, and the static-vs-confirmed rule. It is installed at
`~/storm-context/STORM-RE.md` on fedora and referenced from the Ghost Brain
worker `CLAUDE.md`.

## Builds

`s4` (1.09), `s4-debug` (1.06), `s4-107`, `s3`/`s3hd`, `s3fb`, `s2`, `s1`
(modded import), `s1-clean` (clean Steam exe, names inherited by RVA), `s1-debug`,
`connections`, `revolution`, `trilogy` (Switch arm64).

## Symbol precedence

`manual` (rank 3) > `nucc` (rank 2) > `trilogy` (rank 2) > Ghidra (rank 1).
Manual CSVs are build-attributed explicitly in `config.py`. `NSUNS4.manual.csv`
is mapped to `s4-107`, not `s4`, because it disagrees with 1.09 at `0x82320`.

## Cache

Key: `(sha256, rva, kind, params, name_version)`. `name_version` is a hash of the
build's `rva:name` table, so ingesting names invalidates only the affected
entries. Raw JSON is zlib-compressed; `stat` reports raw vs summary chars.

Phase 1 adds `bsim_edge` (674k precomputed edges), `build_map`, and
`index_entry`. `map` prefers a same-name symbol, then a direct BSim edge, then a
Trilogy-mediated edge, then an equal RVA. `index` stores the bounded summary, so
`show` is a local SELECT.

## Tests

```sh
# unit, no network
PYTHONPATH=src:tests python3 -m unittest discover -s tests -p 'test_*.py'

# live (needs DB + MCP)
STORM_RE_LIVE=1 PYTHONPATH=src:tests python3 -m unittest tests.test_live tests.test_live_phase1 tests.test_live_phase2 tests.test_live_phase3 tests.test_live_phase3_surface tests.test_live_phase3_writesites \
    tests.test_live_phase3_inputpath tests.test_live_phase3_frametick \
    tests.test_live_phase3_netsession tests.test_live_phase3_scenedispatch \
    tests.test_live_phase3_patchdiff tests.test_live_phase3_export \
    tests.test_live_phase3_mcp2 -v

# live, human-readable
tests/live_smoke.sh
```

## Design notes

- Read-only. No renames, retypes, comments or saves in the shared Ghidra project.
- Every answer carries `build`, `program`, `sha256`, `rva`, `va`, `confidence`,
  `source`. A wrong-build answer is visible, never silent.
- Address input tries VA and RVA and picks the interpretation that resolves to a
  symbol; `--addr-kind va|rva` forces one.
- `diff` resolves names independently in each build and raw addresses by the same
  RVA.
- stdlib only (Python 3.10+).

See `SPEC-phase0.md`, `SPEC-phase1.md` and `SPEC-phase2.md` for the contracts.
`SPEC-phase3.md` is the living roadmap for the Storm-specific tools
(`symbolize`, `state_surface`, `write_sites`, `input_path`, `frame_tick`,
`net_session`, `scene_dispatch`, `patch_diff`, `export`). All are implemented;
future work is refinement, not a new phase.
