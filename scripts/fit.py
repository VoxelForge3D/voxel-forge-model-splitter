"""Compare an STL against an explicit build envelope, including XY margins and load directions."""

import argparse
import json
import math
from pathlib import Path
import numpy as np
import trimesh as tm
from profiles import load_profile


def matrix(angles):
    return tm.transformations.euler_matrix(*np.radians(angles), axes="sxyz")[:3, :3]


def fit():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stl", type=Path)
    p.add_argument("--profile", required=True)
    p.add_argument(
        "--pose",
        action="append",
        nargs=3,
        type=float,
        help="Degrees around fixed X, Y, Z. Repeat to compare.",
    )
    p.add_argument(
        "--load", action="append", nargs=3, type=float, help="Tensile direction in original model axes"
    )
    p.add_argument(
        "--angle", type=float, default=45, help="Screen downward faces below this angle from horizontal"
    )
    p.add_argument("--parts", type=int, default=1)
    p.add_argument("--out", type=Path, help="New folder for geometry.json and fitting poses")
    args = p.parse_args()
    profile = load_profile(args.profile)
    if args.stl.suffix.lower() != ".stl" or not args.stl.is_file():
        p.error("Expected a local STL in mm")
    mesh = tm.load_mesh(args.stl, process=True)
    if (
        not len(mesh.faces)
        or not np.isfinite(mesh.vertices).all()
        or not mesh.is_volume
        or not mesh.nondegenerate_faces().all()
        or mesh.body_count != args.parts
    ):
        raise ValueError("Check mesh closure, orientation, degenerate faces and expected body count")
    loads = np.array(args.load or [], dtype=float).reshape(-1, 3)
    norms = np.linalg.norm(loads, axis=1)
    poses = args.pose or [[0, 0, 0]]
    if (
        not 0 < args.angle < 90
        or not np.isfinite(poses).all()
        or not np.isfinite(norms).all()
        or (norms == 0).any()
    ):
        p.error("Check angles and nonzero load vectors")
    loads = loads / norms[:, None]
    report = dict(
        stl=args.stl.name,
        profile=profile,
        volume_mm3=round(float(mesh.volume), 4),
        original_mm=mesh.extents.round(4).tolist(),
        load_xyz=loads.tolist(),
        angle_deg=args.angle,
        poses=[],
    )
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
    for i, angles in enumerate(poses, 1):
        r = matrix(angles)
        v = mesh.vertices @ r.T
        v -= v.min(0)
        base = np.max(v[mesh.faces, 2], axis=1) < 1e-5
        down = ~base & ((mesh.face_normals @ r[2]) < -math.cos(math.radians(args.angle)))
        size = v.max(0)
        fits = bool((size <= np.array(profile["usable_mm"]) + 1e-6).all())
        row = dict(
            xyz_deg=angles,
            size_mm=size.round(4).tolist(),
            fits=fits,
            flat_contact_mm2=round(float(mesh.area_faces[base].sum()), 4),
            downward_mm2=round(float(mesh.area_faces[down].sum()), 4),
            absolute_z_fraction=np.abs(loads @ r[2]).round(5).tolist(),
        )
        if args.out and fits:
            path = args.out / f"pose_{i}.stl"
            model = tm.Trimesh(vertices=v, faces=mesh.faces, process=False)
            model.export(path)
            checked = tm.load_mesh(path, process=True)
            if (
                not checked.is_volume
                or checked.body_count != args.parts
                or not np.allclose(checked.extents, size, atol=0.0002)
                or not math.isclose(checked.volume, mesh.volume, rel_tol=0.0002, abs_tol=0.001)
            ):
                raise ValueError(f"Reopen failed for {path}")
            row["file"] = path.name
        report["poses"].append(row)
    result = json.dumps(report, indent=2, allow_nan=False)
    print(result)
    if args.out:
        (args.out / "geometry.json").write_text(result + "\n", "utf-8")
    return 0 if any(x["fits"] for x in report["poses"]) else 2


if __name__ == "__main__":
    try:
        raise SystemExit(fit())
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc))
