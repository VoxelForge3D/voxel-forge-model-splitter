"""Compare local STL files in Anycubic Slicer Next. No printing or upload."""

from detect import anycubic_root
from pathlib import Path
import argparse
import json
import math
import re
import shutil
import subprocess
import tempfile

TYPES = ("machine", "process", "filament")


def profiles(src, data, names):
    system = src / "system"
    shutil.copytree(
        system,
        data / "system",
        ignore=lambda root, entries: [
            f for f in entries if not (Path(root) / f).is_dir() and not f.lower().endswith(".json")
        ],
    )
    targets = []
    for kind, name in zip(TYPES, names):
        if not name or any(c in name for c in '/\\:;*?"<>|') or name in (".", ".."):
            raise ValueError(f"Invalid preset name for {kind}")
        user = [p / kind / (name + ".json") for p in (src / "user").glob("*") if p.is_dir()]
        current = [p for p in user if p.is_file()]
        base = system / "Anycubic" / kind
        if len(current) > 1:
            raise ValueError(f"Multiple copies of {name}. Resolve before slicing.")
        f = current[0] if current else base / (name + ".json")
        obj = json.loads(f.read_text(encoding="utf-8-sig"))
        if obj.get("name") != name or obj.get("post_process"):
            raise ValueError(f"Check the name and post-processing in {f.name}")
        parent = obj.get("inherits")
        if parent and (Path(parent).name != parent or not (base / (parent + ".json")).is_file()):
            raise ValueError(f"Missing parent system profile {parent} for {name}")
        obj["type"] = kind
        dest = data / "user" / "default" / kind / f.name
        if not current:
            dest = data / "system" / "Anycubic" / kind / f.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
        targets.append(str(dest))
    return targets


def summary(gcode, names):
    with gcode.open("rb") as f:
        head = f.read(100000).decode("utf-8", "replace")
        f.seek(max(0, gcode.stat().st_size - 2000000))
        tail = f.read().decode("utf-8", "replace")

    def read(key, source=tail, sep="="):
        match = re.search(r"^; " + re.escape(key) + r"[ \t]*" + sep + r"[ \t]*([^\r\n]*)", source, re.M)
        if match is None:
            raise ValueError("Missing Anycubic field" + key)
        return match[1].strip().strip('"')

    idx = tail.rfind("; total filament used [g]")
    if idx < 0 or read("model_instances", head, ":") != "1" or read("post_process"):
        raise ValueError("Incomplete result, unexpected post-processing or multiple instances")
    actual = [read(k + "_settings_id") for k in ("printer", "print", "filament")]
    if actual != names:
        raise ValueError(f"Effective presets differ from the requested ones {actual}")
    grams = float(read("total filament used [g]", tail[idx:]))
    time = read("estimated printing time (normal mode)", tail[idx:])
    if not math.isfinite(grams) or grams <= 0 or not re.fullmatch(r"(\d+\s*[dhms]\s*)+", time):
        raise ValueError("Invalid totals")
    seconds = sum(
        int(n) * dict(d=86400, h=3600, m=60, s=1)[unit]
        for n, unit in re.findall(r"(\d+)\s*([dhms])", time)
    )
    if seconds < 1:
        raise ValueError("Check the time estimate")

    def pair(key):
        x, y = map(float, read(key, head).split(","))
        return (x, y)

    if all(
        "; " + k + " =" in head
        for k in ("print_bed_min", "print_bed_max", "first_layer_print_min", "first_layer_print_max")
    ):
        bed_min, bed_max = pair("print_bed_min"), pair("print_bed_max")
        first_min, first_max = pair("first_layer_print_min"), pair("first_layer_print_max")
        bound_source = "slicer header"
    else:
        from layers import paths

        polygon = [tuple(map(float, point.split("x"))) for point in read("printable_area").split(",")]
        if len(polygon) != 4 or any(len(point) != 2 for point in polygon):
            raise ValueError("Nonrectangular bed. Check in the slicer.")
        bed_min = tuple(map(min, zip(*polygon)))
        bed_max = tuple(map(max, zip(*polygon)))
        if set(polygon) != {(x, y) for x in (bed_min[0], bed_max[0]) for y in (bed_min[1], bed_max[1])}:
            raise ValueError("Nonrectangular bed. Check in the slicer.")
        first_min = [math.inf, math.inf]
        first_max = [-math.inf, -math.inf]
        for _, _, _, width, points in paths(gcode, {1}):
            for point in points:
                for axis, value in enumerate(point):
                    first_min[axis] = min(first_min[axis], value - width / 2)
                    first_max[axis] = max(first_max[axis], value + width / 2)
        bound_source = "estimated from first-layer extrusions. Review in slicer"
    for lo, hi, x, y in zip(bed_min, bed_max, first_min, first_max):
        if not lo <= x < y <= hi:
            raise ValueError("First layer exceeds the bed or could not be read")
    support_e = 0.0
    support_z, bridge_z, internal_z, overhang_z = set(), set(), set(), set()
    height = float(read("max_z_height", head, ":"))
    if not 0 < height <= float(read("printable_height")) + 0.001:
        raise ValueError("Sliced height outside printer limits")
    z = None
    relative = False
    valid = read("use_relative_e_distances") == "1"
    tag = b""
    extrusion = re.compile(rb"\bE([+-]?(?:\d+\.?\d*|\.\d+))")
    with gcode.open("rb") as f:
        for line in f:
            if line.startswith(b";Z:"):
                z = float(line[3:])
            elif line.startswith(b";TYPE:"):
                tag = line[6:].strip()
                if tag.startswith(b"Support"):
                    support_z.add(z)
                elif tag.startswith(b"Bridge"):
                    bridge_z.add(z)
                elif tag.startswith(b"Internal Bridge"):
                    internal_z.add(z)
                elif tag.startswith(b"Overhang wall"):
                    overhang_z.add(z)
            elif line.startswith((b"M82", b"M83")):
                relative = line.split()[0] == b"M83"
                if not relative:
                    valid = False
            elif tag.startswith(b"Support") and line.startswith((b"G1 ", b"G2 ", b"G3 ")):
                code = line.split(b";", 1)[0]
                if b"X" in code or b"Y" in code:
                    m = extrusion.search(code)
                    if m:
                        valid = valid and relative
                        support_e += max(0.0, float(m[1]))
    support_g = None
    if valid and (not support_z or support_e > 0):
        value = (
            support_e
            * math.pi
            * (float(read("filament_diameter")) / 2) ** 2
            * float(read("filament_density"))
            / 1000
        )
        if value <= grams + 0.02:
            support_g = round(value, 3)
    return dict(
        time_estimate=time,
        seconds=seconds,
        total_g=grams,
        support_g_included_estimate=support_g,
        support_layers=len(support_z),
        bridge_layers=len(bridge_z),
        internal_bridge_layers=len(internal_z),
        overhang_layers=len(overhang_z),
        layers=int(read("total layer number", head, ":")),
        height_mm=height,
        first_layer_min=first_min,
        first_layer_max=first_max,
        bounds_source=bound_source,
        settings={
            key: read(key)
            for key in (
                "nozzle_diameter",
                "layer_height",
                "wall_loops",
                "sparse_infill_density",
                "enable_support",
                "support_type",
                "support_on_build_plate_only",
                "support_threshold_angle",
                "bridge_no_support",
                "xy_hole_compensation",
                "printable_area",
                "printable_height",
                "bed_exclude_area",
                "sparse_infill_pattern",
                "line_width",
                "outer_wall_line_width",
                "inner_wall_line_width",
                "wall_generator",
            )
        },
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stl", type=Path, nargs="+")
    p.add_argument(
        "--presets", dest="perfiles", nargs=3, required=True, metavar=("MACHINE", "PROCESS", "FILAMENT")
    )
    p.add_argument("--out", dest="carpeta", type=Path, required=True, help="New output folder")
    p.add_argument(
        "--support", dest="soporte", choices=["preset", "normal", "tree", "off"], default="preset"
    )
    p.add_argument("--walls", dest="paredes", type=int)
    p.add_argument("--source", dest="origen", type=Path, default=anycubic_root())
    p.add_argument("--exe", type=Path, required=True)
    args = p.parse_args()
    if args.paredes is not None and args.paredes < 1:
        p.error("Wall count must be positive")
    names = args.perfiles
    if not args.exe.is_file():
        p.error("Anycubic Slicer Next missing. Set --exe")
    for path in args.stl:
        if path.suffix.lower() != ".stl" or not path.is_file():
            p.error(f"Expected a local STL in mm {path}")
    out = args.carpeta.resolve()
    out.mkdir(parents=True, exist_ok=False)
    results = []
    with tempfile.TemporaryDirectory(dir=out) as temp:
        cfg = Path(temp) / "data"
        machine, process, filament = profiles(args.origen, cfg, names)
        for i, path in enumerate(args.stl, 1):
            job = out / str(i)
            job.mkdir()
            shutil.copyfile(path, job / "model.stl")
            cmd = [
                str(args.exe.resolve()),
                "--datadir",
                str(cfg),
                "--load-settings",
                machine + ";" + process,
                "--load-filaments",
                filament,
                "--outputdir",
                str(job),
                "--post-process",
                "",
                "--skip-modified-gcodes",
                "--slice",
                "0",
            ]
            if args.soporte != "preset":
                cmd.append("--enable-support=" + ("0" if args.soporte == "off" else "1"))
                if args.soporte in ("normal", "tree"):
                    cmd += [
                        "--support-type=" + ("tree(auto)" if args.soporte == "tree" else "normal(auto)"),
                        "--support-style=default",
                    ]
            if args.paredes:
                cmd.append(f"--wall-loops={args.paredes}")
            cmd.append(str(job / "model.stl"))
            r = subprocess.run(
                cmd,
                cwd=job,
                timeout=420,
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            log = (r.stdout + r.stderr).decode("utf-8", "replace")
            (job / "slicer.log").write_text(log, encoding="utf-8")
            if r.returncode or len(list(job.glob("plate_*.gcode"))) != 1:
                raise RuntimeError(
                    f"Could not slice {path}. Check {job / 'slicer.log'} ({r.returncode})"
                )
            result = summary(job / "plate_1.gcode", names)
            settings = result["settings"]
            if args.paredes and int(settings["wall_loops"]) != args.paredes:
                raise ValueError("Slicer did not apply the requested wall count")
            if args.soporte != "preset" and settings["enable_support"] != (
                "0" if args.soporte == "off" else "1"
            ):
                raise ValueError("Slicer did not apply support selection")
            if args.soporte in ("tree", "normal") and settings["support_type"] != (
                "tree(auto)" if args.soporte == "tree" else "normal(auto)"
            ):
                raise ValueError("Unexpected support type")
            result.update(
                file=path.name,
                subfolder=i,
                warnings=[
                    s.strip()[:300]
                    for s in log.splitlines()
                    if re.search("warning|error|fatal", s, re.I)
                ][:15],
            )
            result["review_required"] = bool(
                result["warnings"]
                or settings["bed_exclude_area"]
                or result["bounds_source"] != "slicer header"
            )
            results.append(result)
            report = dict(presets=names, results=results)
            (out / "comparison.json").write_text(
                json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            print(
                path.name,
                result["time_estimate"],
                result["total_g"],
                "g | estimated support g",
                result["support_g_included_estimate"],
                "| support layers",
                result["support_layers"],
                "| warnings",
                len(result["warnings"]),
            )
    if any(r["review_required"] for r in results):
        print(
            "Review log messages, excluded areas and first-layer layout in the slicer before using the estimates."
        )
    print(out / "comparison.json")


if __name__ == "__main__":
    main()
