"""Stands in for mixamo-mcp in the tests: the same tools and answers over MCP, without a browser. FAKE names what goes wrong."""
import json
import sys
from pathlib import Path

mode, fbx = sys.argv[1], Path(sys.argv[2])
s = {"screen": "animations", "id": None, "overdrive": 50, "upload": None, "seen": 0}
TOOLS = ["status", "list_animations", "select_animation", "set_param", "download_animation", "upload_character", "confirm_review", "close_upload_modal"]


def tool(name, a):
    if mode == "hang" and name == "list_animations":
        import time
        time.sleep(60)
    if name == "status":
        out = ["url: https://www.mixamo.com/#/", f"logged_in: {mode != 'signed-out'}"]
        if s["upload"]:
            s["seen"] += 1
            if s["upload"] == "processing" and s["seen"] > 1:
                s["upload"] = "markers" if mode == "markers" else "review"
            return "\n".join(out + ["screen: upload", f"state: {s['upload']}"])
        out += ["screen: animations", "character: Y Bot"]
        if s["id"]:
            out += [f"animation: Orc Walk (id={s['id']})", "description: x", f"params: {{'overdrive': {s['overdrive']}, 'mirror': False}}"]
        return "\n".join(out)
    if name == "list_animations":
        s["seen"] += 1
        if mode == "slow-cards" and s["seen"] < 3:
            return "Page 1 of 1 (0 total)"
        return "Page 1 of 1 (2 total)\n[ ] 101  Orc Walk\n[ ] 102  Orc Idle"
    if name == "select_animation":
        s["id"] = a["animation_id"]
        return f"Selected animation id={s['id']}"
    if name == "set_param":
        if mode != "dead-slider":  # the real server says so even when there is no slider
            s["overdrive"] = int(a["value"])
        return f"overdrive = {a['value']}"
    if name == "upload_character":
        s["upload"], s["seen"] = "processing", 0
        return "Upload started: body.fbx"
    if name in ("confirm_review", "close_upload_modal"):
        s["upload"] = None
        return "Confirmed."
    Path(a["output_path"]).write_bytes(b"<html>" if mode == "bad-file" else fbx.read_bytes())
    return f"Saved: {a['output_path']}"


for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m:
        continue
    if m["method"] == "initialize":
        r = {"protocolVersion": m["params"]["protocolVersion"], "capabilities": {"tools": {}}, "serverInfo": {"name": "fake", "version": "1"}}
    elif m["method"] == "tools/list":
        r = {"tools": [{"name": t, "inputSchema": {}} for t in TOOLS[: -1 if mode == "old" else None]]}
    elif mode == "crash":
        print("Traceback: the browser is gone", file=sys.stderr, flush=True)
        sys.exit(1)
    else:
        print("a stray line that is no JSON", flush=True)
        r = {"content": [{"type": "text", "text": tool(m["params"]["name"], m["params"]["arguments"])}], "isError": False}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
