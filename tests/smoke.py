"""Exercise an isolated installation in both client layouts. Add --demo for the real model."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

PACKAGE = Path(__file__).resolve().parents[1]
NAME = (PACKAGE / "SKILL.md").read_text("utf-8").split("\nname: ")[1].splitlines()[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="vf-") as folder:
        root = Path(folder)
        env = {**os.environ, "VOXEL_FORGE_HOME": str(root / "runtime"), "PYTHONUTF8": "1"}

        def call(script, *args, expected=0):
            result = subprocess.run(
                [sys.executable, "-B", script, *args],
                cwd=root,
                env=env,
                capture_output=True,
                encoding="utf-8",
                errors="replace",
            )
            if result.returncode != expected:
                raise RuntimeError(result.stdout[-500:] + result.stderr[-1600:])
            return result.stdout

        targets = [root / "codex skills", root / "antigravity skills"]
        command = [
            PACKAGE / "install.py",
            "--target",
            "both",
            "--codex-root",
            targets[0],
            "--antigravity-root",
            targets[1],
        ]
        call(*command, "--dry-run")
        assert all(not path.exists() for path in targets)
        call(*command)
        assert call(*command).count("Already current") == 2
        for folder in targets:
            package = folder / NAME
            runner = package / "run.py"
            assert json.loads(call(runner, "doctor", "--json"))["dependencies"]
            assert len(json.loads(call(runner, "profiles"))) == 3
            assert (
                json.loads(call(runner, "measure", package / "examples" / "scale.json"))["segments"][0][
                    "estimate_mm"
                ]
                == 42
            )
        if args.demo:
            demo = root / "demo"
            call(runner, "demo", demo)
            if NAME.endswith("splitter"):
                report = json.loads((demo / "revision.json").read_text("utf-8"))
                assert len(report["parts"]) == 6 and len(report["joints"]) == 5 and not report["pending"]
                assert report["verification"]["max_overlap_mm3"] < 0.00001
                call(runner, "viewer", demo, "--out", root / "assembly.html")
            stl = next(demo.rglob("*.stl"))
            result = json.loads(call(runner, "fit", stl, "--profile", "standard-04"))
            assert result["poses"][0]["fits"]
        changed = targets[1] / NAME / "SKILL.md"
        changed.write_text("local edit", "utf-8")
        call(*command, expected=1)
        assert changed.read_text("utf-8") == "local edit"
        print("PASS", NAME)


if __name__ == "__main__":
    main()
