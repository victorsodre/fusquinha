"""Build public/models/fusca-manifest.json from the lab's parts.json (Tripo 1965 VW 1200 assembly).

Usage: python3 scripts/tripo-manifest.py path/to/parts.json public/models/fusca-manifest.json
The lab pipeline (Blender scripts) lives in ~/Code/tripo/fusca/blender; see docs/ASSETS.md.
"""
import json
import sys

src, dst = sys.argv[1], sys.argv[2]
data = json.load(open(src))
r = lambda v: [round(float(x), 5) for x in v]
objects = []
for o in data["objects"]:
    objects.append({
        "id": o["id"], "group": o["group"], "label": o["label"], "descriptionKey": o["label"],
        "sourceObject": "tripo-h3.5", "faces": int(o["faces"]),
        "min": r(o["min"]), "max": r(o["max"]), "center": r(o["center"]),
        "pivot": r(o["pivot"]), "axis": r(o["axis"]) if o.get("axis") else None,
    })
manifest = {
    "name": "Fusca 1965 — VW 1200 refeito peça por peça na Tripo",
    "author": "Victor (montagem e escala) · Tripo H3.5 (geometria e textura)",
    "source": "https://github.com/victorsodre/fusquinha/blob/main/docs/ASSETS.md",
    "sourceYear": 1965,
    "license": "Geometria gerada na Tripo em conta paga e privada; referências e licenças em docs/ASSETS.md",
    "licenseUrl": "https://www.volkswagen-newsroom.com/en/vehicle-data-beetle-kaefer-12001200l-profile-19585",
    "changes": "Carroceria por foto oficial VW (upscale 4K, H3.5, textura 8K PBR, geometria Ultra), segmentada e regrupada em peças; escala pelo entre-eixos oficial; altura corrigida para 1,500 m; pintura amarela; motor por foto CC BY-SA 4.0; versão web decimada.",
    "scope": "VW 1200 Sedan (Typ 11), ano-modelo 1965. Medidas conferidas contra a ficha oficial; geometria gerada por IA, sem equivalência com peças de reposição.",
    "checks": data["checks"],
    "objects": objects,
}
json.dump(manifest, open(dst, "w"), ensure_ascii=False, indent=1)
print(f"{len(objects)} parts -> {dst}")
