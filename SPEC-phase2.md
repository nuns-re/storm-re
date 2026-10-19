# storm-re — Phase 2 spec

Status: implemented and live-tested 2026-10-19
Depends on: Phase 0 + Phase 1
Repo: `~/Documents/storm-re`

## Goal

Expose the resolver/cache/index as a **small MCP server** so Claude Code, OpenCode
and Ghost Brain can call `resolve`, `decomp`, `xrefs`, `diff`, `map`, `find`,
`show`, `builds` and `stat` without shelling out by hand.

Phase 2 adds no analysis. The server is a thin, read-only adapter over the
existing CLI and SQLite database.

## Design decision: subprocess the CLI

The MCP server invokes `python3 -m storm_re <command> --json` per tool call.

- One implementation of every behaviour; no drift between CLI and MCP.
- Process start is ~70 ms; decompile cache hits dominate anyway.
- No long-lived DB connection, no write concurrency, no import cycles.
- A crashed tool call cannot corrupt the server.

The server is stdlib-only and speaks newline-delimited JSON-RPC over stdio.

## Tool surface

| tool | args | returns |
|---|---|---|
| `storm_resolve` | `target`, `build?`, `addr_kind?` | build/program/sha/rva/va/name/confidence/source |
| `storm_decomp` | `target`, `build?`, `detail?`, `max_bytes?`, `head?`, `refresh?` | bounded summary + cache info |
| `storm_xrefs` | `target`, `build?`, `direction?`, `limit?` | deduplicated callers/callees/data refs |
| `storm_diff` | `target`, `from_build`, `to_build`, `use_map?` | signature, similarity, callee delta |
| `storm_map` | `name`, `from_build?`, `to_build?` | per-build RVA, method, score, confidence |
| `storm_find` | `query`, `build?`, `mode?`, `limit?` | symbols, strings or code results |
| `storm_show` | `query`, `build?`, `limit?` | indexed hot entries, no backend |
| `storm_builds` | — | aliases, programs, sha, base, counts |
| `storm_stat` | — | cache/BSim/map/index counts and savings |

Defaults: `build=s4`, `detail=summary`, `max_bytes=8000`, `head=0`,
`direction=to`, `limit=100`, `mode=symbol`.

## Response contract

Every successful `tools/call` returns:

```json
{"content": [{"type": "text", "text": "<JSON from the CLI>"}], "isError": false}
```

The inner JSON always carries `ok: true` and the build/sha/rva fields where
relevant. A failure returns `isError: true` with:

```json
{"ok": false, "error": "...", "code": 2}
```

Exit-code mapping: `1` usage, `2` not found/ambiguous, `3` backend, `4` diff
target missing, `5` database.

## Token and size policy

- `decomp` defaults to `summary`; `detail=sig` is the cheapest useful call.
- `max_bytes` is passed through (default 8000).
- The server truncates any response text over **48 KB** and appends
  `"truncated": true`, so a `detail=code|full` call cannot flood a context.
- `storm_show` returns the stored summary, not raw decompiler output.
- Every tool description states the expected size and the cheaper alternative.

## Errors

- Unknown tool → JSON-RPC error `-32601`.
- Malformed params → JSON-RPC error `-32602` with the missing field.
- CLI failure → `isError: true` with the CLI's JSON error, never a partial
  success.
- Backend down on `resolve`/`find symbol`/`show`/`stat` → still succeeds (local
  DB only).
- Backend down on `decomp`/`xrefs` cache miss → `isError: true`, code 3.

## Files

```
src/storm_re/mcp_server.py   # stdio JSON-RPC, tool schemas, CLI adapter
bin/storm-re-mcp             # launcher with PYTHONPATH
tests/test_mcp_server.py     # dispatch/argv unit tests
tests/test_live_phase2.py    # stdio roundtrip against the real DB
```

## Registration (do not auto-edit live config)

Add one entry to `~/ghost-brain/mcp.json` (Ghost Brain) and the equivalent
OpenCode/Claude config:

```json
"storm-re": {
  "type": "stdio",
  "command": "/home/hbarorhp/storm-re/bin/storm-re-mcp",
  "args": ["--db", "/home/hbarorhp/.local/share/storm-re/storm-re.db"]
}
```

The wrapper sets `PYTHONPATH`; `STORM_RE_MCP` defaults to the tailnet Ghidra
endpoint and can be overridden per client. Do not restart a running Ghost Brain
service just to load it; the next job picks it up after a deliberate restart.

## Tests

Unit (no network, no DB):
- `initialize` handshake and protocol version.
- `tools/list` returns 9 tools with valid input schemas.
- argv construction for every tool, including optional args.
- unknown tool → `-32601`; missing required arg → `-32602`.
- CLI failure → `isError: true`.
- 48 KB truncation.
- `ping` and `notifications/initialized`.

Live (fedora, `STORM_RE_LIVE=1`):
- spawn `storm-re-mcp`, initialize, list tools.
- `storm_resolve ccPlayer::ChangeAction -b s4` → `0x7AB468`.
- `storm_map ccPlayerLeader::UpdatePadState` → `0x884228`, 1.0.
- `storm_show input` succeeds with a dead backend URL.
- `storm_decomp ccPlayer::ChangeAction` cache hit succeeds.
- unknown build → `isError: true`, code 2.
- `storm_stat` → `bsim_edges > 0`, `index_entries > 0`.

## Acceptance criteria

- MCP initialize + tools/list + tools/call work over stdio with no third-party
  packages.
- 9 tools; every schema has descriptions and required fields.
- `storm_show` and `storm_resolve` work with the Ghidra backend down.
- No write tools, no rename/save, no shell exposure.
- Response text is capped at 48 KB.
- Unit and live tests pass; `git status` clean.
- The live `~/ghost-brain/mcp.json` is not modified without explicit approval.

## Phase 2 results (2026-10-19)

- `initialize`, `tools/list` (9 tools), `tools/call` over stdio; stdlib only.
- Unit: 94 tests (26 live skipped). Live Phase 2: 7/7. Combined live suite:
  26/26 across Phases 0–2.
- Verified on fedora and from the Mac:
  - `storm_resolve ccPlayer::ChangeAction` -> `0x7AB468` with a dead backend.
  - `storm_show input` -> indexed entries with a dead backend.
  - `storm_decomp ... detail=sig` -> cache hit with a dead backend.
  - `storm_map ccPlayerLeader::UpdatePadState` -> `0x884228`, 1.0.
  - unknown build -> `isError: true`, code 2.
  - `storm_stat` -> 674,733 BSim edges, 42 index entries.
- `cap_response` truncates at 48 KB; unit-tested.
- The live `~/ghost-brain/mcp.json` was intentionally not modified.

## Risks

- CLI startup per call adds ~70 ms; acceptable for interactive use, and Phase 3
  can add a persistent service if profiling proves otherwise.
- Text-in-JSON responses are less ergonomic than `structuredContent`; clients
  that prefer structured output can parse the inner JSON. A future version can
  add `structuredContent` without changing the tools.
- MCP stdio uses newline-delimited JSON; a client that sends Content-Length
  framing would not be compatible. Claude Code, OpenCode and Ghost Brain use
  the standard line-delimited transport.
- Adding the server to a live config is a separate, deliberate step.
