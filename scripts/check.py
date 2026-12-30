"""Detailed mesh inspection in mm using FreeCAD."""

import FreeCAD as App  # Load native modules first on Windows
import Mesh
import argparse
import json
import math
from pathlib import Path
import numpy as np


def rotation(angles):
    x, y, z = np.radians(angles)
    cx, cy, cz = np.cos([x, y, z])
    sx, sy, sz = np.sin([x, y, z])
    r = (
        np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
        @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
        @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    )
    return np.where(abs(r) < 1e-12, 0, r)


def inspect_mesh(f, expected_parts):
    mesh = Mesh.Mesh(str(f))
    points, faces = mesh.Topology
    if not faces:
        raise ValueError("Empty mesh")
    v = np.array(points, dtype=float)
    if not np.isfinite(v).all():
        raise ValueError("Non-finite coordinates")
    t = np.asarray(faces, dtype=np.int32)
    a, b, c = (v[t[:, k]] for k in range(3))
    n = np.cross(b - a, c - a)
    length = np.linalg.norm(n, axis=1)
    vol = float(np.einsum("ij,ij->", a - v.mean(axis=0), n) / 6)
    errors = {
        "open_or_not_solid": not mesh.isSolid(),
        "non_manifold": mesh.hasNonManifolds(),
        "inconsistent_normals": mesh.hasNonUniformOrientedFacets(),
        "self_intersection": mesh.hasSelfIntersections(),
        "degenerate_triangles": int((length < 1e-10).sum()),
        "nonpositive_volume": vol <= 0,
        "unexpected_components": mesh.countComponents() != expected_parts,
    }
    report = dict(
        triangles=len(t),
        shells=mesh.countComponents(),
        signed_volume_mm3=round(vol, 4),
        dimensions_mm=np.ptp(v, axis=0).round(5).tolist(),
        alerts=[k for k, x in errors.items() if x],
    )
    return report, v, t, n / np.maximum(length[:, None], 1e-20), length / 2


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stl", type=Path)
    p.add_argument(
        "--pose",
        action="append",
        nargs=3,
        type=float,
        metavar=("RX", "RY", "RZ"),
        help="Degrees about fixed X, Y, Z axes. Repeat to compare.",
    )
    p.add_argument(
        "--load",
        dest="traccion",
        nargs=3,
        type=float,
        action="append",
        help="Tension vector in original axes",
    )
    p.add_argument(
        "--angle", dest="angulo", type=float, default=45, help="Screening angle from horizontal"
    )
    p.add_argument("--parts", dest="shells", type=int, default=1, help="Expected shells")
    p.add_argument(
        "--size", dest="medidas", type=float, nargs=3, help="Expected original XYZ dimensions (mm)"
    )
    p.add_argument("--tolerance", dest="error", type=float, help="File dimensions tolerance (mm)")
    p.add_argument("--out", dest="guardar", type=Path, help="New directory for poses and report")
    args = p.parse_args()
    if not (0 < args.angulo < 90) or args.shells < 1:
        p.error("Check the screening angle or shell count")
    if args.medidas and (args.error is None or not 0 <= args.error < math.inf):
        p.error("Provide --tolerance in mm for a size check")
    if args.stl.suffix.lower() != ".stl" or not args.stl.is_file():
        p.error("Choose a local STL")
    info, v, t, n, area = inspect_mesh(args.stl, args.shells)
    if args.medidas and not np.allclose(np.ptp(v, axis=0), args.medidas, rtol=0, atol=args.error + 1e-7):
        info["alerts"].append("dimensions_out_of_tolerance")
    if info["alerts"]:
        print(json.dumps(info, indent=2))
        return 2
    vectors = np.array(args.traccion or [], dtype=float).reshape(-1, 3)
    lengths = np.linalg.norm(vectors, axis=1)
    if not np.isfinite(lengths).all() or np.any(lengths == 0):
        p.error("Provide a finite, nonzero tension vector")
    vectors = vectors / lengths[:, None]
    info.update(angle_from_horizontal_deg=args.angulo, loads_xyz=args.traccion or [], poses=[])
    if args.guardar:
        args.guardar.mkdir(parents=True, exist_ok=False)
    for j, angles in enumerate(args.pose or [[0, 0, 0]], 1):
        if not np.isfinite(angles).all():
            p.error("Angles must be finite")
        r = rotation(angles)
        w = v @ r.T
        low = w.min(axis=0)
        w -= low
        z = n @ r[2]
        flat = np.max(w[t, 2], axis=1) < 1e-5
        down = (~flat) & (z < -math.cos(math.radians(args.angulo)))
        pose = dict(
            xyz_deg=angles,
            size_mm=w.max(axis=0).round(4).tolist(),
            flat_contact_mm2=round(float(area[flat].sum()), 3),
            downward_mm2=round(float(area[down].sum()), 3),
            absolute_z_fraction=np.abs(vectors @ r[2]).round(5).tolist(),
        )
        if args.guardar:
            dest = args.guardar / f"pose_{j}.stl"
            matrix = App.Matrix()
            for i in range(3):
                for k in range(3):
                    setattr(matrix, f"A{i + 1}{k + 1}", float(r[i, k]))
                setattr(matrix, f"A{i + 1}4", float(-low[i]))
            m = Mesh.Mesh(str(args.stl))
            m.transform(matrix)
            m.write(str(dest))
            check = Mesh.Mesh(str(dest))
            if (
                not check.isSolid()
                or check.countComponents() != args.shells
                or not math.isclose(check.Volume, info["signed_volume_mm3"], rel_tol=2e-4, abs_tol=1e-3)
                or abs(check.BoundBox.ZMin) > 1e-4
                or not np.allclose(
                    [check.BoundBox.XLength, check.BoundBox.YLength, check.BoundBox.ZLength],
                    w.max(axis=0),
                    atol=1e-4,
                )
            ):
                raise ValueError("Check the export of " + str(dest))
            pose["stl"] = dest.name
        info["poses"].append(pose)
    result = json.dumps(info, indent=2)
    if args.guardar:
        (args.guardar / "geometry.json").write_text(result, encoding="utf-8")
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
