---
name: cohors-asset-qa
description: Review gate for every Cohors 3D model candidate before it is shown to the user or synced to the docs. Hero side-by-side through the solved hero camera (review_sheet.py, R-16), candidate comparison (cand_sheet.py), orbit and gameplay views, mesh QA, budget and export checks, then an honest verdict recorded in review-status.toml. Use whenever a GLB is produced or changed, and before claiming a model is good.
---

# Cohors asset QA

A model is not "done" because a script scored it 100. `review.py` measures topology and texel
density; it cannot see that a building is a blob or the wrong shape. Always look, at the angles
a player and a reviewer will use, against the reference.

## Gate (in order, stop at the first fail)

1. **Hero side-by-side (R-16):** `python3 art-production/blender/review_sheet.py <ID> <tag>` and Read
   `~/.cache/cohors-look/<id>/<tag>/sheet.png`: the hero beside the model through the solved hero camera, plus
   3/4, right, rear, left and gameplay views. Name every hero feature that is missing, wrong or soft.
2. **Candidates:** with two or more reconstructions, `cand_sheet.py <ID> <n>` and pick the closer **look**,
   even at a lower IoU. Silhouette IoU is printed as a check, never the gate.
3. **Mechanics** (from the `<id>_<tag>.json` report): triangles within the footprint budget, `meshqa_fails`
   empty, collision box present, pivot at the pad centre with z = 0 at the pad top, LOD1 present, no floating
   or clipped parts in the orbit views.
4. **Export:** the game GLB is valid glTF 2.0 with PNG textures and no required extensions; one `-colonly`
   node. The web GLB uses WebP and loads in the docs viewer.
5. **Verdict:** `candidate` (faithful) or `partial` (usable, defects listed) in
   `art-production/buildings/review-status.toml`, with honest notes; then `update_report.py`.
   Never write "approved".

Kit-built parts and legacy TRELLIS models: also run the blueprint check
(`blueprint.render_views` + `blueprint.py --ref <ort01> --renders <dir>`; front/back IoU ≥ 0.85, plan ≥ 0.8)
and `review.py` topology metrics.

## Gap priority

camera → silhouette/proportion → boxy (missing chamfers and panel breaks) → material values → lighting →
missing hero features → micro detail. Fix one tier per pass, max 3 passes, then show the user.

## Known failure signatures

| Looks like | Cause | Fix |
|---|---|---|
| Lumpy walls, painted windows, smeared back | TRELLIS single-image building | reconstruct with Pixal3D from the hero (R-18) |
| Building floats or a slab hangs under it | AI ground slab, flipped normals, cable under the slab | `produce_lp` R-22 (robust plane, delete below, welded fragments) |
| Black cap on a chimney or opening | dark opening reconstructed as a solid | add the ID to `TRIM_DARK_TOP` |
| Mushy glass, crumpled thin frames | UDF remesh | `--remesh solid` (R-23) |
| Stone paler than the hero | voxel-colour bake | `MATCH_OVERRIDES`; note it, don't hide it |
| Translucent streaks across fences and pads | hero projection bake (`repair.py`) | drop projection; bake procedurally |
| Washed-out, near-white panels | sRGB values used as linear, or a Blender 5.1 EMIT image bake lift | linear palette; calibration bake in `repair.py` |
| Correct model "looks wrong" | camera not matched to the hero | measure az/el first |
| Windows read as white bars | emission too strong | emission ≤ 2 with a darker cyan |

Document new failure modes in `website/content/asset-production/model-qa-playbook.mdx`.
