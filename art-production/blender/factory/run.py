"""Entry point of the asset factory inside Blender. Runs one stage and writes report.json.

    blender -b --factory-startup --python art-production/blender/factory/run.py -- <job.json>

The job file is written by pipeline/factory/blender.py: stage, out, inputs, profile, params.
"""
import importlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

import bpy  # noqa: E402

STAGES = {"inspect": "stage_inspect", "retopo": "stage_retopo", "bake": "stage_bake", "body": "stage_body", "rig": "stage_rig",
          "animate": "stage_animate", "lod": "stage_lod", "export": "stage_export"}


def main() -> None:
    job = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text())
    out = Path(job["out"])
    report = importlib.import_module(STAGES[job["stage"]]).run(job, out)
    report.setdefault("notes", [])
    report["blender"] = bpy.app.version_string
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")


main()
