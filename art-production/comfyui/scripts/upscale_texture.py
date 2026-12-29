#!/usr/bin/env python3
"""AI texture super-resolution through ComfyUI (RealESRGAN x4plus), for the model repair step.

    python3 art-production/comfyui/scripts/upscale_texture.py in.png out.png [--size 4096]

Upscales 4x with the model, then resamples (Lanczos) to --size so the result is a sharper texture at
the requested resolution rather than a bigger blurry one. Download the model first:
    uv run --with huggingface_hub python art-production/comfyui/scripts/download_models.py \
        --backend upscale --comfyui-path ~/ComfyUI-Shared
Uses the same thermal watchdog as image_to_3d.py.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import image_to_3d as i3  # noqa: E402

MODEL = "RealESRGAN_x4plus.pth"


def upscale(src: Path, dst: Path, size: int, server: str = "http://127.0.0.1:8188") -> Path:
    name = i3.upload(server, src, f"cohors_tex_{src.stem}.png")
    prompt = {
        "1": {"class_type": "LoadImage", "inputs": {"image": name}},
        "2": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": MODEL}},
        "3": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["2", 0], "image": ["1", 0]}},
        "4": {"class_type": "ImageScale", "inputs": {"image": ["3", 0], "upscale_method": "lanczos",
                                                      "width": size, "height": size, "crop": "disabled"}},
        "5": {"class_type": "SaveImage", "inputs": {"images": ["4", 0], "filename_prefix": "cohors_tex/up"}},
    }
    hist = i3.run(server, prompt, 1800)
    img = hist["outputs"]["5"]["images"][0]
    q = urllib.parse.urlencode({"filename": img["filename"], "subfolder": img["subfolder"], "type": img["type"]})
    dst.write_bytes(i3.http(server, f"/view?{q}"))
    return dst


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--size", type=int, default=4096)
    ap.add_argument("--server", default="http://127.0.0.1:8188")
    a = ap.parse_args()
    upscale(a.src, a.dst, a.size, a.server)
    print(json.dumps({"upscaled": str(a.dst), "size": a.size}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
