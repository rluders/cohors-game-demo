# Reference set checklist: `<ASSET-ID>` <Name>

Category: <buildings | vehicles | units | environments | ui> · Standard: deliverables.toml v1.0
Copy to `art-production/<category>/<asset-id>/refs/CHECKLIST.md` and tick as you go.

## Authored (ChatGPT, one remembered chat per asset, paced)

| Slot | Kind | Done | Approved | Notes |
| --- | --- | --- | --- | --- |
| CON-01 Master concept sheet | `con01` | [ ] | [ ] | |
| CON-02 Isolated hero view | `hero01` | [ ] | [ ] | front-left 3/4, plain background, no smoke or glow halos |
| CON-03 Turnaround | `ort01` (or local Qwen once the pilot passes) | [ ] | [ ] | FRONT, LEFT, BACK, RIGHT in one row (+ top for buildings, vehicles) |
| CON-04 PBR material board | `mat01` | [ ] | [ ] | 6-8 swatches, half clean, half worn |
| CON-08 Part sheet | `parts01` (buildings, vehicles) | [ ] | [ ] | front + side per element |

Gate before deriving: CON-02 matches CON-01 (proportions, parts, colours); every CON-03 view matches
CON-02; no text or labels in any image; long edge >= 1024 px.

## Derived (local, `python3 art-production/standards/derive_refs.py <ASSET-ID> --web`)

| Slot | Files | Done | Check |
| --- | --- | --- | --- |
| CON-03 split | `ortho-front/left/back/right/top.png` | [ ] | names match the views; no view cut off |
| CON-06 Line drawings | `line-hero.png`, `line-<view>.png` | [ ] | overlays its source; silhouette closed; no background noise |
| CON-04 split | `mat-NN.png` | [ ] | one swatch per file, no border |
| TEX-01 Starter tiles | `tile-NN.png` | [ ] | tiles 2x2 without a visible seam (starter only) |
| CON-08 split | `part-NN.png` | [ ] | one element per file, transparent background |
| Manifest | `refs/manifest.toml` | [ ] | every file lists its source and sha1; notes empty or explained |
| Previews | `website/public/assets/previews/<asset-id>/*.webp` | [ ] | only after review |

## Sign-off

- Reviewed by: ______ · Date: ______ · Status: candidate | approved (owner only)
