"""Render Anycubic layers starting at 1 (absolute XY, relative E, G2/G3 I,J)."""

import argparse
from collections import Counter
from pathlib import Path
import math
import re
from PIL import Image, ImageDraw

COLORS = {
    "Outer wall": "#143858",
    "Inner wall": "#137C86",
    "Support": "#DE4D35",
    "Support interface": "#FF853A",
    "Bridge": "#A43AA5",
    "Internal Bridge": "#AE6BC5",
    "Overhang wall": "#EEAD28",
    "Sparse infill": "#83B9CD",
    "Top surface": "#4362A2",
    "Bottom surface": "#4362A2",
    "Internal solid infill": "#6488A3",
    "Gap infill": "#638C52",
}


def arc_points(start, end, values, clockwise):
    if "R" in values or not ("I" in values or "J" in values):
        raise ValueError("Missing IJ arc center")
    cx, cy = start[0] + values.get("I", 0), start[1] + values.get("J", 0)
    r = math.dist((cx, cy), start)
    if abs(math.dist((cx, cy), end) - r) > 0.10:
        raise ValueError("Inconsistent arc radius")
    a = math.atan2(start[1] - cy, start[0] - cx)
    b = math.atan2(end[1] - cy, end[0] - cx)
    turn = -1 if clockwise else 1
    angle = turn * (((b - a) * turn) % (2 * math.pi) or 2 * math.pi)
    count = max(2, math.ceil(abs(angle) * math.sqrt(max(1.0, r) / 0.04)))
    return (
        [start]
        + [
            (cx + r * math.cos(a + angle * i / count), cy + r * math.sin(a + angle * i / count))
            for i in range(1, count)
        ]
        + [end]
    )


def paths(path, wanted):
    index = 0
    z = None
    tag = ""
    xy = (None, None)
    width = None
    absolute = relative_e = False
    token = re.compile(r"\b([XYEIJR])([+-]?(?:\d+\.?\d*|\.\d+))")
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith(";LAYER_CHANGE"):
                index += 1
                if index > max(wanted):
                    break
            elif line.startswith(";Z:"):
                z = float(line[3:])
            elif line.startswith(";TYPE:"):
                tag = line[6:].strip()
                if index and tag == "Custom":
                    break
            elif line.startswith(";WIDTH:"):
                width = float(line[7:])
            elif line.startswith(("G", "M")):
                code = line.split(";", 1)[0].strip()
                op = code.split()[0]
                if op in ("G90", "G91"):
                    absolute = op == "G90"
                if op in ("M82", "M83"):
                    relative_e = op == "M83"
                if op not in ("G0", "G1", "G2", "G3", "G92"):
                    continue
                data = {k: float(v) for k, v in token.findall(code)}
                if not ("X" in data or "Y" in data):
                    continue
                if not absolute:
                    raise ValueError("Layer plots require absolute XY")
                prev = xy
                xy = (data.get("X", xy[0]), data.get("Y", xy[1]))
                if index not in wanted or op == "G92" or data.get("E", 0) <= 0:
                    continue
                if not relative_e or None in (*prev, *xy, z, width):
                    raise ValueError("Missing position, width or relative extrusion context")
                pts = arc_points(prev, xy, data, op == "G2") if op in ("G2", "G3") else [prev, xy]
                yield index, z, tag, width, pts


def draw(index, items, folder):
    if not items:
        raise ValueError(f"No valid extrusion in layer {index}")
    xs, ys = zip(*(pt for _, _, _, pts in items for pt in pts))
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    side = max(max(xs) - min(xs), max(ys) - min(ys)) + max(w for _, _, w, _ in items) + 1
    size = 1800
    scale = size / side
    img = Image.new("RGB", (size, size), "#F9FAFC")
    pen = ImageDraw.Draw(img)
    for _, tag, width, pts in items:
        points = [(size / 2 + (x - cx) * scale, size / 2 - (y - cy) * scale) for x, y in pts]
        color = COLORS.get(tag, "#818389")
        thickness = max(1, round(width * scale))
        pen.line(points, fill=color, width=thickness, joint="curve")
        r = (thickness - 1) / 2
        if thickness > 1:
            for x, y in points:
                pen.ellipse((x - r, y - r, x + r, y + r), fill=color)
    img.resize((900, 900), Image.Resampling.LANCZOS).save(folder / f"layer_{index:04d}.png")
    print(f"Layer {index}, Z {items[0][0]} mm, width {side:.3f} mm", dict(Counter(v[1] for v in items)))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("gcode", type=Path)
    p.add_argument("destino", type=Path)
    p.add_argument("capas", nargs="+", type=int)
    a = p.parse_args()
    if min(a.capas) < 1:
        p.error("Layer numbers start at 1")
    out = {i: [] for i in a.capas}
    for i, z, tag, w, pts in paths(a.gcode, out):
        out[i].append((z, tag, w, pts))
    a.destino.mkdir(exist_ok=False, parents=True)
    for i, items in out.items():
        draw(i, items, a.destino)
