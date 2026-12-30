"""Create an offline, interactive assembly viewer."""

import argparse, json, base64
from pathlib import Path
import numpy as np
from formats import cargar, check


def caso(carpeta):
    info = json.loads((carpeta / "revision.json").read_text(encoding="utf8"))
    vista = carpeta / "view.json"
    op = json.loads(vista.read_text(encoding="utf8")) if vista.exists() else {}
    partes, _ = cargar(carpeta / "assembly.3mf")
    check(len(partes) == len(info["parts"]), "Assembly does not match the revision")
    check(sum(len(p.malla.faces) for p in partes) <= 450000, "Use a lower-resolution copy for viewing.")
    limites = np.array([p.malla.bounds for p in partes])
    centro = (limites[:, 1].max(0) + limites[:, 0].min(0)) / 2
    tam = limites[:, 1].max(0) - limites[:, 0].min(0)
    vectores = (limites.mean(1) - centro) * 1.15
    if len(partes) == 2 and info["joints"]:
        u = info["joints"][0]
        n = np.array(u["keys"][0]["axis"])
        vectores[u["side_A"] - 1] = -n * max(tam) * 0.22
        vectores[u["side_B"] - 1] = n * max(tam) * 0.22
    if len(partes) == 2 and info["inlays"]:
        vectores[1] = np.array(info["inlays"][0]["outward_normal"]) * max(tam) * 0.48
        vectores[0] *= 0
    parts = []
    for i, (e, p) in enumerate(zip(partes, info["parts"])):
        mesh = e.malla
        data = np.hstack([mesh.triangles.reshape(-1, 3) - centro, mesh.face_normals.repeat(3, axis=0)])
        detail = op.get(p["id"], {})
        parts.append(
            dict(
                id=p["id"],
                name=detail.get("name", p["name"]),
                color=detail.get("color", p["preview_color"]),
                dimensions=p["print_size_mm"],
                mov=detail.get("mov", vectores[i].tolist()),
                data=base64.b64encode(data.astype("<f4").tobytes()).decode("ascii"),
            )
        )
    return dict(
        title=op.get("title", carpeta.name),
        group=op.get("group", "FDM assembly"),
        detail=op.get("detail", "Slice each STL independently. Check clearances on a fit coupon first."),
        dimensions=tam.tolist(),
        parts=parts,
        angle=op.get("angle", [0.45, 0.34]),
        warning=bool(info["pending"]),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    plantilla = Path(__file__).with_name("viewer.html").read_text(encoding="utf8")
    data = json.dumps(
        [caso(x) for x in args.folders], ensure_ascii=True, allow_nan=False, separators=(",", ":")
    ).replace("<", r"\u003c")
    with args.out.open("x", encoding="utf8") as f:
        f.write(plantilla.replace("/*MODELOS*/[]", data))
    print(args.out)
