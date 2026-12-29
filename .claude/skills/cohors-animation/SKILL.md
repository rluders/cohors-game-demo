---
name: cohors-animation
description: Give Cohors units real clips and rigs. Brings animations from Mixamo files, Blender or other sources onto CrimsonSkeleton through the asset factory, chooses the clip for each movement, makes the plain rigging body for an outside auto-rigger, and checks the result in Blender and Godot. Use when a unit moves badly, when clips are added or replaced, or when a rig has to come from outside.
---

# Cohors animation

One skeleton for all figures: `CrimsonSkeleton` (`art-production/blender/factory/skeleton.py`). Never let a source decide bone names, scale or axes; change the translation there instead.

## Replace a clip

1. The owner downloads a clip as FBX (any Mixamo character will do; nothing of ours has to be uploaded) into `art-production/animations/incoming/`.
2. Add it: on the board in the *Animation* step, or `POST 127.0.0.1:3031/v1/animations/import {"file": "Orc Walk.fbx"}`.
3. Make a new version and everything after it:
   `POST /v1/assets/<ID>/jobs {"stage": "animate", "until": "export", "params": {"clips": {"move": {"clip": "<id>", "in_place": true, "mirror": false, "trim": [0, 100], "speed": 1}}}}`
   Movements: `idle`, `move`, `run`, `attack`, `hit`, `death`. `GET /v1/animations` lists the clips. Without `clips` the last choice stays; `{}` clears it.
4. Look at `poses.webp` of the version and play every clip on the board. Check: feet on the ground, the loop has no jump, the hand still holds the weapon, armour does not cut deep into the body, the figure faces the front.

Loops (`idle`, `move`, `run`) stay on the spot: the game moves the unit. Match the walk to the unit's speed with `speed`.

## Rig from outside

Only when the local rig is not good enough. Stage `body` makes a plain body from the measured joints; upload its `body.fbx`, never the armoured figure. Put the rigged FBX into the asset's folder and run `rig` with `{"provider": "mixamo", "rigged": "mixamo/rigged.fbx"}`. Armour stays rigid and the weapon hangs on `weapon_r`.

## Rules

- The owner decided on 28 December 2026 to use Mixamo automation for this game and accepts the risk: Adobe forbids automated access without permission, and it is their account. So fetch only the clips that are needed, one at a time, and keep them in the library. The owner signs in; never handle Adobe passwords or session files. Set-up: `uv run scripts/mixamo.py` in `art-production/pipeline`.
- Raw Mixamo files must not be passed on: `art-production/animations/` stays out of Git.
- Local rigging and placeholder clips always work. If an outside source fails, continue with them.
- After changes to `skeleton.py`, `retarget.py` or a stage: `uv run pytest -q tests/test_blender.py tests/test_animations.py` in `art-production/pipeline`.

## What worked for our figures

- **Guns:** choose clips that hold a rifle in both hands (`rifle-idle`, `rifle-walk`, `rifle-run`, `firing-rifle`). The factory sees that, aims the barrel and puts the left hand on it. An unarmed clip leaves the gun as the right hand turns.
- **Attacks:** the game shows the hit when the clip starts, so cut close before the strike. `heavy-weapon-swing` lasts 5 s; `trim: [42, 66]` keeps the strike. A clip longer than the unit's cooldown is played faster.
- **Holsters and pouches:** where a hand hangs beside one, the mesh can join them. The rig stage cuts those faces and says how many; look at the arms-up pose.
- **Healers** need a clip for `heal`: `working-on-device` (kneels) or `standing-1h-cast-spell-01` (raises a staff).
- **Feet:** every clip stays on the ground, except *run*. Units faster than 3.6 m/s run (`UnitAnimator.RUN_SPEED`).
- Look at `poses.webp` of each new version: a turned weapon passes every number.
