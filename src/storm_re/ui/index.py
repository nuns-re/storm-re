"""Chunk-name index over UI xfbins + the ui_find search that uses it."""

from __future__ import annotations

import re
import time
from pathlib import Path

from .. import assets, config
from ..assets import parse_xfbin

SCHEMA = """
CREATE TABLE IF NOT EXISTS ui_chunk (
    game  TEXT NOT NULL,
    rel   TEXT NOT NULL,
    type  TEXT NOT NULL,
    name  TEXT NOT NULL,
    path  TEXT
);
CREATE INDEX IF NOT EXISTS idx_ui_chunk_name ON ui_chunk(game, name);
CREATE INDEX IF NOT EXISTS idx_ui_chunk_rel ON ui_chunk(game, rel);
"""

# UI trees per game era: S1 data/interface, S2+ data/ui
UI_DIRS = ("data/interface/", "data/ui/")
UI_TYPES = {"nuccChunkSprite", "nuccChunkSpriteAnm", "nuccChunkClump", "nuccChunkModel",
            "nuccChunkAnm", "nuccChunkTexture", "nuccChunkCamera", "nuccChunkBinary"}
# skip per-character name/face plates: thousands of near-identical files
SKIP = re.compile(r"/(name|face)/")


def init_schema(db) -> None:
    db.conn.executescript(SCHEMA)


def build(db, games: list[str] | None = None) -> dict:
    assets.init_schema(db)
    init_schema(db)
    root = config.assets_root()
    t0 = time.time()
    games = [config.asset_game(g) for g in games] if games else [
        r[0] for r in db.conn.execute("SELECT DISTINCT game FROM asset")]
    total = files = 0
    errors = []
    with db.conn:
        for game in games:
            db.conn.execute("DELETE FROM ui_chunk WHERE game = ?", (game,))
            rows = db.conn.execute(
                "SELECT rel FROM asset WHERE game = ? AND ext = '.xfbin' AND magic = 'NUCC'", (game,)
            ).fetchall()
            for (rel,) in rows:
                if not any(d in rel for d in UI_DIRS) or SKIP.search(rel):
                    continue
                if "/WIN32/" in rel:
                    continue
                try:
                    x = parse_xfbin((root / game / rel).read_bytes())
                except Exception as exc:
                    errors.append(f"{game}/{rel}: {exc}")
                    continue
                batch = [(game, rel, c["type"], c["name"], c["path"]) for c in x["chunks"]
                         if c["type"] in UI_TYPES]
                db.conn.executemany("INSERT INTO ui_chunk VALUES (?,?,?,?,?)", batch)
                total += len(batch)
                files += 1
    return {"games": games, "files": files, "chunks": total, "errors": errors[:20],
            "sec": round(time.time() - t0, 1)}


def tokens(query: str) -> list[str]:
    q = re.sub(r"([a-z])([A-Z])", r"\1 \2", query)
    return [t for t in re.split(r"[^a-z0-9]+", q.lower()) if t]


LANG_DIR = re.compile(r"/(eng|fre|ger|ita|spa|por|rus|chi|jpn|kor|pol|esp)/")


def find_chunks(db, game: str, query: str, limit: int = 40) -> list[dict]:
    """Files ranked by idf-weighted query-token hits in chunk names.

    Rare tokens ("pause") outweigh common ones ("menu"); a file must hit the
    rarest token to rank; per-language copies collapse to one (eng preferred).
    """
    import math

    init_schema(db)
    game = config.asset_game(game)
    toks = tokens(query)
    if not toks:
        return []
    total = db.conn.execute("SELECT COUNT(*) FROM ui_chunk WHERE game = ?", (game,)).fetchone()[0] or 1
    idf = {}
    for t in toks:
        n = db.conn.execute("SELECT COUNT(*) FROM ui_chunk WHERE game = ? AND instr(lower(name), ?) > 0",
                            (game, t)).fetchone()[0]
        idf[t] = math.log((total + 1) / (n + 1)) if n else 0.0
    present = [t for t in toks if idf[t] > 0]
    if not present:
        return []
    rare = max(present, key=lambda t: idf[t])
    joined = "".join(toks)
    rows = db.conn.execute(
        "SELECT rel, type, name FROM ui_chunk WHERE game = ? AND instr(lower(name), ?) > 0",
        (game, rare)).fetchall()
    rels = sorted({r[0] for r in rows})
    files: dict[str, dict] = {}
    for rel in rels:
        key = LANG_DIR.sub("/<lang>/", rel)
        f = files.get(key)
        if f is None or ("/eng/" in rel and "/eng/" not in f["rel"]):
            files[key] = {"rel": rel, "key": key}
    out = []
    for key, f in files.items():
        chunks: dict[str, set] = {}
        score = 0.0
        for typ, name in db.conn.execute("SELECT type, name FROM ui_chunk WHERE game = ? AND rel = ?",
                                         (game, f["rel"])):
            n = name.lower()
            hit = [t for t in present if t in n]
            if not hit:
                continue
            w = sum(idf[t] for t in hit) + (2.0 if joined in n.replace("_", "") else 0.0)
            if typ not in ("nuccChunkTexture", "nuccChunkBinary"):
                w *= 1.5
            score += w
            if rare in n:
                chunks.setdefault(typ, set()).add(name)
        langs = sorted({m.group(1) for r in rels if LANG_DIR.sub("/<lang>/", r) == key
                        for m in [LANG_DIR.search(r)] if m})
        out.append({"rel": f["rel"], "score": round(score, 1), "langs": langs,
                    "chunks": {k: sorted(v)[:14] for k, v in sorted(chunks.items())}})
    out.sort(key=lambda f: (-f["score"], f["rel"]))
    return out[:limit]


def file_chunks(db, game: str, rel: str) -> list[dict]:
    init_schema(db)
    rows = db.conn.execute("SELECT type, name, path FROM ui_chunk WHERE game = ? AND rel = ?",
                           (config.asset_game(game), rel)).fetchall()
    return [dict(zip(("type", "name", "path"), r)) for r in rows]


def resolve_file(db, game: str, path: str) -> Path:
    """Asset rel/entry/basename -> local path (prefers eng + WIN64)."""
    game = config.asset_game(game)
    path = path.replace("\\", "/").strip("/")
    p = Path(path)
    if p.is_absolute() and p.is_file():
        return p
    rows = db.conn.execute(
        "SELECT rel FROM asset WHERE game = ? AND (rel = ? OR entry = ? OR rel LIKE ?)",
        (game, path, path, f"%/{path}")).fetchall()
    rels = [r[0] for r in rows]
    if not rels:
        raise ValueError(f"no asset {path!r} in {game} (try storm_asset_find / storm_ui_find)")

    def pref(rel: str) -> tuple:
        return ("/eng/" not in rel and any(f"/{l}/" in rel for l in ("fre", "ger", "ita", "spa", "por", "rus", "chi")),
                "/WIN32/" in rel, len(rel))
    rels.sort(key=pref)
    return config.assets_root() / game / rels[0]
