"""Install one skill and its private Python dependencies for one or both agents."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
from runtime import NAME, ROOT, VERSION, env_dir, interpreter, targets

MARKER = ".vf-install.json"
SOURCES = (
    "SKILL.md",
    "LICENSE",
    "BRAND.md",
    "VERSION",
    "requirements.txt",
    "install.py",
    "run.cmd",
    "run.py",
    "runtime.py",
    "scripts",
    "references",
    "examples",
    "profiles",
    "agents",
    "assets/icon.svg",
    "assets/icon.png",
)
EXTENSIONS = {".md", ".yaml", ".py", ".json", ".html", ".svg", ".png", ".3mf", ".txt"}


def link(path):
    return path.is_symlink() or getattr(path, "is_junction", lambda: False)()


def files(root):
    result = {}
    for path in root.rglob("*"):
        if link(path):
            raise ValueError(f"Unexpected link in {root}")
        if path.is_file():
            if path.parent.name == "__pycache__" and path.suffix == ".pyc":
                continue
            name = path.relative_to(root).as_posix()
            if name != MARKER:
                result[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def source_files():
    for item in SOURCES:
        path = ROOT / item
        if link(path) or not path.exists():
            raise ValueError(f"Missing or linked package file {item}")
        if path.is_file():
            yield path
            continue
        for sub in path.rglob("*"):
            if link(sub):
                raise ValueError(f"Linked package file {sub}")
            if (
                sub.is_file()
                and sub.suffix.lower() in EXTENSIONS
                and not any(x.startswith(".") or x == "__pycache__" for x in sub.relative_to(ROOT).parts)
            ):
                yield sub


def verify(path):
    if link(path) or not path.is_dir() or link(path / MARKER) or not (path / MARKER).is_file():
        raise ValueError(f"Unmanaged destination. Move it aside first. {path}")
    record = json.loads((path / MARKER).read_text("utf-8"))
    if record.get("name") != NAME or record.get("files") != files(path):
        raise ValueError(f"Local changes detected. Preserve them outside the skill and retry. {path}")
    return record


def check_python(python):
    required = dict(
        line.split("==") for line in (ROOT / "requirements.txt").read_text("utf-8").splitlines() if line
    )
    code = (
        "from importlib.metadata import version\nimport "
        + ", ".join("PIL" if p == "pillow" else p for p in required)
        + "\nfor p,v in "
        + repr(required)
        + ".items():\n if version(p)!=v: raise SystemExit('Dependency mismatch: '+p)"
    )
    subprocess.run([str(python), "-I", "-B", "-c", code], check=True)


def setup():
    path = env_dir()
    python = interpreter(path)
    if path.exists():
        check_python(python)
        return python
    path.parent.mkdir(exist_ok=True, parents=True)
    # Create the venv in its final location because entry points can contain absolute paths.
    path.mkdir()
    try:
        with tempfile.TemporaryDirectory() as bootstrap:
            uv = shutil.which("uv")
            if not uv and not (3, 11) <= sys.version_info[:2] <= (3, 13):
                print("Bootstrapping uv in a temporary directory for Python 3.13", flush=True)
                subprocess.run(
                    [
                        sys.executable,
                        "-I",
                        "-m",
                        "pip",
                        "install",
                        "--target",
                        bootstrap,
                        "--only-binary=:all:",
                        "uv==0.14.0",
                    ],
                    check=True,
                )
                uv = str(next(Path(bootstrap).rglob("uv.exe" if os.name == "nt" else "uv")))
                if not Path(uv).is_file():
                    uv = str(Path(bootstrap) / "bin" / "uv")
            if uv:
                subprocess.run([uv, "venv", "--no-project", "--python", "3.13", str(path)], check=True)
                installer = [uv, "pip", "install", "--python", str(python)]
            else:
                subprocess.run([sys.executable, "-I", "-m", "venv", str(path)], check=True)
                installer = [str(python), "-I", "-m", "pip", "install"]
            subprocess.run(
                [*installer, "--only-binary=:all:", "-r", str(ROOT / "requirements.txt")], check=True
            )
        check_python(python)
        return python
    except BaseException:
        # Only the previously absent venv this process just created can be removed.
        if not link(path) and path.resolve().parent == env_dir().parent.resolve():
            shutil.rmtree(path)
        raise


def install():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=["codex", "antigravity", "both"], required=True)
    for key, path in targets().items():
        parser.add_argument(
            "--" + key + "-root", type=Path, default=path, help="Override the skills directory"
        )
    parser.add_argument(
        "--dry-run", action="store_true", help="Check destination ownership without writes or downloads"
    )
    args = parser.parse_args()
    if not re.fullmatch("voxel-forge-[a-z0-9-]+", NAME) or not re.fullmatch(r"\d+\.\d+\.\d+", VERSION):
        parser.error("Invalid package name or version")
    desired = [
        getattr(args, key + "_root").expanduser().resolve() / NAME
        for key in targets()
        if args.target in (key, "both")
    ]
    for dest in desired:
        if any(other == dest or dest in other.parents for other in desired if other is not dest):
            parser.error("Choose distinct, non-nested agent folders")
        if ROOT == dest or ROOT in dest.parents or dest in ROOT.parents or dest in env_dir().parents:
            parser.error("Extract the download outside the agent skills directories first")
        if dest.exists() or link(dest):
            verify(dest)
    payload = list(source_files())
    expected = {
        f.relative_to(ROOT).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest() for f in payload
    }
    print(NAME, VERSION, "\nRuntime", env_dir(), flush=True)
    for dest in desired:
        print("Target", dest, flush=True)
    if args.dry_run:
        return
    python = setup()
    installed = []
    # All destinations are checked before starting. Keep old copies until both copies pass.
    from contextlib import ExitStack

    with ExitStack() as stack:
        jobs = []
        for dest in desired:
            dest.parent.mkdir(exist_ok=True, parents=True)
            if dest.is_dir() and verify(dest)["files"] == expected:
                print("Already current", dest)
                continue
            temp = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=dest.parent)))
            stage = temp / "new"
            for name in expected:
                out = stage / name
                out.parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(ROOT / name, out)
            if files(stage) != expected:
                raise ValueError("Payload changed while staging")
            record = {"name": NAME, "version": VERSION, "files": expected}
            (stage / MARKER).write_text(json.dumps(record, indent=2), "utf-8")
            verify(stage)
            jobs.append((dest, stage, temp / "old"))
        try:
            for dest, stage, backup in jobs:
                if dest.exists() or link(dest):
                    verify(dest)
                    dest.rename(backup)
                installed.append((dest, stage, backup))
                stage.rename(dest)
                verify(dest)
        except BaseException:
            for dest, stage, backup in reversed(installed):
                if dest.exists() and not stage.exists():
                    dest.rename(stage)
                if backup.exists():
                    backup.rename(dest)
            raise
    print("Ready", python, flush=True)
    subprocess.run([str(python), "-B", str(desired[0] / "run.py"), "doctor"], check=True)


if __name__ == "__main__":
    try:
        install()
    except (OSError, ValueError, subprocess.CalledProcessError, StopIteration) as exc:
        raise SystemExit(f"Installation stopped. {exc}")
