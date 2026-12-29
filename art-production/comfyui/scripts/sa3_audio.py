#!/usr/bin/env python3
"""Generate sound candidates with Stable Audio 3 medium in ComfyUI.

Prompts live in art-production/audio/sa3-prompts.toml (one table per game audio event). Each clip is saved
as art-production/audio/sa3/<event>/<event>-<stamp>-s<seed>.flac with a provenance JSON, and appears in
the review board's "To review" column. Nothing goes into assets/ until the owner approves it.

    python3 art-production/comfyui/scripts/sa3_audio.py                 # every event, 2 seeds
    python3 art-production/comfyui/scripts/sa3_audio.py ambience_basin --seeds 4

Needs ComfyUI running with the models from download_models.py --backend sa3 (on ROCm start it with
--force-upcast-attention). Uses the same temperature and RAM guards as image_to_3d.py.
Licence: Stability AI Community License (non-commercial); outputs are ours. Credit "Powered by Stability AI".
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import tomllib
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import image_to_3d as base  # noqa: E402  (http, run, wait_safe)

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
WORKFLOW = HERE.parent / "workflows" / "sa3-txt2audio.api.json"
PROMPTS = REPO / "art-production" / "audio" / "sa3-prompts.toml"
OUT = REPO / "art-production" / "audio" / "sa3"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("events", nargs="*", help="event names from sa3-prompts.toml (default: all)")
    ap.add_argument("--seeds", type=int, default=2, help="variants per event")
    ap.add_argument("--first-seed", type=int, default=7)
    ap.add_argument("--steps", type=int, default=8)
    ap.add_argument("--server", default="http://127.0.0.1:8188")
    ap.add_argument("--max-cpu-temp", type=float, default=89)
    ap.add_argument("--max-gpu-temp", type=float, default=85)
    ap.add_argument("--min-free-ram", type=float, default=12)
    a = ap.parse_args()
    table = tomllib.loads(PROMPTS.read_text())
    events = a.events or list(table)
    unknown = [e for e in events if e not in table]
    if unknown:
        raise SystemExit(f"unknown events {unknown}; have {list(table)}")
    graph0 = {k: v for k, v in json.loads(WORKFLOW.read_text()).items() if not k.startswith("_")}
    guards = argparse.Namespace(max_cpu_temp=a.max_cpu_temp, max_gpu_temp=a.max_gpu_temp, min_free_ram=a.min_free_ram)
    for ev in events:
        spec = table[ev]
        for seed in range(a.first_seed, a.first_seed + a.seeds):
            graph = json.loads(json.dumps(graph0))
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            graph["5"]["inputs"]["text"] = spec["prompt"]
            graph["12"]["inputs"]["seconds"] = float(spec["seconds"])
            graph["8"]["inputs"].update(seed=seed, steps=a.steps)
            graph["11"]["inputs"]["filename_prefix"] = f"cohors_audio/{ev}-{stamp}-s{seed}"
            base.wait_safe(guards)
            t0 = time.time()
            hist = base.run(a.server, graph, timeout=1200)
            clips = [f for o in hist.get("outputs", {}).values() for f in o.get("audio", [])]
            if not clips:
                print(f"{ev} seed {seed}: no audio in the ComfyUI output")
                continue
            f = clips[0]
            q = f"/view?filename={f['filename']}&subfolder={f.get('subfolder', '')}&type={f.get('type', 'output')}"
            d = OUT / ev
            d.mkdir(parents=True, exist_ok=True)
            dst = d / f"{ev}-{stamp}-s{seed}.flac"
            dst.write_bytes(base.http(a.server, q))
            dst.with_suffix(".json").write_text(json.dumps({
                "event": ev, "status": "candidate", "model": "stable_audio_3_medium (Stability AI Community License)",
                "seed": seed, "steps": a.steps, "seconds": spec["seconds"], "prompt": spec["prompt"],
                "render_seconds": round(time.time() - t0), "workflow": str(WORKFLOW.relative_to(REPO)),
                "credits": "Powered by Stability AI; graph adapted from Pixaroma Ep19"}, indent=2))
            print(f"saved {dst.relative_to(REPO)} ({time.time() - t0:.0f}s)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
