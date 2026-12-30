"""Measure coplanar segments from annotated pixel coordinates."""

import argparse
import json
from pathlib import Path
import numpy as np


def normalize(x):
    center = x.mean(axis=0)
    s = np.sqrt(2) / max(np.linalg.norm(x - center, axis=1).mean(), 1e-12)
    return (x - center) * s, np.array([[s, 0, -s * center[0]], [0, s, -s * center[1]], [0, 0, 1]])


def mapping(points, mm):
    if len(points) == 2:
        pix = np.linalg.norm(points[1] - points[0])
        if pix < 1 or not np.isfinite(mm) or mm <= 0:
            raise ValueError("Use two distinct ruler marks and a positive distance")
        return np.diag([mm / pix, mm / pix, 1.0])
    src, T = normalize(points)
    dest, U = normalize(mm)
    rows = []
    for (x, y), (u, v) in zip(src, dest, strict=True):
        rows.extend([[x, y, 1, 0, 0, 0, -u * x, -u * y, -u], [0, 0, 0, x, y, 1, -v * x, -v * y, -v]])
    _, s, V = np.linalg.svd(np.array(rows))
    if s[7] < s[0] * 1e-7:
        raise ValueError("Degenerate points. Distribute controls across both axes of the plane")
    H = np.linalg.inv(U) @ V[-1].reshape(3, 3) @ T
    if np.linalg.cond(H) > 1e12:
        raise ValueError("Unstable calibration")
    return H


def project(p, H):
    v = np.c_[p, np.ones(len(p))] @ H.T
    w = v[:, 2]
    if np.min(w) * np.max(w) <= 0 or np.min(abs(w)) < 1e-10:
        raise ValueError("Perspective incompatible with a single plane")
    return v[:, :2] / w[:, None]


def run(d):
    samples = d["segments"]
    if not samples:
        raise ValueError("Missing segments")
    xy = np.array([s["px"] for s in samples], dtype=float)
    refs = np.array(d["reference_px"], dtype=float)
    if (
        xy.shape != (len(samples), 2, 2)
        or refs.ndim != 2
        or refs.shape[1] != 2
        or not np.isfinite(xy).all()
        or not np.isfinite(refs).all()
    ):
        raise ValueError("Use [x,y] coordinate pairs")
    plane = len(refs) >= 4
    if len(refs) != 2 and not plane:
        raise ValueError("Use two ruler marks or at least four planar references")
    real = np.array(d["reference_mm"], dtype=float) if plane else float(d["distance_mm"])
    if not np.isfinite(real).all() or (plane and real.shape != refs.shape):
        raise ValueError("Check the correspondences")
    H = mapping(refs, real)
    span = float(d.get("mark_error_px", 1))
    if not np.isfinite(span) or span < 0:
        raise ValueError("Invalid marking error")

    def lengths(q, trans, p):
        mm = project(np.concatenate((p, q.reshape(-1, 2))), trans)[len(p) :].reshape(-1, 2, 2)
        return np.linalg.norm(mm[:, 0] - mm[:, 1], axis=1)

    initial = lengths(xy, H, refs)
    result = {
        "method": "plane homography" if plane else "local scale without perspective correction",
        "mark_error_px": span,
        "segments": [],
    }
    if plane:
        result["max_reference_residual_mm"] = round(
            float(np.max(np.linalg.norm(project(refs, H) - real, axis=1))), 5
        )
    else:
        result["mm_per_px"] = round(float(H[0, 0]), 7)
    rng = np.random.default_rng(413)
    trials = []
    for _ in range(250):
        p = refs + rng.uniform(-span, span, refs.shape)
        trials.append(lengths(xy + rng.uniform(-span, span, xy.shape), mapping(p, real), p))
    rngs = np.percentile(trials, [5, 95], axis=0)
    for i, s in enumerate(samples):
        item = {
            "name": s["name"],
            "estimate_mm": round(float(initial[i]), 4),
            "marking_sensitivity_p05_p95_mm": np.round(rngs[:, i], 4).tolist(),
        }
        if "control_mm" in s:
            item["control_error_mm"] = round(float(initial[i]) - float(s["control_mm"]), 4)
        result["segments"].append(item)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("json", type=Path)
    args = p.parse_args()
    print(
        json.dumps(run(json.loads(args.json.read_text(encoding="utf-8-sig"))), indent=2, allow_nan=False)
    )
