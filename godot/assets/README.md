# Game assets

Only approved assets are committed here. Candidates and sources stay in `art-production/`; `tools/preview_assets.py`
copies candidate models into `preview/`, which Git ignores, to look at them in the game. An approved asset wins over its preview; the approval steps are in the
[asset production docs](../../website/content/asset-production/index.mdx).

## Add a model

1. Export a GLB that follows the table below.
2. Save it as `models/<asset-id>/<asset-id>.glb`, in lower case: `models/h-dom-bld-01/h-dom-bld-01.glb`.
3. Run `tools/run_tests.py assets`, then look at it in `tests/sandbox/sandbox.tscn`.

There is nothing to register. `VisualRegistry` finds the file by the asset ID on the stat page and stops drawing the
greybox. Gameplay, collision and selection do not change.

## Conventions

| Topic | Rule |
|---|---|
| Format | GLB with embedded textures |
| Units | Metres. A building fills its footprint: 1 cell = 1 m |
| Axes | Y up, front faces +Z (Blender: front faces -Y) |
| Pivot | On the ground, at the centre of the footprint or of the unit |
| Ground pad | 5 cm thick at most, so units do not sink into it |
| Overhang | 1 m past the footprint at most |
| Materials | One per kit asset: base colour, ORM (occlusion, roughness, metallic) and emission |
| Import | Defaults, with LOD generation and shadow meshes on |
| Collision | None in the file. Footprints and pick shapes come from the game data |

## Folders

| Folder | Content |
|---|---|
| `models/<asset-id>/` | Units and buildings |
| `materials/` | Materials shared by several assets |
| `environment/` | Terrain, props and resource nodes, named after their environment brief |
| `portraits/` | Pictures of units and buildings for the interface, `<asset-id>.webp`, square, on transparency |
| `sprites/` | Pictures of units that stand in for a missing model, `<asset-id>.webp` |
| `pictures/` | Menu and loading paintings |
| `textures/` | Repeating ground and rock textures, named as in `VisualRegistry.TEXTURE_COLORS` |
| `ui/` | `icons/icon_<id>.svg`, `cursors/`, `fonts/` (Cinzel and Inter, SIL Open Font License), `brand/` |
| `vfx/` | Effect textures and scenes; sources in `vfx/SOURCES.md` |
| `preview/` | Unapproved copies, same folders; never committed |
| `audio/` | Sounds, `<event-id>_<variant>.ogg`, from the audio event list in the design docs |

Create a folder with its first asset. Record the source and licence of anything not made for this project next to it.
