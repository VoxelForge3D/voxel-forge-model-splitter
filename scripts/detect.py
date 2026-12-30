"""Read-only discovery. Never start a GUI, scan an entire disk or inspect an agent config."""

from pathlib import Path
import os
import re
import shutil
import sys

# PATH commands, typical Windows installations, macOS application bundles.
TOOLS = {
    "blender": (
        ["blender"],
        ["Blender Foundation/Blender */blender.exe", "Blender */blender.exe"],
        ["Blender*/Contents/MacOS/Blender"],
    ),
    "freecad": (
        ["freecad", "FreeCAD"],
        ["FreeCAD*/bin/FreeCAD.exe", "FreeCAD*/bin/freecad.exe"],
        ["FreeCAD*/Contents/MacOS/FreeCAD"],
    ),
    "fusion": (
        ["Fusion360", "Fusion"],
        ["Autodesk/webdeploy/production/*/Fusion360.exe", "Autodesk/Fusion*/Fusion360.exe"],
        ["Autodesk Fusion*/Contents/MacOS/Autodesk Fusion*"],
    ),
    "anycubic": (
        ["AnycubicSlicerNext", "anycubic-slicer-next"],
        ["AnycubicSlicerNext/AnycubicSlicerNext.exe"],
        ["AnycubicSlicerNext*/Contents/MacOS/AnycubicSlicerNext"],
    ),
    "orca": (
        ["orca-slicer", "OrcaSlicer"],
        ["OrcaSlicer*/orca-slicer.exe", "OrcaSlicer*/OrcaSlicer.exe"],
        ["OrcaSlicer*/Contents/MacOS/OrcaSlicer"],
    ),
    "prusa": (
        ["prusa-slicer-console", "prusa-slicer", "PrusaSlicer"],
        ["Prusa3D/PrusaSlicer*/prusa-slicer*.exe", "PrusaSlicer*/prusa-slicer*.exe"],
        ["PrusaSlicer*/Contents/MacOS/PrusaSlicer"],
    ),
    "bambu": (
        ["bambu-studio", "bambu-studio-bin", "BambuStudio"],
        ["Bambu Studio*/bambu-studio.exe", "BambuStudio*/bambu-studio.exe"],
        ["BambuStudio*/Contents/MacOS/BambuStudio"],
    ),
    "cura": (
        ["cura", "UltiMaker-Cura", "Ultimaker-Cura"],
        ["UltiMaker Cura*/UltiMaker-Cura.exe", "Ultimaker Cura*/Cura.exe"],
        ["UltiMaker Cura*/Contents/MacOS/UltiMaker-Cura"],
    ),
}


def usable(path):
    return path.is_file() and os.access(path, os.X_OK)


def latest(paths):
    def key(p):
        versions = re.findall(r"\d+(?:\.\d+)+", p.as_posix())
        return (tuple(map(int, versions[-1].split("."))) if versions else (), p.stat().st_mtime)

    return max((p for p in paths if usable(p)), key=key, default=None)


def discover(name):
    override = os.getenv("VF_" + name.upper())
    if override:
        path = Path(override).expanduser()
        if path.is_absolute() and usable(path):
            return path, "override"
        return None, "invalid override"
    if name == "freecad_python":
        cad, _ = discover("freecad")
        if cad:
            for exe in ("python.exe", "python3", "python"):
                for base in (
                    cad.parent,
                    cad.parent.parent / "Resources" / "bin",
                    cad.parent.parent / "bin",
                ):
                    if usable(base / exe):
                        return base / exe, "bundled"
        return None, "set VF_FREECAD_PYTHON if FreeCAD is importable"
    commands, windows, mac = TOOLS[name]
    for command in commands:
        match = shutil.which(command)
        if match and Path(match).is_absolute() and Path(match).parent.resolve() != Path.cwd().resolve():
            return Path(match), "PATH"
    if os.name == "nt":
        bases = [
            Path(os.environ[k])
            for k in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)", "LOCALAPPDATA")
            if os.getenv(k)
        ]
        if os.getenv("LOCALAPPDATA"):
            bases.append(Path(os.environ["LOCALAPPDATA"]) / "Programs")
        patterns = windows
    elif sys.platform == "darwin":
        bases = [Path("/Applications"), Path.home() / "Applications"]
        patterns = mac
    else:
        bases = [Path("/opt"), Path.home() / ".local" / "bin", Path("/snap/bin")]
        patterns = [x for c in commands for x in (c, c + "*/" + c, c + "*/bin/" + c)]
    found = latest(p for base in set(bases) if base.is_dir() for pat in patterns for p in base.glob(pat))
    return (found, "installation") if found else (None, "not found")


def required(name):
    path, source = discover(name)
    if not path:
        raise ValueError(
            f"{name} unavailable ({source}). Set VF_{name.upper()} to an absolute executable path."
        )
    return str(path)


def anycubic_root():
    if os.getenv("VF_ANYCUBIC_DATA"):
        return Path(os.environ["VF_ANYCUBIC_DATA"]).expanduser()
    base = (
        Path(os.getenv("APPDATA", Path.home() / "AppData/Roaming"))
        if os.name == "nt"
        else Path.home() / ("Library/Application Support" if sys.platform == "darwin" else ".config")
    )
    return base / "AnycubicSlicerNext"
