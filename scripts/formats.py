"""Read local geometry, assignments and transforms without extracting the archive."""

from pathlib import Path, PurePosixPath
from urllib.parse import unquote
from zipfile import ZipFile, ZIP_DEFLATED
from xml.sax.saxutils import quoteattr
from collections import Counter
from dataclasses import dataclass
import re, json
from defusedxml import ElementTree as ET
import numpy as np
import trimesh as tm
import manifold3d as md

MM = dict(micron=0.001, millimeter=1.0, centimeter=10.0, meter=1000.0, inch=25.4, foot=304.8)
CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
PALETA = ["#238788", "#E69A3B", "#545E83", "#D15344", "#85B663", "#B372A3"]
MAX_TRI = 2500000


def tag(k):
    return k.rsplit("}", 1)[-1]


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def kids(o, key):
    return (c for c in o if tag(c.tag) == key)


def child(o, key):
    return next(kids(o, key), None)


def ident(raw):
    a = np.eye(4)
    if raw:
        m = np.array(raw.split(), float)
        check(len(m) == 12 and np.isfinite(m).all(), "Invalid 3MF transform")
        a[:3] = m.reshape(4, 3).T
        check(abs(np.linalg.det(a[:3, :3])) > 1e-14, "Degenerate transform")
    return a


def to_mesh(m):
    g = m.to_mesh64()
    return tm.Trimesh(
        np.asarray(g.vert_properties)[:, :3], np.asarray(g.tri_verts, dtype=np.int64), process=False
    )


def solid(mesh):
    check(len(mesh.faces) and np.isfinite(mesh.vertices).all(), "Empty mesh or invalid coordinates")
    check(
        mesh.is_watertight and mesh.is_winding_consistent,
        "Invalid edges, open mesh or inconsistent normals. Repair a copy first.",
    )
    if mesh.volume < 0:
        mesh.invert()
    m = md.Manifold(
        md.Mesh64(
            np.ascontiguousarray(mesh.vertices, dtype=np.float64),
            np.ascontiguousarray(mesh.faces, dtype=np.uint64),
        )
    )
    check(m.status() == md.Error.NoError and m.volume() > 1e-7, "Could not produce a valid solid")
    return m


@dataclass
class Entrada:
    name: str
    malla: object
    etiquetas: list
    base: str
    pintadas: dict


def pintura(raw, tri):
    """TriangleSelector subdivisions. Retain the original triangle for geometric checks."""
    check(0 < len(raw) <= 65536 and re.fullmatch("[0-9a-fA-F]+", raw), "Unsupported paint encoding")
    codigo = [int(c, 16) for c in raw]

    def pop():
        check(codigo, "Incomplete paint data")
        return codigo.pop()

    def leer(t, n):
        check(n < 30, "Too many paint levels")
        q = pop()
        s, r = q & 3, q >> 2
        if not s:
            if r == 3:
                ext = pop()
                check(ext < 15, "More than 17 painted extruders. Inspect in slicer.")
                r = 3 + ext
            yield r, np.asarray(t)
            return
        check(r < 3 and (s != 3 or not r), "Unknown subdivision code")
        a, b, c = np.roll(t, -r, axis=0)
        x, y, z = (a + b) / 2, (b + c) / 2, (c + a) / 2
        if s == 1:
            partes = [(a, b, y), (y, c, a)]
        elif s == 2:
            partes = [(a, x, z), (x, b, z), (b, c, z)]
        else:
            partes = [(a, x, z), (x, b, y), (y, c, z), (x, y, z)]
        for sub in reversed(partes):
            yield from leer(sub, n + 1)

    yield from leer(tri, 0)
    check(not codigo, "Trailing paint data. Verify the format in the original slicer.")


def cargar(path, assembled=False, scale=1.0):
    path = Path(path)
    check(0 < scale < 1e5, "Invalid scale")
    info = dict(source=path.name, scale=scale, warnings=[], blockers=[], colors={}, units="mm")
    if path.suffix.lower() == ".stl":
        check(path.stat().st_size < 400 * 1024**2, "File too large. Simplify a copy.")
        m = tm.load_mesh(path, file_type="stl", process=False)
        check(0 < len(m.faces) <= MAX_TRI, "Empty or oversized STL")
        m.merge_vertices(digits_vertex=7)
        m.apply_scale(scale)
        info["warnings"].append("Assuming millimeters for STL. Confirm a known dimension.")
        return [Entrada(path.stem, m, None, "uncolored", {})], info
    check(
        path.suffix.lower() == ".3mf",
        "Use 3MF or STL. Keep bodies, material assignments, scale and origin when converting",
    )
    out = []
    with ZipFile(path) as z:
        files = [f for f in z.infolist() if not f.is_dir()]
        check(
            len(files) < 4096 and sum(f.file_size for f in files) < 1500 * 1024**2, "Archive too large"
        )
        rutas = {f.filename.lower(): f for f in files}
        check(len(files) == len(rutas), "Duplicate paths in 3MF")

        def leer(p, limit=280):
            check(
                p in rutas and rutas[p].file_size <= limit * 1024**2 and not rutas[p].flag_bits & 1,
                "Missing, encrypted or oversized local resource",
            )
            return z.read(rutas[p])

        def xml(p, limite=280):
            return ET.fromstring(leer(p, limite), forbid_dtd=True)

        def ruta(s, base=""):
            p = unquote(s).replace("\\", "/")
            check(
                p and ":" not in p and ".." not in PurePosixPath(p).parts, "External or ambiguous path"
            )
            return str(
                (PurePosixPath(base).parent if not p.startswith("/") else PurePosixPath("."))
                / p.lstrip("/")
            ).lower()

        doc = "3d/3dmodel.model"
        if "_rels/.rels" in rutas:
            targets = [
                ruta(a.get("Target", ""))
                for a in xml("_rels/.rels", 3)
                if a.get("Type", "").endswith("/3dmodel")
            ]
            if targets:
                doc = targets[0]
        check(doc in rutas, "Missing 3MF model. Some G-code plates contain no geometry.")
        objetos, partes, asm, fil = {}, {}, {}, []
        if "metadata/model_settings.config" in rutas:
            config = xml("metadata/model_settings.config", 20)

            def metadatos(t):
                return {v.get("key"): v.get("value") for v in kids(t, "metadata")}

            for item in kids(config, "object"):
                k = item.get("id")
                objetos[k] = metadatos(item)
                for part in kids(item, "part"):
                    meta = metadatos(part)
                    if part.get("subtype", "normal_part") not in ("normal_part", "model_part", "0"):
                        info["blockers"].append(
                            "Negative parts or modifiers. Resolve their effect in the original slicer before exporting."
                        )
                    partes[(k, part.get("id"))] = meta
            for a in config.iter():
                if tag(a.tag) == "assemble_item" and a.get("transform"):
                    asm[(a.get("object_id"), a.get("instance_id", "0"))] = a.get("transform")
            if asm:
                info["warnings"].append(
                    "Stored assembly transforms found. Confirm the pose in the original viewer."
                )
        if "metadata/project_settings.config" in rutas:
            try:
                data = json.loads(leer("metadata/project_settings.config", 16))
                fil = data.get("filament_colour") or data.get("filament_color") or []
                if not isinstance(fil, list):
                    fil = []
            except (ValueError, AttributeError):
                info["warnings"].append("Unreadable slicer palette.")
        if "metadata/slic3r_pe_model.config" in rutas:
            info["blockers"].append("PrusaSlicer volume settings. Resolve face ranges before splitting.")
        if any("custom_gcode_per_layer" in p for p in rutas):
            info["warnings"].append(
                "Review layer color changes in the original slicer. This tool skips G-code."
            )

        def color(k, c):
            if c and re.fullmatch(r"#[a-fA-F0-9]{6}(?:[a-fA-F0-9]{2})?", str(c)):
                info["colors"][k] = c[:7].upper()
            return k

        def extr(i):
            return (
                color(f"filamento_{i}", fil[i - 1] if 0 < i <= len(fil) else None)
                if i > 0
                else "uncolored"
            )

        docs = {}

        def model(p):
            if p in docs:
                return docs[p]
            check(len(docs) < 256, "Too many external models")
            root = xml(p)
            unit = root.get("unit", "millimeter")
            check(unit in MM, "Unknown 3MF unit")
            resources = child(root, "resources")
            check(resources is not None, "Missing 3MF resources")
            obs, props = {}, {}
            for elem in resources:
                joint, idr = tag(elem.tag), elem.get("id")
                if joint == "object":
                    check(idr not in obs, "Duplicate object ID")
                    obs[idr] = elem
                if joint in ("basematerials", "colorgroup"):
                    for j, e in enumerate(elem):
                        name = e.get("name", "")[:70]
                        label = f"m{len(docs) + 1}_{idr}_{j}" + ("_" + name if name else "")
                        props[idr, str(j)] = color(label, e.get("displaycolor") or e.get("color"))
            docs[p] = (root, MM[unit], obs, props)
            return docs[p]

        main, mm, *_ = model(doc)
        info["unit_factor_mm"] = mm
        total = 0

        def recorrer(p, k, mat, top, stack):
            nonlocal total
            check(
                len(out) < 500 and len(stack) < 24 and (p, k) not in stack,
                "Cyclic or excessive hierarchy",
            )
            root, unidad, obs, props = model(p)
            check(unidad == mm and k in obs, "Check units and external references")
            obj = obs[k]
            if obj.get("type", "model") != "model":
                info["blockers"].append("Special object type. Confirm its role in the assembly.")
            comps = child(obj, "components")
            if comps is not None:
                for c in kids(comps, "component"):
                    dest = next((v for a, v in c.attrib.items() if tag(a) == "path"), None)
                    recorrer(
                        ruta(dest, p) if dest else p,
                        c.get("objectid"),
                        mat @ ident(c.get("transform")),
                        top,
                        stack + [(p, k)],
                    )
                return
            mesh = child(obj, "mesh")
            check(mesh is not None, "Object without mesh")
            vs = child(mesh, "vertices")
            tris = child(mesh, "triangles")
            check(vs is not None and tris is not None and len(vs) > 2, "Incomplete mesh")
            total += len(tris)
            check(total <= MAX_TRI and len(vs) <= MAX_TRI * 2, "Too many triangles for this reader")
            v = np.array([[a.get("x"), a.get("y"), a.get("z")] for a in vs], float)
            v = (v @ mat[:3, :3].T + mat[:3, 3]) * (mm * scale)
            check(np.isfinite(v).all(), "Invalid coordinates")
            meta = {**objetos.get(top, {}), **partes.get((top, k), {})}
            name = meta.get("name") or obj.get("name") or f"object_{top}_{k}"
            fallback = extr(int(meta.get("extruder") or 0))

            def prop(pid, index):
                if pid is None:
                    return fallback
                if (pid, index) not in props:
                    if "Unresolved texture, mixture or color property." not in info["blockers"]:
                        info["blockers"].append("Unresolved texture, mixture or color property.")
                    return "propiedad_pendiente"
                return props[(pid, index)]

            pid = obj.get("pid")
            index = obj.get("pindex", "0")
            base = prop(pid, index)
            labels, faces, paint = [], [], {}
            for i, t in enumerate(tris):
                f = tuple(int(t.attrib[key]) for key in ("v1", "v2", "v3"))
                check(min(f) >= 0 and max(f) < len(v), "Invalid vertex index")
                faces.append(f)
                pi = t.get("p1", index)
                lab = prop(t.get("pid", pid), pi)
                if t.get("p2", pi) != pi or t.get("p3", pi) != pi:
                    if "Per-vertex gradient." not in info["blockers"]:
                        info["blockers"].append("Per-vertex gradient.")
                raw = next(
                    (b for a, b in t.attrib.items() if tag(a) in ("paint_color", "mmu_segmentation")),
                    None,
                )
                if raw:
                    try:
                        zonas = [(extr(u) if u else lab, sub) for u, sub in pintura(raw, v[list(f)])]
                        lab = zonas[0][0]
                        if len(set(c for c, _ in zonas)) > 1:
                            paint[i] = zonas
                    except ValueError as ex:
                        if str(ex) not in info["blockers"]:
                            info["blockers"].append(str(ex))
                labels.append(lab)
            check(faces, "Missing faces")
            f = np.array(faces, dtype=np.int64)
            if np.linalg.det(mat[:3, :3]) < 0:
                f = f[:, ::-1]
                paint = {i: [(c, t[::-1]) for c, t in zonas] for i, zonas in paint.items()}
            m = tm.Trimesh(v, f, process=False)
            m.remove_unreferenced_vertices()
            out.append(Entrada(str(name)[:110], m, labels, base, paint))

        build = child(main, "build")
        check(build is not None, "Missing 3MF build")
        cuenta = Counter()
        for i in kids(build, "item"):
            key = i.get("objectid")
            pareja = (key, str(cuenta[key]))
            cuenta[key] += 1
            if i.get("printable", "1").lower() in ("0", "false"):
                info["warnings"].append(f"Skipping non-printable object {key}")
                continue
            if assembled:
                check(pareja in asm, "Missing assembly transform. Cannot mix poses.")
            dest = next((v for a, v in i.attrib.items() if tag(a) == "path"), None)
            recorrer(
                ruta(dest, doc) if dest else doc,
                key,
                ident(asm[pareja] if assembled else i.get("transform")),
                key,
                [],
            )
        check(out, "No printable geometry")
    info["position"] = "assembled" if assembled else "build"
    return out, info


def guardar_3mf(path, items):
    """Reference assembly with shared coordinates and base materials."""
    colors = list(dict.fromkeys(color for name, m, color in items))
    with ZipFile(path, "x", compression=ZIP_DEFLATED, compresslevel=5) as z:
        z.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>',
        )
        z.writestr(
            "_rels/.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>',
        )
        with z.open("3D/3dmodel.model", "w") as stream:

            def write(s):
                stream.write(s.encode("utf-8"))

            write(
                f'<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xml:lang="en" xmlns="{CORE}"><resources><basematerials id="1">'
            )
            for i, c in enumerate(colors):
                write(f'<base name="Color {i + 1}" displaycolor="{c}"/>')
            write("</basematerials>")
            for i, (name, m, c) in enumerate(items, 2):
                write(
                    f'<object id="{i}" type="model" name={quoteattr(name)} pid="1" pindex="{colors.index(c)}"><mesh><vertices>'
                )
                for x, y, z1 in m.vertices:
                    write(f'<vertex x="{x:.12g}" y="{y:.12g}" z="{z1:.12g}"/>')
                write("</vertices><triangles>")
                for a, b, d in m.faces:
                    write(f'<triangle v1="{a}" v2="{b}" v3="{d}"/>')
                write("</triangles></mesh></object>")
            k = len(items) + 2
            write(f'<object id="{k}" type="model" name="Assembly"><components>')
            for i in range(2, k):
                write(f'<component objectid="{i}"/>')
            write(f'</components></object></resources><build><item objectid="{k}"/></build></model>')
    import lib3mf

    w = lib3mf.get_wrapper()
    model = w.CreateModel()
    reader = model.QueryReader("3mf")
    reader.SetStrictModeActive(True)
    reader.ReadFromFile(str(path.resolve()))
    it = model.GetMeshObjects()
    check(it.Count() == len(items), "Incomplete 3MF reload")
    while it.MoveNext():
        check(it.GetCurrentMeshObject().IsManifoldAndOriented(), "Open body in exported 3MF")
    return reader.GetWarningCount()
