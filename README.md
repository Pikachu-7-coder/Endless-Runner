# Endless Runner

A 3D endless runner game built in **Unity 6000.6.12f1** (URP), together with its procedural **Blender 5.3.1** asset template and glTF 2.0 exports.

## Repository layout

```
.
├── Assets/                    Unity game assets (scripts, scenes, models, materials, shaders, textures, settings)
├── Packages/                  Unity package manifest & lock file
├── ProjectSettings/           Unity project configuration
├── .gitignore                 Unity .gitignore
└── EndlessRunnerTemplate/     Blender source files, textures, scripts, previews, and 29 .glb exports
    └── README.md              Full template documentation, coordinate system, and asset catalog
```

## Opening the Unity project

1. Open this repository root in **Unity 6000.6.12f1** (or newer 6000.6.x).
2. Let Unity import packages and regenerate `Library/` (ignored by Git).
3. Open the main scene under `Assets/Scenes/`.

Generated folders (`Library/`, `Temp/`, `Logs/`, `Builds/`, `UserSettings/`, `AgentScripts/`, `Assets/Captures/`) and IDE files are gitignored.

## Asset template

`EndlessRunnerTemplate/` contains the master `.blend` scene, procedural atlas/export scripts, rendered previews, and the exported `.glb` models plus theme/character/config manifests. See [`EndlessRunnerTemplate/README.md`](EndlessRunnerTemplate/README.md) for the full directory layout, coordinate conventions, and how to reskin the runner by swapping a character model and theme preset.
