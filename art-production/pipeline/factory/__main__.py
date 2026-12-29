"""python -m factory serve | doctor"""
from __future__ import annotations

import argparse
import json
import logging
import signal
import sys
import threading

from .comfy import Comfy, ComfyError
from .config import Config
from .guards import Guard, snapshot

WORKFLOWS = ("WF-00-reference-preparation.json", "WF-01-image-to-3d.json", "WF-02-mesh-preview.json", "WF-03-material-generation.json")


def doctor(cfg: Config) -> int:
    """Check the installation without running anything heavy."""
    bad = 0
    print("machine   ", json.dumps(snapshot(cfg.repo)))
    for p in Guard(cfg).problems(gpu=True, load=True):
        print("  waiting ", p)
    print("blender   ", " ".join(cfg.blender_command()))
    comfy = Comfy(cfg)
    try:
        print("comfyui   ", json.dumps(comfy.describe()))
        for name in WORKFLOWS:
            problems = comfy.validate(json.loads((cfg.art / "comfyui/workflows" / name).read_text()))
            bad += len(problems)
            print("workflow  ", name, "ok" if not problems else "; ".join(problems))
    except ComfyError as e:
        print("comfyui   ", e, "| can be started:", bool(cfg.comfy_install()))
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(prog="factory")
    ap.add_argument("command", choices=("serve", "doctor"))
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    cfg = Config.load()
    if a.command == "doctor":
        return doctor(cfg)
    from .runner import Runner
    from .server import make_server

    server = make_server(runner := Runner(cfg))  # binds the port first: a second service must not touch the jobs
    runner.start()
    for s in (signal.SIGINT, signal.SIGTERM):
        signal.signal(s, lambda *_: threading.Thread(target=server.shutdown).start())
    logging.info("asset factory on http://%s:%s", cfg.host, cfg.port)
    server.serve_forever()
    runner.stop()
    runner.comfy.stop_own()
    return 0


if __name__ == "__main__":
    sys.exit(main())
