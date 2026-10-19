"""SQLite store for builds, symbols and the decompile cache."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import zlib
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS build (
    alias       TEXT PRIMARY KEY,
    program     TEXT,
    arch        TEXT,
    base        INTEGER,
    sha256      TEXT,
    source      TEXT,
    indexed     INTEGER DEFAULT 0,
    present     INTEGER DEFAULT 0,
    description TEXT
);
CREATE TABLE IF NOT EXISTS program (
    name          TEXT PRIMARY KEY,
    file_path     TEXT,
    sha256        TEXT,
    host          TEXT,
    base          INTEGER,
    size          INTEGER,
    code_indexed  INTEGER,
    last_seen     INTEGER
);
CREATE TABLE IF NOT EXISTS symbol (
    build_alias  TEXT NOT NULL,
    rva          INTEGER NOT NULL,
    name         TEXT NOT NULL,
    short_name   TEXT,
    namespace    TEXT,
    confidence   TEXT,
    conf_rank    INTEGER DEFAULT 0,
    source       TEXT,
    source_rank  INTEGER DEFAULT 0,
    size         INTEGER,
    evidence     TEXT,
    PRIMARY KEY (build_alias, rva, name)
);
CREATE INDEX IF NOT EXISTS idx_symbol_name ON symbol(build_alias, name);
CREATE INDEX IF NOT EXISTS idx_symbol_short ON symbol(build_alias, short_name);
CREATE INDEX IF NOT EXISTS idx_symbol_rva ON symbol(build_alias, rva);
CREATE TABLE IF NOT EXISTS cache (
    sha256        TEXT NOT NULL,
    rva           INTEGER NOT NULL,
    kind          TEXT NOT NULL,
    params        TEXT NOT NULL,
    name_version  TEXT NOT NULL,
    created_at    INTEGER NOT NULL,
    raw           BLOB,
    summary       TEXT,
    raw_chars     INTEGER DEFAULT 0,
    summary_chars INTEGER DEFAULT 0,
    hit_count     INTEGER DEFAULT 0,
    PRIMARY KEY (sha256, rva, kind, params, name_version)
);
CREATE INDEX IF NOT EXISTS idx_cache_rva ON cache(sha256, rva);
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


class DBError(RuntimeError):
    pass


class DB:
    def __init__(self, path: Path | str, create: bool = True):
        self.path = Path(path).expanduser()
        if create:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        elif not self.path.exists():
            raise DBError(f"database not found: {self.path} (run `storm-re init`)")
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")

    def close(self) -> None:
        self.conn.close()

    def init_schema(self) -> None:
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def __enter__(self) -> "DB":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # -- meta --------------------------------------------------------------

    def set_meta(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO meta(key, value) VALUES(?, ?)", (key, value)
        )
        self.conn.commit()

    def get_meta(self, key: str, default: str | None = None) -> str | None:
        row = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    # -- builds ------------------------------------------------------------

    def upsert_build(
        self,
        alias: str,
        program: str,
        sha256: str = "",
        base: int = 0,
        arch: str = "",
        source: str = "pyghidra",
        indexed: int = 0,
        present: int = 1,
        description: str = "",
    ) -> None:
        self.conn.execute(
            """INSERT OR REPLACE INTO build
               (alias, program, arch, base, sha256, source, indexed, present, description)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (alias, program, arch, base, sha256, source, indexed, present, description),
        )
        self.conn.commit()

    def upsert_program(
        self,
        name: str,
        file_path: str = "",
        sha256: str = "",
        host: str = "fedora",
        base: int = 0,
        size: int = 0,
        code_indexed: int = 0,
    ) -> None:
        self.conn.execute(
            """INSERT OR REPLACE INTO program
               (name, file_path, sha256, host, base, size, code_indexed, last_seen)
               VALUES (?,?,?,?,?,?,?,?)""",
            (name, file_path, sha256, host, base, size, code_indexed, int(time.time())),
        )
        self.conn.commit()

    def get_build(self, alias: str) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM build WHERE alias=?", (alias,)).fetchone()

    def list_builds(self) -> list[sqlite3.Row]:
        return list(
            self.conn.execute(
                """SELECT b.*,
                          (SELECT COUNT(*) FROM symbol s WHERE s.build_alias=b.alias) AS symbols,
                          (SELECT COUNT(*) FROM cache c WHERE c.sha256=b.sha256) AS cache_entries
                   FROM build b ORDER BY b.alias"""
            )
        )

    # -- symbols -----------------------------------------------------------

    def clear_symbols(self, build_alias: str) -> None:
        self.conn.execute("DELETE FROM symbol WHERE build_alias=?", (build_alias,))
        self.conn.commit()

    def add_symbols(self, rows: list[tuple], build_alias: str) -> None:
        """rows: (rva, name, short, namespace, confidence, conf_rank,
                  source, source_rank, size, evidence)"""
        payload = [(build_alias, *r) for r in rows]
        self.conn.executemany(
            """INSERT OR REPLACE INTO symbol
               (build_alias, rva, name, short_name, namespace, confidence,
                conf_rank, source, source_rank, size, evidence)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            payload,
        )
        self.conn.commit()

    def symbol_count(self, build_alias: str) -> int:
        row = self.conn.execute(
            "SELECT COUNT(DISTINCT rva) AS n FROM symbol WHERE build_alias=?",
            (build_alias,),
        ).fetchone()
        return int(row["n"] if row else 0)

    def symbol_version(self, build_alias: str) -> str:
        h = hashlib.sha1()
        for row in self.conn.execute(
            "SELECT rva, name FROM symbol WHERE build_alias=? ORDER BY rva, name",
            (build_alias,),
        ):
            h.update(f"{row['rva']}:{row['name']}\n".encode("utf-8"))
        return h.hexdigest()[:16]

    def set_symbol_version(self, build_alias: str) -> str:
        version = self.symbol_version(build_alias)
        self.set_meta(f"name_version:{build_alias}", version)
        return version

    def name_version(self, build_alias: str) -> str:
        return self.get_meta(f"name_version:{build_alias}", "0") or "0"

    def symbols_at(self, build_alias: str, rva: int) -> list[sqlite3.Row]:
        return list(
            self.conn.execute(
                """SELECT * FROM symbol WHERE build_alias=? AND rva=?
                   ORDER BY source_rank DESC, conf_rank DESC, name""",
                (build_alias, rva),
            )
        )

    def exact_symbols(self, build_alias: str, query: str) -> list[sqlite3.Row]:
        return list(
            self.conn.execute(
                """SELECT * FROM symbol
                   WHERE build_alias=?
                     AND (name = ? COLLATE NOCASE OR short_name = ? COLLATE NOCASE)
                   ORDER BY source_rank DESC, conf_rank DESC, name LIMIT 100""",
                (build_alias, query, query),
            )
        )

    def like_symbols(self, build_alias: str, pattern: str, limit: int = 200) -> list[sqlite3.Row]:
        return list(
            self.conn.execute(
                """SELECT * FROM symbol
                   WHERE build_alias=?
                     AND (name LIKE ? ESCAPE '\\' COLLATE NOCASE
                          OR short_name LIKE ? ESCAPE '\\' COLLATE NOCASE)
                   ORDER BY source_rank DESC, conf_rank DESC, name LIMIT ?""",
                (build_alias, pattern, pattern, limit),
            )
        )

    # -- cache -------------------------------------------------------------

    def cache_get(
        self, sha256: str, rva: int, kind: str, params: str, name_version: str
    ) -> dict | None:
        row = self.conn.execute(
            """SELECT * FROM cache
               WHERE sha256=? AND rva=? AND kind=? AND params=? AND name_version=?""",
            (sha256, rva, kind, params, name_version),
        ).fetchone()
        if not row:
            return None
        self.conn.execute(
            """UPDATE cache SET hit_count=hit_count+1
               WHERE sha256=? AND rva=? AND kind=? AND params=? AND name_version=?""",
            (sha256, rva, kind, params, name_version),
        )
        self.conn.commit()
        try:
            raw = json.loads(zlib.decompress(row["raw"]).decode("utf-8"))
        except Exception as exc:  # corrupt cache entry
            raise DBError(f"corrupt cache entry for rva 0x{rva:X}: {exc}") from exc
        return {
            "raw": raw,
            "summary": json.loads(row["summary"]) if row["summary"] else None,
            "raw_chars": row["raw_chars"],
            "summary_chars": row["summary_chars"],
            "hit_count": row["hit_count"] + 1,
            "created_at": row["created_at"],
        }

    def cache_put(
        self,
        sha256: str,
        rva: int,
        kind: str,
        params: str,
        name_version: str,
        raw: dict,
        summary: dict,
        raw_chars: int,
        summary_chars: int,
    ) -> None:
        blob = zlib.compress(json.dumps(raw, separators=(",", ":")).encode("utf-8"), 6)
        self.conn.execute(
            """INSERT OR REPLACE INTO cache
               (sha256, rva, kind, params, name_version, created_at,
                raw, summary, raw_chars, summary_chars, hit_count)
               VALUES (?,?,?,?,?,?,?,?,?,?,0)""",
            (
                sha256,
                rva,
                kind,
                params,
                name_version,
                int(time.time()),
                blob,
                json.dumps(summary, separators=(",", ":")),
                raw_chars,
                summary_chars,
            ),
        )
        self.conn.commit()

    def cache_delete(
        self, sha256: str, rva: int, kind: str, params: str, name_version: str
    ) -> int:
        cur = self.conn.execute(
            """DELETE FROM cache
               WHERE sha256=? AND rva=? AND kind=? AND params=? AND name_version=?""",
            (sha256, rva, kind, params, name_version),
        )
        self.conn.commit()
        return cur.rowcount

    def cache_clear(self, sha256: str | None = None) -> int:
        if sha256:
            cur = self.conn.execute("DELETE FROM cache WHERE sha256=?", (sha256,))
        else:
            cur = self.conn.execute("DELETE FROM cache")
        self.conn.commit()
        return cur.rowcount

    def stats(self) -> dict:
        row = self.conn.execute(
            """SELECT COUNT(*) AS entries,
                      COALESCE(SUM(raw_chars),0) AS raw_chars,
                      COALESCE(SUM(summary_chars),0) AS summary_chars,
                      COALESCE(SUM(hit_count),0) AS hits,
                      COALESCE(SUM(LENGTH(raw)),0) AS blob_bytes
               FROM cache"""
        ).fetchone()
        sym = self.conn.execute("SELECT COUNT(*) AS n FROM symbol").fetchone()
        raw_chars = int(row["raw_chars"])
        saved = 0.0 if raw_chars == 0 else 100.0 * (1 - row["summary_chars"] / raw_chars)
        return {
            "db": str(self.path),
            "db_bytes": self.path.stat().st_size if self.path.exists() else 0,
            "cache_entries": int(row["entries"]),
            "cache_blob_bytes": int(row["blob_bytes"]),
            "cache_hits": int(row["hits"]),
            "symbols": int(sym["n"]),
            "raw_chars": raw_chars,
            "summary_chars": int(row["summary_chars"]),
            "saved_pct": round(saved, 1),
        }
