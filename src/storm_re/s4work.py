"""Matching-decomp products: Switch names, PC<->Switch pairs, role labels, twins.

Every input is optional, read-only and configured in the config file (or the
matching STORM_RE_* variable); an unset input is skipped. `storm-re init`
rebuilds all of it, like the other symbol sources.

Inputs (formats in docs/agent-guide.md):
- s4_swmerge_dir: counted.tsv (unit, symbol=addr), merged.tsv, baseline-broken.tsv
- s4_decomp_repo: a git repo (bare is fine) whose `main` holds the matched units
- s4_worklist / s4_judged: PC<->Switch pair rows and their judge classes
- s4sw_bsim_names / s4sw_features / s4_funcs: name and function-extent tables
- annotations_tsv: role labels (build, module, addr, kind, label, evidence, source)

Exclusions, applied to every row before it reaches the DB: unit path prefixes
(exclude_unit_prefixes), a source tag that marks a unit (exclude_source_tag) and
name substrings (exclude_name_patterns); all comma-separated settings.
Nothing here reads a source body; only unit paths and commits are stored.
"""

from __future__ import annotations

import csv
import os
import sqlite3
import subprocess
from pathlib import Path

from . import config

CHUNK = 5000
S4SW = "s4sw"
SOURCE = "s4decomp"
VERIFIED = ("BYTES_EXACT", "RELOC_ONLY")
PAIR_CONF_SCORE = {"strong": 0.9, "bytes": 0.85, "name": 0.8, "weak": 0.5}
VERDICT_SCORE = {"BYTES_EXACT": 1.0, "RELOC_ONLY": 0.97}


def _p(env: str, key: str) -> Path:
    """A configured input path; unset -> a path that does not exist."""
    value = config._setting(env, key, "")
    return Path(value).expanduser() if value else Path("/nonexistent/storm-re-unset")


def _list(env: str, key: str) -> list[str]:
    return [x.strip() for x in config._setting(env, key, "").split(",") if x.strip()]


def swmerge_dir() -> Path:
    return _p("STORM_RE_S4_SWMERGE", "s4_swmerge_dir")


def decomp_repo() -> Path:
    return _p("STORM_RE_S4_REPO", "s4_decomp_repo")


def worklist_tsv() -> Path:
    return _p("STORM_RE_S4_WORKLIST", "s4_worklist")


def judged_tsv() -> Path:
    return _p("STORM_RE_S4_JUDGED", "s4_judged")


def bsim_names_csv() -> Path:
    return _p("STORM_RE_S4SW_BSIM_NAMES", "s4sw_bsim_names")



def annotations_tsv() -> Path:
    return _p("STORM_RE_ANNOTATIONS", "annotations_tsv")


# -- helpers -----------------------------------------------------------------


def banned(name: str = "", unit: str = "") -> bool:
    if unit and any(unit.startswith(p) for p in _list("STORM_RE_EXCLUDE_UNITS", "exclude_unit_prefixes")):
        return True
    low = (name or "").lower()
    return any(p.lower() in low for p in _list("STORM_RE_EXCLUDE_NAMES", "exclude_name_patterns"))


def strip_params(demangled: str) -> str:
    """`ns::Cls::Fn(int) const` -> `ns::Cls::Fn`, template args kept."""
    depth = 0
    i = 0
    while i < len(demangled):
        ch = demangled[i]
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth = max(0, depth - 1)
        elif ch == "(" and depth == 0:
            head = demangled[:i]
            if head.endswith("operator") and demangled[i : i + 2] == "()":
                i += 2
                continue
            return head
        i += 1
    return demangled


def demangle(symbols: list[str]) -> dict[str, str]:
    mangled = [s for s in symbols if s.startswith("_Z")]
    out = {s: s for s in symbols}
    if not mangled:
        return out
    try:
        proc = subprocess.run(
            ["c++filt"], input="\n".join(mangled) + "\n",
            capture_output=True, text=True, check=True, timeout=120,
        )
        for sym, dem in zip(mangled, proc.stdout.splitlines()):
            out[sym] = strip_params(dem.strip()) or sym
    except (OSError, subprocess.SubprocessError):
        pass
    return out


def split_name(name: str) -> tuple[str, str]:
    depth, cut = 0, -1
    for i, ch in enumerate(name):
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth = max(0, depth - 1)
        elif depth == 0 and name.startswith("::", i):
            cut = i
    if cut < 0:
        return "", name
    return name[:cut], name[cut + 2 :]


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", f"--git-dir={repo}", *args], capture_output=True, text=True, timeout=600
    )
    if proc.returncode not in (0, 1):
        raise RuntimeError(f"git {' '.join(args)}: {proc.stderr.strip()}")
    return proc.stdout


def _int(text: str) -> int:
    text = (text or "").strip()
    return int(text, 16) if text.lower().startswith("0x") else int(text or 0)


def _rows(path: Path, delimiter: str = "\t") -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as fh:
        lines = [l for l in fh if not l.startswith("#")]
    return list(csv.DictReader(lines, delimiter=delimiter))


# -- 1. Switch decomp names ---------------------------------------------------


def repo_state(repo: Path, ref: str = "main") -> dict:
    head = _git(repo, "rev-parse", ref).strip()
    units = set(_git(repo, "ls-tree", "-r", "--name-only", ref, "--", "src").split())
    tag = config._setting("STORM_RE_EXCLUDE_TAG", "exclude_source_tag", "")
    sdk = {
        l.split(":", 1)[1]
        for l in (_git(repo, "grep", "-l", "-F", tag, ref, "--", "src") if tag else "").splitlines()
        if ":" in l
    }
    last: dict[str, str] = {}
    commit = ""
    for line in _git(repo, "log", "--format=@%h", "--name-only", ref, "--", "src").splitlines():
        if line.startswith("@"):
            commit = line[1:]
        elif line and line not in last:
            last[line] = commit
    return {"head": head, "units": units, "sdk": sdk, "last": last}


def load_matched(swdir: Path, state: dict) -> tuple[list[dict], dict]:
    """counted.tsv rows (unit, sym=addr) with provenance from merged.tsv."""
    merged: dict[tuple[str, str, int], tuple[str, str]] = {}
    mpath = swdir / "merged.tsv"
    if mpath.exists():
        for line in mpath.read_text(errors="replace").splitlines():
            p = line.split("\t")
            if len(p) >= 5:
                merged[(p[2], p[3], _int(p[4]))] = (p[0], p[1])
    broken = set()
    bpath = swdir / "baseline-broken.tsv"
    if bpath.exists():
        broken = {l for l in bpath.read_text(errors="replace").splitlines() if l}

    skipped = {"excluded": 0, "baseline_broken": 0, "not_in_main": 0}
    out = []
    for line in (swdir / "counted.tsv").read_text(errors="replace").splitlines():
        if not line or line in broken:
            skipped["baseline_broken"] += bool(line)
            continue
        unit, _, symaddr = line.partition("\t")
        sym, _, addr = symaddr.rpartition("=")
        if not sym or not addr:
            continue
        if banned(sym, unit) or unit in state["sdk"]:
            skipped["excluded"] += 1
            continue
        if unit not in state["units"]:
            skipped["not_in_main"] += 1
            continue
        rva = _int(addr)
        how = merged.get((unit, sym, rva))
        prov = f"merge MATCH {how[0]}@{how[1]}" if how else "seed-matched"
        out.append({
            "rva": rva, "symbol": sym, "unit": unit,
            "commit": state["last"].get(unit, ""), "provenance": prov, "verdict": "MATCH",
        })
    names = demangle(sorted({r["symbol"] for r in out}))
    kept = []
    for r in out:
        r["name"] = names.get(r["symbol"], r["symbol"])
        if banned(r["name"]):
            skipped["excluded"] += 1
            continue
        kept.append(r)
    return kept, skipped


def ingest_matched(db, rows: list[dict], main: str) -> int:
    db.conn.execute("DELETE FROM matched_unit WHERE build_alias=?", (S4SW,))
    db.conn.executemany(
        """INSERT OR REPLACE INTO matched_unit
           (build_alias, rva, symbol, name, unit, commit_sha, main_sha, provenance, verdict)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        [(S4SW, r["rva"], r["symbol"], r["name"], r["unit"], r["commit"], main[:12],
          r["provenance"], r["verdict"]) for r in rows],
    )
    db.conn.commit()
    syms = []
    for r in rows:
        ns, short = split_name(r["name"])
        ev = f"matched-unit {r['unit']} @{r['commit']} ({r['provenance']}; {r['verdict']})"
        syms.append((r["rva"], r["name"], short, ns, "high", 3, SOURCE,
                     config.SOURCE_RANK[SOURCE], None, ev[:400]))
    for i in range(0, len(syms), CHUNK):
        db.add_symbols(syms[i : i + CHUNK], S4SW)
    return len(rows)


def ingest_bsim_names(db, path: Path) -> int:
    """BSim-derived Switch names (rva,name,confidence,method CSV): below decomp names."""
    if not path.exists():
        return 0
    rows = []
    for rec in _rows(path, ","):
        name = (rec.get("name") or "").strip()
        if not name or banned(name):
            continue
        conf = (rec.get("confidence") or "").strip().lower()
        ns, short = split_name(name)
        rows.append((_int(rec["rva"]), name, short, ns, conf, config.CONF_RANK.get(conf, 0),
                     "bsim", config.SOURCE_RANK["bsim"], None,
                     f"match/out/s4sw {rec.get('method', '')}"[:400]))
    for i in range(0, len(rows), CHUNK):
        db.add_symbols(rows[i : i + CHUNK], S4SW)
    return len(rows)


# -- 2. PC <-> Switch pairs ----------------------------------------------------


def load_pairs(worklist: Path, judged: Path | None) -> list[dict]:
    v6: dict[str, str] = {}
    if judged and judged.exists():
        for rec in _rows(judged):
            if rec.get("key") and rec.get("v6_class"):
                v6[rec["key"]] = rec["v6_class"]
    out = []
    for rec in _rows(worklist):
        pc, sw = (rec.get("pc_rva") or "").strip(), (rec.get("sw_addr") or "").strip()
        if not pc or not sw:
            continue
        name = (rec.get("name") or "").strip()
        unit = (rec.get("s1_unit") or "").strip()
        if banned(name, unit):
            continue
        verdict = v6.get(rec["key"]) or (rec.get("pc_bytes_class") or "").strip()
        if not verdict and (rec.get("pc_state") or "") in ("proven", "proven-inherit"):
            verdict = "PROVEN"
        conf = (rec.get("pair_conf") or "").strip()
        verified = verdict in VERIFIED
        score = VERDICT_SCORE.get(verdict) or PAIR_CONF_SCORE.get(conf, 0.4)
        out.append({
            "pc_rva": _int(pc), "sw_rva": _int(sw), "name": name,
            "method": "pair-verified" if verified else f"pair-{conf or 'unknown'}",
            "pair_conf": conf, "pair_via": (rec.get("pair_via") or "")[:200],
            "score": score, "verdict": verdict or "unjudged", "verified": verified,
            "key": rec["key"],
        })
    return out


def ingest_pairs(db, pairs: list[dict]) -> dict:
    db.conn.execute("DELETE FROM pair_map WHERE from_build='s4' AND to_build=?", (S4SW,))
    db.conn.executemany(
        """INSERT OR REPLACE INTO pair_map
           (from_build, from_rva, to_build, to_rva, name, method, pair_conf, pair_via,
            score, verdict)
           VALUES ('s4',?,?,?,?,?,?,?,?,?)""",
        [(p["pc_rva"], S4SW, p["sw_rva"], p["name"], p["method"], p["pair_conf"],
          p["pair_via"], p["score"], p["verdict"]) for p in pairs],
    )
    db.conn.commit()
    # Switch names onto PC only where the pair is byte-verified.
    sw_names: dict[int, str] = {}
    for row in db.conn.execute(
        "SELECT rva, name FROM matched_unit WHERE build_alias=? ORDER BY name", (S4SW,)
    ):
        sw_names.setdefault(int(row["rva"]), row["name"])
    syms = []
    for p in pairs:
        if not p["verified"]:
            continue
        name = sw_names.get(p["sw_rva"]) or p["name"]
        if not name or banned(name):
            continue
        ns, short = split_name(name)
        ev = f"pair {p['verdict']} {S4SW}:0x{p['sw_rva']:X} ({p['method']}; {p['pair_via']})"
        syms.append((p["pc_rva"], name, short, ns, "high", 3, "s4sw-pair",
                     config.SOURCE_RANK["s4sw-pair"], None, ev[:400]))
    # OR IGNORE: an existing nucc/manual row with the same name keeps its source.
    cur = db.conn.executemany(
        """INSERT OR IGNORE INTO symbol
           (build_alias, rva, name, short_name, namespace, confidence,
            conf_rank, source, source_rank, size, evidence)
           VALUES ('s4',?,?,?,?,?,?,?,?,?,?)""",
        syms,
    )
    added = cur.rowcount
    db.conn.execute("DELETE FROM build_map WHERE to_build=? OR from_build=?", (S4SW, S4SW))
    db.conn.commit()
    return {"pairs": len(pairs), "verified": sum(p["verified"] for p in pairs),
            "pc_names_verified": len(syms), "pc_names_new": added}


# -- 3. role-label annotations -------------------------------------------------


def load_annotations(path: Path) -> list[dict]:
    out = []
    if path.exists():
        for rec in _rows(path):
            label = rec["label"].strip()
            if banned(label):
                raise ValueError(f"annotation label must be a role label: {label}")
            out.append({
                "build": rec["build"].strip(), "module": rec.get("module", "").strip(),
                "addr": _int(rec["addr"]), "kind": rec["kind"].strip(), "label": label,
                "evidence": rec["evidence"].strip(), "source": rec["source"].strip(),
            })
    return out


def ingest_annotations(db, rows: list[dict]) -> int:
    db.conn.execute("DELETE FROM annotation")
    syms: dict[str, list] = {}
    for r in rows:
        base = 0
        if not r["module"]:
            b = db.get_build(r["build"])
            base = int(b["base"] or 0) if b else config.BUILD_BASES.get(r["build"], 0)
        rva = r["addr"] - base if base and r["addr"] >= base else r["addr"]
        db.conn.execute(
            """INSERT OR REPLACE INTO annotation
               (build_alias, module, rva, kind, label, evidence, source)
               VALUES (?,?,?,?,?,?,?)""",
            (r["build"], r["module"], rva, r["kind"], r["label"], r["evidence"], r["source"]),
        )
        if not r["module"]:
            syms.setdefault(r["build"], []).append(
                (rva, r["label"], r["label"], "", "medium", 2, "annot",
                 config.SOURCE_RANK["annot"], None, f"{r['evidence']} [{r['source']}]"[:400])
            )
    db.conn.commit()
    for build, s in syms.items():
        db.add_symbols(s, build)
    return len(rows)


# -- entry point ---------------------------------------------------------------


def ingest_s4work(db, quiet: bool = False) -> dict:
    counts: dict = {}
    swdir, repo = swmerge_dir(), decomp_repo()
    # BSim names first: a matched-decomp row with the same (rva, name) replaces it.
    counts["bsim_names"] = ingest_bsim_names(db, bsim_names_csv())
    if (swdir / "counted.tsv").exists() and repo.exists():
        state = repo_state(repo)
        rows, skipped = load_matched(swdir, state)
        counts["matched"] = ingest_matched(db, rows, state["head"])
        counts["matched_skipped"] = skipped
        counts["main"] = state["head"][:12]
    elif not quiet:
        print(f"  s4sw decomp inputs missing ({swdir}, {repo})")
    if worklist_tsv().exists():
        counts.update(ingest_pairs(db, load_pairs(worklist_tsv(), judged_tsv())))
    counts["func_hashes"] = ingest_func_hashes(db)
    counts["annotations"] = ingest_annotations(
        db, load_annotations(annotations_tsv())
    )
    db.set_meta("s4work", repr(counts))
    if not quiet:
        print(f"  s4work       {counts}")
    return counts


# -- lookups used by resolve/show/explain --------------------------------------


def unit_for(db, build: str, rva: int) -> dict | None:
    """Matched unit for a function, directly (s4sw) or through a PC pair (s4)."""
    try:
        return _unit_for(db, build, rva)
    except sqlite3.OperationalError:  # DB from before `storm-re init` added the tables
        return None


def _unit_for(db, build: str, rva: int) -> dict | None:
    row = db.conn.execute(
        """SELECT unit, commit_sha, main_sha, provenance, verdict, symbol
           FROM matched_unit WHERE build_alias=? AND rva=? ORDER BY symbol LIMIT 1""",
        (build, rva),
    ).fetchone()
    via = None
    if not row:
        pair = db.conn.execute(
            """SELECT to_build, to_rva, verdict, method FROM pair_map
               WHERE from_build=? AND from_rva=? ORDER BY score DESC LIMIT 1""",
            (build, rva),
        ).fetchone()
        if not pair:
            return None
        row = db.conn.execute(
            """SELECT unit, commit_sha, main_sha, provenance, verdict, symbol
               FROM matched_unit WHERE build_alias=? AND rva=? ORDER BY symbol LIMIT 1""",
            (pair["to_build"], pair["to_rva"]),
        ).fetchone()
        if not row:
            return None
        via = {"build": pair["to_build"], "rva": f"0x{int(pair['to_rva']):X}",
               "pair_verdict": pair["verdict"], "method": pair["method"]}
    out = {"unit": row["unit"], "commit": row["commit_sha"], "main": row["main_sha"],
           "provenance": row["provenance"], "verdict": row["verdict"], "symbol": row["symbol"]}
    if via:
        out["via"] = via
    return out


def annotations_at(db, build: str, rva: int) -> list[dict]:
    try:
        rows = db.conn.execute(
            "SELECT kind, label, evidence, source FROM annotation "
            "WHERE build_alias=? AND module='' AND rva=?",
            (build, rva),
        )
        return [dict(r) for r in rows]
    except sqlite3.OperationalError:
        return []


# -- ICF twins: functions with identical code bytes ------------------------------

TWIN_MIN_SIZE = 1


def features_jsonl() -> Path:
    return _p("STORM_RE_S4SW_FEATURES", "s4sw_features")


def pc_functions_tsv() -> Path:
    return _p("STORM_RE_S4_FUNCS", "s4_funcs")


def pe_functions(data: bytes) -> list[tuple[int, int]]:
    """Primary .pdata extents (chained fragments skipped) as (rva, size)."""
    import struct

    pe = struct.unpack_from("<I", data, 0x3C)[0]
    nsec = struct.unpack_from("<H", data, pe + 6)[0]
    opt = struct.unpack_from("<H", data, pe + 20)[0]
    secs = []
    for i in range(nsec):
        o = pe + 24 + opt + 40 * i
        va, raw_size, raw_ptr = struct.unpack_from("<III", data, o + 12)
        vsize = struct.unpack_from("<I", data, o + 8)[0]
        secs.append((va, max(vsize, raw_size), raw_ptr, data[o : o + 8].rstrip(b"\0")))

    def off(rva: int) -> int | None:
        for va, size, ptr, _ in secs:
            if va <= rva < va + size:
                return ptr + rva - va
        return None

    pdata = next((s for s in secs if s[3] == b".pdata"), None)
    if not pdata:
        return []
    out = []
    base = pdata[2]
    for i in range(pdata[1] // 12):
        begin, end, unwind = struct.unpack_from("<III", data, base + 12 * i)
        if not begin or end <= begin:
            continue
        uo = off(unwind & ~1)
        if uo is not None and (data[uo] >> 3) & 0x4:  # UNW_FLAG_CHAININFO
            continue
        out.append((begin, end - begin))
    return out


def elf_reader(data: bytes):
    """vaddr -> file offset for a 64-bit ELF (PT_LOAD segments)."""
    import struct

    phoff = struct.unpack_from("<Q", data, 0x20)[0]
    phentsize, phnum = struct.unpack_from("<HH", data, 0x36)
    loads = []
    for i in range(phnum):
        o = phoff + i * phentsize
        ptype, _flags, offset, vaddr, _paddr, filesz = struct.unpack_from("<IIQQQQ", data, o)
        if ptype == 1:
            loads.append((vaddr, filesz, offset))

    def off(rva: int) -> int | None:
        for va, size, ptr in loads:
            if va <= rva < va + size:
                return ptr + rva - va
        return None

    return off


def arm64_mask(code: bytes) -> bytes:
    """Zero the target immediates of B/BL/B.cond/ADR/ADRP/LDR-literal and the
    lo12 of ADD/LDR/STR that consume an ADRP register. Same shape, any target."""
    import struct

    words = list(struct.unpack_from(f"<{len(code) // 4}I", code))
    page_regs: set[int] = set()
    for i, w in enumerate(words):
        rd, rn = w & 0x1F, (w >> 5) & 0x1F
        if (w & 0x7C000000) == 0x14000000:          # B / BL
            words[i] = w & 0xFC000000
        elif (w & 0xFF000010) == 0x54000000:        # B.cond
            words[i] = w & 0xFF00001F
        elif (w & 0x1F000000) == 0x10000000:        # ADR / ADRP
            words[i] = w & 0x9F00001F
            if w & 0x80000000:
                page_regs.add(rd)
            continue
        elif (w & 0x3B000000) == 0x18000000:        # LDR literal
            words[i] = w & 0xFF00001F
        elif rn in page_regs and ((w & 0x7F800000) == 0x11000000 or (w & 0x3B000000) == 0x39000000):
            words[i] = w & 0xFFC003FF               # ADD imm / LDR,STR uimm off an ADRP base
        page_regs.discard(rd)
    return struct.pack(f"<{len(words)}I", *words) + code[len(words) * 4 :]


def hash_functions(data: bytes, funcs, off, masked: bool = False) -> list[tuple]:
    import hashlib as _h

    out = []
    for rva, size in funcs:
        o = off(rva)
        if o is None or size < TWIN_MIN_SIZE or o + size > len(data):
            continue
        code = data[o : o + size]
        mh = _h.sha1(arm64_mask(code)).hexdigest()[:20] if masked else None
        out.append((rva, size, _h.sha1(code).hexdigest()[:20], mh))
    return out


def twin_inputs(db) -> dict[str, tuple[bytes, list, object]]:
    out = {}
    row = db.conn.execute(
        "SELECT p.file_path FROM build b JOIN program p ON p.name=b.program WHERE b.alias='s4'"
    ).fetchone()
    pe_path = Path(os.environ.get("STORM_RE_S4_EXE") or (row["file_path"] if row else ""))
    if pe_path.is_file():
        data = pe_path.read_bytes()
        # .pdata misses frameless leaf functions; the PC function table has them.
        funcs = dict(pe_functions(data))
        split = pc_functions_tsv()
        if split.exists():
            for rec in _rows(split):
                try:
                    funcs.setdefault(_int(rec["rva"]), int(rec["size"]))
                except (KeyError, ValueError):
                    continue
        out["s4"] = (data, sorted(funcs.items()), _pe_off(data))
    elf = Path(config.BUILDS[S4SW]["file"]).expanduser()
    feats = features_jsonl()
    if elf.is_file() and feats.exists():
        import json

        funcs = []
        for line in feats.read_text().splitlines():
            rec = json.loads(line)
            if rec.get("size"):
                funcs.append((int(rec["rva"]), int(rec["size"])))
        data = elf.read_bytes()
        out[S4SW] = (data, funcs, elf_reader(data))
    return out


def _pe_off(data: bytes):
    import struct

    pe = struct.unpack_from("<I", data, 0x3C)[0]
    nsec = struct.unpack_from("<H", data, pe + 6)[0]
    opt = struct.unpack_from("<H", data, pe + 20)[0]
    secs = []
    for i in range(nsec):
        o = pe + 24 + opt + 40 * i
        vsize, va, raw_size, raw_ptr = struct.unpack_from("<IIII", data, o + 8)
        secs.append((va, min(vsize or raw_size, raw_size), raw_ptr))

    def off(rva: int) -> int | None:
        for va, size, ptr in secs:
            if va <= rva < va + size:
                return ptr + rva - va
        return None

    return off


def ingest_func_hashes(db, inputs: dict | None = None) -> dict:
    inputs = twin_inputs(db) if inputs is None else inputs
    counts = {}
    for build, (data, funcs, off) in inputs.items():
        rows = hash_functions(data, funcs, off, masked=(build == S4SW))
        db.conn.execute("DELETE FROM func_hash WHERE build_alias=?", (build,))
        db.conn.executemany(
            "INSERT OR REPLACE INTO func_hash (build_alias, rva, size, hash, mhash) VALUES (?,?,?,?,?)",
            [(build, *r) for r in rows],
        )
        db.conn.commit()
        counts[build] = len(rows)
    return counts


def _name_at(db, build: str, rva: int) -> tuple[str | None, str | None]:
    row = db.conn.execute(
        """SELECT name, source FROM symbol WHERE build_alias=? AND rva=?
           ORDER BY source_rank DESC, conf_rank DESC, name LIMIT 1""",
        (build, rva),
    ).fetchone()
    return (row["name"], row["source"]) if row else (None, None)


def twins(db, build: str, rva: int, limit: int = 50) -> dict:
    """Functions whose code bytes equal those of the function starting at rva."""
    me = db.conn.execute(
        "SELECT size, hash, mhash FROM func_hash WHERE build_alias=? AND rva=?", (build, rva)
    ).fetchone()
    if not me:
        return {"rva": f"0x{rva:X}", "size": None, "hash": None, "count": 0, "twins": [],
                "masked_count": 0, "masked_twins": [],
                "note": "no function starts here in the byte-hash table"}

    def listing(rows):
        out = []
        for r in rows[:limit]:
            t = int(r["rva"])
            name, source = _name_at(db, build, t)
            out.append({"rva": f"0x{t:X}", "name": name, "source": source,
                        "matched_unit": unit_for(db, build, t)})
        return out

    exact = list(db.conn.execute(
        "SELECT rva FROM func_hash WHERE build_alias=? AND hash=? AND rva<>? ORDER BY rva",
        (build, me["hash"], rva),
    ))
    masked = []
    if me["mhash"]:
        masked = list(db.conn.execute(
            """SELECT rva FROM func_hash WHERE build_alias=? AND mhash=? AND hash<>?
               ORDER BY rva""",
            (build, me["mhash"], me["hash"]),
        ))
    return {"rva": f"0x{rva:X}", "size": me["size"], "hash": me["hash"],
            "count": len(exact), "twins": listing(exact),
            "masked_count": len(masked), "masked_twins": listing(masked)}


def pairs_of(db, build: str, rva: int) -> list[dict]:
    """PC<->Switch pair rows touching rva, with both sides' current names."""
    if build == "s4":
        q = "SELECT * FROM pair_map WHERE from_build='s4' AND from_rva=? ORDER BY score DESC"
    else:
        q = "SELECT * FROM pair_map WHERE to_build=? AND to_rva=? ORDER BY score DESC"
    args = (rva,) if build == "s4" else (build, rva)
    out = []
    for r in db.conn.execute(q, args):
        pc, sw = int(r["from_rva"]), int(r["to_rva"])
        out.append({
            "s4": f"0x{pc:X}", "s4_name": _name_at(db, "s4", pc)[0],
            r["to_build"]: f"0x{sw:X}", f"{r['to_build']}_name": _name_at(db, r["to_build"], sw)[0],
            "worklist_name": r["name"], "method": r["method"], "score": r["score"],
            "verdict": r["verdict"], "pair_conf": r["pair_conf"], "pair_via": r["pair_via"],
        })
    return out


def unit_info(db, build: str, rva: int) -> dict | None:
    """Matched unit + commit + Switch verdict + the PC judge class of its pair."""
    unit = unit_for(db, build, rva)
    if not unit:
        return None
    pairs = pairs_of(db, build, rva)
    unit["judge_class"] = pairs[0]["verdict"] if pairs else None
    return unit
