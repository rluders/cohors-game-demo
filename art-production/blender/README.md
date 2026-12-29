# Blender blockouts

`blockouts.py` builds footprint-accurate blockout models for the twelve faction buildings with
Blender's Python API, headless. They fix scale, footprint, massing and silhouette for map
placement and are the starting point for detailed modeling; they are not final assets.

```bash
# Blender installed with Flatpak; give it access to the repository
flatpak run --filesystem=$PWD org.blender.Blender -b --python art-production/blender/blockouts.py
flatpak run --filesystem=$PWD org.blender.Blender -b --python art-production/blender/blockouts.py -- H-DOM-BLD-01
```

Output per building, in `art-production/buildings/<asset-id>/blender/`:

| File | Content |
|---|---|
| `<id>_blockout.blend` | Editable source. Collection `asset` (the model, parented to an empty named after the asset ID) and `reference` (1 m footprint grid, 1.8 m human figure, water plane for coastal buildings, preview camera, and the newest `ort01` orthographic candidate as an image empty when one exists). |
| `<id>_blockout.glb` | Only the `asset` collection, glTF Y-up, for Godot. |
| `<id>_blockout.png` | Isometric Workbench preview. |

## Conventions

- 1 Blender unit = 1 metre = 1 footprint cell. Footprints are read from
  `website/content/game-design/buildings/building-stat-baseline.mdx`.
- Origin = centre of the footprint at ground level; **-Y is the front** (entrance side);
  coastal buildings open to water on **+Y**.
- Main mass height ≤ ~0.8 × the longest footprint side; masts, chimneys and spires may exceed it.
- Materials are named per faction (`dom_*`, `cln_*`) so they can be replaced by final PBR
  materials built from the `mat01` boards; Aether parts use emissive materials.
- The asset empty stores `footprint`, `scale`, `status` and `ortho_reference` custom properties.

Each building's massing follows its brief's *Signature silhouette* and the current master
concept sheet (`con01`). Rerun the script after `ort01` candidates are generated to attach them
as references. Status of every blockout is `in-progress`; nothing here is approved.

Running Blender through Flatpak prints an OpenColorIO config warning; it does not affect
modeling or the Workbench previews.

## Low-poly from image-to-3D (`lowpoly.py`)

```bash
flatpak run --filesystem=$PWD org.blender.Blender -b -t 8 --python art-production/blender/lowpoly.py -- \
    --asset H-DOM-BLD-04 --input /path/to/trellis2-f12000.glb [--fit-only] [--rotate 0] [--height 2.0]
```

Preferred path (`--fit-only`, automatic when the input is within the triangle budget): the
ComfyUI workflow has already decimated and baked the model, so the script only fits it inside the
building footprint (or to `--height` metres for units/vehicles), moves the origin to the footprint
centre at ground, names it after the asset and exports `<id>_lowpoly.glb` (JPEG textures) plus a
preview `.png`. No `.blend` is written in this mode; the GLB is the editable source.

Fallback (dense input, e.g. `--faces 300000`): merge/clean, collapse-decimate, Smart UV and Cycles
bake of base colour and normal map. Tested: worse than the in-workflow decimation for hard-surface
buildings, so use it only when needed. Use `--rotate` when the entrance does not face -Y.

## Added parts

Image-to-3D loses thin vertical parts and builds bumpy, ragged ground pads. `addparts.py` fixes a
fitted low-poly model (`<id>_lowpoly.glb`): every building's pad is cut away below the pad level and
replaced by one tiled 5 cm plate of exactly the footprint (the model is lowered onto it and clipped
at ground level, except harbours): cut 1.5 cm above the main pad level, seam overlap 0.5 cm, so nothing on the pad is buried (`cut` per asset overrides the level). Assets
marked `harbor` keep their water, quay walls and slipways: water cells are found by texture colour
and left open, and masts continue the stub nearest a given point up to a set height. Parts are listed per asset in `PARTS`; the script is
idempotent (marker in the GLB extras) and `image_to_3d.py --lowpoly` runs it automatically.

```bash
flatpak run --filesystem=$PWD org.blender.Blender -b --python art-production/blender/addparts.py -- --asset H-DOM-BLD-01
```

## Review and repair (`review.py`, `repair.py`)

`image_to_3d.py --lowpoly` runs both after the added parts (skip with `--no-repair`). By hand:

```bash
B="flatpak run --filesystem=$PWD org.blender.Blender -b -t 4 --python"
$B art-production/blender/repair.py -- --asset H-DOM-BLD-02            # --tex 4096, --no-project, --debug DIR
$B art-production/blender/review.py -- --asset H-DOM-BLD-02 --sheet    # writes <id>_lowpoly.review.json
```

- `repair.py` cleans the mesh and re-packs the UVs. It also fits the hero01 camera, warps the hero onto the
  model and bakes a single atlas: base colour, normal and ORM, at 2K or 4K so the model reaches the
  category's texel density.
- It keeps the previous model as `<id>_lowpoly.prerepair.glb`, and reruns always start from that copy.
  `addparts.py` deletes it when it writes a new model.
- It writes `<id>_basecolor.png` and the `<id>_uv.png` layout next to the GLB.
- Metrics, thresholds and lessons are in the docs: Asset Production → Model QA Playbook.
