# Asset factory

Turns reference pictures into a game-ready model on this machine: ComfyUI generates, Blender does the geometry, Godot checks the result. You run it from the review board. Nothing is sent to an online service.

## Start

```bash
cd art-production/pipeline && uv run python -m factory doctor   # what is installed and what is missing
uv run python -m factory serve                                  # http://127.0.0.1:3031
cd ../review-board && npm run dev                               # http://localhost:3030/factory
```

A running ComfyUI is used. If there is none, the factory starts one and stops it again after ten idle minutes. It never stops a ComfyUI that you started.

Needs Python 3.12 or later with `uv`, Node 22, Blender 5.1 or later, Godot 4.8, and ComfyUI with TRELLIS.2, Pixal3D and BiRefNet. Use Blender from Flathub or blender.org: the Fedora Flatpak cannot read its own colour profile and shows wrong colours (`flatpak install --user flathub org.blender.Blender`).

## From pictures to the game

1. **Add** an asset that has a turnaround in `refs/`, and confirm which picture is which side.
2. **Generate** candidates, compare them and approve one.
3. The later steps can run ahead. Their results are provisional until you approve them, step by step.
4. Sending a step back, or choosing another candidate, marks everything made from the old one as out of date.
5. When every step is approved, **Publish** copies the model to `godot/assets/models/`. An existing model is only replaced when you say so.

To see results in the game before that, run `python3 godot/tools/preview_assets.py`.

| Step | Characters | Vehicles | Buildings |
|---|---|---|---|
| References | views, masks, weapon | views, masks | views, masks |
| 3D model | four views (Pixal3D), or one view (TRELLIS.2) | four views, or the hero picture (TRELLIS.2) | hero picture (Pixal3D) |
| Inspection | yes | yes | yes |
| Game mesh | quads, or triangles when quads lose parts | light hard-surface mesh | the same, stood upright by its walls and floors, inner walls removed, on a solid ground pad |
| Materials | 4096 px, painted from the views | 2048 px, painted from the views | 2048 px |
| Rigging body (optional) | plain body for an outside rigger | – | – |
| Rig and animation | 27 bones, six clips | – | – |
| Detail levels | 36k / 14k / 5k | 12k / 5k / 1.8k | by footprint |
| Export | GLB, textures, `.blend`, reports, Godot check | the same | the same |

## Many assets from the command line

```bash
python3 scripts/factory.py status
python3 scripts/factory.py produce 'O-CLN-BLD-*'   # from the references to the export; safe to repeat
python3 scripts/factory.py rerun bake O-CLN-BLD-02 # one stage again and everything after it
```

The skill `cohors-asset-batch` explains what to check before and after.

## Good seeds

`recipes.json` keeps settings to use again and belongs in Git. Approving a generated model stores its method and seed for the asset. **Keep for all …** on the board stores them for the whole category. Order: what you enter, then the asset, the category, the defaults. The same seed with the same pictures gives nearly the same model. For another asset it is only a starting point.

## Correct something by hand

Open the `.blend` of a version (path under *Technical details*), save the corrected file somewhere in the asset's folder, and choose *Use a file I corrected in Blender* for that step. It becomes a new version. Keep the object names `Body`, `Weapon` and `CrimsonSkeleton`. The `.blend` of the rig holds a hidden Rigify metarig fitted to the figure, for a full control rig.

Measurements and open decisions are in [ASSESSMENT.md](ASSESSMENT.md).

## Animations

Every figure has the same skeleton, `CrimsonSkeleton` (`blender/factory/skeleton.py`). Clips from elsewhere are carried over to it, so the game never sees where they come from. Three providers:

| Provider | What it gives | Needs |
|---|---|---|
| This machine (default) | rig with a Rigify control rig, placeholder clips | nothing |
| Your files | clips from `.fbx`, `.glb` or `.blend`, with Mixamo's bone names or ours | put them into `art-production/animations/incoming/`, then *Add* in the *Animation* step |
| Mixamo through the browser | search, download, auto-rig | the owner's Adobe sign-in, see below; a fresh start of the service has it off |

In the *Animation* step choose a clip for each movement, and set *On the spot*, *Mirrored*, the part to use and the speed. A clip made for any Mixamo character fits; the orc does not have to be uploaded for that. Every run is a new version, so you can compare and go back. The library is not in Git: Adobe allows its clips inside a game, but not to pass on the raw files.

**Mixamo's auto-rigger by hand:** run *Rigging body*. It makes a plain body without armour, clothes and weapon. Upload its `body.fbx` on mixamo.com, download FBX with skin into the asset's folder, and name that file in the *Rig* step. Armour and weapon come from our own mesh and are attached again afterwards.

**Mixamo by itself** uses [V1xel/mixamo-mcp](https://github.com/V1xel/mixamo-mcp), which operates the website in a browser. What the review of its code (commit `8bdb0a3`) found:

- It has no licence. It therefore stays outside this repository and is only started as a separate program.
- Mixamo has no public API, and Adobe's [robots.txt](https://www.adobe.com/robots.txt) forbids automated access without its permission. Your Adobe account carries that risk.
- It breaks when the website changes, reports success for settings that it did not find, and cannot place the markers that the auto-rigger may ask for. The factory checks every step itself, sets time limits, and never uploads twice.

The owner accepted that risk on 28 December 2026, for a few clips, one at a time. To use it: `uv run scripts/mixamo.py setup`, then `login` (you sign in yourself, in a separate browser profile), then `check`, and start the service with `COHORS_FACTORY_MIXAMO=on`. When it fails, everything made so far stays, and *Rig on this machine instead* goes on without it. Sign-in, search and clip download have worked with the real website. The auto-rigger with an upload has only been tested against a stand-in.

## Files

| What | Where |
|---|---|
| Versions, read-only, with `manifest.json` (inputs, settings, seeds, checks, times) | `art-production/<category>/<id>/factory/<step>/vNNN/` |
| Jobs and logs | `pipeline/data/` |
| Workflows | `comfyui/workflows/WF-00` to `WF-03` |
| Blender steps | `blender/factory/` |

Verdicts live only in the review board; the factory reads them there. Besides you, the art critic (skill `cohors-art-critique`) may decide on factory versions. It signs with its own name, and *Undo verdict* takes its decision back. Versions and jobs are not in Git.

## Settings

Environment variables, all optional, with the prefix `COHORS_FACTORY_`: `PORT`, `BOARD_URL`, `COMFY_URL`, `COMFY_DIR`, `BLENDER`, `GODOT`, `THREADS`, `DATA`, `RECIPES`, `MIN_FREE_VRAM_GB` (16), `MIN_FREE_RAM_GB` (12), `MIN_FREE_RAM_LOAD_GB` (16), `MIN_FREE_DISK_GB` (40), `ASSET_QUOTA_GB` (5), `MIXAMO` (off), `MIXAMO_DIR`. The full list is in `factory/config.py`.

One heavy job runs at a time. A job waits when memory, disk or temperature is outside its limit, and is stopped before the machine runs out of memory. *Clean up* lists refused and outdated versions and deletes only what you select.

## Tests

```bash
uv run pytest -q tests/test_runner.py tests/test_server.py tests/test_comfy.py tests/test_parts.py tests/test_animations.py   # seconds
uv run pytest -q tests/test_blender.py                                                               # about a minute, needs Blender
```

## Limits

- The quad mesher places no loops for elbows and knees, and loses thin parts such as horns. Then a closed triangle mesh is used and the report says so. Clean loops need a manual pass.
- Armour is fused with the body. Metal plates are kept rigid by their weights.
- A movement without a clip from the library gets a placeholder made from a formula.
- A tank is one mesh: turret and wheels do not turn.
- A side that no picture shows, such as the top, keeps the softer generated texture. Where the generated shape differs from the picture, it does too.
- The hero picture shows a building from the front and its left. The game turns buildings (`AssetLook.BUILDING_TURN`) so that the match sees those sides; the others are invented and softer.
- The "3D model" of a building leans in its file, as the picture was taken from above. The board only corrects the view; *Game mesh* stands it upright. The small pictures of that step still lean.
- WF-03 enlarges material pictures. The installed nodes cannot texture an existing mesh.

## When something fails

| Message | Do this |
|---|---|
| The factory service is not running | Start it, see above |
| waiting for resources | Close programs that use the GPU or memory. The job goes on by itself |
| the figure does not stand in an A-pose | Use a turnaround with arms and legs apart |
| the workflow does not fit the installed ComfyUI | Run `doctor`; it names the missing node or model |
| A building or vehicle faces the wrong way | Run *Game mesh* again with *Turn the front* |
