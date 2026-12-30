"""Plane cuts, color inlays and keys using actual cross sections in mm."""

from dataclasses import dataclass
from collections import defaultdict
import numpy as np
import shapely as sh
from shapely.geometry import Point, box
import manifold3d as md
import trimesh as tm
from formats import check, to_mesh, solid


@dataclass
class Pieza:
    cuerpo: object
    color: str
    name: str


def ok(m):
    check(
        m.status() == md.Error.NoError and not m.is_empty() and m.volume() > 1e-6,
        "Empty or invalid result",
    )
    return m


def inter(a, b):
    r = a ^ b
    check(r.status() == md.Error.NoError, "Unresolved intersection")
    return abs(r.volume())


def matriz(n, h):
    """Local-to-global transform with Z normal to the plane."""
    n = np.asarray(n, float)
    check(np.isfinite(n).all() and np.linalg.norm(n) > 1e-10 and np.isfinite(h), "Invalid plane")
    n = n / np.linalg.norm(n)
    u = np.eye(3)[np.argmin(abs(n))]
    x = u - n * np.dot(u, n)
    x /= np.linalg.norm(x)
    r = np.eye(4)
    r[:3, :3] = np.array([x, np.cross(n, x), n]).T
    r[:3, 3] = h * n
    return r


def plane(tris):
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    n = n[np.argmax(np.linalg.norm(n, axis=1))]
    if np.linalg.norm(n) < 1e-10:
        return None
    n = n / np.linalg.norm(n)
    d = tris @ n
    if np.ptp(d) > 2e-5:
        return None
    return matriz(n, d.mean())


def region(tris, r):
    check(len(tris) > 0, "No shared planar area")
    uv = (tris - r[:3, 3]) @ r[:3, :2]
    union = sh.union_all(sh.polygons(uv), grid_size=1e-6)
    return sh.make_valid(union).buffer(0).simplify(1e-6)


def formas(p):
    return [q for q in sh.get_parts(p) if q.geom_type == "Polygon" and q.area > 1e-6]


def prisma(p, z0, z1, r):
    check(p.is_valid and p.area > 1e-6 and z1 > z0, "Invalid contour or depth")
    a = sh.orient_polygons(p)
    cuts = [np.array(ring.coords[:-1], dtype=float) for ring in [a.exterior, *a.interiors]]
    q = md.Manifold.extrude(md.CrossSection(cuts), float(z1 - z0)).translate((0, 0, z0))
    return ok(q.transform(r[:3]))


def comprobar_envolvente(cuerpo, env):
    dif = env - cuerpo
    check(dif.status() == md.Error.NoError, "Could not verify wall thickness")
    return abs(dif.volume()) < max(1e-6, 1e-8 * env.volume())


def limite_color(zonas):
    """Find a planar boundary between two regions without assuming an axis."""
    if len(zonas) != 2:
        return None
    (ca, a), (cb, b) = zonas.items()

    def vertices(t):
        return set(map(tuple, t.reshape(-1, 3).round(6)))

    comunes = np.array(list(vertices(a) & vertices(b)))
    if len(comunes) < 3:
        return None
    x = comunes.mean(0)
    _, s, m = np.linalg.svd(comunes - x, full_matrices=False)
    if s[1] < 1e-5:
        return None
    n = m[-1]
    if np.max(np.abs((comunes - x) @ n)) > 2e-5:
        return None
    if np.mean((a - x) @ n) > 0:
        n = -n
    da, db = (a - x) @ n, (b - x) @ n
    if da.max() > 2e-5 or db.min() < -2e-5 or da.min() > -0.1 or db.max() < 0.1:
        return None
    return ca, cb, n, float(x @ n)


def separar_color(m, zonas, name, preferido, opt, informe):
    if len(zonas) == 1:
        return [Pieza(m, next(iter(zonas)), name)]
    borde = limite_color(zonas)
    if borde:
        ca, cb, n, d = borde
        b, a = m.split_by_plane(n, d)
        informe["cuts"].append(dict(motivo="planar color boundary", normal=n.tolist(), distancia=d))
        return [Pieza(ok(a), ca, name), Pieza(ok(b), cb, name)]
    planos = {k: plane(v) for k, v in zonas.items()}
    principales = [k for k, p in planos.items() if p is None]
    check(
        len(principales) <= 1,
        "Several colors cross curved surfaces. Reconstruct the boundary in Blender or CAD with the color reference.",
    )
    base = (
        principales[0]
        if principales
        else preferido
        if preferido in zonas
        else max(zonas, key=lambda k: tm.triangles.area(zonas[k]).sum())
    )
    resto = m
    extras = []
    for lab, tris in zonas.items():
        if lab == base:
            continue
        r = planos[lab]
        check(r is not None, "Nonplanar region. Design a three-dimensional joint.")
        cont = region(tris, r)
        for isla in formas(cont):
            pieza = isla.buffer(-opt.clearance / 2, quad_segs=6)
            hueco = isla.buffer(opt.clearance / 2, quad_segs=6)
            check(
                pieza.geom_type == "Polygon"
                and not pieza.is_empty
                and len(pieza.interiors) == len(isla.interiors)
                and len(hueco.interiors) == len(isla.interiors)
                and pieza.buffer(-opt.line).area > 0,
                "Clearance would erase or break a detail. Check line width and contour.",
            )
            guard = hueco.buffer(opt.wall, quad_segs=5)
            cobertura = prisma(guard, -opt.inlay - opt.wall, -0.0001, r)
            check(
                comprobar_envolvente(resto, cobertura),
                "Inlay too close to an edge, cavity or other region. Change the seat or depth.",
            )
            check(
                inter(resto, prisma(hueco, 0.0001, 0.3, r)) < 1e-6,
                "Reversed face or obstructed inlay path",
            )
            insercion = prisma(pieza, -opt.inlay, 0, r)
            resto = ok(resto - prisma(hueco, -opt.inlay, 0.2, r))
            extras.append(Pieza(insercion, lab, name + " · inlay"))
            informe["inlays"].append(
                dict(
                    color=lab,
                    outward_normal=r[:3, 2].tolist(),
                    depth=opt.inlay,
                    side_clearance=opt.clearance,
                    area_visible=pieza.area,
                    encastre="flush contour and base",
                )
            )
    check(extras, "Unable to turn paint into inlays")
    return [Pieza(resto, base, name)] + extras


def clasificar(entradas, opt, inf):
    p = []
    for e in entradas:
        m = e.malla
        check(
            m.is_watertight and m.is_winding_consistent,
            "Open mesh or inconsistent normals. Repair a copy while preserving colors.",
        )
        grupos = tm.graph.connected_components(
            m.face_adjacency, nodes=np.arange(len(m.faces)), engine="scipy"
        )
        check(len(grupos) <= 120, "More than 120 islands. Review and group details before cutting.")
        for g in grupos:
            sub = m.submesh([g], append=True, repair=False)
            if sub.volume < 0 and len(grupos) > 1:
                raise ValueError("Internal shell or inverted body. Preserve cavities during repair.")
            invertido = sub.volume < 0
            cuerpo = solid(sub)
            if e.etiquetas is None:
                p.append(Pieza(cuerpo, e.base, e.name))
                continue
            etiquetas = {e.etiquetas[i] for i in g}
            if len(etiquetas) == 1 and not e.pintadas:
                p.append(Pieza(cuerpo, etiquetas.pop(), e.name))
                continue
            zonas = defaultdict(list)
            for i in g:
                if i in e.pintadas:
                    for c, t in e.pintadas[i]:
                        zonas[c].append(t)
                else:
                    zonas[e.etiquetas[i]].append(m.triangles[i])
            zonas = {k: np.array(v)[:, :: -1 if invertido else 1, :] for k, v in zonas.items()}
            p += separar_color(cuerpo, zonas, e.name, e.base, opt, inf)
    return p


def dividir_planos(p, planos, inf):
    for *n, h in planos:
        n = matriz(n, h)[:3, 2]
        nuevo = []
        cruza = False
        for pieza in p:
            m = pieza.cuerpo
            d = to_mesh(m).vertices @ n
            if d.min() + 1e-5 < h < d.max() - 1e-5:
                b, a = m.split_by_plane(n, h)
                nuevo.extend(Pieza(ok(x), pieza.color, pieza.name) for x in (a, b))
                cruza = True
            else:
                nuevo.append(pieza)
        check(cruza, "Plane misses every body. Use the signed distance from the common origin in mm.")
        inf["cuts"].append(dict(normal=n.tolist(), distancia=h, motivo="specified plane"))
        p = nuevo
    return p


def cara(m, n, h):
    z = m.vertices @ n
    p = np.all(abs(z[m.faces] - h) < 2e-5, axis=1)
    return m.triangles[p]


def contacto(a, b):
    ma, mb = to_mesh(a), to_mesh(b)
    if np.any(np.minimum(ma.bounds[1], mb.bounds[1]) < np.maximum(ma.bounds[0], mb.bounds[0]) - 2e-5):
        return None
    check(
        inter(a, b) < 1e-5,
        "Original solids overlap. Resolve precedence and negative volumes before splitting.",
    )
    dirs, ind = np.unique(ma.face_normals.round(9), axis=0, return_inverse=True)
    areas = np.bincount(ind.ravel(), weights=ma.area_faces)
    normales = np.vstack((np.eye(3), -np.eye(3), dirs[np.argsort(-areas)[:72]]))
    for n in normales:
        if np.linalg.norm(n) < 0.99:
            continue
        n = n / np.linalg.norm(n)
        h = (ma.vertices @ n).max()
        if abs((mb.vertices @ n).min() - h) > 1e-5:
            continue
        r = matriz(n, h)
        ta, tb = cara(ma, n, h), cara(mb, n, h)
        if not len(ta) or not len(tb):
            continue
        poly = region(ta, r).intersection(region(tb, r))
        if poly.area > 1e-4:
            return r, poly
    return None


def candidatos(poly, rad, otros):
    zona = poly.buffer(-rad, quad_segs=6)
    if zona.is_empty:
        return []
    x, y, X, Y = zona.bounds
    paso = max(0.55, (X - x) / 55, (Y - y) / 55)
    ix, iy = np.meshgrid(
        np.linspace(x, X, int((X - x) / paso) + 2), np.linspace(y, Y, int((Y - y) / paso) + 2)
    )
    pts = np.column_stack((ix.ravel(), iy.ravel()))
    pts = pts[sh.contains_xy(zona, *pts.T)]
    pts = np.vstack((pts, [f.representative_point().coords[0] for f in formas(zona)]))
    centro = np.asarray(poly.centroid.coords[0])
    dist = sh.distance(sh.points(pts), poly.boundary)
    pos = np.linalg.norm(pts - centro, axis=1)
    score = dist * 0.65 - abs(pos - 0.29 * max(X - x, Y - y)) * 1.12
    for o in otros:
        sep = np.linalg.norm(pts - o, axis=1)
        score += np.minimum(sep, 0.75 * max(X - x, Y - y)) * 0.75
        score[sep < 2 * rad] = -np.inf
    ids = np.argsort(-score, kind="stable")
    ids = ids[np.isfinite(score[ids])]
    if len(ids) > 48:
        ids = np.r_[ids[:20], ids[np.linspace(20, len(ids) - 1, 28, dtype=int)]]
    return pts[ids]


def buscar(a, b, r, poly, opt):
    puntos = []
    for i in range(opt.count):
        radios = [opt.diameter / 2] if opt.diameter else [2.0, 1.65, 1.4]
        found = False
        for radio in radios:
            if radio < 2 * opt.line:
                continue
            R = radio + opt.clearance + opt.wall
            if any(r0 > radio for _, r0, _ in puntos):
                R = max(r0 for _, r0, _ in puntos) + opt.clearance + opt.wall
            candidatos_xy = candidatos(poly, R + 0.03, [xy for xy, _, _ in puntos])
            for L in [opt.length] if opt.length else [4.0, 3.0, 2.2]:
                for xy in candidatos_xy:
                    p = Point(*xy).buffer(R * 1.002, quad_segs=16)
                    za = opt.wall + (L + opt.gap if opt.joint == "loose" else 0)
                    g1 = prisma(p, -za, -1e-4, r)
                    g2 = prisma(p, 1e-4, L + opt.gap + opt.wall, r)
                    if comprobar_envolvente(a, g1) and comprobar_envolvente(b, g2):
                        puntos.append((xy, radio, L))
                        found = True
                        break
                if found:
                    break
            if found:
                break
        if not found:
            break
    return puntos


def colocar(a, b, r, puntos, opt):
    extras = []
    data = []
    for i, (xy, rad, L) in enumerate(puntos):
        profile = Point(0, 0).buffer(rad, quad_segs=16)
        if i == 0:
            profile = profile.intersection(box(-2 * rad, -2 * rad, 0.55 * rad, 2 * rad))
        mat = r.copy()
        mat[:3, 3] += r[:3, :2] @ xy
        hueco = profile.buffer(opt.clearance, quad_segs=6)
        ch = min(0.38, rad * 0.2, L * 0.24)

        def punta(sign):
            base = prisma(profile, L - ch - 0.025, L - ch, matriz([0, 0, 1], 0))
            fin = prisma(profile.buffer(-ch), L - 0.025, L, matriz([0, 0, 1], 0))
            q = (base + fin).hull()
            if sign < 0:
                q = q.mirror([0, 0, 1])
            return q.transform(mat[:3])

        t = -(L - ch) if opt.joint == "loose" else -0.25
        pin = ok(prisma(profile, t, L - ch, mat) + punta(1))
        b = ok(b - prisma(hueco, -0.12, L + opt.gap, mat))
        if opt.joint == "loose":
            pin = ok(pin + punta(-1))
            a = ok(a - prisma(hueco, -L - opt.gap, 0.12, mat))
            extras.append(Pieza(pin, "pasador", "Loose pin"))
        else:
            a = ok(a + pin)
        data.append(
            dict(
                center_mm=mat[:3, 3].tolist(),
                axis=mat[:3, 2].tolist(),
                flat_toward=mat[:3, 0].tolist() if not i else None,
                profile="D" if not i else "round",
                diameter=2 * rad,
                length_per_side=L,
                chamfer=ch,
                clearance_per_side=opt.clearance,
                end_gap=opt.gap,
            )
        )
    return a, b, extras, data


def automatico(pieza, opt, inf):
    m = pieza.cuerpo
    v = to_mesh(m)
    propuestas = []
    secciones = [m.rotate([0, -90, 0]), m.rotate([90, 0, 0]), m]
    for i in np.argsort(-v.extents):
        n = np.eye(3)[i]
        for f in [0.5, 0.37, 0.63, 0.25, 0.75]:
            h = v.bounds[0, i] + f * v.extents[i]
            b, a = m.split_by_plane(n, float(h))
            if min(a.volume(), b.volume()) < 0.08 * m.volume():
                continue
            if len(a.decompose()) != 1 or len(b.decompose()) != 1:
                continue
            r = matriz(n, h)
            ca = cara(to_mesh(a), n, h)
            cb = cara(to_mesh(b), n, h)
            if not len(ca) or not len(cb):
                continue
            zona = region(ca, r).intersection(region(cb, r))
            if zona.area < 0.1:
                continue
            if (
                opt.joint != "none"
                and zona.buffer(
                    -max(2 * opt.line, (opt.diameter or 2.8) / 2) - opt.clearance - opt.wall
                ).is_empty
            ):
                continue
            lados = [np.array(x.bounding_box()[3:]) - x.bounding_box()[:3] for x in (a, b)]
            caja = max(max(np.sort(l) / np.sort(opt.bed)) for l in lados)
            colindantes = [
                secciones[i].slice(float(h + q)).area()
                for q in (-0.06 * v.extents[i], 0.06 * v.extents[i])
            ]
            cuello = zona.area / np.mean(colindantes) if colindantes and min(colindantes) > 0 else 1.0
            score = (
                8 * max(0, caja - 1)
                + 0.75 * caja
                + abs(f - 0.5) * 0.7
                + 0.28 * min(cuello, 2)
                + zona.area / max(m.surface_area(), 1)
            )
            propuestas.append((float(score), r, zona, a, b, int(i), float(h)))
    propuestas.sort(key=lambda p: p[0])
    inf["alternatives"] = [
        dict(axis="XYZ"[i], distancia=h, area_contacto=zona.area, indice=s)
        for s, _, zona, _, _, i, h in propuestas[:8]
    ]
    for s, r, zona, a, b, i, h in propuestas:
        if opt.joint == "none" or buscar(a, b, r, zona, opt):
            inf["cuts"].append(
                dict(
                    normal=r[:3, 2].tolist(),
                    distancia=h,
                    motivo="geometric candidate, check loads and visible faces",
                )
            )
            return [Pieza(q, pieza.color, pieza.name) for q in (a, b)]
    raise ValueError("No simple cut with sufficient walls. Move the plane or model a custom joint.")
