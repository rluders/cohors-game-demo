#!/usr/bin/env python3
"""Generate godot/content/ from the "game data" tables of the GDD (website/content/game-design).

  build_content.py           write the resources
  build_content.py --check   exit 1 when a generated file differs from what the GDD says

The GDD is the authority for balance values; the .tres files are never edited by hand.
"""
import re
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
GDD = PROJECT.parent / "website" / "content" / "game-design"
CONTENT = PROJECT / "content"
RULE_PAGES = ["systems/economy.mdx", "systems/construction.mdx", "systems/production.mdx", "systems/rift-site.mdx"]

FACTIONS = {"Dominion": "dominion", "Clans": "clans"}
DOMAINS = {"Ground": "ground", "Naval": "water", "Air": "air"}
LAYERS = {"Ground": 1, "Naval": 2, "Air": 4, "Structure": 8}
KINDS = ["Worker", "Soldier", "Vehicle", "Creature"]
DELIVERIES = ["Instant", "Travelling", "Arcing"]
POLICIES = ["Direct", "Contact", "Indirect"]
SITES = ["Land", "Coastal"]


def tables(page: str, marker: str = "(game data)"):
    """Rows (dicts) of the first table below every heading that contains the marker."""
    active, header, rows = False, None, []
    for line in (GDD / page).read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            active = marker in line
        elif header and not line.startswith("|"):
            yield rows
            active, header, rows = False, None, []
        elif active and line.startswith("|"):
            cells = [c.strip() for c in re.split(r"(?<!\\)\|", line)[1:-1]]
            if header is None:
                header = cells
            elif not set(line) <= set("|-: "):
                if len(cells) != len(header):
                    sys.exit(f"{page}: {len(cells)} cells, expected {len(header)}: {line}")
                rows.append(dict(zip(header, cells)))
    if rows:
        yield rows


def code(cell: str) -> str:
    return cell.strip("`")


def codes(cell: str) -> list:
    return re.findall(r"`([^`]+)`", cell)


def number(cell: str):
    value = float(cell.replace(",", ""))
    return int(value) if value.is_integer() else value


class Name(str):
    """A StringName value."""


class Raw(str):
    """Text written into the resource as is."""


def literal(value) -> str:
    if isinstance(value, Raw):
        return str(value)
    if isinstance(value, Name):
        return f'&"{value}"'
    if isinstance(value, str):
        return f'"{value}"'
    if isinstance(value, bool):
        return str(value).lower()
    return repr(value)


def resource(script_class: str, script: str, values: dict) -> str:
    kind = f' script_class="{script_class}"' if script_class else ""
    lines = [f'[gd_resource type="Resource"{kind} load_steps=2 format=3]', "",
             f'[ext_resource type="Script" path="{script}" id="1"]', "", "[resource]", 'script = ExtResource("1")']
    lines += [f"{key} = {literal(value)}" for key, value in values.items()]
    return "\n".join(lines) + "\n"


def scene(name: str, script: str, data: str) -> str:
    return "\n".join([
        "[gd_scene load_steps=3 format=3]", "",
        f'[ext_resource type="Script" path="{script}" id="1"]',
        f'[ext_resource type="Resource" path="{data}" id="2"]', "",
        f'[node name="{name}" type="Node3D"]', 'script = ExtResource("1")', 'data = ExtResource("2")', ""])


def float_of(cell: str) -> float:
    return float(number(cell))


def units() -> dict:
    stats, bodies = tables("units/unit-stat-baseline.mdx")
    body_of = {code(row["ID"]): row for row in bodies}
    files = {}
    for row in stats:
        key = code(row["ID"])
        body = body_of.pop(key)
        materials, aether = row["Cost M/A"].split("/")
        files[f"units/{key}.tres"] = resource("UnitData", "res://game/data/unit_data.gd", {
            "id": Name(key), "display_name": row["Unit"], "asset_id": row["Asset"],
            "faction": Name(FACTIONS[row["Faction"]]), "kind": KINDS.index(body["Kind"]),
            "domain": Name(DOMAINS[row["Domain"]]),
            "cost_materials": int(materials), "cost_aether": int(aether),
            "production_seconds": float_of(row["Time"]), "supply": number(row["Supply"]),
            "max_health": number(row["HP"]), "armor_class": Name(row["Armor"]), "sight": number(row["Sight"]),
            "speed": float_of(row["Speed"]), "acceleration": float_of(body["Acceleration"]),
            "radius": float_of(body["Radius"]), "height": float_of(body["Height"]),
            "altitude": float_of(body["Altitude"]),
            "weapon_name": row["Weapon"], "damage_type": Name(row["Damage type"]), "damage": number(row["Damage"]),
            "target_layers": sum(LAYERS[t.strip()] for t in row["Targets"].split(",")),
            "attack_range": float_of(row["Range"]), "cooldown": float_of(row["Cooldown"]),
            "delivery": DELIVERIES.index(body["Delivery"]), "projectile_speed": float_of(body["Projectile speed"]),
            "blast_radius": float_of(body["Blast radius"]), "fire_policy": POLICIES.index(body["Line of sight"]),
            "acquisition_radius": float_of(body["Acquisition"]), "leash": float_of(body["Leash"]),
        })
        node = "".join(part.capitalize() for part in key.split("_"))
        files[f"units/{key}.tscn"] = scene(node, "res://game/entities/game_unit.gd", f"res://content/units/{key}.tres")
    if body_of:
        sys.exit(f"units without stats: {', '.join(body_of)}")
    return files


def buildings() -> dict:
    (rows,) = tables("buildings/building-stat-baseline.mdx")
    files = {}
    for row in rows:
        key = code(row["ID"])
        materials, aether = row["Cost M/A"].split("/")
        width, depth = row["Footprint"].split("×")
        produces = ", ".join(f'&"{unit}"' for unit in codes(row["Produces"]))
        files[f"buildings/{key}.tres"] = resource("BuildingData", "res://game/data/building_data.gd", {
            "id": Name(key), "display_name": row["Building"], "asset_id": row["Asset"],
            "faction": Name(FACTIONS[row["Faction"]]),
            "cost_materials": int(materials), "cost_aether": int(aether), "work": number(row["Work"]),
            "supply": number(row["Supply"]), "storage": number(row["Storage"]),
            "is_drop_off": row["Drop-off"] == "Yes",
            "max_health": number(row["HP"]), "armor_class": Name(row["Armor"]),
            "footprint": Raw(f"Vector2i({width}, {depth})"), "sight": number(row["Sight"]),
            "site": SITES.index(row["Site"]), "requires": Name("".join(codes(row["Requires"]))),
            "produces": Raw(f"Array[StringName]([{produces}])"),
        })
        node = "".join(part.capitalize() for part in key.split("_"))
        files[f"buildings/{key}.tscn"] = scene(node, "res://game/entities/game_building.gd",
                                               f"res://content/buildings/{key}.tres")
    return files


def abilities() -> dict:
    rows, effects = tables("systems/abilities-and-effects.mdx")
    files = {}
    for row in rows:
        key = code(row["ID"])
        files[f"abilities/{key}.tres"] = resource("AbilityData", "res://game/data/ability_data.gd", {
            "id": Name(key), "display_name": row["Ability"], "unit": Name(code(row["Unit"])),
            "cost_aether": number(row["Aether"]), "cooldown": float_of(row["Cooldown"]),
            "effect": Name(code(row["Effect"])), "effect_seconds": float_of(row["Seconds"]),
            "aftermath": Name(code(row["Aftermath"])), "aftermath_seconds": float_of(row["Aftermath seconds"])})
    for row in effects:
        key = code(row["ID"])
        files[f"effects/{key}.tres"] = resource("EffectData", "res://game/data/effect_data.gd", {
            "id": Name(key), "display_name": row["Effect"], "speed": float_of(row["Speed"]),
            "attack_cooldown": float_of(row["Attack cooldown"])})
    return files


def rules() -> dict:
    script = (PROJECT / "game" / "data" / "rules_data.gd").read_text(encoding="utf-8")
    kinds = dict(re.findall(r"^@export var (\w+): (\w+)", script, re.M))
    values = {}
    for page in RULE_PAGES:
        for rows in tables(page):
            for row in rows:
                key = code(row["Key"])
                if key not in kinds or key in values:
                    sys.exit(f"{page}: {key} is repeated or not a property of RulesData")
                value = number(row["Value"])
                if kinds[key] == "int" and not isinstance(value, int):
                    sys.exit(f"{page}: {key} must be an integer")
                values[key] = float(value) if kinds[key] == "float" else value
    if missing := kinds.keys() - values.keys():
        sys.exit(f"RulesData properties missing from the GDD: {', '.join(sorted(missing))}")
    return {"rules.tres": resource("RulesData", "res://game/data/rules_data.gd", values)}


def damage_matrix() -> dict:
    (rows,) = tables("systems/combat-model.mdx")
    corner = next(iter(rows[0]))
    armors = [key for key in rows[0] if key != corner]
    names = lambda values: Raw("PackedStringArray(%s)" % ", ".join(f'"{v}"' for v in values))
    cells = ", ".join(repr(float(row[armor])) for row in rows for armor in armors)
    return {"combat/damage_matrix.tres": resource("", "res://addons/cohors/dotnet/Combat/DamageTypeMatrixResource.cs", {
        "DamageTypes": names(row[corner] for row in rows), "ArmorClasses": names(armors),
        "Multipliers": Raw(f"PackedFloat32Array({cells})"), "MinimumDamage": 1})}


def main() -> None:
    files = {**units(), **buildings(), **abilities(), **rules(), **damage_matrix()}
    stale = [name for name, text in files.items()
             if not (CONTENT / name).exists() or (CONTENT / name).read_text(encoding="utf-8") != text]
    known = {CONTENT / name for name in files}
    orphans = [p for folder in ("units", "buildings", "abilities", "effects") for p in (CONTENT / folder).glob("*.t*s*") if p not in known]
    if "--check" in sys.argv[1:]:
        for name in stale:
            print(f"content/{name} does not match the GDD")
        for path in orphans:
            print(f"{path.relative_to(PROJECT)} is not in the GDD")
        sys.exit(1 if stale or orphans else 0)
    for name in stale:
        (CONTENT / name).parent.mkdir(parents=True, exist_ok=True)
        (CONTENT / name).write_text(files[name], encoding="utf-8")
    for path in orphans:
        path.unlink()
    print(f"{len(files)} files, {len(stale)} written, {len(orphans)} removed")


if __name__ == "__main__":
    main()
