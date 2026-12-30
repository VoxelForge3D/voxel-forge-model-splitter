"""Voxel Forge local tools. Run from a job folder, passing a path to this script."""

import json
import os
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True
from runtime import ROOT, NAME, VERSION, interpreter, env_dir

SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
from detect import TOOLS, discover, required
from profiles import list_profiles

COMMANDS = {
    "doctor": "Show local programs and dependency status. Use --json for paths.",
    "profiles": "List built-in profiles, inspect a JSON profile or list Anycubic presets.",
    "fit": "Check STL size, orientation and load direction against --profile.",
    "measure": "Estimate planar distances from a calibration JSON.",
    "check": "Check the mesh and self-intersections in FreeCAD Python.",
    "views": "Render an STL with Blender in background mode.",
    "fusion": "Read an explicitly enabled local MCP endpoint. Pass --port.",
    "slice": "Compare STLs with local Anycubic Slicer Next presets.",
    "layers": "Draw selected layers from a compatible Anycubic G-code.",
}
if NAME.endswith("splitter"):
    COMMANDS.update(
        split="Inspect or divide an STL or 3MF file.",
        coupon="Make a fit test.",
        viewer="Build a local assembly viewer.",
    )
COMMANDS["demo"] = "Generate the included example inside a new output directory."


def doctor(args):
    if args and args != ["--json"]:
        raise ValueError("Use doctor or doctor --json")
    tools = {}
    for key in [*TOOLS, "freecad_python"]:
        path, method = discover(key)
        tools[key] = dict(path=str(path) if path else None, source=method)
    python = interpreter(env_dir())
    ready = False
    if python.is_file():
        deps = dict(
            x.split("==") for x in (ROOT / "requirements.txt").read_text("utf-8").splitlines() if x
        )
        code = "from importlib.metadata import version\nimport " + ", ".join(
            "PIL" if x == "pillow" else x for x in deps
        )
        code += "\nraise SystemExit(int(not all(version(p)==v for p,v in " + repr(deps) + ".items())))"
        ready = (
            subprocess.run([str(python), "-I", "-B", "-c", code], capture_output=True).returncode == 0
        )
    if args:
        print(json.dumps(dict(skill=NAME, version=VERSION, dependencies=ready, tools=tools), indent=2))
    else:
        print(NAME, VERSION, "| Dependencies", "OK" if ready else "missing or wrong version")
        for key, data in tools.items():
            print(f"{key:16} {data['source']}")
    return 0 if ready else 1


def run(command):
    return subprocess.run(
        [str(x) for x in command],
        env={k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")},
    ).returncode


def blender(script, args):
    return run(
        [
            required("blender"),
            "--background",
            "--factory-startup",
            "--disable-autoexec",
            "--python-exit-code",
            "1",
            "--python",
            script,
            "--",
            *args,
        ]
    )


def main(args):
    if not args or args[0] in ("--help", "-h"):
        print(NAME, VERSION, "\nUsage  python run.py COMMAND [arguments]")
        for command, description in COMMANDS.items():
            print(f"  {command:10} {description}")
        return 0
    cmd, *rest = args
    if cmd not in COMMANDS:
        raise ValueError("Unknown command. Try run.py --help")
    if cmd == "doctor":
        return doctor(rest)
    if cmd == "profiles":
        sys.argv = ["run.py profiles", *rest]
        return list_profiles()
    python = interpreter(env_dir())
    if not python.is_file():
        raise ValueError("Missing runtime. Run install.py from the downloaded package first.")
    if cmd == "demo":
        if rest in (["-h"], ["--help"]):
            print("python run.py demo NEW_DIRECTORY")
            return 0
        if len(rest) != 1 or Path(rest[0]).exists():
            raise ValueError("Use demo NEW_DIRECTORY")
        out = Path(rest[0]).resolve()
        if NAME.endswith("splitter"):
            return main(
                [
                    "split",
                    str(ROOT / "examples/lighthouse.3mf"),
                    "--mode",
                    "colors",
                    "--profile",
                    "standard-04",
                    "--out",
                    str(out),
                ]
            )
        if NAME.endswith("mechanical-design"):
            return run(
                [required("freecad_python"), "-B", "-X", "utf8", ROOT / "examples/link.py", SCRIPTS, out]
            )
        return blender(ROOT / "examples/pumpkin.py", [SCRIPTS, out])
    if cmd == "views":
        return blender(SCRIPTS / "views.py", rest)
    if cmd == "check":
        python = required("freecad_python")
    if cmd == "slice" and not any(
        x in ("--help", "-h", "--exe") or x.startswith("--exe=") for x in rest
    ):
        rest.extend(["--exe", required("anycubic")])
    return run([python, "-B", "-s", "-X", "utf8", SCRIPTS / (cmd + ".py"), *rest])


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except (ValueError, OSError, KeyError) as exc:
        raise SystemExit(str(exc))
