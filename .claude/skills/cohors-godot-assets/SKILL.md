---
name: cohors-godot-assets
description: Bring Cohors Blender/GLB assets into the Godot 4.8 .NET game (glTF import conventions, axes, scale, materials, emission, team colour, LOD/collision expectations) and write Godot shading-language shaders for RTS presentation. Use when preparing assets for godot/ or writing .gdshader files. Checks the real godot/ tree first.
---

# Cohors → Godot 4.8 assets

## First

`godot/` may still be planning-only. Inspect it before assuming a project, folders, build or test
commands (AGENTS.md). Don't invent C# structure. Keep presentation (meshes, shaders, VFX) outside the
authoritative simulation state.

## Axes, scale, pivot

- Blender kit convention: metres, Z up, **front faces -Y**, pivot at the footprint centre on the ground.
- The glTF exporter converts to Y up, so Blender -Y becomes glTF **+Z**. That matches Godot 4's `Vector3.MODEL_FRONT`
  (+Z), so imported buildings and units face model-front with no rotation. Don't add fix-up rotations.
- Footprint = pad size in metres. Keep pads thin (≤ 5 cm) so units don't clip.

## Import

- Use GLB (one file, embedded textures). Kit buildings export one material:
  - base colour (sRGB);
  - ORM (R = occlusion, G = roughness, B = metallic; linear);
  - emission (sRGB, strength about 1.6).
- In the Godot import dock: generate LODs on, shadow meshes on, light baking "Static Lightmaps" only if
  the map uses lightmaps. Collision: a simple box/convex from the pad footprint, never trimesh on detail
  geometry (see the `collision-proxy` and `godot-export` skills).
- Keep source GLBs under `art-production/` (candidates) and `assets/` (approved after review). Godot imports
  approved copies only.

## Shaders (Godot shading language, not GLSL)

- Team colour: put a mask in an unused channel, or as a second texture; mix in `fragment()`:
  `ALBEDO = mix(base.rgb, base.rgb * team_color.rgb, mask);`.
- Emissive windows: `EMISSION = emit.rgb * emission_energy;`. Drive any blinking from a per-instance uniform,
  never by animating a shared material.
- Construction/fog of war: dissolve with `ALPHA_SCISSOR_THRESHOLD` or a height cut (`discard` above
  `build_progress * height`).
- Check current syntax with Context7 (`ctx7 library godot`) before writing new shader features.
