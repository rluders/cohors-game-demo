#!/usr/bin/env python3
"""Queue Cohors hero images through the TRELLIS.2 ComfyUI workflow and collect the GLBs.

    python art-production/comfyui/scripts/image_to_3d.py 'H-DOM-BLD-*' [--server http://127.0.0.1:8188]
        [--seed 42] [--force] [--lowpoly]

For each asset the newest `hero01` image (art-production/<category>/<asset-id>/chatgpt/) is
uploaded to ComfyUI, run through workflows/trellis2-native.api.json and the resulting dense,
textured GLB is saved to art-production/<category>/<asset-id>/comfyui/<stamp>-trellis2.glb with a
JSON sidecar (source image, seeds, workflow, status "review"). With --lowpoly the Blender step
(art-production/blender/lowpoly.py, Flatpak Blender) runs right after each mesh.

Runs one job at a time; ComfyUI itself serialises GPU work. Stdlib only.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
ART = REPO / "art-production"
WORKFLOW = HERE.parent / "workflows" / "trellis2-native.api.json"
CATEGORIES = ("buildings", "characters", "vehicles")
LOAD_IMAGE, SAVE_GLB, DECIMATE = "122", "272", "186"
SEED_NODES = ("3", "12", "18", "23")
SMOOTH_NODES = ("238", "260")
TEXTURE_SIZE = "288"
REMESH = "241"
UPSAMPLE = "94"  # Trellis2UpsampleStage
MESH_INFO, VOXEL_COLORS = "202", "93"  # GetMeshInfo(dense shape mesh), VaeDecodeTextureTrellis
PRIME_TARGETS = (MESH_INFO, VOXEL_COLORS)


def brief_size(aid: str) -> dict:
    """Size from the asset's generation prompt ("Scale: about 3.8 m long ... 2.3 m tall")."""
    for f in (REPO / "website/content").rglob("*.mdx"):
        t = f.read_text()
        m = re.search(rf"^### {re.escape(aid)} \u2014.*?(?=^### |\Z)", t, re.M | re.S)
        if not m:
            continue
        out = {}
        for key in ("long", "tall"):
            v = re.search(rf"about ([\d.]+) m {key}", m.group(0)) or re.search(rf"([\d.]+) m {key}", m.group(0))
            if v:
                out[key] = float(v.group(1))
        return out
    return {}


BUDGET_BY_AREA = ((25, 8000), (36, 10000), (49, 12000), (64, 15000))


def building_budget(aid: str) -> int | None:
    """Triangle budget from the footprint in the building stat baseline (same table as ai_produce)."""
    page = REPO / "website/content/game-design/buildings/building-stat-baseline.mdx"
    if not page.exists():
        return None
    for line in page.read_text().splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if aid not in cells:
            continue
        for c in cells:
            m = re.fullmatch(r"(\d+)\s*[x\u00d7]\s*(\d+)", c)
            if m:
                area = int(m.group(1)) * int(m.group(2))
                return next((b for a, b in BUDGET_BY_AREA if area <= a), BUDGET_BY_AREA[-1][1])
    return None


VIEW_NAMES = ("front", "left", "back", "right")
SINGLE_VIEW_NODES = ("122", "192", "193", "248", "303", "305", "302", "55", "56", "242", "301")


def multiview(prompt: dict, a, aid: str) -> None:
    """Swap the single-image TRELLIS.2 conditioning for Pixal3D multi-view (same downstream graph)."""
    for n in SINGLE_VIEW_NODES:
        prompt.pop(n, None)
    cond = {"clip_vision_model": ["15", 0], "fov": a.fov}
    for i, v in enumerate(VIEW_NAMES):
        f = a.views / f"{v}.png"
        if f.exists():
            nid = str(9100 + i)
            prompt[nid] = {"class_type": "LoadImage",
                           "inputs": {"image": upload(a.server, f, f"cohors_{aid.lower()}_mv_{v}.png")}}
            cond[v] = [nid, 0]
    prompt["308"] = {"class_type": "Pixal3DMultiViewConditioning", "inputs": cond}
    prompt["40"]["inputs"]["unet_name"] = a.mv_unet
    # drop anything still wired to a removed node (previews of the single-image path)
    changed = True
    while changed:
        changed = False
        for k in list(prompt):
            if any(isinstance(v, list) and len(v) == 2 and isinstance(v[0], str) and v[0] not in prompt
                   for v in prompt[k]["inputs"].values()):
                prompt.pop(k)
                changed = True


def ancestors(prompt: dict, targets) -> dict:
    """Sub-prompt with the target nodes and everything they depend on (same IDs and inputs)."""
    keep, stack = set(), list(targets)
    while stack:
        n = stack.pop()
        if n in keep:
            continue
        keep.add(n)
        stack += [v[0] for v in prompt[n]["inputs"].values() if isinstance(v, list) and len(v) == 2 and isinstance(v[0], str)]
    return {n: json.loads(json.dumps(prompt[n])) for n in keep}
# game-ready face budgets per category (provisional; see website Reference Set page)
FACES = {"buildings": 12000, "characters": 6000, "vehicles": 10000}


def sensors() -> dict[str, float]:
    """Hottest CPU (k10temp/coretemp) and GPU (amdgpu junction/edge) temps in C, free RAM in GB."""
    out = {"cpu": 0.0, "gpu": 0.0}
    for h in Path("/sys/class/hwmon").glob("hwmon*"):
        try:
            name = (h / "name").read_text().strip()
        except OSError:
            continue
        key = "cpu" if name in ("k10temp", "coretemp", "zenpower") else "gpu" if name in ("amdgpu", "nvidia") else None
        if not key:
            continue
        for t in h.glob("temp*_input"):
            try:
                out[key] = max(out[key], int(t.read_text()) / 1000)
            except (OSError, ValueError):
                pass
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            out["ram_gb"] = int(line.split()[1]) / 1e6
    return out


def wait_safe(a) -> None:
    """Block until CPU/GPU are below their limits and enough RAM is free."""
    while True:
        s = sensors()
        hot = [f"{k} {s[k]:.0f}C" for k, lim in (("cpu", a.max_cpu_temp), ("gpu", a.max_gpu_temp)) if s[k] >= lim]
        low = s.get("ram_gb", 99) < a.min_free_ram
        if not hot and not low:
            return
        why = ", ".join(hot + ([f"free RAM {s['ram_gb']:.1f} GB"] if low else []))
        print(f"  guard: {why}; waiting 60s", flush=True)
        time.sleep(60)


def check_disk(a) -> None:
    """Stop the batch (not wait) when free disk space drops below the floor."""
    import shutil

    free = shutil.disk_usage(REPO).free / 1e9
    if free < a.min_free_disk:
        raise SystemExit(f"stopping: only {free:.0f} GB free on disk (floor {a.min_free_disk:.0f} GB)")


def assets(any_dir: bool = False) -> dict[str, Path]:
    """Asset folders with a hero01 image (any asset folder when the image is given with --image)."""
    out = {}
    for cat in CATEGORIES:
        for d in sorted((ART / cat).glob("*")):
            if d.is_dir() and (any_dir or list((d / "chatgpt").glob("*-hero01-*.png"))):
                out[d.name.upper()] = d
    return out


def http(server: str, path: str, data: bytes | None = None, headers: dict | None = None) -> bytes:
    req = urllib.request.Request(server + path, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def upload(server: str, img: Path, name: str) -> str:
    boundary = uuid.uuid4().hex
    body = b"".join([
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{name}\"\r\n"
        "Content-Type: image/png\r\n\r\n".encode(), img.read_bytes(), f"\r\n--{boundary}--\r\n".encode()])
    r = json.loads(http(server, "/upload/image", body, {"Content-Type": f"multipart/form-data; boundary={boundary}"}))
    return (r.get("subfolder") + "/" if r.get("subfolder") else "") + r["name"]


ABORT = {"gpu": 102.0, "cpu": 95.0}  # in-job watchdog limits (C), set from args in main()


def run(server: str, prompt: dict, timeout: int) -> dict:
    cid = uuid.uuid4().hex
    r = json.loads(http(server, "/prompt", json.dumps({"prompt": prompt, "client_id": cid}).encode(),
                        {"Content-Type": "application/json"}))
    if r.get("node_errors"):
        raise RuntimeError(f"node errors: {r['node_errors']}")
    pid, t0, hot = r["prompt_id"], time.time(), 0
    while time.time() - t0 < timeout:
        sn = sensors()
        hot = hot + 1 if sn["gpu"] >= ABORT["gpu"] or sn["cpu"] >= ABORT["cpu"] else 0
        if hot >= 3:  # ~15 s above the limit: stop the GPU job
            http(server, "/interrupt", b"", {})
            raise RuntimeError(f"thermal abort: cpu {sn['cpu']:.0f}C gpu {sn['gpu']:.0f}C")
        h = json.loads(http(server, f"/history/{pid}"))
        if pid in h:
            st = h[pid].get("status", {})
            if st.get("status_str") == "error":
                msgs = [m for m in st.get("messages", []) if m[0] == "execution_error"]
                raise RuntimeError(f"execution error: {msgs[-1][1].get('exception_message') if msgs else st}")
            if st.get("completed"):
                return h[pid]
        time.sleep(5)
    raise TimeoutError(f"prompt {pid} not done after {timeout}s")


def glb_files(hist: dict) -> list[dict]:
    files = []
    for out in hist.get("outputs", {}).values():
        for v in out.values():
            if isinstance(v, list):
                files += [f for f in v if isinstance(f, dict) and str(f.get("filename", "")).endswith(".glb")]
    return files


def build_prompt(base: dict, a, aid: str, faces: int, image: str | None) -> dict:
    """The API prompt for one job. `a` holds the generation options of main(); `image` is the uploaded
    input name (unused with a.views, whose files multiview() uploads). Shared with the asset factory."""
    prompt = json.loads(json.dumps(base))
    if a.views:
        multiview(prompt, a, aid)
    else:
        prompt[LOAD_IMAGE]["inputs"]["image"] = image
        if a.pixal:
            prompt["308"] = {"class_type": "Pixal3DConditioning", "inputs": {
                "clip_vision_model": ["15", 0], "image": ["305", 0], "camera_angle_x": ["242", 0]}}
            prompt["40"]["inputs"]["unet_name"] = a.pixal_unet
    for i, n in enumerate(SEED_NODES):
        prompt[n]["inputs"]["seed"] = a.seed + i
    prompt[SAVE_GLB]["inputs"]["filename_prefix"] = f"cohors/{aid.lower()}" + (f"_{a.part}" if a.part else "")
    prompt[DECIMATE]["inputs"]["target_face_count"] = faces
    prompt[TEXTURE_SIZE]["inputs"]["value"] = a.tex
    prompt[UPSAMPLE]["inputs"]["target_resolution"] = a.upsample
    rm = prompt[REMESH]["inputs"]
    for k in [k for k in rm if k.startswith("sign_mode.")]:
        del rm[k]
    rm["sign_mode"] = a.remesh
    rm["resolution"] = a.remesh_res
    if a.remesh == "solid":
        rm.update({"sign_mode.fill": 20.0, "sign_mode.qef": False})  # qef=True hit HIPBLAS alloc errors on 24 GB
    else:
        rm.update({"sign_mode.qef": False, "sign_mode.drop_inverted_components": False,
                   "sign_mode.drop_enclosed_components": False})
    dm = prompt[DECIMATE]["inputs"]
    for k in [k for k in dm if k.startswith("placement_mode.")]:
        del dm[k]
    dm["placement_mode"] = a.decimate
    if a.decimate == "qem":
        dm.update({"placement_mode.line_quadric_weight": 1.0, "placement_mode.feature_edge_quadric_weight": 10.0,
                   "placement_mode.feature_edge_min_dihedral_deg": 30.0, "placement_mode.clamp_v_to_edge": True})
    for n in SMOOTH_NODES:
        prompt[n]["inputs"]["crease_angle"] = a.crease
    return prompt


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("patterns", nargs="*", default=["*"])
    ap.add_argument("--server", default="http://127.0.0.1:8188")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--timeout", type=int, default=3600)
    ap.add_argument("--force", action="store_true", help="rerun even if a trellis2 GLB exists")
    ap.add_argument("--image", type=Path, help="use this image instead of the newest hero01 (one asset; for parts)")
    ap.add_argument("--part", help="part name: output goes to <asset>/parts/<part>/, no low-poly or repair")
    ap.add_argument("--no-repair", action="store_true", help="skip blender/repair.py + review.py after low-poly")
    ap.add_argument("--lowpoly", action="store_true", help="run Blender lowpoly.py after each mesh")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--views", type=Path, help="multi-view mode: folder with front/left/back/right.png from "
                    "prep_views.py (square, black background, one scale); uses Pixal3D multi-view")
    ap.add_argument("--fov", type=float, default=20.0, help="Pixal3D multi-view rig FOV (ortho sheets: 20)")
    ap.add_argument("--mv-unet", default="pixal3d_multiview_int8_convrot.safetensors")
    ap.add_argument("--pixal", action="store_true", help="single-image Pixal3D (pixel-aligned to the hero "
                    "camera; FOV from MoGe) instead of TRELLIS.2 conditioning")
    ap.add_argument("--pixal-unet", default="pixal3d_int8_convrot.safetensors")
    ap.add_argument("--crease", type=float, default=35.0, help="MeshSmoothNormals crease angle (deg); "
                    "180 smooths every edge, ~35 keeps hard-surface edges sharp")
    ap.add_argument("--height", type=float, help="target height in m for units/vehicles (lowpoly.py default 2.0)")
    ap.add_argument("--faces", type=int, help="DecimateMesh target inside ComfyUI; default per category "
                    "(buildings 12000, characters 6000, vehicles 10000); 300000 = dense source mesh")
    ap.add_argument("--tex", type=int, default=2048, help="UV/bake texture size inside ComfyUI")
    ap.add_argument("--remesh", choices=("solid", "udf"), default="solid",
                    help="solid removes double shells around thin parts (needed for clean decimation)")
    ap.add_argument("--decimate", choices=("qem", "midpoint"), default="midpoint",
                    help="qem (edge-weighted) fails with HIPBLAS alloc errors on ROCm; midpoint is the default")
    ap.add_argument("--upsample", type=int, default=1024, help="Trellis2UpsampleStage target resolution; the "
                    "workflow's 1536 OOMs in the shape decode on large buildings with 24 GB and is ~2x slower")
    ap.add_argument("--remesh-res", type=int, default=512, help="RemeshMesh voxel resolution (768 OOMs in solid mode)")
    ap.add_argument("--cooldown", type=int, default=120, help="seconds to idle between jobs")
    ap.add_argument("--max-cpu-temp", type=float, default=90.0)
    ap.add_argument("--max-gpu-temp", type=float, default=85.0, help="hottest amdgpu sensor (junction)")
    ap.add_argument("--abort-gpu-temp", type=float, default=102.0, help="interrupt a running job at this GPU temp")
    ap.add_argument("--abort-cpu-temp", type=float, default=95.0, help="interrupt a running job at this CPU temp")
    ap.add_argument("--min-free-ram", type=float, default=12.0, help="GB of MemAvailable required to start")
    ap.add_argument("--blender-threads", type=int, default=8)
    ap.add_argument("--min-free-disk", type=float, default=40.0, help="GB free required; batch stops below")
    a = ap.parse_args()

    ABORT.update(gpu=a.abort_gpu_temp, cpu=a.abort_cpu_temp)
    base = json.loads(WORKFLOW.read_text())
    todo = {k: v for k, v in assets(any_dir=bool(a.image)).items() if any(fnmatch.fnmatch(k, p.upper()) for p in a.patterns)}
    if not todo:
        print("no assets with hero01 images match", a.patterns)
        return 1
    if (a.image or a.part) and len(todo) != 1:
        print("--image/--part need exactly one asset", list(todo))
        return 1
    for aid, d in todo.items():
        out = d / "parts" / a.part if a.part else d / "comfyui"
        faces = a.faces or (d.parent.name == "buildings" and building_budget(aid)) or FACES[d.parent.name]
        tag = (f"pixal3dmv-f{faces}" if a.views else f"pixal3d-f{faces}" if a.pixal else f"trellis2-f{faces}")
        if not a.force and list(out.glob(f"*-{tag}.glb")):
            print(f"{aid}: {tag} GLB exists, skip (use --force)")
            continue
        hero = a.image.resolve() if a.image else sorted((d / "chatgpt").glob("*-hero01-*.png"))[-1]
        print(f"{aid}: {hero.relative_to(REPO)}", flush=True)
        if a.dry_run:
            continue
        check_disk(a)
        wait_safe(a)
        image = None if a.views else upload(a.server, hero, f"cohors_{aid.lower()}_{a.part or 'hero01'}.png")
        prompt = build_prompt(base, a, aid, faces, image)
        t0 = time.time()

        def unload():
            http(a.server, "/free", json.dumps({"unload_models": True, "free_memory": False}).encode(),
                 {"Content-Type": "application/json"})
            time.sleep(10)

        hist = None
        try:
            if a.remesh == "solid":
                # The solid remesh needs VRAM the TRELLIS models still hold, and ComfyUI drops the
                # cache of a failed prompt. So: prime the cache with a cheap udf pass (always fits),
                # unload the models (cached outputs survive), then run the solid pass: only the
                # remesh onwards executes again.
                # Prime only the diffusion + VAE decode nodes (dense shape mesh and voxel colours);
                # the bakes over the 30M-face mesh do not fit while the models are loaded.
                prime = ancestors(prompt, PRIME_TARGETS)
                prime["9001"] = {"class_type": "PreviewAny", "inputs": {"source": [MESH_INFO, 1]}}
                prime["9002"] = {"class_type": "PreviewAny", "inputs": {"source": [VOXEL_COLORS, 0]}}
                run(a.server, prime, a.timeout)
                print(f"  primed cache ({time.time() - t0:.0f}s); unloading models for the solid remesh", flush=True)
                unload()
            for attempt in (1, 2):
                try:
                    hist = run(a.server, prompt, a.timeout)
                    break
                except Exception as e:
                    if attempt == 1 and ("out of memory" in str(e) or "ALLOC_FAILED" in str(e)):
                        print("  GPU out of memory; unloading models and retrying once", flush=True)
                        unload()
                        continue
                    raise
        except Exception as e:  # keep going with the next asset
            print(f"  failed: {e}", flush=True)
        if hist is None:
            continue
        files = glb_files(hist)
        if not files:
            print("  no GLB in outputs", flush=True)
            continue
        f = next((x for x in files if x.get("subfolder", "").startswith("cohors")), files[-1])
        q = urllib.parse.urlencode({"filename": f["filename"], "subfolder": f.get("subfolder", ""), "type": f.get("type", "output")})
        out.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        glb = out / f"{stamp}-{tag}.glb"
        glb.write_bytes(http(a.server, f"/view?{q}"))
        glb.with_suffix(".json").write_text(json.dumps({
            "asset_id": aid, "kind": tag, "status": "review", "target_faces": faces, "texture": a.tex, "crease": a.crease, "upsample": a.upsample, "remesh": a.remesh, "remesh_res": a.remesh_res, "decimate": a.decimate,
            "source_image": str(hero.relative_to(REPO)),
            "views": (json.loads((a.views / "views.json").read_text()) | {"dir": str(a.views)}) if a.views else None,
            "fov": a.fov if a.views else None, "workflow": str(WORKFLOW.relative_to(REPO)),
            "seeds": {n: a.seed + i for i, n in enumerate(SEED_NODES)}, "seconds": round(time.time() - t0),
            "note": "Dense image-to-3D mesh; source for the low-poly bake, not a game asset.",
        }, indent=2) + "\n")
        print(f"  saved {glb.relative_to(REPO)} ({glb.stat().st_size / 1e6:.1f} MB, {time.time() - t0:.0f}s)", flush=True)
        if a.lowpoly and not a.part:
            wait_safe(a)
            cmd = ["nice", "-n", "10", "flatpak", "run", f"--filesystem={REPO}", "org.blender.Blender", "-b",
                   "-t", str(a.blender_threads), "--python",
                   str(ART / "blender/lowpoly.py"), "--", "--asset", aid, "--input", str(glb)]
            if faces < 100000:
                cmd.append("--fit-only")
            size = brief_size(aid)
            if a.height:
                cmd += ["--height", str(a.height)]
            elif d.parent.name == "vehicles" and "long" in size:
                cmd += ["--length", str(size["long"])]
            elif "tall" in size:
                cmd += ["--height", str(size["tall"])]
            r = subprocess.run(cmd, capture_output=True, text=True)
            lines = [l for l in (r.stdout + r.stderr).splitlines() if l.startswith("LOWPOLY") or "Error" in l and "OpenColorIO" not in l]
            print("  " + ("\n  ".join(lines) or f"blender exit {r.returncode}"), flush=True)
            if r.returncode == 0 and (d.parent.name == "buildings" or f'"{aid}"' in (ART / "blender/addparts.py").read_text()):
                cmd = cmd[:cmd.index("--python") + 1] + [str(ART / "blender/addparts.py"), "--", "--asset", aid]
                r = subprocess.run(cmd, capture_output=True, text=True)
                lines = [l for l in (r.stdout + r.stderr).splitlines()
                         if l.startswith("ADDPARTS") or "Error" in l and "OpenColorIO" not in l]
                print("  " + ("\n  ".join(lines) or f"addparts exit {r.returncode}"), flush=True)
            if r.returncode == 0 and not a.no_repair:
                # QA: re-UV, hero-projected texture, bake; then the review metrics (playbook steps 3-4)
                base = cmd[:cmd.index("--python") + 1]
                for script, tag in (("repair.py", "REPAIR"), ("review.py", "REVIEW")):
                    r = subprocess.run(base + [str(ART / "blender" / script), "--", "--asset", aid],
                                       capture_output=True, text=True)
                    lines = [l for l in (r.stdout + r.stderr).splitlines()
                             if l.startswith(tag) or "camera fit" in l or "Error" in l and "OpenColorIO" not in l]
                    print("  " + ("\n  ".join(lines) or f"{script} exit {r.returncode}"), flush=True)
        s = sensors()
        print(f"  sensors: cpu {s['cpu']:.0f}C gpu {s['gpu']:.0f}C free RAM {s.get('ram_gb', 0):.0f} GB; "
              f"cooldown {a.cooldown}s", flush=True)
        time.sleep(a.cooldown)
    return 0


if __name__ == "__main__":
    sys.exit(main())
