"""Stage 01: image to 3D through WF-01, with the prompt builder that image_to_3d.py uses."""
from __future__ import annotations

import sys
from types import SimpleNamespace

from ..comfy import ComfyError, is_oom

METHODS = {"multiview": "Pixal3D multi-view", "pixal": "Pixal3D from the hero image", "trellis": "TRELLIS.2 from one image"}
LIMITS = {"seed": (0, 2**31), "faces": (2000, 600_000), "tex": (512, 4096), "remesh_res": (128, 512), "upsample": (512, 1024)}
DEFAULTS = {"seed": 42, "faces": 300_000, "tex": 2048, "remesh_res": 512, "upsample": 1024, "remesh": "solid"}
ORBIT, RENDER, SHOT = "9201", "9202", "9203"


def options(params: dict, weapon: bool = False, method: str = "multiview") -> dict:
    """Checked generation options with defaults."""
    o = {**DEFAULTS, **({"faces": 120_000, "tex": 1024} if weapon else {})}
    o["method"] = params.get("method") or ("trellis" if weapon else method)
    if o["method"] not in METHODS:
        raise ValueError(f"method must be one of {', '.join(METHODS)}")
    for key, (lo, hi) in LIMITS.items():
        if params.get(key) is not None:
            value = params[key]
            if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
                raise ValueError(f"{key} must be a whole number from {lo} to {hi}")
            o[key] = value
    if params.get("remesh"):
        if params["remesh"] not in ("solid", "udf"):
            raise ValueError("remesh must be solid or udf")
        o["remesh"] = params["remesh"]
    return o


def run(ctx) -> dict:
    return _generate(ctx, options(ctx.params), weapon=False)


def run_weapon(ctx) -> dict:
    return _generate(ctx, options(ctx.params, weapon=True), weapon=True)


def _generate(ctx, o: dict, weapon: bool) -> dict:
    scripts = str(ctx.cfg.art / "comfyui/scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import image_to_3d as i3

    refs, name = ctx.parent("references"), ctx.asset["id"]
    folder = ctx.path_of(refs)
    single = "weapon" if weapon else "hero" if "hero" in refs["files"] else "front"
    if o["method"] == "multiview" and "front" not in refs["files"]:
        raise ValueError("the multi-view method needs a front view")
    if o["method"] != "multiview" and single not in refs["files"]:
        raise ValueError(f"the prepared references have no {single} image")
    ladder = [o, {**o, "remesh_res": min(o["remesh_res"], 384), "faces": min(o["faces"], 150_000)}]
    part = "weapon" if weapon else None
    for step, opt in enumerate(ladder):
        a = SimpleNamespace(server=ctx.comfy.url, views=folder if opt["method"] == "multiview" else None, fov=20.0,
                            mv_unet="pixal3d_multiview_int8_convrot.safetensors", pixal=opt["method"] == "pixal",
                            pixal_unet="pixal3d_int8_convrot.safetensors", seed=opt["seed"], part=part, tex=opt["tex"],
                            upsample=opt["upsample"], remesh=opt["remesh"], remesh_res=opt["remesh_res"], decimate="midpoint",
                            crease=35.0)
        image = None if a.views else ctx.comfy.upload(folder / f"{single}.png", f"cohors_factory_{name.lower()}_{single}.png")
        prompt = i3.build_prompt(ctx.workflow("WF-01-image-to-3d.json"), a, name, opt["faces"], image)
        prompt = i3.ancestors(prompt, (i3.SAVE_GLB, i3.MESH_INFO, SHOT))  # leave out what this method does not use
        stem = f"cohors_factory/{name.lower()}_{part or 'body'}_j{ctx.job['id']}"
        prompt[i3.SAVE_GLB]["inputs"]["filename_prefix"] = stem
        prompt[SHOT]["inputs"]["filename_prefix"] = stem + "_shot"
        try:
            done = _two_passes(ctx, i3, prompt, opt, step)
            break
        except ComfyError as e:
            if not is_oom(e) or step + 1 == len(ladder):
                raise
            ctx.log(f"out of VRAM with {opt}; trying a smaller preset")
            ctx.comfy.unload()
    ctx.progress(0.97, "saving the mesh")
    glb = i3.glb_files(done)
    if not glb:
        raise ComfyError("the workflow finished without a GLB")
    ctx.comfy.fetch(glb[-1], ctx.out / "model.glb")
    files = {"main": "model.glb", "model": "model.glb"}
    shots = done["outputs"].get(SHOT, {}).get("images", [])
    if shots:
        from PIL import Image

        tiles = []
        for i, ref in enumerate(shots):
            p = ctx.comfy.fetch(ref, ctx.out / f".shot{i}.png")
            tiles.append(Image.open(p).convert("RGB").resize((512, 512), Image.LANCZOS))
            p.unlink()
        sheet = Image.new("RGB", (512 * len(tiles), 512))
        for i, t in enumerate(tiles):
            sheet.paste(t, (512 * i, 0))
        sheet.save(ctx.out / "sheet.webp", quality=88)
        tiles[0].save(ctx.out / "thumb.webp", quality=88)
        files.update(sheet="sheet.webp", thumb="thumb.webp")
    size = (ctx.out / "model.glb").stat().st_size
    models = sorted({v for n in prompt.values() for v in n["inputs"].values() if isinstance(v, str) and v.endswith(".safetensors")})
    notes = [f"Generated with the smaller preset after running out of VRAM: {opt}"] if step else []
    return {"files": files, "stats": {"method": METHODS[opt["method"]], "method_id": opt["method"], **{k: v for k, v in opt.items() if k != "method"},
                                      "glb_mb": round(size / 1e6, 1)},
            "models": models, "seeds": {n: opt["seed"] + i for i, n in enumerate(i3.SEED_NODES)}, "notes": notes,
            "checks": [{"name": "GLB written", "ok": size > 100_000, "value": f"{size / 1e6:.1f} MB", "level": "error"}]}


def _two_passes(ctx, i3, prompt: dict, opt: dict, step: int) -> dict:
    """The solid remesh needs the VRAM that the diffusion models hold. So: run those first, unload them (ComfyUI
    keeps the results cached), then run the rest."""
    main = f"main{step}"
    if opt["remesh"] == "solid" and main not in ctx.job["prompts"]:
        prime = i3.ancestors(prompt, i3.PRIME_TARGETS)
        prime["9001"] = {"class_type": "PreviewAny", "inputs": {"source": [i3.MESH_INFO, 1]}}
        prime["9002"] = {"class_type": "PreviewAny", "inputs": {"source": [i3.VOXEL_COLORS, 0]}}
        ctx.execute(prime, label=f"prime{step}", span=(0.02, 0.7))
        ctx.progress(0.7, "unloading the diffusion models")
        ctx.comfy.unload()
    try:
        return ctx.execute(prompt, label=main, span=(0.72, 0.96))
    except ComfyError as e:
        if not is_oom(e):
            raise
        ctx.log("out of VRAM; unloading the models and trying once more")
        ctx.comfy.unload()
        return ctx.execute(prompt, label=main + "b", span=(0.72, 0.96))
