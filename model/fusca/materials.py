"""The one material palette of the car. Names are an API: the web app tunes its shaders by these names.

All materials are plain Principled BSDF values (no textures unless noted), so they export to glTF PBR with the
KHR clearcoat / transmission / emissive-strength extensions and stay tiny.
"""
from __future__ import annotations

import bpy


def srgb(hex_color):
    """'#RRGGBB' (sRGB, as picked on screen) -> linear RGBA tuple for Blender."""
    h = hex_color.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255.0
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return (*out, 1.0)


# name: (sRGB colour, roughness, metallic, extra)
PALETTE = {
    # painted sheet metal
    "paint":          ("#E8B31C", 0.32, 0.0, dict(coat=1.0, coat_roughness=0.04)),   # solar yellow, clear-coated
    "paint_matte":    ("#E8B31C", 0.55, 0.0, {}),                                    # same yellow on hidden/inner faces
    "wheel_white":    ("#E9E5D6", 0.35, 0.0, dict(coat=0.6, coat_roughness=0.08)),   # pearl-white wheel rim
    "black_gloss":    ("#070707", 0.28, 0.0, dict(coat=0.6, coat_roughness=0.08)),   # glossy black enamel
    "black_satin":    ("#0E0E0E", 0.48, 0.0, {}),                                    # chassis and engine tin paint
    "black_matte":    ("#121212", 0.80, 0.0, {}),
    "grey_primer":    ("#6E706F", 0.60, 0.0, {}),
    # bare and plated metal
    "chrome":         ("#F4F4F4", 0.05, 1.0, {}),
    "aluminium":      ("#DADBDC", 0.20, 1.0, {}),                                    # polished bright trim
    "alu_cast":       ("#A2A4A3", 0.58, 1.0, {}),                                    # engine case, gearbox, carburettor
    "steel":          ("#8D8F92", 0.36, 1.0, {}),
    "steel_dark":     ("#2C2D2F", 0.46, 1.0, {}),                                    # black-oxide bolts, springs
    "zinc":           ("#B9A66E", 0.42, 1.0, {}),                                    # yellow-passivated hardware
    "brass":          ("#B4913F", 0.30, 1.0, {}),
    "copper":         ("#B87645", 0.32, 1.0, {}),
    "exhaust":        ("#5F5A53", 0.62, 1.0, {}),                                    # heat-stained steel
    "reflector":      ("#F6F6F6", 0.10, 1.0, {}),                                    # headlight bowl
    # rubber and plastic
    "rubber":         ("#0C0C0C", 0.86, 0.0, {}),                                    # tyres, mats
    "rubber_seal":    ("#111111", 0.62, 0.0, {}),                                    # window and door seals, hoses
    "whitewall":      ("#EDEAE1", 0.72, 0.0, {}),
    "plastic_black":  ("#0D0D0D", 0.38, 0.0, {}),
    "plastic_red":    ("#8F1414", 0.40, 0.0, {}),
    "ivory":          ("#DAD4BF", 0.30, 0.0, dict(coat=0.5, coat_roughness=0.10)),   # steering wheel, knobs
    # glass and lenses
    "glass":          ("#D9EDE4", 0.00, 0.0, dict(transmission=1.0, ior=1.52, alpha_blend=True)),
    "lens_clear":     ("#F2F6F6", 0.04, 0.0, dict(transmission=1.0, ior=1.50, alpha_blend=True)),
    "lens_red":       ("#B50F0F", 0.12, 0.0, dict(coat=1.0, coat_roughness=0.03)),
    "lens_amber":     ("#F08A0A", 0.12, 0.0, dict(coat=1.0, coat_roughness=0.03)),
    "lens_white":     ("#E9E9E4", 0.25, 0.0, dict(coat=1.0, coat_roughness=0.05)),   # frosted white lens
    "bulb":           ("#FFF6DC", 0.20, 0.0, {}),
    # interior
    "vinyl_black":    ("#161616", 0.52, 0.0, {}),                                    # leatherette seats, door cards
    "vinyl_ivory":    ("#E3DECF", 0.68, 0.0, {}),                                    # headliner
    "carpet":         ("#262626", 0.96, 0.0, {}),
    "gauge":          ("#E4E1D6", 0.45, 0.0, {}),                                    # speedometer face
    # misc
    "plate":          ("#E7E5DA", 0.62, 0.0, {}),                                    # licence plate (the app draws on it)
    "cable_red":      ("#9B1B12", 0.45, 0.0, {}),
    "battery":        ("#1A1A1C", 0.42, 0.0, {}),
}

_cache: dict[str, bpy.types.Material] = {}


def material(name):
    """Material from the palette (created once per file)."""
    if name in _cache and _cache[name].name in bpy.data.materials:
        return _cache[name]
    if name not in PALETTE:
        raise KeyError(f"unknown material '{name}'. Palette: {', '.join(PALETTE)}")
    color, roughness, metallic, extra = PALETTE[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = srgb(color)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if "coat" in extra:
        bsdf.inputs["Coat Weight"].default_value = extra["coat"]
        bsdf.inputs["Coat Roughness"].default_value = extra.get("coat_roughness", 0.03)
    if "transmission" in extra:
        bsdf.inputs["Transmission Weight"].default_value = extra["transmission"]
        bsdf.inputs["IOR"].default_value = extra.get("ior", 1.5)
    if extra.get("alpha_blend"):
        # exported as an opaque transmissive material; the web app decides how to blend it
        mat.use_backface_culling = False
    mat.diffuse_color = srgb(color)
    _cache[name] = mat
    return mat


def reset():
    _cache.clear()


M = material
