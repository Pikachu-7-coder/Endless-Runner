"""Render multi-angle EEVEE studio previews of EndlessRunner_Template.blend for visual inspection.

Outputs under blender/previews/:
  01_characters.png       (CHR_Template + CHR_Hero_A front/3-4/back)
  02_animations.png       (CHR_Template posed across 8 key Actions in 4x2 contact grid)
  03_track_obstacles.png  (6 Track modules + 7 Obstacles)
  04_pickups_props.png    (4 Pickups + 8 Env props + 2 FX)
  05_chase_mockup.png     (Simulated Godot chase camera view with Track, Obstacles, Coins, Props, Hero)
  06_hero_a_mockup.png    (Same chase camera angle using CHR_Hero_A + cyber sky/lighting mood)

Run:
  blender --background EndlessRunner_Template.blend --python scripts/render_previews.py
"""

from __future__ import annotations

import math
from pathlib import Path

import bpy
from mathutils import Euler, Vector

ROOT = Path(__file__).resolve().parent.parent
PREVIEW_DIR = ROOT / "previews"
PREVIEW_DIR.mkdir(parents=True, exist_ok=True)


def setup_render(width: int = 1280, height: int = 720, bg=(0.56, 0.74, 0.94)) -> None:
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.0
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 16

    world = bpy.data.worlds.new("PreviewWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg_node = nt.nodes.get("Background")
    bg_node.inputs["Color"].default_value = (*bg, 1.0)
    bg_node.inputs["Strength"].default_value = 0.9


def clear_lights_and_cams() -> None:
    for o in list(bpy.data.objects):
        if o.type in ("LIGHT", "CAMERA") or o.name.startswith("_PREVIEW_"):
            bpy.data.objects.remove(o, do_unlink=True)


def add_three_point_lights(target=(0, 0, 1), sun_strength=3.0, rim_color=(0.6, 0.85, 1.0)) -> None:
    # Key sun
    ld = bpy.data.lights.new("KeySun", type="SUN")
    ld.energy = sun_strength
    ld.color = (1.0, 0.96, 0.88)
    lo = bpy.data.objects.new("KeySun", ld)
    lo.rotation_euler = Euler((math.radians(52), math.radians(10), math.radians(-35)), "XYZ")
    bpy.context.scene.collection.objects.link(lo)

    # Cool rim / fill sun
    rd = bpy.data.lights.new("RimFill", type="SUN")
    rd.energy = 1.2
    rd.color = rim_color
    ro = bpy.data.objects.new("RimFill", rd)
    ro.rotation_euler = Euler((math.radians(65), math.radians(0), math.radians(145)), "XYZ")
    bpy.context.scene.collection.objects.link(ro)


def look_at(cam_obj: bpy.types.Object, eye, target) -> None:
    eye_v = Vector(eye)
    tgt_v = Vector(target)
    cam_obj.location = eye_v
    direction = tgt_v - eye_v
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def make_cam(eye, target, lens: float = 38.0) -> bpy.types.Object:
    cd = bpy.data.cameras.new("PreviewCam")
    cd.lens = lens
    cd.clip_start = 0.1
    cd.clip_end = 500.0
    co = bpy.data.objects.new("PreviewCam", cd)
    bpy.context.scene.collection.objects.link(co)
    look_at(co, eye, target)
    bpy.context.scene.camera = co
    return co


def make_floor(z: float = -0.005, size: float = 120.0, color=(0.24, 0.27, 0.33)):
    bpy.ops.mesh.primitive_plane_add(size=size, location=(0, 0, z))
    fl = bpy.context.active_object
    fl.name = "_PREVIEW_FLOOR"
    mat = bpy.data.materials.new("_PREVIEW_FLOOR_MAT")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.88
    fl.data.materials.append(mat)
    return fl


def set_only_visible(names: set[str]) -> None:
    for o in bpy.data.objects:
        if o.type in ("LIGHT", "CAMERA") or o.name.startswith("_PREVIEW_"):
            o.hide_render = False
            o.hide_viewport = False
            continue
        vis = o.name in names
        o.hide_render = not vis
        o.hide_viewport = not vis


def render_to(filename: str) -> None:
    out = PREVIEW_DIR / filename
    bpy.context.scene.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)
    print(f"  Rendered {out.name}")


def save_saved_locs() -> dict[str, tuple]:
    return {o.name: (o.location.copy(), o.rotation_euler.copy()) for o in bpy.data.objects if o.type in ("MESH", "ARMATURE")}


def restore_locs(saved: dict[str, tuple]) -> None:
    for name, (loc, rot) in saved.items():
        if name in bpy.data.objects:
            o = bpy.data.objects[name]
            o.location = loc
            o.rotation_euler = rot


def render_characters(saved) -> None:
    clear_lights_and_cams()
    setup_render(1280, 720, bg=(0.14, 0.17, 0.23))
    add_three_point_lights(sun_strength=3.2)
    make_floor(size=30.0, color=(0.18, 0.21, 0.28))

    # Duplicate views side-by-side: Template front, Template back, HeroA front, HeroA back!
    rig_t = bpy.data.objects["RIG_Template"]
    mesh_t = bpy.data.objects["CHR_Template"]
    rig_a = bpy.data.objects["RIG_Hero_A"]
    mesh_a = bpy.data.objects["CHR_Hero_A"]

    rig_t.animation_data.action = bpy.data.actions["Idle"]
    rig_t.animation_data.action_slot = bpy.data.actions["Idle"].slots[0]
    rig_a.animation_data.action = bpy.data.actions["Idle"]
    rig_a.animation_data.action_slot = bpy.data.actions["Idle"].slots[0]
    bpy.context.scene.frame_set(16)

    rig_t.location = (-0.75, 0.0, 0.0)
    rig_t.rotation_euler = (0.0, 0.0, math.radians(155))  # Face toward -Y camera!
    rig_a.location = (0.75, 0.0, 0.0)
    rig_a.rotation_euler = (0.0, 0.0, math.radians(-155))

    set_only_visible({"RIG_Template", "CHR_Template", "RIG_Hero_A", "CHR_Hero_A"})
    make_cam((0.0, -4.35, 1.32), (0.0, 0.0, 0.90), lens=40.0)
    render_to("01_characters_front.png")

    # Rear view (chase-camera angle!)
    rig_t.rotation_euler = (0.0, 0.0, math.radians(-20))
    rig_a.rotation_euler = (0.0, 0.0, math.radians(20))
    make_cam((0.0, -4.45, 1.48), (0.0, 0.0, 0.92), lens=40.0)
    render_to("01_characters_rear.png")

    restore_locs(saved)


def render_animations(saved) -> None:
    """Line up 8 temporary posed copies of CHR_Template across key actions!"""
    clear_lights_and_cams()
    setup_render(1600, 720, bg=(0.12, 0.15, 0.21))
    add_three_point_lights(sun_strength=3.0)
    make_floor(size=40.0, color=(0.17, 0.20, 0.26))

    rig_t = bpy.data.objects["RIG_Template"]
    mesh_t = bpy.data.objects["CHR_Template"]
    bpy.context.view_layer.update()

    poses = [
        ("Idle", 16),
        ("Run", 1),
        ("Jump_Start", 9),
        ("Jump_Air", 10),
        ("Slide_Loop", 5),
        ("Double_Jump", 10),
        ("Hit", 4),
        ("Death", 28),
    ]
    temp_names = set()
    for idx, (aname, frame) in enumerate(poses):
        act = bpy.data.actions[aname]
        rig_t.animation_data.action = act
        rig_t.animation_data.action_slot = act.slots[0]
        bpy.context.scene.frame_set(frame)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        eval_obj = mesh_t.evaluated_get(depsgraph)
        m_copy = bpy.data.meshes.new_from_object(eval_obj)
        o_copy = bpy.data.objects.new(f"_PREVIEW_POSE_{idx}_{aname}", m_copy)
        o_copy.location = (-5.6 + idx * 1.6, 0.0, 0.0)
        o_copy.rotation_euler = (0.0, 0.0, math.radians(-110))  # Side-3/4 view so jump/slide/run read super clearly!
        bpy.context.scene.collection.objects.link(o_copy)
        temp_names.add(o_copy.name)

    set_only_visible(temp_names)
    make_cam((0.0, -13.2, 2.3), (0.0, 0.0, 0.85), lens=34.0)
    render_to("02_animations_sheet.png")

    restore_locs(saved)


def render_track_and_obstacles(saved) -> None:
    clear_lights_and_cams()
    setup_render(1600, 900, bg=(0.56, 0.74, 0.94))
    add_three_point_lights(sun_strength=3.0)
    make_floor(z=-0.70, size=140.0, color=(0.35, 0.42, 0.38))

    # Row of obstacles at Y=0
    obs_names = [
        "OBS_Barrier_Low", "OBS_Barrier_High", "OBS_Wall_Full",
        "OBS_Train_Short", "OBS_Spikes", "OBS_Saw",
    ]
    xs = [-7.8, -5.0, -2.2, 1.0, 4.4, 7.2]
    for nm, x in zip(obs_names, xs):
        o = bpy.data.objects[nm]
        o.location = (x, 0.0, 0.0)
        o.rotation_euler = (0.0, 0.0, math.radians(-20))

    # Put Track_Straight under obstacles for scale + Track_Jump_Pad & Ramp behind
    ts = bpy.data.objects["Track_Straight"]
    ts.location = (-9.0, 14.0, 0.0)
    jp = bpy.data.objects["Track_Jump_Pad"]
    jp.location = (0.0, 14.0, 0.0)
    ru = bpy.data.objects["Track_Ramp_Up"]
    ru.location = (9.0, 14.0, 0.0)

    vis = set(obs_names) | {"Track_Straight", "Track_Jump_Pad", "Track_Ramp_Up"}
    set_only_visible(vis)
    make_cam((0.0, -14.5, 6.2), (0.0, 4.5, 1.4), lens=32.0)
    render_to("03_track_and_obstacles.png")

    restore_locs(saved)


def render_pickups_and_props(saved) -> None:
    clear_lights_and_cams()
    setup_render(1600, 900, bg=(0.56, 0.74, 0.94))
    add_three_point_lights(sun_strength=3.0)
    make_floor(size=140.0, color=(0.30, 0.35, 0.32))

    # Foreground pickups & FX scaled slightly up for inspection? Keep true scale & frame nicely!
    pu_names = ["PU_Coin", "PU_Magnet", "PU_Jetpack", "PU_ScoreMultiplier", "FX_Coin_Sparkle", "FX_Dust_Puff"]
    for i, nm in enumerate(pu_names):
        o = bpy.data.objects[nm]
        o.location = (-3.5 + i * 1.4, -3.5, 0.75)
        o.rotation_euler = (0.0, 0.0, math.radians(-25))
    set_only_visible(set(pu_names))
    make_cam((0.0, -10.8, 1.8), (0.0, -3.5, 0.72), lens=34.0)
    render_to("04_pickups_and_fx.png")

    # Environment props gallery
    clear_lights_and_cams()
    setup_render(1600, 900, bg=(0.56, 0.74, 0.94))
    add_three_point_lights(sun_strength=3.0)
    make_floor(size=140.0, color=(0.30, 0.38, 0.32))

    env_layout = {
        "ENV_Prop_Streetlight": (-14.0, -4.0, 0.0),
        "ENV_Prop_Tree":        (-9.5, -2.5, 0.0),
        "ENV_Prop_Bench":       (-5.5, -5.0, 0.0),
        "ENV_Prop_Planter":     (-2.0, -5.0, 0.0),
        "ENV_Prop_Billboard":   (3.5, -2.0, 0.0),
        "ENV_Prop_Building_A":  (-16.0, 12.0, 0.0),
        "ENV_Prop_Building_B":  (-4.0, 14.0, 0.0),
        "ENV_Prop_Tunnel":      (10.0, 12.0, 0.0),
    }
    for nm, loc in env_layout.items():
        o = bpy.data.objects[nm]
        o.location = loc
        o.rotation_euler = (0.0, 0.0, math.radians(12) if "Building" in nm or "Billboard" in nm else 0.0)
    set_only_visible(set(env_layout.keys()))
    make_cam((-1.0, -36.0, 12.5), (-1.0, 6.0, 7.5), lens=26.0)
    render_to("04_environment_props.png")

    restore_locs(saved)


def render_chase_mockup(saved, hero_a: bool = False) -> None:
    clear_lights_and_cams()
    bg = (0.04, 0.03, 0.12) if hero_a else (0.50, 0.74, 0.98)
    setup_render(1280, 720, bg=bg)
    add_three_point_lights(
        sun_strength=2.2 if hero_a else 3.2,
        rim_color=(1.0, 0.2, 0.75) if hero_a else (0.65, 0.85, 1.0),
    )
    make_floor(z=-0.66, size=200.0, color=(0.06, 0.05, 0.14) if hero_a else (0.36, 0.48, 0.34))

    # Build a live mockup of the Godot chase camera view!
    rig = bpy.data.objects["RIG_Hero_A" if hero_a else "RIG_Template"]
    mesh = bpy.data.objects["CHR_Hero_A" if hero_a else "CHR_Template"]
    rig.location = (0.0, 2.0, 0.0)
    rig.rotation_euler = (0.0, 0.0, 0.0)  # Running along +Y (Godot -Z!)
    run_act = bpy.data.actions["Run"]
    rig.animation_data.action = run_act
    rig.animation_data.action_slot = run_act.slots[0]
    bpy.context.scene.frame_set(4)

    # Swap track/props materials when mocking up Hero A neon theme!
    mat_override = bpy.data.materials["MAT_Hero_A_Atlas"] if hero_a else bpy.data.materials["MAT_Template_Atlas"]
    saved_mats = {}

    temp = set()
    def place_copy(src_name: str, loc, rot_z=0.0):
        src = bpy.data.objects[src_name]
        dup = src.copy()
        dup.data = src.data.copy()
        dup.data.materials.clear()
        dup.data.materials.append(mat_override)
        dup.name = f"_PREVIEW_{src_name}_{len(temp)}"
        dup.location = loc
        dup.rotation_euler = (0.0, 0.0, math.radians(rot_z))
        bpy.context.scene.collection.objects.link(dup)
        temp.add(dup.name)

    place_copy("Track_Straight", (0.0, 0.0, 0.0))
    place_copy("Track_Jump_Pad", (0.0, 20.0, 0.0))
    place_copy("Track_Ramp_Up", (0.0, 40.0, 0.0))

    place_copy("OBS_Barrier_Low", (0.0, 13.0, 0.0))
    place_copy("OBS_Train_Short", (-2.0, 17.0, 0.0))
    place_copy("OBS_Spikes", (2.0, 11.0, 0.0))
    place_copy("OBS_Wall_Full", (2.0, 28.0, 0.0))
    place_copy("OBS_Train_Long", (-2.0, 36.0, 0.0))

    # Coin trail down middle lane
    for ci in range(5):
        place_copy("PU_Coin", (0.0, 5.5 + ci * 1.4, 0.85), rot_z=ci * 18)

    # Side props
    for side in (-1.0, 1.0):
        for y in (6.0, 22.0, 38.0):
            place_copy("ENV_Prop_Streetlight", (side * 4.7, y, 0.0), rot_z=0.0 if side < 0 else 180.0)
            place_copy("ENV_Prop_Tree", (side * 6.8, y + 6.0, 0.0), rot_z=y * 7)
        place_copy("ENV_Prop_Building_A", (side * 12.5, 16.0, 0.0))
        place_copy("ENV_Prop_Building_B", (side * 13.0, 34.0, 0.0))
    place_copy("ENV_Prop_Billboard", (6.5, 29.0, 0.0), rot_z=-20)

    set_only_visible(temp | {rig.name, mesh.name})
    # Exact Prompt 1 camera offset (0, 5, 8) -> Blender (0, -6, 5) relative to player at (0, 2, 0)!
    make_cam((0.0, -5.8, 4.6), (0.0, 10.0, 1.2), lens=30.0)
    render_to("06_hero_a_chase_mockup.png" if hero_a else "05_template_chase_mockup.png")

    restore_locs(saved)


def main() -> None:
    saved = save_saved_locs()
    render_characters(saved)
    render_animations(saved)
    render_track_and_obstacles(saved)
    render_pickups_and_props(saved)
    render_chase_mockup(saved, hero_a=False)
    render_chase_mockup(saved, hero_a=True)
    print("Preview renders complete.")


if __name__ == "__main__":
    main()
