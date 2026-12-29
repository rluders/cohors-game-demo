---
name: cohors-asset-batch
description: Produce, refresh or follow many Cohors 3D assets at once through the local asset factory. Takes units, vehicles and buildings from their reference sheets to the game export, repeats a stage for many assets after the pipeline improved, and shows what is running, blocked or failed. Use when asked to generate missing assets, regenerate a faction, re-bake textures, or check on the asset queue.
---

# Many assets at once

Everything runs on this machine, one heavy job at a time. The command is `art-production/pipeline/scripts/factory.py`; the
service and the review board must run (`art-production/pipeline/README.md`).

```bash
cd art-production/pipeline
python3 scripts/factory.py status                      # where everything stands
python3 scripts/factory.py produce 'O-CLN-BLD-*'       # references to export; safe to repeat
python3 scripts/factory.py rerun bake O-CLN-BLD-02     # after the baking code changed
python3 scripts/factory.py watch
```

## Steps

1. `status`, then check the inputs: **look at the cut references before generating** (`factory/panels/`). Front, right (looks to the right of the picture), back, left, and the weapon alone. A sheet with another layout gets a line in `SOURCES`.
   **Choose the generator by kind** (compared in December 2026, one asset each, so look at the result):
   buildings: Pixal3D from the hero picture. Figures: Pixal3D from the four views, because TRELLIS.2 takes the hero picture, where the weapon is fused to the hands and the arms are bent, which cannot be rigged. Creatures and machines whose hero picture shows more than the turnaround (Storm Roc: helmet, saddle, wing plates): `method: trellis`.
2. A new unit with something in its hand needs its length in `WEAPONS`. Its hero picture shows empty hands, and the weapon has its own picture (`refs/weapon.png`). A staff is held in the middle: `(length, 0.5, "melee")`.
3. Try the pipeline on **one asset of each kind** first. Start the rest only when that one is good: a fault costs hours otherwise.
4. Run `produce` in the background. About 4 minutes per model, plus 2 to 5 minutes for the later stages.
5. When they are done: `cohors-asset-look` for the shared look, then `cohors-art-critique` for the verdicts.

## When it waits or fails

| Message | Do |
|---|---|
| waiting for resources | Nothing. The guard protects the machine; it goes on by itself |
| gave up waiting | Find what holds the memory (`df -h /tmp`: it lies in RAM). Never delete or stop anything that is not yours; ask. Then `produce` again |
| check failed | Read the report on the board. Repair the cause in the stage, `rerun` it |
| service does not answer after an edit | Stages are loaded at start: restart the service after changing `factory/*.py`. Scripts for Blender are read each time |

Never lower a limit of the guard to get a job through.
