"""CC2 3D chunk decoders used by Storm 2/3 (and 4) UI scenes.

Layouts follow the MIT xfbin_lib (SutandoTsukai181) for Coord/Clump/Model/
Material/NUD and the community anm notes, checked against Storm 3 HD
data/ui/duel/duel_cmn00.xfbin. All big-endian.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

from .xfbin import Chunk, Ref


def _half(b: bytes, off: int) -> float:
    return struct.unpack_from(">e", b, off)[0]


# ---------------------------------------------------------------- coord/clump

@dataclass
class Coord:
    name: str
    pos: tuple
    rot: tuple  # euler degrees
    scale: tuple


def parse_coord(ch: Chunk) -> Coord:
    v = struct.unpack_from(">9f", ch.data, 0)
    return Coord(ch.name, v[0:3], v[3:6], v[6:9])


@dataclass
class Clump:
    name: str
    coords: list[Ref | None]   # clump-local coord list
    parents: list[int]
    models: list[Ref | None]
    groups: list[list[Ref | None]] = field(default_factory=list)


def parse_clump(ch: Chunk) -> Clump:
    d = ch.data
    n = struct.unpack_from(">H", d, 4)[0]
    p = 8
    parents = list(struct.unpack_from(f">{n}h", d, p))
    p += 2 * n
    idx = struct.unpack_from(f">{n}I", d, p)
    p += 4 * n
    m = struct.unpack_from(">H", d, p)[0]
    p += 8
    models = [ch.ref(i) for i in struct.unpack_from(f">{m}I", d, p)]
    p += 4 * m
    groups = []
    while p + 2 <= len(d):
        cnt = struct.unpack_from(">h", d, p)[0]
        if cnt == -1 or p + 8 > len(d):
            break
        p += 8
        groups.append([ch.ref(i) if i >= 0 else None
                       for i in struct.unpack_from(f">{cnt}i", d, p)])
        p += 4 * cnt
    return Clump(ch.name, [ch.ref(i) for i in idx], parents, models, groups)


# ---------------------------------------------------------------- material

@dataclass
class Material:
    name: str
    textures: list[Ref | None]  # first texture group
    floats: list[float]


def _mat_float_count(fmt: int) -> int:
    return sum(n for bit, n in ((0x40, 1), (0x20, 1), (0x10, 2), (0x08, 4),
                                (0x04, 4), (0x02, 4), (0x01, 4)) if fmt & bit)


def parse_material(ch: Chunk) -> Material:
    d = ch.data
    groups = struct.unpack_from(">H", d, 0)[0]
    fmt = d[11]
    nf = _mat_float_count(fmt)
    floats = list(struct.unpack_from(f">{nf}f", d, 12))
    p = 12 + 4 * nf
    texs: list = []
    for g in range(groups):
        cnt = struct.unpack_from(">h", d, p)[0]
        p += 8
        refs = [ch.ref(i) for i in struct.unpack_from(f">{cnt}I", d, p)]
        p += 4 * cnt
        if g == 0:
            texs = refs
    return Material(ch.name, texs, floats)


# ---------------------------------------------------------------- model / NUD

@dataclass
class Mesh:
    positions: list[tuple]
    uvs: list[tuple]           # first UV set
    colors: list[tuple]        # RGBA 0-255
    triangles: list[tuple]     # vertex index triples
    src_factor: int = 0
    dst_factor: int = 0
    z_offset: int = 0
    tex_count: int = 0
    props: dict = field(default_factory=dict)


@dataclass
class Model:
    name: str
    clump: Ref | None
    coord_index: int           # clump-local coord the mesh hangs off (-1 = none)
    materials: list[Ref | None]
    groups: list[tuple[str, list[Mesh]]]


def _strip_to_tris(idx: list[int]) -> list[tuple]:
    tris, run = [], []
    for i in idx + [-1]:
        if i < 0:
            for k in range(len(run) - 2):
                a, b, c = run[k], run[k + 1], run[k + 2]
                if a == b or b == c or a == c:
                    continue
                tris.append((a, b, c) if k % 2 == 0 else (b, a, c))
            run = []
        else:
            run.append(i)
    return tris


def parse_nud(b: bytes) -> list[tuple[str, list[Mesh]]]:
    if b[:4] != b"NDP3":
        raise ValueError("no NDP3 magic")
    groups_n = struct.unpack_from(">H", b, 0x0A)[0]
    poly_start = struct.unpack_from(">I", b, 0x10)[0] + 0x30
    poly_size, vert_size, vadd_size = struct.unpack_from(">3I", b, 0x14)
    vert_start = poly_start + poly_size
    vadd_start = vert_start + vert_size
    name_start = vadd_start + vadd_size

    def cstr(off: int) -> str:
        e = b.find(b"\0", off)
        return b[off:e].decode("latin1") if e >= 0 else ""

    p = 0x30
    heads = []
    for _ in range(groups_n):
        name_off = struct.unpack_from(">I", b, p + 0x20)[0]
        mesh_n = struct.unpack_from(">H", b, p + 0x2A)[0]
        heads.append((cstr(name_start + name_off), mesh_n))
        p += 0x30
    out = []
    for gname, mesh_n in heads:
        meshes = []
        for _ in range(mesh_n):
            ps, vs, vas, vcount, vsz, uvsz = struct.unpack_from(">3IH2B", b, p)
            texprops = struct.unpack_from(">4I", b, p + 0x10)
            fcount = struct.unpack_from(">H", b, p + 0x20)[0]
            p += 0x30
            faces = list(struct.unpack_from(f">{fcount}h", b, poly_start + ps))
            meshes.append(_read_mesh(b, vert_start + vs, vadd_start + vas, vcount,
                                     vsz, uvsz, faces, texprops, name_start, cstr))
        out.append((gname, meshes))
    return out


def _read_mesh(b, vpos, vapos, count, vsz, uvsz, faces, texprops, name_start, cstr) -> Mesh:
    bone, vtype = vsz & 0xF0, vsz & 0x0F
    uv_n, uv_t = uvsz >> 4, uvsz & 0x0F
    pre_colors, pre_uvs = [], []
    if bone:  # colour + UVs live in the vertex clump, geometry in vertAdd
        q = vpos
        for _ in range(count):
            if uv_t == 2:
                pre_colors.append(tuple(b[q:q + 4]))
                q += 4
            elif uv_t == 4:
                pre_colors.append(tuple(int(_half(b, q + 2 * i) * 255) for i in range(4)))
                q += 8
            else:
                pre_colors.append((255, 255, 255, 255))
            uvs = [(_half(b, q + 4 * i), _half(b, q + 4 * i + 2)) for i in range(uv_n)]
            pre_uvs.append(uvs[0] if uvs else (0.0, 0.0))
            q += 4 * uv_n
        vpos = vapos
    norm = {0: 4, 1: 20, 2: 4 + 12 * 4, 3: 4 + 16 + 32, 6: 8, 7: 8 + 16}
    if vtype not in norm:
        raise ValueError(f"unsupported NUD vertex type {vtype}")
    bone_sz = {0: 0, 0x10: 32, 0x20: 16, 0x40: 8}.get(bone)
    if bone_sz is None:
        raise ValueError(f"unsupported NUD bone type {bone:#x}")
    pos, uvs, cols = [], [], []
    q = vpos
    for i in range(count):
        pos.append(struct.unpack_from(">3f", b, q))
        q += 12 + norm[vtype]
        if not bone:
            if uvsz >= 18:
                cols.append(tuple(b[q:q + 4]))
                q += 4
            else:
                cols.append((255, 255, 255, 255))
            uv = [(_half(b, q + 4 * k), _half(b, q + 4 * k + 2)) for k in range(uv_n)]
            uvs.append(uv[0] if uv else (0.0, 0.0))
            q += 4 * uv_n
        else:
            q += bone_sz
    if bone:
        uvs, cols = pre_uvs, pre_colors
    mesh = Mesh(pos, uvs, cols, _strip_to_tris(faces))
    if texprops[0]:
        m = texprops[0]
        mesh.src_factor, mesh.tex_count, mesh.dst_factor = struct.unpack_from(">3H", b, m + 8)
        mesh.z_offset = struct.unpack_from(">i", b, m + 0x1C)[0]
        q = m + 0x20 + 0x18 * mesh.tex_count
        for _ in range(16):
            size, noff = struct.unpack_from(">2I", b, q)
            vc = b[q + 11]
            if noff:
                mesh.props[cstr(name_start + noff)] = list(struct.unpack_from(f">{vc}f", b, q + 16))
            if size == 0:
                break
            q += size
    return mesh


def parse_model(ch: Chunk) -> Model:
    d = ch.data
    clump_i, _hit = struct.unpack_from(">2I", d, 0x0C)
    nud = d.find(b"NDP3")
    if nud < 0:
        raise ValueError(f"{ch.name}: no NDP3")
    nud_size = struct.unpack_from(">I", d, nud + 4)[0]
    first = struct.unpack_from(">I", d, 0x14)[0]
    coord = -1 if first == nud_size else first
    p = nud + nud_size
    mats = []
    if p + 2 <= len(d):
        mc = struct.unpack_from(">H", d, p)[0]
        mats = [ch.ref(i) for i in struct.unpack_from(f">{mc}I", d, p + 2)]
    return Model(ch.name, ch.ref(clump_i), coord, mats, parse_nud(d[nud:nud + nud_size]))


# ---------------------------------------------------------------- camera / anm

def parse_camera(ch: Chunk) -> dict:
    return {"name": ch.name, "fov": struct.unpack_from(">f", ch.data, 4)[0]}


# curve format -> (bytes per key, has frame int, kind, value count)
_CURVES = {
    5: ("f", 3, False), 6: ("f", 3, True), 7: ("f", 3, True), 8: ("f", 3, False),
    9: ("f", 3, False), 10: ("f", 4, True), 11: ("f", 1, False), 12: ("f", 1, True),
    15: ("h", 1, False), 16: ("h", 3, False), 17: ("h", 4, False), 20: ("B", 3, False),
    21: ("f", 3, False), 22: ("f", 1, False), 23: ("f", 4, False), 24: ("f", 1, False),
    26: ("f", 3, False), 27: ("h", 4, False), 29: ("h", 1, False),
}
_KIND = {5: "vec3", 6: "vec3", 7: "vec3", 8: "euler", 9: "euler", 10: "quat", 11: "float",
         12: "float", 15: "opacity16", 16: "scale16", 17: "quat16", 20: "rgb", 21: "vec3",
         22: "float", 23: "quat", 24: "float", 26: "vec3", 27: "quat16", 29: "opacity16"}


def parse_anm(ch: Chunk) -> dict:
    d = ch.data
    frame_count, frame_size = struct.unpack_from(">2I", d, 0)
    entry_n, loop, clump_n, other_n, other_idx_n, coord_n = struct.unpack_from(">6H", d, 8)
    p = 0x14
    clumps = []
    for _ in range(clump_n):
        ci, bone_n, model_n = struct.unpack_from(">IHH", d, p)
        p += 8
        bones = list(struct.unpack_from(f">{bone_n}I", d, p))
        p += 4 * bone_n
        models = list(struct.unpack_from(f">{model_n}I", d, p))
        p += 4 * model_n
        clumps.append({"clump": ch.named_ref(ci),
                       "bones": [ch.named_ref(i) for i in bones],
                       "models": [ch.named_ref(i) for i in models]})
    others = [ch.ref(i) for i in struct.unpack_from(f">{other_n + other_idx_n}I", d, p)]
    p += 4 * (other_n + other_idx_n)
    parents = [struct.unpack_from(">hHhH", d, p + 8 * i) for i in range(coord_n)]
    p += 8 * coord_n
    entries = []
    for _ in range(entry_n):
        clump_i, bone_i, fmt, curve_n = struct.unpack_from(">hHHH", d, p)
        p += 8
        heads = [struct.unpack_from(">HHHh", d, p + 8 * i) for i in range(curve_n)]
        p += 8 * curve_n
        curves = []
        for cidx, cfmt, keys, _flags in heads:
            spec = _CURVES.get(cfmt)
            if spec is None:
                raise ValueError(f"{ch.name}: unsupported anm curve format {cfmt}")
            t, n, framed = spec
            esz = {"f": 4, "h": 2, "B": 1}[t]
            vals = []
            for _k in range(keys):
                if framed:
                    fr = struct.unpack_from(">i", d, p)[0]
                    p += 4
                v = list(struct.unpack_from(f">{n}{t}", d, p))
                p += esz * n
                vals.append([fr] + v if framed else v)
            p = (p + 3) & ~3
            curves.append({"index": cidx, "format": cfmt, "kind": _KIND[cfmt],
                           "framed": framed, "keys": vals})
        if clump_i >= 0 and clump_i < len(clumps):
            target = clumps[clump_i]["bones"][bone_i] if bone_i < len(clumps[clump_i]["bones"]) else None
        else:
            target = ("other", others[bone_i] if bone_i < len(others) else None)
        entries.append({"clump": clump_i, "bone": bone_i, "format": fmt,
                        "target": target, "curves": curves})
    return {"name": ch.name, "frames": frame_count // max(frame_size, 1),
            "frame_size": frame_size, "loop": bool(loop), "clumps": clumps,
            "others": others, "parents": parents, "entries": entries}
