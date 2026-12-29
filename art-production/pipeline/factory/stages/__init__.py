"""The production stages, in order. Each run of a stage makes one immutable version that the owner judges."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from . import blender_stages, generate, references


@dataclass(frozen=True)
class Stage:
    id: str
    title: str
    slot: str  # slot of its item on the Review Board
    kind: str  # item kind on the Review Board
    run: Callable
    needs: tuple[str, ...] = ()
    optional: tuple[str, ...] = ()
    gpu: bool = False
    vram: float | None = None  # GB it needs, when less than a 3D generation
    busy: str = ""  # lifecycle state while it runs
    review: str = ""  # lifecycle state while it waits for a verdict
    corrects: bool = False  # accepts a .blend corrected by hand
    required: bool = True  # its approval is needed for the final export


STAGES: dict[str, Stage] = {s.id: s for s in (
    Stage("references", "Reference preparation", "F00-REF", "image", references.run, gpu=True, vram=5,
          busy="PREPARING_REFERENCES", review="REFERENCES_REVIEW"),
    Stage("generate", "Image to 3D", "F01-GEN", "model", generate.run, ("references",), gpu=True,
          busy="GENERATING", review="GENERATION_REVIEW"),
    Stage("weapon", "Weapon, image to 3D", "F01-WPN", "model", generate.run_weapon, ("references",), gpu=True,
          busy="GENERATING", review="GENERATION_REVIEW"),
    Stage("inspect", "Geometry inspection", "F02-GEO", "model", blender_stages.inspect, ("generate",),
          busy="INSPECTING_GEOMETRY", review="GEOMETRY_REVIEW"),
    Stage("retopo", "Retopology", "F03-TOP", "model", blender_stages.retopo, ("inspect",), ("weapon",),
          busy="RETOPOLOGY", review="TOPOLOGY_REVIEW", corrects=True),
    Stage("bake", "UV and PBR bake", "F04-MAT", "model", blender_stages.bake, ("retopo",),
          busy="TEXTURE_BAKING", review="MATERIAL_REVIEW", corrects=True),
    Stage("body", "Rigging body", "F05-BDY", "model", blender_stages.body, ("bake",),
          busy="RIGGING", review="RIG_REVIEW", required=False),
    Stage("rig", "Rig and skin", "F05-RIG", "model", blender_stages.rig, ("bake",), ("body",),
          busy="RIGGING", review="RIG_REVIEW", corrects=True),
    Stage("animate", "Animation", "F06-ANI", "model", blender_stages.animate, ("rig",),
          busy="ANIMATION_VALIDATION", review="ANIMATION_REVIEW", corrects=True),
    Stage("lod", "Levels of detail", "F07-LOD", "model", blender_stages.lod, ("animate",),
          busy="LOD_GENERATION", review="LOD_REVIEW"),
    Stage("export", "Final export", "F08-EXP", "model", blender_stages.export, ("lod",),
          busy="FINAL_VALIDATION", review="FINAL_REVIEW"),
)}
ORDER = list(STAGES)
