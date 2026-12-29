"""Settings. Every value can be set with an environment variable COHORS_FACTORY_<NAME>."""
from __future__ import annotations

import json
import os
import shlex
import shutil
from dataclasses import dataclass, field, fields
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIPELINE = HERE.parent
REPO = PIPELINE.parents[1]


@dataclass
class Config:
    host: str = "127.0.0.1"
    port: int = 3031
    repo: Path = REPO
    data: Path = PIPELINE / "data"
    recipes: Path = PIPELINE / "recipes.json"  # settings to use again; tracked by Git
    board_url: str = "http://127.0.0.1:3030"
    comfy_url: str = "http://127.0.0.1:8188"
    comfy_dir: Path | None = None  # found through ComfyUI Desktop when unset
    comfy_autostart: bool = True
    comfy_idle_stop: int = 600  # seconds; only for a ComfyUI that the factory started
    blender: str = ""  # command line; found when unset
    godot: str = "godot"
    # Mixamo (animations.py). Off: Adobe forbids automated access without its permission, so the owner decides.
    mixamo: bool = False
    mixamo_dir: Path | None = None  # checkout of the MCP server; scripts/mixamo.py puts it into the user's data folder
    mixamo_timeout: int = 90  # seconds for one step in the browser
    threads: int = 8
    # guards: a job waits below/above these before it starts
    min_free_vram_gb: float = 16.0
    min_free_ram_gb: float = 12.0
    min_free_ram_load_gb: float = 16.0
    min_free_disk_gb: float = 40.0
    max_gpu_temp: float = 85.0
    max_cpu_temp: float = 90.0
    # guards: a running job is stopped beyond these
    abort_gpu_temp: float = 102.0
    abort_cpu_temp: float = 95.0
    abort_free_ram_gb: float = 4.0
    guard_wait: int = 1800  # give up waiting for free resources after this many seconds
    asset_quota_gb: float = 5.0
    job_timeout: int = 3600

    @property
    def art(self) -> Path:
        return self.repo / "art-production"

    @classmethod
    def load(cls, **override) -> "Config":
        values = {}
        for f in fields(cls):
            raw = os.environ.get(f"COHORS_FACTORY_{f.name.upper()}")
            if raw is None:
                continue
            kind = str(f.type)
            if "Path" in kind:
                values[f.name] = Path(raw).expanduser().resolve()
            elif kind == "bool":
                values[f.name] = raw.lower() in ("1", "true", "yes", "on")
            elif kind in ("int", "float"):
                values[f.name] = float(raw) if kind == "float" else int(raw)
            else:
                values[f.name] = raw
        return cls(**{**values, **override})

    @property
    def animations(self) -> Path:
        return self.art / "animations"

    def mixamo_home(self) -> Path:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
        return self.mixamo_dir or base / "cohors-asset-factory/mixamo-mcp"

    def blender_command(self) -> list[str]:
        if self.blender:
            return shlex.split(self.blender)
        if shutil.which("blender"):
            return ["blender"]
        # --die-with-parent: stopping the flatpak process also stops Blender inside the sandbox
        return ["flatpak", "run", "--die-with-parent", f"--filesystem={self.repo}", "org.blender.Blender"]

    def comfy_install(self) -> dict | None:
        """The installed ComfyUI: explicit setting first, then what ComfyUI Desktop records."""
        if self.comfy_dir:
            return {"dir": self.comfy_dir, "models": None, "shared": None}
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
        for app in sorted(base.glob("comfyui-desktop*")):
            try:
                installs = json.loads((app / "installations.json").read_text())
            except (OSError, ValueError):
                continue
            for i in installs if isinstance(installs, list) else []:
                code = Path(i.get("installPath", "")) / "ComfyUI"
                if not (code / "main.py").exists():
                    continue
                yaml = app / "instance-model-paths" / f"{i.get('id', '')}.yaml"
                yaml = yaml if yaml.exists() else next(iter((app / "instance-model-paths").glob("*.yaml")), None)
                shared = None
                if yaml:
                    for line in yaml.read_text().splitlines():
                        if "base_path:" in line:
                            shared = Path(line.split(":", 1)[1].strip().strip("'\"")).parent
                            break
                return {"dir": code, "models": yaml, "shared": shared}
        return None
