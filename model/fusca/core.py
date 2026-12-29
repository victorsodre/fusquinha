"""Shared building blocks for the Fusquinha model generator (runs inside Blender 5.x, no extra packages).

Conventions (Blender axes, metres):
    +X = car left (driver side, left-hand drive)   -Y = front of the car   +Z = up
    ground is z = 0, the middle of the wheelbase is y = 0, the car is symmetric about x = 0.
The glTF export turns this into +Y up, +Z front, +X left, which is what the web app expects.

Every helper returns a bpy object already linked to the scene. Meshes are built from numpy arrays, faces
are wound counter-clockwise seen from outside, and shading is smooth with hard edges marked by angle, so the
exported normals are clean without any modifier left on the object.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

TAU = math.tau
X, Y, Z = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)


# ----------------------------------------------------------------------------------------------------------------------
# scene and object plumbing
# ----------------------------------------------------------------------------------------------------------------------
def reset_scene():
    """Empty file: no objects, meshes, materials or images left behind."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    return scene


def _link(obj):
    bpy.context.scene.collection.objects.link(obj)
    return obj


def mesh_object(name, verts, faces, material=None, smooth=True, sharp_angle=40.0, normals=None, uvs=None):
    """Mesh object from arrays.

    verts: (N, 3) floats. faces: list of index tuples (triangles, quads or n-gons).
    normals: optional (N, 3) per-vertex normals (analytic surfaces); they override the automatic ones.
    uvs: optional (N, 2) per-vertex UVs.
    sharp_angle: edges whose faces meet at more than this angle (degrees) stay hard. None keeps everything smooth.
    """
    verts = np.asarray(verts, dtype=float).reshape(-1, 3)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts.tolist(), [], [tuple(int(i) for i in f) for f in faces])
    mesh.validate(clean_customdata=False)
    mesh.update()
    obj = _link(bpy.data.objects.new(name, mesh))
    if material is not None:
        mesh.materials.append(material)
    if uvs is not None:
        layer = mesh.uv_layers.new(name="UVMap")
        uvs = np.asarray(uvs, dtype=float)
        loop_vertex = np.empty(len(mesh.loops), dtype=np.int32)
        mesh.loops.foreach_get("vertex_index", loop_vertex)
        layer.data.foreach_set("uv", uvs[loop_vertex].ravel())
    shade(obj, smooth=smooth, sharp_angle=sharp_angle)
    if normals is not None:
        set_normals(obj, normals)
    return obj


def shade(obj, smooth=True, sharp_angle=40.0):
    """Smooth shading with hard edges where the surface really turns (keeps lathe rims and box edges crisp)."""
    mesh = obj.data
    mesh.polygons.foreach_set("use_smooth", [smooth] * len(mesh.polygons))
    if smooth and sharp_angle is not None:
        limit = math.radians(sharp_angle)
        bm = bmesh.new()
        bm.from_mesh(mesh)
        for edge in bm.edges:
            if len(edge.link_faces) == 2:
                edge.smooth = edge.calc_face_angle(0.0) <= limit
            else:
                edge.smooth = True
        bm.to_mesh(mesh)
        bm.free()
    mesh.update()
    return obj


def set_normals(obj, normals):
    """Per-vertex custom normals (for analytic surfaces: exact highlights at any tessellation)."""
    normals = np.asarray(normals, dtype=float).reshape(-1, 3)
    length = np.linalg.norm(normals, axis=1, keepdims=True)
    normals = normals / np.where(length > 1e-12, length, 1.0)
    obj.data.normals_split_custom_set_from_vertices(normals.tolist())
    return obj


def active(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    return obj


def apply_modifiers(obj):
    active(obj)
    for modifier in list(obj.modifiers):
        bpy.ops.object.modifier_apply(modifier=modifier.name)
    return obj


def bevel(obj, width=0.002, segments=2, angle=30.0, harden=True):
    """Round the hard edges (by angle). Applied immediately."""
    mod = obj.modifiers.new("bevel", "BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(angle)
    mod.harden_normals = harden
    mod.miter_outer = "MITER_ARC"
    apply_modifiers(obj)
    shade(obj, True, max(angle, 30.0) + 15.0)
    return obj


def subdivide(obj, levels=1):
    """Catmull-Clark subdivision, applied (for soft things: seats, rubber boots)."""
    mod = obj.modifiers.new("subdiv", "SUBSURF")
    mod.levels = levels
    mod.render_levels = levels
    apply_modifiers(obj)
    shade(obj, True, 60.0)
    return obj


def solidify(obj, thickness, offset=-1.0):
    """Give a shell thickness (offset -1 grows inwards, +1 outwards)."""
    mod = obj.modifiers.new("solid", "SOLIDIFY")
    mod.thickness = thickness
    mod.offset = offset
    mod.use_even_offset = True
    mod.use_quality_normals = True
    apply_modifiers(obj)
    return obj


def transform(obj, matrix=None, location=None, rotation=None, scale=None):
    """Bake a transform into the mesh data. rotation = (rx, ry, rz) in radians, XYZ order."""
    m = Matrix.Identity(4) if matrix is None else Matrix(matrix)
    if scale is not None:
        s = (scale, scale, scale) if np.isscalar(scale) else scale
        m = Matrix.Diagonal((*s, 1.0)) @ m
    if rotation is not None:
        rx, ry, rz = rotation
        m = (Matrix.Rotation(rz, 4, "Z") @ Matrix.Rotation(ry, 4, "Y") @ Matrix.Rotation(rx, 4, "X")) @ m
    if location is not None:
        m = Matrix.Translation(Vector(location)) @ m
    obj.data.transform(m)
    if m.determinant() < 0:
        obj.data.flip_normals()
    obj.data.update()
    return obj


def moved(obj, location):
    return transform(obj, location=location)


def rotated(obj, axis, angle, pivot=(0.0, 0.0, 0.0)):
    """Rotate the mesh data by `angle` radians around `axis` through `pivot`."""
    p = Vector(pivot)
    m = Matrix.Translation(p) @ Matrix.Rotation(angle, 4, Vector(axis).normalized()) @ Matrix.Translation(-p)
    obj.data.transform(m)
    obj.data.update()
    return obj


def duplicate(obj, name=None):
    copy = obj.copy()
    copy.data = obj.data.copy()
    copy.name = name or obj.name + ".copy"
    copy.data.name = copy.name
    return _link(copy)


def mirrored(obj, name=None):
    """Mirror copy across the car's centre plane (x = 0), with correct winding and normals."""
    copy = duplicate(obj, name or obj.name + ".R")
    copy.data.transform(Matrix.Diagonal((-1.0, 1.0, 1.0, 1.0)))
    copy.data.flip_normals()
    copy.data.update()
    return copy


def join(name, objects):
    """Join mesh objects into one (keeps material slots and custom normals). Returns the joined object."""
    objects = [o for o in objects if o is not None]
    if not objects:
        raise ValueError(f"join({name}): nothing to join")
    if len(objects) == 1:
        objects[0].name = name
        objects[0].data.name = name
        return objects[0]
    bpy.ops.object.select_all(action="DESELECT")
    for o in objects:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = name
    obj.data.name = name
    return obj


def bounds(obj):
    """World-space (min, max) as numpy arrays."""
    co = np.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    m = np.array(obj.matrix_world)
    co = co @ m[:3, :3].T + m[:3, 3]
    return co.min(0), co.max(0)


def triangle_count(obj):
    obj.data.calc_loop_triangles()
    return len(obj.data.loop_triangles)


# ----------------------------------------------------------------------------------------------------------------------
# curves and profiles (plain numpy)
# ----------------------------------------------------------------------------------------------------------------------
def arc(radius, start, end, n=16, center=(0.0, 0.0)):
    """Points on a 2D arc; angles in radians, counter-clockwise from +u."""
    t = np.linspace(start, end, n)
    return np.stack([center[0] + radius * np.cos(t), center[1] + radius * np.sin(t)], axis=1)


def circle(radius, n=32, center=(0.0, 0.0)):
    t = np.linspace(0.0, TAU, n, endpoint=False)
    return np.stack([center[0] + radius * np.cos(t), center[1] + radius * np.sin(t)], axis=1)


def rounded_rect(width, height, radius, n=6, center=(0.0, 0.0)):
    """Closed rounded rectangle, counter-clockwise, `n` points per corner."""
    r = min(radius, width / 2 - 1e-6, height / 2 - 1e-6)
    cx, cy = center
    hw, hh = width / 2 - r, height / 2 - r
    pts = []
    for (sx, sy, a0) in ((1, 1, 0.0), (-1, 1, math.pi / 2), (-1, -1, math.pi), (1, -1, 1.5 * math.pi)):
        pts.append(arc(r, a0, a0 + math.pi / 2, n, (cx + sx * hw, cy + sy * hh)))
    return np.concatenate(pts)


def fillet_polyline(points, radii, n=6, closed=False):
    """Round the corners of a 2D/3D polyline. radii: one number or one per vertex (0 keeps the corner sharp)."""
    pts = np.asarray(points, dtype=float)
    count = len(pts)
    radii = np.full(count, radii, dtype=float) if np.isscalar(radii) else np.asarray(radii, dtype=float)
    out = []
    for i in range(count):
        if not closed and i in (0, count - 1) or radii[i] <= 0:
            out.append(pts[i][None])
            continue
        a, b, c = pts[(i - 1) % count], pts[i], pts[(i + 1) % count]
        u, v = a - b, c - b
        lu, lv = np.linalg.norm(u), np.linalg.norm(v)
        u, v = u / lu, v / lv
        cos_angle = float(np.clip(np.dot(u, v), -1.0, 1.0))
        half = math.acos(cos_angle) / 2.0
        if half < 1e-4 or abs(half - math.pi / 2) < 1e-4:
            out.append(pts[i][None])
            continue
        d = min(radii[i] / math.tan(half), lu * 0.499, lv * 0.499)
        r = d * math.tan(half)
        bis = (u + v) / np.linalg.norm(u + v)
        center = b + bis * (r / math.sin(half))
        p0, p1 = b + u * d, b + v * d
        e0, e1 = (p0 - center) / r, (p1 - center) / r
        sweep = math.acos(float(np.clip(np.dot(e0, e1), -1.0, 1.0)))
        ts = np.linspace(0.0, 1.0, n)
        arc_pts = [center + r * (math.sin((1 - t) * sweep) * e0 + math.sin(t * sweep) * e1) / math.sin(sweep) for t in ts]
        out.append(np.array(arc_pts))
    return np.concatenate(out)


def resample(points, n, closed=False):
    """Resample a polyline to `n` points equally spaced along its length."""
    pts = np.asarray(points, dtype=float)
    if closed:
        pts = np.concatenate([pts, pts[:1]])
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    target = np.linspace(0.0, s[-1], n, endpoint=not closed)
    return np.stack([np.interp(target, s, pts[:, k]) for k in range(pts.shape[1])], axis=1)


def catmull_rom(points, samples=8, closed=False):
    """Smooth curve through the points (centripetal Catmull-Rom). Returns a denser polyline."""
    p = np.asarray(points, dtype=float)
    if closed:
        p = np.concatenate([p[-1:], p, p[:2]])
    else:
        p = np.concatenate([2 * p[:1] - p[1:2], p, 2 * p[-1:] - p[-2:-1]])
    out = []
    for i in range(1, len(p) - 2):
        p0, p1, p2, p3 = p[i - 1], p[i], p[i + 1], p[i + 2]
        d = [max(np.linalg.norm(b - a) ** 0.5, 1e-9) for a, b in ((p0, p1), (p1, p2), (p2, p3))]
        t0, t1, t2, t3 = 0.0, d[0], d[0] + d[1], d[0] + d[1] + d[2]
        for t in np.linspace(t1, t2, samples, endpoint=False):
            a1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
            a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
            a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
            b1 = (t2 - t) / (t2 - t0) * a1 + (t - t0) / (t2 - t0) * a2
            b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
            out.append((t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2)
    if not closed:
        out.append(p[-2])
    return np.array(out)


def _frame_axes(axis):
    """Two unit vectors perpendicular to `axis`, right-handed (u x v = axis)."""
    a = np.asarray(axis, dtype=float)
    a = a / np.linalg.norm(a)
    helper = np.array([0.0, 0.0, 1.0]) if abs(a[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    u = np.cross(helper, a)
    u /= np.linalg.norm(u)
    v = np.cross(a, u)
    return a, u, v


# ----------------------------------------------------------------------------------------------------------------------
# solids
# ----------------------------------------------------------------------------------------------------------------------
def revolve(name, profile, segments=48, axis=X, origin=(0.0, 0.0, 0.0), material=None, start=0.0, sweep=TAU,
            sharp_angle=35.0, close_ends=True):
    """Lathe a profile around an axis.

    profile: (M, 2) points (radius, along_axis), listed so that the outside is on the LEFT when walking the
             profile with +axis pointing up and radius to the right; in practice: go from the front face,
             outwards, to the back face clockwise as seen with the axis pointing up. Points with radius 0 close
             the solid on the axis. A closed profile (first == last) makes a ring.
    Returns a watertight object when the profile starts and ends on the axis or is closed.
    """
    prof = np.asarray(profile, dtype=float)
    closed_profile = np.allclose(prof[0], prof[-1])
    if closed_profile:
        prof = prof[:-1]
    a, u, v = _frame_axes(axis)
    origin = np.asarray(origin, dtype=float)
    full = abs(sweep - TAU) < 1e-9
    n = segments if full else segments + 1
    angles = start + np.linspace(0.0, sweep, segments, endpoint=False) if full else start + np.linspace(0.0, sweep, n)
    m = len(prof)
    verts = np.empty((m * n, 3))
    for j, ang in enumerate(angles):
        radial = math.cos(ang) * u + math.sin(ang) * v
        verts[j * m:(j + 1) * m] = origin + np.outer(prof[:, 0], radial) + np.outer(prof[:, 1], a)
    faces = []
    rows = m if closed_profile else m - 1
    cols = n if full else n - 1
    for j in range(cols):
        j2 = (j + 1) % n
        for i in range(rows):
            i2 = (i + 1) % m
            r0, r1 = prof[i, 0], prof[i2, 0]
            q = (j * m + i, j2 * m + i, j2 * m + i2, j * m + i2)
            if r0 < 1e-9 and r1 < 1e-9:
                continue
            if r0 < 1e-9:
                faces.append((q[0], q[2], q[3]))
            elif r1 < 1e-9:
                faces.append((q[0], q[1], q[3]))
            else:
                faces.append(q)
    obj = mesh_object(name, verts, faces, material, True, sharp_angle)
    _weld(obj)
    if not full and close_ends:
        _fill_holes(obj)
    shade(obj, True, sharp_angle)
    return obj


def _weld(obj, distance=1e-6):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=distance)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return obj


def _fill_holes(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    edges = [e for e in bm.edges if e.is_boundary]
    if edges:
        bmesh.ops.holes_fill(bm, edges=edges, sides=0)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return obj


def recalc_outside(obj):
    """Make every face normal point outwards (for closed solids built by hand)."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return obj


def cylinder(name, radius, length, center=(0.0, 0.0, 0.0), axis=X, segments=32, material=None, chamfer=0.0, radius2=None):
    """Solid cylinder (or cone when radius2 is given) centred on `center`, lying along `axis`."""
    r2 = radius if radius2 is None else radius2
    h = length / 2.0
    c = min(chamfer, radius * 0.49, r2 * 0.49, h * 0.49)
    if c > 0:
        prof = [(0, -h), (radius - c, -h), (radius, -h + c), (r2, h - c), (r2 - c, h), (0, h)]
    else:
        prof = [(0, -h), (radius, -h), (r2, h), (0, h)]
    return revolve(name, prof[::-1], segments, axis, center, material)


def tube(name, outer, inner, length, center=(0.0, 0.0, 0.0), axis=X, segments=32, material=None, chamfer=0.0):
    """Hollow cylinder (pipe section, bush, ring)."""
    h = length / 2.0
    c = min(chamfer, (outer - inner) * 0.49, h * 0.49)
    if c > 0:
        prof = [(inner, -h), (outer - c, -h), (outer, -h + c), (outer, h - c), (outer - c, h), (inner, h), (inner, -h)]
    else:
        prof = [(inner, -h), (outer, -h), (outer, h), (inner, h), (inner, -h)]
    return revolve(name, prof[::-1], segments, axis, center, material)


def sphere(name, radius, center=(0.0, 0.0, 0.0), segments=32, rings=16, material=None, scale=(1.0, 1.0, 1.0)):
    t = np.linspace(-math.pi / 2, math.pi / 2, rings + 1)
    prof = np.stack([radius * np.cos(t), radius * np.sin(t)], axis=1)
    prof[0, 0] = prof[-1, 0] = 0.0
    obj = revolve(name, prof[::-1], segments, Z, (0, 0, 0), material, sharp_angle=None)
    return transform(obj, scale=scale, location=center)


def torus(name, major, minor, center=(0.0, 0.0, 0.0), axis=X, segments=48, ring_segments=16, material=None, sweep=TAU, start=0.0):
    prof = circle(minor, ring_segments, (major, 0.0))
    prof = np.concatenate([prof, prof[:1]])
    return revolve(name, prof[::-1], segments, axis, center, material, start, sweep, sharp_angle=None)


def box(name, size, center=(0.0, 0.0, 0.0), material=None, bevel_width=0.0, bevel_segments=2):
    """Axis-aligned box; with bevel_width its edges are rounded."""
    sx, sy, sz = (s / 2.0 for s in size)
    v = np.array([(x, y, z) for x in (-sx, sx) for y in (-sy, sy) for z in (-sz, sz)]) + np.asarray(center, dtype=float)
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    obj = mesh_object(name, v, f, material, True, 30.0)
    recalc_outside(obj)
    if bevel_width > 0:
        bevel(obj, bevel_width, bevel_segments)
    return obj


def extrude(name, outline, depth, axis=Z, origin=(0.0, 0.0, 0.0), material=None, holes=(), bevel_width=0.0, sharp_angle=35.0):
    """Extrude a closed 2D outline (counter-clockwise, (N, 2)) by `depth` along `axis`, centred on the outline plane.

    The outline's (u, v) plane is perpendicular to `axis`; `holes` are extra closed outlines cut through.
    """
    a, u, v = _frame_axes(axis)
    origin = np.asarray(origin, dtype=float)
    bm = bmesh.new()
    loops = []
    for poly in (outline, *holes):
        poly = np.asarray(poly, dtype=float)
        vs = [bm.verts.new(origin + p[0] * u + p[1] * v - a * depth / 2.0) for p in poly]
        loops.append([bm.edges.new((vs[i], vs[(i + 1) % len(vs)])) for i in range(len(vs))])
    edges = [e for loop in loops for e in loop]
    fill = bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=False, edges=edges)
    faces = [g for g in fill["geom"] if isinstance(g, bmesh.types.BMFace)]
    bmesh.ops.dissolve_limit(bm, angle_limit=0.001, verts=bm.verts, edges=bm.edges)
    faces = list(bm.faces)
    result = bmesh.ops.extrude_face_region(bm, geom=faces)
    top = [g for g in result["geom"] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=top, vec=Vector(a * depth))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = _link(bpy.data.objects.new(name, mesh))
    if material is not None:
        mesh.materials.append(material)
    shade(obj, True, sharp_angle)
    if bevel_width > 0:
        bevel(obj, bevel_width, 2, sharp_angle)
    return obj


def _transport_frames(path, closed, up):
    """Rotation-minimising frames along a polyline: tangents, normals, binormals (each (N, 3))."""
    p = np.asarray(path, dtype=float)
    n = len(p)
    if closed:
        tangent = np.roll(p, -1, axis=0) - np.roll(p, 1, axis=0)
    else:
        tangent = np.gradient(p, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    normal = np.empty_like(p)
    first = np.asarray(up, dtype=float) if up is not None else _frame_axes(tangent[0])[1]
    first = first - tangent[0] * np.dot(first, tangent[0])
    normal[0] = first / np.linalg.norm(first)
    for i in range(1, n):
        v = normal[i - 1] - tangent[i] * np.dot(normal[i - 1], tangent[i])
        normal[i] = v / np.linalg.norm(v)
    if closed and n > 2:
        # spread the leftover twist so the last frame meets the first one
        v = normal[-1] - tangent[0] * np.dot(normal[-1], tangent[0])
        v /= np.linalg.norm(v)
        twist = math.atan2(np.dot(np.cross(v, normal[0]), tangent[0]), np.dot(v, normal[0]))
        for i in range(n):
            ang = twist * i / n
            b = np.cross(tangent[i], normal[i])
            normal[i] = math.cos(ang) * normal[i] + math.sin(ang) * b
    binormal = np.cross(tangent, normal)
    return tangent, normal, binormal


def sweep(name, path, profile, material=None, closed_path=False, closed_profile=True, up=None, scales=None,
          cap=True, sharp_angle=35.0, fixed_up=False):
    """Sweep a 2D profile along a 3D polyline.

    path: (N, 3). profile: (M, 2) in the local frame (first coordinate along the frame normal, second along the
    binormal = tangent x normal). `up` picks the frame normal at the start (projected perpendicular to the path).
    fixed_up=True keeps the normal as close to `up` as possible at every point (no drift), good for trims.
    scales: optional (N,) or (N, 2) profile scale along the path. Closed profiles should run counter-clockwise
    seen looking back along the path (against the travel direction) so the faces point outwards.
    """
    path = np.asarray(path, dtype=float)
    profile = np.asarray(profile, dtype=float)
    n, m = len(path), len(profile)
    tangent, normal, binormal = _transport_frames(path, closed_path, up)
    if fixed_up and up is not None:
        upv = np.asarray(up, dtype=float)
        normal = upv[None] - tangent * (tangent @ upv)[:, None]
        normal /= np.linalg.norm(normal, axis=1, keepdims=True)
        binormal = np.cross(tangent, normal)
    if scales is None:
        scales = np.ones((n, 2))
    else:
        scales = np.asarray(scales, dtype=float)
        scales = np.stack([scales, scales], axis=1) if scales.ndim == 1 else scales
    verts = (path[:, None, :] + (profile[None, :, 0] * scales[:, 0, None])[..., None] * normal[:, None, :]
             + (profile[None, :, 1] * scales[:, 1, None])[..., None] * binormal[:, None, :]).reshape(-1, 3)
    faces = []
    rows = n if closed_path else n - 1
    cols = m if closed_profile else m - 1
    for i in range(rows):
        i2 = (i + 1) % n
        for j in range(cols):
            j2 = (j + 1) % m
            faces.append((i * m + j, i2 * m + j, i2 * m + j2, i * m + j2))
    if cap and closed_profile and not closed_path:
        faces.append(tuple(range(m - 1, -1, -1)))
        faces.append(tuple((n - 1) * m + j for j in range(m)))
    obj = mesh_object(name, verts, faces, material, True, sharp_angle)
    recalc_outside(obj) if (closed_profile and (cap or closed_path)) else None
    shade(obj, True, sharp_angle)
    return obj


def pipe(name, path, radius, material=None, segments=12, closed=False, cap=True, radii=None):
    """Round tube along a polyline (rods, hoses, cables, exhaust pipes). `radii` varies the radius along the path."""
    prof = circle(1.0 if radii is not None else radius, segments)
    scales = None if radii is None else np.asarray(radii, dtype=float)
    return sweep(name, path, prof, material, closed, True, None, scales, cap, sharp_angle=50.0)


def loft(name, sections, material=None, closed_u=False, closed_v=True, cap=True, sharp_angle=35.0, normals=None):
    """Skin a list of cross-sections (each (M, 3), same M). closed_v closes each section, closed_u the stack."""
    sections = [np.asarray(s, dtype=float) for s in sections]
    n, m = len(sections), len(sections[0])
    verts = np.concatenate(sections)
    faces = []
    rows = n if closed_u else n - 1
    cols = m if closed_v else m - 1
    for i in range(rows):
        i2 = (i + 1) % n
        for j in range(cols):
            j2 = (j + 1) % m
            faces.append((i * m + j, i2 * m + j, i2 * m + j2, i * m + j2))
    if cap and closed_v and not closed_u:
        faces.append(tuple(range(m - 1, -1, -1)))
        faces.append(tuple((n - 1) * m + j for j in range(m)))
    obj = mesh_object(name, verts, faces, material, True, sharp_angle, normals)
    if closed_v and (cap or closed_u):
        recalc_outside(obj)
        shade(obj, True, sharp_angle)
    return obj


def grid(name, points, material=None, closed_u=False, closed_v=False, normals=None, uvs=None, flip=False, sharp_angle=None):
    """Surface from a (rows, cols, 3) grid of points (optionally with analytic normals of the same shape)."""
    points = np.asarray(points, dtype=float)
    n, m = points.shape[:2]
    faces = []
    for i in range(n if closed_u else n - 1):
        i2 = (i + 1) % n
        for j in range(m if closed_v else m - 1):
            j2 = (j + 1) % m
            q = (i * m + j, i2 * m + j, i2 * m + j2, i * m + j2)
            faces.append(q[::-1] if flip else q)
    return mesh_object(name, points.reshape(-1, 3), faces, material, True, sharp_angle,
                       None if normals is None else np.asarray(normals).reshape(-1, 3),
                       None if uvs is None else np.asarray(uvs).reshape(-1, 2))


def bolt(name, diameter, length=0.012, head=0.006, center=(0.0, 0.0, 0.0), axis=Z, material=None, hexagonal=True):
    """Small screw: hex (or round) head on top of a short shank, head towards +axis, underside of the head at `center`."""
    a, u, v = _frame_axes(axis)
    c = np.asarray(center, dtype=float)
    head_obj = cylinder(name, diameter * 0.9, head, c + a * head / 2, axis, 6 if hexagonal else 16, material,
                        chamfer=head * 0.18)
    shank = cylinder(name + ".shank", diameter / 2, length, c - a * length / 2, axis, 10, material)
    return join(name, [head_obj, shank])


# ----------------------------------------------------------------------------------------------------------------------
# parts registry: what ends up as one selectable piece in the web app
# ----------------------------------------------------------------------------------------------------------------------
GROUPS = ("body", "doors", "glass", "interior", "engine", "mechanical", "wheels", "chassis", "trim")


@dataclass
class Part:
    id: str                 # english snake_case, unique: the node name in the GLB
    group: str              # one of GROUPS
    label_pt: str           # name shown in Portuguese
    label_en: str           # name shown in English
    objects: list = field(default_factory=list)   # mesh objects that make the piece (joined at export)
    pivot: tuple | None = None    # rotation centre in Blender axes (hinge, wheel centre...); default: bounds centre
    axis: tuple | None = None     # rotation axis in Blender axes for moving parts
    info_pt: str = ""       # one or two sentences about the real part (Portuguese)
    info_en: str = ""       # same in English


class Registry:
    def __init__(self):
        self.parts: dict[str, Part] = {}

    def add(self, id, group, label_pt, label_en, objects, pivot=None, axis=None, info_pt="", info_en=""):
        if id in self.parts:
            raise ValueError(f"duplicate part id: {id}")
        if group not in GROUPS:
            raise ValueError(f"{id}: unknown group {group}")
        objects = [o for o in (objects if isinstance(objects, (list, tuple)) else [objects]) if o is not None]
        if not objects:
            raise ValueError(f"{id}: no objects")
        part = Part(id, group, label_pt, label_en, list(objects), pivot, axis, info_pt, info_en)
        self.parts[id] = part
        return part

    def __iter__(self):
        return iter(self.parts.values())

    def __len__(self):
        return len(self.parts)
