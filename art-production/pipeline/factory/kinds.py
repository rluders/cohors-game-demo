"""What differs between characters, vehicles and buildings: the stages, the method and the sizes."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Kind:
    stages: tuple[str, ...]
    method: str  # how the 3D model is made unless a recipe says otherwise
    profile: dict = field(default_factory=dict)


SIDE = ("weapon", "body")  # optional steps beside the line: nothing waits for them, and they start nothing
_SOLID = ("references", "generate", "inspect", "retopo", "bake", "lod", "export")
KINDS = {
    "humanoid": Kind(("references", "generate", "weapon", "inspect", "retopo", "bake", "body", "rig", "animate", "lod", "export"), "multiview",
                     {"height": 2.0, "lods": [36000, 14000, 5000], "texture": 4096, "weapon_texture": 1024, "weapon_length": 1.1, "weapon_hold": "melee", "weapon_grip": 0.2}),
    "vehicle": Kind(_SOLID, "multiview", {"height": 2.0, "lods": [12000, 5000, 1800], "texture": 2048}),
    # Buildings follow the rules R-18 to R-23 of the asset pipeline: one hero image gives the best result.
    "building": Kind(_SOLID, "pixal", {"footprint": [6, 6], "lods": [10000, 5000, 3000], "texture": 2048}),
}
OF_CATEGORY = {"characters": "humanoid", "vehicles": "vehicle", "buildings": "building"}


def building_budget(area: int) -> int:
    """Triangles by footprint, the same table as blender/lowpoly.py."""
    return next((n for limit, n in ((25, 8000), (36, 10000), (49, 12000)) if area <= limit), 15000)


def kind_of(asset: dict) -> Kind:
    return KINDS[asset["profile"].get("kind", "humanoid")]


def needs(asset: dict, stage: str, default: tuple[str, ...]) -> tuple[str, ...]:
    """The detail levels follow the animation, or the materials when the asset has no skeleton."""
    return ("bake",) if stage == "lod" and "animate" not in kind_of(asset).stages else default


def following(asset: dict, stage: str) -> str | None:
    """The stage that comes next by itself; a weapon joins the figure at the retopology, a rigging body at the rig."""
    if stage in SIDE:
        return None
    main = [s for s in kind_of(asset).stages if s not in SIDE]
    i = main.index(stage) + 1
    return main[i] if i < len(main) else None
