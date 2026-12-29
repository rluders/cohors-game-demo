---
name: cohors-reference-standard
description: The Cohors 2D reference deliverable standard. Which images every asset gets (concept, hero, turnaround, material board, part sheet, line drawings, starter tiles), how many, which angles, which tool makes each (ChatGPT for design-carrying images, local derivation or Qwen-Image Edit for the rest), file names and manifest. Use before generating or deriving any reference image, when planning a ChatGPT batch, or when checking an asset's reference set for completeness.
---

# Cohors reference standard

Sources of truth: `art-production/standards/deliverables.toml` (machine-readable) and
`website/content/asset-production/deliverable-standard.mdx` (playbook). Read both before starting.

## Rules

- **ChatGPT authors the design** (CON-01 concept, CON-02 hero, CON-04 material board, and for now CON-03
  turnaround and CON-08 parts). Everything that only re-presents an approved image is made locally.
- Do not queue retired kinds (`cad01`-`cad05`, `wire01`, `mass01`) in routine batches; on request only.
- Turnaround contract: FRONT, LEFT, BACK, RIGHT true 90 degree profiles in one row, 1024 px panels
  (Pixal3D multi-view order); buildings and vehicles add a separate top view. Never 3/4 views.
- Hero: exactly one, front-left three-quarter.
- Never edit `chatgpt/` originals. Derived files go to `refs/` with fixed names and are listed in `refs/manifest.toml`.
- Never mark anything approved; approval is the owner's. Brief pages show approved reference art only.
- Heavy local work (ComfyUI, Blender, model downloads) only when the machine is free: VMs and
  other people's benchmarks take priority. `derive_refs.py` is light (numpy + Pillow) but still run it niced.

## Commands

```bash
python3 art-production/standards/derive_refs.py <ID> [--web] [--only copy,lines,ortho,materials,parts]
# authored images (ChatGPT web, remembered chat, paced):
art-production/chatgpt-web/cohors_chatgpt.py run <ID> --kinds con01,hero01,ort01,mat01,parts01
```

Per asset: copy `art-production/standards/templates/asset-checklist.md` to `refs/CHECKLIST.md`, tick it.

## Local generation (after the pilot passes)

`[local] pilot` in deliverables.toml must be `passed` before CON-03/CON-08 leave ChatGPT. Prompts:
`templates/qwen-turnaround.txt`, `templates/qwen-parts.txt` (Qwen-Image 2.1 Edit int8, 25 steps,
cfg 1, euler/simple, log the seed). Pilot steps are in the playbook.

```bash
python3 art-production/comfyui/scripts/qwen_edit.py --check                 # graph vs running ComfyUI
python3 art-production/comfyui/scripts/qwen_edit.py <ID> turnaround|parts|line|tile [--seed 7]
```

Qwen-Image 2.1 Edit is the only local 2D model (decision 2026-12-25). The Pixaroma course workflows in
~/Downloads/Pixaroma All Workflows (Ep36 Qwen, Ep38/39/41 Klein sheets, Ep33/34 3D-to-image) are references
for new graphs: convert to API format with core nodes only, drop NVIDIA-only options.
