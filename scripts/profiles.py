"""Portable geometry constraints. No temperatures, start commands, credentials or machine control."""

from pathlib import Path
import argparse
import json
import math
from detect import anycubic_root

DIRECTORY = Path(__file__).resolve().parent.parent / "profiles"


def load_profile(name):
    path = Path(name).expanduser()
    if not path.is_file():
        if path.name != str(name) or "\\" in str(name) or ":" in str(name):
            raise ValueError("Profile file not found")
        path = DIRECTORY / (str(name) + ".json")
    data = json.loads(path.read_text("utf-8-sig"))
    fields = {
        "name",
        "volume_mm",
        "margin_mm",
        "nozzle_mm",
        "line_width_mm",
        "layer_mm",
        "material",
        "clearance_per_side_mm",
    }
    if not isinstance(data, dict) or set(data) != fields:
        raise ValueError("Use exactly the fields in a supplied JSON profile")
    for key in ("name", "material"):
        if not isinstance(data[key], str) or not data[key].strip() or not data[key].isprintable():
            raise ValueError(f"Invalid {key}")
    size = data["volume_mm"]
    if not isinstance(size, list) or len(size) != 3:
        raise ValueError("volume_mm must have XYZ dimensions")
    n, line, layer, clearance, margin = (
        data[k] for k in ("nozzle_mm", "line_width_mm", "layer_mm", "clearance_per_side_mm", "margin_mm")
    )
    if not all(
        type(x) in (int, float) and math.isfinite(x) and 0 < x < 10000
        for x in [*size, n, line, layer, clearance]
    ):
        raise ValueError("Use positive finite dimensions in mm")
    if type(margin) not in (float, int) or not 0 <= margin < min(size[:2]) / 2 or layer >= n:
        raise ValueError("Check XY margin, nozzle and layer height")
    data["usable_mm"] = [size[0] - 2 * margin, size[1] - 2 * margin, size[2]]
    return data


def list_profiles():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile", help="Built-in name or external JSON file")
    p.add_argument("--anycubic", action="store_true", help="List local preset names only")
    p.add_argument("--source", type=Path, default=anycubic_root())
    args = p.parse_args()
    if args.anycubic:
        if not (args.source / "system/Anycubic").is_dir():
            p.error("Open Anycubic Slicer Next once or set --source to its data directory")
        out = {
            kind: sorted(
                set(
                    file.stem
                    for pat in (f"system/Anycubic/{kind}/*.json", f"user/*/{kind}/*.json")
                    for file in args.source.glob(pat)
                )
            )
            for kind in ("machine", "process", "filament")
        }
    else:
        out = (
            load_profile(args.profile)
            if args.profile
            else {f.stem: load_profile(f) for f in sorted(DIRECTORY.glob("*.json"))}
        )
    print(json.dumps(out, indent=2, ensure_ascii=False))
