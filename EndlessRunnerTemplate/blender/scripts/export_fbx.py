"""Export all 29 assets from EndlessRunner_Template.blend to FBX for Unity 6.

Exports:
  - Characters (with full RIG_Template / RIG_Hero_A + all 11 baked animation strips as separate takes!)
    NOTE: Exports clean Y-up, -Z forward matching Unity's coordinate system, NO leaf bones!
  - Track (6), Obstacles (7), Pickups (4), Environment (8), FX (2) — static meshes, origin at ground/center.
  - Copies 4K atlas textures separately (no huge embedded FBX blobs!).

Run:
  blender --background EndlessRunner_Template.blend --python scripts/export_fbx.py
"""

from __future__ import annotations

import shutil
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parent.parent.parent
TEX_SRC = ROOT / "blender" / "textures"
OUT_BASE = ROOT / "exports" / "fbx"
MODELS_OUT = OUT_BASE / "Models"
TEX_OUT = OUT_BASE / "Textures"


def snake_fbx(obj_name: str) -> str:
    mapping = {
        "CHR_Template": "chr_template.fbx",
        "CHR_Hero_A": "chr_hero_a.fbx",
        "Track_Straight": "track_straight.fbx",
        "Track_Turn_Left": "track_turn_left.fbx",
        "Track_Turn_Right": "track_turn_right.fbx",
        "Track_Ramp_Up": "track_ramp_up.fbx",
        "Track_Ramp_Down": "track_ramp_down.fbx",
        "Track_Jump_Pad": "track_jump_pad.fbx",
        "OBS_Barrier_Low": "obs_barrier_low.fbx",
        "OBS_Barrier_High": "obs_barrier_high.fbx",
        "OBS_Wall_Full": "obs_wall_full.fbx",
        "OBS_Train_Short": "obs_train_short.fbx",
        "OBS_Train_Long": "obs_train_long.fbx",
        "OBS_Spikes": "obs_spikes.fbx",
        "OBS_Saw": "obs_saw.fbx",
        "PU_Coin": "pu_coin.fbx",
        "PU_Magnet": "pu_magnet.fbx",
        "PU_Jetpack": "pu_jetpack.fbx",
        "PU_ScoreMultiplier": "pu_score_multiplier.fbx",
        "ENV_Prop_Streetlight": "env_prop_streetlight.fbx",
        "ENV_Prop_Tree": "env_prop_tree.fbx",
        "ENV_Prop_Building_A": "env_prop_building_a.fbx",
        "ENV_Prop_Building_B": "env_prop_building_b.fbx",
        "ENV_Prop_Tunnel": "env_prop_tunnel.fbx",
        "ENV_Prop_Bench": "env_prop_bench.fbx",
        "ENV_Prop_Billboard": "env_prop_billboard.fbx",
        "ENV_Prop_Planter": "env_prop_planter.fbx",
        "FX_Coin_Sparkle": "fx_coin_sparkle.fbx",
        "FX_Dust_Puff": "fx_dust_puff.fbx",
    }
    return mapping.get(obj_name, obj_name.lower() + ".fbx")


def select_only(objs: list[bpy.types.Object]) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.hide_viewport = False
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


def export_character(arm_name: str, mesh_name: str, out_path: Path) -> None:
    arm = bpy.data.objects[arm_name]
    mesh = bpy.data.objects[mesh_name]
    out_path.parent.mkdir(parents=True, exist_ok=True)

    saved_loc = arm.location.copy()
    arm.location = (0.0, 0.0, 0.0)

    ad = arm.animation_data
    saved_action = ad.action
    saved_slot = ad.action_slot
    ad.action = None
    saved_mutes = [(tr, tr.mute) for tr in ad.nla_tracks]
    for tr, _ in saved_mutes:
        tr.mute = False

    select_only([arm, mesh])
    bpy.ops.export_scene.fbx(
        filepath=str(out_path),
        use_selection=True,
        object_types={"ARMATURE", "MESH"},
        use_mesh_modifiers=True,
        mesh_smooth_type="FACE",
        add_leaf_bones=False,
        primary_bone_axis="Y",
        secondary_bone_axis="X",
        use_armature_deform_only=True,
        bake_anim=True,
        bake_anim_use_all_bones=True,
        bake_anim_use_nla_strips=True,
        bake_anim_use_all_actions=False,
        bake_anim_force_startend_keying=True,
        bake_anim_step=1.0,
        bake_anim_simplify_factor=0.0,
        axis_forward="-Z",
        axis_up="Y",
        apply_scale_options="FBX_SCALE_ALL",
        bake_space_transform=False,
        path_mode="STRIP",
        embed_textures=False,
    )

    for tr, m in saved_mutes:
        tr.mute = m
    ad.action = saved_action
    ad.action_slot = saved_slot
    arm.location = saved_loc
    print(f"  FBX char:   {out_path.relative_to(OUT_BASE)} ({out_path.stat().st_size / 1024:.1f} KB)")


def export_static(obj_name: str, subfolder: str) -> None:
    obj = bpy.data.objects[obj_name]
    out_path = MODELS_OUT / subfolder / snake_fbx(obj_name)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    saved_loc = obj.location.copy()
    obj.location = (0.0, 0.0, 0.0)
    select_only([obj])

    bpy.ops.export_scene.fbx(
        filepath=str(out_path),
        use_selection=True,
        object_types={"MESH"},
        use_mesh_modifiers=True,
        mesh_smooth_type="FACE",
        bake_anim=False,
        axis_forward="-Z",
        axis_up="Y",
        apply_scale_options="FBX_SCALE_ALL",
        bake_space_transform=True,
        path_mode="STRIP",
        embed_textures=False,
    )
    obj.location = saved_loc
    print(f"  FBX static: {out_path.relative_to(OUT_BASE)} ({out_path.stat().st_size / 1024:.1f} KB)")


def main() -> None:
    if OUT_BASE.exists():
        shutil.rmtree(OUT_BASE)
    TEX_OUT.mkdir(parents=True, exist_ok=True)

    # Copy shared textures cleanly
    for fn in [
        "atlas_template.png", "atlas_template_orm.png", "atlas_template_ms.png",
        "atlas_template_emissive.png", "atlas_template_normal.png",
        "atlas_hero_a.png", "atlas_hero_a_orm.png", "atlas_hero_a_ms.png",
        "atlas_hero_a_emissive.png", "atlas_hero_a_normal.png",
    ]:
        src = TEX_SRC / fn
        if src.exists():
            shutil.copy2(src, TEX_OUT / fn)

    export_character("RIG_Template", "CHR_Template", MODELS_OUT / "Characters" / "chr_template.fbx")
    export_character("RIG_Hero_A", "CHR_Hero_A", MODELS_OUT / "Characters" / "chr_hero_a.fbx")

    groups = {
        "Track": [
            "Track_Straight", "Track_Turn_Left", "Track_Turn_Right",
            "Track_Ramp_Up", "Track_Ramp_Down", "Track_Jump_Pad",
        ],
        "Obstacles": [
            "OBS_Barrier_Low", "OBS_Barrier_High", "OBS_Wall_Full",
            "OBS_Train_Short", "OBS_Train_Long", "OBS_Spikes", "OBS_Saw",
        ],
        "Pickups": [
            "PU_Coin", "PU_Magnet", "PU_Jetpack", "PU_ScoreMultiplier",
        ],
        "Environment": [
            "ENV_Prop_Streetlight", "ENV_Prop_Tree", "ENV_Prop_Building_A",
            "ENV_Prop_Building_B", "ENV_Prop_Tunnel", "ENV_Prop_Bench",
            "ENV_Prop_Billboard", "ENV_Prop_Planter",
        ],
        "FX": [
            "FX_Coin_Sparkle", "FX_Dust_Puff",
        ],
    }
    for folder, names in groups.items():
        for name in names:
            export_static(name, folder)

    # Also build packed metallic-smoothness PNG for Unity URP/Lit (RGB=Metallic, A=Smoothness=1-Roughness!)
    print("FBX export complete.")


if __name__ == "__main__":
    main()
