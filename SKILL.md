---
name: voxel-forge-model-splitter
description: Separate an existing STL or 3MF into printable parts by material, color, body or cut plane. Use for oversized objects, multicolor prints on single-material machines, fitted inlays, alignment keys, dowels and assembly verification. Also for dividir modelos, separar por colores, encastres y ensamble FDM.
---

# Voxel Forge Model Splitter

Use the user's language. Preserve the original model and common coordinate system. Work in new job folders. If asked for an inspection, stop at the inventory. For a split, deliver printable solids and a verifiable assembly. Read [the local workflow](references/workflow.md) for setup, profiles and slicer checks.

## Inspect first

Run `python run.py split source.3mf --mode inspect`. Check scale, bounds, closed shells, instances, face assignments, materials, extruders, warnings and blockers. STL is assumed to be mm. Use `--scale 25.4` only for confirmed inches. 3MF uses the declared unit. Check photos and a known dimension. `--assembled` requires stored assembly transforms for every component. A plate layout alone cannot establish the assembly.

- For a colored model, preserve visible boundaries. Separate physical parts even when several share a color. Distinguish already separate bodies, through-color boundaries, planar painted regions, curved paint, textures and layer changes. Check overlapping bodies and modifiers in the source application. Never run embedded code.
- For a plain model compare seams at folds, edges, section changes and concealed areas. Avoid faces, threads, holes, contact surfaces and highly stressed regions. Balance likeness, assembly access, load path, seam visibility, bed fit, support access, time and material. Check the entire part as a baseline. Repeat cuts where necessary.
- For photos alone, plan partitions and indicate missing scale or geometry. Obtain or construct a real mesh before claiming physical separation.

## Generate candidates

Run from the package root or use the absolute path to its `run.py`. Select a verified printer profile for the job. The example uses a generic test profile.

```sh
python run.py split examples/lighthouse.3mf --mode colors --profile standard-04 --out parts
python run.py split model.stl --plane 0 0 1 30 --joint loose --profile standard-04 --out revision2
python run.py coupon --diameter 4 --length 4 --clearances 0.15 0.20 0.25 --out test
python run.py viewer parts --out assembly.html
```

- `--mode auto` tries bodies, planar color boundaries, inlays and candidate cuts on one uncolored solid. `colors` requires multiple assignments. `bodies` skips the automatic single-solid plane search. For a plane give a normal and a signed offset from the common origin in mm. Repeat `--plane` to affect all crossed bodies. Isolate a body first for a local cut. Use either `--bed X Y Z` in usable mm or `--profile`.
- Default to `--joint integrated` on viable new seams. The first key has a D flat. `--joint loose` generates sockets and separate pins. Use `--joint none` for pre-keyed, moving or independent parts or on request. `--count 2` requests up to two locating points per joint. Confirm torque control and withdrawal direction. Sliding alignment can require adhesive or a specified retention feature.
- `--diameter` and `--length` can fix key dimensions. `--wall 1.3`, `--gap 0.35` for axial relief and `--inlay 1.6` for pocket depth are starting values in mm. `--clearance 0.20` means 0.20 mm per side, 0.40 mm diametral. Explicit clearance and line width override a profile. Check wall reserve, neighboring seats, insertion travel, first-layer expansion and overhangs. Use a coupon with the same print pose and material. The supplied coupon uses vertical pins.
- For gradients, curved paint, inaccessible joints or a failed split, rebuild a boundary and matching seat in Blender or CAD where practical. Preserve the colored reference. Recheck silhouette and interface. Report unresolved regions and avoid presenting partial geometry as complete.

## Verify delivery

Inspect `revision.json`, `ASSEMBLY.txt`, `assembly.3mf` and each oriented STL. A return code of 2 with a revision indicates pending review. Check `pending`, `warnings`, `verification`, each `assembly_to_stl` transform and the actual insertion sequence, including neighbors. The offline exploded viewer is illustrative. Reopen individual STLs and the assembly, compare exterior, identities, gaps, volume and overlap. Slice each part with the job profile, check joint layers and sum only the simulated print strategy. Deliver parts, assembly, key sizes and clearances, color map, fit test when needed and a useful view. The reference 3MF omits original slicer settings and painting history.
