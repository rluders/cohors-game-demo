"""Stages 02 to 08. The work happens in blender/factory/; here the inputs and settings are gathered."""
from __future__ import annotations

import json
import shutil

from ..kinds import kind_of


def _profile(ctx) -> dict:
    p = ctx.asset["profile"]
    return {**p, **{k: v for k, v in ctx.params.items() if k in p}}


def _run(ctx, stage: str, inputs: dict, **extra) -> dict:
    job = {"asset": ctx.asset["id"], "name": ctx.asset["name"], "inputs": {k: str(v) for k, v in inputs.items() if v},
           "profile": _profile(ctx), "method": ctx.parent("generate")["report"]["stats"].get("method_id", "multiview"), "params": ctx.params, **extra}
    if ctx.params.get("corrected"):
        job["corrected"] = str(ctx.inside(ctx.params["corrected"]))
    return ctx.blender(stage, job)


def inspect(ctx) -> dict:
    r = _run(ctx, "inspect", {"model": ctx.file("generate", "model")})
    # The generated mesh itself is what the owner looks at; the inspected copy shows the problems in colour.
    return r


def retopo(ctx) -> dict:
    return _run(ctx, "retopo", {"model": ctx.file("generate", "model"), "weapon": ctx.file("weapon", "model", optional=True)})


def bake(ctx) -> dict:
    views = {role: ctx.file("references", role, optional=True) for v in ("front", "right", "back", "left", "top", "hero") for role in (v, f"{v}_mask")}
    return _run(ctx, "bake", {**views, "low": ctx.file("retopo", "blend"), "model": ctx.file("generate", "model"),
                              "weapon": ctx.file("weapon", "model", optional=True)})


def body(ctx) -> dict:
    return _run(ctx, "body", {"blend": ctx.file("bake", "blend")})


def rig(ctx) -> dict:
    p, inputs = ctx.params, {"blend": ctx.file("bake", "blend")}
    if p.get("provider", "rigify") == "rigify" or p.get("corrected"):
        return _run(ctx, "rig", inputs)
    plain = ctx.file("body", "fbx_skeleton" if p.get("upload") == "skeleton" else "fbx")
    rigged = ctx.out / "rigged-outside.fbx"
    if p.get("rigged"):
        shutil.copyfile(ctx.inside(p["rigged"]), rigged)
    else:
        ctx.runner.library.online("mixamo").rig(plain, rigged, tell=lambda part, text: ctx.progress(0.05 + 0.3 * part, text), cancelled=ctx.cancelled)
    r = _run(ctx, "rig", {**inputs, "rigged": rigged, "body": ctx.file("body", "main")}, provider="Mixamo")
    r["files"]["rigged_outside"] = rigged.name
    r["stats"]["rigged_by"] = "Mixamo"
    return r


def animate(ctx) -> dict:
    clips = ctx.runner.library.resolve(ctx.params.get("clips") or {})
    r = _run(ctx, "animate", {"blend": ctx.file("rig", "blend")}, clips=clips)
    r["stats"] |= {f"{slot}_from": f"{c['provider']}: {c['title']}" for slot, c in clips.items()}
    return r


def lod(ctx) -> dict:
    return _run(ctx, "lod", {"blend": ctx.file("animate" if "animate" in kind_of(ctx.asset).stages else "bake", "blend")})


def export(ctx) -> dict:
    r = _run(ctx, "export", {"blend": ctx.file("lod", "blend")})
    for role in ("basecolor", "normal", "orm", "emission"):
        source = ctx.file("bake", role, optional=True)
        if source:
            shutil.copyfile(source, ctx.out / f"{role}.png")
            r["files"][role] = f"{role}.png"
    ctx.progress(0.9, "importing into Godot")
    r["checks"].append(ctx.godot_check(ctx.out / r["files"]["main"]))
    chain = {s: {"version": v["id"], "status": v["status"], "failed_checks": [c["name"] for c in v["report"].get("checks", []) if not c["ok"]]}
             for s, v in ctx.lineage().items()}
    (ctx.out / "history.json").write_text(json.dumps(chain, indent=2) + "\n")
    r["files"]["history"] = "history.json"
    return r
