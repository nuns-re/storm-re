# storm-re — Phase 0 spec

Status: implemented and live-tested 2026-10-19
Owner: coordinator (DeepSeek) / implementation on fedora
Repo: `~/Documents/storm-re` (Mac dev) → `fedora:~/storm-re` (runtime)

## Goal

One deterministic CLI, `storm-re`, that answers the five questions every Storm RE
session asks — **what is this, what does it call, who calls it, did it change
between builds, and where is it** — while keeping Ghidra output out of the
agent's context.

Phase 0 is a **cache + resolver in front of the existing `pyghidra-mcp`**. It is
not a new Ghidra client, not an MCP server, and it never writes to the shared
Ghidra project.

## Non-goals

- No MCP server (that is Phase 2).
- No BSim / cross-build alignment (Phase 1).
- No `state_surface`, `input_path`, `net_session`, `scene_dispatch` (Phase 3).
- No renames, retypes, comments, or saves. Read-only.
- No LLM summarization; summaries are deterministic truncation + graph data.
- No fedora2 routing (Phase 0 accepts `--mcp URL` override).

## Backend

`pyghidra-mcp` 0.2.7 over Streamable HTTP:
`https://fedora.tail6a0a5c.ts.net:8770/mcp` (default), loopback `:8771` on fedora.
Tools used: `list_project_binaries`, `list_project_binary_metadata`,
`decompile_function`, `list_xrefs`, `search_strings`, `search_code`,
`search_symbols_by_name` (only to demonstrate it is empty), `read_bytes`,
`disassemble`.

Every program is addressed by its exact project name
(`/NSUNS4_release.exe-75912b`) discovered at `init`, never hardcoded by an agent.

## Data model (SQLite)

DB default: `~/.local/share/storm-re/storm-re.db` (`STORM_RE_DB` overrides).

```sql
build(alias TEXT PK, program TEXT, arch TEXT, base INTEGER, sha256 TEXT,
      source TEXT, indexed INT, present INT)
program(name TEXT PK, file_path TEXT, sha256 TEXT, host TEXT,
        base INTEGER, code_indexed INT, last_seen INT)
symbol(build_alias TEXT, rva INTEGER, name TEXT, short_name TEXT,
       namespace TEXT, confidence TEXT, conf_rank INT,
       source TEXT, source_rank INT, size INT, evidence TEXT,
       PRIMARY KEY(build_alias, rva, name))
cache(sha256 TEXT, rva INTEGER, kind TEXT, params TEXT, name_version TEXT,
      created_at INT, raw BLOB, summary TEXT, raw_chars INT,
      summary_chars INT, hit_count INT,
      PRIMARY KEY(sha256, rva, kind, params, name_version))
meta(key TEXT PK, value TEXT)
```

Indexes: `symbol(build_alias, name)`, `symbol(build_alias, short_name)`,
`symbol(build_alias, rva)`, `cache(sha256, rva)`.

`name_version` = SHA-1 of the sorted `rva:name` pairs for that build. Applying
new names invalidates cached decompiles, because decompiled text changes.

## Build registry

Aliases are data, not agent knowledge:

| alias | program |
|---|---|
| `s4`, `s4-109` | `/NSUNS4_release.exe-75912b` |
| `s4-debug`, `s4-106` | `/NSUNS4_debug_1.06.exe-bc53b3` |
| `s4-107` | `/NSUNS4_1.07.exe-da7563` |
| `s3`, `s3hd` | `/NSUNS3.exe-a7124b` |
| `s3fb` | `/NS3FB.exe-62ad97` |
| `s2` | `/NSUNS2.exe-abf2b6` |
| `s1` | `/NSUNS1.exe-a9fe00` |
| `s1-debug` | `/NSUNS1_debug.exe-52c7ee` |
| `connections` | `/NSUNSC.exe-4749b3` |
| `revolution` | `/NSUNSR.exe-4e31c2` |
| `trilogy` | `/main-69612a` (arm64, Rosetta stone) |

`base` comes from metadata `Minimum Address`; `sha256` from `Executable SHA256`.
Missing programs appear in `builds` as `absent` and are a warning at `init`, not
a failure.

## Symbol sources and precedence

1. `manual:<file>` — `~/ghidra/storm-research/*.manual.csv`, rank 3.
2. `nucc` — `~/nucc-symbols/games/<game>/<sha>/functions.csv`, rank 2.
3. Ghidra project symbols — rank 1, Phase 1.

Confidence ranks: high 3, medium 2, low 1. A manual row wins over nucc at the
same RVA. Conflicts are retained in the table, never silently dropped; `resolve`
reports the winner and `--json` includes `conflicts`.

Manual file → build attribution is explicit config (the source of a real bug:
`NSUNS4.manual.csv` has `SJRBF_InitWorkArea` at `0x82320`, while 1.09 has
`ccBoss03Skill::SetRotate` there, so it is not 1.09):

| file | build |
|---|---|
| `NSUNS4.manual.csv` | `s4-107` |
| `NSUNS4_1.09.manual.csv` | `s4` |
| `NSUNS4_release_109.manual.csv` | `s4` |
| `s4-1.09.manual.csv` | `s4` |
| `s4-1.09-adventure.manual.csv` | `s4` |

`trilogy-dynsym.tsv` is ingested as build `trilogy` (144,571 rows) for
name → symbol lookup only.

## Commands

Global: `--db PATH`, `--mcp URL`, `--json`, `--quiet`, `--timeout SEC`,
`--no-cache`.

### `storm-re init [--refresh]`

Fetch programs + metadata, ingest symbols, compute `name_version`, write DB.
Idempotent. Prints a table: alias, program, sha prefix, symbols, indexed.

### `storm-re builds`

List alias, program, sha prefix, base, symbol count, cache count, present.

### `storm-re resolve <target> [-b BUILD]`

Target forms:
- VA: `0x1407ab468` → `rva = va - base`
- RVA: `0x7ab468` (or bare hex < `0x10000000`)
- name: exact full, exact `short_name`, suffix `::Name`, then unique substring

Resolution order: manual > nucc > Ghidra; confidence breaks ties.
A full name outranks a short-name match. If several RVAs match and the ranking
is strict, the winner is returned with the alternatives in `notes`; a true tie
is an error, never a guess. `ChangeAction` is genuinely ambiguous (three
classes), so use `ccPlayer::ChangeAction` when that is what you mean.
Output: build, program, sha256, rva, va, name, confidence, source.
Ambiguous → list up to 10 candidates, exit 2. Not found → exit 2 with the
closest 5 symbol names.

Default build: `s4`.

### `storm-re decomp <target> [-b BUILD] [--detail sig|summary|code|full] [--max-bytes N] [--head N] [--refresh]`

Calls `decompile_function` once with `include_xrefs=true`,
`include_callees=true`, `include_strings=true`. Caches the raw JSON (zlib).

`summary` (default) returns:
- `signature`
- `callers`: unique symbolic callers, cap 40, counted
- `callees`: unique symbolic callees, cap 60, plus `FUN_` count
- `strings`: cap 15
- `data_refs`: counts by type
- `code_lines`, `code_chars`, `saved_pct`
- optional `--head N` source lines (default 0)

`sig` returns only signature + counts. `code` adds code capped at
`--max-bytes` (default 8000). `full` returns raw code with no cap.
Cache hit must be < 250 ms and increments `hit_count`.

### `storm-re xrefs <target> [-b BUILD] [--direction to|from|both] [--limit N]`

`to` = callers + data refs (from cached decompile xrefs), `from` = callees,
`both` = both. Deduplicated by function. Grouped by xref type. Default `to`,
limit 100. Never prints a raw xref dump.

### `storm-re diff <target> --from BUILD --to BUILD`

Resolves the target **independently in each build** (a name may have a different
RVA), decompiles both, and reports:
- rva/va and sha per build
- signature equal or not
- normalized line similarity (`difflib.SequenceMatcher`, capped 2,000 lines)
- symbolic callees only in A / only in B (ignore `FUN_`/`thunk_`)
- first 20 changed lines

If the target is a raw address, the same RVA is used in both builds and the
output says so. Missing in either build → exit 4.

### `storm-re find <query> [-b BUILD] [--mode symbol|string|code] [--limit N]`

- `symbol` (default): local index, no MCP. Exact > prefix > substring, ranked.
- `string`: MCP `search_strings`.
- `code`: MCP `search_code`, `--semantic` for `search_mode=semantic`.

Note printed for `code` literal: Ghidra has almost no applied nucc names, so
literal code search is near-useless until Phase 1; prefer `symbol`.

### `storm-re stat`

DB path, size, builds, symbol counts, cache entries, raw vs summary chars,
overall `saved_pct`, cache hits.

## Output contract

Human output by default; `--json` prints one object. Every non-trivial object
carries `build`, `program`, `sha256`, `rva`, `va`, `name`, `confidence`,
`source`, so a stale or wrong-build answer is visible, never silent.

Exit codes: `0` ok, `1` usage, `2` not found/ambiguous, `3` backend error,
`4` diff target missing, `5` DB/cache error.

## MCP client rules

- POST `initialize`, capture `mcp-session-id`, POST `notifications/initialized`.
- Parse both `text/event-stream` (`data:` lines) and plain JSON responses.
- Unwrap `result.content[].text` JSON; also accept `structuredContent`.
- One retry on connection error / HTTP 5xx, 2 s backoff. Never retry tool errors.
- Default timeout 180 s; decompile 300 s for functions > 5k bytes.
- On `result.error` or an `error` field in the tool JSON → exit 3 with the
  backend message, no partial success.

## Files

```
storm-re/
  SPEC-phase0.md
  README.md
  pyproject.toml
  bin/storm-re
  src/storm_re/
    __init__.py  cli.py  config.py  mcp.py  db.py
    registry.py  resolve.py  summarize.py  commands.py  text.py
  tests/
    fixtures/*.csv
    test_text.py  test_resolve.py  test_summarize.py
    test_cache.py  test_diff.py  test_mcp.py
    test_live.py            # opt-in, STORM_RE_LIVE=1
    live_smoke.sh
```

Dependency-free: Python stdlib only (`urllib`, `sqlite3`, `argparse`, `zlib`,
`difflib`). Python 3.11+.

## Tests

Unit (no network, fake MCP, fixture CSVs):
- address parsing: VA, RVA, bare hex, names, garbage
- manual-over-nucc precedence and conflict retention
- exact/suffix/substring resolution and ambiguity
- summary caps and `saved_pct` math
- cache key includes `name_version`; bump invalidates
- diff: same code → 1.0, changed code → < 1.0, missing build → exit 4

Live (on fedora, `STORM_RE_LIVE=1`):
- `init` populates ≥ 11 builds and ~160k symbols
- `resolve ccPlayer::ChangeAction -b s4` → `0x7ab468`, high, nucc; bare `ChangeAction` → exit 2
- `resolve 0x1407ab468` and `0x7ab468` agree
- `resolve ccPlayer::ChangeAction -b s4-debug` resolves deterministically (medium beats low) and reports the alternative
- `decomp ccPlayer::ChangeAction -b s4` summary ≤ 30% of raw chars; cached second call
- `xrefs ccPlayer::ChangeAction -b s4` contains `FUN_1407abaac`
- `diff ccPlayer::ChangeAction --from s4 --to s4-debug` completes, reports similarity
- `find ChangeAction` returns the symbol with no MCP call
- wrong build → exit 2 with a build list

## Deployment

1. Develop + unit test on the Mac.
2. `rsync -a storm-re/ fedora:~/storm-re/`.
3. On fedora: `python3 -m storm_re init` (symbols and MCP are local).
4. `STORM_RE_LIVE=1 python3 -m unittest tests.test_live -v`.
5. Optional: `scp fedora:~/.local/share/storm-re/storm-re.db` back to the Mac so
   `resolve`/`find` work offline; `decomp`/`xrefs` still use the tailnet MCP.

## Acceptance criteria

- `resolve` is correct for VA, RVA, full name, short name, and ambiguous names.
- `resolve ccPlayer::ChangeAction -b s4` → `0x7AB468`, high, nucc; bare
  `ChangeAction` exits 2 with all candidates; 1.06 duplicate-name tie-break is
  deterministic and reports the alternative.
- No command ever silently guesses a build or base.
- `decomp summary` is ≤ 30% of raw chars on hot functions and reports the ratio.
- Second `decomp` is a cache hit under 250 ms.
- `xrefs` returns a bounded, deduplicated, named graph, not raw rows.
- `diff` works for a name that moved between builds.
- All unit tests pass locally; all live tests pass on fedora.
- `git status` clean after commit; no writes to `~/ghidra/projects`, no renames.

## Phase 0 results (2026-10-19)

Built and tested on fedora against `pyghidra-mcp` 0.2.7 / Ghidra 12.1.4.

- `init`: 11/11 builds, 282,511 symbols (168k nucc + 143,931 trilogy + 172 manual),
  DB 100.1 MB, ~9 s.
- Unit: 48 tests pass (10 live tests skipped without the flag), no network.
- Live: 10/10 pass on fedora.
- `resolve ccPlayer::ChangeAction -b s4` -> `0x7AB468`, high, nucc; VA and RVA
  inputs agree. Bare `ChangeAction` exits 2 with 3 candidates (data reality).
- `resolve ccPlayer::ChangeAction -b s4-debug` -> `0x84B2F8`, medium, with
  `0x5E3190` reported as the alternative; 1.06 has duplicate names.
- `decomp` summary: 719 chars vs 12,592 raw across cached entries (94.3% saved);
  tailnet fetch from the Mac 0.57 s, cache hit < 250 ms.
- `xrefs` returns 8 unique entries (7 calls + 1 data) with names, not raw rows.
- `diff ccPlayer::ChangeAction --from s4 --to s4-debug`: 133 -> 174 lines,
  similarity 0.195, signature differs, symbolic callee delta reported.
- `find ChangeAction`: 4 results, no backend call.
- Discovered and fixed during testing: Ghidra metadata addresses are bare hex
  (`140000000`, not decimal); `structuredContent` wraps tool values as
  `{"result": ...}`; empty decompiles must never be cached or served from cache.

Known limits: short names are intentionally ambiguous; `s4-107` has only the 24
manual names; `trilogy` is name-lookup only; `diff` compares decompiled text, so
renamed locals reduce similarity; `find --mode code --semantic` is untested.

## Risks

- Tool JSON shape can change on `pyghidra-mcp` upgrade → keep parsing defensive
  and fail loud (exit 3), never return partial data.
- `search_code` literal is weak until names are applied; documented, not hidden.
- Manual CSV build attribution is explicit and changeable in one table.
- Large xref/callee lists on some functions → always dedupe and cap.
- Tailnet cert/URL changes → `STORM_RE_MCP` / `--mcp` override.
