"""Render orthographic STL views with Blender."""

from pathlib import Path
import argparse
import sys
import math
import json
import bpy
from mathutils import Vector, Quaternion

directions = {
    "front": (0, -1, 0),
    "right": (1, 0, 0),
    "top": (0, 0, 1),
    "bottom": (0, 0, -1),
    "back": (0, 1, 0),
    "left": (-1, 0, 0),
    "iso": (1, -1.7, 1.15),
}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("model", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument(
        "--views", dest="views", choices=directions, nargs="+", default=["front", "right", "top", "iso"]
    )
    p.add_argument("--width-mm", dest="ancho_mm", type=float, help="Frame width (mm)")
    p.add_argument("--px", type=int, default=800)
    p.add_argument(
        "--color", type=float, nargs=3, default=[0.20, 0.47, 0.68], help="Linear RGB values in [0,1]"
    )
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    if not a.model.is_file() or a.model.suffix.lower() != ".stl" or not 128 <= a.px <= 4096:
        p.error("Check the STL and image resolution")
    if not bpy.app.background:
        raise RuntimeError("Render in a separate background process")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.stl_import(
        filepath=str(a.model.resolve()), use_scene_unit=False, forward_axis="Y", up_axis="Z"
    )
    (o,) = bpy.context.selected_objects
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(28), keep_sharp_edges=False)
    vertices = [o.matrix_world @ pt.co for pt in o.data.vertices]
    center = sum((o.matrix_world @ Vector(c) for c in o.bound_box), Vector()) / 8
    radius = max((v - center).length for v in vertices)
    width = a.ancho_mm or 2.25 * radius
    if width <= 0 or not math.isfinite(width):
        p.error("Check the dimensions")
    scene = bpy.context.scene
    cam = bpy.data.cameras.new("Orthographic")
    cam.type = "ORTHO"
    cam.ortho_scale = width
    cam.clip_start = 0.001
    cam.clip_end = radius * 12 + 1
    c = bpy.data.objects.new("Camera", cam)
    scene.collection.objects.link(c)
    scene.camera = c
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = scene.render.resolution_y = a.px
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "Standard"
    sh = scene.display.shading
    sh.light = "STUDIO"
    sh.studio_light = "paint.sl"
    sh.color_type = "SINGLE"
    sh.single_color = a.color
    sh.show_cavity = True
    sh.cavity_type = "WORLD"
    sh.curvature_ridge_factor = 1.05
    sh.curvature_valley_factor = 1.12
    sh.show_specular_highlight = True
    scene.display.render_aa = "16"
    a.out.mkdir(parents=True, exist_ok=False)
    record = dict(centro_mm=list(center), ancho_cuadro_mm=width, px_por_mm=a.px / width, views={})
    for name in a.views:
        direction = Vector(directions[name]).normalized()
        c.location = center + direction * (4 * radius)
        if name in ("top", "bottom"):
            q = Quaternion((1, 0, 0), 0 if name == "top" else math.pi)
        else:
            q = (-direction).to_track_quat("-Z", "Y")
        c.rotation_euler = q.to_euler()
        right = q @ Vector((1, 0, 0))
        up = q @ Vector((0, 1, 0))
        if width < 2 * radius and any(
            max(abs((v - center).dot(right)), abs((v - center).dot(up))) >= width / 2 for v in vertices
        ):
            raise ValueError("Object exceeds frame. Increase --width-mm.")
        record["views"][name] = dict(right=list(right), top=list(up))
        scene.render.filepath = str((a.out / (name + ".png")).resolve())
        bpy.ops.render.render(write_still=True)
    (a.out / "views.json").write_text(json.dumps(record, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
