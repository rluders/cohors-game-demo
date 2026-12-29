import dataclasses

import numpy as np
import pytest
from conftest import FREE
from PIL import Image

from factory.guards import Guard, ResourceError, Watch
from factory.stages import references as r
from factory.stages.generate import options


@pytest.mark.parametrize("change,word", [({"vram_free_gb": 5}, "VRAM"), ({"ram_free_gb": 13}, "RAM"), 
                                         ({"gpu_c": 90}, "GPU"), ({"cpu_c": 95}, "CPU")])
def test_guard_names_what_is_missing(cfg, change, word):
    assert not Guard(cfg, probe=lambda *_: dict(FREE)).problems(gpu=True, load=True)
    problems = Guard(cfg, probe=lambda *_: FREE | change).problems(gpu=True, load=True)
    assert len(problems) == 1 and word in problems[0]


def test_full_disk_stops_at_once(cfg):
    with pytest.raises(ResourceError, match="disk"):
        Guard(cfg, probe=lambda *_: FREE | {"disk_free_gb": 20}).check_disk()


def test_watch_aborts_when_memory_runs_out(cfg):
    import time
    with Watch(Guard(cfg, probe=lambda *_: FREE | {"ram_free_gb": 1}), interval=0.02, strikes=2) as w:
        time.sleep(0.4)
        assert w.abort


def test_generation_options():
    assert options({})["method"] == "multiview" and options({}, weapon=True)["method"] == "trellis"
    for bad in ({"method": "cloud"}, {"seed": -1}, {"seed": True}, {"faces": 1}, {"upsample": 1536}, {"remesh": "x"}):
        with pytest.raises(ValueError):
            options(bad)


def test_views_share_one_scale(cfg):
    im = Image.new("RGB", (600, 800), (200, 200, 200))
    im.paste((60, 90, 30), (200, 100, 400, 700))
    mask = r.key_mask(im)
    box = r.bounds(mask)
    assert np.allclose(box, (200, 100, 400, 700), atol=3)
    out, matte = r.frame(im, mask, r.SIZE / r.PAD / 600)
    assert out.size == (1024, 1024) and out.getpixel((2, 2)) == (0, 0, 0)
    got = r.bounds(matte)
    assert abs((got[3] - got[1]) - 1024 / 1.1) < 8


def test_broken_and_small_images(tmp_path):
    (tmp_path / "a.png").write_bytes(b"not a picture")
    Image.new("RGB", (64, 64)).save(tmp_path / "b.png")
    for n in "ab":
        with pytest.raises(ValueError):
            r.check(tmp_path / f"{n}.png")


def test_config_from_environment(monkeypatch):
    from factory.config import Config
    monkeypatch.setenv("COHORS_FACTORY_MIN_FREE_VRAM_GB", "9.5")
    monkeypatch.setenv("COHORS_FACTORY_COMFY_AUTOSTART", "0")
    c = Config.load()
    assert c.min_free_vram_gb == 9.5 and c.comfy_autostart is False
    assert dataclasses.is_dataclass(c)


def test_sheet_is_cut_into_views(tmp_path):
    from PIL import ImageDraw

    from factory.sheet import split
    im = Image.new("RGB", (1200, 800), (222, 221, 219))
    d = ImageDraw.Draw(im)
    for box in ((60, 100, 260, 300), (330, 150, 800, 300), (860, 100, 1060, 300)):  # front, side, back
        d.rectangle(box, fill=(90, 60, 40))
    d.rectangle((350, 180, 780, 280), fill=(222, 221, 219))  # a part in the colour of the paper is not a hole
    d.rectangle((800, 200, 840, 210), fill=(40, 40, 40))  # a barrel stays with its view
    d.line((20, 301, 1150, 301), fill=(30, 30, 30), width=2)  # the ground line does not join the views
    d.rectangle((400, 450, 800, 700), fill=(90, 60, 40))  # the top view below is left out
    (tmp_path / "refs").mkdir()
    im.save(tmp_path / "refs/ortho.png")
    views = split(tmp_path)
    assert views == [f"factory/panels/view-{n}.png" for n in (1, 2, 3)]
    side = r.bounds(r.key_mask(Image.open(tmp_path / views[1])))
    assert abs(side[2] - side[0] - 511) < 8
    assert (tmp_path / "factory/panels/view-2-mirrored.png").exists()
    chosen = r.suggest(tmp_path, "vehicle")
    assert chosen["left"].endswith("view-2-mirrored.png") and chosen["front"] == views[0]
