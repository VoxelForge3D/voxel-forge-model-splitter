![Voxel Forge Model Splitter](assets/banner.png)

# Voxel Forge Model Splitter

**English** · [Español](README.es.md) · [Installation](INSTALL.md) · [v0.1.1](CHANGELOG.md) · [Voxel Forge](https://voxelforge.org/)

Turn a colored assembly, a painted surface or a plain solid into printable parts. Check the seams, keys and individual orientations in a local viewer.

**[Download Model Splitter · v0.1.1 ZIP](https://github.com/VoxelForge3D/voxel-forge-model-splitter/releases/download/v0.1.1/voxel-forge-model-splitter-v0.1.1.zip)** · [Release notes](https://github.com/VoxelForge3D/voxel-forge-model-splitter/releases/tag/v0.1.1) · [All skills](https://github.com/VoxelForge3D/voxel-forge-3d-printing-skills)

## What you can make

A lighthouse with three colors, six printable solids and five keyed joints. The example includes the source 3MF and generates oriented STLs, assembly.3mf, ASSEMBLY.txt and revision.json.

![Example output from the included demo](assets/example.png)

A painted region can have zero thickness. Supported planar regions become fitted inlays. Curved paint, textures, gradients and some slicer modifiers require modeling or inspection. A keyed joint may still need retention or glue.

[Download the interactive 3D example](https://github.com/VoxelForge3D/voxel-forge-model-splitter/releases/download/v0.1.1/Lighthouse.html) · Open the HTML file locally. Drag to rotate and use the slider to check the assembly.

## Install on Windows

The example uses the installed Python dependencies. A separate CAD application is optional for complex curved seams. The local HTML viewer works offline.

1. Install [Codex](https://developers.openai.com/codex/quickstart/) or [Antigravity](https://antigravity.google/download) and [uv](https://docs.astral.sh/uv/getting-started/installation/) or Python 3.10+ with pip. See the [full setup guide](INSTALL.md) for downloads and configuration.
2. Extract the skill ZIP outside your agent folders. Open PowerShell in the folder with `SKILL.md`. Internet access is needed to fetch dependencies.
3. Choose **one** command.

```powershell
.\install.cmd codex
.\install.cmd antigravity
.\install.cmd both
```

The installer creates a private Python environment for the skill. Both clients share it. Install CAD programs and slicers separately. Restart your client or open a new session after installation.

## Try it

```powershell
.\run.cmd doctor
.\run.cmd demo demo
.\run.cmd viewer demo --out assembly.html
.\run.cmd coupon --out coupon
```

Run these from the extracted skill folder. Expect `Dependencies OK`. The demo creates a new directory. Use a fresh output name on subsequent runs.

## Ask your agent

In Codex, start the prompt with `$voxel-forge-model-splitter`. In Antigravity, mention the skill by name. Attach the relevant source files.

> Separate this 3MF by color so I can print each part in one material. Hide the seams, add alignment keys where practical, and show me the assembly and a fit test.

## Before printing

Run `.\run.cmd profiles` and adapt a copy of a JSON profile to your build volume, margins, nozzle, line width, material and clearance. Check orientation against actual loads. Inspect the sliced layers and test critical fits physically.

Automatic slicing supports compatible local Anycubic Slicer Next presets. OrcaSlicer, PrusaSlicer, Bambu Studio and Cura are detected for manual use. Fusion MCP is optional. The tools never submit a print job.

For an isolated installation test, run `python tests/smoke.py --demo`. See the [technical workflow](references/workflow.md) for commands, measurement methods and limits.

---

Software and instructions · [MIT](LICENSE) · [Brand assets](BRAND.md) · [Voxel Forge](https://voxelforge.org/) · Santa Cruz de la Sierra, Bolivia
