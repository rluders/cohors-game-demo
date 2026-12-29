#!/usr/bin/env python3
"""Local 2D reference jobs with Qwen-Image 2.1 Edit in ComfyUI (Cohors reference standard).

Jobs (prompt templates in art-production/standards/templates/qwen-<job>.txt):
    turnaround  CON-03: FRONT | LEFT | BACK | RIGHT row, 4096x1024, from the hero
    parts       CON-08: part grid, 2048x2048, from the hero
    line        CON-06 alternative: clean line art of the input, same size as the input
    hero        CON-02 of a new asset, from the hero of a related one (--image) and --brief, a sentence or two
    tile        TEX-01 alternative: seamless tileable texture, 1024x1024, from a swatch

    python3 art-production/comfyui/scripts/qwen_edit.py --check
    python3 art-production/comfyui/scripts/qwen_edit.py O-CLN-BLD-02 turnaround [--image refs/hero.png] [--seed 7]

Outputs go to art-production/<category>/<id>/comfyui2d/<stamp>-<job>.png with a provenance JSON. They are
candidates: compare them by eye with the authored images before anything replaces a ChatGPT slot
(pilot steps: website/content/asset-production/deliverable-standard.mdx). Uses the same temperature
and RAM guards as image_to_3d.py. Run only when the machine is free (VMs and benchmarks first).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import tomllib
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import image_to_3d as base  # noqa: E402  (http, upload, run, sensors)

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
ART = REPO / "art-production"
WORKFLOW = HERE.parent / "workflows" / "qwen21-edit.api.json"
TEMPLATES = ART / "standards" / "templates"
STANDARD = tomllib.loads((ART / "standards" / "deliverables.toml").read_text())
SIZES = {"turnaround": (4096, 1024), "parts": (2048, 2048), "tile": (1024, 1024)}
NOTES = {
    "buildings": "Front is the side with the main entrance (lower right in image 1); left side is the side at "
                 "lower left of image 1. Show the full tile pad under the building in every view.",
    "vehicles": "Front is the direction of travel. Wheels or tracks touch the ground line in every view.",
    "units": "Relaxed A-pose, arms about 45 degrees down, weapon or tool in its normal carry position, head "
             "facing the same way as the body in every view.",
}
EXAMPLES = {"O": "tusks, horns, banners, lamps, crates, barrels, racks, chains, hoists, ropes",
            "H": "antennas, lamps, vents, doors, crates, cranes, dishes, signs, pipes"}


def template(job: str) -> str:
    lines = (TEMPLATES / f"qwen-{job}.txt").read_text().splitlines()
    return " ".join(l.strip() for l in lines if l.strip() and not l.lstrip().startswith("#"))


def asset_dir(aid: str) -> Path:
    for cat in ("buildings", "vehicles", "characters", "units", "environments"):
        d = ART / cat / aid.lower()
        if d.is_dir():
            return d
    raise SystemExit(f"no art-production folder for {aid}")


def name_of(aid: str) -> str:
    for f in (REPO / "website/content").rglob("*.mdx"):
        for line in f.read_text().splitlines():
            if line.startswith(f"### {aid} \u2014"):
                return line.split("\u2014", 1)[1].replace("[!toc]", "").strip()
    return aid


def check(server: str) -> int:
    """Print the input spec of every node class the graph uses; flag missing classes and models."""
    graph = {k: v for k, v in json.loads(WORKFLOW.read_text()).items() if not k.startswith("_")}
    info = json.loads(base.http(server, "/object_info"))
    bad = 0
    for nid, n in graph.items():
        spec = info.get(n["class_type"])
        if not spec:
            print(f"MISSING node class {n['class_type']} (node {nid})")
            bad += 1
            continue
        req = list(spec["input"].get("required", {})) + list(spec["input"].get("optional", {}))
        extra = [k for k in n["inputs"] if k.split(".")[0] not in req]
        print(f"{nid} {n['class_type']}: accepts {req}" + (f"  UNKNOWN {extra}" if extra else ""))
        bad += bool(extra)
        for k, v in n["inputs"].items():
            choices = spec["input"].get("required", {}).get(k, [None])[0]
            if isinstance(v, str) and isinstance(choices, list) and choices and v not in choices:
                print(f"   {k} = {v!r} not available (have {choices[:6]}…)")
                bad += 1
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("asset", nargs="?")
    ap.add_argument("job", nargs="?", choices=["turnaround", "parts", "line", "tile", "hero"])
    ap.add_argument("--image", type=Path, help="input image (default: refs/hero.png, or refs/mat-01.png for tile)")
    ap.add_argument("--brief", default="", help="hero: what the new asset looks like")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--steps", type=int, default=25)
    ap.add_argument("--server", default="http://127.0.0.1:8188")
    ap.add_argument("--check", action="store_true", help="validate the graph against the running ComfyUI and exit")
    ap.add_argument("--max-cpu-temp", type=float, default=89)
    ap.add_argument("--max-gpu-temp", type=float, default=85)
    ap.add_argument("--min-free-ram", type=float, default=16)
    a = ap.parse_args()
    if a.check:
        return check(a.server)
    if not (a.asset and a.job):
        ap.error("asset and job are required (or --check)")
    aid = a.asset.upper()
    d = asset_dir(aid)
    cat = {"characters": "units"}.get(d.parent.name, d.parent.name)
    if a.job == "hero" and not (a.image and a.brief):
        ap.error("hero needs --image and --brief")
    img = a.image or d / "refs" / ("mat-01.png" if a.job == "tile" else "hero.png")
    if not img.is_absolute() and not img.exists():
        img = d / img
    if not img.exists():
        raise SystemExit(f"no input image {img}; run derive_refs.py first or pass --image")
    w, h = SIZES.get(a.job) or Image.open(img).size
    w, h = (w // 32 * 32, h // 32 * 32)
    prompt = template(a.job).format(name=name_of(aid), brief=a.brief, category_note=NOTES.get(cat, ""),
                                    examples=EXAMPLES.get(aid[0], EXAMPLES["H"]))
    graph = {k: v for k, v in json.loads(WORKFLOW.read_text()).items() if not k.startswith("_")}
    iw, ih = Image.open(img).size
    s = (1024 * 1024 / (iw * ih)) ** 0.5                       # input at about 1 MP, multiples of 32
    graph["5"]["inputs"]["image"] = base.upload(a.server, img, f"cohors_{aid.lower()}_{a.job}_in.png")
    graph["6"]["inputs"].update(width=int(iw * s) // 32 * 32, height=int(ih * s) // 32 * 32)
    graph["7"]["inputs"]["prompt"] = prompt
    graph["8"]["inputs"].update(width=w, height=h)
    graph["9"]["inputs"].update(seed=a.seed, steps=a.steps)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    graph["11"]["inputs"]["filename_prefix"] = f"cohors2d/{aid.lower()}-{a.job}-{stamp}"
    base.wait_safe(argparse.Namespace(max_cpu_temp=a.max_cpu_temp, max_gpu_temp=a.max_gpu_temp, min_free_ram=a.min_free_ram))
    t0 = time.time()
    hist = base.run(a.server, graph, timeout=1800)
    imgs = [f for o in hist.get("outputs", {}).values() for f in o.get("images", [])]
    if not imgs:
        raise SystemExit("no image in the ComfyUI output")
    f = imgs[0]
    q = f"/view?filename={f['filename']}&subfolder={f.get('subfolder', '')}&type={f.get('type', 'output')}"
    out = d / "comfyui2d"
    out.mkdir(exist_ok=True)
    png = out / f"{stamp}-{a.job}.png"
    png.write_bytes(base.http(a.server, q))
    (out / f"{stamp}-{a.job}.json").write_text(json.dumps({
        "asset_id": aid, "job": a.job, "status": "candidate", "input": str(img.relative_to(REPO)) if img.is_relative_to(REPO) else str(img),
        "model": STANDARD["local"]["model"], "seed": a.seed, "steps": a.steps, "size": [w, h],
        "prompt": prompt, "seconds": round(time.time() - t0), "workflow": str(WORKFLOW.relative_to(REPO)),
        "credits": "graph adapted from Pixaroma (Ep36) and PixelArtistry Pixal3D multi-view workflows"}, indent=2))
    print(f"saved {png.relative_to(REPO)} ({time.time() - t0:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
