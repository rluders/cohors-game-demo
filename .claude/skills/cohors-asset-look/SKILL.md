---
name: cohors-asset-look
description: Make Cohors models look like one game in Godot. The shared model shader (glow, creases, edge light, dust), smoke, fire, steam and sparks as particles, brightness and colour matched per faction, and proportions checked side by side. Use after a model is exported, when models look flat, too dark, too bright or as if from different games, when something should glow, burn or smoke, or when asked for shaders, materials, lights or effects on units and buildings.
---

# One look for all models

A model brings shape and textures. What makes it part of *this* game comes from shared code, so improving it improves
every model at once. Change the shared part first; touch a single model only when it alone is wrong.

| Part | Where |
|---|---|
| Shader of every unit and building | `godot/game/entities/asset.gdshader` |
| Who gets it, and what belongs to one asset | `godot/game/entities/asset_look.gd` (`LOOKS`) |
| Smoke, steam, fire, embers, exhaust | `godot/game/entities/asset_effect.gd` (`KINDS`) |
| Turning, leaning, hover, swell of the sea | `godot/game/entities/unit_motion.gd` |
| Step length of each walk, measured from the clip | `godot/game/entities/step_length.gd` |
| Sun, sky light, tone of the match | `godot/game/core/match.tscn` |
| Side by side pictures | `godot/tools/lineup.gd`, called by `scripts/lineup.py` |

## Rules

1. **What moves is never modelled or painted.** Smoke, flames, sparks, steam and light beams are particles or shader. In a model they become lumps. A flame in a reference picture is an instruction for `effects`, not for the mesh.
2. **Lamps are found by colour.** Dominion glows cyan, Clans glow amber; the shader lights exactly those hues. Paint a lamp in the pure colour and it works. Anything else in that hue will glow too, so keep it out of the textures.
3. **No special material for one asset.** Use `tone`, `colourfulness` and `glow` in `LOOKS`. When three assets need the same correction, the shader or the pipeline is wrong.
4. **An effect says something.** A forge smokes, an engine has exhaust. Never decorate: smoke over a battle hides units. Damage smoke (`BuildingFire`) must stay stronger than chimney smoke.
5. **All copies share one material**, otherwise thousands of units are no longer drawn together. Per copy differences come from `NODE_POSITION_WORLD` or an `instance uniform`.
6. **Buildings are turned a quarter** by `AssetLook.dress`, so that the match sees the two sides that the hero picture showed. Effect positions belong to the model and turn with it.
7. Godot opens a window for pictures: always small and on the first, landscape screen (`--screen 0 --windowed --resolution 1280x720`), never full screen on the portrait one.
8. Judge in the light of the match and at its zoom, never in a viewer.

## Steps

```bash
python3 .claude/skills/cohors-asset-look/scripts/lineup.py            # all; or 'O-CLN-BLD-*'; --raw without the shader
```

1. Run it and **open every `lineup.png`**. Read the notes, then ask: same light, same darkness of creases, same richness of colour? Who is too big, too small, too clean? Do both factions differ at a glance?
2. Correct in this order: pipeline (textures wrong for all), shader (look wrong for all), `LOOKS` (one asset).
3. Effects: `scripts/spots.py <ID>` lists glowing places and the highest parts; choose the chimney, brazier or vent among them. Position in metres from the middle of the ground, `+Z` is the front, size is the width of the opening. Check it from the game camera.
4. Look at it in a match, day and near full battle, then run `python3 godot/tools/run_tests.py assets`.
5. Tell `cohors-art-critique` what is still wrong with single models.

`suggested_tone` is a measurement, not a target: a black fortress may be darker than a white tank. Follow it only when the picture agrees.

## Both factions in a match

`scripts/scene.gd` sets up both bases and a fight without fog, and takes pictures with the camera of the match (its first lines show the call). Before that, run `python3 godot/tools/preview_assets.py` and let `godot --headless --path godot --import` run to its end (about 90 s after many new models): if it is cut off, the match shows old models.

## Movement

The simulation moves a unit 30 times per second; `UnitMotion` moves its model in every frame. All of it is only seen: rules and shots use the unit.

- A model always looks along +Z. If one walks sideways or backwards, correct the model in Blender, not the code.
- Turn speeds are per kind (`TURNS`, `FLIGHT_TURN`). Heavier means slower, and slower to start.
- A flyer never hangs still: it drifts, rolls into turns and lowers its nose at speed. Wings beat in the shader: give `LOOKS` a `"wings"` entry with the place of the shoulder.
- Four legs without a rig walk in the shader too: a `"legs"` entry with the place of the hip. The feet that stand never slide.
- Feet must not slide: never type a walking speed, `StepLength` measures it.
- After a change run `scripts/motion.gd` (numbers) and `scripts/flight.gd` (picture), then `run_tests.py unit_motion`.
