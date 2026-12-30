# Installation and printer setup

[Español](INSTALL.es.md) · [Catalog](https://github.com/VoxelForge3D/voxel-forge-3d-printing-skills) · [Voxel Forge](https://voxelforge.org/)

## 1. Choose your tools

Install [Codex](https://developers.openai.com/codex/quickstart/) or [Google Antigravity](https://antigravity.google/download) and sign in. You can use both. We tested the packages on Windows. The Python installer accepts custom paths for other environments. You can download the public ZIP without Git or a GitHub account.

| Task | Software | Setup |
|---|---|---|
| Mechanical Design example | [FreeCAD](https://www.freecad.org/download/) | Install the desktop build. Its Python interpreter must be able to import FreeCAD. The Windows build we tested has `bin/python.exe`. |
| Organic Modeling example or rendered views | [Blender](https://www.blender.org/download/) | Use a current desktop build with STL support. Launch it once to finish setup. |
| Split an STL or 3MF | The packages installed by Model Splitter | The lighthouse example works without a CAD application, slicer or printer. Use a browser for the offline viewer. |
| Native Fusion jobs | [Autodesk Fusion](https://www.autodesk.com/products/fusion-360/overview) | Optional. Use an account appropriate for the job and a permitted local MCP connection. |
| Slicer estimates | [Anycubic Slicer Next](https://www.anycubic.com/slicerNextDownload) | Optional. Open the application and set up your printer, nozzle, material and process. |

## 2. Choose one Python launcher

- **Recommended on Windows**. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) with the command below. Reopen PowerShell and check `uv --version`. Skip installation if it is already available.
- **Alternative**. Install [Python for Windows](https://www.python.org/downloads/windows/) 3.10 or newer with pip. Check `py -3 --version` and `py -3 -m pip --version`. If `py` is missing, use `python`. Python 3.11–3.13 can create a virtual environment directly. Other supported launcher versions can temporarily bootstrap uv through pip.

```powershell
winget install --id astral-sh.uv -e
```

## 3. Download and install

- **[Model Splitter](https://github.com/VoxelForge3D/voxel-forge-model-splitter/releases/download/v0.1.1/voxel-forge-model-splitter-v0.1.1.zip)** · [v0.1.1](https://github.com/VoxelForge3D/voxel-forge-model-splitter/releases/tag/v0.1.1)

1. Download the chosen skill. Optionally run `Get-FileHash -Algorithm SHA256 .\PACKAGE.zip` with the real file name. Compare with the digest on the release page.
2. Extract the ZIP to a writable folder, for example `C:\VF`, outside the agent skills directories. Open PowerShell in the folder containing `SKILL.md` and `install.cmd`.
3. Review the scripts and run **one** of the commands below. Repeat for other skills as needed. Internet access is required for initial dependency downloads.

```powershell
.\install.cmd codex
.\install.cmd antigravity
.\install.cmd both
```

Each skill installs its pinned dependencies in a separate environment shared by both clients. Native applications, slicer profiles and agent credentials remain under your control.

| Destination | Default |
|---|---|
| Codex | `$CODEX_HOME/skills` if set, otherwise `~/.codex/skills` |
| Antigravity | `~/.gemini/config/skills` |
| Windows runtime | `%LOCALAPPDATA%/VoxelForge/skills/<skill-name>` |

The Python equivalent is `python install.py --target both`. Append `--dry-run` for a preview. Pass the parent skills folder to `--codex-root` or `--antigravity-root` for custom locations. Set `VOXEL_FORGE_HOME` for a custom runtime directory and keep the same value in future sessions. If using uv alone, replace `python` with `uv run --no-project --python 3.13 python` in Python commands.

## 4. Verify the installation

```powershell
.\run.cmd doctor
.\run.cmd demo demo
.\run.cmd profiles
```

Expect `Dependencies OK`. Missing optional tools are reported individually. The demo creates a new folder called `demo`. Use a different output name for a repeat. Mechanical Design generates a link in FCStd, STEP and STL. Organic Modeling generates a pumpkin in BLEND and STL. Model Splitter generates six STLs and an assembly. Run `.\run.cmd viewer demo --out assembly.html` to view the split.

Start a new session in your client. If needed, restart the client. Invoke the skill by the name in its README. Use a separate folder for jobs.

## 5. Configure your printer

Copy `profiles/standard-04.json` to your project as `my-printer.json`. Edit the copy. Set the rectangular build volume, XY margin at each edge, nozzle, line width, layer height, material and per-side clearance. Use mm and decimal points. With a 220 × 220 × 250 mm volume and a 5 mm margin, the geometric check uses 210 × 210 × 250 mm. For a round bed choose a rectangle inside it. Check clips and exclusions in your slicer.

```powershell
.\run.cmd profiles --profile .\my-printer.json
.\run.cmd fit .\part.stl --profile .\my-printer.json --pose 0 0 0 --pose 90 0 0 --load 1 0 0 --out poses
```

Replace the paths with your own. `--load` is a direction in the model's axes. Compare size, surface contact, downward faces and alignment with the layer normal. Strength and fit require physical tests. A clearance of 0.20 mm per side adds 0.40 mm to a round hole diameter. Test a coupon in the intended orientation and material.

## 6. Optional slicing and Fusion

For Anycubic Slicer Next, substitute three exact compatible local preset names from the first command in the second. Use single-material STL files. Review `comparison.json`, `review_required` and the slicer preview. Check first-layer bounds, supports and machine exclusions, especially if the log reports `calc_exclude_triangles`. No print jobs are transmitted. Keep G-code and logs private.

```powershell
.\run.cmd profiles --anycubic
.\run.cmd slice .\part.stl --presets "MACHINE" "PROCESS" "FILAMENT" --out trial
```

For OrcaSlicer, PrusaSlicer, Bambu Studio or Cura, import the oriented STL, choose your machine and filament, inspect the layers and record estimates manually.

For Fusion, follow [Autodesk's setup instructions](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/Claude-MCP-connector-failing-to-connect-to-Autodesk-Fusion.html). If desired, enable the local MCP server in Preferences. Use the port displayed there. If it is 27182, run `.\run.cmd fusion --port 27182` for a status check. The helper connects locally. No separate MCP entry is required for this check.

## Troubleshooting and updates

- **Tool missing**. Inspect `.\run.cmd doctor --json` locally. Set an override in PowerShell, for example `$env:VF_BLENDER = 'D:\Apps\Blender\blender.exe'` with the real absolute path. Other keys include `VF_FREECAD`, `VF_FREECAD_PYTHON`, `VF_FUSION`, `VF_ANYCUBIC`, `VF_ANYCUBIC_DATA`, `VF_ORCA`, `VF_PRUSA`, `VF_BAMBU` and `VF_CURA`. The data override points to the preset directory. The rest point to executables.
- **Missing package wheel**. Use uv and Python 3.13 on a supported desktop platform. Check network access. Only binary wheels are requested. Leave CAD applications' Python installations intact.
- **Missing skill**. Check the selected client and target. The skill folder should contain `SKILL.md` directly. Restart the client after installation.
- **Update**. Extract a fresh release. Run the same installer with the same target. It stops at unrecognized folders or local edits. Preserve changes before moving a conflicting folder aside.
- **Remove**. Move just the named skill out of the relevant client folder. When neither client uses it, remove only that skill's runtime directory.
- **Report an issue**. Use the affected repository's Issues tab. Include the version, operating system and a minimal example you can share. Remove personal paths, account details, access keys, logs and customer files.
