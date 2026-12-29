"""Put a built car into the web app: compress the GLB (meshopt, 16-bit positions, 12-bit normals) and write the manifest.

    python3 model/tools/publish.py model/out/build      (needs Node: it runs `npx gltfpack`)
"""
import json
import os
import struct
import subprocess
import sys

src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "out", "build")
root = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
dst = os.path.join(root, "public", "models")
raw = os.path.join(src, "fusca-raw.glb")
glb = os.path.join(dst, "fusca.glb")
# -kn keeps the named nodes (one per part, origin on its pivot), -km the named materials; no texture work needed
subprocess.run(["npx", "-y", "gltfpack@0.24", "-i", raw, "-o", glb, "-cc", "-kn", "-km", "-vp", "16", "-vn", "12", "-vt", "12"], check=True)
parts = json.load(open(os.path.join(src, "parts.json"), encoding="utf-8"))["objects"]

# what was really written: every part must be a named node of the packed file, and the manifest carries the
# triangle counts of that file (the packer drops degenerate triangles)
data = open(glb, "rb").read()
chunk = struct.unpack("<I", data[12:16])[0]
gltf = json.loads(data[20:20 + chunk])
by_name = {n.get("name"): i for i, n in enumerate(gltf["nodes"])}


def triangles(node_index):
    node = gltf["nodes"][node_index]
    count = 0
    if "mesh" in node:
        count += sum(gltf["accessors"][p["indices"]]["count"] // 3 for p in gltf["meshes"][node["mesh"]]["primitives"])
    return count + sum(triangles(c) for c in node.get("children", []))


missing = [p["id"] for p in parts if p["id"] not in by_name]
if missing:
    sys.exit(f"parts missing from the packed GLB: {missing}")
for p in parts:
    p["faces"] = triangles(by_name[p["id"]])
empty = [p["id"] for p in parts if not p["faces"]]
if empty:
    sys.exit(f"parts without geometry in the packed GLB: {empty}")
manifest = {
    "name": "Fusca 1965 — VW 1200 reconstruído por código",
    "author": "Victor · forma capturada com Tripo H3.5, superfícies e peças reconstruídas por código no Blender",
    "source": "https://github.com/victorsodre/fusquinha/blob/main/docs/ASSETS.md",
    "sourceYear": 1965,
    "license": "Modelo próprio; referências e licenças em docs/ASSETS.md",
    "licenseUrl": "https://www.volkswagen-newsroom.com/en/vehicle-data-beetle-kaefer-12001200l-profile-19585",
    "changes": "Carroceria ajustada como superfícies lisas sobre a forma de uma geração Tripo H3.5; rodas, vidros, cromados, plataforma, "
               "suspensão, motor e interior modelados por código a partir das medidas da ficha de 1965.",
    "scope": "VW 1200 Sedan (Typ 11), ano-modelo 1965. Medidas gerais da ficha oficial; não é desenho de fábrica nem de peça de reposição.",
    "triangles": sum(p["faces"] for p in parts),
    "objects": parts,
}
json.dump(manifest, open(os.path.join(dst, "fusca-manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"{len(parts)} parts, {manifest['triangles']} triangles -> {glb} ({os.path.getsize(glb) / 1e6:.2f} MB)")
