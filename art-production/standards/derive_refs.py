#!/usr/bin/env python3
"""Derive the local part of the Cohors reference set from the authored (ChatGPT) images.

Authored sources (newest of each kind in art-production/<category>/<id>/chatgpt/, or pinned in
refs/manifest.toml): con01, hero01, ort01, mat01, parts01. Everything below is derived locally,
deterministically and without image-generation quota:

    refs/hero.png                      copy of the selected hero01 (CON-02)
    refs/ortho.png + ortho-<view>.png  the CON-03 sheet split into one file per view
    refs/line-hero.png, line-<view>.png  line drawings (CON-06), XDoG edges + silhouette
    refs/materials.png + mat-NN.png    CON-04 board split into swatches
    refs/tile-NN.png                   seamless 1024 px starter tiles from each swatch (TEX-01 seed)
    refs/parts.png + part-NN.png       CON-08 sheet split into isolated parts (transparent)
    refs/manifest.toml                 what each file came from (sha1), method and status

The standard (slots, views per category, sizes) lives in deliverables.toml next to this file.

    python3 art-production/standards/derive_refs.py O-CLN-BLD-02 [--web] [--only lines,ortho]
"""
import argparse
import hashlib
import os
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ART = REPO / "art-production"
STANDARD = tomllib.loads((HERE / "deliverables.toml").read_text())


# ----------------------------------------------------------------------------- locating sources
def asset_dir(aid: str) -> Path:
    for cat in ("buildings", "vehicles", "characters", "units", "environments", "ui"):
        d = ART / cat / aid.lower()
        if d.is_dir():
            return d
    raise SystemExit(f"no art-production folder for {aid}")


def category_of(aid: str, d: Path) -> str:
    cat = d.parent.name
    return {"characters": "units"}.get(cat, cat)


def newest(d: Path, kind: str) -> Path | None:
    files = sorted((d / "chatgpt").glob(f"*-{kind}-1.png"))
    return files[-1] if files else None


def sha1(p: Path) -> str:
    return hashlib.sha1(p.read_bytes()).hexdigest()[:12]


# ----------------------------------------------------------------------------- image helpers
def load_rgb(p: Path) -> np.ndarray:
    return np.asarray(Image.open(p).convert("RGB")).astype(np.float32)


def border_colour(a: np.ndarray) -> np.ndarray:
    b = np.concatenate([a[:4].reshape(-1, 3), a[-4:].reshape(-1, 3), a[:, :4].reshape(-1, 3), a[:, -4:].reshape(-1, 3)])
    return np.median(b, axis=0)


def foreground(a: np.ndarray, thr: float = 22.0) -> np.ndarray:
    """Pixels that differ from the flat background (median of the border)."""
    return np.linalg.norm(a - border_colour(a), axis=2) > thr


def morph(mask: np.ndarray, grow: int) -> np.ndarray:
    """Dilate (grow > 0) or erode (grow < 0) a boolean mask with a square kernel."""
    if grow == 0:
        return mask
    im = Image.fromarray((mask * 255).astype(np.uint8))
    size = 2 * abs(grow) + 1
    im = im.filter(ImageFilter.MaxFilter(size) if grow > 0 else ImageFilter.MinFilter(size))
    return np.asarray(im) > 127


def open_axis(mask: np.ndarray, k: int, axis: int) -> np.ndarray:
    """Opening along one axis: removes runs shorter than 2k+1 px along that axis."""
    m = mask
    for op in (np.logical_and, np.logical_or):              # erode, then dilate
        acc = m.copy()
        for sh in range(1, k + 1):
            acc = op(op(acc, np.roll(m, sh, axis)), np.roll(m, -sh, axis))
        m = acc
    return m


def drop_thin_lines(mask: np.ndarray, k: int) -> np.ndarray:
    """Keep only foreground at least 2k+1 px thick in both directions: rulers, grid and
    frame lines vanish, solid views stay."""
    return open_axis(mask, k, 0) & open_axis(mask, k, 1)


def components(mask: np.ndarray, min_frac: float = 0.002) -> list[tuple[int, int, int, int]]:
    """Bounding boxes (x0, y0, x1, y1) of 8-connected regions. Min-label propagation in numpy:
    fixed cost per pass, passes bounded by the region diameter (masks here are about 600 px)."""
    h, w = mask.shape
    big = np.int64(h * w + 1)
    lab = np.where(mask, np.arange(h * w, dtype=np.int64).reshape(h, w), big)
    for _ in range(4 * (h + w)):
        p = np.pad(lab, 1, constant_values=big)
        nb = np.minimum.reduce([p[1:-1, 1:-1], p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:],
                                p[:-2, :-2], p[:-2, 2:], p[2:, :-2], p[2:, 2:]])
        nb = np.where(mask, nb, big)
        flat = nb.ravel()
        nb = np.where(mask, flat[np.minimum(nb, h * w - 1)].reshape(h, w), big)  # pointer jump
        nb = np.where(mask, np.minimum(nb, lab), big)
        if np.array_equal(nb, lab):
            break
        lab = nb
    boxes = []
    ys, xs = np.nonzero(mask)
    ids = lab[ys, xs]
    order = np.argsort(ids, kind="stable")
    ids, ys, xs = ids[order], ys[order], xs[order]
    cuts = np.flatnonzero(np.diff(ids)) + 1
    for yy, xx in zip(np.split(ys, cuts), np.split(xs, cuts)):
        if len(xx) >= min_frac * h * w:
            boxes.append((int(xx.min()), int(yy.min()), int(xx.max()) + 1, int(yy.max()) + 1))
    return boxes


def find_regions(a: np.ndarray, merge: float, min_frac: float, thr: float = 22.0):
    """Regions of a sheet: foreground on a downscaled copy, dilated by `merge` × width so the parts
    of one view join, labelled, then mapped back to full resolution."""
    h, w = a.shape[:2]
    s = 600 / max(h, w)
    small = np.asarray(Image.fromarray(a.astype(np.uint8)).resize((int(w * s), int(h * s)), Image.BILINEAR)).astype(np.float32)
    m = morph(morph(foreground(small, thr), -1), 1)          # drop single-pixel specks
    m = drop_thin_lines(m, 3)                               # scale rulers and grids must not join views
    m = morph(m, max(1, int(merge * small.shape[1])))
    out = []
    for x0, y0, x1, y1 in components(m, min_frac):
        out.append((int(x0 / s), int(y0 / s), min(w, int(x1 / s) + 1), min(h, int(y1 / s) + 1)))
    return out


def rows_then_columns(boxes, tol: float = 0.35):
    """Sort boxes into rows (by vertical centre) and left to right inside each row."""
    boxes = sorted(boxes, key=lambda b: (b[1] + b[3]) / 2)
    rows = []
    for b in boxes:
        cy, hh = (b[1] + b[3]) / 2, b[3] - b[1]
        if rows and abs(cy - rows[-1][0]) < tol * max(hh, rows[-1][1]):
            rows[-1][2].append(b)
        else:
            rows.append([cy, hh, [b]])
    return [sorted(r[2], key=lambda b: b[0]) for r in rows]


def crop_pad(a: np.ndarray, box, margin: float = 0.06, square: bool = True, fill=None) -> Image.Image:
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    side = max(w, h) if square else None
    m = int(margin * max(w, h))
    fill = tuple(int(c) for c in (border_colour(a) if fill is None else fill))
    cw, ch = (side + 2 * m, side + 2 * m) if square else (w + 2 * m, h + 2 * m)
    canvas = Image.new("RGB", (cw, ch), fill)
    canvas.paste(Image.fromarray(a[y0:y1, x0:x1].astype(np.uint8)), ((cw - w) // 2, (ch - h) // 2))
    return canvas


# ----------------------------------------------------------------------------- line drawing
def line_drawing(a: np.ndarray, sigma: float | None = None, outline: int | None = None) -> Image.Image:
    """XDoG line drawing: near-black lines on white, plus a heavier silhouette from the mask.

    sigma scales with the image (about 0.9 px per 1000 px of width), so a 1536 px hero and a
    600 px ortho crop give lines of the same visual weight."""
    h, w = a.shape[:2]
    sigma = sigma or max(0.8, 0.9 * w / 1000)
    g = a @ np.array([0.299, 0.587, 0.114], np.float32)
    gi = Image.fromarray(np.clip(g, 0, 255).astype(np.uint8))
    g1 = np.asarray(gi.filter(ImageFilter.GaussianBlur(sigma))).astype(np.float32) / 255
    g2 = np.asarray(gi.filter(ImageFilter.GaussianBlur(sigma * 1.6))).astype(np.float32) / 255
    d = g1 - 0.985 * g2                                     # difference of Gaussians, tau 0.985
    eps, phi = -0.004, 160.0
    line = np.where(d >= eps, 1.0, 1.0 + np.tanh(phi * (d - eps)))  # soft threshold
    fg = drop_thin_lines(foreground(a), max(2, int(round(w / 400))))  # no grid, ruler or frame lines
    fg = morph(morph(fg, 2), -2)
    line[~morph(fg, 3)] = 1.0                               # nothing outside the object
    ow = outline or max(2, int(round(w / 500)))
    edge = morph(fg, ow) & ~fg
    line[edge] = 0.0                                        # silhouette, heavier weight
    return Image.fromarray((np.clip(line, 0, 1) * 255).astype(np.uint8)).convert("L")


# ----------------------------------------------------------------------------- materials
def seamless_tile(sw: Image.Image, size: int = 1024, band: float = 0.12) -> Image.Image:
    """Starter tile: a separable cross-fade of four copies (as is, rolled half in x, in y, in both).

    Along each axis the unrolled copy fades to zero weight at the tile edge, where it has its seam,
    and the rolled copy fades to zero at the centre, where it has its own. Every seam gets zero
    weight, so the tile wraps cleanly; `band` is the width of each fade, so most of the tile is one
    copy at full sharpness."""
    W, H = sw.size
    i = int(0.06 * min(W, H))                                   # drop the swatch card's frame
    sw = sw.crop((i, i, W - i, H - i))
    a = np.asarray(sw.convert("RGB").resize((size, size), Image.LANCZOS)).astype(np.float32)
    h = size // 2
    d = np.minimum(np.arange(size), size - 1 - np.arange(size)) / size   # 0 at the edges, 0.5 at the centre
    f = np.clip((d - (0.25 - band / 2)) / band, 0, 1)
    f = f * f * (3 - 2 * f)                                     # weight of the unrolled copy
    fx, fy = f[None, :, None], f[:, None, None]
    rx, ry = np.roll(a, h, 1), np.roll(a, h, 0)
    rxy = np.roll(rx, h, 0)
    out = fy * (fx * a + (1 - fx) * rx) + (1 - fy) * (fx * ry + (1 - fx) * rxy)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


# ----------------------------------------------------------------------------- main
def derive(aid: str, only: set[str], web: bool) -> dict:
    d = asset_dir(aid)
    cat = category_of(aid, d)
    std = STANDARD["category"][cat]
    out = d / "refs"
    out.mkdir(exist_ok=True)
    pins = {}
    man_path = out / "manifest.toml"
    if man_path.exists():
        pins = tomllib.loads(man_path.read_text()).get("pin", {})
    src = {k: (d / pins[k]) if k in pins else newest(d, k) for k in ("con01", "hero01", "ort01", "mat01", "parts01")}
    files, notes = [], []

    def record(slot, path, source, method, status="derived"):
        files.append({"slot": slot, "file": path.name, "source": str(source.relative_to(d)) if source else "",
                      "source_sha1": sha1(source) if source else "", "method": method, "status": status})

    def want(x):
        return not only or x in only

    if src["con01"] and want("copy"):
        Image.open(src["con01"]).save(out / "con01.png")
        record("CON-01", out / "con01.png", src["con01"], "copy")
    if src["hero01"] and want("copy"):
        Image.open(src["hero01"]).save(out / "hero.png")
        record("CON-02", out / "hero.png", src["hero01"], "copy")
    if src["hero01"] and want("lines"):
        line_drawing(load_rgb(src["hero01"])).save(out / "line-hero.png")
        record("CON-06", out / "line-hero.png", src["hero01"], "xdog")

    if src["ort01"] and (want("ortho") or want("lines")):
        a = load_rgb(src["ort01"])
        Image.fromarray(a.astype(np.uint8)).save(out / "ortho.png")
        record("CON-03", out / "ortho.png", src["ort01"], "copy")
        rows = rows_then_columns(find_regions(a, merge=0.012, min_frac=0.004))
        got = [len(r) for r in rows]
        layouts = [std.get("ortho_layout_next", []), std.get("ortho_layout", [])]
        names = next((l for l in layouts if [len(r) for r in l] == got), None)
        if names is None:
            notes.append(f"ortho split: found rows {got}, standard expects {[[len(r) for r in l] for l in layouts]}; views not named")
            names = [[f"view{i + 1}{j + 1}" for j in range(len(r))] for i, r in enumerate(rows)]
        for row, nrow in zip(rows, names):
            for box, name in zip(row, nrow):
                im = crop_pad(a, box)
                im.save(out / f"ortho-{name}.png")
                record("CON-03", out / f"ortho-{name}.png", src["ort01"], "split")
                if want("lines"):
                    line_drawing(np.asarray(im).astype(np.float32)).save(out / f"line-{name}.png")
                    record("CON-06", out / f"line-{name}.png", src["ort01"], "split+xdog")

    if src["mat01"] and want("materials"):
        a = load_rgb(src["mat01"])
        Image.fromarray(a.astype(np.uint8)).save(out / "materials.png")
        record("CON-04", out / "materials.png", src["mat01"], "copy")
        boxes = [b for row in rows_then_columns(find_regions(a, merge=0.003, min_frac=0.01, thr=30)) for b in row]
        for i, (x0, y0, x1, y1) in enumerate(boxes, 1):
            ix, iy = int(0.08 * (x1 - x0)), int(0.08 * (y1 - y0))   # drop rounded corners and borders
            sw = Image.fromarray(a[y0 + iy:y1 - iy, x0 + ix:x1 - ix].astype(np.uint8))
            sw.save(out / f"mat-{i:02d}.png")
            record("CON-04", out / f"mat-{i:02d}.png", src["mat01"], "split")
            seamless_tile(sw).save(out / f"tile-{i:02d}.png")
            record("TEX-01", out / f"tile-{i:02d}.png", src["mat01"], "split+seamless", status="starter")
        if not 4 <= len(boxes) <= 12:
            notes.append(f"material split found {len(boxes)} swatches (expected 6-8)")

    if src["parts01"] and want("parts"):
        a = load_rgb(src["parts01"])
        Image.fromarray(a.astype(np.uint8)).save(out / "parts.png")
        record("CON-08", out / "parts.png", src["parts01"], "copy")
        boxes = [b for row in rows_then_columns(find_regions(a, merge=0.02, min_frac=0.002)) for b in row]
        fgm = morph(foreground(a), 1)
        for i, box in enumerate(boxes, 1):
            x0, y0, x1, y1 = box
            rgba = np.dstack([a[y0:y1, x0:x1], fgm[y0:y1, x0:x1] * 255]).astype(np.uint8)
            Image.fromarray(rgba, "RGBA").save(out / f"part-{i:02d}.png")
            record("CON-08", out / f"part-{i:02d}.png", src["parts01"], "split+alpha")

    if web:
        pv = REPO / "website/public/assets/previews" / aid.lower()
        pv.mkdir(parents=True, exist_ok=True)
        for name, stem in (("line-hero.png", "line"), ("hero.png", "hero"), ("ortho.png", "ortho"), ("materials.png", "materials"), ("parts.png", "parts")):
            if (out / name).exists():
                im = Image.open(out / name).convert("RGB")
                im.thumbnail((1400, 1400))
                im.save(pv / f"{stem}.webp", quality=85)

    write_manifest(man_path, aid, cat, src, d, files, notes, pins)
    return {"asset": aid, "files": len(files), "notes": notes}


def write_manifest(path, aid, cat, src, d, files, notes, pins):
    q = lambda s: '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'  # noqa: E731
    lines = [f"# Generated by art-production/standards/derive_refs.py; edit only [pin].",
             f"asset_id = {q(aid)}", f"category = {q(cat)}",
             f"derived_at = {q(datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))}",
             f"standard_version = {q(STANDARD['version'])}", "", "[pin]",
             "# kind = \"chatgpt/<file>.png\" pins a source instead of the newest one"]
    lines += [f"{k} = {q(v)}" for k, v in pins.items()]
    lines += ["", "[sources]"]
    lines += [f"{k} = {q(v.relative_to(d))}" for k, v in src.items() if v]
    if notes:
        lines += ["", "notes = [" + ", ".join(q(n) for n in notes) + "]"]
    for f in files:
        lines += ["", "[[file]]"] + [f"{k} = {q(v)}" for k, v in f.items()]
    path.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("assets", nargs="+")
    ap.add_argument("--only", default="", help="comma list of: copy, lines, ortho, materials, parts")
    ap.add_argument("--web", action="store_true", help="also write website previews (line, hero, ortho, materials, parts)")
    a = ap.parse_args()
    only = {x for x in a.only.split(",") if x}
    for aid in a.assets:
        r = derive(aid.upper(), only, a.web)
        print(f"{r['asset']}: {r['files']} files" + "".join(f"\n  note: {n}" for n in r["notes"]))
