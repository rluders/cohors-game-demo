# Assessment and measurements

State of December 2026, on an RX 7900 XTX (24 GB, ROCm), Ryzen 9 5900X, 64 GB RAM, Fedora 43. How to use the factory is in [README.md](README.md).

## What was reused

| Part | Used for |
|---|---|
| Review board: items, verdicts, history, file serving | Every verdict, the only place where they are stored |
| `comfyui/scripts/image_to_3d.py` | Building the generation prompt |
| The installed ComfyUI with TRELLIS.2, Pixal3D and BiRefNet | Generation and masks; nothing was installed or changed |
| `godot/game/entities/visual_registry.gd`, `tools/preview_assets.py` | Finding and previewing models in the game |

## Measured

| | Peak or time |
|---|---|
| One candidate | about 3.5 minutes |
| VRAM during generation | 18.6 GB |
| RAM during generation | 59.4 GB of 64 |
| GPU, CPU temperature | 96 °C, 91 °C |

Close programs with many 3D pages before generating: 16 GB of VRAM must be free.

## Findings

- **Texture detail.** The generated texture is much softer than the pictures. For characters and vehicles the turnaround views are therefore painted onto the model, aligned locally and rejected where shape and picture disagree. About 61% of the orc's and 44% of the tank's texture comes from the pictures. The shading in the pictures is part of the colour. Buildings keep the generated texture, because one hero picture would leave ghosts on the other sides (R-19).
- **Blender from Fedora's Flatpak** cannot load its own OCIO 2.5 profile and turns colour management off. Textures came out washed out. The bake no longer depends on it, but the version from Flathub is recommended.
- **Godot 4.8 cannot read a JPEG with a colour profile**, which a correctly working Blender writes. The export removes it.
- **QuadriFlow** loses thin parts of generated meshes. The orc uses the triangle fallback.

## Many units on the screen

Goal: 10,000 units in a match, 2,000 to 6,000 of them visible. Measured with `godot/tools/crowd_bench.gd`: Warriors only, 1080p, 60 m zoom, sun shadows, no game logic.

| Drawing | 2,000 units | 6,000 units |
|---|---|---|
| One scene and skeleton for each unit, as the game does now | 29 per second | not measured |
| Instances with baked animation, whole mesh | 83 per second | 24 per second |
| The same, mesh chosen by zoom, lighter shadows | 218 per second | 60 per second |

Decision: the 36,000 triangle model and its 4096 px textures stay. The camera is orthographic, so all units have the same size on the screen and the zoom alone chooses the mesh: 36,000 triangles at 18 m, 18,000 at 38 m, 9,000 at 60 m. Compared with a picture of four times the size, the lighter meshes are off by 0.75 at 60 m where the whole mesh is off by 0.72 (mean of 255). The game does not draw units this way yet.

## Open decisions

- **Instanced units in the game.** `UnitAnimator` plays skeletons. Blending between clips, team colours and several unit types are not in the benchmark.

- **Clean loops** at shoulders, elbows and knees need a manual pass or another tool.
- **Turret and wheels** need separate parts before they can move.
