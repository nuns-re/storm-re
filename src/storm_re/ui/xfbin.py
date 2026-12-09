"""Full NUCC xfbin reader: chunk table, pages and chunk payloads.

A chunk payload refers to other chunks by page-local index: entry r of the
current page resolves through indices[page_base + r] into the chunk map.
Anm chunks instead index the page's *name references* ("extra" table pairs of
(name index, map index)), so an anm can target a coord by its own name while
the chunk map entry is a shared placeholder.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

Ref = tuple[str, str, str]  # (type, path, name)


@dataclass
class Chunk:
    type: str
    path: str
    name: str
    version: int
    data: bytes
    page: int
    refs: list = field(default_factory=list)   # page-local index -> Ref | None
    named: list = field(default_factory=list)  # page reference -> (ref name, Ref)

    def ref(self, i: int) -> Ref | None:
        return self.refs[i] if 0 <= i < len(self.refs) else None

    def named_ref(self, i: int) -> tuple[str, Ref] | None:
        """Anm-style reference: page name references first, page chunks as fallback."""
        if 0 <= i < len(self.named):
            return self.named[i]
        r = self.ref(i)
        return (r[2], r) if r else None


def read(data: bytes) -> list[Chunk]:
    if data[:4] != b"NUCC":
        raise ValueError("not an xfbin (no NUCC magic)")
    (tn, ts, pn, ps, nn, ns, mn, _ms, idxn, extn) = struct.unpack_from(">10I", data, 0x1C)
    pos = 0x44

    def strs(n: int, sz: int) -> list[str]:
        nonlocal pos
        out = [s.decode("utf-8", "replace") for s in data[pos:pos + sz].split(b"\0")[:n]]
        pos += sz
        return out

    types, paths, names = strs(tn, ts), strs(pn, ps), strs(nn, ns)
    pos = (pos + 3) & ~3
    maps = [struct.unpack_from(">3I", data, pos + 12 * i) for i in range(mn)]
    pos += 12 * mn
    extra = [struct.unpack_from(">2I", data, pos + 8 * i) for i in range(extn)]
    pos += 8 * extn
    indices = list(struct.unpack_from(f">{idxn}I", data, pos))
    pos += 4 * idxn  # header u32 @0x10 undercounts when extra references exist

    def by_map(mi: int) -> Ref | None:
        if mi < len(maps):
            t, p, n = maps[mi]
            return types[t], paths[p], names[n]
        return None

    def entry(gi: int) -> Ref | None:
        return by_map(indices[gi]) if gi < len(indices) else None

    chunks: list[Chunk] = []
    page_chunks: list[Chunk] = []
    page_base = ref_base = page_no = 0
    end = len(data)
    while pos + 12 <= end:
        size, mi, ver, _f = struct.unpack_from(">IIHH", data, pos)
        c = pos + 12
        e = entry(page_base + mi) or ("?", "?", "?")
        ch = Chunk(e[0], e[1], e[2], ver, data[c:c + size], page_no)
        if ch.type == "nuccChunkPage":
            map_n, ref_n = struct.unpack_from(">2I", data, c)
            refs = [entry(page_base + i) for i in range(map_n)]
            named = []
            for name_i, map_i in extra[ref_base:ref_base + ref_n]:
                named.append((names[name_i] if name_i < len(names) else "?",
                              by_map(map_i) or ("?", "?", "?")))
            for p in page_chunks:
                p.refs, p.named = refs, named
            page_base += map_n
            ref_base += ref_n
            page_no += 1
            page_chunks = []
        elif ch.type != "nuccChunkNull":
            page_chunks.append(ch)
            chunks.append(ch)
        pos = c + size
    return chunks


def by_type(chunks: list[Chunk], *types: str) -> list[Chunk]:
    return [c for c in chunks if c.type in types]
