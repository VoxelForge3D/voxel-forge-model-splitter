"""Fit coupon with one D key and a round pin. Functional faces up."""

from pathlib import Path
from types import SimpleNamespace
import argparse, tempfile
import numpy as np
import manifold3d as md
import trimesh as tm
from formats import check, to_mesh, solid
from joints import colocar, matriz, inter, ok


def fabricar(destino, diameter, length, clearances):
    check(not destino.exists(), "Choose a new folder")
    check(
        2.4 <= diameter <= 12
        and 1.5 <= length <= 15
        and 1 <= len(clearances) <= 6
        and all(0.04 <= j <= 0.65 for j in clearances),
        "Coupon dimensions outside allowed range",
    )
    radio = diameter / 2
    ancho = diameter + 7
    paso = diameter + 9
    esp = length + 2
    largo_base = paso + ancho + 4
    p = [(np.array([x, ancho / 2]), radio, length) for x in (ancho / 2, ancho / 2 + paso)]
    b = md.Manifold.cube([largo_base, ancho, esp])
    a = md.Manifold.cube([largo_base, ancho, 3]).translate((0, 0, -3))
    instrucciones = [
        "FDM fit coupon",
        "",
        f"Nominal diameter {diameter:g} mm · length {length:g} mm · center distance {paso:g} mm.",
        "Print at 100% with the intended presets. Keep the exported orientations.",
        "Dots identify variants. Turn the pin plate over, align the D and start with the largest gap.",
        "Check seating and play. Test a section of the real joint if the orientation changes.",
        "",
    ]
    archivos = {}
    for i, g in enumerate(sorted(set(clearances)), 1):
        op = SimpleNamespace(clearance=g, gap=0.35, joint="integrated")
        macho, hembra, _, _ = colocar(a, b, matriz([0, 0, 1], 0), p, op)
        check(inter(macho, hembra) < 1e-6, "Coupon interference")
        for j in range(i):
            pos = (largo_base - 1.9, ancho / 2 + (j - (i - 1) / 2) * 1.65, -0.2)
            hembra = ok(hembra - md.Manifold.cylinder(1.0, 0.60, 0.60, 24).translate(pos))
        archivos["Pins"] = macho.translate([0, 0, 3])
        name = f"{i}_gap_{g:.3f}".rstrip("0")
        archivos[name] = hembra.rotate([180, 0, 0]).translate([0, ancho, esp])
        instrucciones.append(f"{i} dot(s) · {g:g} mm per side · Ø round hole {diameter + 2 * g:.3f} mm.")
    destino.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=destino.parent) as temp:
        raiz = Path(temp) / "prueba"
        raiz.mkdir()
        for name, m in archivos.items():
            stl = raiz / (name + ".stl")
            to_mesh(m.simplify(1e-6)).export(stl)
            valida = solid(tm.load_mesh(stl))
            check(abs(m.volume() - valida.volume()) < 0.003, "Check the exported STL")
        (raiz / "COUPON.txt").write_text("\n".join(instrucciones) + "\n", encoding="utf-8")
        raiz.rename(destino)
    print(*instrucciones, sep="\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--diameter", type=float, default=4.0)
    p.add_argument("--length", type=float, default=4.0)
    p.add_argument("--clearances", type=float, nargs="+", default=[0.15, 0.20, 0.25])
    opt = p.parse_args()
    fabricar(opt.out, opt.diameter, opt.length, opt.clearances)
