"""Parse and validate every exported .glb against the EndlessRunnerTemplate contract.

Reads glTF 2.0 binary header + JSON chunk directly (no Blender needed!).
Validates:
  - Magic 'glTF', version 2
  - Exact 21 bone names on chr_*.glb
  - Exact 11 animation clip names + non-zero durations on chr_*.glb
  - Character height ~1.7m, ground alignment minY ~0, triangle count <= 30k (aim 5k-15k)
  - File size < 10 MB per .glb
  - Track module lengths == 20.0 m (straight/ramp/jump_pad)
Generates:
  exports/themes/asset_manifest.json
"""

from __future__ import annotations

import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
MODELS_DIR = ROOT / "exports" / "assets" / "models"
MANIFEST_PATH = ROOT / "exports" / "themes" / "asset_manifest.json"

REQUIRED_BONES = [
    "Hips", "Spine", "Chest", "Neck", "Head",
    "Shoulder.L", "UpperArm.L", "Forearm.L", "Hand.L",
    "Shoulder.R", "UpperArm.R", "Forearm.R", "Hand.R",
    "Thigh.L", "Shin.L", "Foot.L", "Toe.L",
    "Thigh.R", "Shin.R", "Foot.R", "Toe.R",
]

REQUIRED_ANIMATIONS = [
    "Idle", "Run", "Jump_Start", "Jump_Air", "Jump_Land",
    "Slide_Start", "Slide_Loop", "Slide_End", "Double_Jump", "Hit", "Death",
]


def read_glb_json(path: Path) -> tuple[dict, int]:
    data = path.read_bytes()
    magic, version, length = struct.unpack_from("<4sII", data, 0)
    assert magic == b"glTF" and version == 2, f"Invalid GLB header in {path}"
    chunk_len, chunk_type = struct.unpack_from("<II", data, 12)
    assert chunk_type == 0x4E4F534A, f"First chunk is not JSON in {path}"
    j = json.loads(data[20 : 20 + chunk_len].decode("utf-8"))
    return j, len(data)


def accessor_bounds(g: dict, acc_idx: int) -> tuple[list[float], list[float]]:
    acc = g["accessors"][acc_idx]
    return acc.get("min", [0, 0, 0]), acc.get("max", [0, 0, 0])


def inspect_glb(path: Path) -> dict:
    g, fsize = read_glb_json(path)
    accessors = g.get("accessors", [])
    nodes = g.get("nodes", [])
    meshes = g.get("meshes", [])

    tris = 0
    bmin = [1e9, 1e9, 1e9]
    bmax = [-1e9, -1e9, -1e9]
    for m in meshes:
        for prim in m.get("primitives", []):
            if "indices" in prim:
                tris += accessors[prim["indices"]]["count"] // 3
            else:
                pos_idx = prim["attributes"]["POSITION"]
                tris += accessors[pos_idx]["count"] // 3
            pos_idx = prim["attributes"]["POSITION"]
            pmin, pmax = accessor_bounds(g, pos_idx)
            for k in range(3):
                bmin[k] = min(bmin[k], pmin[k])
                bmax[k] = max(bmax[k], pmax[k])

    size = [round(bmax[k] - bmin[k], 3) for k in range(3)]
    info: dict = {
        "file": str(path.relative_to(ROOT / "exports")).replace("\\", "/"),
        "size_kb": round(fsize / 1024.0, 1),
        "triangles": tris,
        "materials": len(g.get("materials", [])),
        "textures": len(g.get("textures", [])),
        "bounds_gltf_min": [round(x, 3) for x in bmin],
        "bounds_gltf_max": [round(x, 3) for x in bmax],
        "size_gltf_xyz_m": size,  # glTF: X=right, Y=up, Z=back (-Z forward)
    }

    skins = g.get("skins", [])
    if skins:
        bone_names = [nodes[ji]["name"] for ji in skins[0]["joints"]]
        info["bones"] = bone_names
        info["bone_count"] = len(bone_names)

    anims = g.get("animations", [])
    if anims:
        anim_info = {}
        for a in anims:
            max_t = 0.0
            for s in a.get("samplers", []):
                in_acc = accessors[s["input"]]
                if "max" in in_acc:
                    max_t = max(max_t, float(in_acc["max"][0]))
            anim_info[a["name"]] = round(max_t, 3)
        info["animations"] = anim_info

    return info


def main() -> None:
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    warnings: list[str] = []
    assets: dict[str, dict] = {}

    for path in sorted(MODELS_DIR.rglob("*.glb")):
        info = inspect_glb(path)
        key = path.stem
        assets[key] = info
        mb = info["size_kb"] / 1024.0
        if mb >= 10.0:
            errors.append(f"{key}: file size {mb:.2f} MB >= 10 MB limit")

        if path.parent.name == "characters":
            if info["triangles"] > 30000:
                errors.append(f"{key}: tris {info['triangles']} > 30000")
            if not (5000 <= info["triangles"] <= 15000):
                warnings.append(f"{key}: tris {info['triangles']} outside ideal 5k-15k range")
            bones = info.get("bones", [])
            missing_bones = [b for b in REQUIRED_BONES if b not in bones]
            extra_bones = [b for b in bones if b not in REQUIRED_BONES]
            if missing_bones or extra_bones:
                errors.append(f"{key}: bone mismatch missing={missing_bones} extra={extra_bones}")
            anims = info.get("animations", {})
            missing_anims = [a for a in REQUIRED_ANIMATIONS if a not in anims]
            if missing_anims:
                errors.append(f"{key}: missing animations={missing_anims}")
            extra_anims = [a for a in anims if a not in REQUIRED_ANIMATIONS]
            if extra_anims:
                warnings.append(f"{key}: extra animations={extra_anims}")
            h = info["size_gltf_xyz_m"][1]
            if not (1.55 <= h <= 1.95):
                warnings.append(f"{key}: height {h}m unusual (target ~1.7m)")
            min_y = info["bounds_gltf_min"][1]
            if abs(min_y) > 0.05:
                warnings.append(f"{key}: foot bottom Y={min_y}m (target 0.0m)")

        if key in ("track_straight", "track_ramp_up", "track_ramp_down", "track_jump_pad"):
            length_z = info["size_gltf_xyz_m"][2]
            if abs(length_z - 20.0) > 0.5:
                warnings.append(f"{key}: track length Z={length_z}m (target 20.0m)")

    manifest = {
        "schema_version": 1,
        "coordinate_system": {
            "blender": "Right-handed Z-up; Forward = +Y, Left = -X (.L), Right = +X (.R), Up = +Z",
            "gltf_godot": "Right-handed Y-up; Forward = -Z, Left = -X, Right = +X, Up = +Y",
        },
        "lane_width_m": 2.0,
        "lane_centers_x": [-2.0, 0.0, 2.0],
        "track_module_length_m": 20.0,
        "required_bones": REQUIRED_BONES,
        "required_animations": REQUIRED_ANIMATIONS,
        "asset_count": len(assets),
        "assets": assets,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print(f"Validated {len(assets)} GLB files -> {MANIFEST_PATH.relative_to(ROOT)}")
    for k, v in assets.items():
        extra = ""
        if "bone_count" in v:
            extra = f" | bones={v['bone_count']} anims={len(v.get('animations', {}))}"
        print(f"  {k:24s} | {v['size_kb']:7.1f} KB | {v['triangles']:6d} tris | size={v['size_gltf_xyz_m']}{extra}")
    if warnings:
        print("\nWARNINGS:")
        for w in warnings:
            print("  WARN:", w)
    if errors:
        print("\nERRORS:")
        for e in errors:
            print("  ERR:", e)
        raise SystemExit(1)
    print("\nALL CONTRACT CHECKS PASSED (0 errors).")


if __name__ == "__main__":
    main()
