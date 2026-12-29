---
name: cohors-component-pipeline
description: Decompose a Cohors building/vehicle/large prop into documented components, decide scale/pivot/detail questions with the fixed decision rules (never ask the user), then reference, model, validate and script-assemble the parts with a shared library. Use before any new 3D model of a building, vehicle or large prop.
---

# Cohors component pipeline

Source of truth: `website/content/asset-production/component-pipeline.mdx` (stages, decision rules R-01..R-11, tool matrix, component gate, naming). Worked example: `website/content/asset-production/buildings/orc-buildings/o-cln-bld-04-components.mdx`.

## Rules for the agent

1. Do not model before stages 1-5 are done (analyse, decompose, hierarchy, scale, reuse).
2. Do not hand design/3D questions to the user. Apply R-01..R-11. For a new kind of question: decide, test or benchmark, log it in the asset page's decision table, and add a rule to the playbook.
3. Mark every unmeasured size *estimate*. Never present invented measurements as fact.
4. Quick scale benchmark (R-03): put unit-height cylinders (Human 1.8 m, Orc Builder 2.1 m, Warrior 2.3 m) next to any proportion mesh. Render the gameplay camera (50 deg pitch, 30 m, 50 mm) and a close 3/4 view at vertical x1.0/1.25/1.5.
5. Split the hero first (R-12): add boxes to `<asset>/components/crops.toml` (hero crop per component + `extra` crops from con01/ort01/CAD), run `art-production/blender/split_hero.py <components-dir>`, check `_contact.png`. Then queue component sheets (`components/refs/run.sh`) in the single chat. Models stay *draft* until a part has an orthographic reference.
6. Library first: reuse `LIB-*` parts; new shared parts get parameters and go to `art-production/library/<faction>/`.
7. Hardware: ROCm only (no spconv/flash-attn/nvdiffrast/tiny-cuda-nn); flatpak Blender bakes on CPU; follow the resource guards.
8. Library generators live in `art-production/blender/library/` (`common.lathe`, `preview.views`, `sheet.py` for ref-vs-model sheets). Compare every pass visually against the crops before moving on.
9. Textures: `python3 art-production/blender/library/make_textures.py` (system python) builds the tileable set from the material board; `library.texture.apply(obj)` gives UVs and materials. Run meshqa with `limits={"uv_out": 1.0}`.
10. Assembly: `components.toml` per asset plus `buildings/<id>_assembly.py` (`build()`, `qa()`, `export_glb()`). Measure placements through the solved hero camera (`library.herogate`: `camera(cam_json, z_offset)`, `ground_point`, `iou(collection, mask, zscale=1/s)`). Iterate on the overlay (red = only in the hero, blue = only in the model).
11. After changing docs, run the website typecheck and build. Never mark anything approved without review.
