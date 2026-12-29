"""Runs one Blender stage as its own background process: low priority, few threads, watched and cancellable."""
from __future__ import annotations

import json
import os
import signal
import subprocess
import threading
import time
from pathlib import Path

from .comfy import Cancelled
from .config import Config
from .guards import ResourceError, Watch

MARK = "FACTORY "
NOISE = ("OpenColorIO", "color_management", "The minor version")  # the Flatpak complains about its own colour profile


class BlenderError(RuntimeError):
    pass


def run(cfg: Config, stage: str, job: dict, out: Path, *, watch: Watch, cancelled: threading.Event, log, progress,
        timeout: float) -> dict:
    """Execute blender/factory/run.py for `stage`. Returns the report that the stage wrote."""
    spec = out / "job.json"
    spec.write_text(json.dumps({"stage": stage, "out": str(out), **job}, indent=2))
    script = cfg.art / "blender/factory/run.py"
    cmd = ["nice", "-n", "10", *cfg.blender_command(), "-b", "--factory-startup", "-noaudio", "-t", str(cfg.threads),
           "--python-exit-code", "7", "--python", str(script), "--", str(spec)]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True)
    tail: list[str] = []

    def read() -> None:
        for line in p.stdout:
            line = line.rstrip()
            if line.startswith(MARK):
                try:
                    m = json.loads(line[len(MARK):])
                    progress(float(m.get("p", 0)), str(m.get("m", "")))
                except ValueError:
                    pass
                continue
            if line and not any(n in line for n in NOISE):
                log(line)
                tail.append(line)
                del tail[:-25]

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    end, why = time.monotonic() + timeout, None
    while p.poll() is None:
        why = Cancelled("cancelled") if cancelled.is_set() else ResourceError(
            f"stopped to protect the machine: {watch.abort}") if watch.abort else TimeoutError(
            f"Blender ran longer than {timeout:.0f} s") if time.monotonic() > end else None
        if why:
            stop(p)
            break
        time.sleep(0.5)
    reader.join(timeout=10)
    if why:
        raise why
    report = out / "report.json"
    if p.returncode != 0 or not report.exists():
        lines = [l for l in tail if "Error: " in l and "script failed" not in l] or tail
        raise BlenderError(f"Blender stopped with code {p.returncode}: " + " | ".join(lines[-4:]))
    spec.unlink(missing_ok=True)
    return json.loads(report.read_text())


def stop(p: subprocess.Popen) -> None:
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(p.pid, sig)
        except ProcessLookupError:
            return
        try:
            p.wait(8)
            return
        except subprocess.TimeoutExpired:
            continue
