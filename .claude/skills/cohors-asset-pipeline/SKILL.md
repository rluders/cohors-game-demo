---
name: cohors-asset-pipeline
description: Entry point for any Cohors asset work. The end-to-end order (brief, authored ChatGPT references, derived references, local 2D, hero camera, Pixal3D reconstruction, Blender finish, review, record, publish, approval, Godot), which skill runs each stage, the gates, the status vocabulary, the machine-sharing rules and where every file lives. Use first when asked to produce, regenerate, review or report on any asset, or to plan a batch.
---

# Cohors asset pipeline

Playbook: `website/content/asset-production/pipeline.mdx`. Read it, then hand each stage to its skill.

| Stage | Skill |
|---|---|
| Authored references (CON-01/02/03/04/08) via ChatGPT | `cohors-reference-gen` |
| What the reference set must contain; derive splits, lines, tiles | `cohors-reference-standard` |
| Local 2D with Qwen-Image Edit (after the pilot) | `cohors-comfyui-2d` |
| Hero camera, Pixal3D reconstruction, Blender finish | `cohors-ai-3d` |
| Pick candidates, review sheet, honest verdict | `cohors-asset-qa` |
| Art direction critique and verdicts on factory versions | `cohors-art-critique` |
| Many assets at once, or a stage again for many | `cohors-asset-batch` |
| Shader, glow, smoke and fire, one look per faction | `cohors-asset-look` |
| Repair one wrong part | `cohors-component-pipeline`, `cohors-building-kit` |
| Godot import, shaders | `cohors-godot-assets` |

## Rules

- **Status words:** planned, candidate, partial, approved (owner, or the art critic on factory versions), integrated. Never mark anything
  approved. Never present an incomplete asset as finished; write the defects down.
- **Judge by eye against the reference** (R-16). A score is a check, not the gate.
- **Decide, don't ask:** pick the method, record the decision where it applies (rule R-xx/D-xx, standard,
  playbook), test it, and update the skill.
- **Machine sharing:** VMs and other people's benchmarks come first; never stop them. One heavy job
  (ComfyUI, Blender bake, download, website build) at a time, RAM-gated (12 GB floor, 16 GB to load
  a model), CPU < 89 C, GPU < 85 C. Stop only your own processes by task/process id; free ComfyUI RAM
  with `POST /free`, never kill the owner's apps.
- Shell quirks here: zsh does not word-split `$x` (use `bash -c` for loops over `set -- $x`); `grep` is
  aliased to `rg` (use `command grep`); flatpak Blender cannot write `/tmp` (use `~/.cache/cohors-look/`).
- Commit only when asked; keep the "Internal" docs group and generated binaries out of commits.

## Record and publish (stages 7-8)

```bash
# after a model changes
python3 art-production/blender/review_sheet.py <ID> ai --web        # previews/<id>/ai.webp + ai-review.webp
$EDITOR art-production/buildings/review-status.toml                 # status, source, honest notes
python3 art-production/blender/update_report.py                     # refresh the production report table
python3 art-production/blender/production_table.py --check          # every listed file exists
# after website content changes (heavy: only when the machine is free)
cd website && npx tsc --noEmit && npx next build
```

Brief pages show approved reference art only (`SHOW_MODELS = False` in `cohors_chatgpt.py`); 3D candidates
appear on the production report and the component pages.
