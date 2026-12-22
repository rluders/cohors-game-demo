#!/usr/bin/env python3
"""Download models for Cohors' ComfyUI image-to-3D workflows."""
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
]
BACKENDS = {
    "trellis2": [
        ("Comfy-Org/TRELLIS.2", "diffusion_models/trellis_2_int8_convrot.safetensors", "diffusion_models"),
        ("Comfy-Org/TRELLIS.2", "clip_vision/dino_v3_vit_l.safetensors", "clip_vision"),
    ],
    "pixal3d": [
        ("Comfy-Org/Pixal3D", "diffusion_models/pixal3d_bf16.safetensors", "diffusion_models"),
        ("Comfy-Org/Pixal3D", "clip_vision/dino_v3_L_naf_fp32.safetensors", "clip_vision"),
    ],
}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("trellis2", "pixal3d", "both"), required=True)
    parser.add_argument("--comfyui-path", type=Path, required=True)
    parser.add_argument("--revision", default="main")
    args = parser.parse_args()
    root = args.comfyui_path.expanduser().resolve()
    if not (root / "models").is_dir():
        parser.error(f"{root} is missing a models/ directory; provide the ComfyUI root")
    selected = ("trellis2", "pixal3d") if args.backend == "both" else (args.backend,)
    files = list(SHARED)
    for backend in selected:
        files.extend(BACKENDS[backend])
    print(f"Downloading {len(files)} model files for: {', '.join(selected)}")
    print("Model files are large. Ensure adequate disk space and accept any upstream model terms.")
    for repo, filename, folder in files:
        destination = root / "models" / folder
        destination.mkdir(parents=True, exist_ok=True)
        print(f"\n{repo}/{filename} -> {destination}")
        try:
            hf_hub_download(repo_id=repo, filename=filename, revision=args.revision, local_dir=destination)
        except Exception as exc:
            print(f"Download failed: {exc}", file=sys.stderr)
            print("For gated models, accept the terms and authenticate with: hf auth login", file=sys.stderr)
            return 1
    print("\nDone. Restart ComfyUI or refresh its model lists.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
