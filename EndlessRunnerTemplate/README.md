# Endless Runner Template — Blender Assets & glTF Exports

Universal, mobile-ready 3D asset template built procedurally in **Blender 5.3.1** and exported to **glTF 2.0 (`.glb`)** for **Godot 4** (or Unity).

Switching only the main character model (`.glb`) and optional atlas/theme preset creates a brand-new endless runner game while reusing the entire skeleton, 11-clip animation set, track, obstacles, pickups, FX, and environment props.

---

## Directory Layout

```text
EndlessRunnerTemplate/
├── blender/
│   ├── EndlessRunner_Template.blend        # Master scene (6 collections, packed textures)
│   ├── textures/
│   │   ├── atlas_template.png              # 4096x4096 shared albedo atlas (City Sprint)
│   │   ├── atlas_template_orm.png          # 1024x1024 ORM (R=AO, G=Roughness, B=Metallic)
│   │   ├── atlas_template_emissive.png     # 1024x1024 Emissive map
│   │   ├── atlas_hero_a.png                # 4096x4096 Cyber Neon reskin atlas (same UVs!)
│   │   ├── atlas_hero_a_orm.png
│   │   ├── atlas_hero_a_emissive.png
│   │   └── atlas_uv_map.json               # Normalized UV tile rects
│   ├── scripts/
│   │   ├── build_atlas.py                  # Procedural 4K atlas generator (Pillow + NumPy)
│   │   ├── build_template.py               # Builds EndlessRunner_Template.blend
│   │   ├── export_glb.py                   # Exports all 29 .glb files
│   │   ├── verify_glb.py                   # Validates glTF headers, bones, anims, bounds, sizes
│   │   └── render_previews.py              # Renders 8 EEVEE preview sheets
│   └── previews/                           # Rendered visual QA screenshots
├── exports/
│   ├── assets/models/
│   │   ├── characters/   (2 GLBs: chr_template, chr_hero_a)
│   │   ├── track/        (6 GLBs: straight, turn_left, turn_right, ramp_up, ramp_down, jump_pad)
│   │   ├── obstacles/    (7 GLBs: barrier_low, barrier_high, wall_full, train_short, train_long, spikes, saw)
│   │   ├── pickups/      (4 GLBs: coin, magnet, jetpack, score_multiplier)
│   │   ├── environment/  (8 GLBs: streetlight, tree, building_a, building_b, tunnel, bench, billboard, planter)
│   │   └── fx/           (2 GLBs: coin_sparkle, dust_puff)
│   └── themes/
│       ├── asset_manifest.json             # Auto-generated contract report (all 29 GLBs)
│       ├── characters_catalog.json         # CharacterDef entries (template + hero_a)
│       ├── theme_default.json              # ThemeDef preset: City Sprint
│       ├── theme_hero_a.json               # ThemeDef preset: Neon Vanguard
│       ├── config_default.json             # GameConfig preset: default feel
│       └── config_hero_a.json              # GameConfig preset: snappier cyber feel
└── README.md
```

---

## Coordinate System Note (Blender → glTF → Godot 4)

Standard Blender glTF 2.0 export (`+Y Up`) transforms coordinates as:

`(X, Y, Z)_Blender  →  (X, Z, -Y)_glTF/Godot`

To ensure every exported `.glb` drops directly into **Godot 4** facing **`-Z` (Godot forward)** with **no 180° flip hacks** and preserves left/right chirality:

- **Forward in Blender:** `+Y`  →  **Forward in glTF / Godot 4:** `-Z`
- **Up in Blender:** `+Z`  →  **Up in glTF / Godot 4:** `+Y`
- **Left / Right:** `-X` (`.L`) / `+X` (`.R`) in both Blender and Godot 4
- **Character origin:** `(0, 0, 0)` centered between feet (`minY = 0.000 m`)
- **Track module length:** `20.0 m` from `Y = 0..20` in Blender (`Z = 0..-20` in glTF/Godot)
- **3 lanes:** width `2.0 m` each, lane centers at **`X = -2.0, 0.0, +2.0`**

> Note: If you view a character in Blender using Numpad 1 (`Front Ortho`, looking along `+Y`), you will see its back — press `Ctrl+Numpad 1` for its face. In Godot 4 with the camera at `(0, 5, 8)` looking toward `-Z`, the player naturally runs away down the track.

---

## Asset Contract

### Skeleton (`RIG_Template` / `RIG_Hero_A`) — 21 exact bones
- **Spine:** `Hips`, `Spine`, `Chest`, `Neck`, `Head`
- **Left Arm (`-X`):** `Shoulder.L`, `UpperArm.L`, `Forearm.L`, `Hand.L`
- **Right Arm (`+X`):** `Shoulder.R`, `UpperArm.R`, `Forearm.R`, `Hand.R`
- **Left Leg (`-X`):** `Thigh.L`, `Shin.L`, `Foot.L`, `Toe.L`
- **Right Leg (`+X`):** `Thigh.R`, `Shin.R`, `Foot.R`, `Toe.R`

### Animation Set (30 fps, in-place — no root motion)
| Action Name | Duration | Loop | Notes |
|---|---:|---|---|
| `Idle` | `2.0 s` | Yes | Calm breathing & subtle weight shift |
| `Run` | `0.6 s` | Yes | 2-step in-place sprint cycle |
| `Jump_Start` | `0.4 s` | No | Crouch anticipation → launch |
| `Jump_Air` | `0.6 s` | Yes | Airborne tuck (also used for Jetpack) |
| `Jump_Land` | `0.3 s` | No | Impact absorption → recovery |
| `Slide_Start` | `0.3 s` | No | Fast drop into low slide |
| `Slide_Loop` | `0.6 s` | Yes | Low parkour slide (clears `1.06 m` `OBS_Barrier_Low` opening) |
| `Slide_End` | `0.3 s` | No | Push-off back to run |
| `Double_Jump` | `0.6 s` | No | Mid-air tucked 360° forward flip |
| `Hit` | `0.5 s` | No | Stumble / recoil |
| `Death` | `1.0 s` | No | Knockback collapse onto `Y >= 0` |

### Characters Summary (verified via `verify_glb.py`)
| GLB | Tris | Bones | Anims | Materials | Height (glTF Y) | Size |
|---|---:|---:|---:|---:|---:|---:|
| `chr_template.glb` | 13,164 | 21 | 11 | 1 | 1.767 m | 6.63 MB |
| `chr_hero_a.glb` | 12,328 | 21 | 11 | 1 | 1.813 m | 6.58 MB |

---

## Asset Notes

- **Single 4K shared atlas** (`atlas_template.png` / `atlas_hero_a.png`) uses **1 material per object** for minimal mobile draw calls:
  - Left strip (`u = 0.0..0.375`): seamless 3-lane 20 m road deck with alternating curbs, dashed dividers at `X = ±1.0`, solid edges, and forward chevrons.
  - Right tiles (`u = 0.375..1.0`): jump pad, hazard stripes, concrete, barrier slats, train paneling/front/windows/roof, character swatches, pickups, buildings, tunnel, foliage, wood, billboard, FX.
- **Track exits (glTF coords, entry at `(0, 0, 0)` facing `-Z`):**
  - `track_straight`, `track_jump_pad`: exit `(0, 0, -20)`
  - `track_ramp_up`: exit `(0, +3.0, -20)` (cosine slope)
  - `track_ramp_down`: entry `(0, +3.0, 0)` → exit `(0, 0, -20)`
  - `track_turn_left`: 90° arc (`R = 14 m`), exit `(-14, 0, -14)` facing `-X`
  - `track_turn_right`: 90° arc (`R = 14 m`), exit `(+14, 0, -14)` facing `+X`
- **Obstacle gameplay clearance:**
  - `obs_barrier_low`: slide-under clearance `0..1.06 m`, striped beam `1.06..1.86 m`
  - `obs_barrier_high`: run-under clearance `0..1.85 m`, suspended hazard sign `1.85..3.15 m`
  - `obs_wall_full`: full lane block (`1.96 m` wide × `3.03 m` tall) — switch lane
  - `obs_train_short` / `obs_train_long`: `10 m` / `20 m` long, jumpable roof at `~2.83 m`
  - `obs_spikes`: `0.74 m` tall — jump
  - `obs_saw`: `1.185 m` tall (bottom teeth clear ground) — jump
- **Texture size tip for mobile APKs:** Each `.glb` embeds the full lossless 4096×4096 PNG (~5.8 MB). When importing into Godot 4 or Unity, the engine automatically compresses textures to VRAM formats (ETC2/ASTC/BC). For smaller raw APK downloads, re-save the atlas PNGs at 2048×2048 or WebP before re-running `build_template.py` + `export_glb.py`.

---

## Rebuilding Everything

Requirements: **Blender 5.3+**, **Python 3** with `Pillow` and `NumPy`.

```powershell
$root = "C:\Users\ABC\.gemini\antigravity\scratch\EndlessRunnerTemplate\blender"
python "$root\scripts\build_atlas.py"
& "D:\Blender\blender.exe" --background --python "$root\scripts\build_template.py"
& "D:\Blender\blender.exe" --background "$root\EndlessRunner_Template.blend" --python "$root\scripts\export_glb.py"
python "$root\scripts\verify_glb.py"
& "D:\Blender\blender.exe" --background "$root\EndlessRunner_Template.blend" --python "$root\scripts\render_previews.py"
```

---

## Adding a New Reskin Game

1. Duplicate `HERO_A_PALETTE` in `blender/scripts/build_atlas.py` with a new color theme (same UV layout).
2. Model your new character mesh using the exact 21-bone skeleton (`RIG_Template`) and assign all 11 Actions (or copy `build_chr_hero_a` in `build_template.py`).
3. Export to `exports/assets/models/characters/chr_<name>.glb` and run `verify_glb.py` to confirm `0 errors`.
4. Add entries to `exports/themes/characters_catalog.json`, create `theme_<name>.json` and `config_<name>.json`.
5. When dropping into Godot 4, copy `exports/assets/models/` directly into `res://assets/models/`.
