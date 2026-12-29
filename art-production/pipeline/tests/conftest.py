import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factory.config import Config  # noqa: E402
from factory.guards import Guard  # noqa: E402
from factory.runner import Runner  # noqa: E402

ID = "O-TST-UNIT-01"
PROFILE = {"height": 2.0, "lods": [3000], "texture": 1024}
FREE = {"cpu_c": 40, "gpu_c": 40, "ram_free_gb": 50, "ram_total_gb": 64, "vram_free_gb": 23, "vram_total_gb": 24, "disk_free_gb": 200}


class FakeBoard:
    def __init__(self):
        self.items, self.up = {}, True

    def submit(self, item):
        from factory.board import BoardError
        if not self.up:
            raise BoardError("down")
        id = f"{item['asset_id']}|{item['slot']}|{item['path']}"
        self.items[id] = ["to_review", ""]
        return id

    def verdict(self, item):
        return tuple(self.items[item])


class FakeComfy:
    url = "http://none"

    def __getattr__(self, name):
        return lambda *a, **k: {} if name == "describe" else None


@pytest.fixture
def cfg(tmp_path):
    (tmp_path / "art-production/characters" / ID.lower() / "refs").mkdir(parents=True)
    return Config.load(repo=tmp_path, data=tmp_path / "data", recipes=tmp_path / "recipes.json", guard_wait=0)


@pytest.fixture
def runner(cfg, monkeypatch):
    """A runner whose stages only write a small file."""
    import dataclasses

    from factory import runner as r

    def stage(ctx):
        if ctx.params.get("fail"):
            raise RuntimeError("it broke")
        (ctx.out / "m.glb").write_bytes(b"glb" + str(ctx.job["id"]).encode())
        return {"files": {"main": "m.glb", "model": "m.glb", "blend": "m.glb"}, "stats": {}, "notes": [],
                "checks": [{"name": "size", "ok": not ctx.params.get("bad"), "value": "x", "level": "error"}]}

    for k, s in list(r.STAGES.items()):
        monkeypatch.setitem(r.STAGES, k, dataclasses.replace(s, run=stage))
    run = Runner(cfg, comfy=FakeComfy(), board=FakeBoard(), guard=Guard(cfg, probe=lambda *_: dict(FREE)))
    run.store.add_asset(ID, "characters", "Test", PROFILE, run_ahead=True)
    return run


def drain(run):
    while job := run.store.next_queued():
        run.execute(job)


def make(run, *stages):
    out = []
    for s in stages:
        job = run.submit(ID, s)
        drain(run)
        out.append(run.store.version(run.store.job(job["id"])["version"]))
    return out


def decide(run, version, status, comment=""):
    item = run.store.version(version["id"])["item"]
    run.board.items[item] = [status, comment]
    return run.reconcile(item)
