"""Resource guards. Heavy work starts only when the machine has room, and stops before it hurts it.

The machine is shared: the guards wait or stop the factory's own job and never touch other processes.
"""
from __future__ import annotations

import shutil
import threading
import time
from pathlib import Path

from .config import Config


class ResourceError(RuntimeError):
    """Not enough VRAM, RAM or disk, or too hot. The job may be retried later."""


def _read(p: Path) -> str:
    try:
        return p.read_text().strip()
    except OSError:
        return ""


def vram() -> tuple[float, float]:
    """Used and total VRAM in GB of the largest AMD GPU (sysfs; 0, 0 when there is none)."""
    best = (0.0, 0.0)
    for total in Path("/sys/class/drm").glob("card*/device/mem_info_vram_total"):
        t = int(_read(total) or 0) / 1e9
        if t > best[1]:
            best = (int(_read(total.with_name("mem_info_vram_used")) or 0) / 1e9, t)
    return best


def snapshot(path: Path) -> dict[str, float]:
    s = {"cpu_c": 0.0, "gpu_c": 0.0}
    for h in Path("/sys/class/hwmon").glob("hwmon*"):
        name = _read(h / "name")
        key = "cpu_c" if name in ("k10temp", "coretemp", "zenpower") else "gpu_c" if name == "amdgpu" else None
        for t in h.glob("temp*_input") if key else ():
            value = _read(t)
            if value.lstrip("-").isdigit():
                s[key] = max(s[key], int(value) / 1000)
    mem = {}
    for line in _read(Path("/proc/meminfo")).splitlines():
        k, _, v = line.partition(":")
        mem[k] = int(v.split()[0]) / 1e6
    used, total = vram()
    disk = shutil.disk_usage(path)
    s.update(ram_free_gb=mem.get("MemAvailable", 0.0), ram_total_gb=mem.get("MemTotal", 0.0),
             vram_free_gb=total - used, vram_total_gb=total, disk_free_gb=disk.free / 1e9)
    return {k: round(v, 1) for k, v in s.items()}


class Guard:
    def __init__(self, cfg: Config, probe=None):
        self.cfg = cfg
        self.probe = probe or (lambda: snapshot(cfg.repo))

    def problems(self, gpu: bool, load: bool = False, vram: float | None = None) -> list[str]:
        c, s, out = self.cfg, self.probe(), []
        need = c.min_free_ram_load_gb if load else c.min_free_ram_gb
        vram = vram or c.min_free_vram_gb
        if s["ram_free_gb"] < need:
            out.append(f"free RAM {s['ram_free_gb']:.1f} GB, needs {need:.0f}")
        if s["cpu_c"] >= c.max_cpu_temp:
            out.append(f"CPU {s['cpu_c']:.0f} C, limit {c.max_cpu_temp:.0f}")
        if gpu and s["vram_total_gb"] and s["vram_free_gb"] < vram:
            out.append(f"free VRAM {s['vram_free_gb']:.1f} GB, needs {vram:.0f}")
        if gpu and s["gpu_c"] >= c.max_gpu_temp:
            out.append(f"GPU {s['gpu_c']:.0f} C, limit {c.max_gpu_temp:.0f}")
        return out

    def check_disk(self) -> None:
        free = self.probe()["disk_free_gb"]
        if free < self.cfg.min_free_disk_gb:
            raise ResourceError(f"only {free:.0f} GB free on disk, needs {self.cfg.min_free_disk_gb:.0f} GB")

    def wait(self, *, gpu: bool, load: bool = False, vram: float | None = None, notify=lambda msg: None, cancelled: threading.Event | None = None,
             poll: float = 10.0, on_blocked=None) -> None:
        """Block until there is room. `on_blocked` (for example: unload our own models) runs at once and then
        every 30 seconds, because it may be impossible at first."""
        self.check_disk()
        deadline = time.monotonic() + self.cfg.guard_wait
        ask = -1e9
        while True:
            why = self.problems(gpu, load, vram)
            if not why:
                return
            if on_blocked and time.monotonic() - ask > 30:
                on_blocked()
                ask = time.monotonic()
                continue
            if time.monotonic() > deadline:
                raise ResourceError("gave up waiting: " + "; ".join(why))
            notify("waiting for resources: " + "; ".join(why))
            if cancelled is not None:
                if cancelled.wait(poll):
                    return
            else:
                time.sleep(poll)


class Watch:
    """Samples the machine while a job runs, keeps the peaks and reports when a limit is passed."""

    def __init__(self, guard: Guard, interval: float = 2.0, strikes: int = 4):
        self.guard, self.interval, self.strikes = guard, interval, strikes
        self.start = guard.probe()
        self.peak = {"vram_used_gb": 0.0, "ram_used_gb": 0.0, "gpu_c": 0.0, "cpu_c": 0.0}
        self.abort: str | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def __enter__(self) -> "Watch":
        self._thread.start()
        return self

    def __exit__(self, *_exc) -> None:
        self._stop.set()
        self._thread.join(timeout=5)

    def _loop(self) -> None:
        c, hot = self.guard.cfg, 0
        while not self._stop.is_set():
            s, p = self.guard.probe(), self.peak
            p["vram_used_gb"] = max(p["vram_used_gb"], round(s["vram_total_gb"] - s["vram_free_gb"], 1))
            p["ram_used_gb"] = max(p["ram_used_gb"], round(s["ram_total_gb"] - s["ram_free_gb"], 1))
            p["gpu_c"], p["cpu_c"] = max(p["gpu_c"], s["gpu_c"]), max(p["cpu_c"], s["cpu_c"])
            if s["ram_free_gb"] < c.abort_free_ram_gb:  # act at once: the kernel would kill something else
                self.abort = f"free RAM fell to {s['ram_free_gb']:.1f} GB"
            too_hot = s["gpu_c"] >= c.abort_gpu_temp or s["cpu_c"] >= c.abort_cpu_temp
            hot = hot + 1 if too_hot else 0
            if hot >= self.strikes:
                self.abort = f"too hot: GPU {s['gpu_c']:.0f} C, CPU {s['cpu_c']:.0f} C"
            self._stop.wait(self.interval)
