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

## Input image guidance

Use one clear subject with the full object visible, a neutral uncluttered background, and a three-quarter view that reveals major surfaces. Avoid cropped extremities, overlapping objects, labels, dramatic lens distortion, motion blur, and tiny details. For vehicles, show the chassis, running gear, turret, and main weapon.

The mesh is an exploration/blockout, not a finished game asset. Artists must inspect and repair topology, establish production UVs/materials, set scale and pivots, add collision/LODs, and validate it in Godot. Create separate isolated references for hidden or ambiguous components.

## Troubleshooting

- **Missing nodes:** update ComfyUI first. Do not install unrelated custom-node packs at random.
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
