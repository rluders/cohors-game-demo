"""Stage 00: check the chosen images, cut out the subject (WF-00) and frame the views on one scale."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from ..sheet import split

VIEWS = ("front", "left", "back", "right")
ROLES = (*VIEWS, "top", "hero", "weapon")
SIZE = 1024
PAD = 1.1  # the Pixal3D rig: the subject spans 1/1.1 of the frame
MIN_SIDE = 192  # below 500 px the report warns; the side views of a building only support its hero picture
# How the turnaround sheets of the Cohors standard are laid out: front, seen from its right, back, from its left.
SHEET = {"front": "ortho-view11.png", "right": "ortho-view12.png", "back": "ortho-view13.png",
         "left": "ortho-view14.png", "hero": "hero.png", "weapon": "ortho-view21.png"}


def suggest(folder: Path, kind: str = "humanoid") -> dict[str, str]:
    """The files of the standard reference set, by role."""
    extra = {"top" if kind == "vehicle" else "weapon": "factory/panels/extra.png"}
    if kind != "humanoid":
        out = {"hero": "refs/hero.png"} if (folder / "refs/hero.png").exists() else {}
        views = split(folder)
        if kind == "vehicle" and len(views) == 3:  # front, one side, back: vehicles are symmetric, so the side is mirrored
            out |= {"front": views[0], "right": views[1], "back": views[2], "left": views[1].replace(".png", "-mirrored.png")}
            out |= extra if (folder / "factory/panels/extra.png").exists() else {}
        elif kind == "building" and len(views) == 4:
            out |= dict(zip(("front", "right", "back", "left"), views))
        return out
    out = {role: f"refs/{name}" for role, name in SHEET.items() if (folder / "refs" / name).exists()}
    views = split(folder)
    if len(views) >= 4:  # cut more carefully than the files of the standard, where views may touch each other
        out |= dict(zip(("front", "right", "back", "left"), views)) | (extra if (folder / "factory/panels/extra.png").exists() else {})
    return out


def available(folder: Path) -> list[str]:
    out = []
    for sub in ("factory/panels", "refs", "chatgpt", "comfyui2d", "views", "parts"):
        for p in sorted((folder / sub).glob("*")):
            if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") and not p.name.startswith(("line-", "tile-", "mat-")):
                out.append(p.relative_to(folder).as_posix())
    return out


def check(path: Path) -> Image.Image:
    try:
        with Image.open(path) as probe:
            probe.verify()
        im = Image.open(path)
        im.load()
    except Exception as e:  # Pillow raises many types for broken files
        raise ValueError(f"{path.name} is not a readable image: {e}") from None
    if min(im.size) < MIN_SIDE:
        raise ValueError(f"{path.name} is {im.width}x{im.height}; at least {MIN_SIDE} px per side are needed")
    return im


def key_mask(im: Image.Image, threshold: float = 26) -> Image.Image:
    """Mask from the plain background colour, for when no segmentation model is available."""
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    border = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    far = np.linalg.norm(a - np.median(border, axis=0), axis=2) > threshold
    return Image.fromarray((far * 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(5))


def tidy(mask: Image.Image) -> Image.Image:
    """Remove a ground line: rows at the bottom that are much wider than thin, with nothing above them."""
    m = np.asarray(mask).copy()
    solid = m > 127
    for y in range(int(m.shape[0] * 0.85), m.shape[0]):
        columns = solid[y]
        above = solid[max(0, y - 8)]
        lone = columns & ~above
        if lone.sum() > 0.25 * m.shape[1]:
            m[y][lone] = 0
    return Image.fromarray(m)


def bounds(mask: Image.Image) -> tuple[int, int, int, int]:
    box = Image.eval(mask, lambda v: 255 if v > 127 else 0).getbbox()
    if not box or (box[2] - box[0]) * (box[3] - box[1]) < 0.01 * mask.width * mask.height:
        raise ValueError("no subject found in the image")
    return box


def frame(im: Image.Image, mask: Image.Image, scale: float) -> tuple[Image.Image, Image.Image]:
    """The subject centred on black in a square, `scale` output pixels per input pixel."""
    box = bounds(mask)
    size = tuple(max(1, round((box[i + 2] - box[i]) * scale)) for i in (0, 1))
    cut = im.convert("RGB").crop(box).resize(size, Image.LANCZOS)
    alpha = mask.crop(box).resize(size, Image.LANCZOS)
    at = ((SIZE - size[0]) // 2, (SIZE - size[1]) // 2)
    canvas, matte = Image.new("RGB", (SIZE, SIZE)), Image.new("L", (SIZE, SIZE))
    canvas.paste(cut, at, alpha)
    matte.paste(alpha, at)
    return canvas, matte


def run(ctx) -> dict:
    sources = {r: p for r, p in (ctx.params.get("sources") or suggest(ctx.folder, ctx.asset["profile"].get("kind", "humanoid"))).items() if p}
    unknown = set(sources) - set(ROLES)
    if unknown:
        raise ValueError(f"unknown reference roles: {', '.join(sorted(unknown))}")
    if "front" not in sources and "hero" not in sources:
        raise ValueError("choose at least a front view or a hero image")
    masking = ctx.params.get("masking", "model")
    images = {role: check(ctx.inside(path)) for role, path in sources.items()}
    masks = {}
    for i, (role, im) in enumerate(images.items()):
        ctx.progress(0.1 + 0.7 * i / len(images), f"masking {role}")
        masks[role] = tidy(segment(ctx, role, im) if masking == "model" else key_mask(im))
    boxes = {role: bounds(m) for role, m in masks.items()}
    # A standing figure is equally tall in every view. That gives one scale even when the images differ in size.
    views = [v for v in VIEWS if v in images]
    tallest = {v: boxes[v][3] - boxes[v][1] for v in views}
    reach = max([(boxes[v][2] - boxes[v][0]) / tallest[v] for v in views] + [1.0])
    files, checks, meta = {}, [], {}
    for role, im in images.items():
        w, h = boxes[role][2] - boxes[role][0], boxes[role][3] - boxes[role][1]
        scale = SIZE / PAD / (reach * tallest[role]) if role in views else SIZE / PAD / max(w, h)
        out, matte = frame(im, masks[role], scale)
        out.save(ctx.out / f"{role}.png")
        matte.save(ctx.out / f"{role}_mask.png")
        files[role], files[f"{role}_mask"] = f"{role}.png", f"{role}_mask.png"
        cut = min(boxes[role][0], boxes[role][1], im.width - boxes[role][2], im.height - boxes[role][3]) <= 1
        fill = float((np.asarray(masks[role]) > 127).mean())
        meta[role] = {"source": sources[role], "size": list(im.size), "box": list(boxes[role]), "coverage": round(fill, 3),
                      "scale": round(scale, 3)}
        checks.append({"name": f"{role}: subject complete", "ok": not cut, "value": "touches the edge" if cut else "inside the frame",
                       "level": "warning"})
        checks.append({"name": f"{role}: resolution", "ok": max(w, h) >= 500, "value": f"{max(w, h)} px", "level": "warning"})
    if len(views) > 1:
        ratio = [tallest[v] / images[v].height for v in views]
        checks.append({"name": "views have one height", "ok": max(tallest.values()) / min(tallest.values()) < 1.05 or max(ratio) != min(ratio),
                       "value": ", ".join(f"{v} {tallest[v]} px" for v in views), "level": "warning"})
    checks.append({"name": "all four sides", "ok": len(views) == 4, "value": ", ".join(views) or "none", "level": "warning"})
    sheet = Image.new("RGB", (384 * len(images), 384))
    for i, role in enumerate(images):
        sheet.paste(Image.open(ctx.out / f"{role}.png").resize((384, 384)), (384 * i, 0))
    sheet.save(ctx.out / "sheet.webp", quality=88)
    files.update(main="sheet.webp", thumb="sheet.webp")
    (ctx.out / "references.json").write_text(json.dumps({"masking": masking, "views": meta}, indent=2) + "\n")
    return {"files": files | {"meta": "references.json"}, "checks": checks, "stats": {"views": len(views), "masking": masking}, "notes": []}


def segment(ctx, role: str, im: Image.Image) -> Image.Image:
    """BiRefNet through WF-00."""
    source = ctx.out / f".{role}_source.png"
    im.convert("RGB").save(source)
    prompt = ctx.workflow("WF-00-reference-preparation.json")
    prompt["1"]["inputs"]["image"] = ctx.comfy.upload(source, f"cohors_factory_{ctx.asset['id'].lower()}_{role}.png")
    prompt["5"]["inputs"]["filename_prefix"] = f"cohors_factory/{ctx.asset['id'].lower()}_{role}_mask"
    done = ctx.execute(prompt, label=f"mask_{role}")
    raw = ctx.comfy.fetch(done["outputs"]["5"]["images"][0], ctx.out / f".{role}_mask.png")
    mask = Image.open(raw).convert("L").resize(im.size, Image.LANCZOS)
    raw.unlink()
    source.unlink()
    return mask
