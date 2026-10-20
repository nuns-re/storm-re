# storm-re — MCP P0/P1/P2

Status: implemented and live-tested 2026-10-19

## P0 — protocol polish

- **Server instructions** in `initialize`: the Storm-first tool order, full names,
  static-vs-confirmed rule, Ghidra-down behavior, and `explain`/`batch` hints.
- **Tool annotations**: every tool has `title`, `readOnlyHint` (false only for
  `export`), `idempotentHint`, `openWorldHint: false`, and an `outputSchema`.
- **structuredContent**: every tool result carries the JSON object in both
  `content[].text` and `structuredContent`, with `isError` set correctly.
- **Resources**:
  - `storm-re://builds` (JSON)
  - `storm-re://stats` (JSON)
  - `storm-re://topic/{topic}` (markdown report, full, no 48 KB cap)
  - `storm-re://function/{build}/{rva}` (symbolized function JSON)
  - `resources/templates/list` advertises the templated forms.

## P1 — long calls and composites

- **Progress + cancellation**: stdio `tools/call` runs in a worker thread;
  `_meta.progressToken` receives `notifications/progress`; `notifications/
  cancelled` sets a cancel event and the CLI subprocess is terminated
  (`code -32800`, verified).
- **`storm_explain`**: resolve + decompile + symbolize + xrefs + focused maps in
  one call.
- **`storm_batch`**: up to 10 read-only tools in one call, per-item results,
  `stop_on_error`; excludes `export` and itself.
- **Latency** (fedora, 20 iterations):

  | tool | p50 | p95 |
  |---|---:|---:|
  | `storm_resolve` | 74 ms | 90 ms |
  | `storm_show` | 69 ms | 74 ms |
  | `storm_explain` | 82 ms | 92 ms |

  No persistent worker is needed; process+DB dominates and stays under 100 ms
  for the common tools.

## P2 — reach and workflows

- **Streamable HTTP JSON endpoint**: `--http HOST:PORT` (default remains stdio).
  - POST `/mcp`, GET `/health`, 405 for unsupported methods.
  - `mcp-session-id` on initialize; notifications return 202.
  - Bearer auth via `--token` / `STORM_RE_MCP_TOKEN`.
  - Refuses a non-loopback bind without a token.
  - No SSE progress stream; use stdio when progress is required.
- **Prompts**: `rollback_audit`, `story_port`, `clean_vs_mod`,
  `function_explain`, with `prompts/get` messages.
- **Protocol negotiation**: accepts `2024-11-05`, `2025-03-26`,
  `2025-06-18`; echoes a supported client version, otherwise the latest.

## Tool surface

20 tools: the 18 existing plus `storm_explain` and `storm_batch`.
`storm_export` is the only non-read-only tool (writes a report file).

## Verification

- Unit: 187 tests (HTTP auth/refusal, resources, prompts, batch, structured
  content, annotations, protocol negotiation).
- Live: 63 tests across Phases 0–3 and MCP P0–P2.
- Cancellation: `call_cli` returns `code -32800` after a cancel event.
- Latency benchmark: `tests/bench_mcp.py`.

## Limits

- HTTP is JSON-request/response, not full SSE; stdio is the primary transport.
- Progress covers stdio only.
- `storm_batch` is sequential and excludes write/export tools.
- Resources are read-only snapshots; topic reports reflect the current index.
