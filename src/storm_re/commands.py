"""CLI command implementations."""

from __future__ import annotations

import difflib
import json

from . import config, registry
from .db import DB
from .mcp import MCPClient, MCPError
from .resolve import (
    NotFound,
    Resolution,
    get_build_row,
    resolve,
    resolve_pair,
)
from .summarize import summarize
from .text import fmt_addr

CACHE_KIND = "decompile"
CACHE_PARAMS = "v1:xrefs=1,callees=1,strings=1"


class DiffMissing(RuntimeError):
    exit_code = 4


# -- helpers ---------------------------------------------------------------


def emit(args, payload: dict, text: str) -> None:
    if getattr(args, "json", False):
        print(json.dumps({"ok": True, **payload}, indent=2))
    else:
        print(text)


def open_db(args, create: bool = False) -> DB:
    path = config.db_path(getattr(args, "db", None))
    return DB(path, create=create)


def make_client(args) -> MCPClient:
    return MCPClient(
        config.mcp_url(getattr(args, "mcp", None)),
        timeout=float(getattr(args, "timeout", 180)),
    )


def _table(headers: list[str], rows: list[list[str]]) -> str:
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(str(cell)))
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    out = [fmt.format(*headers), fmt.format(*["-" * w for w in widths])]
    out.extend(fmt.format(*[str(c) for c in row]) for row in rows)
    return "\n".join(out)


def _resolution_text(res: Resolution) -> str:
    lines = [
        f"build    {res.build}  {res.program}",
        f"sha      {res.sha256[:12]}",
        f"rva      {fmt_addr(res.rva)}",
        f"va       {fmt_addr(res.va)}",
        f"name     {res.name or '(no symbol)'}",
        f"source   {res.source}" + (f" ({res.confidence})" if res.confidence else ""),
    ]
    if res.conflicts:
        lines.append("conflicts:")
        for c in res.conflicts:
            lines.append(
                f"  {c['rva']}  {c['name']}  [{c['source']} {c['confidence']}]"
            )
    for note in res.notes:
        lines.append(f"note     {note}")
    return "\n".join(lines)


def get_name_version(db: DB, build: str) -> str:
    version = db.name_version(build)
    if not version or version == "0":
        version = db.set_symbol_version(build)
    return version


def _has_code(raw: dict) -> bool:
    return bool((raw.get("code") or "").strip() or (raw.get("signature") or "").strip())


def load_decomp(
    db: DB,
    client: MCPClient | None,
    res: Resolution,
    *,
    refresh: bool = False,
    no_cache: bool = False,
) -> tuple[dict, dict]:
    """Return (raw, cache_info). Cache is keyed by sha+rva+name_version."""
    version = get_name_version(db, res.build)
    if not no_cache and not refresh:
        hit = db.cache_get(res.sha256, res.rva, CACHE_KIND, CACHE_PARAMS, version)
        if hit:
            if _has_code(hit["raw"]):
                return hit["raw"], {
                    "hit": True,
                    "created_at": hit["created_at"],
                    "hit_count": hit["hit_count"],
                    "name_version": version,
                }
            # Poisoned entry from an older version or a bad address: drop it.
            db.cache_delete(res.sha256, res.rva, CACHE_KIND, CACHE_PARAMS, version)

    if client is None:
        raise MCPError("no backend client (use --refresh/--no-cache only with MCP access)")
    raw = client.call_tool(
        "decompile_function",
        {
            "binary_name": res.program,
            "name_or_address": fmt_addr(res.va),
            "include_xrefs": True,
            "include_callees": True,
            "include_strings": True,
            "timeout_sec": 300,
        },
        timeout=max(float(getattr(client, "timeout", 180)), 300),
    )
    if not isinstance(raw, dict):
        raise MCPError(f"unexpected decompile payload: {type(raw).__name__}")
    if raw.get("error"):
        raise MCPError(f"decompile failed: {raw['error']}")
    # A wrong address can come back as a "successful" empty result. Never cache
    # that: it poisons every later read for the same sha/rva/name_version.
    if not (raw.get("code") or "").strip() and not (raw.get("signature") or "").strip():
        raise MCPError(
            f"decompile returned no code for {fmt_addr(res.va)} "
            f"({res.program}, rva {fmt_addr(res.rva)})"
        )

    default_summary = summarize(raw, "summary")
    if not no_cache:
        db.cache_put(
            res.sha256,
            res.rva,
            CACHE_KIND,
            CACHE_PARAMS,
            version,
            raw,
            default_summary,
            default_summary["raw_chars"],
            default_summary["summary_chars"],
        )
    return raw, {
        "hit": False,
        "created_at": None,
        "hit_count": 0,
        "name_version": version,
    }


# -- commands --------------------------------------------------------------


def cmd_init(args) -> int:
    db = open_db(args, create=True)
    db.init_schema()
    client = make_client(args)
    if not getattr(args, "quiet", False):
        print(f"backend  {client.url}")
        print(f"database {db.path}")
    result = registry.init_registry(db, client, quiet=getattr(args, "quiet", False))
    rows = []
    for b in db.list_builds():
        rows.append(
            [
                b["alias"],
                b["program"],
                (b["sha256"] or "")[:12],
                fmt_addr(b["base"] or 0),
                b["symbols"],
                b["cache_entries"],
                "yes" if b["present"] else "absent",
            ]
        )
    text = _table(
        ["alias", "program", "sha", "base", "symbols", "cache", "present"], rows
    )
    emit(args, {"builds": [dict(b) for b in db.list_builds()], "init": result}, text)
    return 0


def cmd_builds(args) -> int:
    db = open_db(args)
    rows = []
    for b in db.list_builds():
        rows.append(
            [
                b["alias"],
                b["program"],
                (b["sha256"] or "")[:12],
                fmt_addr(b["base"] or 0),
                b["symbols"],
                b["cache_entries"],
                "yes" if b["present"] else "absent",
            ]
        )
    text = _table(
        ["alias", "program", "sha", "base", "symbols", "cache", "present"], rows
    )
    emit(args, {"builds": [dict(b) for b in db.list_builds()]}, text)
    return 0


def cmd_resolve(args) -> int:
    db = open_db(args)
    res = resolve(db, args.target, args.build, getattr(args, "addr_kind", None))
    emit(args, res.as_dict(), _resolution_text(res))
    return 0


def cmd_decomp(args) -> int:
    db = open_db(args)
    client = make_client(args)
    res = resolve(db, args.target, args.build, getattr(args, "addr_kind", None))
    raw, info = load_decomp(
        db,
        client,
        res,
        refresh=getattr(args, "refresh", False),
        no_cache=getattr(args, "no_cache", False),
    )
    summary = summarize(
        raw,
        detail=args.detail,
        max_bytes=args.max_bytes,
        head=args.head,
    )
    cache_line = (
        f"cache    {'hit' if info['hit'] else 'miss'}"
        f" (name_version {info['name_version']}, hits {info['hit_count']})"
    )
    text = "\n".join([_resolution_text(res), cache_line, "", summary["text"]])
    payload = {
        **res.as_dict(),
        "detail": args.detail,
        "signature": summary["signature"],
        "cache": info,
        "summary": {k: v for k, v in summary.items() if k != "text"},
        "text": summary["text"],
    }
    emit(args, payload, text)
    return 0


def cmd_xrefs(args) -> int:
    db = open_db(args)
    client = make_client(args)
    res = resolve(db, args.target, args.build, getattr(args, "addr_kind", None))
    raw, _ = load_decomp(db, client, res, no_cache=getattr(args, "no_cache", False))
    limit = max(1, args.limit)

    entries: list[dict] = []
    seen: set[tuple] = set()
    if args.direction in ("to", "both"):
        for x in raw.get("xrefs") or []:
            if not isinstance(x, dict):
                continue
            fn = x.get("function_name")
            xtype = str(x.get("type") or "")
            key = ("call", fn) if fn else ("data", x.get("from_address"), xtype)
            if key in seen:
                continue
            seen.add(key)
            if fn:
                entries.append(
                    {
                        "kind": "caller",
                        "function": fn,
                        "from": x.get("from_address"),
                        "type": xtype,
                    }
                )
            else:
                entries.append(
                    {
                        "kind": "data",
                        "from": x.get("from_address"),
                        "type": xtype,
                    }
                )
    if args.direction in ("from", "both"):
        for c in raw.get("callees") or []:
            key = ("callee", c)
            if key in seen:
                continue
            seen.add(key)
            entries.append({"kind": "callee", "function": c})

    total = len(entries)
    entries = entries[:limit]
    lines = [_resolution_text(res), f"xrefs    {args.direction} ({total} unique, showing {len(entries)})"]
    for e in entries:
        if e["kind"] == "callee":
            lines.append(f"  -> {e['function']}")
        elif e["kind"] == "caller":
            lines.append(f"  <- {e['function']}  [{e['type']} @{e['from']}]")
        else:
            lines.append(f"  <- data {e['type']} @{e['from']}")
    emit(
        args,
        {**res.as_dict(), "direction": args.direction, "total": total, "xrefs": entries},
        "\n".join(lines),
    )
    return 0


def _lines(code: str, cap: int = 2000) -> list[str]:
    lines = code.splitlines()
    return lines[:cap]


def cmd_diff(args) -> int:
    db = open_db(args)
    client = make_client(args)
    try:
        a, b, by_addr = resolve_pair(db, args.target, args.from_build, args.to_build)
    except NotFound as exc:
        raise DiffMissing(str(exc)) from exc
    try:
        raw_a, _ = load_decomp(db, client, a, no_cache=getattr(args, "no_cache", False))
    except (NotFound, MCPError) as exc:
        raise DiffMissing(f"{a.build}: {exc}") from exc
    try:
        raw_b, _ = load_decomp(db, client, b, no_cache=getattr(args, "no_cache", False))
    except (NotFound, MCPError) as exc:
        raise DiffMissing(f"{b.build}: {exc}") from exc

    sig_a = summarize(raw_a, "sig")["signature"]
    sig_b = summarize(raw_b, "sig")["signature"]
    code_a = raw_a.get("code") or ""
    code_b = raw_b.get("code") or ""
    if not code_a.strip() or not code_b.strip():
        raise DiffMissing(
            f"no code to compare: {a.build} {len(code_a)} chars, "
            f"{b.build} {len(code_b)} chars (name may be a false positive; "
            "try the alternative RVA from `resolve`)"
        )
    lines_a, lines_b = _lines(code_a), _lines(code_b)
    similarity = (
        difflib.SequenceMatcher(None, lines_a, lines_b, autojunk=False).ratio()
        if lines_a and lines_b
        else 0.0
    )

    def symbolic(names) -> set[str]:
        return {n for n in names if not n.startswith(("FUN_", "thunk_FUN_", "SUB_", "LAB_"))}

    cal_a = symbolic(raw_a.get("callees") or [])
    cal_b = symbolic(raw_b.get("callees") or [])
    only_a = sorted(cal_a - cal_b)
    only_b = sorted(cal_b - cal_a)

    changed: list[str] = []
    diff = difflib.unified_diff(
        lines_a, lines_b, fromfile=a.build, tofile=b.build, lineterm="", n=0
    )
    for line in diff:
        if line.startswith(("+++", "---", "@@")):
            continue
        if line.startswith(("+", "-")):
            changed.append(line)
        if len(changed) >= 20:
            break

    payload = {
        "target": args.target,
        "by_address": by_addr,
        "from": a.as_dict(),
        "to": b.as_dict(),
        "signature_equal": sig_a == sig_b,
        "signature_from": sig_a,
        "signature_to": sig_b,
        "similarity": round(similarity, 4),
        "code_lines_from": len(lines_a),
        "code_lines_to": len(lines_b),
        "callees_only_from": only_a,
        "callees_only_to": only_b,
        "changed_preview": changed,
    }
    lines = [
        f"target   {args.target}" + ("  (same RVA in both builds)" if by_addr else "  (resolved by name in each build)"),
        f"from     {a.build}  {fmt_addr(a.rva)}  {a.name or '(no symbol)'}  sha {a.sha256[:12]}",
        f"to       {b.build}  {fmt_addr(b.rva)}  {b.name or '(no symbol)'}  sha {b.sha256[:12]}",
        f"signature {'same' if sig_a == sig_b else 'DIFFERENT'}",
        f"similarity {similarity:.3f}  lines {len(lines_a)} -> {len(lines_b)}",
    ]
    if only_a:
        lines.append(f"only in {a.build}: " + ", ".join(only_a[:15]))
    if only_b:
        lines.append(f"only in {b.build}: " + ", ".join(only_b[:15]))
    if changed:
        lines.append("changed lines:")
        lines.extend(f"  {c}" for c in changed[:20])
    emit(args, payload, "\n".join(lines))
    return 0


def cmd_find(args) -> int:
    db = open_db(args)
    build = config.canonical_build(args.build)
    query = args.query.strip()
    if not query:
        raise NotFound("empty query")
    limit = max(1, args.limit)

    if args.mode == "symbol":
        escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        rows = db.like_symbols(build, f"%{escaped}%", limit=500)
        q = query.casefold()
        ranked = []
        for r in rows:
            name = (r["name"] or "").casefold()
            short = (r["short_name"] or "").casefold()
            if name == q:
                rank = 0
            elif short == q:
                rank = 1
            elif name.startswith(q):
                rank = 2
            elif short.startswith(q):
                rank = 3
            else:
                rank = 4
            ranked.append((rank, -int(r["source_rank"] or 0), -int(r["conf_rank"] or 0), r))
        ranked.sort(key=lambda t: t[:3])
        out, seen = [], set()
        for rank, _s, _c, r in ranked:
            key = (r["rva"], r["name"])
            if key in seen:
                continue
            seen.add(key)
            out.append(
                {
                    "rva": fmt_addr(r["rva"]),
                    "name": r["name"],
                    "confidence": r["confidence"],
                    "source": r["source"],
                }
            )
            if len(out) >= limit:
                break
        rows_text = [f"  {x['rva']}  {x['name']}  [{x['source']} {x['confidence']}]" for x in out]
        text = "\n".join([f"build    {build}", f"find     {query} ({len(out)} shown)"] + rows_text)
        emit(args, {"build": build, "query": query, "mode": "symbol", "results": out}, text)
        return 0

    client = make_client(args)
    program = _program(db, build)
    if args.mode == "string":
        data = client.call_tool(
            "search_strings",
            {"binary_name": program, "query": query, "limit": limit},
        )
        results = data.get("strings", [])
        text = "\n".join(
            [f"build    {build}", f"strings  {query} ({len(results)})"]
            + [f"  {s.get('value')!r} @{s.get('address')}" for s in results]
        )
        emit(args, {"build": build, "query": query, "mode": "string", "results": results}, text)
        return 0

    if args.mode == "code":
        data = client.call_tool(
            "search_code",
            {
                "binary_name": program,
                "query": query,
                "search_mode": "semantic" if args.semantic else "literal",
                "include_full_code": False,
                "limit": limit,
            },
        )
        results = data.get("results", [])
        text = "\n".join(
            [f"build    {build}", f"code     {query} ({len(results)})"]
            + [
                f"  {r.get('function_name') or r.get('name') or '?'}  "
                f"{r.get('address', '')}  {str(r.get('preview') or r.get('snippet') or '')[:120]}"
                for r in results
            ]
        )
        emit(args, {"build": build, "query": query, "mode": "code", "results": results}, text)
        return 0

    raise ValueError(f"unknown mode {args.mode!r}")


def _program(db: DB, build: str) -> str:
    _canonical, row = get_build_row(db, build)
    return row["program"]


def cmd_stat(args) -> int:
    db = open_db(args)
    stats = db.stats()
    stats["builds"] = len(db.list_builds())
    text = "\n".join(
        [
            f"database       {stats['db']}",
            f"size           {stats['db_bytes'] / 1e6:.1f} MB",
            f"builds         {stats['builds']}",
            f"symbols        {stats['symbols']}",
            f"cache entries  {stats['cache_entries']}  ({stats['cache_blob_bytes'] / 1e6:.1f} MB raw)",
            f"cache hits     {stats['cache_hits']}",
            f"raw chars      {stats['raw_chars']}",
            f"summary chars  {stats['summary_chars']}",
            f"saved          {stats['saved_pct']}%",
        ]
    )
    emit(args, stats, text)
    return 0
