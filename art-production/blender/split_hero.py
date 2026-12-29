#!/usr/bin/env python3
"""Split an asset hero into per-component hero crops and register them.

Usage: split_hero.py <components-dir>   (reads crops.toml, writes cmp-XX/hero.png,
registry.json and _contact.png). Re-running overwrites the crops; refs added later by
other tools in registry.json are kept.
"""
import json
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw

PAD = 0.08  # context margin around each box


def spec_sources(d: Path) -> dict:
    return tomllib.loads((d / "crops.toml").read_text()).get("sources", {})


def main(d: Path) -> None:
    spec = tomllib.loads((d / "crops.toml").read_text())
    hero_path = (d / spec.pop("hero")).resolve()
    sources = {k: Image.open((d / v).resolve()).convert("RGB") for k, v in spec.pop("sources", {}).items()}
    src_paths = {k: str((d / v).resolve().relative_to(d.parents[2])) for k, v in spec_sources(d).items()}
    hero = Image.open(hero_path).convert("RGB")
    reg_path = d / "registry.json"
    reg = json.loads(reg_path.read_text()) if reg_path.exists() else {"components": {}}
    reg["source_hero"] = str(hero_path.relative_to(d.parents[2]))
    tiles = []
    for cid, c in spec.items():
        x0, y0, x1, y1 = c["box"]
        mx, my = int((x1 - x0) * PAD), int((y1 - y0) * PAD)
        box = (max(0, x0 - mx), max(0, y0 - my), min(hero.width, x1 + mx), min(hero.height, y1 + my))
        out = d / cid.lower() / "hero.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        crop = hero.crop(box)
        crop.save(out)
        e = reg["components"].setdefault(cid, {"refs": []})
        e["name"] = c["name"]
        e["refs"] = [r for r in e["refs"] if not r.get("split")]
        e["refs"].insert(0, {
            "role": "hero", "file": str(out.relative_to(d)), "crop_box": list(box),
            "source": reg["source_hero"], "status": "review", "split": True,
            "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        })
        for n, (src, role, b) in enumerate(c.get("extra", []), 1):
            im = sources[src].crop(tuple(b))
            f = d / cid.lower() / f"{role}-{n}.png"
            im.save(f)
            e["refs"].append({"role": role, "file": str(f.relative_to(d)), "crop_box": list(b),
                              "source": src_paths[src], "status": "review", "split": True})
        tiles.append((cid, c["name"], crop))
    reg_path.write_text(json.dumps(reg, indent=2) + "\n")
    # contact sheet for review
    cw, ch, cols = 300, 260, 6
    rows = -(-len(tiles) // cols)
    sheet = Image.new("RGB", (cw * cols, ch * rows), (30, 30, 30))
    dr = ImageDraw.Draw(sheet)
    for i, (cid, name, im) in enumerate(tiles):
        im = im.copy()
        im.thumbnail((cw - 10, ch - 30))
        x, y = (i % cols) * cw, (i // cols) * ch
        sheet.paste(im, (x + 5, y + 25))
        dr.text((x + 5, y + 5), f"{cid} {name}", fill=(255, 255, 255))
    sheet.save(d / "_contact.png")
    print(f"{len(tiles)} components registered in {reg_path}")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
