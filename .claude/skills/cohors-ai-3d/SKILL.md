---
name: cohors-ai-3d
description: Run the local ComfyUI image-to-3D pipeline for Cohors on an AMD ROCm GPU with resource guards. Buildings use hero camera solve (camsolve.py), single-image Pixal3D from the hero (solid seed 7 + UDF seed 123 candidates), baked in ComfyUI at the footprint budget, then blender/ai_produce.produce_lp, candidate comparison by eye and review_sheet.py (R-18..R-23). TRELLIS.2 for organic parts and characters; parts.py for detachable parts.
---

# Cohors AI 3D (ComfyUI)

## Machine and guards

- ComfyUI at `127.0.0.1:8188`, AMD GPU with 24 GB VRAM via ROCm (no CUDA: reject CUDA-only nodes such as
  tiny-cuda-nn, nvdiffrast-cuda or flash-attn).
- Guards before every heavy job: CPU < 89 °C (one CCD idles near 88 °C), GPU < 85 °C, ≥ 12 GB RAM free
  (16 GB to load a model), ≥ 40 GB disk free. The total model budget is 60 GB. Stop only the processes you
  started. VMs and other people's benchmarks come first: when they need the machine, run nothing heavy.

## Buildings (R-18 to R-23, current method)

```bash
# 0. hero camera (once per hero image; pad = footprint side in metres); old solves -> <cache>/old/
python3 art-production/blender/camsolve.py --hero <hero01.png> --pad 6.0 \
    --out ~/.cache/cohors-look/<id>/cam.json --debug ~/.cache/cohors-look/<id>/cam_debug.png
python3 -c "import sys;sys.path.insert(0,'art-production/blender');import blueprint;\
blueprint.hero_mask('<hero01.png>','$HOME/.cache/cohors-look/<id>/hero_mask.npy')"
# 1. two candidates (face budget defaults to the footprint budget from the stat baseline)
python3 art-production/comfyui/scripts/image_to_3d.py <ID> --pixal --image <hero01.png> --remesh solid --seed 7 --force
python3 art-production/comfyui/scripts/image_to_3d.py <ID> --pixal --image <hero01.png> --remesh udf --seed 123 --force
```

```python
# 2. in Blender (MCP), one asset per call (calls time out at 180 s)
import sys, importlib; [importlib.reload(sys.modules[m]) for m in ("ai3d", "ai_produce")]
P = sys.modules["ai_produce"]
P.compare_candidates("<ID>", [glb_solid, glb_udf], log=lambda *a: None)   # renders cand1, cand2
# then: python3 art-production/blender/cand_sheet.py <ID> 2 <out.png>  -> pick by eye, not IoU
P.produce_lp("<ID>", winner_glb, tag="ai", log=L.append, sweep=True, match=True)
```

```bash
# 3. review and record
python3 art-production/blender/review_sheet.py <ID> ai --web      # read ~/.cache/cohors-look/<id>/ai/sheet.png
# review-status.toml + update_report.py + production_table.py --check (cohors-asset-pipeline)
```

- Always pass GLB paths explicitly; never take `[-1]` of a glob while batches are writing.
- `produce_lp` order: pose from the hero camera, drop fragments, level the slab, delete geometry under it,
  yaw ±10°, silhouette fit (yaw locked, height ×0.90-1.15), colour match (`MATCH_OVERRIDES`), standard pad,
  budget decimate, triangulate, mesh QA, renders, game GLB + `-colonly` box, web GLB (WebP), LOD1, JSON.
- Budgets by footprint: 25 m² 8k, 36 m² 10k, 42–49 m² 12k, 64 m² 15k. Coastal buildings (`COASTAL`) cut the
  floor at water level. Black caps on openings: `TRIM_DARK_TOP`. Never project the hero as texture (R-19).
- Solid remesh wins most often (glass, thin frames, crisp edges); UDF sometimes keeps a feature solid loses.
- Camera solve at the lens cap (400) means uncertain depth: say so in the notes.

## Legacy TRELLIS commands (units, organic props; not for buildings)

```bash
python3 art-production/comfyui/scripts/image_to_3d.py "<ID or glob>" --lowpoly        # forge + lowpoly + repair + review
python3 art-production/comfyui/scripts/image_to_3d.py <ID> --image <png> --part rifle   # part mesh (skips lowpoly)
python3 art-production/comfyui/scripts/image_to_3d.py <ID> --no-repair                  # raw output
flatpak run --filesystem=$PWD org.blender.Blender -b -t 4 --python art-production/blender/parts.py -- --asset <ID> --part rifle
```

Face budgets: buildings by footprint (above), vehicles 10k, characters 6k. Repaired GLBs keep a `.prerepair.glb` sibling.

## When to use what

| Asset | Method |
|---|---|
| Buildings | single-image Pixal3D + `produce_lp` (above); kit/library parts only to repair |
| Vehicles, hard-surface props | try Pixal3D first; `cohors-building-kit` when it fails review |
| Characters and creatures | TRELLIS from an unarmed hero view, weapon as a part via `--part`, rig later (Mixamo optional) |
| Orc organic props (bone, hide, rock) | TRELLIS, then repair, then the QA gate |

## Hi3D (evaluated, not installed)

- Hi3D (ACM MM 2024) gives multi-view images only, is CUDA-locked, and has no ComfyUI node. Not usable here.
- **Hi3D v1.0** (HF `hi3d-official/Hi3Dv1.0`) is a *geometry refiner*: image plus coarse mesh (for example from TRELLIS.2)
  becomes a detailed mesh, with no texture. ComfyUI node `Aero-Ex/ComfyUI-Hi3D` claims to be dependency-free, and a
  community ROCm INT4 build exists. About 7–10 GB of downloads. License: Hi3D Open License 1.0 (commercial use OK with
  "Powered by Hi3D 1.0" attribution; revenue cap). ROCm support is unverified: test on one asset first, then re-texture
  by baking, and run the QA gate.

## Rules

- Output is a candidate in `art-production/<category>/<id>/`. Never write to `assets/` without review.
- Record provenance (source image, model, settings) next to the GLB.
- Always run `cohors-asset-qa` before showing or syncing a model.
