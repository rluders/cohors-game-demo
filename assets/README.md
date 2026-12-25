# Cohors Game Demo — Asset Library

This directory is the canonical source location for project-owned and approved third-party production assets. The documentation website describes, indexes and embeds selected assets; it is not a second source of truth.

## Directory contract

```text
assets/
  references/       # Reference packs, moodboards, research captures and attribution
  concepts/         # Approved 2D concepts, orthographic sheets and paintovers
  textures/         # Source texture sets and material libraries
  materials/        # Engine-ready material definitions and shader resources
  models/           # 3D source and interchange files (.blend, .fbx, .glb)
  audio/sfx/        # Sound effects
  audio/music/      # Music and ambience
  audio/voice/      # Voice and dialogue
  animation/        # Rigs, animation clips and motion references
  vfx/              # VFX source files, flipbooks and simulation exports
  diagrams/         # Architecture, gameplay, flow, map and technical diagrams
  ui/               # Icons, HUD elements, cursors and interface art
  previews/         # Web-friendly previews used by documentation
  manifests/        # Machine-readable asset records and provenance metadata
```

Keep working files in `art-production/` until reviewed. Move or export approved deliverables into the appropriate `assets/` category. Do not commit caches, temporary renders, model checkpoints or generated intermediates unless a brief explicitly requires them.

## Naming and identity

- Every planned deliverable has a stable asset ID from its brief (for example `ENV-RB-01` or `H-DOM-UNIT-04`).
- Use `<asset-id>_<role>_<variant>_<version>.<ext>`, lowercase consistently.
- Keep source and export distinguishable: `*_source.blend`, `*_game.glb`, `*_preview.webp`.
- Texture sets use the same asset ID and explicit channel suffixes (`_basecolor`, `_normal`, `_orm`, `_emissive`).
- Audio names identify event/usage and variation (for example `SFX_UI_select_01.wav`).
- Do not overwrite approved files silently; increment the version or update the manifest.

## Documentation previews

The website serves files from `website/public/`. Place a web-optimized copy under `website/public/assets/previews/<asset-id>/` and reference it with an absolute site path such as `/assets/previews/ENV-RB-01/terrain-kit_preview.webp`. The preview is derivative only; the canonical source remains under this `assets/` tree. Record both paths in the asset manifest.

Never create a preview copy before a real asset exists. A documented pending slot is preferable to a fake image.

## Provenance and rights

Every non-original asset must record creator, source URL, license, attribution requirements, date acquired and permitted modifications in a sidecar manifest. The root MIT license does not automatically apply to third-party content. Do not add assets whose license or redistribution rights are unclear.

Git does not track empty directories. Add a README or a real manifest when a category is first used. Do not add fake binaries or zero-byte images to represent missing work. Missing deliverables belong in the documentation asset registry and per-asset slot tables.

## License

Assets here are licensed under CC BY 4.0 ([LICENSE-ASSETS.md](../LICENSE-ASSETS.md)) unless a notice next to a file or folder says otherwise. Third-party material keeps its own license; record it in the asset manifest and a folder notice.
