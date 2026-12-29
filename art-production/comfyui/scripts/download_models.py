#!/usr/bin/env python3
"""Download models for Cohors' ComfyUI workflows (image-to-3D, and local 2D with --backend qwen)."""
from pathlib import Path
import argparse
import sys

try:
    from huggingface_hub import hf_hub_download
except ImportError:
    raise SystemExit("Install dependency first: python -m pip install -U huggingface_hub")

SHARED = [
    ("Comfy-Org/TRELLIS.2", "vae/trellis_2_shape_vae_bf16.safetensors", "vae"),
    ("Comfy-Org/TRELLIS.2", "vae/trellis_2_texture_vae_bf16.safetensors", "vae"),
    ("Comfy-Org/MoGe", "geometry_estimation/moge_2_vitl_normal_fp16.safetensors", "geometry_estimation"),
    ("fashn-ai/BiRefNet", "birefnet.safetensors", "background_removal"),
    ("Comfy-Org/Pixal3D", "clip_vision/dino_v3_L_naf_fp32.safetensors", "clip_vision"),
]
BACKENDS = {
    "trellis2": [
        ("Comfy-Org/TRELLIS.2", "diffusion_models/trellis_2_int8_convrot.safetensors", "diffusion_models"),
    ],
    "pixal3d": [
        ("Comfy-Org/Pixal3D", "diffusion_models/pixal3d_int8_convrot.safetensors", "diffusion_models"),
    ],
    # local 2D: Qwen-Image 2.1 Edit (int8), ~17 GB; see standards/deliverables.toml [local]
    "qwen": [
        ("Comfy-Org/Qwen-Image-2.1", "diffusion_models/qwen_image_2.1_int8_convrot.safetensors", "diffusion_models"),
        ("Comfy-Org/Qwen-Image-2.1", "text_encoders/qwen3vl_8b_int8_convrot.safetensors", "text_encoders"),
        ("Comfy-Org/Qwen-Image-2.1", "vae/qwen_image_2.1_vae_bf16.safetensors", "vae"),
    ],
    # sound effects and music: Stable Audio 3 medium + T5Gemma encoder, ~10.4 GB
    # (Stability AI Community License: non-commercial use, outputs are ours; never redistribute the weights)
    "sa3": [
        ("Comfy-Org/stable-audio-3", "checkpoints/stable_audio_3_medium.safetensors", "checkpoints"),
        ("Comfy-Org/stable-audio-3", "text_encoders/t5gemma_b_b_ul2.safetensors", "text_encoders"),
    ],
    # texture super-resolution for the model repair step (blender/repair.py), ~64 MB
    "upscale": [
        ("lllyasviel/Annotators", "RealESRGAN_x4plus.pth", "upscale_models"),
    ],
}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("trellis2", "pixal3d", "both", "upscale", "qwen", "sa3"), required=True)
    parser.add_argument("--comfyui-path", type=Path, required=True)
    parser.add_argument("--revision", default="main")
    args = parser.parse_args()
    root = args.comfyui_path.expanduser().resolve()
    if not (root / "models").is_dir():
        parser.error(f"{root} is missing a models/ directory; provide the ComfyUI root")
    selected = ("trellis2", "pixal3d") if args.backend == "both" else (args.backend,)
    files = [] if args.backend in ("upscale", "qwen", "sa3") else list(SHARED)
    for backend in selected:
        files.extend(BACKENDS[backend])
    print(f"Downloading {len(files)} model files for: {', '.join(selected)}")
    print("Model files are large. Ensure adequate disk space and accept any upstream model terms.")
    for repo, filename, folder in files:
        destination = root / "models" / folder
        destination.mkdir(parents=True, exist_ok=True)
        # hf_hub_download keeps the repo sub-path under local_dir; avoid models/vae/vae/...
        local_dir = root / "models" if filename.startswith(folder + "/") else destination
        if (destination / Path(filename).name).exists():
            print(f"\n{repo}/{filename}: already present")
            continue
        print(f"\n{repo}/{filename} -> {destination}")
        try:
            hf_hub_download(repo_id=repo, filename=filename, revision=args.revision, local_dir=local_dir)
        except Exception as exc:
            print(f"Download failed: {exc}", file=sys.stderr)
            print("For gated models, accept the terms and authenticate with: hf auth login", file=sys.stderr)
            return 1
    print("\nDone. Restart ComfyUI or refresh its model lists.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
