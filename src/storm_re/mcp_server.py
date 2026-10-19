"""storm-re MCP server (stdio, stdlib only).

Thin adapter: every tool call runs `python3 -m storm_re <command> --json` in a
subprocess. One implementation, no drift, no long-lived DB connection.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from . import __version__

PROTOCOL = "2025-06-18"
MAX_CHARS = 48 * 1024
ROOT = Path(__file__).resolve().parents[2]

TOOLS = [
    {
        "name": "storm_resolve",
        "description": (
            "Resolve a VA, RVA or symbol name in one Storm build. Cheap and local "
            "(SQLite only). Returns build, program, SHA-256, RVA, VA, name, "
            "confidence and source. Use a full name like ccPlayer::ChangeAction; "
            "short names may be ambiguous."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "0xVA, 0xRVA, full name, or FUN_ address"},
                "build": {"type": "string", "description": "Build alias, default s4"},
                "addr_kind": {"type": "string", "enum": ["va", "rva"], "description": "Force address interpretation"},
            },
            "required": ["target"],
            "additionalProperties": False,
        },
    },
    {
        "name": "storm_decomp",
        "description": (
            "Bounded decompile summary, cache-first. Default detail=summary is "
            "cheap; detail=sig is cheapest; detail=full can be large. Returns "
            "signature, callers, symbolic callees, strings, data refs and cache "
            "status. Prefer this over raw Ghidra listings."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string"},
                "build": {"type": "string", "description": "Build alias, default s4"},
                "detail": {"type": "string", "enum": ["sig", "summary", "code", "full"], "description": "Default summary"},
                "max_bytes": {"type": "integer", "description": "Code cap for detail=code, default 8000"},
                "head": {"type": "integer", "description": "Include the first N source lines"},
                "refresh": {"type": "boolean", "description": "Ignore the cache and re-fetch"},
            },
            "required": ["target"],
            "additionalProperties": False,
        },
    },
    {
        "name": "storm_xrefs",
        "description": (
            "Deduplicated callers, callees and data references for one function. "
            "Bounded by limit; returns named entries, not a raw xref dump."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string"},
                "build": {"type": "string", "description": "Build alias, default s4"},
                "direction": {"type": "string", "enum": ["to", "from", "both"], "description": "Default to"},
                "limit": {"type": "integer", "description": "Default 100"},
            },
            "required": ["target"],
            "additionalProperties": False,
        },
    },
    {
        "name": "storm_diff",
        "description": (
            "Compare one function across two builds: signature, line similarity, "
            "and symbolic callee delta. With use_map=true, pick the counterpart "
            "RVA from the cross-build map instead of resolving the name."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string"},
                "from_build": {"type": "string"},
                "to_build": {"type": "string"},
                "use_map": {"type": "boolean", "description": "Use build_map for the counterpart RVA"},
            },
            "required": ["target", "from_build", "to_build"],
            "additionalProperties": False,
        },
    },
    {
        "name": "storm_map",
        "description": (
            "Map a symbol across builds using direct BSim edges, Trilogy-mediated "
            "edges, exact names and RVA fallback. Returns RVA, method, score and "
            "confidence per build."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "from_build": {"type": "string", "description": "Default s4"},
                "to_build": {"type": "string", "description": "One build; omit for all"},
                "refresh": {"type": "boolean", "description": "Recompute instead of cached map"},
            },
            "required": ["name"],
            "additionalProperties": False,
        },
    },
    {
        "name": "storm_find",
        "description": (
            "Search symbols (local, cheap), strings, or code. mode=symbol needs no "
            "backend and is usually what you want; code literal search is weak until "
            "Ghidra names are applied."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "build": {"type": "string", "description": "Default s4"},
                "mode": {"type": "string", "enum": ["symbol", "string", "code"], "description": "Default symbol"},
                "limit": {"type": "integer", "description": "Default 25"},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "storm_symbolize",
        "description": (
            "Rewrite Ghidra FUN_/SUB_/DAT_ placeholders to nucc/manual names in "
            "decompiled code. Cache-first; returns the code, a mapping with source "
            "and confidence, and unresolved counts. Use this before reading a "
            "function by hand."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string"},
                "build": {"type": "string", "description": "Default s4"},
                "addr_kind": {"type": "string", "enum": ["va", "rva"]},
                "max_bytes": {"type": "integer", "description": "Default 16000"},
            },
            "required": ["target"],
            "additionalProperties": False,
        },
    },
    {
        "name": "storm_show",
        "description": (
            "Read pre-decompiled hot-set entries from SQLite. No Ghidra call. "
            "Query is a topic (input, combat, net, story, frame, replay, render) or "
            "a name substring. Set symbolized=true for readable code."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "build": {"type": "string"},
                "limit": {"type": "integer", "description": "Default 100"},
                "symbolized": {"type": "boolean", "description": "Show symbolized code"},
                "max_bytes": {"type": "integer", "description": "Default 12000"},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "storm_state_surface",
        "description": (
            "Static field-access surface for a root object (ccPlayer, ccBattle, "
            "or an address). Returns real byte offsets, sizes, read/write counts, "
            "the functions that touch them, confidence and a sample line. Static "
            "inference only; confirm rollback fields with a runtime probe."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "string", "description": "Class prefix, function name, or address"},
                "build": {"type": "string", "description": "Default s4"},
                "limit": {"type": "integer", "description": "Max seed functions, default 40"},
                "max_offset": {"type": "integer", "description": "Default 0x40000"},
                "param": {"type": "string", "description": "Object parameter, default param_1"},
                "seeds": {"type": "string", "description": "Comma-separated explicit functions"},
                "min_writes": {"type": "integer", "description": "Default 0"},
            },
            "required": ["root"],
            "additionalProperties": False,
        },
    },
    {
        "name": "storm_write_sites",
        "description": (
            "Who writes an address or a root+offset. Address mode uses Ghidra "
            "xrefs; offset mode scans the class's functions and returns writers/"
            "readers with size, count, confidence and sample lines. Use this to "
            "decide when a rollback field changes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "Address, or root class when offset is used"},
                "offset": {
                    "oneOf": [{"type": "integer"}, {"type": "string"}],
                    "description": "Byte offset, e.g. 3264 or 0xCC0",
                },
                "root": {"type": "string", "description": "Root class/function for offset mode"},
                "build": {"type": "string", "description": "Default s4"},
                "include_reads": {"type": "boolean"},
                "include_calls": {"type": "boolean"},
                "limit": {"type": "integer", "description": "Default 100"},
                "param": {"type": "string", "description": "Default param_1"},
                "seeds": {"type": "string", "description": "Comma-separated explicit functions"},
            },
            "required": ["target"],
            "additionalProperties": False,
        },
    },
    {
        "name": "storm_input_path",
        "description": (
            "Map the pad input chain: XInput poll -> ccPlayerPad -> "
            "CtrlInputPad -> vfunc gates -> ChangeAction. Returns resolved seeds, "
            "verified direct call edges, gate addresses, button bits, and the "
            "known indirect chain. The vfunc hop is reported, not invented."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "build": {"type": "string", "description": "Default s4"},
                "depth": {"type": "integer", "description": "Path search depth, default 1"},
                "limit": {"type": "integer", "description": "Max nodes, default 80"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "storm_frame_tick",
        "description": (
            "Scan per-frame functions for the 30/fps state-timer idiom, the "
            "nuccSys+0x942 scaling byte, and per-frame +=/*= constants that are "
            "the real 60 FPS risk. Heuristic; confirm with a runtime frame trace."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "build": {"type": "string", "description": "Default s4"},
                "limit": {"type": "integer", "description": "Max seed functions, default 30"},
                "seeds": {"type": "string", "description": "Comma-separated explicit functions"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "storm_net_session",
        "description": (
            "Map the Steam/net-session surface: ccNetFreeBattleSync send/recv/"
            "tick functions, their verified call edges, transport vs game-sync "
            "layers, and the Steam imports. Direction is name-inferred; confirm "
            "the real path with a net trace."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "build": {"type": "string", "description": "Default s4"},
                "limit": {"type": "integer", "description": "Max seed functions, default 25"},
                "seeds": {"type": "string", "description": "Comma-separated explicit functions"},
                "include_imports": {"type": "boolean", "description": "Default true"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "storm_scene_dispatch",
        "description": (
            "Story scene dispatch: scene-manager functions, message lookup, "
            "stage-name strings, and the known boss root/IA ids (0x5300/0x5301). "
            "Direct edges are verified; vtable dispatch is inferred."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "build": {"type": "string", "description": "Default s4"},
                "limit": {"type": "integer", "description": "Max seeds, default 20"},
                "seeds": {"type": "string", "description": "Comma-separated explicit functions"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "storm_patch_diff",
        "description": (
            "Batch function diff between two builds: common symbol names, "
            "independent RVAs, signature equality, line similarity and symbolic "
            "callee deltas. For clean-vs-modded exe, import the clean exe and add "
            "it as a build alias first."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "from_build": {"type": "string"},
                "to_build": {"type": "string"},
                "limit": {"type": "integer", "description": "Max functions, default 20"},
                "seeds": {"type": "string", "description": "Comma-separated explicit functions"},
                "include_same": {"type": "boolean"},
                "no_byte_diff": {"type": "boolean", "description": "Use decompiled text instead of PE bytes"},
            },
            "required": ["from_build", "to_build"],
            "additionalProperties": False,
        },
    },
    {
        "name": "storm_export",
        "description": (
            "Write a compact markdown report for an indexed topic (input, combat, "
            "net, story, frame, replay, render, or a name substring). Uses SQLite "
            "index facts and cached cross-build maps; no Ghidra call."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "build": {"type": "string"},
                "out": {"type": "string", "description": "Output path, or - for stdout"},
                "limit": {"type": "integer", "description": "Max entries, default 50"},
                "include_code": {"type": "boolean"},
            },
            "required": ["topic"],
            "additionalProperties": False,
        },
    },
    {
        "name": "storm_builds",
        "description": "List build aliases, Ghidra programs, SHA-256, image base, symbol and cache counts.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "storm_stat",
        "description": "Database, cache, BSim edge, build-map and hot-index statistics with measured savings.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
]

_TOOL_NAMES = {t["name"] for t in TOOLS}


class ToolError(ValueError):
    pass


def _req(args: dict, key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ToolError(f"missing required string argument {key!r}")
    return value


def build_argv(name: str, args: dict, db: str | None, backend: str | None) -> list[str]:
    if name not in _TOOL_NAMES:
        raise KeyError(name)

    if name == "storm_resolve":
        argv = ["resolve", _req(args, "target"), "-b", args.get("build", "s4")]
        if args.get("addr_kind"):
            argv += ["--addr-kind", str(args["addr_kind"])]
    elif name == "storm_decomp":
        argv = [
            "decomp", _req(args, "target"),
            "-b", args.get("build", "s4"),
            "--detail", args.get("detail", "summary"),
            "--max-bytes", str(int(args.get("max_bytes", 8000))),
            "--head", str(int(args.get("head", 0))),
        ]
        if args.get("refresh"):
            argv.append("--refresh")
    elif name == "storm_xrefs":
        argv = [
            "xrefs", _req(args, "target"),
            "-b", args.get("build", "s4"),
            "--direction", args.get("direction", "to"),
            "--limit", str(int(args.get("limit", 100))),
        ]
    elif name == "storm_diff":
        argv = [
            "diff", _req(args, "target"),
            "--from", _req(args, "from_build"),
            "--to", _req(args, "to_build"),
        ]
        if args.get("use_map"):
            argv.append("--map")
    elif name == "storm_map":
        argv = ["map", _req(args, "name"), "--from", args.get("from_build", "s4")]
        if args.get("to_build"):
            argv += ["--to", str(args["to_build"])]
        if args.get("refresh"):
            argv.append("--refresh")
    elif name == "storm_find":
        argv = [
            "find", _req(args, "query"),
            "-b", args.get("build", "s4"),
            "--mode", args.get("mode", "symbol"),
            "--limit", str(int(args.get("limit", 25))),
        ]
    elif name == "storm_symbolize":
        argv = [
            "symbolize", _req(args, "target"),
            "-b", args.get("build", "s4"),
            "--max-bytes", str(int(args.get("max_bytes", 16000))),
        ]
        if args.get("addr_kind"):
            argv += ["--addr-kind", str(args["addr_kind"])]
    elif name == "storm_show":
        argv = ["show", _req(args, "query"), "--limit", str(int(args.get("limit", 100)))]
        if args.get("build"):
            argv += ["--build", str(args["build"])]
        if args.get("symbolized"):
            argv.append("--symbolized")
        if args.get("max_bytes") is not None:
            argv += ["--max-bytes", str(int(args["max_bytes"]))]
    elif name == "storm_state_surface":
        argv = [
            "state_surface", _req(args, "root"),
            "-b", args.get("build", "s4"),
            "--limit", str(int(args.get("limit", 40))),
            "--max-offset", str(int(args.get("max_offset", 0x40000))),
            "--param", args.get("param", "param_1"),
            "--min-writes", str(int(args.get("min_writes", 0))),
        ]
        if args.get("seeds"):
            argv += ["--seeds", str(args["seeds"])]
    elif name == "storm_write_sites":
        argv = ["write_sites", _req(args, "target"), "-b", args.get("build", "s4")]
        if args.get("offset") is not None:
            off = args["offset"]
            off = int(off, 0) if isinstance(off, str) else int(off)
            argv += ["--offset", str(off)]
        if args.get("root"):
            argv += ["--root", str(args["root"])]
        if args.get("seeds"):
            argv += ["--seeds", str(args["seeds"])]
        argv += ["--param", args.get("param", "param_1"), "--limit", str(int(args.get("limit", 100)))]
        if args.get("include_reads"):
            argv.append("--include-reads")
        if args.get("include_calls"):
            argv.append("--include-calls")
    elif name == "storm_input_path":
        argv = [
            "input_path",
            "-b", args.get("build", "s4"),
            "--depth", str(int(args.get("depth", 1))),
            "--limit", str(int(args.get("limit", 80))),
        ]
    elif name == "storm_frame_tick":
        argv = ["frame_tick", "-b", args.get("build", "s4"), "--limit", str(int(args.get("limit", 30)))]
        if args.get("seeds"):
            argv += ["--seeds", str(args["seeds"])]
    elif name == "storm_net_session":
        argv = ["net_session", "-b", args.get("build", "s4"), "--limit", str(int(args.get("limit", 25)))]
        if args.get("seeds"):
            argv += ["--seeds", str(args["seeds"])]
        if args.get("include_imports") is False:
            argv.append("--no-imports")
    elif name == "storm_scene_dispatch":
        argv = ["scene_dispatch", "-b", args.get("build", "s4"), "--limit", str(int(args.get("limit", 20)))]
        if args.get("seeds"):
            argv += ["--seeds", str(args["seeds"])]
    elif name == "storm_patch_diff":
        argv = [
            "patch_diff",
            "--from", _req(args, "from_build"),
            "--to", _req(args, "to_build"),
            "--limit", str(int(args.get("limit", 20))),
        ]
        if args.get("seeds"):
            argv += ["--seeds", str(args["seeds"])]
        if args.get("include_same"):
            argv.append("--include-same")
        if args.get("no_byte_diff"):
            argv.append("--no-byte-diff")
    elif name == "storm_export":
        argv = ["export", _req(args, "topic"), "--limit", str(int(args.get("limit", 50)))]
        if args.get("build"):
            argv += ["--build", str(args["build"])]
        if args.get("out"):
            argv += ["--out", str(args["out"])]
        if args.get("include_code"):
            argv.append("--code")
    elif name == "storm_builds":
        argv = ["builds"]
    else:  # storm_stat
        argv = ["stat"]

    if db:
        argv += ["--db", db]
    if backend:
        argv += ["--mcp", backend]
    return argv


def call_cli(argv: list[str], timeout: float = 600.0) -> dict:
    env = dict(os.environ)
    src = str(ROOT / "src")
    env["PYTHONPATH"] = src + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "storm_re", *argv, "--json"],
            capture_output=True,
            text=True,
            env=env,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"storm-re timed out after {timeout:.0f}s", "code": 3}

    out = (proc.stdout or "").strip()
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        detail = (proc.stderr or out or "no output").strip()
        return {"ok": False, "error": detail[:2000], "code": 3}

    if proc.returncode != 0 and data.get("ok") is not False:
        data = {
            "ok": False,
            "error": (proc.stderr or out or "storm-re failed").strip()[:2000],
            "code": proc.returncode,
        }
    return data


def cap_response(data: dict) -> dict:
    text = json.dumps(data, separators=(",", ":"))
    if len(text) <= MAX_CHARS:
        return data
    data = dict(data)
    if isinstance(data.get("text"), str):
        data["text"] = data["text"][: MAX_CHARS // 2] + "\n... [truncated]"
        data["truncated"] = True
        if len(json.dumps(data, separators=(",", ":"))) <= MAX_CHARS:
            return data
    return {
        "ok": bool(data.get("ok")),
        "truncated": True,
        "error": "response exceeded 48 KB; use detail=sig, a smaller limit, or max_bytes",
        "code": 3,
    }


def _result(req_id, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _error(req_id, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def handle_request(req: dict, db: str | None = None, backend: str | None = None) -> dict | None:
    """Return a response dict, or None for notifications."""
    method = req.get("method")
    req_id = req.get("id")
    is_notification = "id" not in req

    if method == "initialize":
        result = {
            "protocolVersion": PROTOCOL,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "storm-re", "version": __version__},
        }
        return None if is_notification else _result(req_id, result)

    if method in ("notifications/initialized", "notifications/cancelled"):
        return None

    if method == "ping":
        return None if is_notification else _result(req_id, {})

    if method == "tools/list":
        return None if is_notification else _result(req_id, {"tools": TOOLS})

    if method == "resources/list":
        return None if is_notification else _result(req_id, {"resources": []})

    if method == "prompts/list":
        return None if is_notification else _result(req_id, {"prompts": []})

    if method == "tools/call":
        params = req.get("params") or {}
        name = params.get("name")
        args = params.get("arguments") or {}
        if name not in _TOOL_NAMES:
            return None if is_notification else _error(req_id, -32601, f"unknown tool {name!r}")
        try:
            argv = build_argv(name, args, db, backend)
        except ToolError as exc:
            return None if is_notification else _error(req_id, -32602, str(exc))
        data = cap_response(call_cli(argv))
        result = {
            "content": [{"type": "text", "text": json.dumps(data, separators=(",", ":"))}],
            "isError": not bool(data.get("ok")),
        }
        return None if is_notification else _result(req_id, result)

    return None if is_notification else _error(req_id, -32601, f"unknown method {method!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="storm-re-mcp", description="storm-re MCP server (stdio)")
    parser.add_argument("--db", help="SQLite database path")
    parser.add_argument("--backend", "--mcp", dest="backend", help="pyghidra-mcp URL passed to the CLI")
    parser.add_argument("--timeout", type=float, default=600.0)
    args = parser.parse_args(argv)

    print(f"storm-re-mcp {__version__} ready (db={args.db or 'default'})", file=sys.stderr, flush=True)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            print(json.dumps(_error(None, -32700, "parse error")), flush=True)
            continue
        try:
            response = handle_request(req, args.db, args.backend)
        except Exception as exc:  # never kill the server on one bad call
            print(f"storm-re-mcp: {exc!r}", file=sys.stderr, flush=True)
            response = _error(req.get("id"), -32603, f"internal error: {exc}")
        if response is not None:
            print(json.dumps(response, separators=(",", ":")), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
