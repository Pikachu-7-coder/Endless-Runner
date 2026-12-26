"""Build EndlessRunner_Template.blend in Blender 5.3+.

Constructs:
  - Collections: Characters, Track, Obstacles, Pickups, Environment, FX
  - Exact template rig RIG_Template (21 bones, exact naming contract)
  - CHR_Template (~9,500 tris stylized athletic runner, origin at feet, faces +Y -> glTF -Z)
  - CHR_Hero_A + RIG_Hero_A (distinct cyber-runner reskin silhouette, shared bone contract, atlas_hero_a.png)
  - 11 required Actions (30 fps, Blender 5.3 layered/slotted Actions):
      Idle, Run, Jump_Start, Jump_Air, Jump_Land,
      Slide_Start, Slide_Loop, Slide_End, Double_Jump, Hit, Death
  - 6 modular track pieces (20 m length, 3 lanes at x=-2, 0, +2)
  - 7 obstacles (fit within 1 lane, origin at ground center)
  - 4 pickups (distinct silhouettes, ~0.5-0.8 m)
  - 8 environment props (origin at ground center)
  - 2 FX helper meshes

Orientation note (Blender -> glTF 2.0 +Y Up -> Godot 4):
  Blender (X, Y, Z) exports to glTF (X, Z, -Y).
  Forward in Blender is +Y  ==>  Forward in glTF / Godot 4 is -Z.
  Left is -X (.L), Right is +X (.R), Up in Blender is +Z ==> +Y in glTF / Godot 4.

Run:
  blender --background --python build_template.py
"""

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras import anim_utils
from mathutils import Euler, Matrix, Quaternion, Vector

ROOT = Path(__file__).resolve().parent.parent
TEX_DIR = ROOT / "textures"
BLEND_PATH = ROOT / "EndlessRunner_Template.blend"

UV_MAP: dict[str, list[float]] = json.loads((TEX_DIR / "atlas_uv_map.json").read_text(encoding="utf-8"))

REQUIRED_BONES = [
    "Hips", "Spine", "Chest", "Neck", "Head",
    "Shoulder.L", "UpperArm.L", "Forearm.L", "Hand.L",
    "Shoulder.R", "UpperArm.R", "Forearm.R", "Hand.R",
    "Thigh.L", "Shin.L", "Foot.L", "Toe.L",
    "Thigh.R", "Shin.R", "Foot.R", "Toe.R",
]

ACTION_SPECS = [
    # (name, frame_start, frame_end, loop) at 30 fps
    ("Idle",        1, 61, True),   # 2.0s
    ("Run",         1, 19, True),   # 0.6s
    ("Jump_Start",  1, 13, False),  # 0.4s
    ("Jump_Air",    1, 19, True),   # 0.6s
    ("Jump_Land",   1, 10, False),  # 0.3s
    ("Slide_Start", 1, 10, False),  # 0.3s
    ("Slide_Loop",  1, 19, True),   # 0.6s
    ("Slide_End",   1, 10, False),  # 0.3s
    ("Double_Jump", 1, 19, False),  # 0.6s
    ("Hit",         1, 16, False),  # 0.5s
    ("Death",       1, 31, False),  # 1.0s
]


# ---------------------------------------------------------------------------
# Scene & Material Helpers
# ---------------------------------------------------------------------------

def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene.unit_settings.length_unit = "METERS"
    scene.render.fps = 30
    scene.frame_start = 1
    scene.frame_end = 61


def make_collection(name: str, parent=None) -> bpy.types.Collection:
    col = bpy.data.collections.new(name)
    if parent is None:
        bpy.context.scene.collection.children.link(col)
    else:
        parent.children.link(col)
    return col


def link_obj(obj: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)
    return obj


def build_atlas_material(
    name: str,
    albedo_file: str,
    orm_file: str,
    emissive_file: str,
    emission_strength: float = 1.8,
    normal_file: str | None = None,
    normal_strength: float = 0.85,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (260, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Albedo
    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.location = (-360, 260)
    img_alb = bpy.data.images.load(str(TEX_DIR / albedo_file), check_existing=True)
    img_alb.colorspace_settings.name = "sRGB"
    img_alb.pack()
    tex_alb.image = img_alb
    tex_alb.extension = "EXTEND"
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    # ORM (R=AO, G=Roughness, B=Metallic) - Non-Color
    tex_orm = nt.nodes.new("ShaderNodeTexImage")
    tex_orm.location = (-360, -20)
    img_orm = bpy.data.images.load(str(TEX_DIR / orm_file), check_existing=True)
    img_orm.colorspace_settings.name = "Non-Color"
    img_orm.pack()
    tex_orm.image = img_orm
    tex_orm.extension = "EXTEND"
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-40, -20)
    nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    # Normal Map (OpenGL tangent-space)
    if normal_file is not None and (TEX_DIR / normal_file).exists():
        tex_n = nt.nodes.new("ShaderNodeTexImage")
        tex_n.location = (-360, -580)
        img_n = bpy.data.images.load(str(TEX_DIR / normal_file), check_existing=True)
        img_n.colorspace_settings.name = "Non-Color"
        img_n.pack()
        tex_n.image = img_n
        tex_n.extension = "EXTEND"
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (-40, -520)
        nmap.inputs["Strength"].default_value = normal_strength
        nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    # Emissive
    tex_em = nt.nodes.new("ShaderNodeTexImage")
    tex_em.location = (-360, -300)
    img_em = bpy.data.images.load(str(TEX_DIR / emissive_file), check_existing=True)
    img_em.colorspace_settings.name = "sRGB"
    img_em.pack()
    tex_em.image = img_em
    tex_em.extension = "EXTEND"
    nt.links.new(tex_em.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = emission_strength

    return mat


# ---------------------------------------------------------------------------
# BMesh Geometry + Atlas UV Helpers
# ---------------------------------------------------------------------------

def assign_uv_rect(bm: bmesh.types.BMesh, faces: list[bmesh.types.BMFace], tile_name: str, mode: str = "box") -> None:
    """Map faces cleanly into the given atlas tile rect [u0, v0, u1, v1]."""
    uv_layer = bm.loops.layers.uv.verify()
    u0, v0, u1, v1 = UV_MAP[tile_name]
    du, dv = u1 - u0, v1 - v0

    if not faces:
        return

    if mode == "fill":
        # Compute local XY or XZ bounding box and fill tile nicely
        for f in faces:
            n = f.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            coords = [v.co for v in f.verts]
            if az >= ax and az >= ay:
                us = [c.x for c in coords]
                vs = [c.y for c in coords]
            elif ay >= ax:
                us = [c.x for c in coords]
                vs = [c.z for c in coords]
            else:
                us = [c.y for c in coords]
                vs = [c.z for c in coords]
            min_u, max_u = min(us), max(us)
            min_v, max_v = min(vs), max(vs)
            span_u = max(1e-5, max_u - min_u)
            span_v = max(1e-5, max_v - min_v)
            for loop in f.loops:
                c = loop.vert.co
                if az >= ax and az >= ay:
                    pu, pv = (c.x - min_u) / span_u, (c.y - min_v) / span_v
                elif ay >= ax:
                    pu, pv = (c.x - min_u) / span_u, (c.z - min_v) / span_v
                else:
                    pu, pv = (c.y - min_u) / span_u, (c.z - min_v) / span_v
                loop[uv_layer].uv = (u0 + pu * du, v0 + pv * dv)
        return

    if mode == "solid_grad":
        # Use mesh vertical Z range inside faces so gradients shade smoothly top-to-bottom!
        zs = [v.co.z for f in faces for v in f.verts]
        xs = [v.co.x for f in faces for v in f.verts]
        min_z, max_z = min(zs), max(zs)
        min_x, max_x = min(xs), max(xs)
        sz = max(1e-4, max_z - min_z)
        sx = max(1e-4, max_x - min_x)
        for f in faces:
            for loop in f.loops:
                c = loop.vert.co
                pu = 0.15 + 0.70 * ((c.x - min_x) / sx)
                pv = 0.12 + 0.76 * ((c.z - min_z) / sz)
                loop[uv_layer].uv = (u0 + pu * du, v0 + pv * dv)
        return

    if mode == "bounds_xy":
        # Map group's overall XY bounding box onto tile
        xs = [v.co.x for f in faces for v in f.verts]
        ys = [v.co.y for f in faces for v in f.verts]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        sx, sy = max(1e-4, max_x - min_x), max(1e-4, max_y - min_y)
        for f in faces:
            for loop in f.loops:
                c = loop.vert.co
                pu = (c.x - min_x) / sx
                pv = (c.y - min_y) / sy
                loop[uv_layer].uv = (u0 + pu * du, v0 + pv * dv)
        return

    if mode == "bounds_xz":
        xs = [v.co.x for f in faces for v in f.verts]
        zs = [v.co.z for f in faces for v in f.verts]
        min_x, max_x = min(xs), max(xs)
        min_z, max_z = min(zs), max(zs)
        sx, sz = max(1e-4, max_x - min_x), max(1e-4, max_z - min_z)
        for f in faces:
            for loop in f.loops:
                c = loop.vert.co
                pu = (c.x - min_x) / sx
                pv = (c.z - min_z) / sz
                loop[uv_layer].uv = (u0 + pu * du, v0 + pv * dv)
        return

    if mode == "bounds_yz":
        ys = [v.co.y for f in faces for v in f.verts]
        zs = [v.co.z for f in faces for v in f.verts]
        min_y, max_y = min(ys), max(ys)
        min_z, max_z = min(zs), max(zs)
        sy, sz = max(1e-4, max_y - min_y), max(1e-4, max_z - min_z)
        for f in faces:
            for loop in f.loops:
                c = loop.vert.co
                pu = (c.y - min_y) / sy
                pv = (c.z - min_z) / sz
                loop[uv_layer].uv = (u0 + pu * du, v0 + pv * dv)
        return

    # "box": triplanar box mapping clamped into tile [u0,u1] x [v0,v1]
    xs = [v.co.x for f in faces for v in f.verts]
    ys = [v.co.y for f in faces for v in f.verts]
    zs = [v.co.z for f in faces for v in f.verts]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    min_z, max_z = min(zs), max(zs)
    sx, sy, sz = max(1e-4, max_x - min_x), max(1e-4, max_y - min_y), max(1e-4, max_z - min_z)
    for f in faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            c = loop.vert.co
            if az >= ax and az >= ay:
                pu, pv = (c.x - min_x) / sx, (c.y - min_y) / sy
            elif ay >= ax:
                pu, pv = (c.x - min_x) / sx, (c.z - min_z) / sz
            else:
                pu, pv = (c.y - min_y) / sy, (c.z - min_z) / sz
            loop[uv_layer].uv = (u0 + max(0.0, min(1.0, pu)) * du, v0 + max(0.0, min(1.0, pv)) * dv)


def finish_bmesh_object(name: str, bm: bmesh.types.BMesh, mat: bpy.types.Material, col: bpy.types.Collection, smooth: bool = False) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        for p in mesh.polygons:
            p.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    link_obj(obj, col)
    return obj


def _copy_tmp_bm(dst_bm: bmesh.types.BMesh, src_bm: bmesh.types.BMesh, bone_weights_fn=None, bone_idx_map: dict[str, int] | None = None):
    """Copy every vert/face/UV/smooth flag from isolated src_bm into dst_bm.
    If bone_weights_fn and bone_idx_map are given, writes directly into dst_bm's native C deform layer!
    """
    src_uv = src_bm.loops.layers.uv.verify()
    dst_uv = dst_bm.loops.layers.uv.verify()
    dlayer = dst_bm.verts.layers.deform.verify() if bone_weights_fn is not None else None

    v_map: list[bmesh.types.BMVert] = []
    src_bm.verts.index_update()
    for sv in src_bm.verts:
        dv = dst_bm.verts.new(sv.co)
        if dlayer is not None and bone_idx_map is not None:
            w = bone_weights_fn(sv.co)
            s = sum(val for val in w.values() if val > 0.0)
            if s > 1e-6:
                for bn, wt in w.items():
                    if wt > 0.001:
                        dv[dlayer][bone_idx_map[bn]] = wt / s
            else:
                dv[dlayer][bone_idx_map["Hips"]] = 1.0
        v_map.append(dv)

    new_faces = []
    for sf in src_bm.faces:
        try:
            df = dst_bm.faces.new([v_map[v.index] for v in sf.verts])
        except ValueError:
            continue
        df.smooth = sf.smooth
        for sl, dl in zip(sf.loops, df.loops):
            dl[dst_uv].uv = sl[src_uv].uv
        new_faces.append(df)

    src_bm.free()
    return v_map, new_faces


def bm_add_box(bm: bmesh.types.BMesh, center, size, tile: str, rot=(0.0, 0.0, 0.0), bevel: float = 0.0, bevel_segs: int = 1, uv_mode: str = "box", smooth: bool = False, bone_weights_fn=None, bone_idx_map=None):
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0)
    mat_s = Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    mat_r = Euler(rot, "XYZ").to_matrix().to_4x4()
    mat_t = Matrix.Translation(center)
    bmesh.ops.transform(tmp, matrix=mat_t @ mat_r @ mat_s, verts=tmp.verts)
    if bevel > 0.0:
        bmesh.ops.bevel(
            tmp, geom=list(tmp.edges), offset=bevel, offset_type="OFFSET",
            segments=bevel_segs, profile=0.5, affect="EDGES", clamp_overlap=True,
        )
    tmp.normal_update()
    assign_uv_rect(tmp, list(tmp.faces), tile, mode=uv_mode)
    for f in tmp.faces:
        f.smooth = smooth
    return _copy_tmp_bm(bm, tmp, bone_weights_fn, bone_idx_map)


def bm_add_cylinder(bm: bmesh.types.BMesh, center, radius_bottom: float, radius_top: float, height: float, segs: int, tile: str, rot=(0.0, 0.0, 0.0), uv_mode: str = "box", smooth: bool = True, cap: bool = True, bone_weights_fn=None, bone_idx_map=None):
    tmp = bmesh.new()
    bmesh.ops.create_cone(
        tmp, cap_ends=cap, cap_tris=False, segments=segs,
        radius1=radius_bottom, radius2=radius_top, depth=height,
    )
    mat = Matrix.Translation(center) @ Euler(rot, "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(tmp, matrix=mat, verts=tmp.verts)
    tmp.normal_update()
    assign_uv_rect(tmp, list(tmp.faces), tile, mode=uv_mode)
    for f in tmp.faces:
        f.smooth = smooth
    return _copy_tmp_bm(bm, tmp, bone_weights_fn, bone_idx_map)


def bm_add_uv_sphere(bm: bmesh.types.BMesh, center, radii, u_segs: int, v_segs: int, tile: str, rot=(0.0, 0.0, 0.0), uv_mode: str = "solid_grad", smooth: bool = True, bone_weights_fn=None, bone_idx_map=None):
    tmp = bmesh.new()
    bmesh.ops.create_uvsphere(tmp, u_segments=u_segs, v_segments=v_segs, radius=1.0)
    mat_s = Matrix.Diagonal((radii[0], radii[1], radii[2], 1.0))
    mat_r = Euler(rot, "XYZ").to_matrix().to_4x4()
    mat_t = Matrix.Translation(center)
    bmesh.ops.transform(tmp, matrix=mat_t @ mat_r @ mat_s, verts=tmp.verts)
    tmp.normal_update()
    assign_uv_rect(tmp, list(tmp.faces), tile, mode=uv_mode)
    for f in tmp.faces:
        f.smooth = smooth
    return _copy_tmp_bm(bm, tmp, bone_weights_fn, bone_idx_map)


def bm_add_capsule(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, r0: float, r1: float, tile: str, radial_segs: int = 16, cap_rings: int = 5, body_rings: int = 4, uv_mode: str = "solid_grad", smooth: bool = True, bone_weights_fn=None, bone_idx_map=None):
    """Build a smooth oriented tapered capsule between p0 and p1."""
    vec = p1 - p0
    length = vec.length
    if length < 1e-5:
        return [], []
    tmp = bmesh.new()
    direction = vec.normalized()
    z_axis = Vector((0.0, 0.0, 1.0))
    quat = z_axis.rotation_difference(direction)
    xform = Matrix.Translation(p0) @ quat.to_matrix().to_4x4()

    rings: list[list[bmesh.types.BMVert]] = []
    for i in range(cap_rings):
        phi = -math.pi * 0.5 + (math.pi * 0.5) * (i / cap_rings)
        z = r0 * math.sin(phi)
        r = max(0.002, r0 * math.cos(phi))
        ring = []
        for s in range(radial_segs):
            th = 2.0 * math.pi * s / radial_segs
            ring.append(tmp.verts.new(xform @ Vector((r * math.cos(th), r * math.sin(th), z))))
        rings.append(ring)

    for i in range(body_rings + 1):
        t = i / body_rings
        z = t * length
        r = r0 * (1.0 - t) + r1 * t
        ring = []
        for s in range(radial_segs):
            th = 2.0 * math.pi * s / radial_segs
            ring.append(tmp.verts.new(xform @ Vector((r * math.cos(th), r * math.sin(th), z))))
        rings.append(ring)

    for i in range(1, cap_rings + 1):
        phi = (math.pi * 0.5) * (i / cap_rings)
        z = length + r1 * math.sin(phi)
        r = max(0.002, r1 * math.cos(phi))
        ring = []
        for s in range(radial_segs):
            th = 2.0 * math.pi * s / radial_segs
            ring.append(tmp.verts.new(xform @ Vector((r * math.cos(th), r * math.sin(th), z))))
        rings.append(ring)

    for ri in range(len(rings) - 1):
        a = rings[ri]
        b = rings[ri + 1]
        for s in range(radial_segs):
            sn = (s + 1) % radial_segs
            try:
                f = tmp.faces.new((a[s], a[sn], b[sn], b[s]))
                f.smooth = smooth
            except ValueError:
                pass

    for cap_ring, rev in ((rings[0], True), (rings[-1], False)):
        try:
            f = tmp.faces.new(list(reversed(cap_ring)) if rev else cap_ring)
            f.smooth = smooth
        except ValueError:
            pass

    tmp.normal_update()
    assign_uv_rect(tmp, list(tmp.faces), tile, mode=uv_mode)
    return _copy_tmp_bm(bm, tmp, bone_weights_fn, bone_idx_map)


def bm_add_swept_tube(bm: bmesh.types.BMesh, points: list[Vector], radii: list[float] | float, segs: int, tile: str, cap: bool = True, smooth: bool = True, uv_mode: str = "solid_grad", bone_weights_fn=None, bone_idx_map=None):
    """Sweep a circular cross-section smoothly along a 3D polyline with parallel-transport frames."""
    if len(points) < 2:
        return [], []
    if isinstance(radii, (int, float)):
        r_list = [float(radii)] * len(points)
    else:
        r_list = [float(r) for r in radii]

    tmp = bmesh.new()
    rings = []
    prev_n = None
    for i, p in enumerate(points):
        if i == 0:
            tan = (points[1] - points[0]).normalized()
        elif i == len(points) - 1:
            tan = (points[-1] - points[-2]).normalized()
        else:
            tan = ((points[i + 1] - points[i]).normalized() + (points[i] - points[i - 1]).normalized())
            if tan.length < 1e-6:
                tan = (points[i + 1] - points[i]).normalized()
            else:
                tan.normalize()
        if prev_n is None:
            ref = Vector((0.0, 1.0, 0.0)) if abs(tan.y) < 0.9 else Vector((1.0, 0.0, 0.0))
            n = tan.cross(ref).normalized()
        else:
            n = (prev_n - tan * prev_n.dot(tan))
            if n.length < 1e-5:
                ref = Vector((0.0, 0.0, 1.0)) if abs(tan.z) < 0.9 else Vector((1.0, 0.0, 0.0))
                n = tan.cross(ref).normalized()
            else:
                n.normalize()
        b = tan.cross(n).normalized()
        prev_n = n
        r = r_list[i]
        ring = []
        for s in range(segs):
            ang = 2.0 * math.pi * s / segs
            ring.append(tmp.verts.new(p + (n * math.cos(ang) + b * math.sin(ang)) * r))
        rings.append(ring)

    for ri in range(len(rings) - 1):
        a, b = rings[ri], rings[ri + 1]
        for s in range(segs):
            sn = (s + 1) % segs
            try:
                f = tmp.faces.new((a[s], a[sn], b[sn], b[s]))
                f.smooth = smooth
            except ValueError:
                pass
    if cap:
        for ring, rev in ((rings[0], True), (rings[-1], False)):
            try:
                f = tmp.faces.new(list(reversed(ring)) if rev else ring)
                f.smooth = False
            except ValueError:
                pass
    tmp.normal_update()
    assign_uv_rect(tmp, list(tmp.faces), tile, mode=uv_mode)
    return _copy_tmp_bm(bm, tmp, bone_weights_fn, bone_idx_map)


def bm_add_strut(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, radius: float, segs: int, tile: str, smooth: bool = True, bone_weights_fn=None, bone_idx_map=None):
    """Straight cylinder strut directly connecting p0 to p1."""
    return bm_add_swept_tube(bm, [Vector(p0), Vector(p1)], radius, segs, tile, cap=True, smooth=smooth,
                             bone_weights_fn=bone_weights_fn, bone_idx_map=bone_idx_map)


def bm_add_torus(bm: bmesh.types.BMesh, center, major_r: float, minor_r: float, maj_segs: int, min_segs: int, tile: str, rot=(0.0, 0.0, 0.0), uv_mode: str = "solid_grad", bone_weights_fn=None, bone_idx_map=None):
    tmp = bmesh.new()
    mat = Matrix.Translation(center) @ Euler(rot, "XYZ").to_matrix().to_4x4()
    rings = []
    for i in range(maj_segs):
        a = 2.0 * math.pi * i / maj_segs
        ca, sa = math.cos(a), math.sin(a)
        ring = []
        for j in range(min_segs):
            b = 2.0 * math.pi * j / min_segs
            cb, sb = math.cos(b), math.sin(b)
            x = (major_r + minor_r * cb) * ca
            y = (major_r + minor_r * cb) * sa
            z = minor_r * sb
            ring.append(tmp.verts.new(mat @ Vector((x, y, z))))
        rings.append(ring)
    for i in range(maj_segs):
        inext = (i + 1) % maj_segs
        for j in range(min_segs):
            jnext = (j + 1) % min_segs
            f = tmp.faces.new((rings[i][j], rings[inext][j], rings[inext][jnext], rings[i][jnext]))
            f.smooth = True
    tmp.normal_update()
    assign_uv_rect(tmp, list(tmp.faces), tile, mode=uv_mode)
    return _copy_tmp_bm(bm, tmp, bone_weights_fn, bone_idx_map)


# ---------------------------------------------------------------------------
# Skeleton Definition & Rig Creation (Exact 21-Bone Contract)
# ---------------------------------------------------------------------------

BONE_LAYOUT = {
    # name: (head, tail, parent, connected)
    "Hips":       ((0.00, 0.00, 0.92), (0.00, 0.00, 1.06), None,         False),
    "Spine":      ((0.00, 0.00, 1.06), (0.00, 0.00, 1.24), "Hips",       True),
    "Chest":      ((0.00, 0.00, 1.24), (0.00, 0.00, 1.44), "Spine",      True),
    "Neck":       ((0.00, 0.00, 1.44), (0.00, 0.00, 1.52), "Chest",      True),
    "Head":       ((0.00, 0.00, 1.52), (0.00, 0.00, 1.72), "Neck",       True),

    # Left (-X)
    "Shoulder.L": ((-0.05, 0.00, 1.40), (-0.19, 0.00, 1.40), "Chest",      False),
    "UpperArm.L": ((-0.19, 0.00, 1.40), (-0.28, 0.00, 1.13), "Shoulder.L", True),
    "Forearm.L":  ((-0.28, 0.00, 1.13), (-0.34, 0.01, 0.89), "UpperArm.L", True),
    "Hand.L":     ((-0.34, 0.01, 0.89), (-0.37, 0.02, 0.77), "Forearm.L",  True),

    # Right (+X)
    "Shoulder.R": ((0.05, 0.00, 1.40),  (0.19, 0.00, 1.40),  "Chest",      False),
    "UpperArm.R": ((0.19, 0.00, 1.40),  (0.28, 0.00, 1.13),  "Shoulder.R", True),
    "Forearm.R":  ((0.28, 0.00, 1.13),  (0.34, 0.01, 0.89),  "UpperArm.R", True),
    "Hand.R":     ((0.34, 0.01, 0.89),  (0.37, 0.02, 0.77),  "Forearm.R",  True),

    # Left Leg (-X)
    "Thigh.L":    ((-0.105, 0.00, 0.90), (-0.105, 0.00, 0.49), "Hips",    False),
    "Shin.L":     ((-0.105, 0.00, 0.49), (-0.105, -0.01, 0.10), "Thigh.L", True),
    "Foot.L":     ((-0.105, -0.01, 0.10), (-0.105, 0.11, 0.035), "Shin.L", True),
    "Toe.L":      ((-0.105, 0.11, 0.035), (-0.105, 0.21, 0.035), "Foot.L", True),

    # Right Leg (+X)
    "Thigh.R":    ((0.105, 0.00, 0.90),  (0.105, 0.00, 0.49),  "Hips",    False),
    "Shin.R":     ((0.105, 0.00, 0.49),  (0.105, -0.01, 0.10), "Thigh.R", True),
    "Foot.R":     ((0.105, -0.01, 0.10), (0.105, 0.11, 0.035), "Shin.R",  True),
    "Toe.R":      ((0.105, 0.11, 0.035), (0.105, 0.21, 0.035), "Foot.R",  True),
}


def create_armature(name: str, col: bpy.types.Collection) -> bpy.types.Object:
    arm_data = bpy.data.armatures.new(name)
    arm_obj = bpy.data.objects.new(name, arm_data)
    link_obj(arm_obj, col)

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones
    created = {}
    for bname in REQUIRED_BONES:
        head, tail, parent, connected = BONE_LAYOUT[bname]
        b = eb.new(bname)
        b.head = Vector(head)
        b.tail = Vector(tail)
        b.roll = 0.0
        b.use_deform = True
        created[bname] = b
    for bname in REQUIRED_BONES:
        _, _, parent, connected = BONE_LAYOUT[bname]
        if parent is not None:
            created[bname].parent = created[parent]
            created[bname].use_connect = connected
    bpy.ops.object.mode_set(mode="OBJECT")

    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "QUATERNION"
    arm_obj.show_in_front = True
    return arm_obj


# ---------------------------------------------------------------------------
# Character Mesh Builders (Analytic Clean Skinning, ~9,500 tris each!)
# ---------------------------------------------------------------------------

class CharacterBuilder:
    def __init__(self) -> None:
        self.bm = bmesh.new()
        self.bm.verts.layers.deform.verify()
        self.bone_idx = {bn: i for i, bn in enumerate(REQUIRED_BONES)}

    def capsule(self, p0, p1, r0, r1, tile, wfn, radial=18, cap_r=6, body_r=5, uv_mode="solid_grad"):
        bm_add_capsule(self.bm, Vector(p0), Vector(p1), r0, r1, tile, radial, cap_r, body_r, uv_mode, True, wfn, self.bone_idx)

    def sphere(self, center, radii, tile, wfn, u=22, v=14, rot=(0, 0, 0), uv_mode="solid_grad"):
        bm_add_uv_sphere(self.bm, center, radii, u, v, tile, rot, uv_mode, True, wfn, self.bone_idx)

    def box(self, center, size, tile, wfn, rot=(0, 0, 0), bevel=0.012, bevel_segs=2, uv_mode="solid_grad", smooth=True):
        bm_add_box(self.bm, center, size, tile, rot, bevel, bevel_segs, uv_mode, smooth, wfn, self.bone_idx)

    def cyl(self, center, r0, r1, h, tile, wfn, segs=24, rot=(0, 0, 0), uv_mode="solid_grad", smooth=True):
        bm_add_cylinder(self.bm, center, r0, r1, h, segs, tile, rot, uv_mode, smooth, True, wfn, self.bone_idx)

    def torus(self, center, major_r, minor_r, maj_segs, min_segs, tile, wfn, rot=(0, 0, 0), uv_mode="solid_grad"):
        bm_add_torus(self.bm, center, major_r, minor_r, maj_segs, min_segs, tile, rot, uv_mode, wfn, self.bone_idx)

    def tube(self, points, radii, segs, tile, wfn, cap=True, smooth=True, uv_mode="solid_grad"):
        bm_add_swept_tube(self.bm, [Vector(p) for p in points], radii, segs, tile, cap, smooth, uv_mode, wfn, self.bone_idx)

    def strut(self, p0, p1, radius, segs, tile, wfn, smooth=True):
        bm_add_strut(self.bm, Vector(p0), Vector(p1), radius, segs, tile, smooth, wfn, self.bone_idx)

    def finalize(self, name: str, arm_obj: bpy.types.Object, mat: bpy.types.Material, col: bpy.types.Collection) -> bpy.types.Object:
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        mesh = bpy.data.meshes.new(name)
        obj = bpy.data.objects.new(name, mesh)
        obj.data.materials.append(mat)
        link_obj(obj, col)

        # Create vertex groups BEFORE to_mesh so deform indices 0..20 bind directly to REQUIRED_BONES!
        for bn in REQUIRED_BONES:
            obj.vertex_groups.new(name=bn)

        self.bm.to_mesh(mesh)
        self.bm.free()

        for p in mesh.polygons:
            p.use_smooth = True

        obj.parent = arm_obj
        mod = obj.modifiers.new(name="Armature", type="ARMATURE")
        mod.object = arm_obj
        mod.use_vertex_groups = True
        return obj


def _blend_z(z: float, z0: float, z1: float, b0: str, b1: str) -> dict[str, float]:
    t = max(0.0, min(1.0, (z - z0) / max(1e-4, z1 - z0)))
    t = t * t * (3.0 - 2.0 * t)
    return {b0: 1.0 - t, b1: t}


def _rigid(bone: str):
    return lambda co: {bone: 1.0}


def build_chr_template(arm_obj: bpy.types.Object, mat: bpy.types.Material, col: bpy.types.Collection) -> bpy.types.Object:
    """High-detail stylized athletic parkour runner (~30k tris, 1.72m tall, origin feet Z=0, faces +Y)."""
    cb = CharacterBuilder()

    # Pelvis / Athletic shorts & tactical belt with pouches
    cb.sphere((0.0, -0.006, 0.942), (0.178, 0.128, 0.118), "chr_dark_trim", _rigid("Hips"), u=30, v=18)
    cb.cyl((0.0, 0.0, 1.006), 0.160, 0.166, 0.062, "chr_dark_trim", _rigid("Hips"), segs=32)
    cb.torus((0.0, 0.0, 1.006), 0.164, 0.011, 32, 10, "chr_accent", _rigid("Hips"))
    cb.box((0.0, 0.142, 1.006), (0.102, 0.042, 0.070), "chr_accent", _rigid("Hips"), bevel=0.012, bevel_segs=3)
    cb.box((0.0, 0.162, 1.006), (0.052, 0.016, 0.036), "chr_glow", _rigid("Hips"), bevel=0.005, bevel_segs=2)
    for side in (-1.0, 1.0):
        # Glute sculpting for athletic silhouette from chase camera
        cb.sphere((side * 0.078, -0.068, 0.922), (0.088, 0.082, 0.092), "chr_dark_trim", _rigid("Hips"), u=18, v=12)
        # Side hip utility pouches + buckle clips
        cb.box((side * 0.172, 0.018, 0.992), (0.048, 0.092, 0.082), "chr_secondary", _rigid("Hips"), bevel=0.012, bevel_segs=2)
        cb.box((side * 0.194, 0.018, 1.015), (0.014, 0.068, 0.022), "chr_accent", _rigid("Hips"), bevel=0.004, bevel_segs=1)
        cb.box((side * 0.135, -0.105, 0.995), (0.072, 0.042, 0.066), "chr_secondary", _rigid("Hips"), bevel=0.010, bevel_segs=2)

    # Spine: sculpted athletic ribbed compression shirt
    cb.capsule((0.0, 0.0, 1.01), (0.0, 0.004, 1.245), 0.136, 0.156, "chr_secondary",
               lambda c: _blend_z(c.z, 1.00, 1.26, "Hips", "Chest"), radial=28, cap_r=6, body_r=8)
    for rz in (1.075, 1.125, 1.175):
        cb.torus((0.0, 0.003, rz), 0.138 + (rz - 1.07) * 0.12, 0.009, 28, 8, "chr_dark_trim",
                 lambda c: _blend_z(c.z, 1.00, 1.26, "Hips", "Chest"))
    # Abs & oblique panel relief
    for side in (-1.0, 1.0):
        cb.box((side * 0.048, 0.128, 1.135), (0.066, 0.028, 0.105), "chr_secondary",
               lambda c: _blend_z(c.z, 1.02, 1.25, "Hips", "Chest"), bevel=0.010, bevel_segs=2)

    # Chest: broad V-taper armored parkour jacket
    cb.capsule((0.0, 0.0, 1.232), (0.0, 0.004, 1.405), 0.168, 0.188, "chr_primary",
               lambda c: _blend_z(c.z, 1.16, 1.32, "Spine", "Chest"), radial=30, cap_r=6, body_r=8)
    # Pectoral / front chest sculpted plates + center zipper track
    for side in (-1.0, 1.0):
        cb.box((side * 0.098, 0.168, 1.352), (0.106, 0.046, 0.118), "chr_secondary", _rigid("Chest"),
               rot=(0.0, side * math.radians(-10), side * math.radians(-10)), bevel=0.014, bevel_segs=2)
        # Shoulder harness straps looping front -> over traps -> rear backpack (cleanly outside chest!)
        cb.tube([
            (side * 0.106, 0.168, 1.245),
            (side * 0.118, 0.186, 1.375),
            (side * 0.112, 0.055, 1.472),
            (side * 0.108, -0.095, 1.458),
            (side * 0.102, -0.162, 1.370),
        ], 0.022, 12, "chr_dark_trim", _rigid("Chest"))
        cb.box((side * 0.115, 0.194, 1.300), (0.046, 0.022, 0.036), "chr_accent", _rigid("Chest"), bevel=0.006, bevel_segs=2)
    # Center glowing chest emblem & zipper seam
    cb.box((0.0, 0.186, 1.325), (0.024, 0.024, 0.195), "chr_dark_trim", _rigid("Chest"), bevel=0.006, bevel_segs=2)
    cb.box((0.0, 0.204, 1.362), (0.082, 0.024, 0.082), "chr_glow", _rigid("Chest"),
           rot=(0.0, math.radians(45), 0.0), bevel=0.008, bevel_segs=2)
    cb.torus((0.0, 0.198, 1.362), 0.058, 0.009, 20, 8, "chr_accent", _rigid("Chest"), rot=(math.pi * 0.5, 0.0, 0.0))

    # High-detail rear athletic pack (hero centerpiece for chase camera!)
    cb.box((0.0, -0.148, 1.330), (0.245, 0.098, 0.248), "chr_secondary", _rigid("Chest"), bevel=0.028, bevel_segs=3)
    cb.box((0.0, -0.198, 1.330), (0.192, 0.034, 0.196), "chr_dark_trim", _rigid("Chest"), bevel=0.014, bevel_segs=2)
    cb.box((0.0, -0.214, 1.330), (0.048, 0.022, 0.178), "chr_glow", _rigid("Chest"), bevel=0.007, bevel_segs=2)
    # Dual side canister tubes + cooling fan rings on pack
    for side in (-1.0, 1.0):
        cb.cyl((side * 0.105, -0.196, 1.330), 0.042, 0.042, 0.032, "metal_bright", _rigid("Chest"), segs=20, rot=(math.pi * 0.5, 0.0, 0.0))
        cb.cyl((side * 0.105, -0.208, 1.330), 0.028, 0.028, 0.020, "chr_glow", _rigid("Chest"), segs=16, rot=(math.pi * 0.5, 0.0, 0.0))
        cb.cyl((side * 0.132, -0.156, 1.320), 0.026, 0.026, 0.195, "chr_accent", _rigid("Chest"), segs=16)
        cb.sphere((side * 0.132, -0.156, 1.418), (0.026, 0.026, 0.024), "metal_bright", _rigid("Chest"), u=14, v=10)
    # Top carry handle arch
    cb.tube([(-0.075, -0.152, 1.448), (-0.068, -0.152, 1.488), (0.068, -0.152, 1.488), (0.075, -0.152, 1.448)],
            0.014, 10, "chr_accent", _rigid("Chest"))
    # Jacket collar roll + front lapels
    cb.capsule((0.0, 0.0, 1.430), (0.0, 0.0, 1.525), 0.068, 0.058, "chr_skin_dark",
               lambda c: _blend_z(c.z, 1.42, 1.53, "Chest", "Neck"), radial=22, cap_r=4, body_r=4)
    cb.torus((0.0, 0.002, 1.452), 0.118, 0.024, 28, 12, "chr_accent", _rigid("Chest"))
    cb.torus((0.0, 0.002, 1.472), 0.104, 0.014, 26, 10, "chr_dark_trim", _rigid("Chest"))

    # Head: layered aerodynamic runner helmet
    cb.sphere((0.0, 0.006, 1.624), (0.120, 0.136, 0.130), "chr_secondary", _rigid("Head"), u=34, v=22)
    # Rear helmet vent cowl & glowing status strip
    cb.box((0.0, -0.108, 1.592), (0.128, 0.052, 0.068), "chr_dark_trim", _rigid("Head"), bevel=0.016, bevel_segs=2)
    cb.box((0.0, -0.135, 1.592), (0.088, 0.014, 0.016), "chr_glow", _rigid("Head"), bevel=0.004, bevel_segs=1)
    # Lower jaw / sculpted chin guard
    cb.sphere((0.0, 0.044, 1.566), (0.088, 0.098, 0.070), "chr_skin", _rigid("Head"), u=24, v=16)
    cb.box((0.0, 0.112, 1.552), (0.082, 0.042, 0.042), "chr_dark_trim", _rigid("Head"), bevel=0.012, bevel_segs=2)
    # Wrap-around glossy visor + metallic brow frame
    cb.sphere((0.0, 0.068, 1.628), (0.111, 0.092, 0.058), "chr_visor", _rigid("Head"), u=30, v=16)
    cb.box((0.0, 0.120, 1.662), (0.144, 0.030, 0.015), "chr_glow", _rigid("Head"), bevel=0.006, bevel_segs=2)
    # Aerodynamic layered crest fin with vents
    cb.box((0.0, -0.018, 1.728), (0.040, 0.205, 0.056), "chr_accent", _rigid("Head"),
           rot=(math.radians(-12), 0.0, 0.0), bevel=0.014, bevel_segs=3)
    cb.box((0.0, -0.020, 1.756), (0.016, 0.155, 0.022), "chr_glow", _rigid("Head"),
           rot=(math.radians(-12), 0.0, 0.0), bevel=0.006, bevel_segs=2)
    # Dual headset ear pods with cushions & glowing rings
    for side in (-1.0, 1.0):
        cb.cyl((side * 0.118, 0.0, 1.620), 0.046, 0.042, 0.026, "chr_dark_trim", _rigid("Head"), segs=22, rot=(0.0, math.pi * 0.5, 0.0))
        cb.cyl((side * 0.130, 0.0, 1.620), 0.038, 0.032, 0.028, "chr_accent", _rigid("Head"), segs=22, rot=(0.0, math.pi * 0.5, 0.0))
        cb.torus((side * 0.142, 0.0, 1.620), 0.024, 0.005, 20, 8, "chr_glow", _rigid("Head"), rot=(0.0, math.pi * 0.5, 0.0))
    # Mic boom on left ear
    cb.tube([(-0.136, 0.012, 1.608), (-0.128, 0.092, 1.568), (-0.068, 0.138, 1.556)], 0.007, 8, "metal_bright", _rigid("Head"))

    # Limbs (Left = -X, Right = +X)
    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        sh_tail = Vector(BONE_LAYOUT[f"Shoulder.{sfx}"][1])
        el_pos  = Vector(BONE_LAYOUT[f"UpperArm.{sfx}"][1])
        wr_pos  = Vector(BONE_LAYOUT[f"Forearm.{sfx}"][1])
        ha_tail = Vector(BONE_LAYOUT[f"Hand.{sfx}"][1])

        # Multi-layered shoulder pauldron + deltoid contour
        cb.sphere((side * 0.195, 0.0, 1.404), (0.076, 0.080, 0.072), "chr_secondary", _rigid(f"Shoulder.{sfx}"), u=22, v=16)
        cb.box((side * 0.218, 0.0, 1.430), (0.076, 0.102, 0.032), "chr_accent", _rigid(f"Shoulder.{sfx}"),
               rot=(0.0, side * math.radians(18), 0.0), bevel=0.010, bevel_segs=2)
        cb.box((side * 0.236, 0.0, 1.416), (0.018, 0.072, 0.014), "chr_glow", _rigid(f"Shoulder.{sfx}"),
               rot=(0.0, side * math.radians(24), 0.0), bevel=0.004, bevel_segs=1)

        # Upper arm + bicep contour + sleeve cuff
        cb.capsule(sh_tail, el_pos, 0.058, 0.048, "chr_primary",
                   lambda c, s=sfx: _blend_z(c.z, 1.09, 1.22, f"Forearm.{s}", f"UpperArm.{s}"),
                   radial=22, cap_r=6, body_r=7)
        bicep_c = sh_tail.lerp(el_pos, 0.45) + Vector((0.0, 0.014, 0.0))
        cb.sphere(bicep_c, (0.050, 0.054, 0.068), "chr_primary", _rigid(f"UpperArm.{sfx}"), u=16, v=12)
        # Elbow armor cup + twin strap
        cb.sphere(el_pos + Vector((side * 0.012, -0.028, 0.0)), (0.046, 0.044, 0.048), "chr_dark_trim", _rigid(f"Forearm.{sfx}"), u=18, v=12)
        cb.torus(el_pos + Vector((0.0, 0.0, 0.022)), 0.049, 0.007, 18, 8, "chr_accent", _rigid(f"UpperArm.{sfx}"))
        # Forearm + sporty cuff + glowing smart-band
        cb.capsule(el_pos, wr_pos, 0.047, 0.037, "chr_secondary", _rigid(f"Forearm.{sfx}"), radial=22, cap_r=6, body_r=7)
        mid_w = el_pos.lerp(wr_pos, 0.78)
        cb.cyl(mid_w, 0.046, 0.043, 0.058, "chr_accent", _rigid(f"Forearm.{sfx}"), segs=22, rot=(0.0, side * math.radians(14), 0.0))
        cb.box(mid_w + Vector((side * 0.042, 0.0, 0.0)), (0.014, 0.034, 0.026), "chr_glow", _rigid(f"Forearm.{sfx}"), bevel=0.004, bevel_segs=1)

        # Articulated gloved hand (palm + knuckle guard + curled fingers + thumb!)
        hand_c = wr_pos.lerp(ha_tail, 0.45)
        cb.box(hand_c, (0.056, 0.072, 0.076), "chr_dark_trim", _rigid(f"Hand.{sfx}"), bevel=0.016, bevel_segs=2)
        cb.box(hand_c + Vector((side * 0.026, 0.0, 0.006)), (0.018, 0.064, 0.024), "chr_accent", _rigid(f"Hand.{sfx}"), bevel=0.005, bevel_segs=2)
        # 4 sculpted fingers subtly curled forward
        for fi, fy in enumerate((-0.024, -0.008, 0.008, 0.024)):
            flen = 0.046 if fi in (1, 2) else 0.038
            cb.capsule(hand_c + Vector((0.0, fy, -0.030)),
                       hand_c + Vector((-side * 0.014, fy, -0.030 - flen)),
                       0.011, 0.008, "chr_dark_trim", _rigid(f"Hand.{sfx}"), radial=8, cap_r=2, body_r=2)
        cb.capsule(hand_c + Vector((-side * 0.018, 0.032, 0.016)),
                   hand_c + Vector((-side * 0.028, 0.048, -0.020)),
                   0.014, 0.010, "chr_dark_trim", _rigid(f"Hand.{sfx}"), radial=10, cap_r=3, body_r=2)

        # Leg
        hp_pos = Vector(BONE_LAYOUT[f"Thigh.{sfx}"][0])
        kn_pos = Vector(BONE_LAYOUT[f"Thigh.{sfx}"][1])
        an_pos = Vector(BONE_LAYOUT[f"Shin.{sfx}"][1])

        # Thigh + quad muscle contour + side armored track stripe
        cb.capsule(hp_pos, kn_pos, 0.090, 0.064, "chr_dark_trim",
                   lambda c, s=sfx: _blend_z(c.z, 0.45, 0.56, f"Shin.{s}", f"Thigh.{s}"),
                   radial=24, cap_r=6, body_r=8)
        cb.sphere(hp_pos.lerp(kn_pos, 0.42) + Vector((0.0, 0.022, 0.0)), (0.072, 0.068, 0.135), "chr_dark_trim",
                  lambda c, s=sfx: _blend_z(c.z, 0.46, 0.56, f"Shin.{s}", f"Thigh.{s}"), u=16, v=12)
        cb.box(hp_pos.lerp(kn_pos, 0.48) + Vector((side * 0.074, 0.0, 0.0)), (0.024, 0.062, 0.255), "chr_primary", _rigid(f"Thigh.{sfx}"), bevel=0.008, bevel_segs=2)
        cb.box(hp_pos.lerp(kn_pos, 0.48) + Vector((side * 0.086, 0.0, 0.0)), (0.010, 0.020, 0.195), "chr_glow", _rigid(f"Thigh.{sfx}"), bevel=0.003, bevel_segs=1)
        # Sculpted knee guard + dual hinge bolts + top/bottom strap
        cb.sphere(kn_pos + Vector((0.0, 0.048, 0.0)), (0.060, 0.048, 0.068), "chr_accent", _rigid(f"Shin.{sfx}"), u=22, v=14)
        cb.box(kn_pos + Vector((0.0, 0.084, 0.002)), (0.056, 0.018, 0.042), "chr_dark_trim", _rigid(f"Shin.{sfx}"), bevel=0.006, bevel_segs=2)
        for sx_b in (-1.0, 1.0):
            cb.cyl(kn_pos + Vector((sx_b * 0.056, 0.014, 0.0)), 0.016, 0.016, 0.020, "metal_bright", _rigid(f"Shin.{sfx}"), segs=12, rot=(0.0, math.pi * 0.5, 0.0))

        # Shin + sculpted calf + ribbed ankle cuff
        cb.capsule(kn_pos, an_pos, 0.068, 0.046, "chr_primary", _rigid(f"Shin.{sfx}"), radial=24, cap_r=6, body_r=8)
        cb.sphere(kn_pos.lerp(an_pos, 0.34) + Vector((0.0, -0.024, 0.0)), (0.056, 0.054, 0.098), "chr_primary", _rigid(f"Shin.{sfx}"), u=16, v=12)
        cb.box(kn_pos.lerp(an_pos, 0.52) + Vector((0.0, 0.050, 0.0)), (0.062, 0.022, 0.210), "chr_secondary", _rigid(f"Shin.{sfx}"), bevel=0.008, bevel_segs=2)
        cb.cyl(an_pos + Vector((0.0, 0.0, 0.032)), 0.058, 0.056, 0.060, "chr_secondary", _rigid(f"Shin.{sfx}"), segs=22)
        cb.torus(an_pos + Vector((0.0, 0.0, 0.062)), 0.058, 0.008, 22, 8, "chr_accent", _rigid(f"Shin.{sfx}"))

        # High-detail athletic running sneaker (sole strictly >= Z=0.0!)
        cb.box((side * 0.105, 0.024, 0.050), (0.108, 0.168, 0.080), "chr_secondary", _rigid(f"Foot.{sfx}"), bevel=0.022, bevel_segs=3)
        cb.box((side * 0.105, 0.022, 0.017), (0.118, 0.176, 0.034), "chr_dark_trim", _rigid(f"Foot.{sfx}"), bevel=0.010, bevel_segs=2)
        # Heel stabilizer clip + air-cushion glow unit!
        cb.box((side * 0.105, -0.060, 0.048), (0.088, 0.026, 0.038), "chr_accent", _rigid(f"Foot.{sfx}"), bevel=0.008, bevel_segs=2)
        cb.box((side * 0.105, -0.066, 0.024), (0.078, 0.020, 0.020), "chr_glow", _rigid(f"Foot.{sfx}"), bevel=0.004, bevel_segs=1)
        # Tongue & 3 crisp criss-cross lace bars
        cb.box((side * 0.105, 0.072, 0.088), (0.068, 0.066, 0.024), "chr_primary", _rigid(f"Foot.{sfx}"), rot=(math.radians(32), 0.0, 0.0), bevel=0.006, bevel_segs=2)
        for li in range(3):
            cb.box((side * 0.105, 0.070 + li * 0.028, 0.084 - li * 0.011), (0.076, 0.012, 0.010), "chr_glow", _rigid(f"Foot.{sfx}"), bevel=0.003, bevel_segs=1)
        # Toe cap + ribbed forefoot sole tread
        cb.box((side * 0.105, 0.156, 0.040), (0.102, 0.122, 0.062), "chr_accent", _rigid(f"Toe.{sfx}"), bevel=0.020, bevel_segs=3)
        cb.box((side * 0.105, 0.156, 0.014), (0.110, 0.126, 0.028), "chr_dark_trim", _rigid(f"Toe.{sfx}"), bevel=0.008, bevel_segs=2)

    return cb.finalize("CHR_Template", arm_obj, mat, col)


def build_chr_hero_a(arm_obj: bpy.types.Object, mat: bpy.types.Material, col: bpy.types.Collection) -> bpy.types.Object:
    """High-detail Cyber-Vanguard reskin (~30k tris, twin thrusters, energy scarf ribbons, hover-boots)."""
    cb = CharacterBuilder()

    # Pelvis / Cyber tactical harness + layered hip tassets
    cb.sphere((0.0, -0.005, 0.942), (0.166, 0.122, 0.112), "chr_primary", _rigid("Hips"), u=30, v=18)
    cb.cyl((0.0, 0.0, 1.010), 0.154, 0.162, 0.064, "chr_dark_trim", _rigid("Hips"), segs=32)
    cb.torus((0.0, 0.0, 1.010), 0.160, 0.010, 32, 10, "chr_glow", _rigid("Hips"))
    cb.box((0.0, 0.138, 1.010), (0.118, 0.042, 0.068), "chr_secondary", _rigid("Hips"), bevel=0.012, bevel_segs=3)
    cb.box((0.0, 0.158, 1.010), (0.066, 0.016, 0.036), "chr_glow", _rigid("Hips"), bevel=0.005, bevel_segs=2)
    for side in (-1.0, 1.0):
        # Layered armored hip skirts
        cb.box((side * 0.170, 0.0, 0.916), (0.040, 0.158, 0.170), "chr_secondary", _rigid("Hips"),
               rot=(0.0, side * math.radians(-14), 0.0), bevel=0.012, bevel_segs=2)
        cb.box((side * 0.192, -0.01, 0.916), (0.016, 0.128, 0.128), "chr_accent", _rigid("Hips"),
               rot=(0.0, side * math.radians(-14), 0.0), bevel=0.006, bevel_segs=2)
        cb.box((side * 0.198, -0.01, 0.900), (0.010, 0.024, 0.110), "chr_glow", _rigid("Hips"),
               rot=(0.0, side * math.radians(-14), 0.0), bevel=0.003, bevel_segs=1)

    # Torso: segmented cyber core armor
    cb.capsule((0.0, 0.0, 1.02), (0.0, 0.004, 1.255), 0.130, 0.162, "chr_primary",
               lambda c: _blend_z(c.z, 1.00, 1.27, "Hips", "Chest"), radial=28, cap_r=6, body_r=8)
    for rz in (1.08, 1.135, 1.19):
        cb.torus((0.0, 0.004, rz), 0.136 + (rz - 1.08) * 0.18, 0.010, 28, 8, "chr_dark_trim",
                 lambda c: _blend_z(c.z, 1.00, 1.27, "Hips", "Chest"))
    cb.capsule((0.0, 0.0, 1.225), (0.0, 0.006, 1.405), 0.168, 0.190, "chr_primary",
               lambda c: _blend_z(c.z, 1.16, 1.32, "Spine", "Chest"), radial=30, cap_r=6, body_r=8)
    # Multi-piece sculpted chest vest + glowing arc reactor
    for side in (-1.0, 1.0):
        cb.box((side * 0.095, 0.132, 1.352), (0.118, 0.072, 0.162), "chr_secondary", _rigid("Chest"),
               rot=(0.0, side * math.radians(-10), side * math.radians(-10)), bevel=0.018, bevel_segs=3)
        cb.box((side * 0.112, 0.168, 1.385), (0.068, 0.018, 0.020), "chr_glow", _rigid("Chest"),
               rot=(0.0, side * math.radians(-14), side * math.radians(-10)), bevel=0.004, bevel_segs=1)
    cb.box((0.0, 0.172, 1.356), (0.112, 0.032, 0.076), "chr_dark_trim", _rigid("Chest"), bevel=0.012, bevel_segs=2)
    cb.cyl((0.0, 0.188, 1.356), 0.036, 0.032, 0.018, "chr_glow", _rigid("Chest"), segs=22, rot=(math.pi * 0.5, 0.0, 0.0))
    cb.torus((0.0, 0.186, 1.356), 0.040, 0.007, 22, 8, "metal_bright", _rigid("Chest"), rot=(math.pi * 0.5, 0.0, 0.0))

    # Twin vectoring cyber thruster backpack (signature chase-camera view!)
    cb.box((0.0, -0.145, 1.335), (0.225, 0.088, 0.232), "chr_dark_trim", _rigid("Chest"), bevel=0.022, bevel_segs=3)
    cb.box((0.0, -0.194, 1.335), (0.064, 0.028, 0.178), "chr_glow", _rigid("Chest"), bevel=0.008, bevel_segs=2)
    for side in (-1.0, 1.0):
        cb.cyl((side * 0.102, -0.182, 1.338), 0.048, 0.056, 0.265, "chr_secondary", _rigid("Chest"), segs=24, rot=(math.radians(-8), 0.0, 0.0))
        cb.torus((side * 0.102, -0.180, 1.380), 0.054, 0.009, 24, 10, "metal_bright", _rigid("Chest"), rot=(math.radians(-8), 0.0, 0.0))
        cb.torus((side * 0.102, -0.186, 1.300), 0.051, 0.009, 24, 10, "metal_bright", _rigid("Chest"), rot=(math.radians(-8), 0.0, 0.0))
        cb.cyl((side * 0.102, -0.198, 1.202), 0.044, 0.032, 0.062, "chr_dark_trim", _rigid("Chest"), segs=20, rot=(math.radians(-8), 0.0, 0.0))
        cb.cyl((side * 0.102, -0.204, 1.178), 0.030, 0.018, 0.038, "chr_glow", _rigid("Chest"), segs=18, rot=(math.radians(-8), 0.0, 0.0))
        # Swept stabilizer winglet on thruster
        cb.box((side * 0.158, -0.212, 1.345), (0.088, 0.018, 0.145), "chr_accent", _rigid("Chest"),
               rot=(math.radians(-10), side * math.radians(12), side * math.radians(-22)), bevel=0.006, bevel_segs=2)

    # High cyber collar halo + braided twin energy scarf ribbons
    cb.cyl((0.0, 0.0, 1.448), 0.128, 0.120, 0.062, "chr_secondary", _rigid("Chest"), segs=28)
    cb.torus((0.0, 0.0, 1.476), 0.122, 0.010, 28, 10, "chr_glow", _rigid("Chest"))
    for side in (-1.0, 1.0):
        # Segmented flowing ribbon curve
        cb.tube([
            (side * 0.082, -0.118, 1.452),
            (side * 0.106, -0.198, 1.390),
            (side * 0.132, -0.268, 1.275),
            (side * 0.146, -0.322, 1.148),
        ], [0.028, 0.026, 0.022, 0.012], 12, "chr_accent", _rigid("Chest"))
        cb.tube([
            (side * 0.082, -0.128, 1.445),
            (side * 0.108, -0.210, 1.384),
            (side * 0.134, -0.280, 1.270),
            (side * 0.148, -0.330, 1.152),
        ], [0.012, 0.011, 0.009, 0.005], 8, "chr_glow", _rigid("Chest"))

    # Neck
    cb.capsule((0.0, 0.0, 1.430), (0.0, 0.0, 1.525), 0.064, 0.056, "chr_skin_dark",
               lambda c: _blend_z(c.z, 1.42, 1.53, "Chest", "Neck"), radial=22, cap_r=4, body_r=4)

    # Head: sharp cyber-ninja helmet + glowing split visor + twin blade antennae
    cb.sphere((0.0, 0.006, 1.624), (0.116, 0.134, 0.124), "chr_primary", _rigid("Head"), u=34, v=22)
    cb.sphere((0.0, 0.048, 1.572), (0.090, 0.098, 0.064), "chr_dark_trim", _rigid("Head"), u=24, v=14)
    cb.sphere((0.0, 0.074, 1.628), (0.108, 0.092, 0.048), "chr_visor", _rigid("Head"), u=28, v=14)
    cb.box((0.0, 0.146, 1.648), (0.162, 0.022, 0.016), "chr_glow", _rigid("Head"), bevel=0.005, bevel_segs=2)
    cb.box((0.0, -0.112, 1.616), (0.108, 0.042, 0.064), "chr_dark_trim", _rigid("Head"), bevel=0.012, bevel_segs=2)
    cb.box((0.0, -0.136, 1.616), (0.072, 0.012, 0.020), "chr_glow", _rigid("Head"), bevel=0.004, bevel_segs=1)
    for side in (-1.0, 1.0):
        # Swept twin blade antennae with glowing spine
        cb.capsule((side * 0.076, -0.010, 1.696), (side * 0.122, -0.155, 1.820), 0.032, 0.008, "chr_secondary", _rigid("Head"), radial=14, cap_r=4, body_r=5)
        cb.capsule((side * 0.082, -0.002, 1.702), (side * 0.116, -0.135, 1.802), 0.016, 0.005, "chr_glow", _rigid("Head"), radial=10, cap_r=3, body_r=3)
        cb.cyl((side * 0.112, -0.004, 1.620), 0.034, 0.028, 0.028, "metal_bright", _rigid("Head"), segs=18, rot=(0.0, math.pi * 0.5, 0.0))

    # Limbs (swept winged pauldrons, holo bracers, articulated cyber gloves, armored hover greaves)
    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        sh_tail = Vector(BONE_LAYOUT[f"Shoulder.{sfx}"][1])
        el_pos  = Vector(BONE_LAYOUT[f"UpperArm.{sfx}"][1])
        wr_pos  = Vector(BONE_LAYOUT[f"Forearm.{sfx}"][1])
        ha_tail = Vector(BONE_LAYOUT[f"Hand.{sfx}"][1])

        # Multi-layered swept wing pauldron
        cb.box((side * 0.214, 0.0, 1.425), (0.112, 0.145, 0.058), "chr_secondary", _rigid(f"Shoulder.{sfx}"),
               rot=(0.0, side * math.radians(-18), 0.0), bevel=0.014, bevel_segs=3)
        cb.box((side * 0.264, -0.016, 1.452), (0.048, 0.125, 0.020), "chr_glow", _rigid(f"Shoulder.{sfx}"),
               rot=(0.0, side * math.radians(-22), 0.0), bevel=0.005, bevel_segs=2)
        cb.sphere((side * 0.194, 0.0, 1.402), (0.068, 0.072, 0.064), "chr_dark_trim", _rigid(f"Shoulder.{sfx}"), u=18, v=12)

        cb.capsule(sh_tail, el_pos, 0.052, 0.044, "chr_primary",
                   lambda c, s=sfx: _blend_z(c.z, 1.09, 1.22, f"Forearm.{s}", f"UpperArm.{s}"),
                   radial=22, cap_r=6, body_r=7)
        cb.torus(el_pos + Vector((0.0, 0.0, 0.020)), 0.046, 0.008, 18, 8, "metal_bright", _rigid(f"UpperArm.{sfx}"))
        cb.capsule(el_pos, wr_pos, 0.044, 0.036, "chr_dark_trim", _rigid(f"Forearm.{sfx}"), radial=22, cap_r=6, body_r=7)
        mid_f = el_pos.lerp(wr_pos, 0.52)
        cb.box(mid_f + Vector((side * 0.028, 0.0, 0.0)), (0.046, 0.080, 0.168), "chr_secondary", _rigid(f"Forearm.{sfx}"),
               rot=(0.0, side * math.radians(14), 0.0), bevel=0.012, bevel_segs=2)
        cb.box(mid_f + Vector((side * 0.052, 0.0, 0.0)), (0.014, 0.028, 0.132), "chr_glow", _rigid(f"Forearm.{sfx}"),
               rot=(0.0, side * math.radians(14), 0.0), bevel=0.004, bevel_segs=1)

        hand_c = wr_pos.lerp(ha_tail, 0.45)
        cb.box(hand_c, (0.054, 0.070, 0.076), "chr_accent", _rigid(f"Hand.{sfx}"), bevel=0.016, bevel_segs=2)
        for fi, fy in enumerate((-0.022, -0.007, 0.008, 0.023)):
            cb.capsule(hand_c + Vector((0.0, fy, -0.030)),
                       hand_c + Vector((-side * 0.012, fy, -0.070)),
                       0.010, 0.007, "chr_dark_trim", _rigid(f"Hand.{sfx}"), radial=8, cap_r=2, body_r=2)

        hp_pos = Vector(BONE_LAYOUT[f"Thigh.{sfx}"][0])
        kn_pos = Vector(BONE_LAYOUT[f"Thigh.{sfx}"][1])
        an_pos = Vector(BONE_LAYOUT[f"Shin.{sfx}"][1])
        cb.capsule(hp_pos, kn_pos, 0.086, 0.062, "chr_primary",
                   lambda c, s=sfx: _blend_z(c.z, 0.45, 0.56, f"Shin.{s}", f"Thigh.{s}"),
                   radial=24, cap_r=6, body_r=8)
        cb.box(hp_pos.lerp(kn_pos, 0.50) + Vector((side * 0.074, 0.0, 0.0)), (0.028, 0.078, 0.265), "chr_accent", _rigid(f"Thigh.{sfx}"), bevel=0.008, bevel_segs=2)
        cb.box(hp_pos.lerp(kn_pos, 0.50) + Vector((side * 0.088, 0.0, 0.0)), (0.012, 0.022, 0.210), "chr_glow", _rigid(f"Thigh.{sfx}"), bevel=0.003, bevel_segs=1)
        cb.box(kn_pos + Vector((0.0, 0.052, 0.010)), (0.088, 0.062, 0.098), "chr_secondary", _rigid(f"Shin.{sfx}"), bevel=0.016, bevel_segs=3)
        cb.capsule(kn_pos, an_pos, 0.060, 0.044, "chr_dark_trim", _rigid(f"Shin.{sfx}"), radial=24, cap_r=6, body_r=8)
        # Flared angular cyber greaves + side fin + glowing strut
        cb.box(kn_pos.lerp(an_pos, 0.48) + Vector((side * 0.038, 0.014, 0.0)), (0.058, 0.122, 0.295), "chr_secondary", _rigid(f"Shin.{sfx}"), bevel=0.014, bevel_segs=3)
        cb.box(kn_pos.lerp(an_pos, 0.48) + Vector((side * 0.066, -0.026, 0.0)), (0.016, 0.026, 0.236), "chr_glow", _rigid(f"Shin.{sfx}"), bevel=0.004, bevel_segs=1)
        cb.strut(kn_pos + Vector((side * 0.048, -0.038, -0.04)), an_pos + Vector((side * 0.042, -0.046, 0.06)), 0.012, 10, "metal_bright", _rigid(f"Shin.{sfx}"))

        # Hover-blade cyber boots (Z >= 0.0)
        cb.box((side * 0.105, 0.024, 0.050), (0.112, 0.176, 0.082), "chr_primary", _rigid(f"Foot.{sfx}"), bevel=0.022, bevel_segs=3)
        cb.box((side * 0.105, 0.022, 0.015), (0.122, 0.184, 0.030), "chr_glow", _rigid(f"Foot.{sfx}"), bevel=0.008, bevel_segs=2)
        cb.box((side * 0.105, -0.068, 0.056), (0.086, 0.028, 0.038), "metal_bright", _rigid(f"Foot.{sfx}"), bevel=0.008, bevel_segs=2)
        cb.box((side * 0.105, 0.156, 0.040), (0.106, 0.128, 0.060), "chr_secondary", _rigid(f"Toe.{sfx}"), bevel=0.020, bevel_segs=3)
        cb.box((side * 0.105, 0.156, 0.014), (0.114, 0.132, 0.028), "chr_glow", _rigid(f"Toe.{sfx}"), bevel=0.006, bevel_segs=2)

    return cb.finalize("CHR_Hero_A", arm_obj, mat, col)


# ---------------------------------------------------------------------------
# Animation Authoring (Blender 5.3 Layered/Slotted Actions)
# ---------------------------------------------------------------------------

def _pose_q(bone: bpy.types.Bone, rx_deg: float = 0.0, ry_deg: float = 0.0, rz_deg: float = 0.0) -> Quaternion:
    """Convert an Armature-space XYZ Euler delta (deg) into pose-bone local rotation quaternion.

    Convention in Armature/Character space (+X right, +Y forward, +Z up):
      rx > 0: swing downward limb forward (+Y), or lean upright torso backward (-Y)
      rx < 0: lean upright torso forward (+Y), or bend knee backward
      ry > 0: tilt left limb outward (-X)
      ry < 0: tilt right limb outward (+X)
      rz > 0: twist counter-clockwise from above (right side swings forward)
    """
    r_arm = Euler((math.radians(rx_deg), math.radians(ry_deg), math.radians(rz_deg)), "XYZ").to_matrix()
    rest = bone.matrix_local.to_3x3()
    m_local = rest.inverted() @ r_arm @ rest
    return m_local.to_quaternion()


def _hips_loc(bone: bpy.types.Bone, dx: float = 0.0, dy: float = 0.0, dz: float = 0.0) -> Vector:
    rest = bone.matrix_local.to_3x3()
    return rest.inverted() @ Vector((dx, dy, dz))


def _ensure_fcurve(cbag, data_path: str, index: int):
    for fc in cbag.fcurves:
        if fc.data_path == data_path and fc.array_index == index:
            return fc
    return cbag.fcurves.new(data_path=data_path, index=index)


def _insert_quat(cbag, bname: str, frame: float, q: Quaternion, interp: str = "BEZIER") -> None:
    dp = f'pose.bones["{bname}"].rotation_quaternion'
    for i in range(4):
        fc = _ensure_fcurve(cbag, dp, i)
        kp = fc.keyframe_points.insert(frame, q[i], options={"FAST"})
        kp.interpolation = interp


def _insert_loc(cbag, bname: str, frame: float, v: Vector, interp: str = "BEZIER") -> None:
    dp = f'pose.bones["{bname}"].location'
    for i in range(3):
        fc = _ensure_fcurve(cbag, dp, i)
        kp = fc.keyframe_points.insert(frame, v[i], options={"FAST"})
        kp.interpolation = interp


def _bake_pose_action(arm_obj: bpy.types.Object, name: str, f_start: int, f_end: int, loop: bool, keyframes: list[tuple[int, tuple, dict]]) -> bpy.types.Action:
    """Create a Blender 5.3 slotted Action with smooth quaternion continuity."""
    act = bpy.data.actions.new(name=name)
    act.use_fake_user = True
    act.use_frame_range = True
    act.frame_start = f_start
    act.frame_end = f_end
    act.use_cyclic = loop

    slot = act.slots.new(id_type="OBJECT", name=arm_obj.name)
    cbag = anim_utils.action_ensure_channelbag_for_slot(act, slot)

    # Track previous quaternion per bone so we enforce dot(q, prev_q) >= 0 (no 360 flips!)
    prev_q: dict[str, Quaternion] = {}
    bones = arm_obj.data.bones

    for frame, hips_xyz, pose_dict in keyframes:
        hl = _hips_loc(bones["Hips"], *hips_xyz)
        _insert_loc(cbag, "Hips", float(frame), hl)

        for bn in REQUIRED_BONES:
            rx, ry, rz = pose_dict.get(bn, (0.0, 0.0, 0.0))
            q = _pose_q(bones[bn], rx, ry, rz)
            if bn in prev_q and prev_q[bn].dot(q) < 0.0:
                q = Quaternion((-q.w, -q.x, -q.y, -q.z))
            prev_q[bn] = q.copy()
            _insert_quat(cbag, bn, float(frame), q)

    for fc in cbag.fcurves:
        fc.update()

    # Attach as NLA track so all 11 actions live cleanly on the armature
    if arm_obj.animation_data is None:
        arm_obj.animation_data_create()
    track = arm_obj.animation_data.nla_tracks.new()
    track.name = name
    strip = track.strips.new(name, f_start, act)
    strip.action_slot = slot
    track.mute = True
    return act


def build_all_animations(arm_obj: bpy.types.Object) -> list[bpy.types.Action]:
    """Author all 11 exact contract Actions on RIG_Template."""
    # Helper shorthand for clean readable pose definitions
    actions = []

    # 1. Idle (2.0s, f1..61 loop): calm breathing, soft weight shift, arms relaxed
    actions.append(_bake_pose_action(arm_obj, "Idle", 1, 61, True, [
        (1,  (0.0, 0.0, -0.015), {"Spine": (-2, 0, 0), "Chest": (1, 0, 0), "Head": (1, 0, -2),
                                  "UpperArm.L": (4, 6, 0), "Forearm.L": (16, 0, 0),
                                  "UpperArm.R": (-2, -6, 0), "Forearm.R": (16, 0, 0),
                                  "Thigh.L": (3, 2, 0), "Shin.L": (-6, 0, 0), "Foot.L": (3, 0, 0),
                                  "Thigh.R": (-2, -2, 0), "Shin.R": (-4, 0, 0), "Foot.R": (6, 0, 0)}),
        (16, (0.01, 0.0, 0.005), {"Spine": (-3, 0, 2), "Chest": (-4, 0, 1), "Head": (3, 0, 3),
                                  "UpperArm.L": (0, 8, 0), "Forearm.L": (18, 0, 0),
                                  "UpperArm.R": (3, -8, 0), "Forearm.R": (18, 0, 0),
                                  "Thigh.L": (1, 2, 0), "Shin.L": (-3, 0, 0), "Foot.L": (2, 0, 0),
                                  "Thigh.R": (-1, -2, 0), "Shin.R": (-2, 0, 0), "Foot.R": (3, 0, 0)}),
        (31, (0.0, 0.0, -0.020), {"Spine": (-2, 0, 0), "Chest": (2, 0, 0), "Head": (0, 0, 2),
                                  "UpperArm.L": (-3, 5, 0), "Forearm.L": (14, 0, 0),
                                  "UpperArm.R": (5, -5, 0), "Forearm.R": (14, 0, 0),
                                  "Thigh.L": (4, 2, 0), "Shin.L": (-8, 0, 0), "Foot.L": (4, 0, 0),
                                  "Thigh.R": (-2, -2, 0), "Shin.R": (-5, 0, 0), "Foot.R": (7, 0, 0)}),
        (46, (-0.01, 0.0, 0.004),{"Spine": (-3, 0, -2), "Chest": (-4, 0, -1), "Head": (3, 0, -3),
                                  "UpperArm.L": (2, 8, 0), "Forearm.L": (19, 0, 0),
                                  "UpperArm.R": (0, -8, 0), "Forearm.R": (19, 0, 0),
                                  "Thigh.L": (1, 2, 0), "Shin.L": (-3, 0, 0), "Foot.L": (2, 0, 0),
                                  "Thigh.R": (-1, -2, 0), "Shin.R": (-2, 0, 0), "Foot.R": (3, 0, 0)}),
        (61, (0.0, 0.0, -0.015), {"Spine": (-2, 0, 0), "Chest": (1, 0, 0), "Head": (1, 0, -2),
                                  "UpperArm.L": (4, 6, 0), "Forearm.L": (16, 0, 0),
                                  "UpperArm.R": (-2, -6, 0), "Forearm.R": (16, 0, 0),
                                  "Thigh.L": (3, 2, 0), "Shin.L": (-6, 0, 0), "Foot.L": (3, 0, 0),
                                  "Thigh.R": (-2, -2, 0), "Shin.R": (-4, 0, 0), "Foot.R": (6, 0, 0)}),
    ]))

    # 2. Run (0.6s, f1..19 loop): energetic in-place 2-step parkour sprint cycle
    run_contact_L = {
        "Hips_rot": (0, 0, -10),
        "Spine": (-12, 0, 6), "Chest": (-10, 0, 12), "Neck": (8, 0, -4), "Head": (12, 0, -4),
        "UpperArm.L": (-48, 8, 0), "Forearm.L": (72, 0, 0),
        "UpperArm.R": (56, -8, 0), "Forearm.R": (88, 0, 0),
        "Thigh.L": (42, 0, 0), "Shin.L": (-16, 0, 0), "Foot.L": (14, 0, 0), "Toe.L": (-10, 0, 0),
        "Thigh.R": (-38, 0, 0), "Shin.R": (-48, 0, 0), "Foot.R": (-18, 0, 0), "Toe.R": (26, 0, 0),
    }
    run_pass_L = {
        "Hips_rot": (0, 0, -2),
        "Spine": (-14, 0, 2), "Chest": (-8, 0, 3), "Neck": (9, 0, -1), "Head": (11, 0, -1),
        "UpperArm.L": (4, 8, 0), "Forearm.L": (84, 0, 0),
        "UpperArm.R": (-4, -8, 0), "Forearm.R": (84, 0, 0),
        "Thigh.L": (8, 0, 0), "Shin.L": (-34, 0, 0), "Foot.L": (24, 0, 0), "Toe.L": (0, 0, 0),
        "Thigh.R": (48, 0, 0), "Shin.R": (-92, 0, 0), "Foot.R": (6, 0, 0), "Toe.R": (10, 0, 0),
    }
    run_contact_R = {
        "Hips_rot": (0, 0, 10),
        "Spine": (-12, 0, -6), "Chest": (-10, 0, -12), "Neck": (8, 0, 4), "Head": (12, 0, 4),
        "UpperArm.R": (-48, -8, 0), "Forearm.R": (72, 0, 0),
        "UpperArm.L": (56, 8, 0), "Forearm.L": (88, 0, 0),
        "Thigh.R": (42, 0, 0), "Shin.R": (-16, 0, 0), "Foot.R": (14, 0, 0), "Toe.R": (-10, 0, 0),
        "Thigh.L": (-38, 0, 0), "Shin.L": (-48, 0, 0), "Foot.L": (-18, 0, 0), "Toe.L": (26, 0, 0),
    }
    run_pass_R = {
        "Hips_rot": (0, 0, 2),
        "Spine": (-14, 0, -2), "Chest": (-8, 0, -3), "Neck": (9, 0, 1), "Head": (11, 0, 1),
        "UpperArm.R": (4, -8, 0), "Forearm.R": (84, 0, 0),
        "UpperArm.L": (-4, 8, 0), "Forearm.L": (84, 0, 0),
        "Thigh.R": (8, 0, 0), "Shin.R": (-34, 0, 0), "Foot.R": (24, 0, 0), "Toe.R": (0, 0, 0),
        "Thigh.L": (48, 0, 0), "Shin.L": (-92, 0, 0), "Foot.L": (6, 0, 0), "Toe.L": (10, 0, 0),
    }

    def _with_hips(d):
        out = {k: v for k, v in d.items() if k != "Hips_rot"}
        out["Hips"] = d["Hips_rot"]
        return out

    actions.append(_bake_pose_action(arm_obj, "Run", 1, 19, True, [
        (1,  (0.0, 0.0, -0.055), _with_hips(run_contact_L)),
        (5,  (0.0, 0.0,  0.030), _with_hips(run_pass_L)),
        (10, (0.0, 0.0, -0.055), _with_hips(run_contact_R)),
        (14, (0.0, 0.0,  0.030), _with_hips(run_pass_R)),
        (19, (0.0, 0.0, -0.055), _with_hips(run_contact_L)),
    ]))

    # 3. Jump_Start (0.4s, f1..13): quick crouch -> explosive takeoff
    actions.append(_bake_pose_action(arm_obj, "Jump_Start", 1, 13, False, [
        (1,  (0.0, 0.0, -0.04), {"Spine": (-12, 0, 0), "Chest": (-10, 0, 0), "Head": (12, 0, 0),
                                 "UpperArm.L": (20, 8, 0), "Forearm.L": (75, 0, 0),
                                 "UpperArm.R": (-20, -8, 0), "Forearm.R": (75, 0, 0),
                                 "Thigh.L": (22, 0, 0), "Shin.L": (-30, 0, 0), "Foot.L": (10, 0, 0),
                                 "Thigh.R": (-10, 0, 0), "Shin.R": (-22, 0, 0), "Foot.R": (16, 0, 0)}),
        (4,  (0.0, 0.0, -0.24), {"Spine": (-24, 0, 0), "Chest": (-14, 0, 0), "Head": (24, 0, 0),
                                 "UpperArm.L": (-42, 16, 0), "Forearm.L": (65, 0, 0),
                                 "UpperArm.R": (-42, -16, 0), "Forearm.R": (65, 0, 0),
                                 "Thigh.L": (56, 3, 0), "Shin.L": (-86, 0, 0), "Foot.L": (30, 0, 0),
                                 "Thigh.R": (56, -3, 0), "Shin.R": (-86, 0, 0), "Foot.R": (30, 0, 0)}),
        (9,  (0.0, 0.0,  0.10), {"Spine": (-4, 0, 0), "Chest": (8, 0, 0), "Head": (4, 0, 0),
                                 "UpperArm.L": (132, 22, 0), "Forearm.L": (30, 0, 0),
                                 "UpperArm.R": (118, -22, 0), "Forearm.R": (36, 0, 0),
                                 "Thigh.L": (12, 0, 0), "Shin.L": (-14, 0, 0), "Foot.L": (-32, 0, 0),
                                 "Thigh.R": (-14, 0, 0), "Shin.R": (-12, 0, 0), "Foot.R": (-38, 0, 0)}),
        (13, (0.0, 0.0,  0.14), {"Spine": (-8, 0, 0), "Chest": (-4, 0, 0), "Head": (6, 0, 0),
                                 "UpperArm.L": (108, 28, 0), "Forearm.L": (48, 0, 0),
                                 "UpperArm.R": (82, -28, 0), "Forearm.R": (58, 0, 0),
                                 "Thigh.L": (58, 4, 0), "Shin.L": (-76, 0, 0), "Foot.L": (-14, 0, 0),
                                 "Thigh.R": (-16, -4, 0), "Shin.R": (-54, 0, 0), "Foot.R": (-26, 0, 0)}),
    ]))

    # 4. Jump_Air (0.6s, f1..19 loop): athletic airborne tuck / float (also used for Jetpack!)
    ja_a = {"Spine": (-12, 0, 0), "Chest": (-6, 0, 0), "Head": (12, 0, 0),
            "UpperArm.L": (76, 36, 0), "Forearm.L": (64, 0, 0),
            "UpperArm.R": (54, -36, 0), "Forearm.R": (72, 0, 0),
            "Thigh.L": (58, 6, 0), "Shin.L": (-78, 0, 0), "Foot.L": (-18, 0, 0),
            "Thigh.R": (10, -6, 0), "Shin.R": (-52, 0, 0), "Foot.R": (-28, 0, 0)}
    ja_b = {"Spine": (-15, 0, 0), "Chest": (-4, 0, 0), "Head": (14, 0, 0),
            "UpperArm.L": (68, 42, 0), "Forearm.L": (58, 0, 0),
            "UpperArm.R": (62, -42, 0), "Forearm.R": (66, 0, 0),
            "Thigh.L": (50, 6, 0), "Shin.L": (-70, 0, 0), "Foot.L": (-22, 0, 0),
            "Thigh.R": (18, -6, 0), "Shin.R": (-58, 0, 0), "Foot.R": (-24, 0, 0)}
    actions.append(_bake_pose_action(arm_obj, "Jump_Air", 1, 19, True, [
        (1,  (0.0, 0.0, 0.12), ja_a),
        (10, (0.0, 0.0, 0.16), ja_b),
        (19, (0.0, 0.0, 0.12), ja_a),
    ]))

    # 5. Jump_Land (0.3s, f1..10): deep absorption crouch -> spring back up
    actions.append(_bake_pose_action(arm_obj, "Jump_Land", 1, 10, False, [
        (1,  (0.0, 0.0, -0.02), {"Spine": (-16, 0, 0), "Chest": (-8, 0, 0), "Head": (14, 0, 0),
                                 "UpperArm.L": (46, 30, 0), "Forearm.L": (55, 0, 0),
                                 "UpperArm.R": (46, -30, 0), "Forearm.R": (55, 0, 0),
                                 "Thigh.L": (34, 4, 0), "Shin.L": (-36, 0, 0), "Foot.L": (6, 0, 0),
                                 "Thigh.R": (26, -4, 0), "Shin.R": (-30, 0, 0), "Foot.R": (8, 0, 0)}),
        (4,  (0.0, 0.0, -0.28), {"Spine": (-26, 0, 0), "Chest": (-14, 0, 0), "Head": (24, 0, 0),
                                 "UpperArm.L": (22, 26, 0), "Forearm.L": (78, 0, 0),
                                 "UpperArm.R": (22, -26, 0), "Forearm.R": (78, 0, 0),
                                 "Thigh.L": (62, 6, 0), "Shin.L": (-98, 0, 0), "Foot.L": (32, 0, 0),
                                 "Thigh.R": (60, -6, 0), "Shin.R": (-94, 0, 0), "Foot.R": (32, 0, 0)}),
        (10, (0.0, 0.0, -0.05), _with_hips(run_contact_L)),
    ]))

    # 6. Slide_Start (0.3s, f1..10): drop sharply into low slide (head Z < 0.90m!)
    slide_pose = {
        "Hips": (52, 0, -14),
        "Spine": (18, 0, 8), "Chest": (12, 0, 8), "Neck": (-22, 0, 0), "Head": (-30, 0, 0),
        "UpperArm.L": (-10, 44, 0), "Forearm.L": (35, 0, 0),
        "UpperArm.R": (46, -24, 0), "Forearm.R": (70, 0, 0),
        "Thigh.L": (28, 8, 0), "Shin.L": (-10, 0, 0), "Foot.L": (18, 0, 0),
        "Thigh.R": (48, -14, 0), "Shin.R": (-108, 0, 0), "Foot.R": (10, 0, 0),
    }
    actions.append(_bake_pose_action(arm_obj, "Slide_Start", 1, 10, False, [
        (1,  (0.0, 0.0, -0.05), _with_hips(run_contact_L)),
        (5,  (0.0, 0.0, -0.36), {"Hips": (26, 0, -8), "Spine": (4, 0, 4), "Chest": (2, 0, 4), "Head": (-14, 0, 0),
                                 "UpperArm.L": (10, 32, 0), "Forearm.L": (52, 0, 0),
                                 "UpperArm.R": (30, -22, 0), "Forearm.R": (72, 0, 0),
                                 "Thigh.L": (42, 6, 0), "Shin.L": (-40, 0, 0), "Foot.L": (18, 0, 0),
                                 "Thigh.R": (46, -10, 0), "Shin.R": (-92, 0, 0), "Foot.R": (20, 0, 0)}),
        (10, (0.0, 0.0, -0.60), slide_pose),
    ]))

    # 7. Slide_Loop (0.6s, f1..19 loop): low baseball slide shudder (clears 1.05m low barrier!)
    slide_alt = dict(slide_pose)
    slide_alt["UpperArm.L"] = (-4, 48, 0)
    slide_alt["UpperArm.R"] = (52, -20, 0)
    slide_alt["Chest"] = (15, 0, 6)
    actions.append(_bake_pose_action(arm_obj, "Slide_Loop", 1, 19, True, [
        (1,  (0.0, 0.0, -0.60), slide_pose),
        (10, (0.0, 0.0, -0.57), slide_alt),
        (19, (0.0, 0.0, -0.60), slide_pose),
    ]))

    # 8. Slide_End (0.3s, f1..10): snappy recovery back to run
    actions.append(_bake_pose_action(arm_obj, "Slide_End", 1, 10, False, [
        (1,  (0.0, 0.0, -0.60), slide_pose),
        (5,  (0.0, 0.0, -0.28), {"Hips": (12, 0, -4), "Spine": (-20, 0, 0), "Chest": (-12, 0, 0), "Head": (18, 0, 0),
                                 "UpperArm.L": (30, 18, 0), "Forearm.L": (72, 0, 0),
                                 "UpperArm.R": (-16, -14, 0), "Forearm.R": (72, 0, 0),
                                 "Thigh.L": (54, 4, 0), "Shin.L": (-76, 0, 0), "Foot.L": (24, 0, 0),
                                 "Thigh.R": (24, -4, 0), "Shin.R": (-62, 0, 0), "Foot.R": (24, 0, 0)}),
        (10, (0.0, 0.0, -0.05), _with_hips(run_contact_R)),
    ]))

    # 9. Double_Jump (0.6s, f1..19): tucked forward 360° somersault flip!
    tuck_pose = {
        "Spine": (-28, 0, 0), "Chest": (-22, 0, 0), "Head": (-14, 0, 0),
        "UpperArm.L": (78, 12, 0), "Forearm.L": (92, 0, 0),
        "UpperArm.R": (78, -12, 0), "Forearm.R": (92, 0, 0),
        "Thigh.L": (96, 8, 0), "Shin.L": (-118, 0, 0), "Foot.L": (12, 0, 0),
        "Thigh.R": (96, -8, 0), "Shin.R": (-118, 0, 0), "Foot.R": (12, 0, 0),
    }

    def _flip_frame(angle_deg: float, base: dict):
        d = dict(base)
        d["Hips"] = (angle_deg, 0, 0)
        return d

    actions.append(_bake_pose_action(arm_obj, "Double_Jump", 1, 19, False, [
        (1,  (0.0, 0.0, 0.12), _flip_frame(0.0,    ja_a)),
        (5,  (0.0, 0.0, 0.28), _flip_frame(-90.0,  tuck_pose)),
        (10, (0.0, 0.0, 0.34), _flip_frame(-180.0, tuck_pose)),
        (14, (0.0, 0.0, 0.28), _flip_frame(-270.0, tuck_pose)),
        (19, (0.0, 0.0, 0.12), _flip_frame(-360.0, ja_a)),
    ]))

    # 10. Hit (0.5s, f1..16): sharp stumble recoil backward + arms thrown out
    actions.append(_bake_pose_action(arm_obj, "Hit", 1, 16, False, [
        (1,  (0.0, 0.0, -0.05), _with_hips(run_contact_L)),
        (4,  (0.0, -0.14, -0.06), {"Hips": (18, 6, 12), "Spine": (24, 0, 8), "Chest": (20, 0, 10), "Head": (24, 0, -14),
                                   "UpperArm.L": (64, 52, 0), "Forearm.L": (42, 0, 0),
                                   "UpperArm.R": (50, -56, 0), "Forearm.R": (48, 0, 0),
                                   "Thigh.L": (28, 6, 0), "Shin.L": (-28, 0, 0), "Foot.L": (6, 0, 0),
                                   "Thigh.R": (-24, -6, 0), "Shin.R": (-42, 0, 0), "Foot.R": (10, 0, 0)}),
        (10, (0.0, -0.08, -0.12), {"Hips": (6, 3, 6), "Spine": (-8, 0, 4), "Chest": (-6, 0, 4), "Head": (4, 0, -6),
                                   "UpperArm.L": (28, 30, 0), "Forearm.L": (60, 0, 0),
                                   "UpperArm.R": (20, -32, 0), "Forearm.R": (64, 0, 0),
                                   "Thigh.L": (34, 4, 0), "Shin.L": (-48, 0, 0), "Foot.L": (16, 0, 0),
                                   "Thigh.R": (-10, -4, 0), "Shin.R": (-36, 0, 0), "Foot.R": (14, 0, 0)}),
        (16, (0.0, 0.0, -0.03), _with_hips(run_contact_R)),
    ]))

    # 11. Death (1.0s, f1..31): knockback -> drop to knees -> collapse onto back (Z >= 0!)
    actions.append(_bake_pose_action(arm_obj, "Death", 1, 31, False, [
        (1,  (0.0, 0.0, -0.04), {"Spine": (-10, 0, 0), "Chest": (-6, 0, 0), "Head": (6, 0, 0),
                                 "UpperArm.L": (10, 14, 0), "Forearm.L": (35, 0, 0),
                                 "UpperArm.R": (-10, -14, 0), "Forearm.R": (35, 0, 0)}),
        (7,  (0.0, -0.16, -0.02), {"Hips": (26, 0, 8), "Spine": (22, 0, 8), "Chest": (18, 0, 6), "Head": (24, 0, -10),
                                   "UpperArm.L": (78, 56, 0), "Forearm.L": (30, 0, 0),
                                   "UpperArm.R": (68, -62, 0), "Forearm.R": (36, 0, 0),
                                   "Thigh.L": (28, 10, 0), "Shin.L": (-28, 0, 0), "Foot.L": (10, 0, 0),
                                   "Thigh.R": (-18, -10, 0), "Shin.R": (-34, 0, 0), "Foot.R": (10, 0, 0)}),
        (16, (0.0, -0.28, -0.44), {"Hips": (56, 0, 12), "Spine": (18, 0, 6), "Chest": (12, 0, 4), "Head": (10, 0, -12),
                                   "UpperArm.L": (34, 62, 0), "Forearm.L": (26, 0, 0),
                                   "UpperArm.R": (18, -68, 0), "Forearm.R": (22, 0, 0),
                                   "Thigh.L": (20, 14, 0), "Shin.L": (-64, 0, 0), "Foot.L": (-22, 0, 0),
                                   "Thigh.R": (10, -16, 0), "Shin.R": (-56, 0, 0), "Foot.R": (-18, 0, 0)}),
        (26, (0.0, -0.34, -0.78), {"Hips": (88, 0, 14), "Spine": (4, 0, 4), "Chest": (2, 0, 2), "Head": (0, 0, -18),
                                   "UpperArm.L": (8, 72, 0), "Forearm.L": (18, 0, 0),
                                   "UpperArm.R": (-6, -78, 0), "Forearm.R": (16, 0, 0),
                                   "Thigh.L": (6, 16, 0), "Shin.L": (-14, 0, 0), "Foot.L": (-18, 0, 0),
                                   "Thigh.R": (4, -18, 0), "Shin.R": (-10, 0, 0), "Foot.R": (-14, 0, 0)}),
        (31, (0.0, -0.34, -0.80), {"Hips": (90, 0, 14), "Spine": (2, 0, 4), "Chest": (0, 0, 2), "Head": (0, 0, -22),
                                   "UpperArm.L": (6, 76, 0), "Forearm.L": (14, 0, 0),
                                   "UpperArm.R": (-8, -82, 0), "Forearm.R": (12, 0, 0),
                                   "Thigh.L": (4, 18, 0), "Shin.L": (-10, 0, 0), "Foot.L": (-20, 0, 0),
                                   "Thigh.R": (2, -20, 0), "Shin.R": (-8, 0, 0), "Foot.R": (-16, 0, 0)}),
    ]))

    # Leave Idle assigned as active preview action
    idle_act = actions[0]
    arm_obj.animation_data.action = idle_act
    arm_obj.animation_data.action_slot = idle_act.slots[0]
    return actions


def bind_actions_to_second_rig(src_actions: list[bpy.types.Action], dst_arm: bpy.types.Object) -> None:
    """Attach the exact same 11 Actions via NLA tracks onto RIG_Hero_A (reusing shared Actions!)."""
    if dst_arm.animation_data is None:
        dst_arm.animation_data_create()
    for act in src_actions:
        slot = act.slots[0]  # Compatible OBJECT slot since exact same bone names!
        track = dst_arm.animation_data.nla_tracks.new()
        track.name = act.name
        strip = track.strips.new(act.name, int(act.frame_start), act)
        strip.action_slot = slot
        track.mute = True
    dst_arm.animation_data.action = src_actions[0]
    dst_arm.animation_data.action_slot = src_actions[0].slots[0]


# ---------------------------------------------------------------------------
# Track Builders (Exact 20 m length, 3 lanes at x=-2, 0, +2, forward = +Y -> glTF -Z)
# ---------------------------------------------------------------------------

def _road_uv(bm: bmesh.types.BMesh, faces: list[bmesh.types.BMFace], x_min: float = -4.0, x_max: float = 4.0, y_min: float = 0.0, y_max: float = 20.0) -> None:
    uv_layer = bm.loops.layers.uv.verify()
    u0, v0, u1, v1 = UV_MAP["road_strip"]
    for f in faces:
        for loop in f.loops:
            c = loop.vert.co
            pu = max(0.002, min(0.998, (c.x - x_min) / (x_max - x_min)))
            pv = max(0.001, min(0.999, (c.y - y_min) / (y_max - y_min)))
            loop[uv_layer].uv = (u0 + pu * (u1 - u0), v0 + pv * (v1 - v0))


def _build_deck_profile(bm: bmesh.types.BMesh, samples: list[tuple[Vector, Vector, float]], width: float = 8.0, depth: float = 0.65) -> None:
    """Build a continuous road slab with raised side curbs and concrete sides/bottom.

    samples: list of (center_pt, right_vec, v_norm_0_to_1) along forward axis.
    """
    uv_layer = bm.loops.layers.uv.verify()
    ru0, rv0, ru1, rv1 = UV_MAP["road_strip"]
    cu0, cv0, cu1, cv1 = UV_MAP["concrete_deck"]
    hu0, hv0, hu1, hv1 = UV_MAP["curb_hazard"]

    # Cross-section X offsets: [-4.0, -3.0, -3.0, +3.0, +3.0, +4.0]
    # Road surface sits at Z=0 across [-3.0, +3.0]; curbs step up slightly (+0.16m) for crisp silhouette!
    xs = [-4.15, -4.0, -3.0, -2.95, 2.95, 3.0, 4.0, 4.15]
    zs = [-depth, 0.16, 0.16, 0.0, 0.0, 0.16, 0.16, -depth]
    # Bottom closes from +4.15 -> -4.15

    rings = []
    for pt, right, vn in samples:
        ring = []
        for x, z in zip(xs, zs):
            pos = pt + right * x + Vector((0.0, 0.0, z))
            ring.append(bm.verts.new(pos))
        rings.append((ring, vn))

    for i in range(len(rings) - 1):
        r0, v0 = rings[i]
        r1, v1 = rings[i + 1]
        for j in range(len(xs) - 1):
            f = bm.faces.new((r0[j], r0[j + 1], r1[j + 1], r1[j]))
            f.smooth = False
            if j in (1, 2, 3, 4, 5):
                # Top road & curb surfaces -> road_strip exact lane UV!
                us = [(xs[j] + 4.0) / 8.0, (xs[j + 1] + 4.0) / 8.0]
                u_a = ru0 + max(0.002, min(0.998, us[0])) * (ru1 - ru0)
                u_b = ru0 + max(0.002, min(0.998, us[1])) * (ru1 - ru0)
                va = rv0 + v0 * (rv1 - rv0)
                vb = rv0 + v1 * (rv1 - rv0)
                f.loops[0][uv_layer].uv = (u_a, va)
                f.loops[1][uv_layer].uv = (u_b, va)
                f.loops[2][uv_layer].uv = (u_b, vb)
                f.loops[3][uv_layer].uv = (u_a, vb)
            else:
                # Outer side concrete skirt
                f.loops[0][uv_layer].uv = (cu0, cv0)
                f.loops[1][uv_layer].uv = (cu1, cv0)
                f.loops[2][uv_layer].uv = (cu1, cv1)
                f.loops[3][uv_layer].uv = (cu0, cv1)
        # Underside face closing loop
        fb = bm.faces.new((r0[-1], r0[0], r1[0], r1[-1]))
        fb.smooth = False
        for lp, (pu, pv) in zip(fb.loops, [(cu0, cv0), (cu1, cv0), (cu1, cv1), (cu0, cv1)]):
            lp[uv_layer].uv = (pu, pv)

    # End caps
    for idx, rev in ((0, True), (-1, False)):
        ring = rings[idx][0]
        fc = bm.faces.new(list(reversed(ring)) if rev else ring)
        fc.smooth = False
        for lp in fc.loops:
            lp[uv_layer].uv = ((cu0 + cu1) * 0.5, (cv0 + cv1) * 0.5)

    # Side subtle outer guard rail trim along curbs
    for side in (-1.0, 1.0):
        for i in range(0, len(samples) - 1):
            p0, r0, vn0 = samples[i]
            p1, r1, vn1 = samples[i + 1]
            c0 = p0 + r0 * (side * 3.92) + Vector((0.0, 0.0, 0.24))
            c1 = p1 + r1 * (side * 3.92) + Vector((0.0, 0.0, 0.24))
            mid = (c0 + c1) * 0.5
            seg_v = c1 - c0
            seg_len = seg_v.length
            yaw = math.atan2(-seg_v.x, seg_v.y)
            pitch = math.atan2(seg_v.z, math.hypot(seg_v.x, seg_v.y))
            bm_add_box(bm, mid, (0.14, seg_len + 0.02, 0.14), "concrete_deck", rot=(pitch, 0.0, yaw), bevel=0.015)


def build_tracks(mat: bpy.types.Material, col: bpy.types.Collection) -> list[bpy.types.Object]:
    objs = []

    def add_curb_blocks(bm, samples_list, step=1):
        """Physical beveled curbstone blocks + twin guardrail steel rails & flanged posts along track edges."""
        for i in range(0, len(samples_list) - 1, step):
            p0, r0, _ = samples_list[i]
            j = min(len(samples_list) - 1, i + step)
            p1, r1, _ = samples_list[j]
            mid = (p0 + p1) * 0.5
            seg_v = p1 - p0
            seg_len = seg_v.length
            yaw = math.atan2(-seg_v.x, seg_v.y)
            pitch = math.atan2(seg_v.z, math.hypot(seg_v.x, seg_v.y))
            r_mid = (r0 + r1).normalized()
            for side in (-1.0, 1.0):
                # Twin steel guardrail horizontal rails on outer curb lip
                for rz in (0.34, 0.50):
                    bm_add_box(bm, mid + r_mid * (side * 3.92) + Vector((0.0, 0.0, rz)),
                               (0.08, seg_len + 0.02, 0.06), "metal_bright", rot=(pitch, 0.0, yaw), bevel=0.012, bevel_segs=2)
                # Guardrail post with anchor baseplate at segment start
                base = p0 + r0 * (side * 3.92) + Vector((0.0, 0.0, 0.16))
                bm_add_box(bm, base + Vector((0.0, 0.0, 0.02)), (0.24, 0.24, 0.04), "metal_dark", rot=(pitch, 0.0, yaw), bevel=0.008)
                bm_add_box(bm, base + Vector((0.0, 0.0, 0.20)), (0.11, 0.11, 0.36), "metal_dark", rot=(pitch, 0.0, yaw), bevel=0.015, bevel_segs=2)
                # Physical drain grate strip embedded flush along inner road edge
                if i % 2 == 0:
                    bm_add_box(bm, mid + r_mid * (side * 2.94) + Vector((0.0, 0.0, 0.006)),
                               (0.16, seg_len * 0.45, 0.012), "metal_dark", rot=(pitch, 0.0, yaw), bevel=0.003)

    def add_track_bollards(bm, y_positions):
        for side in (-1.0, 1.0):
            for y in y_positions:
                bm_add_box(bm, (side * 3.74, y, 0.19), (0.28, 0.30, 0.06), "metal_dark", bevel=0.010)
                bm_add_box(bm, (side * 3.74, y, 0.42), (0.18, 0.22, 0.42), "metal_dark", bevel=0.025, bevel_segs=2)
                bm_add_box(bm, (side * 3.74, y, 0.65), (0.21, 0.25, 0.05), "metal_bright", bevel=0.012, bevel_segs=2)
                bm_add_box(bm, (side * 3.64, y, 0.46), (0.045, 0.145, 0.13), "chr_glow", bevel=0.008, bevel_segs=2)

    # 1. Track_Straight (20 m)
    bm = bmesh.new()
    samples = [(Vector((0.0, y, 0.0)), Vector((1.0, 0.0, 0.0)), y / 20.0) for y in (0.0, 2.5, 5.0, 7.5, 10.0, 12.5, 15.0, 17.5, 20.0)]
    _build_deck_profile(bm, samples)
    add_curb_blocks(bm, samples, step=2)
    add_track_bollards(bm, (2.5, 10.0, 17.5))
    # Overhead expansion seam metal strips at Y = 0.04, 10.0, 19.96
    for sy in (0.06, 10.0, 19.94):
        bm_add_box(bm, (0.0, sy, 0.005), (5.88, 0.10, 0.010), "metal_dark")
    objs.append(finish_bmesh_object("Track_Straight", bm, mat, col))

    # 2. Track_Ramp_Up (20 m long, smooth cosine rise Z: 0 -> +3.0 m)
    bm = bmesh.new()
    n = 16
    samples = []
    for i in range(n + 1):
        t = i / n
        y = t * 20.0
        z = 3.0 * (0.5 - 0.5 * math.cos(math.pi * t))
        samples.append((Vector((0.0, y, z)), Vector((1.0, 0.0, 0.0)), t))
    _build_deck_profile(bm, samples, depth=0.65)
    add_curb_blocks(bm, samples, step=2)
    for side in (-1.0, 1.0):
        for i in range(n):
            t0, t1 = i / n, (i + 1) / n
            y0, y1 = t0 * 20.0, t1 * 20.0
            z0 = 3.0 * (0.5 - 0.5 * math.cos(math.pi * t0))
            z1 = 3.0 * (0.5 - 0.5 * math.cos(math.pi * t1))
            zh = max(0.05, (z0 + z1) * 0.5)
            bm_add_box(bm, (side * 3.75, (y0 + y1) * 0.5, zh * 0.5 - 0.3), (0.48, (y1 - y0) + 0.02, zh + 0.6), "concrete_deck", bevel=0.02)
            if i % 2 == 0 and zh > 0.35:
                # Structural exterior concrete buttress rib
                bm_add_box(bm, (side * 4.06, (y0 + y1) * 0.5, zh * 0.5 - 0.25), (0.24, 0.36, zh + 0.5), "metal_dark", bevel=0.02)
        # Entry & exit glowing ramp beacon strips
        bm_add_box(bm, (side * 3.64, 0.5, 0.38), (0.14, 0.14, 0.42), "hazard_orange", bevel=0.02)
        bm_add_uv_sphere(bm, (side * 3.64, 0.5, 0.66), (0.09, 0.09, 0.09), 14, 10, "chr_glow")
    bm_add_box(bm, (0.0, 0.35, 0.015), (5.9, 0.55, 0.03), "curb_hazard", bevel=0.008, uv_mode="bounds_xy")
    bm_add_box(bm, (0.0, 19.65, 3.015), (5.9, 0.55, 0.03), "curb_hazard", bevel=0.008, uv_mode="bounds_xy")
    objs.append(finish_bmesh_object("Track_Ramp_Up", bm, mat, col))

    # 3. Track_Ramp_Down (20 m long, smooth cosine drop Z: +3.0 -> 0.0 m)
    bm = bmesh.new()
    samples = []
    for i in range(n + 1):
        t = i / n
        y = t * 20.0
        z = 3.0 * (0.5 + 0.5 * math.cos(math.pi * t))
        samples.append((Vector((0.0, y, z)), Vector((1.0, 0.0, 0.0)), t))
    _build_deck_profile(bm, samples, depth=0.65)
    add_curb_blocks(bm, samples, step=2)
    for side in (-1.0, 1.0):
        for i in range(n):
            t0, t1 = i / n, (i + 1) / n
            y0, y1 = t0 * 20.0, t1 * 20.0
            z0 = 3.0 * (0.5 + 0.5 * math.cos(math.pi * t0))
            z1 = 3.0 * (0.5 + 0.5 * math.cos(math.pi * t1))
            zh = max(0.05, (z0 + z1) * 0.5)
            bm_add_box(bm, (side * 3.75, (y0 + y1) * 0.5, zh * 0.5 - 0.3), (0.48, (y1 - y0) + 0.02, zh + 0.6), "concrete_deck", bevel=0.02)
            if i % 2 == 0 and zh > 0.35:
                bm_add_box(bm, (side * 4.06, (y0 + y1) * 0.5, zh * 0.5 - 0.25), (0.24, 0.36, zh + 0.5), "metal_dark", bevel=0.02)
        bm_add_box(bm, (side * 3.64, 0.5, 3.38), (0.14, 0.14, 0.42), "hazard_orange", bevel=0.02)
        bm_add_uv_sphere(bm, (side * 3.64, 0.5, 3.66), (0.09, 0.09, 0.09), 14, 10, "chr_glow")
    bm_add_box(bm, (0.0, 0.35, 3.015), (5.9, 0.55, 0.03), "curb_hazard", bevel=0.008, uv_mode="bounds_xy")
    bm_add_box(bm, (0.0, 19.65, 0.015), (5.9, 0.55, 0.03), "curb_hazard", bevel=0.008, uv_mode="bounds_xy")
    objs.append(finish_bmesh_object("Track_Ramp_Down", bm, mat, col))

    # 4. Track_Jump_Pad (20 m flat straight + mechanical glowing launcher pad!)
    bm = bmesh.new()
    samples = [(Vector((0.0, y, 0.0)), Vector((1.0, 0.0, 0.0)), y / 20.0) for y in (0.0, 2.5, 5.0, 7.5, 10.0, 12.5, 15.0, 17.5, 20.0)]
    _build_deck_profile(bm, samples)
    add_curb_blocks(bm, samples, step=2)
    add_track_bollards(bm, (2.5, 17.5))
    # Heavy mechanical launcher housing
    bm_add_box(bm, (0.0, 10.0, 0.048), (1.88, 2.98, 0.096), "metal_dark", bevel=0.035, bevel_segs=3)
    bm_add_box(bm, (0.0, 10.0, 0.112), (1.50, 2.44, 0.056), "jump_pad", bevel=0.015, bevel_segs=2, uv_mode="bounds_xy")
    # Sloped entry/exit steel ramp aprons
    for sy in (-1.0, 1.0):
        bm_add_box(bm, (0.0, 10.0 + sy * 1.56, 0.045), (1.76, 0.34, 0.08), "curb_hazard", rot=(sy * math.radians(-12), 0.0, 0.0), bevel=0.012, uv_mode="bounds_xy")
    # Corner hydraulic pistons + hex bolts + glowing side beacons
    for side in (-1.0, 1.0):
        bm_add_box(bm, (side * 0.94, 10.0, 0.135), (0.14, 2.75, 0.21), "hazard_orange", bevel=0.025, bevel_segs=2)
        for dy in (-1.12, -0.38, 0.38, 1.12):
            bm_add_cylinder(bm, (side * 0.84, 10.0 + dy, 0.10), 0.068, 0.068, 0.10, 14, "metal_bright")
        for dy in (-1.10, 1.10):
            bm_add_box(bm, (side * 0.94, 10.0 + dy, 0.26), (0.14, 0.20, 0.09), "metal_dark", bevel=0.015)
            bm_add_uv_sphere(bm, (side * 0.94, 10.0 + dy, 0.34), (0.065, 0.065, 0.065), 14, 10, "chr_glow")
    objs.append(finish_bmesh_object("Track_Jump_Pad", bm, mat, col))

    # 5 & 6. Track_Turn_Left / Track_Turn_Right (90° arc, radius = 14 m, exit at (±14, 14, 0))
    for name, sign in (("Track_Turn_Left", -1.0), ("Track_Turn_Right", 1.0)):
        bm = bmesh.new()
        R = 14.0
        n_arc = 20
        samples = []
        for i in range(n_arc + 1):
            t = i / n_arc
            ang = t * (math.pi * 0.5)
            cx = sign * (R - R * math.cos(ang))
            cy = R * math.sin(ang)
            right = Vector((math.cos(ang), -sign * math.sin(ang), 0.0))
            samples.append((Vector((cx, cy, 0.0)), right, t))
        _build_deck_profile(bm, samples)
        add_curb_blocks(bm, samples, step=2)
        objs.append(finish_bmesh_object(name, bm, mat, col))

    return objs


# ---------------------------------------------------------------------------
# Obstacles (High-detail industrial/transit assets, origin at ground center)
# ---------------------------------------------------------------------------

def build_obstacles(mat: bpy.types.Material, col: bpy.types.Collection) -> list[bpy.types.Object]:
    objs = []

    # 1. OBS_Barrier_Low (slide under! Clear tunnel Z=0..1.05m, panel Z=1.06..1.86m)
    bm = bmesh.new()
    for side in (-1.0, 1.0):
        # Weighted steel footplate with corner hex anchor bolts
        bm_add_box(bm, (side * 0.88, 0.0, 0.055), (0.28, 0.78, 0.11), "metal_dark", bevel=0.024, bevel_segs=2)
        for bx in (-0.09, 0.09):
            for by in (-0.28, 0.28):
                bm_add_cylinder(bm, (side * 0.88 + bx, by, 0.12), 0.026, 0.026, 0.03, 6, "metal_bright", smooth=False)
        # Braced A-frame steel legs + horizontal cross-strut + gussets
        bm_add_box(bm, (side * 0.88, -0.18, 0.96), (0.115, 0.115, 1.80), "metal_dark", rot=(math.radians(-6), 0.0, 0.0), bevel=0.018, bevel_segs=2)
        bm_add_box(bm, (side * 0.88,  0.18, 0.96), (0.115, 0.115, 1.80), "metal_dark", rot=(math.radians(6),  0.0, 0.0), bevel=0.018, bevel_segs=2)
        bm_add_box(bm, (side * 0.88, 0.0, 0.52), (0.09, 0.44, 0.09), "hazard_orange", bevel=0.012, bevel_segs=2)
        bm_add_box(bm, (side * 0.88, 0.0, 1.08), (0.16, 0.34, 0.14), "metal_bright", bevel=0.015, bevel_segs=2)
        # Caged warning beacon lights on top
        bm_add_cylinder(bm, (side * 0.88, 0.0, 1.94), 0.090, 0.070, 0.14, 18, "hazard_orange")
        bm_add_uv_sphere(bm, (side * 0.88, 0.0, 2.04), (0.068, 0.068, 0.068), 18, 12, "chr_glow")
        bm_add_torus(bm, (side * 0.88, 0.0, 2.02), 0.078, 0.008, 18, 8, "metal_dark")
    # Riveted striped barrier panel (bottom = 1.06m)
    bm_add_box(bm, (0.0, 0.0, 1.46), (1.76, 0.22, 0.78), "barrier_striped", bevel=0.025, bevel_segs=3, uv_mode="bounds_xz")
    bm_add_box(bm, (0.0, 0.0, 1.06), (1.88, 0.28, 0.08), "curb_hazard", bevel=0.015, bevel_segs=2, uv_mode="bounds_xz")
    bm_add_box(bm, (0.0, 0.0, 1.86), (1.88, 0.28, 0.08), "metal_dark", bevel=0.015, bevel_segs=2)
    for rx in (-0.74, -0.37, 0.0, 0.37, 0.74):
        for sy in (-0.125, 0.125):
            bm_add_cylinder(bm, (rx, sy, 1.86), 0.020, 0.020, 0.025, 8, "metal_bright", rot=(math.pi * 0.5, 0.0, 0.0))
            bm_add_cylinder(bm, (rx, sy, 1.06), 0.020, 0.020, 0.025, 8, "metal_bright", rot=(math.pi * 0.5, 0.0, 0.0))
    objs.append(finish_bmesh_object("OBS_Barrier_Low", bm, mat, col))

    # 2. OBS_Barrier_High (run under! Clear space Z=0..1.85m, hanging board blocks jumps)
    bm = bmesh.new()
    for side in (-1.0, 1.0):
        # Concrete anchor plinth + bolted steel flange
        bm_add_box(bm, (side * 0.92, 0.0, 0.12), (0.32, 0.64, 0.24), "concrete_deck", bevel=0.032, bevel_segs=2)
        bm_add_box(bm, (side * 0.92, 0.0, 0.26), (0.24, 0.32, 0.05), "metal_dark", bevel=0.010)
        # H-beam steel gantry columns
        bm_add_box(bm, (side * 0.92, 0.0, 1.72), (0.14, 0.18, 3.12), "metal_dark", bevel=0.018, bevel_segs=2)
        bm_add_box(bm, (side * 0.92, -0.095, 1.72), (0.18, 0.03, 3.04), "metal_bright", bevel=0.006)
        bm_add_box(bm, (side * 0.92,  0.095, 1.72), (0.18, 0.03, 3.04), "metal_bright", bevel=0.006)
        bm_add_box(bm, (side * 0.92, 0.0, 1.15), (0.20, 0.22, 0.48), "curb_hazard", bevel=0.015, bevel_segs=2, uv_mode="bounds_xz")
        # Diagonal corner gusset at top
        bm_add_strut(bm, (side * 0.92, 0.0, 2.75), (side * 0.56, 0.0, 3.22), 0.042, 10, "metal_dark")
        # Hanging sign suspension rods
        bm_add_strut(bm, (side * 0.62, 0.0, 3.24), (side * 0.62, 0.0, 3.08), 0.025, 10, "metal_bright")
    # Overhead truss gantry beam
    bm_add_box(bm, (0.0, 0.0, 3.28), (2.14, 0.30, 0.22), "metal_dark", bevel=0.025, bevel_segs=2)
    bm_add_box(bm, (0.0, 0.0, 3.44), (2.06, 0.18, 0.06), "metal_bright", bevel=0.012)
    for bx in (-0.65, 0.65):
        bm_add_uv_sphere(bm, (bx, 0.0, 3.54), (0.085, 0.085, 0.085), 16, 10, "hazard_red")
    # Hanging framed caution board (Z=1.87..3.12)
    bm_add_box(bm, (0.0, 0.0, 2.50), (1.76, 0.18, 1.24), "curb_hazard", bevel=0.024, bevel_segs=2, uv_mode="bounds_xz")
    bm_add_box(bm, (0.0, 0.0, 1.87), (1.84, 0.24, 0.09), "hazard_red", bevel=0.015, bevel_segs=2)
    bm_add_box(bm, (0.0, 0.0, 3.12), (1.84, 0.24, 0.08), "metal_dark", bevel=0.015, bevel_segs=2)
    objs.append(finish_bmesh_object("OBS_Barrier_High", bm, mat, col))

    # 3. OBS_Wall_Full (concrete Jersey bunker wall with buttresses & steel I-beam X-bracing)
    bm = bmesh.new()
    bm_add_box(bm, (0.0, 0.0, 0.14), (1.96, 1.32, 0.28), "curb_hazard", bevel=0.035, bevel_segs=2, uv_mode="bounds_xz")
    bm_add_box(bm, (0.0, 0.0, 1.48), (1.86, 1.12, 2.48), "concrete_deck", bevel=0.05, bevel_segs=3, uv_mode="box")
    # Side chamfered buttress ribs
    for sx in (-0.86, 0.86):
        bm_add_box(bm, (sx, 0.0, 1.48), (0.16, 1.24, 2.42), "metal_dark", bevel=0.025, bevel_segs=2)
    # Recessed front/back warning shutter + steel X-bracing + center diamond plate
    for fy in (-0.57, 0.57):
        bm_add_box(bm, (0.0, fy, 1.50), (1.64, 0.07, 2.12), "barrier_striped", bevel=0.018, bevel_segs=2, uv_mode="bounds_xz")
        bm_add_box(bm, (0.0, fy * 1.05, 1.50), (1.76, 0.07, 0.17), "metal_dark", rot=(0.0, math.radians(48), 0.0), bevel=0.014, bevel_segs=2)
        bm_add_box(bm, (0.0, fy * 1.05, 1.50), (1.76, 0.07, 0.17), "metal_dark", rot=(0.0, math.radians(-48), 0.0), bevel=0.014, bevel_segs=2)
        bm_add_box(bm, (0.0, fy * 1.10, 1.50), (0.34, 0.06, 0.34), "metal_bright", rot=(0.0, math.radians(45), 0.0), bevel=0.015, bevel_segs=2)
        bm_add_cylinder(bm, (0.0, fy * 1.15, 1.50), 0.05, 0.05, 0.04, 12, "hazard_red", rot=(math.pi * 0.5, 0.0, 0.0))
    bm_add_box(bm, (0.0, 0.0, 2.78), (1.98, 1.28, 0.20), "metal_dark", bevel=0.035, bevel_segs=2)
    for side in (-0.70, 0.70):
        bm_add_cylinder(bm, (side, 0.0, 2.90), 0.11, 0.09, 0.08, 16, "metal_bright")
        bm_add_uv_sphere(bm, (side, 0.0, 2.99), (0.095, 0.095, 0.095), 18, 12, "hazard_red")
        bm_add_torus(bm, (side, 0.0, 2.97), 0.105, 0.010, 18, 8, "metal_dark")
    objs.append(finish_bmesh_object("OBS_Wall_Full", bm, mat, col))

    # 4 & 5. OBS_Train_Short (10 m) and OBS_Train_Long (20 m) — Flagship High-Detail Express Cars!
    for name, length in (("OBS_Train_Short", 10.0), ("OBS_Train_Long", 20.0)):
        bm = bmesh.new()
        half = length * 0.5
        # Heavy chassis + underbody equipment boxes / air tanks
        bm_add_box(bm, (0.0, 0.0, 0.44), (1.74, length - 0.36, 0.34), "metal_dark", bevel=0.045, bevel_segs=2)
        bm_add_box(bm, (0.0, 0.0, 0.28), (1.36, 2.2 if length <= 11 else 4.2, 0.26), "concrete_deck", bevel=0.03)
        bm_add_cylinder(bm, (0.58, 0.0, 0.26), 0.14, 0.14, 1.8 if length <= 11 else 3.2, 16, "metal_bright", rot=(math.pi * 0.5, 0.0, 0.0))

        # Detailed wheel bogies (flanged wheels + axle + coil spring suspension)
        bogie_ys = (-half + 1.8, half - 1.8) if length <= 11.0 else (-half + 2.2, -2.9, 2.9, half - 2.2)
        for by in bogie_ys:
            bm_add_box(bm, (0.0, by, 0.34), (1.64, 1.72, 0.16), "metal_dark", bevel=0.02)
            for dy in (-0.58, 0.58):
                bm_add_cylinder(bm, (0.0, by + dy, 0.26), 0.065, 0.065, 1.56, 12, "metal_bright", rot=(0.0, math.pi * 0.5, 0.0))
                for side in (-1.0, 1.0):
                    # Flanged steel wheel resting on Z = 0.0!
                    bm_add_cylinder(bm, (side * 0.72, by + dy, 0.26), 0.26, 0.26, 0.14, 24, "metal_dark", rot=(0.0, math.pi * 0.5, 0.0))
                    bm_add_cylinder(bm, (side * 0.65, by + dy, 0.26), 0.285, 0.285, 0.035, 24, "metal_bright", rot=(0.0, math.pi * 0.5, 0.0))
                    bm_add_cylinder(bm, (side * 0.79, by + dy, 0.26), 0.11, 0.11, 0.05, 14, "metal_bright", rot=(0.0, math.pi * 0.5, 0.0))
            for side in (-1.0, 1.0):
                # Suspension coil spring housing
                bm_add_cylinder(bm, (side * 0.78, by, 0.34), 0.11, 0.11, 0.24, 14, "hazard_orange")

        # Main beveled car body
        bm_add_box(bm, (0.0, 0.0, 1.66), (1.92, length - 0.16, 2.18), "metal_train_body", bevel=0.18, bevel_segs=3, uv_mode="box")
        # Side trim skirts + lower livery bumper rail
        for side in (-1.0, 1.0):
            bm_add_box(bm, (side * 0.96, 0.0, 0.66), (0.06, length - 0.36, 0.16), "metal_dark", bevel=0.015)
            bm_add_box(bm, (side * 0.965, 0.0, 1.24), (0.04, length - 0.30, 0.10), "hazard_orange", bevel=0.008)

        # Both ends: aerodynamic front/rear cab noses + recessed windshields + wipers + mirrors + couplers!
        for sy in (-1.0, 1.0):
            ey = sy * (half - 0.08)
            bm_add_box(bm, (0.0, ey, 1.64), (1.68, 0.14, 1.92), "metal_train_front", bevel=0.045, bevel_segs=3, uv_mode="bounds_xz")
            # Heavy cowcatcher bumper + dual hydraulic buffers + center coupler
            bm_add_box(bm, (0.0, sy * (half - 0.02), 0.54), (1.86, 0.28, 0.28), "curb_hazard", bevel=0.045, bevel_segs=2, uv_mode="bounds_xz")
            bm_add_box(bm, (0.0, sy * (half + 0.16), 0.52), (0.28, 0.22, 0.22), "metal_dark", bevel=0.03)
            for sx_b in (-0.64, 0.64):
                bm_add_cylinder(bm, (sx_b, sy * (half + 0.12), 0.52), 0.085, 0.085, 0.18, 16, "metal_bright", rot=(math.pi * 0.5, 0.0, 0.0))
                # Chrome headlight bezel rings aligned cleanly with painted headlights
                bm_add_torus(bm, (sx_b * 0.84, sy * (half + 0.002), 1.07), 0.145, 0.022, 22, 10, "metal_bright", rot=(math.pi * 0.5, 0.0, 0.0))
            # Windshield wipers + side-view mirrors
            for wx in (-0.32, 0.32):
                bm_add_strut(bm, (wx, sy * (half + 0.02), 1.68), (wx + 0.14, sy * (half + 0.02), 2.12), 0.016, 8, "metal_dark")
            for sx_m in (-1.0, 1.0):
                bm_add_strut(bm, (sx_m * 0.94, sy * (half - 0.42), 2.02), (sx_m * 1.08, sy * (half - 0.38), 2.02), 0.018, 8, "metal_dark")
                bm_add_box(bm, (sx_m * 1.09, sy * (half - 0.38), 1.98), (0.06, 0.12, 0.28), "metal_dark", bevel=0.015)

        # Side recessed passenger windows + framed mullions + sliding doors w/ grab handles
        n_win = 3 if length <= 11.0 else 7
        for wi in range(n_win):
            wy = -half + 1.55 + wi * ((length - 3.1) / max(1, n_win - 1))
            for side in (-1.0, 1.0):
                bm_add_box(bm, (side * 0.96, wy, 1.96), (0.055, 1.32, 0.74), "metal_dark", bevel=0.022, bevel_segs=2)
                bm_add_box(bm, (side * 0.975, wy, 1.96), (0.035, 1.20, 0.64), "train_window", bevel=0.012, uv_mode="bounds_yz")
                bm_add_box(bm, (side * 0.988, wy, 1.96), (0.02, 0.06, 0.66), "metal_dark")
        door_ys = (0.0,) if length <= 11.0 else (-4.2, 4.2)
        for dy in door_ys:
            for side in (-1.0, 1.0):
                bm_add_box(bm, (side * 0.955, dy, 1.50), (0.04, 1.12, 1.82), "metal_bright", bevel=0.015)
                bm_add_box(bm, (side * 0.970, dy, 1.50), (0.02, 0.05, 1.78), "metal_dark")
                for dx_h in (-0.60, 0.60):
                    bm_add_strut(bm, (side * 1.01, dy + dx_h, 1.15), (side * 1.01, dy + dx_h, 1.85), 0.016, 8, "metal_bright")

        # Ribbed roof + dual/quad fan HVAC units + roof conduit pipes + folded diamond pantograph!
        bm_add_box(bm, (0.0, 0.0, 2.76), (1.66, length - 0.44, 0.16), "train_roof", bevel=0.055, bevel_segs=3)
        for rx_p in (-0.66, 0.66):
            bm_add_strut(bm, (rx_p, -half + 0.5, 2.86), (rx_p, half - 0.5, 2.86), 0.032, 10, "metal_bright")
        n_ac = 2 if length <= 11.0 else 4
        for ai in range(n_ac):
            ay = -half + 2.4 + ai * ((length - 4.8) / max(1, n_ac - 1))
            bm_add_box(bm, (0.0, ay, 2.91), (1.06, 1.38, 0.20), "concrete_deck", bevel=0.038, bevel_segs=2)
            for fy_fan in (-0.34, 0.34):
                bm_add_cylinder(bm, (0.0, ay + fy_fan, 3.02), 0.26, 0.26, 0.04, 18, "metal_dark")
                bm_add_torus(bm, (0.0, ay + fy_fan, 3.03), 0.26, 0.022, 18, 8, "metal_bright")
        # Folded diamond pantograph on roof center
        py = 0.0 if length <= 11.0 else 0.0
        bm_add_box(bm, (0.0, py, 2.86), (0.86, 1.04, 0.08), "metal_dark", bevel=0.015)
        for sx_p in (-0.36, 0.36):
            bm_add_strut(bm, (sx_p, py - 0.34, 2.90), (sx_p, py + 0.14, 3.16), 0.026, 10, "hazard_orange")
            bm_add_strut(bm, (sx_p, py + 0.34, 2.90), (sx_p, py - 0.14, 3.16), 0.026, 10, "hazard_orange")
        bm_add_box(bm, (0.0, py, 3.18), (1.06, 0.14, 0.05), "metal_bright", bevel=0.012)
        objs.append(finish_bmesh_object(name, bm, mat, col))

    # 6. OBS_Spikes (armored bolted plate + hydraulic collars + fluted sharp spikes, jumpable!)
    bm = bmesh.new()
    bm_add_box(bm, (0.0, 0.0, 0.055), (1.88, 1.30, 0.11), "metal_dark", bevel=0.026, bevel_segs=2)
    bm_add_box(bm, (0.0, -0.59, 0.06), (1.88, 0.14, 0.12), "curb_hazard", bevel=0.015, bevel_segs=2, uv_mode="bounds_xz")
    bm_add_box(bm, (0.0,  0.59, 0.06), (1.88, 0.14, 0.12), "curb_hazard", bevel=0.015, bevel_segs=2, uv_mode="bounds_xz")
    for bx in (-0.82, -0.41, 0.0, 0.41, 0.82):
        for by in (-0.50, 0.50):
            bm_add_cylinder(bm, (bx, by, 0.12), 0.024, 0.024, 0.028, 6, "metal_bright", smooth=False)
    for ry in (-0.26, 0.26):
        for sx in (-0.70, -0.35, 0.0, 0.35, 0.70):
            bm_add_cylinder(bm, (sx, ry, 0.135), 0.142, 0.132, 0.065, 18, "metal_dark")
            bm_add_cylinder(bm, (sx, ry, 0.185), 0.122, 0.104, 0.065, 16, "hazard_red")
            bm_add_torus(bm, (sx, ry, 0.175), 0.118, 0.012, 16, 8, "metal_bright")
            bm_add_cylinder(bm, (sx, ry, 0.475), 0.102, 0.008, 0.54, 12, "metal_bright", smooth=False)
    objs.append(finish_bmesh_object("OBS_Spikes", bm, mat, col))

    # 7. OBS_Saw (motorized flanged rail track + 24-tooth curved razor buzzsaw!)
    bm = bmesh.new()
    bm_add_box(bm, (0.0, 0.0, 0.10), (1.92, 0.52, 0.20), "metal_dark", bevel=0.032, bevel_segs=2)
    bm_add_box(bm, (0.0, 0.0, 0.205), (1.72, 0.14, 0.035), "curb_hazard", bevel=0.006, uv_mode="bounds_xy")
    for side in (-0.90, 0.90):
        bm_add_box(bm, (side, 0.0, 0.24), (0.14, 0.44, 0.16), "hazard_orange", bevel=0.02, bevel_segs=2)
    blade_z = 0.58
    bm_add_cylinder(bm, (0.0, 0.0, blade_z), 0.46, 0.46, 0.060, 36, "metal_bright", rot=(math.pi * 0.5, 0.0, 0.0), smooth=False)
    bm_add_torus(bm, (0.0, 0.0, blade_z), 0.30, 0.016, 32, 10, "metal_dark", rot=(math.pi * 0.5, 0.0, 0.0))
    bm_add_cylinder(bm, (0.0, 0.0, blade_z), 0.155, 0.155, 0.14, 22, "hazard_red", rot=(math.pi * 0.5, 0.0, 0.0))
    bm_add_cylinder(bm, (0.0, 0.0, blade_z), 0.068, 0.068, 0.19, 12, "metal_dark", rot=(math.pi * 0.5, 0.0, 0.0))
    for i in range(6):
        ang = 2.0 * math.pi * i / 6.0
        bm_add_cylinder(bm, (0.11 * math.cos(ang), 0.0, blade_z + 0.11 * math.sin(ang)), 0.018, 0.018, 0.16, 6, "metal_bright", rot=(math.pi * 0.5, 0.0, 0.0), smooth=False)
    for sy in (-0.10, 0.10):
        bm_add_box(bm, (0.0, sy, 0.35), (0.34, 0.055, 0.46), "metal_dark", bevel=0.016, bevel_segs=2)
    for i in range(24):
        ang = 2.0 * math.pi * i / 24.0
        tx = 0.50 * math.cos(ang)
        tz = blade_z + 0.50 * math.sin(ang)
        bm_add_box(bm, (tx, 0.0, tz), (0.135, 0.052, 0.072), "metal_bright", rot=(0.0, -(ang + 0.32), 0.0), bevel=0.008, bevel_segs=1)
    objs.append(finish_bmesh_object("OBS_Saw", bm, mat, col))

    return objs


# ---------------------------------------------------------------------------
# Pickups (High-detail hero icons ~0.5-0.8m)
# ---------------------------------------------------------------------------

def build_pickups(mat: bpy.types.Material, col: bpy.types.Collection) -> list[bpy.types.Object]:
    objs = []

    # 1. PU_Coin (milled reeded coin edge + stepped bevel rims + embossed 3D star!)
    bm = bmesh.new()
    bm_add_cylinder(bm, (0.0, 0.0, 0.0), 0.27, 0.27, 0.078, 36, "coin_gold", rot=(math.pi * 0.5, 0.0, 0.0), uv_mode="bounds_xz", smooth=True)
    bm_add_torus(bm, (0.0, 0.0, 0.0), 0.258, 0.040, 36, 14, "coin_gold", rot=(math.pi * 0.5, 0.0, 0.0))
    bm_add_torus(bm, (0.0, 0.0, 0.0), 0.212, 0.014, 32, 10, "coin_gold", rot=(math.pi * 0.5, 0.0, 0.0))
    # Subtle milled coin teeth around circumference
    for i in range(28):
        ang = 2.0 * math.pi * i / 28.0
        bm_add_box(bm, (0.292 * math.cos(ang), 0.0, 0.292 * math.sin(ang)), (0.018, 0.058, 0.022), "coin_gold", rot=(0.0, -ang, 0.0), bevel=0.004)
    # 3D embossed 8-point star emblem on both faces
    bm_add_box(bm, (0.0, 0.0, 0.0), (0.175, 0.120, 0.175), "fx_sparkle", rot=(0.0, math.radians(45), 0.0), bevel=0.020, bevel_segs=2)
    bm_add_box(bm, (0.0, 0.0, 0.0), (0.165, 0.112, 0.165), "fx_sparkle", bevel=0.018, bevel_segs=2)
    objs.append(finish_bmesh_object("PU_Coin", bm, mat, col, smooth=True))

    # 2. PU_Magnet (high-seg swept horseshoe + insulating collars + riveted chrome pole shoes + field ring)
    bm = bmesh.new()
    arc_r = 0.22
    tube_r = 0.080
    min_segs = 22
    path_pts = []
    for z in (0.25, 0.15, 0.05):
        path_pts.append((Vector((-arc_r, 0.0, z)), Vector((0.0, 0.0, -1.0)), "magnet_red"))
    n_arc = 22
    for i in range(1, n_arc):
        th = math.pi + math.pi * (i / n_arc)
        p = Vector((arc_r * math.cos(th), 0.0, 0.05 + arc_r * math.sin(th)))
        tan = Vector((-math.sin(th), 0.0, math.cos(th))).normalized()
        path_pts.append((p, tan, "magnet_red" if i <= n_arc // 2 else "magnet_blue"))
    for z in (0.05, 0.15, 0.25):
        path_pts.append((Vector((arc_r, 0.0, z)), Vector((0.0, 0.0, 1.0)), "magnet_blue"))

    tmp = bmesh.new()
    rings = []
    for p, tan, tile in path_pts:
        y_ax = Vector((0.0, 1.0, 0.0))
        x_ax = tan.cross(y_ax).normalized()
        ring = []
        for s in range(min_segs):
            ang = 2.0 * math.pi * s / min_segs
            pt = p + (x_ax * math.cos(ang) + y_ax * math.sin(ang)) * tube_r
            ring.append(tmp.verts.new(pt))
        rings.append((ring, tile))
    uv_layer = tmp.loops.layers.uv.verify()
    for ri in range(len(rings) - 1):
        r0, tile0 = rings[ri]
        r1, _ = rings[ri + 1]
        u0, v0, u1, v1 = UV_MAP[tile0]
        for s in range(min_segs):
            sn = (s + 1) % min_segs
            f = tmp.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            f.smooth = True
            for lp, (pu, pv) in zip(f.loops, [(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)]):
                lp[uv_layer].uv = (u0 + pu * (u1 - u0), v0 + pv * (v1 - v0))
    tmp.normal_update()
    _copy_tmp_bm(bm, tmp)
    # Raised insulating collar bands + chamfered chrome pole shoes
    for sx in (-arc_r, arc_r):
        bm_add_torus(bm, (sx, 0.0, 0.215), 0.084, 0.014, 22, 10, "metal_dark")
        bm_add_box(bm, (sx, 0.0, 0.305), (0.172, 0.172, 0.122), "metal_bright", bevel=0.022, bevel_segs=3)
        bm_add_box(bm, (sx, 0.0, 0.372), (0.130, 0.130, 0.018), "chr_glow", bevel=0.006, bevel_segs=2)
    objs.append(finish_bmesh_object("PU_Magnet", bm, mat, col, smooth=True))

    # 3. PU_Jetpack (twin domed tanks + manifold bridge + sight-glass glow + swept wings + nozzles)
    bm = bmesh.new()
    bm_add_box(bm, (0.0, 0.0, 0.02), (0.36, 0.17, 0.40), "metal_dark", bevel=0.035, bevel_segs=3)
    bm_add_box(bm, (0.0, 0.098, 0.04), (0.20, 0.055, 0.20), "chr_glow", bevel=0.012, bevel_segs=2)
    bm_add_torus(bm, (0.0, 0.100, 0.04), 0.102, 0.012, 24, 10, "metal_bright", rot=(math.pi * 0.5, 0.0, 0.0))
    bm_add_strut(bm, (-0.165, -0.02, 0.22), (0.165, -0.02, 0.22), 0.032, 14, "metal_bright")
    for side in (-1.0, 1.0):
        bm_add_cylinder(bm, (side * 0.165, -0.02, 0.04), 0.120, 0.120, 0.46, 28, "jetpack_fuel")
        bm_add_torus(bm, (side * 0.165, -0.02, 0.12), 0.124, 0.012, 28, 10, "metal_bright")
        bm_add_torus(bm, (side * 0.165, -0.02, -0.08), 0.124, 0.012, 28, 10, "metal_bright")
        bm_add_uv_sphere(bm, (side * 0.165, -0.02, 0.27), (0.120, 0.120, 0.115), 26, 14, "metal_bright")
        bm_add_cylinder(bm, (side * 0.165, -0.02, 0.39), 0.032, 0.026, 0.05, 12, "hazard_red")
        bm_add_cylinder(bm, (side * 0.165, -0.02, -0.22), 0.110, 0.074, 0.13, 24, "metal_dark")
        bm_add_cylinder(bm, (side * 0.165, -0.02, -0.33), 0.072, 0.020, 0.18, 20, "hazard_orange")
        bm_add_box(bm, (side * 0.305, -0.04, 0.0), (0.14, 0.042, 0.24), "hazard_orange",
                   rot=(0.0, side * math.radians(-18), 0.0), bevel=0.012, bevel_segs=2)
        bm_add_uv_sphere(bm, (side * 0.375, -0.04, -0.03), (0.026, 0.026, 0.026), 12, 8, "chr_glow")
    objs.append(finish_bmesh_object("PU_Jetpack", bm, mat, col, smooth=True))

    # 4. PU_ScoreMultiplier (dual beveled gimbal rings + 12-ray faceted crystalline star core!)
    bm = bmesh.new()
    bm_add_torus(bm, (0.0, 0.0, 0.0), 0.32, 0.048, 36, 16, "coin_gold", rot=(math.pi * 0.5, 0.0, 0.0))
    bm_add_torus(bm, (0.0, 0.0, 0.0), 0.245, 0.028, 32, 12, "multiplier_purple", rot=(math.pi * 0.5, math.radians(45), 0.0))
    bm_add_torus(bm, (0.0, 0.0, 0.0), 0.245, 0.022, 32, 10, "chr_glow", rot=(math.pi * 0.5, math.radians(-45), 0.0))
    for ang_d in (0, 90, 180, 270):
        a = math.radians(ang_d)
        bm_add_uv_sphere(bm, (0.32 * math.cos(a), 0.0, 0.32 * math.sin(a)), (0.056, 0.056, 0.056), 14, 10, "metal_bright")
    bm_add_box(bm, (0.0, 0.0, 0.0), (0.28, 0.12, 0.28), "multiplier_purple", rot=(0.0, math.radians(45), 0.0), bevel=0.026, bevel_segs=3)
    bm_add_box(bm, (0.0, 0.0, 0.0), (0.28, 0.12, 0.28), "multiplier_purple", bevel=0.026, bevel_segs=3)
    bm_add_uv_sphere(bm, (0.0, 0.0, 0.0), (0.11, 0.11, 0.11), 22, 14, "fx_sparkle")
    objs.append(finish_bmesh_object("PU_ScoreMultiplier", bm, mat, col, smooth=True))

    return objs


# ---------------------------------------------------------------------------
# Environment Props (8 richly detailed urban props, origin at ground center Z=0)
# ---------------------------------------------------------------------------

def build_environment(mat: bpy.types.Material, col: bpy.types.Collection) -> list[bpy.types.Object]:
    objs = []

    # 1. ENV_Prop_Streetlight (stepped octagonal plinth, tapered pole, curved gooseneck, LED heatsink!)
    bm = bmesh.new()
    bm_add_cylinder(bm, (0.0, 0.0, 0.16), 0.28, 0.24, 0.32, 8, "concrete_deck", smooth=False)
    bm_add_cylinder(bm, (0.0, 0.0, 0.38), 0.20, 0.15, 0.16, 12, "metal_dark")
    bm_add_cylinder(bm, (0.0, 0.0, 2.55), 0.105, 0.068, 4.30, 18, "metal_dark")
    bm_add_torus(bm, (0.0, 0.0, 0.50), 0.12, 0.022, 18, 8, "metal_bright")
    bm_add_torus(bm, (0.0, 0.0, 1.45), 0.098, 0.018, 18, 8, "metal_bright")
    # Smooth curved gooseneck arm
    arm_pts = [
        Vector((0.0, 0.0, 4.65)),
        Vector((0.06, 0.0, 4.98)),
        Vector((0.30, 0.0, 5.20)),
        Vector((0.76, 0.0, 5.28)),
        Vector((1.34, 0.0, 5.28)),
    ]
    bm_add_swept_tube(bm, arm_pts, [0.066, 0.060, 0.056, 0.052, 0.048], 14, "metal_dark")
    # Ribbed LED luminaire housing + glowing dual optic lenses
    bm_add_box(bm, (1.46, 0.0, 5.28), (0.76, 0.38, 0.14), "metal_dark", bevel=0.035, bevel_segs=3)
    for rx in (1.22, 1.38, 1.54, 1.70):
        bm_add_box(bm, (rx, 0.0, 5.36), (0.06, 0.34, 0.05), "metal_bright", bevel=0.008)
    for dy in (-0.09, 0.09):
        bm_add_box(bm, (1.48, dy, 5.19), (0.58, 0.12, 0.045), "lamp_glow", bevel=0.012, bevel_segs=2)
    objs.append(finish_bmesh_object("ENV_Prop_Streetlight", bm, mat, col))

    # 2. ENV_Prop_Tree (flared root trunk + diverging limbs + rich multi-cluster canopy!)
    bm = bmesh.new()
    # Flared trunk & roots
    bm_add_swept_tube(bm, [
        Vector((0.0, 0.0, 0.0)),
        Vector((0.02, 0.0, 0.85)),
        Vector((-0.03, 0.02, 1.85)),
        Vector((0.0, 0.0, 2.75)),
    ], [0.40, 0.25, 0.20, 0.13], 14, "bark_wood")
    for ra in (0.0, 1.25, 2.5, 3.8, 5.05):
        bm_add_swept_tube(bm, [
            Vector((0.26 * math.cos(ra), 0.26 * math.sin(ra), 0.42)),
            Vector((0.52 * math.cos(ra), 0.52 * math.sin(ra), 0.08)),
        ], [0.12, 0.05], 8, "bark_wood")
    # 4 diverging structural boughs
    boughs = [
        (Vector((0.0, 0.0, 2.15)), Vector((0.88, 0.42, 3.15))),
        (Vector((0.0, 0.0, 2.25)), Vector((-0.82, -0.38, 3.28))),
        (Vector((0.0, 0.0, 2.38)), Vector((0.25, -0.78, 3.40))),
        (Vector((0.0, 0.0, 2.45)), Vector((-0.32, 0.72, 3.55))),
    ]
    for bp0, bp1 in boughs:
        bm_add_strut(bm, bp0, bp1, 0.095, 10, "bark_wood")
    # 13 layered organic canopy clusters
    canopy = [
        ((0.0, 0.0, 3.15), (1.15, 1.05, 0.78), "foliage_green"),
        ((0.92, 0.44, 3.30), (0.86, 0.80, 0.66), "foliage_alt"),
        ((-0.86, -0.40, 3.42), (0.84, 0.78, 0.64), "foliage_green"),
        ((0.30, -0.82, 3.50), (0.82, 0.76, 0.62), "foliage_alt"),
        ((-0.34, 0.76, 3.60), (0.80, 0.78, 0.64), "foliage_green"),
        ((0.58, 0.12, 3.92), (0.78, 0.74, 0.62), "foliage_green"),
        ((-0.55, 0.18, 4.02), (0.76, 0.72, 0.60), "foliage_alt"),
        ((0.06, -0.42, 4.18), (0.72, 0.68, 0.58), "foliage_green"),
        ((-0.12, 0.36, 4.30), (0.68, 0.66, 0.56), "foliage_alt"),
        ((0.0, 0.0, 4.65), (0.62, 0.60, 0.52), "foliage_green"),
        ((0.76, -0.36, 3.66), (0.58, 0.56, 0.48), "foliage_alt"),
        ((-0.78, 0.42, 3.74), (0.56, 0.54, 0.48), "foliage_green"),
        ((0.36, 0.66, 4.05), (0.54, 0.52, 0.46), "foliage_alt"),
    ]
    for pos, rad, tile in canopy:
        bm_add_uv_sphere(bm, pos, rad, 14, 9, tile, uv_mode="solid_grad", smooth=True)
    objs.append(finish_bmesh_object("ENV_Prop_Tree", bm, mat, col, smooth=True))

    # 3. ENV_Prop_Building_A (mid-rise block w/ pilasters, cornice ledges, awning struts, HVAC & water tank!)
    bm = bmesh.new()
    bm_add_box(bm, (0.0, 0.0, 1.8), (8.25, 8.25, 3.6), "concrete_deck", bevel=0.06, bevel_segs=2)
    bm_add_box(bm, (0.0, 0.0, 9.6), (7.8, 7.8, 12.2), "building_facade_a", bevel=0.07, bevel_segs=2, uv_mode="box")
    # Vertical architectural corner pilasters + horizontal floor belt ledges
    for sx in (-3.92, 3.92):
        for sy in (-3.92, 3.92):
            bm_add_box(bm, (sx, sy, 9.6), (0.48, 0.48, 12.4), "concrete_deck", bevel=0.04)
    for bz in (3.72, 7.6, 11.6, 15.65):
        bm_add_box(bm, (0.0, 0.0, bz), (8.16, 8.16, 0.30), "concrete_deck", bevel=0.04)
    # Street-level angled awning + steel tie rods + storefront columns
    bm_add_box(bm, (0.0, -4.46, 3.42), (7.6, 1.32, 0.22), "hazard_orange", rot=(math.radians(-10), 0.0, 0.0), bevel=0.035, bevel_segs=2)
    for sx in (-2.8, 0.0, 2.8):
        bm_add_strut(bm, (sx, -4.02, 4.18), (sx, -4.98, 3.36), 0.052, 8, "metal_dark")
        bm_add_box(bm, (sx, -4.16, 1.68), (0.36, 0.28, 3.36), "metal_dark", bevel=0.02)
    # Detailed rooftop parapet, dual-fan chiller unit, cylindrical water tank & vent stack
    bm_add_box(bm, (0.0, 0.0, 16.05), (8.25, 8.25, 0.72), "concrete_deck", bevel=0.05, bevel_segs=2)
    bm_add_box(bm, (-1.6, 1.2, 16.92), (2.5, 2.3, 1.32), "metal_dark", bevel=0.05, bevel_segs=2)
    for fx in (-2.15, -1.05):
        bm_add_cylinder(bm, (fx, 1.2, 17.62), 0.42, 0.42, 0.14, 18, "metal_bright")
    bm_add_cylinder(bm, (1.85, -1.2, 17.65), 1.05, 1.05, 2.1, 20, "train_roof")
    bm_add_cylinder(bm, (1.85, -1.2, 18.88), 1.12, 0.08, 0.56, 20, "metal_dark")
    bm_add_cylinder(bm, (-2.6, -2.2, 17.25), 0.24, 0.24, 1.8, 12, "metal_bright")
    objs.append(finish_bmesh_object("ENV_Prop_Building_A", bm, mat, col))

    # 4. ENV_Prop_Building_B (stepped tower w/ vertical fins, glowing accent bands & lattice spire!)
    bm = bmesh.new()
    bm_add_box(bm, (0.0, 0.0, 6.2), (9.0, 9.0, 12.4), "building_facade_b", bevel=0.07, bevel_segs=2, uv_mode="box")
    for sx in (-4.52, -2.0, 2.0, 4.52):
        bm_add_box(bm, (sx, -4.52, 6.2), (0.34, 0.34, 12.4), "metal_dark", bevel=0.03)
        bm_add_box(bm, (sx,  4.52, 6.2), (0.34, 0.34, 12.4), "metal_dark", bevel=0.03)
    bm_add_box(bm, (0.0, 0.0, 12.6), (9.45, 9.45, 0.54), "concrete_deck", bevel=0.05, bevel_segs=2)
    bm_add_box(bm, (0.0, 0.0, 12.92), (9.20, 9.20, 0.14), "chr_glow", bevel=0.02)
    bm_add_box(bm, (0.0, 0.0, 17.2), (6.6, 6.6, 9.0), "building_facade_b", bevel=0.06, bevel_segs=2, uv_mode="box")
    for sx in (-3.32, 3.32):
        for sy in (-3.32, 3.32):
            bm_add_box(bm, (sx, sy, 17.2), (0.38, 0.38, 9.1), "metal_dark", bevel=0.03)
    bm_add_box(bm, (0.0, 0.0, 21.85), (7.05, 7.05, 0.54), "metal_dark", bevel=0.05, bevel_segs=2)
    bm_add_box(bm, (0.0, 0.0, 22.18), (6.75, 6.75, 0.14), "chr_glow", bevel=0.02)
    bm_add_box(bm, (0.0, 0.0, 22.65), (3.4, 3.4, 0.95), "concrete_deck", bevel=0.04)
    # Tapered 4-leg radio spire truss + cross-braces + beacon
    for sx in (-0.42, 0.42):
        for sy in (-0.42, 0.42):
            bm_add_strut(bm, (sx, sy, 23.05), (sx * 0.18, sy * 0.18, 26.8), 0.045, 8, "metal_bright")
    bm_add_cylinder(bm, (0.0, 0.0, 25.0), 0.12, 0.06, 4.0, 12, "metal_dark")
    bm_add_uv_sphere(bm, (0.0, 0.0, 27.10), (0.28, 0.28, 0.28), 16, 12, "hazard_red")
    objs.append(finish_bmesh_object("ENV_Prop_Building_B", bm, mat, col))

    # 5. ENV_Prop_Tunnel (20 m long vaulted arch w/ double-ribbed arches every 2.5m, catwalks & caged lights)
    bm = bmesh.new()
    segs = 22
    r_in, r_out = 5.0, 5.82
    half_y = 10.0
    rings_in_f, rings_out_f, rings_in_b, rings_out_b = [], [], [], []
    uv_layer = bm.loops.layers.uv.verify()
    tu0, tv0, tu1, tv1 = UV_MAP["tunnel_wall"]
    au0, av0, au1, av1 = UV_MAP["tunnel_arch_trim"]
    for i in range(segs + 1):
        ang = math.pi * (i / segs)
        ca, sa = math.cos(ang), math.sin(ang)
        z_in = 0.8 + r_in * sa
        z_out = 0.8 + r_out * sa
        x_in = r_in * ca
        x_out = r_out * ca
        rings_in_f.append(bm.verts.new((x_in, -half_y, z_in)))
        rings_out_f.append(bm.verts.new((x_out, -half_y, z_out)))
        rings_in_b.append(bm.verts.new((x_in, half_y, z_in)))
        rings_out_b.append(bm.verts.new((x_out, half_y, z_out)))
    for i in range(segs):
        fi = bm.faces.new((rings_in_f[i], rings_in_f[i + 1], rings_in_b[i + 1], rings_in_b[i]))
        fo = bm.faces.new((rings_out_f[i + 1], rings_out_f[i], rings_out_b[i], rings_out_b[i + 1]))
        ff = bm.faces.new((rings_out_f[i], rings_out_f[i + 1], rings_in_f[i + 1], rings_in_f[i]))
        fb = bm.faces.new((rings_in_b[i], rings_in_b[i + 1], rings_out_b[i + 1], rings_out_b[i]))
        for f, (u0, v0, u1, v1), sm in (
            (fi, (tu0, tv0, tu1, tv1), True),
            (fo, (au0, av0, au1, av1), True),
            (ff, (au0, av0, au1, av1), False),
            (fb, (au0, av0, au1, av1), False),
        ):
            f.smooth = sm
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)
    for side in (-1.0, 1.0):
        # Catwalk plinth curbs + overhead cable trays
        bm_add_box(bm, (side * 5.38, 0.0, 0.44), (0.86, 20.0, 0.88), "tunnel_arch_trim", bevel=0.04)
        bm_add_box(bm, (side * 4.78, 0.0, 0.36), (0.36, 20.0, 0.72), "concrete_deck", bevel=0.03)
        bm_add_box(bm, (side * 4.62, 0.0, 3.20), (0.18, 20.0, 0.22), "metal_bright", bevel=0.02)
        for ry in (-9.6, -6.4, -3.2, 0.0, 3.2, 6.4, 9.6):
            bm_add_box(bm, (side * 4.86, ry, 2.2), (0.36, 0.44, 4.4), "metal_dark", bevel=0.03)
    for ly in (-7.0, -2.3, 2.3, 7.0):
        bm_add_box(bm, (0.0, ly, 5.72), (0.58, 2.8, 0.16), "metal_dark", bevel=0.025)
        bm_add_box(bm, (0.0, ly, 5.60), (0.42, 2.55, 0.10), "lamp_glow", bevel=0.015)
    objs.append(finish_bmesh_object("ENV_Prop_Tunnel", bm, mat, col))

    # 6. ENV_Prop_Bench (curved cast-iron legs, armrests, chamfered hardwood slats w/ bolts!)
    bm = bmesh.new()
    for sx in (-0.82, 0.82):
        bm_add_swept_tube(bm, [
            Vector((sx, 0.26, 0.0)), Vector((sx, 0.22, 0.42)), Vector((sx, -0.22, 0.42)), Vector((sx, -0.26, 0.0)),
        ], 0.038, 10, "metal_dark")
        bm_add_swept_tube(bm, [
            Vector((sx, -0.22, 0.42)), Vector((sx, -0.34, 0.88)),
        ], 0.036, 10, "metal_dark")
        bm_add_swept_tube(bm, [
            Vector((sx, 0.22, 0.42)), Vector((sx, 0.22, 0.62)), Vector((sx, -0.28, 0.62)),
        ], 0.028, 10, "metal_dark")
    bm_add_strut(bm, (-0.82, 0.0, 0.24), (0.82, 0.0, 0.24), 0.026, 10, "metal_dark")
    for sy in (-0.19, -0.06, 0.07, 0.20):
        bm_add_box(bm, (0.0, sy, 0.455), (2.02, 0.105, 0.052), "bark_wood", bevel=0.012, bevel_segs=2)
        for sx in (-0.82, 0.82):
            bm_add_cylinder(bm, (sx, sy, 0.486), 0.014, 0.014, 0.014, 8, "metal_bright")
    for sz, sy in ((0.61, -0.265), (0.74, -0.295), (0.87, -0.325)):
        bm_add_box(bm, (0.0, sy, sz), (2.02, 0.050, 0.105), "bark_wood", rot=(math.radians(-12), 0.0, 0.0), bevel=0.012, bevel_segs=2)
    objs.append(finish_bmesh_object("ENV_Prop_Bench", bm, mat, col))

    # 7. ENV_Prop_Billboard (lattice truss legs, maintenance catwalk, handrail, 3 spotlight booms!)
    bm = bmesh.new()
    for sx in (-2.05, 2.05):
        bm_add_cylinder(bm, (sx, 0.0, 2.15), 0.22, 0.17, 4.3, 18, "metal_dark")
        bm_add_box(bm, (sx, 0.0, 0.18), (0.84, 0.84, 0.36), "concrete_deck", bevel=0.05, bevel_segs=2)
        bm_add_torus(bm, (sx, 0.0, 0.42), 0.24, 0.028, 16, 8, "metal_bright")
    # Diagonal truss cross-bracing between support columns
    bm_add_strut(bm, (-2.05, 0.0, 0.85), (2.05, 0.0, 2.35), 0.055, 10, "metal_dark")
    bm_add_strut(bm, (2.05, 0.0, 0.85), (-2.05, 0.0, 2.35), 0.055, 10, "metal_dark")
    bm_add_strut(bm, (-2.05, 0.0, 2.35), (2.05, 0.0, 3.65), 0.055, 10, "metal_dark")
    bm_add_strut(bm, (2.05, 0.0, 2.35), (-2.05, 0.0, 3.65), 0.055, 10, "metal_dark")
    # Beveled steel billboard housing
    bm_add_box(bm, (0.0, 0.0, 5.45), (6.65, 0.46, 3.35), "metal_dark", bevel=0.06, bevel_segs=3)
    bm_add_box(bm, (0.0, -0.26, 5.45), (6.18, 0.08, 2.86), "billboard_art", uv_mode="bounds_xz")
    bm_add_box(bm, (0.0,  0.26, 5.45), (6.18, 0.08, 2.86), "billboard_alt", uv_mode="bounds_xz")
    # Catwalk grate + handrail + 3 spotlight booms
    bm_add_box(bm, (0.0, -0.62, 3.74), (6.40, 0.62, 0.10), "metal_bright", bevel=0.015)
    bm_add_strut(bm, (-3.15, -0.90, 4.32), (3.15, -0.90, 4.32), 0.025, 8, "metal_bright")
    for lx in (-2.0, 0.0, 2.0):
        bm_add_strut(bm, (lx, -0.35, 3.74), (lx, -1.25, 3.84), 0.032, 8, "metal_dark")
        bm_add_box(bm, (lx, -1.28, 3.92), (0.34, 0.22, 0.16), "metal_dark", rot=(math.radians(32), 0.0, 0.0), bevel=0.02)
        bm_add_box(bm, (lx, -1.20, 3.98), (0.26, 0.05, 0.10), "lamp_glow", rot=(math.radians(32), 0.0, 0.0))
    objs.append(finish_bmesh_object("ENV_Prop_Billboard", bm, mat, col))

    # 8. ENV_Prop_Planter (mitered coping stone, recessed toe-kick, layered 9-cluster shrubs!)
    bm = bmesh.new()
    bm_add_box(bm, (0.0, 0.0, 0.06), (2.28, 1.00, 0.12), "metal_dark", bevel=0.02)
    bm_add_box(bm, (0.0, 0.0, 0.36), (2.42, 1.14, 0.56), "concrete_deck", bevel=0.045, bevel_segs=2)
    bm_add_box(bm, (0.0, 0.0, 0.69), (2.56, 1.28, 0.12), "concrete_deck", bevel=0.032, bevel_segs=2)
    bm_add_box(bm, (0.0, 0.0, 0.67), (2.18, 0.90, 0.10), "planter_soil")
    shrubs = [
        ((-0.64, 0.04, 0.92), (0.48, 0.42, 0.34), "foliage_green"),
        ((-0.42, -0.14, 1.04), (0.36, 0.32, 0.28), "foliage_alt"),
        ((-0.82, -0.08, 0.86), (0.28, 0.26, 0.22), "foliage_alt"),
        ((0.02, 0.06, 1.06), (0.48, 0.44, 0.46), "foliage_alt"),
        ((0.18, -0.12, 0.96), (0.36, 0.32, 0.30), "foliage_green"),
        ((-0.14, 0.16, 1.18), (0.28, 0.28, 0.24), "foliage_green"),
        ((0.68, -0.02, 0.92), (0.44, 0.38, 0.34), "foliage_green"),
        ((0.46, 0.14, 1.04), (0.32, 0.30, 0.26), "foliage_alt"),
        ((0.88, 0.06, 0.86), (0.26, 0.24, 0.20), "foliage_alt"),
    ]
    for pos, rad, tile in shrubs:
        bm_add_uv_sphere(bm, pos, rad, 14, 9, tile, uv_mode="solid_grad", smooth=True)
    objs.append(finish_bmesh_object("ENV_Prop_Planter", bm, mat, col, smooth=True))

    return objs


# ---------------------------------------------------------------------------
# FX Helpers (Smooth beveled meshes in FX collection)
# ---------------------------------------------------------------------------

def build_fx(mat: bpy.types.Material, col: bpy.types.Collection) -> list[bpy.types.Object]:
    objs = []
    bm = bmesh.new()
    bm_add_box(bm, (0.0, 0.0, 0.0), (0.38, 0.065, 0.065), "fx_sparkle", bevel=0.018, bevel_segs=2)
    bm_add_box(bm, (0.0, 0.0, 0.0), (0.065, 0.38, 0.065), "fx_sparkle", bevel=0.018, bevel_segs=2)
    bm_add_box(bm, (0.0, 0.0, 0.0), (0.065, 0.065, 0.38), "fx_sparkle", bevel=0.018, bevel_segs=2)
    bm_add_uv_sphere(bm, (0.0, 0.0, 0.0), (0.095, 0.095, 0.095), 18, 12, "fx_sparkle")
    objs.append(finish_bmesh_object("FX_Coin_Sparkle", bm, mat, col, smooth=True))

    bm = bmesh.new()
    for pos, rad in [
        ((0.0, 0.0, 0.13), (0.24, 0.22, 0.20)),
        ((0.18, 0.04, 0.09), (0.16, 0.16, 0.14)),
        ((-0.17, -0.04, 0.07), (0.15, 0.14, 0.13)),
        ((0.04, -0.14, 0.08), (0.14, 0.14, 0.12)),
        ((-0.05, 0.14, 0.10), (0.13, 0.13, 0.11)),
    ]:
        bm_add_uv_sphere(bm, pos, rad, 16, 12, "fx_dust")
    objs.append(finish_bmesh_object("FX_Dust_Puff", bm, mat, col, smooth=True))
    return objs


# ---------------------------------------------------------------------------
# Master Scene Layout (Clean gallery arrangement inside EndlessRunner_Template.blend)
# ---------------------------------------------------------------------------

def arrange_master_blend(
    chr_t_arm, chr_a_arm, tracks, obstacles, pickups, env_props, fx_objs
) -> None:
    """Place assets neatly across the blend workspace so opening the file shows a tidy asset zoo.
    Note: export_glb.py temporarily zeroes each asset's world location before export!
    """
    chr_t_arm.location = (0.0, 0.0, 0.0)
    chr_a_arm.location = (2.8, 0.0, 0.0)

    # Track modules lined up along X starting at Y=4
    for i, obj in enumerate(tracks):
        obj.location = (-18.0 + i * 11.0 if i < 4 else -18.0 + (i - 4) * 24.0,
                        6.0 if i < 4 else 32.0, 0.0)

    # Obstacles in a neat row at Y=-8
    obs_xs = [-12.0, -9.0, -6.0, -2.5, 1.5, 5.5, 9.0]
    for obj, x in zip(obstacles, obs_xs):
        obj.location = (x, -10.0, 0.0)

    # Pickups right beside template character at X=5..10, Y=0, Z=0.8
    for i, obj in enumerate(pickups):
        obj.location = (5.5 + i * 1.4, 0.0, 0.85)

    # Environment props behind obstacles at Y=-26
    env_xs = [-28.0, -22.0, -12.0, -1.0, 12.0, 22.0, 30.0, 38.0]
    for obj, x in zip(env_props, env_xs):
        obj.location = (x, -28.0, 0.0)

    # FX near pickups
    for i, obj in enumerate(fx_objs):
        obj.location = (12.0 + i * 1.2, 0.0, 0.85)


def tri_count(obj: bpy.types.Object) -> int:
    return sum(max(0, len(p.vertices) - 2) for p in obj.data.polygons)


def main() -> None:
    clear_scene()

    col_chars = make_collection("Characters")
    col_track = make_collection("Track")
    col_obs   = make_collection("Obstacles")
    col_pu    = make_collection("Pickups")
    col_env   = make_collection("Environment")
    col_fx    = make_collection("FX")

    mat_tpl = build_atlas_material(
        "MAT_Template_Atlas",
        "atlas_template.png",
        "atlas_template_orm.png",
        "atlas_template_emissive.png",
        emission_strength=2.2,
        normal_file="atlas_template_normal.png",
        normal_strength=0.90,
    )
    mat_hero_a = build_atlas_material(
        "MAT_Hero_A_Atlas",
        "atlas_hero_a.png",
        "atlas_hero_a_orm.png",
        "atlas_hero_a_emissive.png",
        emission_strength=2.8,
        normal_file="atlas_hero_a_normal.png",
        normal_strength=0.90,
    )

    rig_t = create_armature("RIG_Template", col_chars)
    chr_t = build_chr_template(rig_t, mat_tpl, col_chars)
    actions = build_all_animations(rig_t)

    rig_a = create_armature("RIG_Hero_A", col_chars)
    chr_a = build_chr_hero_a(rig_a, mat_hero_a, col_chars)
    bind_actions_to_second_rig(actions, rig_a)

    tracks    = build_tracks(mat_tpl, col_track)
    obstacles = build_obstacles(mat_tpl, col_obs)
    pickups   = build_pickups(mat_tpl, col_pu)
    env_props = build_environment(mat_tpl, col_env)
    fx_objs   = build_fx(mat_tpl, col_fx)

    arrange_master_blend(rig_t, rig_a, tracks, obstacles, pickups, env_props, fx_objs)

    # Save master template .blend
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_PATH))
    print(f"Saved: {BLEND_PATH}")
    print(f"  CHR_Template: {tri_count(chr_t)} tris, {len(rig_t.data.bones)} bones, {len(actions)} actions")
    print(f"  CHR_Hero_A:   {tri_count(chr_a)} tris, {len(rig_a.data.bones)} bones, {len(rig_a.animation_data.nla_tracks)} NLA actions")
    for group_name, objs in [("Track", tracks), ("Obstacles", obstacles), ("Pickups", pickups), ("Environment", env_props), ("FX", fx_objs)]:
        print(f"  {group_name}: " + ", ".join(f"{o.name}({tri_count(o)}t)" for o in objs))


if __name__ == "__main__":
    main()
