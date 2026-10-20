"""In-game text: messageInfo (Storm 2/3/4) and Storm 1 message.bin sections.

messageInfo (nuccChunkBinary 'messageInfo', body little-endian):
  u32 BE size, u32 version (1001), u32 count, u32 8, then count 0x28-byte
  entries from 0x10: +0x04 key, +0x0C u64 text ptr, +0x14 u64 second text
  ptr; pointers are relative to their own field. key = CRC-32/BZIP2 (MSB-first,
  poly 0x04C11DB7) of the message id ("battlestartmenu_006"), stored LE.
Storm 1 message.bin: one nuccChunkBinary per section (startmenu, tutorial...),
big-endian, offsets relative to data+4, strings not NUL-terminated:
  +0x20 {0, name_off, name_len, _}, +0x34 u32 count, entries from +0x40,
  0x30 bytes each = 3 x {0, off, len, _}: id, text, text2.
"""

from __future__ import annotations

import struct
from pathlib import Path

from .xfbin import read as read_xfbin

LANGS = ("eng", "fre", "ger", "ita", "spa", "por", "rus", "chi", "jpn", "kor", "pol")


def _cstr(d: bytes, o: int) -> str | None:
    if not 0 <= o < len(d):
        return None
    e = d.find(b"\0", o)
    try:
        return d[o:e if e >= 0 else len(d)].decode("utf-8")
    except UnicodeDecodeError:
        return None


def _crc_table() -> list[int]:
    t = []
    for i in range(256):
        c = i << 24
        for _ in range(8):
            c = ((c << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if c & 0x80000000 else (c << 1) & 0xFFFFFFFF
        t.append(c)
    return t


_CRC = _crc_table()


def message_key(msg_id: str) -> str:
    """Message id -> messageInfo key hex as stored (CRC-32/BZIP2, little-endian)."""
    c = 0xFFFFFFFF
    for b in msg_id.encode():
        c = ((c << 8) & 0xFFFFFFFF) ^ _CRC[((c >> 24) ^ b) & 0xFF]
    return (c ^ 0xFFFFFFFF).to_bytes(4, "little").hex()


def parse_message_info(data: bytes) -> list[dict]:
    if len(data) < 16:
        return []
    ver, count, _esz = struct.unpack_from("<3I", data, 4)
    if ver < 1000 or count > 500000:
        return []
    out = []
    for i in range(count):
        b = 0x10 + 0x28 * i
        if b + 0x28 > len(data):
            break
        p1, p2 = struct.unpack_from("<QQ", data, b + 0x0C)
        t1 = _cstr(data, b + 0x0C + p1) if p1 else ""
        t2 = _cstr(data, b + 0x14 + p2) if p2 else ""
        out.append({"crc": data[b + 4:b + 8].hex(), "text": t2 or t1, "title": t1 if t2 else ""})
    return out


def parse_sections(data: bytes, section: str) -> list[dict]:
    """Storm 1 message.bin section -> [{id, text, text2, section}]."""
    def span(o: int) -> str:
        off, ln = struct.unpack_from(">2I", data, o + 4)
        raw = data[off + 4:off + 4 + ln]
        return raw.decode("utf-8", "replace")

    if len(data) < 0x40:
        return []
    count = struct.unpack_from(">I", data, 0x34)[0]
    out = []
    for i in range(count):
        b = 0x40 + 0x30 * i
        if b + 0x30 > len(data):
            break
        out.append({"section": section, "id": span(b), "text": span(b + 0x10),
                    "title": span(b + 0x20)})
    return out


def message_files(root: Path, game: str, lang: str = "eng") -> list[Path]:
    base = root / game
    pats = [f"**/message/WIN64/{lang}/messageInfo.bin.xfbin", f"**/event/WIN64/{lang}/messageInfo.bin.xfbin",
            f"**/message/{lang}/messageInfo.bin.xfbin", f"**/{lang}/messageInfo.bin.xfbin",
            f"**/event/{lang}/message.bin.xfbin"]
    seen: list[Path] = []
    for pat in pats:
        for p in sorted(base.glob(pat)):
            if p not in seen and "WIN32" not in p.parts:
                seen.append(p)
    return seen


def load(root: Path, game: str, lang: str = "eng") -> list[dict]:
    rows: list[dict] = []
    for f in message_files(root, game, lang):
        rel = f.relative_to(root / game).as_posix()
        for ch in read_xfbin(f.read_bytes()):
            if ch.type != "nuccChunkBinary":
                continue
            if ch.name == "messageInfo":
                rows += [{**r, "file": rel} for r in parse_message_info(ch.data)]
            else:
                rows += [{**r, "file": rel} for r in parse_sections(ch.data, ch.name)]
    return rows


def search(rows: list[dict], query: str, limit: int = 50) -> list[dict]:
    """Substring over text/title, or exact crc / S1 id / message id (hashed)."""
    q = query.casefold()
    key = message_key(query) if query and " " not in query else None
    hits = []
    if key:
        hits += [(-1, 0, {**r, "id": query}) for r in rows if r.get("crc") == key]
    for r in rows:
        t = (r.get("text") or "")
        t2 = (r.get("title") or "")
        if q in t.casefold() or q in t2.casefold() or q in (r.get("crc"), (r.get("id") or "").casefold()):
            exact = t.casefold().strip() == q
            hits.append((0 if exact else (1 if t.casefold().startswith(q) else 2), len(t), r))
    hits.sort(key=lambda h: h[:2])
    return [h[2] for h in hits[:limit]]
