"""storm-re command line entry point."""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__, commands
from .db import DBError
from .mcp import MCPError
from .resolve import ResolveError

EXIT = {"usage": 1, "resolve": 2, "backend": 3, "diff": 4, "db": 5}


def _common() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("--db", help="SQLite database path (default ~/.local/share/storm-re/storm-re.db)")
    p.add_argument("--mcp", help="pyghidra-mcp URL (default STORM_RE_MCP or tailnet fedora)")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.add_argument("--quiet", action="store_true", help="less progress output")
    p.add_argument("--timeout", type=float, default=180.0, help="backend timeout seconds")
    p.add_argument("--no-cache", action="store_true", help="bypass the decompile cache")
    return p


def build_parser() -> argparse.ArgumentParser:
    common = _common()
    p = argparse.ArgumentParser(
        prog="storm-re",
        description="Storm-aware resolver and decompile cache in front of pyghidra-mcp.",
        parents=[common],
    )
    p.add_argument("--version", action="version", version=f"storm-re {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("init", parents=[common], help="discover builds and ingest symbols")
    sp.add_argument("--refresh", action="store_true", help="(accepted for symmetry; init always refreshes)")
    sp.set_defaults(func=commands.cmd_init)

    sp = sub.add_parser("builds", parents=[common], help="list builds, programs and shas")
    sp.set_defaults(func=commands.cmd_builds)

    sp = sub.add_parser("resolve", parents=[common], help="resolve VA, RVA or name in a build")
    sp.add_argument("target")
    sp.add_argument("-b", "--build", default="s4")
    sp.add_argument("--addr-kind", choices=["va", "rva"], default=None)
    sp.set_defaults(func=commands.cmd_resolve)

    sp = sub.add_parser("decomp", parents=[common], help="bounded decompile summary")
    sp.add_argument("target")
    sp.add_argument("-b", "--build", default="s4")
    sp.add_argument("--addr-kind", choices=["va", "rva"], default=None)
    sp.add_argument("--detail", choices=["sig", "summary", "code", "full"], default="summary")
    sp.add_argument("--max-bytes", type=int, default=8000)
    sp.add_argument("--head", type=int, default=0, help="include the first N source lines")
    sp.add_argument("--refresh", action="store_true", help="ignore the cache and re-fetch")
    sp.set_defaults(func=commands.cmd_decomp)

    sp = sub.add_parser("xrefs", parents=[common], help="callers, callees and data refs")
    sp.add_argument("target")
    sp.add_argument("-b", "--build", default="s4")
    sp.add_argument("--addr-kind", choices=["va", "rva"], default=None)
    sp.add_argument("--direction", choices=["to", "from", "both"], default="to")
    sp.add_argument("--limit", type=int, default=100)
    sp.set_defaults(func=commands.cmd_xrefs)

    sp = sub.add_parser("diff", parents=[common], help="compare one target across two builds")
    sp.add_argument("target")
    sp.add_argument("--from", dest="from_build", required=True)
    sp.add_argument("--to", dest="to_build", required=True)
    sp.set_defaults(func=commands.cmd_diff)

    sp = sub.add_parser("find", parents=[common], help="search symbols, strings or code")
    sp.add_argument("query")
    sp.add_argument("-b", "--build", default="s4")
    sp.add_argument("--mode", choices=["symbol", "string", "code"], default="symbol")
    sp.add_argument("--semantic", action="store_true", help="semantic code search")
    sp.add_argument("--limit", type=int, default=25)
    sp.set_defaults(func=commands.cmd_find)

    sp = sub.add_parser("stat", parents=[common], help="database and cache statistics")
    sp.set_defaults(func=commands.cmd_stat)

    return p


def _fail(args, code: int, message: str, extra: dict | None = None) -> int:
    if getattr(args, "json", False):
        payload = {"ok": False, "error": message, "code": code}
        if extra:
            payload.update(extra)
        print(json.dumps(payload, indent=2))
    else:
        print(f"storm-re: {message}", file=sys.stderr)
    return code


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except ResolveError as exc:
        extra = {}
        if hasattr(exc, "candidates"):
            extra["candidates"] = exc.candidates
        return _fail(args, getattr(exc, "exit_code", EXIT["resolve"]), str(exc), extra)
    except commands.DiffMissing as exc:
        return _fail(args, EXIT["diff"], str(exc))
    except MCPError as exc:
        return _fail(args, EXIT["backend"], str(exc))
    except DBError as exc:
        return _fail(args, EXIT["db"], str(exc))
    except KeyError as exc:
        return _fail(args, EXIT["usage"], f"unknown build {exc}")
    except ValueError as exc:
        return _fail(args, EXIT["usage"], str(exc))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
