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
    return rxm @ rym @ rzm  # X applied last: nnp_window00_sotowakushadow (-180, 0, -90) lands bottom-right, as live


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
        elif kind == "quat":  # 3ds Max quaternions turn the other way: conjugate (kibaku_fuda: rest euler -90, key +90)
            out["rot"] = quat_matrix(-v[0], -v[1], -v[2], v[3])
        elif kind == "quat16":
            out["rot"] = quat_matrix(*(c / 16384 for c in v))
        elif kind == "scale16":
            out["scale"] = [c / 4096 for c in v]
        elif kind == "opacity16":
            out["opacity"] = min(1.0, (v[0] & 0xFFFF) / 32767)  # unsigned: fude*_eff_loop peaks at 0x8000 (= 1.0)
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

    def anm_object(self, anm_name: str, frame: float = 0) -> list[tuple[str, set, dict, dict]]:
        """What a CC2 anm instance draws: [(clump, model names, bone locals, bone opacity)] per referenced clump.

        S2 UI objects (ccUi* with an anm name, e.g. xcmn_index_exp, xcmn_arrow_b) are an anm that poses a subset of
        a shared clump's models; drawing the whole clump would show every variant at once."""
        anm = self.anms[anm_name]
        loc = self.bone_locals(anm_name, frame)
        op = {}
        for e in anm["entries"]:
            if e["format"] == 1 and e["target"] and e["target"][0] != "other":
                v = float(entry_state(e, frame).get("opacity", 1.0))
                ref = e["target"][1]
                # keyed by coord chunk: two coords can share a display name (xcmn_index: hed02 and hed07)
                op[ref[2] if ref else e["target"][0]] = v if v >= 0 else 1.0  # -1 = no opacity track on this bone
        out = []
        for c in anm.get("clumps", []):
            name = c["clump"][1][2]
            # anm bone names are the coord's display name; map them to the clump's coord chunk names
            loc_c, op_c = {}, {}
            for (_disp, ref) in c["bones"]:
                if ref and ref[0] == "nuccChunkCoord":
                    if ref[2] in loc:
                        loc_c[ref[2]] = loc[ref[2]]
                    if ref[2] in op:
                        op_c[ref[2]] = op[ref[2]]
            # the anm can re-parent bones (coord_parents): xcmn_index hangs the sun ring hed02 under the disc hed00,
            # so the ring follows the disc and sits 4 units in front of it. Fold such parents into the child local.
            cl = self.clumps.get(name)
            if cl is not None:
                ci = anm.get("clumps", []).index(c)
                names = [ref[2] if ref and ref[0] == "nuccChunkCoord" else None for (_d, ref) in c["bones"]]
                idx = {r[2]: i for i, r in enumerate(cl.coords) if r}
                links = {cb: pb for pc, pb, cc, cb in anm.get("parents", []) if pc == cc == ci}

                def fold(b, depth=0):
                    child, pb = names[b] if b < len(names) else None, links.get(b)
                    par = names[pb] if pb is not None and pb < len(names) else None
                    if child is None or par is None or depth > 32 or child not in idx or par not in idx:
                        return
                    if cl.parents[idx[child]] == idx[par] or par not in loc_c:
                        return
                    fold(pb, depth + 1)
                    links.pop(b)
                    loc_c[child] = loc_c[par] @ loc_c.get(child, self.coord_local(cl.coords[idx[child]]))
                    op_c[child] = op_c.get(child, 1.0) * op_c.get(par, 1.0)
                for b in list(links):
                    if b in links:
                        fold(b)
            out.append((name, {m[1][2] for m in c["models"] if m and m[1]}, loc_c, op_c))
        return out

    def bone_locals(self, anm_name: str, frame: float = 0) -> dict[str, np.ndarray]:
        """Coord chunk name -> animated local matrix (anm coord entries), for posing a clump's own bones."""
        out: dict = {}
        for e in self.anms.get(anm_name, {}).get("entries", []):
            if e["format"] != 1 or not e["target"] or e["target"][0] == "other":
                continue
            st = entry_state(e, frame)
            ref = e["target"][1]
            co = self.coords.get((ref[1], ref[2])) if ref else None
            pos = st.get("pos", co.pos if co else (0, 0, 0))
            rot = st.get("rot", euler_matrix(*co.rot) if co else np.eye(3))
            scl = st.get("scale", co.scale if co else (1, 1, 1))
            out[ref[2] if ref else e["target"][0]] = trs(pos, rot, scl)
        return out

    def material_state(self, anm_name: str, frame: float = 0) -> dict:
        """Material name -> (u offset, v offset, RGBA multiplier) from an anm's material entries (format 4).

        The 18 curves are float tracks; 0/1 move the UV (S2 face icons, chapter titles and ranks are atlases
        stepped by these), 8..11 are a colour multiplier. The others stay at their rest values in the S2 UI.
        """
        out: dict = {}
        for e in self.anms.get(anm_name, {}).get("entries", []):
            if e["format"] != 4 or not e["target"]:
                continue
            v = [(_sample(cv, frame) or [0.0])[0] for cv in e["curves"]]
            if len(v) >= 12:
                out[e["target"][0]] = (v[0], v[1], tuple(v[8:12]))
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
    vcols: list | None = None  # per-vertex RGBA (0-255) when they differ: interpolated across the triangle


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
                  cam: dict | None = None, size=SCREEN, order: int = 0, overrides: dict | None = None,
                  mat_anim: dict | None = None, only_models: set | None = None,
                  bone_opacity: dict | None = None, model_opacity: dict | None = None) -> list[Tri]:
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
        if model is None or (only_models is not None and mref[2] not in only_models):
            continue
        world = mats[model.coord_index] if 0 <= model.coord_index < len(mats) else root
        bone = clump.coords[model.coord_index] if 0 <= model.coord_index < len(clump.coords) else None
        m_op = opacity * ((bone_opacity or {}).get(bone[2], 1.0) if bone else 1.0)
        m_op *= (model_opacity or {}).get(mref[2], 1.0)
        mat = scene.materials.get((model.materials[0][1], model.materials[0][2])) if model.materials and model.materials[0] else None
        tex = None
        if mat and mat.textures and mat.textures[0]:
            tex = scene.textures.get(mat.textures[0][1])
        du, dv, tint = 0.0, 0.0, (1.0, 1.0, 1.0, 1.0)
        if mat_anim and mat and mat.name in mat_anim:  # material anm state (UV offset, colour) at a frame
            du, dv, tint = mat_anim[mat.name]
        for _g, meshes in model.groups:
            for mesh in meshes:
                pts = [world @ np.array([*p, 1.0]) for p in mesh.positions]
                scr = [_project(p, cam, size) for p in pts]
                # NUD dst factor: 1 = alpha blend (backgrounds, _sdw shadows), 2 = additive (*_eff glows)
                additive = mesh.dst_factor == 2 and mesh.src_factor not in (0,)
                for a, b, c in mesh.triangles:
                    if max(a, b, c) >= len(scr):
                        continue
                    vc = [(*(int(v * t) for v, t in zip(mesh.colors[i][:3], tint[:3])), int(mesh.colors[i][3] * m_op * tint[3]))
                          for i in (a, b, c)]
                    col = tuple(int(sum(ch) / 3) for ch in zip(*vc))
                    z = (scr[a][2] + scr[b][2] + scr[c][2]) / 3 - mesh.z_offset * 1e-3
                    tris.append(Tri(z, order + k, [scr[a][:2], scr[b][:2], scr[c][:2]],
                                    [(mesh.uvs[i][0] + du, mesh.uvs[i][1] + dv) for i in (a, b, c)], tex, col, additive,
                                    f"{clump_name}/{model.name}", vc if len(set(vc)) > 1 else None))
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


def _gouraud(layer: Image.Image, t: "Tri", x0: int, y0: int, w: int, h: int) -> Image.Image:
    """Multiply a triangle's layer by its vertex colours interpolated per pixel (barycentric)."""
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32) + 0.5
    (ax, ay), (bx, by), (qx, qy) = [(x - x0, y - y0) for x, y in t.screen]
    den = (by - qy) * (ax - qx) + (qx - bx) * (ay - qy)
    if abs(den) < 1e-9:
        return layer
    w0 = ((by - qy) * (xs - qx) + (qx - bx) * (ys - qy)) / den
    w1 = ((qy - ay) * (xs - qx) + (ax - qx) * (ys - qy)) / den
    vc = np.array(t.vcols, np.float32) / 255
    mul = np.clip(w0[..., None] * vc[0] + w1[..., None] * vc[1] + (1 - w0 - w1)[..., None] * vc[2], 0, 1)
    return Image.fromarray((np.asarray(layer).astype(np.float32) * mul).astype(np.uint8), "RGBA")


def _draw_tri(canvas: Image.Image, t: Tri, paste: bool = False) -> None:
    xs = [p[0] for p in t.screen]
    ys = [p[1] for p in t.screen]
    x0, y0 = max(int(math.floor(min(xs))), 0), max(int(math.floor(min(ys))), 0)
    x1, y1 = min(int(math.ceil(max(xs))) + 1, canvas.width), min(int(math.ceil(max(ys))) + 1, canvas.height)
    if x1 <= x0 or y1 <= y0:
        return
    w, h = x1 - x0, y1 - y0
    if t.tex is None:
        layer = Image.new("RGBA", (w, h), (255, 255, 255, 255) if t.vcols else t.color)
        if t.vcols:
            layer = _gouraud(layer, t, x0, y0, w, h)
    else:
        tw, th = t.tex.size
        # sample through a wrapped border, like the GPU's repeat addressing: at a UV edge (0 or 1) PIL would
        # blend with transparency outside the image (S3 timeline paper: a seam every 320 px tile)
        src = [(u * tw + _WRAP_PAD, v * th + _WRAP_PAD) for u, v in t.uv]
        dst = [(x - x0, y - y0) for x, y in t.screen]
        m = _affine_from_tris(dst, src)
        if m is None:
            return
        layer = _wrap_padded(t.tex).transform((w, h), Image.AFFINE, m, resample=Image.BILINEAR)
        if t.vcols:  # Gouraud: vertex colours vary (gradient bars, tinted plates)
            layer = _gouraud(layer, t, x0, y0, w, h)
        elif t.color != (255, 255, 255, 255):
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


_WRAP_PAD = 2
_wrap_cache: dict = {}


def _wrap_padded(tex: Image.Image) -> Image.Image:
    """tex with a _WRAP_PAD-texel border copied from the opposite edges (cached per texture)."""
    hit = _wrap_cache.get(id(tex))
    if hit is None or hit[0] is not tex:
        arr = np.pad(np.asarray(tex.convert("RGBA")), ((_WRAP_PAD, _WRAP_PAD), (_WRAP_PAD, _WRAP_PAD), (0, 0)), mode="wrap")
        hit = _wrap_cache[id(tex)] = (tex, Image.fromarray(arr, "RGBA"))
    return hit[1]


def _affine_from_tris(dst, src):
    """Matrix mapping output (dst) px -> texture (src) px, PIL AFFINE order."""
    a = np.array([[dst[0][0], dst[0][1], 1], [dst[1][0], dst[1][1], 1], [dst[2][0], dst[2][1], 1]], float)
    try:
        sx = np.linalg.solve(a, [s[0] for s in src])
        sy = np.linalg.solve(a, [s[1] for s in src])
    except np.linalg.LinAlgError:
        return None
    return (*sx, *sy)
