#!/usr/bin/env python3
"""Do all models belong to one game? Renders them side by side with the shader and the light of the match, measures each
one and names what falls out of its faction.

    lineup.py                      every model, one picture per faction and kind
    lineup.py 'O-CLN-UNIT-*'       some of them
    lineup.py --raw                without the shared shader

Takes the newest export of the asset factory, otherwise the approved or preview model of the game. Needs Pillow, numpy
and a screen for Godot. Pictures and report.json go to ~/.cache/cohors-look/lineup/.
"""
import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parents[4]
OUT = Path.home() / ".cache/cohors-look/lineup"
# How far a model may lie from the median of its group before it is named.
LIMITS = {"brightness": 0.18, "colour": 0.35, "contrast": 0.35}


def content():
    out = {}
    for f in (*(REPO / "godot/content/units").glob("*.tres"), *(REPO / "godot/content/buildings").glob("*.tres")):
        text = f.read_text()
        if id := re.search(r'asset_id = "(.+?)"', text):
            height = re.search(r"^height = ([\d.]+)", text, re.M)
            foot = re.search(r"^footprint = Vector2i\((\d+), (\d+)\)", text, re.M)
            out[id[1].lower()] = {"name": re.search(r'display_name = "(.+?)"', text)[1], "height": float(height[1]) if height else None,
                                  "footprint": [int(foot[1]), int(foot[2])] if foot else None}
    return out


def model_of(id):
    exports = sorted((REPO / "art-production").glob(f"*/{id}/factory/export/v*/{id}.glb"))
    game = [REPO / f"godot/assets/{sub}models/{id}/{id}.glb" for sub in ("", "preview/")]
    return next((p for p in (*exports[-1:], *game) if p.is_file()), None)


def measure(path):
    a = np.asarray(Image.open(path).convert("RGBA")).astype(float) / 255
    rgb = a[a[..., 3] > 0.98][:, :3]
    if len(rgb) < 200:
        return None
    grey = rgb @ [0.2126, 0.7152, 0.0722]
    chroma = rgb.max(1) - rgb.min(1)
    cyan = (np.minimum(rgb[:, 1], rgb[:, 2]) - rgb[:, 0]) > 0.25
    amber = (rgb[:, 0] - rgb[:, 2] > 0.5) & (rgb[:, 1] > 0.35)
    return {"brightness": grey.mean(), "contrast": grey.std(), "colour": chroma.mean(), "warmth": float((rgb[:, 0] - rgb[:, 2]).mean()),
            "glow_percent": 100 * float((cyan | amber).mean()), "black_percent": 100 * float((grey < 0.06).mean()), "white_percent": 100 * float((grey > 0.95).mean())}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ids", nargs="*", default=["*"])
    ap.add_argument("--raw", action="store_true")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    facts, groups, report = content(), {}, {}
    for id in sorted(facts):
        if any(fnmatch.fnmatch(id, p.lower()) for p in a.ids):
            groups.setdefault(id[:-3], []).append(id)
    for group, ids in groups.items():
        there = {i: model_of(i) for i in ids}
        if missing := [i for i, p in there.items() if not p]:
            print(f"{group}: no model yet for {', '.join(missing)}")
        there = {i: p for i, p in there.items() if p}
        if not there:
            continue
        folder = OUT / group
        folder.mkdir(exist_ok=True)
        cmd = [os.environ.get("COHORS_FACTORY_GODOT", "godot"), "--path", str(REPO / "godot"), "--screen", "0", "--windowed", "--resolution", "640x360", "--script", "res://tools/lineup.gd", "--", str(folder)]
        run = subprocess.run(cmd + ["--raw"] * a.raw + [f"{i}={p}=0" for i, p in there.items()], capture_output=True, text=True, timeout=180)
        sizes = {p[1]: [float(v) for v in p[2:5]] for p in (l.split() for l in run.stdout.splitlines()) if len(p) == 5 and p[0] == "SIZE"}
        if not sizes:
            sys.exit("Godot made no pictures:\n" + run.stdout[-1500:] + run.stderr[-1500:])
        found = {i: m for i in sizes if (m := measure(folder / f"{i}.png"))}
        middle = {k: float(np.median([m[k] for m in found.values()])) for k in LIMITS}
        print(f"\n{group}   {folder / 'lineup.png'}\n{'':16}{'name':24}{'size m':18}bright  contrast  colour  warm   glow%  black%")
        for i, m in found.items():
            w, h, d = sizes[i]
            notes, want = [], facts[i]
            for k, limit in LIMITS.items():
                off = m[k] / middle[k] - 1
                if len(found) > 2 and abs(off) > limit:
                    notes.append(f"{k} {off:+.0%} of the group")
            if want["height"] and abs(h / want["height"] - 1) > 0.03:
                notes.append(f"{h:.2f} m tall instead of {want['height']} m")
            if want["footprint"] and max(w / want["footprint"][0], d / want["footprint"][1]) > 1.25:
                notes.append(f"wider than its {want['footprint'][0]} x {want['footprint'][1]} m")
            if m["glow_percent"] < 0.05:
                notes.append("nothing glows")
            if m["black_percent"] > 25:
                notes.append("large parts are black")
            tone = float(np.clip((middle["brightness"] / m["brightness"]) ** 1.6, 0.75, 1.4))
            report[i] = {**{k: round(v, 3) for k, v in m.items()}, "size": sizes[i], "notes": notes, "suggested_tone": round(tone, 2)}
            print(f"{i:16}{want['name']:24}{f'{w:.1f} x {h:.1f} x {d:.1f}':18}{m['brightness']:.2f}    {m['contrast']:.2f}      {m['colour']:.2f}    {m['warmth']:+.2f}  {m['glow_percent']:5.1f}  {m['black_percent']:5.1f}   {'; '.join(notes)}")
            if any(n.startswith("brightness") for n in notes):
                print(f'{"":16}-> try "tone": {tone:.2f} in AssetLook.LOOKS')
    (OUT / "report.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
