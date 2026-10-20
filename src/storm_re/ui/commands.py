"""storm-re ui_* commands: find, decode and recreate Storm 1/2/3 UI elements."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .. import config
from ..commands import _program, _table, emit, make_client, open_db
from . import compose, index, scene, sprite
from . import text as msgtext
from .xfbin import read as read_xfbin

DEFAULT_OUT = Path("~/storm-ui").expanduser()


def _resolver(db, game: str):
    def resolve(f: str) -> Path:
        return index.resolve_file(db, game, f)
    return resolve


# ---------------------------------------------------------------- index

def cmd_ui_index(args) -> int:
    db = open_db(args, create=True)
    res = index.build(db, args.game)
    emit(args, res, f"indexed {res['chunks']} UI chunks in {res['files']} xfbins "
                    f"({', '.join(res['games'])}) in {res['sec']}s"
                    + (f"\n{len(res['errors'])} errors, first: {res['errors'][0]}" if res["errors"] else ""))
    return 0


# ---------------------------------------------------------------- find

def _camel(tokens: list[str]) -> str:
    return "".join(t.capitalize() for t in tokens)


def code_hits(args, db, build: str, toks: list[str], limit: int) -> dict:
    """Classes whose names contain the query (CamelCase) + xfbin strings in the exe."""
    out: dict = {"classes": [], "strings": [], "xfbin_refs": []}
    pats = {_camel(toks)} | ({_camel(toks[:2])} if len(toks) > 2 else set())
    seen: dict[str, dict] = {}
    for pat in pats:
        for r in db.like_symbols(build, f"%{pat}%", limit=600):
            name = r["name"] or ""
            cls = name.split("::")[0] if "::" in name else name
            c = seen.setdefault(cls, {"class": cls, "methods": 0, "sample": []})
            c["methods"] += 1
            if len(c["sample"]) < 6:
                c["sample"].append({"rva": f"0x{int(r['rva']):X}", "name": name})
    out["classes"] = sorted(seen.values(), key=lambda c: (-c["methods"], c["class"]))[:limit]
    if getattr(args, "no_code", False):
        return out
    try:
        client = make_client(args)
        program = _program(db, build)
        strs: list[dict] = []
        for t in sorted(set(toks + ["".join(toks)]), key=len, reverse=True)[:3]:
            data = client.call_tool("search_strings", {"binary_name": program, "query": t, "limit": 200})
            strs += data.get("strings", [])
        uniq = {s["address"]: s for s in strs}
        vals = [s for s in uniq.values() if all(t in s["value"].lower() for t in toks[:1])]
        out["strings"] = [{"value": s["value"], "address": s["address"]} for s in vals[:limit * 3]]
        xf = [s for s in uniq.values() if s["value"].lower().endswith(".xfbin")]
        for s in xf[:8]:
            xr = client.call_tool("list_xrefs", {"binary_name": program, "name_or_address": f"0x{s['address']}"})
            refs = xr.get("cross_references") or [x for r in xr.get("result", []) for x in r.get("cross_references", [])]
            funcs = sorted({_fname(db, build, x["function_name"]) for x in refs if x.get("function_name")})
            out["xfbin_refs"].append({"path": s["value"], "functions": funcs[:10]})
    except Exception as exc:  # backend down: symbol + asset results still useful
        out["code_error"] = str(exc)
    return out


def _fname(db, build: str, fun: str) -> str:
    """FUN_1402e6a2c -> known symbol name when storm-re has one."""
    m = re.match(r"FUN_([0-9a-fA-F]+)$", fun)
    if not m:
        return fun
    rva = int(m.group(1), 16) - 0x140000000
    row = db.conn.execute("SELECT name FROM symbol WHERE build_alias = ? AND rva = ? "
                          "ORDER BY source_rank DESC, conf_rank DESC LIMIT 1", (build, rva)).fetchone()
    return f"{row[0]} ({fun})" if row and row[0] else fun


def cmd_ui_find(args) -> int:
    db = open_db(args)
    game = config.asset_game(args.game)
    build = _build_for(game)
    toks = index.tokens(args.query)
    files = index.find_chunks(db, game, args.query, limit=args.limit)
    code = code_hits(args, db, build, toks, args.limit) if build else {}
    rows = msgtext.search(msgtext.load(config.assets_root(), game, args.lang), args.query, args.limit)
    texts = [{k: r.get(k) for k in ("crc", "id", "section", "text") if r.get(k)} for r in rows]
    res = {"game": game, "build": build, "query": args.query, "files": files, "code": code, "text": texts}
    if not files and not db.conn.execute("SELECT 1 FROM ui_chunk WHERE game = ? LIMIT 1", (game,)).fetchone():
        res["hint"] = f"no ui_chunk index for {game}; run: storm-re ui_index -g {game}"
    lines = [f"game     {game}  (code build {build})", f"query    {args.query}", "", "asset files (chunk-name hits):"]
    for f in files:
        lines.append(f"  [{f['score']:>6}] {f['rel']}" + (f"  (langs: {','.join(f['langs'])})" if f.get("langs") else ""))
        for typ, names in f["chunks"].items():
            lines.append(f"        {typ.replace('nuccChunk', ''):<10} {', '.join(names)}")
    if code.get("classes"):
        lines += ["", "code classes:"] + [f"  {c['class']}  ({c['methods']} methods; e.g. {c['sample'][0]['rva']})"
                                          for c in code["classes"]]
    if code.get("xfbin_refs"):
        lines += ["", "xfbin strings -> functions:"] + [f"  {x['path']}: {', '.join(x['functions']) or '-'}"
                                                       for x in code["xfbin_refs"]]
    if code.get("strings"):
        lines += ["", "exe strings:"] + [f"  {s['value']!r} @{s['address']}" for s in code["strings"][:args.limit]]
    if texts:
        lines += ["", f"text ({args.lang}):"] + [f"  {t.get('crc') or t.get('id')}: {t['text'][:90]!r}" for t in texts]
    if res.get("hint"):
        lines += ["", res["hint"]]
    if code.get("code_error"):
        lines += ["", f"(code search skipped: {code['code_error']})"]
    emit(args, res, "\n".join(lines))
    return 0


# ---------------------------------------------------------------- text

def cmd_ui_text(args) -> int:
    game = config.asset_game(args.game)
    rows = msgtext.load(config.assets_root(), game, args.lang)
    hits = msgtext.search(rows, args.query, args.limit)
    res = {"game": game, "lang": args.lang, "total_rows": len(rows), "results": hits}
    emit(args, res, "\n".join(f"{h.get('crc') or (h.get('section', '') + '/' + h.get('id', ''))}: {h['text']!r}"
                              + (f"  [title {h['title']!r}]" if h.get("title") else "") for h in hits)
         or "no matches")
    return 0


# ---------------------------------------------------------------- dump

def _decode(ch):
    if ch.type == "nuccChunkSprite":
        s = sprite.parse_sprite(ch)
        return {"center": s.center, "bounds": s.bounds(), "verts": s.verts, "textures": s.textures,
                "parts": [p.__dict__ | {"hidden": p.hidden, "blend": p.blend} for p in s.parts]}
    if ch.type == "nuccChunkSpriteAnm":
        return sprite.parse_sprite_anm(ch)
    if ch.type == "nuccChunkClump":
        return scene.parse_clump(ch).__dict__
    if ch.type == "nuccChunkCoord":
        return scene.parse_coord(ch).__dict__
    if ch.type == "nuccChunkMaterial":
        return scene.parse_material(ch).__dict__
    if ch.type == "nuccChunkCamera":
        return scene.parse_camera(ch)
    if ch.type == "nuccChunkAnm":
        return scene.parse_anm(ch)
    if ch.type == "nuccChunkModel":
        m = scene.parse_model(ch)
        meshes = []
        for g, ms in m.groups:
            for me in ms:
                xs = [p[0] for p in me.positions] or [0]
                ys = [p[1] for p in me.positions] or [0]
                us = [u for u, _ in me.uvs] or [0]
                vs = [v for _, v in me.uvs] or [0]
                meshes.append({"group": g, "verts": len(me.positions), "tris": len(me.triangles),
                               "xy_bounds": [min(xs), min(ys), max(xs), max(ys)],
                               "uv_bounds": [min(us), min(vs), max(us), max(vs)],
                               "blend": [me.src_factor, me.dst_factor], "z_offset": me.z_offset,
                               "props": me.props})
        return {"clump": m.clump, "coord_index": m.coord_index, "materials": m.materials, "meshes": meshes}
    if ch.type == "nuccChunkTexture":
        from . import texture
        im = texture.decode(ch.data)
        return {"size": list(im.size) if im else None}
    return {"bytes": len(ch.data)}


def cmd_ui_dump(args) -> int:
    db = open_db(args)
    path = index.resolve_file(db, args.game, args.file)
    chunks = read_xfbin(path.read_bytes())
    sel = [c for c in chunks if (not args.chunk or re.search(args.chunk, c.name))
           and (not args.type or args.type.lower() in c.type.lower())]
    out = []
    for c in sel[:args.limit]:
        try:
            dec = _decode(c)
        except Exception as exc:
            dec = {"error": str(exc)}
        out.append({"type": c.type, "name": c.name, "path": c.path, "version": c.version, "decoded": dec})
    res = {"file": str(path), "chunks": len(chunks), "shown": len(out), "results": out}
    text = json.dumps(res, indent=1, default=compose._jsonable)
    if not args.json and len(text) > args.max_bytes:
        text = text[:args.max_bytes] + f"\n... truncated ({len(text)} bytes; use --chunk/--type/--json)"
    emit(args, res, text)
    return 0


# ---------------------------------------------------------------- render

def cmd_ui_render(args) -> int:
    db = open_db(args)
    game = config.asset_game(args.game)
    resolve = _resolver(db, game)
    out = Path(args.out).expanduser() if args.out else DEFAULT_OUT / game / _slug(args.spec or args.file or "ui")
    if args.spec:
        spec = json.loads(Path(args.spec).expanduser().read_text()) if not args.spec.lstrip().startswith("{") \
            else json.loads(args.spec)
        spec.setdefault("game", game)
        res = compose.export(spec, resolve, out, frames=args.frames, step=args.step)
        lines = [f"out      {res['out']}", f"screen   {res['out']}/screen.png", f"html     {res['out']}/index.html"]
        if res.get("gif"):
            lines.append(f"gif      {res['out']}/{res['gif']}")
        for L in res["layers"]:
            lines.append(f"  {L['name']:<28} {L['kind']:<8} bbox={L.get('bbox')}"
                         + (f" placed={len(L['placed'])}" if L.get("placed") is not None else "")
                         + (f" unplaced={L['unplaced_dummies'][:8]}" if L.get("unplaced_dummies") else ""))
        emit(args, res, "\n".join(lines))
        return 0
    if not args.file:
        raise ValueError("pass --spec JSON or a file (with --item / --layout / default sheet)")
    A = compose.Assets(resolve)
    out.mkdir(parents=True, exist_ok=True)
    if args.layout or args.item:
        layers = []
        if args.layout:
            layers.append({"file": args.file, "layout": args.layout, "frame": args.frame})
        for it in args.item or []:
            kind = "sprite" if any(c.type == "nuccChunkSprite" and c.name == it for c in A.chunks(args.file)) else "clump"
            layers.append({"file": args.file, kind: it, "at": [640, 360], "frame": args.frame})
        spec = {"game": game, "background": args.background, "layers": layers}
        res = compose.export(spec, resolve, out, frames=args.frames, step=args.step)
        res["spec"] = spec
        emit(args, res, f"out      {res['out']}\nscreen   {res['out']}/screen.png\n"
                        + "\n".join(f"  {L['name']} {L['kind']} bbox={L.get('bbox')}"
                                    + (f" placed={[p['clump'] for p in L['placed']]}" if L.get("placed") else "")
                                    + (f" unplaced={L['unplaced_dummies'][:10]}" if L.get("unplaced_dummies") else "")
                                    for L in res["layers"]))
        return 0
    im, meta = compose.sheet(A, args.file, frame=args.frame)
    p = out / "sheet.png"
    im.save(p)
    chunks = A.chunks(args.file)
    anms = sorted({c.name for c in chunks if c.type in ("nuccChunkAnm", "nuccChunkSpriteAnm")})
    res = {"out": str(out), "sheet": str(p), "source": A.sources.get(args.file), "items": meta, "anms": anms,
           "textures": sorted(A.textures(args.file))}
    emit(args, res, f"sheet    {p}\nsource   {res['source']}\nitems    "
                    + ", ".join(f"{m['kind']}:{m['name']}" for m in meta)
                    + f"\nanms     {', '.join(anms) or '-'}")
    return 0


def _build_for(game: str) -> str | None:
    """Asset game -> code build alias (s1/s2/s3/s4)."""
    for alias in config.ASSET_GAMES.get(game, []) + [game]:
        try:
            return config.canonical_build(alias)
        except (KeyError, ValueError):
            continue
    return None


def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", Path(s).stem)[:60] or "ui"


# ---------------------------------------------------------------- parsers

def add_parsers(sub, common) -> None:
    sp = sub.add_parser("ui_index", parents=[common], help="index chunk names of UI xfbins")
    sp.add_argument("-g", "--game", action="append", help="only these games (repeatable)")
    sp.set_defaults(func=cmd_ui_index)

    sp = sub.add_parser("ui_find", parents=[common], help="find a UI element: assets, code, text")
    sp.add_argument("game", help="s1 | s2 | s3 (asset game or alias)")
    sp.add_argument("query", help='e.g. "pause menu"')
    sp.add_argument("--lang", default="eng")
    sp.add_argument("--limit", type=int, default=12)
    sp.add_argument("--no-code", action="store_true", help="skip the Ghidra string/xref search")
    sp.set_defaults(func=cmd_ui_find)

    sp = sub.add_parser("ui_text", parents=[common], help="search in-game text (messageInfo / message.bin)")
    sp.add_argument("game")
    sp.add_argument("query", help="substring, crc (S2/S3) or id (S1)")
    sp.add_argument("--lang", default="eng")
    sp.add_argument("--limit", type=int, default=30)
    sp.set_defaults(func=cmd_ui_text)

    sp = sub.add_parser("ui_dump", parents=[common], help="decode UI chunks of one xfbin to JSON")
    sp.add_argument("game")
    sp.add_argument("file", help="asset rel/entry path or basename")
    sp.add_argument("--chunk", help="regex on chunk name")
    sp.add_argument("--type", help="chunk type substring, e.g. Sprite, Anm, Clump")
    sp.add_argument("--limit", type=int, default=40)
    sp.add_argument("--max-bytes", type=int, default=20000)
    sp.set_defaults(func=cmd_ui_dump)

    sp = sub.add_parser("ui_render", parents=[common], help="render UI: sheet, items, anm layout or compose spec")
    sp.add_argument("game")
    sp.add_argument("file", nargs="?", help="xfbin (omit with --spec)")
    sp.add_argument("--item", action="append", help="sprite or clump name (repeatable)")
    sp.add_argument("--layout", help="anm name: attach clumps to its dummies")
    sp.add_argument("--spec", help="compose spec JSON file or inline JSON")
    sp.add_argument("--frame", type=float, default=0)
    sp.add_argument("--frames", type=int, default=0, help="also write anim.gif over N frames")
    sp.add_argument("--step", type=float, default=1.0)
    sp.add_argument("--background", default="#1a1a22")
    sp.add_argument("--out", help=f"output dir (default {DEFAULT_OUT}/<game>/<name>)")
    sp.set_defaults(func=cmd_ui_render)
