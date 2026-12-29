"""Settings that gave a good result, kept to be used again. The file is tracked by Git: recipes.json beside this package.

    {"O-CLN-UNIT-02": {"generate": {"method": "multiview", "seed": 7, ...}}, "characters": {...}}

An asset uses its own recipe, else the one of its category, else the defaults. The same seed with the same references,
settings and models gives the same or nearly the same mesh; for another asset it is only a good starting point.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

KEEP = ("method", "seed", "faces", "tex", "remesh", "remesh_res", "upsample")


class Recipes:
    def __init__(self, path: Path):
        self.path, self._lock = path, threading.Lock()

    def all(self) -> dict:
        try:
            return json.loads(self.path.read_text())
        except FileNotFoundError:
            return {}

    def find(self, asset: dict, stage: str) -> tuple[dict, str | None]:
        """The settings and where they come from: the asset ID, the category, or None."""
        every = self.all()
        for key in (asset["id"], asset["category"]):
            if found := every.get(key, {}).get(stage):
                return {k: v for k, v in found.items() if k in KEEP}, key
        return {}, None

    def keep(self, key: str, stage: str, settings: dict, source: str) -> None:
        self._change(key, stage, {**{k: settings[k] for k in KEEP if k in settings}, "from": source})

    def forget(self, key: str, stage: str) -> None:
        self._change(key, stage, None)

    def _change(self, key: str, stage: str, value: dict | None) -> None:
        with self._lock:
            every = self.all()
            entry = every.setdefault(key, {})
            entry.pop(stage, None)
            if value:
                entry[stage] = value
            if not entry:
                del every[key]
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(every, indent=2, sort_keys=True) + "\n")
            tmp.replace(self.path)
