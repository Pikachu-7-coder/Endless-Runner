"""Export every asset from EndlessRunner_Template.blend to glTF 2.0 (.glb).

Outputs under exports/assets/models/:
  characters/chr_template.glb, chr_hero_a.glb
  track/track_straight.glb, track_turn_left.glb, track_turn_right.glb,
        track_ramp_up.glb, track_ramp_down.glb, track_jump_pad.glb
  obstacles/obs_barrier_low.glb, obs_barrier_high.glb, obs_wall_full.glb,
            obs_train_short.glb, obs_train_long.glb, obs_spikes.glb, obs_saw.glb
  pickups/pu_coin.glb, pu_magnet.glb, pu_jetpack.glb, pu_score_multiplier.glb
  environment/env_prop_streetlight.glb, env_prop_tree.glb, env_prop_building_a.glb,
              env_prop_building_b.glb, env_prop_tunnel.glb, env_prop_bench.glb,
              env_prop_billboard.glb, env_prop_planter.glb
  fx/fx_coin_sparkle.glb, fx_dust_puff.glb

Run:
  blender --background EndlessRunner_Template.blend --python scripts/export_glb.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parent.parent.parent
EXPORT_BASE = ROOT / "exports" / "assets" / "models"


def snake_filename(obj_name: str) -> str:
    """Convert Blender object name to spec snake_case .glb filename."""
    mapping = {
        "CHR_Template": "chr_template.glb",
        "CHR_Hero_A": "chr_hero_a.glb",
        "Track_Straight": "track_straight.glb",
        "Track_Turn_Left": "track_turn_left.glb",
        "Track_Turn_Right": "track_turn_right.glb",
        "Track_Ramp_Up": "track_ramp_up.glb",
        "Track_Ramp_Down": "track_ramp_down.glb",
        "Track_Jump_Pad": "track_jump_pad.glb",
        "OBS_Barrier_Low": "obs_barrier_low.glb",
        "OBS_Barrier_High": "obs_barrier_high.glb",
        "OBS_Wall_Full": "obs_wall_full.glb",
        "OBS_Train_Short": "obs_train_short.glb",
        "OBS_Train_Long": "obs_train_long.glb",
        "OBS_Spikes": "obs_spikes.glb",
        "OBS_Saw": "obs_saw.glb",
        "PU_Coin": "pu_coin.glb",
        "PU_Magnet": "pu_magnet.glb",
        "PU_Jetpack": "pu_jetpack.glb",
        "PU_ScoreMultiplier": "pu_score_multiplier.glb",
        "ENV_Prop_Streetlight": "env_prop_streetlight.glb",
        "ENV_Prop_Tree": "env_prop_tree.glb",
        "ENV_Prop_Building_A": "env_prop_building_a.glb",
        "ENV_Prop_Building_B": "env_prop_building_b.glb",
        "ENV_Prop_Tunnel": "env_prop_tunnel.glb",
        "ENV_Prop_Bench": "env_prop_bench.glb",
        "ENV_Prop_Billboard": "env_prop_billboard.glb",
        "ENV_Prop_Planter": "env_prop_planter.glb",
        "FX_Coin_Sparkle": "fx_coin_sparkle.glb",
        "FX_Dust_Puff": "fx_dust_puff.glb",
    }
    if obj_name in mapping:
        return mapping[obj_name]
    return obj_name.lower() + ".glb"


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

    # Clear active action temporarily so NLA tracks export cleanly as 11 named clips
    ad = arm.animation_data
    saved_action = ad.action
    saved_slot = ad.action_slot
    ad.action = None
    saved_mutes = [(tr, tr.mute) for tr in ad.nla_tracks]
    for tr, _ in saved_mutes:
        tr.mute = False

    select_only([arm, mesh])
    bpy.ops.export_scene.gltf(
        filepath=str(out_path),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=False,  # Keep Armature modifier live!
        export_skins=True,
        export_all_influences=False,
        export_def_bones=False,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_animations=True,
        export_animation_mode="NLA_TRACKS",
        export_nla_strips=True,
        export_anim_slide_to_zero=True,
        export_optimize_animation_size=False,
        export_optimize_animation_keep_anim_armature=True,
        export_bake_animation=True,
        export_force_sampling=True,
        export_frame_range=False,
    )

    # Restore state
    for tr, m in saved_mutes:
        tr.mute = m
    ad.action = saved_action
    ad.action_slot = saved_slot
    arm.location = saved_loc
    print(f"  Exported character: {out_path.relative_to(ROOT)} ({out_path.stat().st_size / 1024:.1f} KB)")


def export_static(obj_name: str, subfolder: str) -> None:
    obj = bpy.data.objects[obj_name]
    out_path = EXPORT_BASE / subfolder / snake_filename(obj_name)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    saved_loc = obj.location.copy()
    obj.location = (0.0, 0.0, 0.0)
    select_only([obj])

    bpy.ops.export_scene.gltf(
        filepath=str(out_path),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_animations=False,
    )
    obj.location = saved_loc
    print(f"  Exported static:    {out_path.relative_to(ROOT)} ({out_path.stat().st_size / 1024:.1f} KB)")


def main() -> None:
    print("Exporting glTF 2.0 (.glb) assets...")

    export_character("RIG_Template", "CHR_Template", EXPORT_BASE / "characters" / "chr_template.glb")
    export_character("RIG_Hero_A", "CHR_Hero_A", EXPORT_BASE / "characters" / "chr_hero_a.glb")

    groups = {
        "track": [
            "Track_Straight", "Track_Turn_Left", "Track_Turn_Right",
            "Track_Ramp_Up", "Track_Ramp_Down", "Track_Jump_Pad",
        ],
        "obstacles": [
            "OBS_Barrier_Low", "OBS_Barrier_High", "OBS_Wall_Full",
            "OBS_Train_Short", "OBS_Train_Long", "OBS_Spikes", "OBS_Saw",
        ],
        "pickups": [
            "PU_Coin", "PU_Magnet", "PU_Jetpack", "PU_ScoreMultiplier",
        ],
        "environment": [
            "ENV_Prop_Streetlight", "ENV_Prop_Tree", "ENV_Prop_Building_A",
            "ENV_Prop_Building_B", "ENV_Prop_Tunnel", "ENV_Prop_Bench",
            "ENV_Prop_Billboard", "ENV_Prop_Planter",
        ],
        "fx": [
            "FX_Coin_Sparkle", "FX_Dust_Puff",
        ],
    }

    for folder, names in groups.items():
        for name in names:
            export_static(name, folder)

    print("All GLB exports complete.")


if __name__ == "__main__":
    main()
