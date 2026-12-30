# Local workflow

Treat the directory containing this skill's `SKILL.md` as the package root. The examples below use `python run.py` in that directory for brevity. For real jobs, work outside the skill and point Python at the absolute `run.py` there. Substitute `uv run --no-project --python 3.13 python` or `py -3` if needed. Use fresh output paths. Each skill ships its own helper scripts.

## Environment and application choice

Run `python run.py doctor` first. If dependencies are missing, use `install.py` from a fresh release of `voxel-forge-model-splitter`. Use `doctor --json` locally to resolve paths. Do not publish its output. Read `python run.py --help` for the commands this package provides.

- Detection checks explicit absolute overrides, PATH and typical installation folders. Overrides are `VF_BLENDER`, `VF_FREECAD`, `VF_FREECAD_PYTHON`, `VF_FUSION`, `VF_ANYCUBIC`, `VF_ORCA`, `VF_PRUSA`, `VF_BAMBU` and `VF_CURA`. Set `VF_ANYCUBIC_DATA` to the slicer's data directory if needed. An invalid override disables that tool until corrected.
- Choose FreeCAD for dimensioned parts, Blender for mesh and sculpting work, and authorized Fusion for suitable native jobs. Respect a requested tool and file history. A detected executable does not establish a live connection, an available license or a working embedded Python. Confirm the user has the appropriate rights for the job. Keep model files local unless the user authorizes another workflow.
- Start FreeCAD Python from the detected `freecad_python` with `-X utf8 -B model.py PATH_TO_SCRIPTS OUTPUT_DIRECTORY`. For Blender use `--background --factory-startup --disable-autoexec --python-exit-code 1 --python model.py -- PATH_TO_SCRIPTS OUTPUT_DIRECTORY`. Run only reviewed scripts. Keep native modules in the application's own Python.
- Prefer an existing authorized Fusion MCP integration. With explicit permission and a known local server, `python run.py fusion --port PORT` reads status from `127.0.0.1`. Check the active document, pending commands, modifications and scope before any edit. A reviewed local `--script FILE --document "EXACT NAME"` requests read-only execution. Only add `--edit` for an authorized edit to that document. Never infer permission from a port, enable a server, change settings, upload a job or retry an uncertain operation automatically. Verify the resulting document and native export.
- With another slicer, import the STL manually using a trusted printer, nozzle, process and material preset. Check first layer including brim, exclusions and supports. Record actual settings, estimates and warnings, or flag the check as pending.

## Reference measurements

Use a ruler in the plane of the feature and a camera square to the surface. Prefer direct readings and long reference spans. Keep original pixels. Separate depth planes and check perspective, distortion and parallax. Record feature, value, source, confidence and the consequence if wrong. Keep an independent dimension as a check.

```sh
python run.py measure examples/scale.json
```

Copy `examples/scale.json` outside this folder. Supply measured pixel endpoints in `segments`. Two marks and `distance_mm` give a local scale. For perspective correction use four or more non-collinear `reference_px` points spread over a single plane and matching `reference_mm` coordinate pairs instead of `distance_mm`. The 5th–95th percentile range reflects simulated marking variation only. It excludes lens error, ruler accuracy and parallax. A zero residual with four controls says little about hidden features.

## Match the machine

```sh
python run.py profiles
python run.py profiles --profile standard-04
python run.py fit model.stl --profile standard-04 --pose 0 0 0 --pose 90 0 0 --load 1 0 0 --out poses
python run.py check model.stl --size 60 18 6 --tolerance 0.05
python run.py views model.stl views --views front right top iso --px 800
```

Copy a JSON from `profiles/` into the job. Set a label, volume XYZ, margin at each XY edge, nozzle, line width, layer height, material and per-side clearance, all lengths in mm. Pass its path after `--profile`. The three supplied files are synthetic geometry examples. They contain no temperatures or firmware commands. A rectangular envelope is only a screen. Use a conservative inscribed area for a round bed. Reserve extra space for clamps, brims, a tower and inaccessible areas. Verify actual deposition in the slicer.

`fit` checks size, closure, winding, expected body count, planar contact, downward area and the absolute Z fraction of each supplied tension vector. It reports every pose and exports those fitting the usable volume. The angle is measured from horizontal and defaults to 45 degrees for screening only. Higher alignment with Z can indicate risk of interlayer separation. Consider bending at roots and the continuous perimeter path. No rating of mechanical strength follows from this check. `check` adds a FreeCAD mesh inspection including self-intersections. `views` creates orthographic Blender renders. Inspect the underlying geometry when assumptions are uncertain.

## Slicing and physical checks

```sh
python run.py profiles --anycubic
python run.py slice model.stl --presets "MACHINE" "PROCESS" "FILAMENT" --out trial
python run.py layers trial/1/plate_1.gcode layers 1 5
```

Replace the three quoted names with exact, compatible local presets. Use trusted JSON profiles without post-processing. The adapter supports Anycubic Slicer Next and single-material STL jobs. Optional `--support preset|normal|tree|off` and `--walls N` override the selected settings. Inspect `comparison.json`, effective settings, warnings and slicer preview. Review exclusion polygons, first-layer limits, maximum height and any `review_required` entry. A first-layer estimate reconstructed from extrusion paths requires visual confirmation. Support mass is approximate and included in the total when available. Empty estimates mean unknown. `layers` assumes absolute XY and relative extrusion with compatible comments and arcs.

Compare the same profile across poses, then compare alternative settings only as needed. Inspect bridges, first unsupported islands, wall count, seam placement, cooling, support removal and assembly directions. Preserve likeness and function before optimizing time and waste. Verify critical joints with a small physical sample at the real pose. Separate simulated estimates from physical results. Keep logs, G-code, personal preset names, paths, customer data and temporary job files outside the public package. Never start a print from this workflow.
