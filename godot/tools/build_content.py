#!/usr/bin/env python3
"""Generate godot/content/ from the "game data" tables of the GDD (website/content/game-design),
and the stats block of every unit and building page from the same tables.

  build_content.py           write the resources and the stats blocks
  build_content.py --check   exit 1 when a generated file differs from what the GDD says

The GDD is the authority for balance values; the .tres files are never edited by hand.
"""
import re
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
GDD = PROJECT.parent / "website" / "content" / "game-design"
CONTENT = PROJECT / "content"
RULE_PAGES = ["systems/economy.mdx", "systems/construction.mdx", "systems/production.mdx", "systems/rift-site.mdx",
              "systems/combat-model.mdx", "systems/vision.mdx"]

FACTIONS = {"Dominion": "dominion", "Clans": "clans"}
DOMAINS = {"Ground": "ground", "Naval": "water", "Air": "air"}
LAYERS = {"Ground": 1, "Naval": 2, "Air": 4, "Structure": 8}
KINDS = ["Worker", "Soldier", "Vehicle", "Creature"]
DELIVERIES = ["Instant", "Travelling", "Arcing"]
POLICIES = ["Direct", "Contact", "Indirect"]
SITES = ["Land", "Coastal"]
ABILITY_TARGETS = ["Itself", "Unit", "Vehicle", "Point"]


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
    stats, bodies, healing = tables("units/unit-stat-baseline.mdx")
    body_of = {code(row["ID"]): row for row in bodies}
    heals = {code(row["ID"]): row for row in healing}
    files = {}
    for row in stats:
        key = code(row["ID"])
        body = body_of.pop(key)
        heal = heals.pop(key, {"Health per second": "0", "Reach": "0", "Search radius": "0"})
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
            "suppression": number(body["Suppression"]), "suppression_resistance": number(body["Resistance"]),
            "heal_per_second": number(heal["Health per second"]), "heal_range": float_of(heal["Reach"]),
            "heal_search_radius": float_of(heal["Search radius"]),
        })
        node = "".join(part.capitalize() for part in key.split("_"))
        files[f"units/{key}.tscn"] = scene(node, "res://game/entities/game_unit.gd", f"res://content/units/{key}.tres")
    if body_of or heals:
        sys.exit(f"units without stats: {', '.join([*body_of, *heals])}")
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


def typed(cell: str, neutral=0) -> tuple:
    """"35 Piercing" -> (35, "Piercing"); a dash -> (neutral, "")."""
    return (neutral, "") if cell == "–" else (number(cell.split()[0]), cell.split()[1])


def abilities() -> dict:
    rows, effects = tables("systems/abilities-and-effects.mdx")
    files = {}
    aims, results = tables("systems/abilities-and-effects.mdx", "(ability data)")
    for row, aim, result in zip(rows, aims, results, strict=True):
        if not row["Ability"] == aim["Ability"] == result["Ability"]:
            sys.exit(f"the ability tables list different abilities: {row['Ability']}")
        unit_damage, building_damage = typed(result["Damage to units"]), typed(result["Damage to buildings"])
        key = code(row["ID"])
        files[f"abilities/{key}.tres"] = resource("AbilityData", "res://game/data/ability_data.gd", {
            "id": Name(key), "display_name": row["Ability"], "unit": Name(code(row["Unit"])),
            "cost_aether": number(row["Aether"]), "cooldown": float_of(row["Cooldown"]),
            "target": ABILITY_TARGETS.index(aim["Target"]), "range": float_of(aim["Range"]),
            "needs_line": aim["Direct line"] == "Yes", "radius": float_of(aim["Radius"]),
            "effect": Name("".join(codes(row["Effect"]))), "effect_seconds": float_of(row["Seconds"]),
            "aftermath": Name("".join(codes(row["Aftermath"]))), "aftermath_seconds": float_of(row["Aftermath seconds"]),
            "unit_damage": unit_damage[0], "unit_damage_type": Name(unit_damage[1]),
            "building_damage": building_damage[0], "building_damage_type": Name(building_damage[1]),
            "reveal_seconds": float_of(result["Reveal"])})
    for row in effects:
        key = code(row["ID"])
        files[f"effects/{key}.tres"] = resource("EffectData", "res://game/data/effect_data.gd", {
            "id": Name(key), "display_name": row["Effect"], "speed": float_of(row["Speed"]),
            "attack_cooldown": float_of(row["Attack cooldown"]),
            "damage_taken": float(typed(row["Damage taken"], 1)[0]), "damage_taken_type": Name(typed(row["Damage taken"], 1)[1])})
    return files


def upgrades() -> dict:
    rows, changes = tables("systems/upgrades.mdx")
    files = {}
    for row in rows:
        key = code(row["ID"])
        materials, aether = row["Cost M/A"].split("/")
        mine = ", ".join('{"unit": &"%s", "value": &"%s", "factor": %s}' % (
            "".join(codes(c["Unit"])), code(c["Value"]), repr(float_of(c["Factor"]))) for c in changes if c["Upgrade"] == row["Upgrade"])
        if not mine:
            sys.exit(f"{row['Upgrade']} changes nothing")
        files[f"upgrades/{key}.tres"] = resource("TeamUpgradeData", "res://game/data/team_upgrade_data.gd", {
            "id": Name(key), "display_name": row["Upgrade"], "faction": Name(FACTIONS[row["Faction"]]),
            "building": Name(code(row["Building"])), "cost_materials": int(materials), "cost_aether": int(aether),
            "seconds": float_of(row["Seconds"]), "changes": Raw(f"Array[Dictionary]([{mine}])")})
    if unknown := {c["Upgrade"] for c in changes} - {row["Upgrade"] for row in rows}:
        sys.exit(f"changes of unknown upgrades: {', '.join(unknown)}")
    return files


def rules() -> dict:
    script = (PROJECT / "game" / "data" / "rules_data.gd").read_text(encoding="utf-8")
    kinds = dict(re.findall(r"^@export var (\w+): (\w+)", script, re.M))
    values = {}
    for page in RULE_PAGES:
        for rows in tables(page):
            if "Key" not in rows[0]:
                continue  # the damage matrix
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
    (rows,) = [t for t in tables("systems/combat-model.mdx") if "Key" not in t[0]]
    corner = next(iter(rows[0]))
    armors = [key for key in rows[0] if key != corner]
    names = lambda values: Raw("PackedStringArray(%s)" % ", ".join(f'"{v}"' for v in values))
    cells = ", ".join(repr(float(row[armor])) for row in rows for armor in armors)
    return {"combat/damage_matrix.tres": resource("", "res://addons/cohors/dotnet/Combat/DamageTypeMatrixResource.cs", {
        "DamageTypes": names(row[corner] for row in rows), "ArmorClasses": names(armors),
        "Multipliers": Raw(f"PackedFloat32Array({cells})"), "MinimumDamage": 1})}


FACTION_PAGES = {"Dominion": "human-dominion", "Clans": "orc-clans"}
STATS_BLOCK = re.compile(r"(\{/\* stats:start \*/\}\n).*?(\{/\* stats:end \*/\})", re.S)


def table(cells: dict) -> str:
    return "\n".join(["| " + " | ".join(cells) + " |", "|" + "---|" * len(cells),
                      "| " + " | ".join(cells.values()) + " |"])


def cost(cell: str) -> str:
    materials, aether = cell.split("/")
    return f"{materials} Materials" + (f", {aether} Aether" if aether != "0" else "")


def pages() -> dict:
    """Unit and building pages with an up-to-date stats block."""
    stats, bodies, healing = tables("units/unit-stat-baseline.mdx")
    heals = {row["ID"]: row for row in healing}
    (counters,) = tables("units/unit-stat-baseline.mdx", "Counters")
    (houses,) = tables("buildings/building-stat-baseline.mdx")
    body_of = {row["ID"]: row for row in bodies}
    counter_of = {name: row for row in counters for name in row["Unit"].split(", ")}
    page_of = {code(row["ID"]): (row[column], f"{folder}/{FACTION_PAGES[row['Faction']]}/"
                                 + row[column].lower().replace(" ", "-"))
               for folder, column, rows in (("units", "Unit", stats), ("buildings", "Building", houses)) for row in rows}
    link = lambda key: "[{}](/docs/game-design/{})".format(*page_of[key])
    links = lambda keys: ", ".join(map(link, keys)) or "–"
    blocks = {}
    for row in stats:
        key, body, counter = code(row["ID"]), body_of[row["ID"]], counter_of[row["Unit"]]
        blocks[key] = [
            table({"Health": row["HP"], "Armor": row["Armor"], "Speed": f"{row['Speed']} m/s", "Sight": f"{row['Sight']} m",
                   "Supply": row["Supply"], "Cost": cost(row["Cost M/A"]), "Time": f"{row['Time']} s",
                   "Produced at": links(code(h["ID"]) for h in houses if key in codes(h["Produces"]))}),
            table({"Weapon": row["Weapon"], "Damage": f"{row['Damage']} {row['Damage type']}", "Range": f"{row['Range']} m",
                   "Cooldown": f"{row['Cooldown']} s", "Targets": row["Targets"], "Line of sight": body["Line of sight"],
                   "Blast radius": "–" if body["Blast radius"] == "0" else f"{body['Blast radius']} m",
                   "Suppression": "–" if body["Suppression"] == "0" else f"{body['Suppression']} %"}),
            *([table({"Heals": f"{heals[row['ID']]['Health per second']} per second", "Reach": f"{heals[row['ID']]['Reach']} m",
                      "Looks for wounded within": f"{heals[row['ID']]['Search radius']} m"})] if row["ID"] in heals else []),
            f"**Strong against:** {counter['Strong against'].replace('—', 'nothing')}  \n"
            f"**Countered by:** {counter['Countered by']}",
            "Generated from the [Unit Stat Baseline](/docs/game-design/units/unit-stat-baseline), "
            "which also explains the terms."]
    for row in houses:
        key = code(row["ID"])
        width, depth = row["Footprint"].split("×")
        blocks[key] = [
            table({"Health": row["HP"], "Armor": row["Armor"], "Footprint": f"{width} × {depth} m", "Sight": f"{row['Sight']} m",
                   "Cost": cost(row["Cost M/A"]), "Work": row["Work"], "Supply": row["Supply"], "Storage": row["Storage"],
                   "Drop-off": row["Drop-off"]}),
            table({"Requires": links(codes(row["Requires"])), "Produces": links(codes(row["Produces"])),
                   "Unlocks": links(code(h["ID"]) for h in houses if key in codes(h["Requires"]))}),
            "Generated from the [Building Stat Baseline](/docs/game-design/buildings/building-stat-baseline), "
            "which also explains the terms."]
    files = {}
    for key, block in blocks.items():
        path = GDD / f"{page_of[key][1]}.mdx"
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        if not STATS_BLOCK.search(text):
            sys.exit(f"{path.relative_to(PROJECT.parent)} is missing or has no stats block")
        files[path] = STATS_BLOCK.sub(lambda m: m[1] + "\n" + "\n\n".join(block) + "\n\n" + m[2], text)
    return files


def main() -> None:
    stale_pages = {path: text for path, text in pages().items() if path.read_text(encoding="utf-8") != text}
    files = {**units(), **buildings(), **abilities(), **upgrades(), **rules(), **damage_matrix()}
    stale = [name for name, text in files.items()
             if not (CONTENT / name).exists() or (CONTENT / name).read_text(encoding="utf-8") != text]
    known = {CONTENT / name for name in files}
    orphans = [p for folder in ("units", "buildings", "abilities", "effects", "upgrades") for p in (CONTENT / folder).glob("*.t*s*") if p not in known]
    if "--check" in sys.argv[1:]:
        for name in stale:
            print(f"content/{name} does not match the GDD")
        for path in orphans:
            print(f"{path.relative_to(PROJECT)} is not in the GDD")
        for path in stale_pages:
            print(f"{path.relative_to(PROJECT.parent)} does not match the stat baseline")
        sys.exit(1 if stale or orphans or stale_pages else 0)
    for path, text in stale_pages.items():
        path.write_text(text, encoding="utf-8")
    for name in stale:
        (CONTENT / name).parent.mkdir(parents=True, exist_ok=True)
        (CONTENT / name).write_text(files[name], encoding="utf-8")
    for path in orphans:
        path.unlink()
    print(f"{len(files)} files, {len(stale)} written, {len(orphans)} removed, {len(stale_pages)} pages updated")


if __name__ == "__main__":
    main()
