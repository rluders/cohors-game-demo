"""Every Blender stage on small made-up models. Skipped where Blender is not installed. Takes about a minute."""
import json
import math
import shutil
import subprocess
import threading
import time

import numpy as np
import pytest
from PIL import Image

from factory import blender
from factory.config import Config

LOG: list[str] = []


def blender_there(cfg: Config) -> bool:
    try:
        return subprocess.run([*cfg.blender_command(), "--version"], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


@pytest.fixture(scope="module")
def work():
    cfg = Config.load(threads=4)
    if not blender_there(cfg):
        pytest.skip("Blender is not installed")
    root = cfg.art / f"characters/.factory-test-{time.time_ns()}"  # the Flatpak only sees the repository
    root.mkdir()
    try:
        subprocess.run([*cfg.blender_command(), "-b", "--factory-startup", "--python-exit-code", "7", "--python",
                        str(cfg.art / "blender/factory/fixture.py"), "--", str(root)], check=True, capture_output=True, timeout=120)
        yield cfg, root
    finally:
        shutil.rmtree(root)


class Quiet:
    abort = None


def stage(work, kind, name, profile, inputs, **job):
    cfg, root = work
    out = root / kind / name
    out.mkdir(parents=True)
    r = blender.run(cfg, name, {"asset": "T", "name": "T", "profile": profile, "method": "multiview", "params": {}, "inputs": {k: str(v) for k, v in inputs.items()}, **job},
                    out, watch=Quiet(), cancelled=threading.Event(), log=LOG.append, progress=lambda *a: None, timeout=200)
    for f in r["files"].values():
        assert (out / f).stat().st_size > 0, f
    failed = [c for c in r["checks"] if not c["ok"] and c["level"] == "error"]
    assert not failed, (name, failed)
    return r, out


def test_a_character_goes_through_every_stage(work):
    root = work[1]
    profile = {"kind": "humanoid", "height": 2.0, "lods": [6000, 2500, 900], "texture": 256, "weapon_texture": 128, "weapon_length": 1.0}
    source = {"model": root / "figure.glb", "weapon": root / "blade.glb"}
    seen, _ = stage(work, "c", "inspect", profile, {"model": source["model"]})
    assert seen["stats"]["triangles"] > 5000
    low, low_dir = stage(work, "c", "retopo", profile, source)
    assert low["stats"]["total_triangles"] <= 6600 and abs(low["stats"]["size_m"][2] - 2.0) < 0.1
    baked, bake_dir = stage(work, "c", "bake", profile, {**source, "low": low_dir / low["files"]["blend"]})
    assert {"basecolor", "normal", "orm"} <= set(baked["files"])
    pixels = np.asarray(Image.open(bake_dir / "basecolor.png").convert("RGB")).reshape(-1, 3)
    colour = np.median(pixels[pixels.sum(1) > 30], axis=0) / 255
    assert np.abs(colour - (0.45, 0.42, 0.25)).max() < 0.02, "the bake changed the colours"
    rigged, rig_dir = stage(work, "c", "rig", profile, {"blend": bake_dir / baked["files"]["blend"]})
    assert 20 <= rigged["stats"]["bones"] <= 40 and not any("metarig could not" in n for n in rigged["notes"])
    moving, move_dir = stage(work, "c", "animate", profile, {"blend": rig_dir / rigged["files"]["blend"]})
    others_go_the_same_way(work, profile, bake_dir / baked["files"]["blend"], rig_dir / rigged["files"]["blend"])
    levels, lod_dir = stage(work, "c", "lod", profile, {"blend": move_dir / moving["files"]["blend"]})
    done, done_dir = stage(work, "c", "export", profile, {"blend": lod_dir / levels["files"]["blend"]})
    glb = (done_dir / done["files"]["main"]).read_bytes()
    assert glb[:4] == b"glTF" and int.from_bytes(glb[8:12], "little") == len(glb)
    assert b"ICC_PROFILE" not in glb, "Godot cannot read such a picture"


def probe(work, blend, *moments):
    cfg = work[0]
    p = subprocess.run([*cfg.blender_command(), "-b", str(blend), "--python", str(cfg.art / "blender/factory/probe.py"), "--", *map(str, moments)], capture_output=True, text=True, timeout=120)
    return json.loads(next(l for l in p.stdout.splitlines() if l.startswith("PROBE "))[6:])


def others_go_the_same_way(work, profile, baked, rigged):
    """A clip and a rig from outside end on the same skeleton as our own."""
    clip = lambda **more: {"file": str(work[1] / "foreign.fbx"), "title": "Foreign walk", "provider": "mixamo", **more}
    r, d = stage(work, "x", "animate", profile, {"blend": rigged}, clips={"move": clip(in_place=True), "attack": clip(in_place=False, trim=[0, 50]), "run": clip(in_place=True, mirror=True, speed=2)})
    assert r["stats"]["move_seconds"] == 1.0 and r["stats"]["attack_seconds"] == 0.5 and r["stats"]["run_seconds"] == 0.5
    walk, end, hit, run, idle = probe(work, d / r["files"]["blend"], "move", 15, "move", 30, "attack", 15, "run", 7, "idle", 0)
    angle = lambda bone, m=walk: math.degrees(math.atan2(-m[bone][1][1], -m[bone][1][2]))
    assert abs(angle("thigh.L") - 40) < 4 and abs(angle("thigh.R")) < 4, "the leg swings to the front as in the clip"
    assert walk["upper_arm.L"][1][2] < -0.97, "an arm that hangs in the clip hangs here, though the rest poses differ"
    assert walk["forearm.R"][1][0] < -0.95, "an arm that is stretched out in the clip is stretched out here"
    assert abs(angle("thigh.R", run) - 40) < 8 and abs(angle("thigh.L", run)) < 4, "mirrored"
    assert abs(end["hips"][0][1] - walk["hips"][0][1]) < 0.05, "in place"
    leg = 0.91 / 0.86 * 0.75  # the clip goes 75 cm in this half, for legs of 91 cm
    assert 0.4 < walk["hips"][0][1] - hit["hips"][0][1] < 1.2 * leg, "the way is kept and fits the length of the legs"
    assert not any("knows nothing" in n for n in r["notes"]) and any("Foreign walk" in n for n in r["notes"])
    body, body_dir = stage(work, "x", "body", profile, {"blend": baked})
    assert {"fbx", "fbx_skeleton"} <= set(body["files"]) and body["stats"]["triangles"] < 13000
    # The body with our joints under Mixamo's names is what a rigger gives back.
    back, back_dir = stage(work, "x", "rig", profile, {"blend": baked, "rigged": body_dir / "body-skeleton.fbx", "body": body_dir / "body.glb"}, provider="Mixamo")
    assert any("carried over" in n for n in back["notes"])
    again, _ = stage(work, "y", "animate", profile, {"blend": back_dir / back["files"]["blend"]}, clips={"move": clip(in_place=True)})
    assert again["stats"]["move_seconds"] == 1.0


def test_a_building_goes_through_every_stage(work):
    root = work[1]
    profile = {"kind": "building", "height": 0, "footprint": [6, 6], "lods": [3000, 1200, 450], "texture": 256}
    source = {"model": root / "hut.glb"}
    low, low_dir = stage(work, "b", "retopo", profile, source)
    assert all(abs(v - 6) < 0.3 for v in low["stats"]["size_m"][:2])
    baked, bake_dir = stage(work, "b", "bake", profile, {**source, "low": low_dir / low["files"]["blend"]})
    levels, lod_dir = stage(work, "b", "lod", profile, {"blend": bake_dir / baked["files"]["blend"]})
    stage(work, "b", "export", profile, {"blend": lod_dir / levels["files"]["blend"]})


def test_errors_name_the_reason(work):
    with pytest.raises(blender.BlenderError, match="A-pose"):
        profile = {"kind": "humanoid", "height": 2.0, "lods": [3000, 1200, 450], "texture": 256}
        low, d = stage(work, "e", "retopo", {**profile, "kind": "building", "footprint": [2, 2]}, {"model": work[1] / "hut.glb"})
        stage(work, "e", "rig", profile, {"blend": d / low["files"]["blend"]})
