"""Render CC2 UI scenes (clumps of NUD quads placed by anm dummies) with PIL.

UI scenes are authored in screen pixels (1280x720, y down after the coord's
-180 deg X flip); camera2d sits at (640, 360, -320) looking +z. We project
orthographically by default, which matches flat UI exactly; perspective is
available for scenes that tilt elements in depth.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageDraw

from . import scene as sc
from . import texture
from .xfbin import Chunk

SCREEN = (1280, 720)


# ---------------------------------------------------------------- math

def euler_matrix(rx: float, ry: float, rz: float) -> np.ndarray:
    x, y, z = (math.radians(a) for a in (rx, ry, rz))
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    rxm = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    rym = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rzm = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return rzm @ rym @ rxm


def quat_matrix(x: float, y: float, z: float, w: float) -> np.ndarray:
    n = math.sqrt(x * x + y * y + z * z + w * w) or 1.0
    x, y, z, w = x / n, y / n, z / n, w / n
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])


def trs(pos, rot3: np.ndarray, scale) -> np.ndarray:
    m = np.eye(4)
    m[:3, :3] = rot3 @ np.diag(scale)
    m[:3, 3] = pos
    return m


# ---------------------------------------------------------------- anm sampling

def _sample(curve: dict, frame: float):
    keys = curve["keys"]
    if not keys:
        return None
    if not curve["framed"]:
        i = min(int(frame), len(keys) - 1)
        return keys[i]
    # framed keys: [frame_ticks, v...]; frame ticks are frame*100, -1 marks end
    t = frame * 100
    prev = keys[0]
    for k in keys:
        if k[0] < 0:
            break
        if k[0] >= t:
            if k[0] == prev[0] or prev[0] > t:
                return k[1:]
            a = (t - prev[0]) / (k[0] - prev[0])
            return [p + (q - p) * a for p, q in zip(prev[1:], k[1:])]
        prev = k
    return prev[1:]


def entry_state(entry: dict, frame: float) -> dict:
    """Bone entry -> {'pos','rot'(3x3),'scale','opacity'} at frame."""
    out: dict = {}
    for i, cv in enumerate(entry["curves"]):
        v = _sample(cv, frame)
        if v is None:
            continue
        kind = cv["kind"]
        slot = ("pos", "rot", "scale", "opacity")[min(i, 3)]
        if kind == "vec3":
            out[slot] = v
        elif kind == "euler":
            out["rot"] = euler_matrix(*v)
        elif kind == "quat":
            out["rot"] = quat_matrix(*v)
        elif kind == "quat16":
            out["rot"] = quat_matrix(*(c / 16384 for c in v))
        elif kind == "scale16":
            out["scale"] = [c / 4096 for c in v]
        elif kind == "opacity16":
            out["opacity"] = v[0] / 32767
        elif kind == "float":
            out["opacity" if slot != "pos" else slot] = v[0]
    return out


# ---------------------------------------------------------------- scene

@dataclass
class Scene:
    textures: dict = field(default_factory=dict)   # tex path -> Image
    coords: dict = field(default_factory=dict)     # (path, name) -> Coord
    clumps: dict = field(default_factory=dict)     # name -> Clump
    models: dict = field(default_factory=dict)     # (path, name) -> Model
    materials: dict = field(default_factory=dict)  # (path, name) -> Material
    anms: dict = field(default_factory=dict)       # name -> parsed anm
    cameras: dict = field(default_factory=dict)
    errors: list = field(default_factory=list)

    def add(self, chunks: list[Chunk]) -> "Scene":
        for c in chunks:
            try:
                if c.type == "nuccChunkTexture":
                    im = texture.decode(c.data)
                    if im is not None:
                        self.textures.setdefault(c.path, im)
                elif c.type == "nuccChunkCoord":
                    self.coords[(c.path, c.name)] = sc.parse_coord(c)
                elif c.type == "nuccChunkClump":
                    self.clumps.setdefault(c.name, sc.parse_clump(c))
                elif c.type == "nuccChunkModel":
                    self.models[(c.path, c.name)] = sc.parse_model(c)
                elif c.type == "nuccChunkMaterial":
                    self.materials[(c.path, c.name)] = sc.parse_material(c)
                elif c.type == "nuccChunkAnm":
                    self.anms.setdefault(c.name, sc.parse_anm(c))
                elif c.type == "nuccChunkCamera":
                    self.cameras[c.name] = sc.parse_camera(c)
            except Exception as exc:  # keep going; report what failed
                self.errors.append(f"{c.type} {c.name}: {exc}")
        return self

    # -- transforms
    def coord_local(self, ref) -> np.ndarray:
        co = self.coords.get((ref[1], ref[2])) if ref else None
        if co is None:
            return np.eye(4)
        return trs(co.pos, euler_matrix(*co.rot), co.scale)

    def clump_matrices(self, clump: sc.Clump, root: np.ndarray, overrides: dict | None = None):
        mats: list[np.ndarray] = []
        for i, ref in enumerate(clump.coords):
            local = (overrides or {}).get(ref[2] if ref else None) if overrides else None
            if local is None:
                local = self.coord_local(ref)
            par = clump.parents[i]
            base = mats[par] if 0 <= par < len(mats) else root
            mats.append(base @ local)
        return mats

    def dummy_matrices(self, anm_name: str, frame: float = 0) -> dict[str, tuple[np.ndarray, float]]:
        """Named anm targets -> (world matrix, opacity). Parents via anm coord_parents."""
        anm = self.anms[anm_name]
        local: dict = {}
        opac: dict = {}
        for e in anm["entries"]:
            if e["format"] != 1 or not e["target"] or e["target"][0] == "other":
                continue
            name = e["target"][0]
            st = entry_state(e, frame)
            ref = e["target"][1]
            co = self.coords.get((ref[1], ref[2])) if ref else None
            pos = st.get("pos", co.pos if co else (0, 0, 0))
            rot = st.get("rot", euler_matrix(*co.rot) if co else np.eye(3))
            scl = st.get("scale", co.scale if co else (1, 1, 1))
            local[(e["clump"], e["bone"])] = (name, trs(pos, rot, scl))
            opac[name] = float(st.get("opacity", 1.0))
        parent_of = {}
        for pc, pb, cc, cb in anm["parents"]:
            if -1 not in (pc, cc):
                parent_of[(cc, cb)] = (pc, pb)
        out: dict = {}

        def world(key, depth=0):
            name, m = local[key]
            par = parent_of.get(key)
            if par in local and depth < 32:
                return world(par, depth + 1) @ m
            return m

        for key, (name, _m) in local.items():
            out[name] = (world(key), opac.get(name, 1.0))
        return out

    def camera_state(self, anm_name: str, frame: float = 0) -> dict | None:
        for e in self.anms.get(anm_name, {}).get("entries", []):
            if e["format"] == 2:
                st = entry_state(e, frame)
                fov = None
                for cv in e["curves"]:
                    if cv["kind"] == "float":
                        v = _sample(cv, frame)
                        fov = v[0] if v else None
                return {"pos": st.get("pos"), "fov": fov}
        return None


# ---------------------------------------------------------------- drawing

@dataclass
class Tri:
    z: float
    order: int
    screen: list
    uv: list
    tex: Image.Image | None
    color: tuple
    additive: bool
    label: str


def _project(p: np.ndarray, cam: dict | None, size) -> tuple[float, float, float]:
    sx, sy = size[0] / SCREEN[0], size[1] / SCREEN[1]
    if cam and cam.get("perspective"):
        cx, cy, cz = cam["pos"]
        f = (SCREEN[1] / 2) / math.tan(math.radians(cam["fov"]) / 2)
        dz = p[2] - cz
        if dz <= 1e-3:
            dz = 1e-3
        x = cx + (p[0] - cx) * f / dz
        y = cy + (p[1] - cy) * f / dz
        return x * sx, y * sy, p[2]
    return p[0] * sx, p[1] * sy, p[2]


def collect_clump(scene: Scene, clump_name: str, root: np.ndarray, opacity: float = 1.0,
                  cam: dict | None = None, size=SCREEN, order: int = 0, overrides: dict | None = None) -> list[Tri]:
    clump = scene.clumps.get(clump_name)
    if clump is None:
        return []
    mats = scene.clump_matrices(clump, root, overrides)
    tris: list[Tri] = []
    model_refs = [m for m in clump.models if m]
    for g in clump.groups:  # model groups (LOD/variants) add more models
        model_refs += [m for m in g if m and m not in model_refs]
    for k, mref in enumerate(model_refs):
        model = scene.models.get((mref[1], mref[2]))
        if model is None:
            continue
        world = mats[model.coord_index] if 0 <= model.coord_index < len(mats) else root
        mat = scene.materials.get((model.materials[0][1], model.materials[0][2])) if model.materials and model.materials[0] else None
        tex = None
        if mat and mat.textures and mat.textures[0]:
            tex = scene.textures.get(mat.textures[0][1])
        for _g, meshes in model.groups:
            for mesh in meshes:
                pts = [world @ np.array([*p, 1.0]) for p in mesh.positions]
                scr = [_project(p, cam, size) for p in pts]
                # NUD dst factor: 1 = alpha blend (backgrounds, _sdw shadows), 2 = additive (*_eff glows)
                additive = mesh.dst_factor == 2 and mesh.src_factor not in (0,)
                for a, b, c in mesh.triangles:
                    if max(a, b, c) >= len(scr):
                        continue
                    col = tuple(int(sum(ch) / 3) for ch in zip(mesh.colors[a], mesh.colors[b], mesh.colors[c]))
                    col = (*col[:3], int(col[3] * opacity))
                    z = (scr[a][2] + scr[b][2] + scr[c][2]) / 3 - mesh.z_offset * 1e-3
                    tris.append(Tri(z, order + k, [scr[a][:2], scr[b][:2], scr[c][:2]],
                                    [mesh.uvs[a], mesh.uvs[b], mesh.uvs[c]], tex, col, additive,
                                    f"{clump_name}/{model.name}"))
    return tris


def draw(tris: list[Tri], size=SCREEN, background=(0, 0, 0, 0)) -> Image.Image:
    canvas = Image.new("RGBA", size, background)
    # painter's order: far (larger z, camera looks +z) first, then authoring order.
    # Consecutive triangles of one model go into a model layer by paste (replace), then that layer is blended
    # once: blending each triangle would blend a quad's shared diagonal twice and leave a visible seam.
    # Parts of one clump that lie in the same depth layer (a 9-slice frame's corners/edges/centre) share a layer too:
    # their touching edge pixels would otherwise be blended twice. Decorations in another depth layer blend on top.
    zs: dict = {}
    for t in tris:  # one depth per model, so a model's triangles stay together
        zs.setdefault((t.label, t.order), []).append(t.z)
    mz = {k: round(sum(v) / len(v), 3) for k, v in zs.items()}

    def key(t):
        return (t.label.split("/")[0], mz[(t.label, t.order)], t.additive, t.order // 100)
    group: list[Tri] = []
    for t in sorted(tris, key=lambda t: (-mz[(t.label, t.order)], t.order, t.label)):
        if group and key(t) != key(group[0]):
            _draw_group(canvas, group)
            group = []
        group.append(t)
    if group:
        _draw_group(canvas, group)
    return canvas


def _draw_group(canvas: Image.Image, group: list[Tri]) -> None:
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    for t in group:
        _draw_tri(layer, t, paste=True)
    if group[0].additive:
        la = np.asarray(layer).astype(np.float32)
        ba = np.asarray(canvas).astype(np.float32)
        k = la[..., 3:4] / 255
        ba[..., :3] = np.minimum(ba[..., :3] + la[..., :3] * k, 255)
        ba[..., 3] = np.maximum(ba[..., 3], la[..., 3])
        canvas.paste(Image.fromarray(ba.astype(np.uint8)))
    else:
        canvas.alpha_composite(layer)


def _draw_tri(canvas: Image.Image, t: Tri, paste: bool = False) -> None:
    xs = [p[0] for p in t.screen]
    ys = [p[1] for p in t.screen]
    x0, y0 = max(int(math.floor(min(xs))), 0), max(int(math.floor(min(ys))), 0)
    x1, y1 = min(int(math.ceil(max(xs))) + 1, canvas.width), min(int(math.ceil(max(ys))) + 1, canvas.height)
    if x1 <= x0 or y1 <= y0:
        return
    w, h = x1 - x0, y1 - y0
    if t.tex is None:
        layer = Image.new("RGBA", (w, h), t.color)
    else:
        tw, th = t.tex.size
        src = [(u * tw, v * th) for u, v in t.uv]
        dst = [(x - x0, y - y0) for x, y in t.screen]
        m = _affine_from_tris(dst, src)
        if m is None:
            return
        layer = t.tex.transform((w, h), Image.AFFINE, m, resample=Image.BILINEAR)
        if t.color != (255, 255, 255, 255):
            r, g, b, a = layer.split()
            cr, cg, cb, ca = t.color
            layer = Image.merge("RGBA", (r.point(lambda v: v * cr // 255), g.point(lambda v: v * cg // 255),
                                         b.point(lambda v: v * cb // 255), a.point(lambda v: v * ca // 255)))
    mask = Image.new("L", (w, h), 0)
    # fill + outline: without the edge pixels the two triangles of a quad leave a visible diagonal seam
    ImageDraw.Draw(mask).polygon([(x - x0, y - y0) for x, y in t.screen], fill=255, outline=255)
    if paste:  # model layer: the triangle replaces what is under it (see draw)
        canvas.paste(layer, (x0, y0), mask)
        return
    a = layer.getchannel("A")
    layer.putalpha(Image.fromarray(np.minimum(np.asarray(a), np.asarray(mask))))
    if t.additive:
        base = canvas.crop((x0, y0, x1, y1))
        la = np.asarray(layer).astype(np.float32)
        ba = np.asarray(base).astype(np.float32)
        k = la[..., 3:4] / 255
        ba[..., :3] = np.minimum(ba[..., :3] + la[..., :3] * k, 255)
        ba[..., 3] = np.maximum(ba[..., 3], la[..., 3])
        canvas.paste(Image.fromarray(ba.astype(np.uint8)), (x0, y0))
    else:
        canvas.alpha_composite(layer, (x0, y0))


def _affine_from_tris(dst, src):
    """Matrix mapping output (dst) px -> texture (src) px, PIL AFFINE order."""
    a = np.array([[dst[0][0], dst[0][1], 1], [dst[1][0], dst[1][1], 1], [dst[2][0], dst[2][1], 1]], float)
    try:
        sx = np.linalg.solve(a, [s[0] for s in src])
        sy = np.linalg.solve(a, [s[1] for s in src])
    except np.linalg.LinAlgError:
        return None
    return (*sx, *sy)
