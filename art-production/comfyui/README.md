# Cohors ComfyUI — Image to 3D

Reusable ComfyUI workflows for turning a clean concept image into a textured 3D starting mesh.

## Credits and provenance

The supplied native workflows are credited to [PixelArtistry](https://www.youtube.com/@PixelArtistry_). Cohors maintains the project-specific setup helpers and production guidance. Preserve the original creator attribution when redistributing or adapting these workflows.

The two supplied native workflow files are in `workflows/`. Both use the shared DINOv3+NAF encoder, TRELLIS.2 shape/texture VAEs, MoGe-2 geometry estimation, and BiRefNet background removal; each selects its own diffusion checkpoint. Model weights are not included in this repository. Review upstream model cards and licenses before commercial use or redistribution.

## Backends

- **TRELLIS.2:** single-image textured mesh generation; uses the int8 convrot model variant.
- **Pixal3D:** alternate single-image pipeline; the supplied workflow uses its BF16 diffusion model, which is very large.

Do not mix diffusion or encoder files between backends.

## Quick start

1. Install ComfyUI using the [official guide](https://docs.comfy.org/installation/overview). ComfyUI Desktop is the simplest route on supported platforms.
2. Update ComfyUI to a recent release containing the native nodes used by the workflows.
3. Install the downloader dependency: `python -m pip install -U huggingface_hub`.
4. Run from the repository root:
   ```bash
   python art-production/comfyui/scripts/download_models.py --backend trellis2 --comfyui-path /path/to/ComfyUI
   ```
   Choose `pixal3d` for the alternate workflow or `both` to download both model sets.
5. Put your source image in ComfyUI's `input/` directory as `cohors_input.png`.
6. Open `workflows/trellis2-native.json` or `workflows/pixal3d-native.json` in ComfyUI and queue it. Both workflows expect the input image name `cohors_input.png`. GLB exports are written beneath ComfyUI's `output/3d/` directory.

For Windows, use a PowerShell terminal and a Windows path such as `D:\\AI\\ComfyUI`. The downloader runs with the Python environment that has huggingface_hub installed. For gated downloads, accept the model terms and authenticate with `hf auth login`.

## Included workflows\n\n- `workflows/trellis2-native.json` — TRELLIS.2 native graph.\n- `workflows/pixal3d-native.json` — Pixal3D native graph.\n\nBoth files retain attribution to PixelArtistry. The original sample image references have been changed to the neutral input filename `cohors_input.png`; no example image or model weights are bundled.\n\n## Model downloads

The script downloads only the selected backend checkpoint and the shared dependencies used by both native workflows:

| Component | TRELLIS.2 | Pixal3D |
| --- | --- | --- |
| Diffusion | TRELLIS.2 int8 convrot | Pixal3D BF16 |
| Image encoder | Shared DINOv3 + NAF | Shared DINOv3 + NAF |
| Shape and texture VAEs | Shared TRELLIS.2 VAEs | Shared TRELLIS.2 VAEs |
| Geometry | MoGe-2 | MoGe-2 |
| Background removal | BiRefNet | BiRefNet |

These are large files. Check free disk space before downloading. The Pixal3D BF16 diffusion model is especially large. Model files are downloaded from their upstream Hugging Face repositories, not mirrored into Cohors.

## Automated batch (Cohors references)

`scripts/image_to_3d.py` drives a running ComfyUI through its HTTP API with
`workflows/trellis2-native.api.json` (the TRELLIS.2 graph exported in API format):

```bash
python art-production/comfyui/scripts/image_to_3d.py 'H-DOM-BLD-*' --lowpoly
python art-production/comfyui/scripts/image_to_3d.py --dry-run          # list what would run
```

For every asset with a `hero01` reference image it uploads the newest one, runs the graph
(background removal, TRELLIS.2 structure/shape/upsample/texture, remesh, decimate to the face
budget, UV unwrap, 2K bake of colour/metal-rough/normal/AO; smooth normals with a 35° crease).
Face budgets: buildings 12000, characters 6000, vehicles 10000 (`--faces`; `--faces 300000`
keeps the dense source mesh). Texture size `--tex 2048`, crease `--crease 35`.

TRELLIS.2 upsampling runs at `--upsample 1024` (node default); the supplied workflow's 1536 runs out
of VRAM in the shape decode on large buildings with 24 GB and is about twice as slow, while the
extra density is discarded by the decimation anyway.

Mesh cleanup settings that work (tested on hard-surface and organic Orc buildings):
`--remesh solid` (default) at `--remesh-res 512` removes the double shells the original `udf`
remesh builds around thin parts such as ropes, tusks and beams; without that, decimation to
~12k faces shreds them. Decimation uses `midpoint`: the edge-weighted `qem` mode fails on ROCm
with `HIPBLAS_STATUS_ALLOC_FAILED`. The solid remesh needs VRAM the TRELLIS models still hold,
and ComfyUI discards the cache of a failed prompt. So the script first runs a cheap `udf` pass
(always fits) to fill the cache, unloads the models (`/free`, cached outputs kept) and then runs
the `solid` pass, which only re-executes the remesh onwards (about a minute) and saves `art-production/<category>/<asset-id>/comfyui/<stamp>-trellis2.glb`
plus a JSON sidecar. With `--lowpoly` it then runs `art-production/blender/lowpoly.py --fit-only`,
which fits the model to the footprint and exports `<id>_lowpoly.glb` with JPEG textures. Existing results are skipped unless `--force`.

Resource guards: before each ComfyUI job and each Blender bake the script waits until the CPU is
below 90 °C, the GPU's hottest sensor below 85 °C and at least 12 GB RAM is free
(`--max-cpu-temp`, `--max-gpu-temp`, `--min-free-ram`). While a job runs, a watchdog interrupts it if the GPU stays at or above 102 °C or the CPU at
or above 95 °C for ~15 s (`--abort-gpu-temp`, `--abort-cpu-temp`); under sustained load this
GPU's junction runs ~95 °C (AMD limit 110 °C). Jobs run one at a time with a 120 s
cooldown (`--cooldown`), and the batch stops if free disk space falls below 40 GB
(`--min-free-disk`); Blender runs at `nice 10` with 8 threads (`--blender-threads`). Default server is
`http://127.0.0.1:8188`.

If ComfyUI changes node inputs, re-export the API file: load `trellis2-native.json` in the
ComfyUI UI and use *Export (API)*; keep the LoadImage (122), SaveGLB (272) and KSampler
(3, 12, 18, 23) node IDs or update them in the script.

## Input image guidance

Use one clear subject with the full object visible, a neutral uncluttered background, and a three-quarter view that reveals major surfaces. Avoid cropped extremities, overlapping objects, labels, dramatic lens distortion, motion blur, and tiny details. For vehicles, show the chassis, running gear, turret, and main weapon.

The mesh is an exploration/blockout, not a finished game asset. Artists must inspect and repair topology, establish production UVs/materials, set scale and pivots, add collision/LODs, and validate it in Godot. Create separate isolated references for hidden or ambiguous components.

## Troubleshooting

- **Missing nodes:** update ComfyUI first. Do not install unrelated custom-node packs at random.
- **Black images from Qwen-Image 2.1 on AMD:** start ComfyUI with `--force-upcast-attention`; without it the model returns NaNs.
- **Download stalls** (the `.incomplete` file stops growing): Hugging Face's Xet transfer can hang. Stop the script and run it again with `HF_HUB_DISABLE_XET=1`; plain HTTP resumes the partial file. Run it with the ComfyUI environment's Python, which has `huggingface_hub`.
- **Missing model:** verify the exact filename and folder, then restart ComfyUI or refresh its model list.
- **Out of memory:** reduce mesh/texture resolution where possible, close other GPU workloads, and consider a lower-memory supported model variant.
- **Poor geometry:** improve the source image. Single-image reconstruction cannot reliably infer fully occluded geometry.

## Upstream references

- [ComfyUI installation](https://docs.comfy.org/installation/overview)
- [TRELLIS.2 model card](https://huggingface.co/Comfy-Org/TRELLIS.2)
- [Pixal3D model card](https://huggingface.co/Comfy-Org/Pixal3D)
- [MoGe model card](https://huggingface.co/Comfy-Org/MoGe)
- [BiRefNet model card](https://huggingface.co/fashn-ai/BiRefNet)
- [PixelArtistry YouTube](https://www.youtube.com/@PixelArtistry_)
