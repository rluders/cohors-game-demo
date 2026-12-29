#!/usr/bin/env python3
"""Check a critique and post it to the review board, signed by the art critic.

    python3 post.py critique.json [--dry-run | --comment] [--chain]

On a version of the asset factory it gives the verdict, as the owner allowed. On anything else, or with --comment, it only
leaves the critique as a comment. --chain also approves the waiting steps that an approved version was made from.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BOARD = os.environ.get("COHORS_FACTORY_BOARD_URL", "http://localhost:3030")
AUTHOR = "art-critic"
SCORES = ("brief", "silhouette", "form", "value", "materials", "readability", "finish")
LEVELS = ("blocker", "major", "minor", "polish")
STAGES = ("brief", "references", "generate", "weapon", "inspect", "retopo", "bake", "rig", "animate", "lod", "export", "engine")
STATUS = {"approve": "approved", "changes": "changes_requested", "reject": "rejected"}
TITLE = {"approve": "APPROVE", "changes": "ASK FOR CHANGES", "reject": "REJECT"}


def faults(c):
    """Everything that is wrong with the critique itself."""
    out = [f"{k} is missing" for k in ("item", "verdict", "summary", "scores", "problems", "works") if not c.get(k) and k != "problems"]
    if out:
        return out
    if c["verdict"] not in TITLE:
        return [f"verdict must be one of {', '.join(TITLE)}"]
    s, problems = c["scores"], c.get("problems", [])
    bad = [k for k in s if k not in SCORES or type(s[k]) is not int or not 1 <= s[k] <= 5]
    if bad:
        return [f"scores: {', '.join(bad)} must be known and a whole number from 1 to 5"]
    lacking = [k for k in SCORES if k not in s]
    if lacking and not c.get("not_seen"):
        out.append(f"no score for {', '.join(lacking)}: say under not_seen why")
    if len(s) < 3:
        out.append("give at least three scores")
    for i, p in enumerate(problems, 1):
        out += [f"problem {i}: {k} is missing" for k in ("where", "what", "fix") if not str(p.get(k, "")).strip()]
        if p.get("level") not in LEVELS:
            out.append(f"problem {i}: level must be one of {', '.join(LEVELS)}")
        if p.get("stage") not in STAGES:
            out.append(f"problem {i}: stage must be one of {', '.join(STAGES)}")
    if len(problems) > 7:
        out.append("at most seven problems: keep the ones that matter")
    if out:
        return out
    levels, mean = {p["level"] for p in problems}, sum(s.values()) / len(s)
    if c["verdict"] == "approve" and (levels & {"blocker", "major"} or min(s.values()) < 3 or mean < 3.5):
        out.append(f"approve does not fit: lowest score {min(s.values())}, average {mean:.1f}, levels {sorted(levels)}")
    if c["verdict"] != "approve" and not problems:
        out.append("name the problems")
    if c["verdict"] == "reject" and not ("blocker" in levels or min(s.values()) == 1):
        out.append("reject needs a blocker or a score of 1")
    return out


def text(c):
    s = c["scores"]
    lines = [f"Art critic: {TITLE[c['verdict']]} ({sum(s.values()) / len(s):.1f} of 5)", c["summary"].strip(), "",
             "Scores: " + ", ".join(f"{k} {s[k]}" for k in SCORES if k in s), "", "Works:"] + [f"- {w}" for w in c["works"]]
    if c.get("problems"):
        lines += ["", "To fix:"]
        for i, p in enumerate(sorted(c["problems"], key=lambda p: LEVELS.index(p["level"])), 1):
            lines.append(f"{i}. [{p['level']}, {p['stage']}] {p['where']}: {p['what']} Fix: {p['fix']}")
    if c.get("not_seen"):
        lines += ["", "Not judged: " + "; ".join(c["not_seen"])]
    if c.get("conflict"):
        lines += ["", "Note: " + c["conflict"]]
    return "\n".join(lines)


def call(path, body=None):
    req = urllib.request.Request(BOARD + path, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"The board refused it: {e.read().decode()[:300]}")


def chain(version):
    """The versions behind this one that still wait, oldest first."""
    asset = call(f"/api/factory/assets/{version.split('/')[0]}")
    known, found, todo = {v["id"]: v for v in asset["versions"]}, [], [version]
    while todo:
        for parent in known[todo.pop()]["parents"].values():
            if parent in known and parent not in found:
                found.append(parent)
                todo.append(parent)
    order = asset["route"]
    return sorted((known[i] for i in found if known[i]["status"] == "to_review" and known[i]["item"]), key=lambda v: order.index(v["stage"]))


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    with open(sys.argv[1], encoding="utf-8") as f:
        c = json.load(f)
    wrong = faults(c)
    if wrong:
        sys.exit("The critique is not ready:\n- " + "\n- ".join(wrong))
    comment = text(c)
    print(comment)
    if "--dry-run" in sys.argv:
        return
    url = "/api/items/" + urllib.parse.quote(c["item"], safe="")
    version = call(url)["item"]["meta"].get("factory_version")
    if not version or "--comment" in sys.argv:
        call(url + "/comments", {"comment": comment, "author": AUTHOR})
        print("\nPosted as a comment. The status is unchanged: the owner decides.")
        return
    if c["verdict"] == "approve" and "--chain" in sys.argv:
        for v in chain(version):
            failed = [k["name"] for k in v["report"].get("checks", []) if not k["ok"] and k.get("level", "error") == "error"]
            if failed:
                sys.exit(f"{v['id']} failed {', '.join(failed)}: judge it on its own")
            call("/api/items/" + urllib.parse.quote(v["item"], safe=""), {"verdict": "approved", "actor": AUTHOR, "comment": f"Art critic: approved as a step of {version}, which was judged as a whole."})
            print("approved", v["id"])
    call(url, {"verdict": STATUS[c["verdict"]], "actor": AUTHOR, "comment": comment})
    print(f"\nVerdict given on {version}: {STATUS[c['verdict']]}. The owner can undo it on the board.")


if __name__ == "__main__":
    main()
