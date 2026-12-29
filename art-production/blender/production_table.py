"""Print the building production table (MDX) from review-status.toml and the produce_lp reports.

    python3 production_table.py            # prints the table
    python3 production_table.py --check    # also checks that every listed file exists (exit 1 if not)
"""
import json
import os
import sys
import tomllib

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
STATUS = os.path.join(REPO, "art-production/buildings/review-status.toml")
NAMES = {
    "H-DOM-BLD-01": "Command Center", "H-DOM-BLD-02": "Barracks", "H-DOM-BLD-03": "Farm",
    "H-DOM-BLD-04": "Depot", "H-DOM-BLD-05": "Armored Hangar", "H-DOM-BLD-06": "Coastal Shipyard",
    "O-CLN-BLD-01": "War Hall", "O-CLN-BLD-02": "War Forge", "O-CLN-BLD-03": "War Engine Foundry",
    "O-CLN-BLD-04": "Warehouse", "O-CLN-BLD-05": "Sky Roost", "O-CLN-BLD-06": "Tide Forge",
}
BUDGET = {25: 8000, 36: 10000, 42: 12000, 49: 12000, 64: 15000}


def rows(check=False):
    st = tomllib.load(open(STATUS, "rb"))
    missing, out = [], []
    for aid, name in NAMES.items():
        s = st.get(aid, {"status": "missing", "notes": ""})
        rp = os.path.join(REPO, "art-production/buildings", aid.lower(), "blender", f"{aid.lower()}_ai.json")
        if not os.path.exists(rp):
            out.append((aid, name, s, None))
            missing.append(rp)
            continue
        r = json.load(open(rp))
        for k in ("glb", "lod1", "web_glb"):
            if r.get(k) and not os.path.exists(r[k]):
                missing.append(r[k])
        out.append((aid, name, s, r))
    return out, missing


def main():
    check = "--check" in sys.argv
    out, missing = rows(check)
    print("| Asset | Status | Source | Tris (budget) | LOD1 | Size (m) | Hero IoU | Mesh QA | Notes |")
    print("| --- | --- | --- | ---: | ---: | --- | ---: | --- | --- |")
    for aid, name, s, r in out:
        if not r:
            print(f"| {aid} {name} | **{s['status']}** | — | — | — | — | — | — | {s.get('notes', '')} |")
            continue
        fx, fy = r["footprint"]
        b = BUDGET.get(fx * fy, "?")
        d = r["dims"]
        iou = (r.get("fit") or {}).get("iou")
        qa = "pass" if not r.get("meshqa_fails") else ", ".join(r["meshqa_fails"])
        print(f"| {aid} {name} | **{s['status']}** | {s.get('source', '')} | {r['tris']:,} ({b:,}) | "
              f"{r.get('lod1_tris', 0):,} | {d[0]:.1f} × {d[1]:.1f} × {d[2]:.1f} on {fx} × {fy} | "
              f"{iou:.2f} | {qa} | {s.get('notes', '')} |")
    if check:
        for m in missing:
            print("MISSING", m, file=sys.stderr)
        sys.exit(1 if missing else 0)


if __name__ == "__main__":
    main()
