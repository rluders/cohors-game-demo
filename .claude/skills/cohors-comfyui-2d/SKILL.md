---
name: cohors-comfyui-2d
description: Local 2D reference generation for Cohors in ComfyUI with Qwen-Image 2.1 Edit (turnaround sheets, part sheets, line art, tileable textures) via art-production/comfyui/scripts/qwen_edit.py, and how to adapt a Pixaroma or PixelArtistry UI workflow into a script-runnable API graph on the AMD ROCm GPU. Use when a reference image can be made from an approved image instead of spending ChatGPT quota, or when building a new ComfyUI 2D graph.
---

# Cohors ComfyUI 2D

Status: **pilot pending** (`[local] pilot` in `art-production/standards/deliverables.toml`). Until it says
`passed`, outputs are experiments and CON-03/CON-08 stay in ChatGPT.


## Start ComfyUI

Start ComfyUI with `--force-upcast-attention` on this AMD/ROCm machine. Without it Qwen-Image 2.1 returns NaNs and every image is black (text-to-image and edit alike; tested 2026-12-25 on ComfyUI 0.42.1, RX 7900 XTX). Headless start, using the Desktop app's model paths:

```bash
cd ~/ComfyUI-Installs/ComfyUI/ComfyUI && .venv/bin/python main.py --listen 127.0.0.1 --port 8188 --force-upcast-attention \
  --extra-model-paths-config ~/.local/share/comfyui-desktop-2/instance-model-paths/inst-1797992562855.yaml \
  --input-directory ~/ComfyUI-Shared/input --output-directory ~/ComfyUI-Shared/output
```

Speed with upcast: about 36 s for a 1 MP image (20 steps).

## Jobs

```bash
python3 art-production/comfyui/scripts/qwen_edit.py --check                      # graph vs running ComfyUI
python3 art-production/comfyui/scripts/qwen_edit.py <ID> turnaround [--seed 7]   # 4096x1024 FRONT|LEFT|BACK|RIGHT
python3 art-production/comfyui/scripts/qwen_edit.py <ID> parts                   # 2048x2048 part grid
python3 art-production/comfyui/scripts/qwen_edit.py <ID> line --image refs/ortho-front.png
python3 art-production/comfyui/scripts/qwen_edit.py <ID> tile --image refs/mat-03.png
```

- Input defaults to `refs/hero.png` (`refs/mat-01.png` for tile): run `derive_refs.py <ID>` first.
- Output: `art-production/<category>/<id>/comfyui2d/<stamp>-<job>.png` + JSON (prompt, seed, model, input).
- Prompts: `art-production/standards/templates/qwen-<job>.txt` (lines starting with `#` are notes). Each
  template lists its reject conditions: re-roll the seed rather than patching.
- Settings: 25 steps, cfg 1, euler / simple, input about 1 MP, sizes multiples of 32.
- Compare every output by eye with the authored image it would replace before using it.

## Models (decision 2026-12-25: Qwen-Image 2.1 only)

`~/ComfyUI-Shared/models/`: `diffusion_models/qwen_image_2.1_int8_convrot.safetensors` (6.8 GB),
`text_encoders/qwen3vl_8b_int8_convrot.safetensors` (8.7 GB), `vae/qwen_image_2.1_vae_bf16.safetensors`
(0.6 GB), from huggingface.co/Comfy-Org/Qwen-Image-2.1. Flux 2 Klein (19 GB) is deferred: both families
together would nearly fill the 60 GB allowance. Download only when the machine is free and the owner agreed.

## Adapting a UI workflow (Pixaroma, PixelArtistry)

Sources: `~/Downloads/Pixaroma All Workflows/` (Ep36 Qwen edit and character sheet, Ep38/39/41 Klein
turnarounds, Ep33/34 3D-to-image keep-the-angle), the PixelArtistry Pixal3D multi-view turnaround.

1. List nodes, links and widget values from the UI JSON (nodes may sit in `definitions.subgraphs`).
2. Keep core nodes only; replace Pixaroma helpers (load, resize, seed, text join, preview) with `LoadImage`,
   `ImageScale`, literal values and `SaveImage`.
3. Drop NVIDIA-only options (for example `ModelAttentionBackend` "comfy kitchen attention").
4. Write the API graph to `art-production/comfyui/workflows/<name>.api.json` with a `_meta` note crediting
   the source; model names relative to their models folder (no subfolder).
5. Validate with `qwen_edit.py --check` (or the same `/object_info` comparison) before the first run.
6. Run one asset, review by eye, record the verdict in the deliverable standard.

## Rules

- Same guards as image-to-3D (`image_to_3d.sensors`/`wait_safe`); VMs and benchmarks first; one GPU job.
- ComfyUI is the owner's app: if it is down, wait or ask; never kill it. `POST /free` to release RAM.
- Outputs are candidates; never overwrite approved authored images; never mark approved.
