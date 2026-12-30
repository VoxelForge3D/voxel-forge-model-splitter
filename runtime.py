"""Runtime layout for a single Voxel Forge skill. Only the standard library is required here."""

from pathlib import Path
from hashlib import sha256
import os

ROOT = Path(__file__).resolve().parent
NAME = (ROOT / "SKILL.md").read_text("utf-8").split("\nname: ", 1)[1].splitlines()[0].strip()
VERSION = (ROOT / "VERSION").read_text("ascii").strip()
LOCK = sha256((ROOT / "requirements.txt").read_bytes()).hexdigest()[:12]


def data_home():
    base = os.getenv("LOCALAPPDATA") if os.name == "nt" else os.getenv("XDG_DATA_HOME")
    return (
        Path(
            os.getenv("VOXEL_FORGE_HOME")
            or Path(base or Path.home() / ".local" / "share") / "VoxelForge" / "skills"
        )
        .expanduser()
        .resolve()
    )


def env_dir():
    return data_home() / NAME / ("v" + VERSION + "-" + LOCK)


def interpreter(path):
    return path / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def targets():
    codex = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex")
    ag = Path.home() / ".gemini" / "config" / "skills"
    return {"codex": codex / "skills", "antigravity": ag}
