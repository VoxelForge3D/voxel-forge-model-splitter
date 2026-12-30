"""Split local STL or 3MF geometry into printable parts and check their assembly."""

from pathlib import Path
from itertools import combinations
from collections import Counter
import argparse, tempfile, json, sys
import numpy as np
import trimesh as tm
import manifold3d as md
from formats import cargar, check, guardar_3mf, to_mesh, solid, PALETA
from joints import clasificar, automatico, dividir_planos, contacto, buscar, colocar, inter, ok


def inventario(entradas):
    out = []
    for e in entradas:
        m = e.malla
        colors = Counter(e.etiquetas) if e.etiquetas else Counter({e.base: len(m.faces)})
        for i, zonas in e.pintadas.items():
            colors[e.etiquetas[i]] -= 1
            colors.update(c for c, t in zonas)
        out.append(
            dict(
                name=e.name,
                triangles=len(m.faces),
                closed=bool(m.is_watertight),
                consistent_normals=bool(m.is_winding_consistent),
                bounds_mm=m.bounds.tolist(),
                size_mm=m.extents.tolist(),
                face_counts=dict(colors),
                subdivided_faces=len(e.pintadas),
            )
        )
    return out


def unir(p, opt, inf):
    iniciales = [x.cuerpo for x in p]
    extras = []
    for i, j in combinations(range(len(p)), 2):
        a, b = iniciales[i], iniciales[j]
        if opt.joint == "none" or (
            inf["inlays"] and any(p[k].name.endswith(" · inlay") for k in (i, j))
        ):
            continue
        par = contacto(a, b)
        if par is None:
            if a.min_gap(b, 0.08) < 0.0001:
                inf["pending"].append(
                    f"P{i + 1:02} and P{j + 1:02} touch without a separable planar joint. Check existing fit or model a custom key."
                )
            continue
        r, z = par
        pts = buscar(p[i].cuerpo, p[j].cuerpo, r, z, opt)
        if not pts and opt.joint == "integrated":
            par = contacto(b, a)
            if par:
                i, j = j, i
                r, z = par
                pts = buscar(p[i].cuerpo, p[j].cuerpo, r, z, opt)
        check(
            pts,
            f"P{i + 1:02} and P{j + 1:02} lack clearance for keys. Move the cut or design the joint in CAD.",
        )
        if len(pts) < opt.count:
            inf["warnings"].append(
                f"P{i + 1:02} and P{j + 1:02} fit {len(pts)} of {opt.count} keys. Verify stability and torque."
            )
        a, b, llaves, data = colocar(p[i].cuerpo, p[j].cuerpo, r, pts, opt)
        ids = [len(p) + len(extras) + k + 1 for k in range(len(llaves))]
        inf["joints"].append(
            dict(side_A=i + 1, side_B=j + 1, joint=opt.joint, common_area=z.area, keys=data, pins=ids)
        )
        extras.extend(llaves)
        p[i].cuerpo, p[j].cuerpo = a, b
    p.extend(extras)
    if not inf["joints"] and not inf["inlays"] and opt.joint != "none":
        inf["pending"].append(
            "No verified planar contacts. Check plate layout, existing joints and separate objects."
        )
    return p


def orientar(m, bed, entradas=()):
    norm = m.face_normals
    area = m.area_faces
    dirs = np.vstack([np.eye(3), -np.eye(3), norm[np.argsort(-area)[:10]]])
    dirs = np.unique(dirs.round(7), axis=0)
    options = []
    for normal in dirs:
        if np.linalg.norm(normal) < 0.99:
            continue
        normal = normal / np.linalg.norm(normal)
        z = m.vertices @ normal
        piso = (z.max() - z)[m.faces].max(axis=1) < 0.00008
        base = area[piso].sum()
        if base < 1e-5:
            continue
        voladizo = area[(~piso) & ((norm @ normal) > 0.70711)].sum()
        mat = tm.geometry.align_vectors(normal, [0, 0, -1])
        v = m.vertices @ mat[:3, :3].T
        ext = np.ptp(v, axis=0)
        if not np.all(ext <= bed) and np.all(ext[[1, 0, 2]] <= bed):
            rot = np.array([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
            mat[:3, :3] = rot @ mat[:3, :3]
            v = v @ rot.T
            ext = np.ptp(v, axis=0)
        mat[:3, 3] = -v.min(axis=0)
        score = voladizo - 0.15 * base + 0.012 * ext[2] ** 2 + 8 * ext[2] / np.sqrt(base)
        for out, diameter in entradas:
            score += max(0.0, float(normal @ out)) * (diameter + 1.0) ** 2
        options.append((not np.all(ext <= bed), score, mat, base, voladizo, normal))
    if not options:
        raise ValueError("No flat bed surface. Choose the orientation in the slicer.")
    fuera, _, mat, base, vol, n = min(options, key=lambda x: x[:2])
    return m.copy().apply_transform(mat), dict(
        fits=not fuera,
        bed_normal=n.tolist(),
        assembly_to_stl=mat.tolist(),
        flat_base_mm2=float(base),
        downward_mm2=float(vol),
    )


def exportar(p, out, opt, inf, fuentes):
    volumen0 = sum(m.volume() for m in fuentes)
    final = []
    materiales = {}
    ensamblaje = []
    inf["parts"] = []
    (out / "STL").mkdir()
    for i, t in enumerate(p, 1):
        m = ok(t.cuerpo.simplify(1e-6))
        mesh = to_mesh(m)
        check(
            mesh.is_volume and len(m.decompose()) == 1,
            f"P{i:02} has multiple bodies, cavities or defects. Review before printing.",
        )
        final.append(m)
        color = inf["colors"].get(t.color)
        if not color:
            color = materiales.setdefault(t.color, PALETA[len(materiales) % len(PALETA)])
        est = f"P{i:02}"
        ensamblaje.append((est, mesh, color))
        entradas = []
        for junta in inf["joints"]:
            for llave in junta["keys"]:
                axis = np.asarray(llave["axis"])
                if junta["side_B"] == i:
                    entradas.append((-axis, llave["diameter"]))
                if junta["side_A"] == i and junta["pins"]:
                    entradas.append((axis, llave["diameter"]))
        orientada, pose = orientar(mesh, np.array(opt.bed), entradas)
        if not pose["fits"]:
            inf["pending"].append(f"{est} exceeds the usable bed. Cut again or reorient.")
        ruta = out / "STL" / (est + ".stl")
        orientada.export(ruta)
        m2 = tm.load_mesh(ruta, process=True)
        check(
            m2.is_volume
            and np.allclose(m2.extents, orientada.extents, atol=0.0002, rtol=1e-6)
            and abs(m2.volume - m.volume()) < max(0.002, m.volume() * 1e-5),
            f"STL reload failed for {est}. Check scale and degenerate faces.",
        )
        inf["parts"].append(
            dict(
                id=est,
                name=t.name,
                assignment=t.color,
                preview_color=color,
                reference_color=t.color in inf["colors"],
                file=f"STL/{est}.stl",
                volume_mm3=m.volume(),
                print_size_mm=orientada.extents.tolist(),
                **pose,
            )
        )
    maximo = 0.0
    for i, j in combinations(range(len(final)), 2):
        a, b = final[i], final[j]
        v = inter(a, b)
        maximo = max(maximo, v)
        check(
            v < max(1e-5, 1e-9 * min(a.volume(), b.volume())),
            f"Interference between P{i + 1:02} and P{j + 1:02} ({v:.6g} mm³). Check assembly.",
        )
    final_vol = sum(q.volume() for q in final)
    ref = md.Manifold.batch_boolean(fuentes, md.OpType.Add)
    ok(ref)
    adiciones = 0.0
    for q in final:
        exceso = q - ref
        check(exceso.status() == md.Error.NoError, "Could not verify the assembly envelope")
        adiciones += abs(exceso.volume())
    check(adiciones < max(0.001, volumen0 * 1e-7), "A key or face projects beyond the original assembly")
    check(volumen0 - final_vol >= -max(0.001, volumen0 * 1e-7), "Unexpected assembly volume increase")
    inf["verification"] = dict(
        max_overlap_mm3=maximo,
        original_volume_mm3=volumen0,
        final_volume_mm3=final_vol,
        removed_volume_mm3=volumen0 - final_vol,
        outside_mm3=adiciones,
        physical_validation=False,
    )
    inf["verification"]["lib3mf_warnings"] = guardar_3mf(out / "assembly.3mf", ensamblaje)
    if materiales:
        inf["warnings"].append("Unassigned colors are illustrative. Each STL stores one uncolored part.")
    if len(inf["joints"]) > 1:
        inf["warnings"].append("Verify assembly order and insertion paths before printing.")
    inf["warnings"].append(
        "Compare the proposed orientation in the slicer. Check strength, finish, fits and assembly access."
    )
    guia = [
        "# Assembly FDM",
        "",
        "Open assembly.3mf for reference. Slice individual STLs. Dimensions in mm. Dry-fit before gluing.",
        "",
    ]
    for q in inf["parts"]:
        lab = q["assignment"].replace("\n", " ").replace("\r", " ")
        color = q["preview_color"] + ("" if q["reference_color"] else " illustrative")
        cara = " / ".join(f"{v:+.2f}" for v in q["bed_normal"])
        guia.append(
            f"- {q['id']} · {color} · {lab} · "
            + " × ".join(f"{v:.2f}" for v in q["print_size_mm"])
            + f" mm. Assembly XYZ normal facing the bed ({cara}). Review the exported print pose."
        )
    for u in inf["joints"]:
        texto = (
            "Align the D flat. Slide the parts together gently."
            if not u["pins"]
            else "Fit the pins first "
            + ", ".join(f"P{k:02}" for k in u["pins"])
            + " and bring the parts together."
        )
        if not u["pins"]:
            texto = f"P{u['side_A']:02} carries the keys and P{u['side_B']:02} the sockets. " + texto
        guia += ["", f"### P{u['side_A']:02} with P{u['side_B']:02}", "", texto]
        for enc in u["keys"]:
            guia.append(
                f"- Profile {enc['profile']} · Ø {enc['diameter']:.2f} · engagement {enc['length_per_side']:.2f} · clearance per side {enc['clearance_per_side']:.2f} · end gap {enc['end_gap']:.2f} mm."
            )
    for ins in inf["inlays"]:
        guia += [
            "",
            f"Insert depth {ins['depth']:g} mm with clearance per side of {ins['side_clearance']:g} mm. Seat flush with the original face.",
        ]
    guia += ["", "## Checks before printing", ""] + [
        "- " + texto for texto in inf["pending"] + inf["warnings"]
    ]
    (out / "ASSEMBLY.txt").write_text(
        "\n".join(guia).replace("### ", "").replace("## ", "").replace("# Assembly", "Assembly") + "\n",
        encoding="utf-8",
    )
    (out / "revision.json").write_text(
        json.dumps(inf, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--mode", choices=["auto", "colors", "bodies", "inspect"], default="auto")
    parser.add_argument(
        "--assembled",
        action="store_true",
        help="Prefer stored assemble_item coordinates over plate layout",
    )
    parser.add_argument("--scale", type=float, default=1.0)
    parser.add_argument(
        "--plane",
        type=float,
        nargs=4,
        action="append",
        metavar=("NX", "NY", "NZ", "D"),
        help="Normal and signed offset from origin in mm. Repeatable.",
    )
    parser.add_argument("--bed", type=float, nargs=3, help="Usable XYZ space per part in mm")
    parser.add_argument("--joint", choices=["integrated", "loose", "none"], default="integrated")
    parser.add_argument("--count", type=int, choices=[1, 2, 3, 4], default=2)
    for clave, defecto in [
        ("diameter", None),
        ("length", None),
        ("clearance", None),
        ("gap", 0.35),
        ("wall", 1.3),
        ("line", None),
        ("inlay", 1.6),
    ]:
        parser.add_argument("--" + clave, type=float, default=defecto)
    parser.add_argument(
        "--profile", help="Profile name or JSON path. Supplies usable bed, line width and clearance"
    )
    opt = parser.parse_args()
    settings = None
    if opt.profile:
        from profiles import load_profile

        settings = load_profile(opt.profile)
        opt.profile = settings["name"]
        if opt.bed is not None:
            parser.error("Use either --bed or --profile")
        opt.bed = settings["usable_mm"]
        if opt.line is None:
            opt.line = settings["line_width_mm"]
        if opt.clearance is None:
            opt.clearance = settings["clearance_per_side_mm"]
    if opt.bed is None and opt.mode != "inspect":
        parser.error("Specify --profile or --bed X Y Z in mm")
    if opt.line is None:
        opt.line = 0.42
    if opt.clearance is None:
        opt.clearance = 0.20
    for v in [
        opt.diameter,
        opt.length,
        opt.clearance,
        opt.wall,
        opt.line,
        opt.inlay,
        opt.gap,
        *(opt.bed or []),
    ]:
        check(v is None or 0.001 < v < 10000, "Use positive finite dimensions in mm")
    check(opt.length is None or opt.length >= 0.8, "Insufficient engagement")
    entradas, inf = cargar(opt.file, opt.assembled, opt.scale)
    inf["printer"] = settings
    inf["input"] = inventario(entradas)
    if opt.mode == "inspect":
        print(json.dumps(inf, ensure_ascii=False, indent=2))
        return
    check(not inf["blockers"], " ".join(inf["blockers"]))
    check(opt.out and not opt.out.exists(), "Use --out with a new revision folder")
    inf.update(joints=[], cuts=[], inlays=[], pending=[], options=vars(opt).copy())
    inf["options"].pop("out")
    inf["options"]["file"] = opt.file.name
    fuentes = [solid(e.malla.copy()) for e in entradas]
    parts = clasificar(entradas, opt, inf)
    if opt.plane:
        check(not inf["inlays"], "Cut the body first in CAD, avoiding inlay seats.")
        parts = dividir_planos(parts, opt.plane, inf)
    elif len(parts) == 1 and opt.mode == "auto":
        parts = automatico(parts[0], opt, inf)
    elif opt.mode == "colors":
        check(
            len(set(p.color for p in parts)) > 1,
            "No separable colors. Check the palette or use auto mode.",
        )
    check(len(parts) > 1, "One body found. Specify a cut to divide it.")
    check(len(parts) <= 80, "More than 80 parts. Work in subassemblies or group details.")
    parts = unir(parts, opt, inf)
    out = opt.out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        rev = Path(tmp) / "revision"
        rev.mkdir()
        exportar(parts, rev, opt, inf, fuentes)
        rev.rename(out)
    print(f"{len(parts)} STL · keyed joints {len(inf['joints'])} · inlays {len(inf['inlays'])} · {out}")
    if inf["pending"]:
        print(*inf["pending"], sep="\n")
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError) as exc:
        sys.exit(f"Review required. {exc}")
