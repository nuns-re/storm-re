"""Batch function diff between two builds.

This is the general clean-vs-mod / build-vs-build primitive. It compares common
symbol names, resolves each independently, and reports signature + line
similarity and symbolic callee deltas.
"""

from __future__ import annotations

import difflib

from . import config
from .db import DB
from .decomp import load_decomp
from .mcp import MCPClient, MCPError
from .resolve import ResolveError, resolve
from .summarize import summarize
from .text import fmt_addr


def _lines(code: str, cap: int = 2000) -> list[str]:
    return code.splitlines()[:cap]


def analyze_patch_diff(
    db: DB,
    client: MCPClient | None,
    from_build: str,
    to_build: str,
    *,
    limit: int = 20,
    seeds: str | None = None,
    include_same: bool = False,
) -> dict:
    from_alias = config.canonical_build(from_build)
    to_alias = config.canonical_build(to_build)
    warnings: list[str] = []
    pairs: list[dict] = []

    if seeds:
        names = [s.strip() for s in seeds.split(",") if s.strip()]
    else:
        names = [r["name"] for r in db.common_symbols(from_alias, to_alias, limit * 3)]
        names = names[:limit]

    compared = failed = 0
    for name in names:
        try:
            a = resolve(db, name, from_alias)
            b = resolve(db, name, to_alias)
        except ResolveError as exc:
            failed += 1
            warnings.append(f"{name}: {exc}")
            continue
        try:
            raw_a, _ = load_decomp(db, client, a)
            raw_b, _ = load_decomp(db, client, b)
        except MCPError as exc:
            failed += 1
            warnings.append(f"{name}: {exc}")
            continue
        code_a = raw_a.get("code") or ""
        code_b = raw_b.get("code") or ""
        if not code_a.strip() or not code_b.strip():
            failed += 1
            warnings.append(f"{name}: no code in one build")
            continue

        compared += 1
        sig_a = summarize(raw_a, "sig")["signature"]
        sig_b = summarize(raw_b, "sig")["signature"]
        similarity = difflib.SequenceMatcher(
            None, _lines(code_a), _lines(code_b), autojunk=False
        ).ratio()

        def symbolic(names_list) -> set[str]:
            return {
                n for n in names_list
                if not n.startswith(("FUN_", "thunk_FUN_", "SUB_", "LAB_"))
            }

        cal_a = symbolic(raw_a.get("callees") or [])
        cal_b = symbolic(raw_b.get("callees") or [])
        changed = sig_a != sig_b or similarity < 0.995
        if not changed and not include_same:
            continue
        pairs.append(
            {
                "name": name,
                "from": {"build": from_alias, "rva": fmt_addr(a.rva), "signature": sig_a},
                "to": {"build": to_alias, "rva": fmt_addr(b.rva), "signature": sig_b},
                "similarity": round(similarity, 4),
                "signature_equal": sig_a == sig_b,
                "changed": changed,
                "callees_only_from": sorted(cal_a - cal_b)[:12],
                "callees_only_to": sorted(cal_b - cal_a)[:12],
            }
        )

    stats = {
        "requested": len(names),
        "compared": compared,
        "failed": failed,
        "changed": sum(1 for p in pairs if p["changed"]),
        "same": sum(1 for p in pairs if not p["changed"]),
    }
    return {
        "ok": True,
        "from_build": from_alias,
        "to_build": to_alias,
        "pairs": pairs,
        "stats": stats,
        "warnings": warnings,
        "notes": [
            "Compares functions with a common symbol name; names missing in either build are skipped.",
            "For a clean-vs-modded exe, import the clean exe and add it as a build alias first; the current registry has the modded NSUNS1 import but not the clean Steam exe.",
            "Similarity is line-based decompiled text, so renamed locals lower it.",
        ],
    }
