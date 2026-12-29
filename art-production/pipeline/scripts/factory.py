#!/usr/bin/env python3
"""Everyday work with the asset factory from the command line. The service must run (see ../README.md).

    factory.py status [ID ...]                 where every asset stands, what runs, what failed
    factory.py produce ID ... [--until export] take assets from their references to the export, one after the other
    factory.py rerun STAGE ID ...              run a stage again and everything after it (for example: bake)
    factory.py watch                           follow the queue until it is empty

produce adds an asset that is not in production yet, skips what already exists and goes on after an interruption: call it
again with the same names. The service runs one heavy job at a time and waits while the machine is busy; that is no error.
IDs may be patterns such as 'O-CLN-BLD-*'.
"""
import argparse
import fnmatch
import json
import os
import sys
import time
import urllib.error
import urllib.request

URL = os.environ.get("COHORS_FACTORY_URL", "http://127.0.0.1:3031") + "/v1"
# What each unit holds: its length in metres, from the page in website/content/game-design/units/, and for guns where along
# them the hand is. A gun is held with its muzzle in front, everything else by its
# light end; a staff is "melee" with a hand in the middle.
WEAPONS = {"H-DOM-UNIT-01": (0.7, 0.08), "H-DOM-UNIT-02": (0.9, 0.3), "H-DOM-UNIT-03": (1.3, 0.23), "O-CLN-UNIT-01": (0.9, None), "O-CLN-UNIT-03": (1.3, 0.18),
           "O-CLN-UNIT-07": (2.2, 0.5, "melee")}
# Sheets that break the standard layout. The Storm Roc looks to the left, and spreads its wings in the view from above.
SOURCES = {"O-CLN-UNIT-06": {"hero": "refs/hero.png", "front": "factory/panels/view-1.png", "right": "factory/panels/view-2-mirrored.png",
                             "back": "factory/panels/view-3.png", "left": "factory/panels/view-2.png"},
           "H-DOM-UNIT-07": {"hero": "refs/hero.png", **{side: f"factory/panels/{side}.png" for side in ("front", "right", "back", "left")}},
           "O-CLN-UNIT-07": {"hero": "refs/hero.png", "weapon": "refs/weapon.png", **{side: f"factory/panels/{side}.png" for side in ("front", "right", "back", "left")}}}
ENDED = ("done", "failed", "cancelled")


def call(path, body=None):
    req = urllib.request.Request(URL + path, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {"error": json.loads(e.read()).get("error", str(e))}
    except urllib.error.URLError as e:
        sys.exit(f"The factory does not answer at {URL}: {e.reason}")


def held(id):
    """Profile settings of the thing in the hand."""
    if id not in WEAPONS:
        return {}
    length, grip, hold = (*WEAPONS[id], "gun")[:3]
    return {"weapon_length": length, **({"weapon_hold": hold, "weapon_grip": grip} if grip is not None else {})}


def names(patterns):
    known = call("/assets")
    where = {a["id"]: a["category"] for a in known["available"] + known["assets"]}
    chosen = [i for p in patterns or ["*"] for i in sorted(where) if fnmatch.fnmatch(i, p.upper())]
    if not chosen:
        sys.exit("no asset has that name")
    return list(dict.fromkeys(chosen)), where


def fresh(asset):
    """Newest usable version of every stage."""
    out = {}
    for v in asset.get("versions", []):
        if not v["stale"] and v["id"] > out.get(v["stage"], {"id": ""})["id"]:
            out[v["stage"]] = v
    return out


def wait(jobs):
    left = set(jobs)
    while left:
        for id in sorted(left):
            job = call(f"/jobs/{id}")
            if job.get("state") in ENDED or "error" in job and "state" not in job:
                left.discard(id)
                print(f"  {job.get('stage')}: {job.get('state')} {job.get('error') or ''}", flush=True)
        if left:
            time.sleep(8)


def run(id, stage, **more):
    r = call(f"/assets/{id}/jobs", {"stage": stage, **more})
    if "jobs" not in r:
        print(f"  {stage}: {r.get('error')}", flush=True)
        return []
    return [j["id"] for j in r["jobs"]]


def produce(patterns, until):
    ids, where = names(patterns)
    for id in ids:
        print(id, flush=True)
        asset = call("/assets/" + id)
        if "error" in asset:
            asset = call("/assets", {"id": id, "category": where[id], "run_ahead": True, "profile": held(id)})
            if "error" in asset:
                print("  " + asset["error"])
                continue
        elif not asset["run_ahead"]:
            call("/assets/" + id, {"run_ahead": True})
        wait([j["id"] for j in asset["jobs"] if j["state"] not in ENDED])
        have = fresh(call("/assets/" + id))
        if "references" not in have:
            wait(run(id, "references", **({"params": {"sources": SOURCES[id]}} if id in SOURCES else {})))
        first = [s for s in ("generate", *(["weapon"] if id in WEAPONS else [])) if s not in have]
        # Seed 7 with the solid remesh gave the best buildings in every comparison so far.
        extra = {"params": {"seed": 7, "remesh": "solid"}} if where[id] == "buildings" else {}
        wait([j for s in first for j in run(id, s, **(extra if s == "generate" else {}))])
        have = fresh(call("/assets/" + id))
        if "generate" not in have or id in WEAPONS and "weapon" not in have:
            print("  stopped: no model; call this again when the reason above is gone")
        elif until not in have:
            run(id, "inspect", until=until)  # the queue does the rest while the next asset is prepared


def status(patterns):
    for id in names(patterns)[0]:
        a = call("/assets/" + id)
        if "error" in a:
            continue
        have = fresh(a)
        jobs = {s: [j for j in a["jobs"] if j["state"] == s] for s in ("running", "queued")}
        now = f"RUNS {jobs['running'][0]['stage']}: {jobs['running'][0]['message']}" if jobs["running"] else ""
        last = a["jobs"][0] if a["jobs"] else {}
        failed = f"FAILED {last['stage']}: {last['error'][:140]}" if last.get("state") == "failed" else ""
        print(f"{id:14}{a['name'][:22]:23}{' '.join(have) or '-'}  {now} {'+%d queued' % len(jobs['queued']) if jobs['queued'] else ''} {failed}")
        for v in have.values():
            for c in v["report"].get("checks", []):
                if not c["ok"] and c.get("level", "error") == "error":
                    print(f"{'':14}check failed in {v['id'].split('/', 1)[1]}: {c['name']}: {c.get('value')}")


def watch():
    while True:
        busy = [(a["id"], a["job"]) for a in call("/assets")["assets"] if a["job"] and a["job"]["state"] in ("running", "queued")]
        if not busy:
            return
        id, job = next((b for b in busy if b[1]["state"] == "running"), busy[0])
        print(f"{time.strftime('%H:%M:%S')} {id} {job['stage']}: {job['message']} ({len(busy)} assets waiting or running)", flush=True)
        time.sleep(30)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    sub.add_parser("status").add_argument("ids", nargs="*")
    p = sub.add_parser("produce")
    p.add_argument("ids", nargs="+")
    p.add_argument("--until", default="export")
    p = sub.add_parser("rerun")
    p.add_argument("stage")
    p.add_argument("ids", nargs="+")
    p.add_argument("--until", default="export")
    sub.add_parser("watch")
    a = ap.parse_args()
    if a.what == "status":
        status(a.ids)
    elif a.what == "produce":
        produce(a.ids, a.until)
    elif a.what == "watch":
        watch()
    else:
        for id in names(a.ids)[0]:
            print(id, "queued" if run(id, a.stage, until=a.until) else "not queued")


if __name__ == "__main__":
    main()
