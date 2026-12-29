import sys
import threading
import time
from pathlib import Path

import pytest

from conftest import ID
from factory.animations import FBX, Library, Mixamo, ProviderError
from factory.runner import GateError

FAKE = Path(__file__).with_name("fake_mixamo.py")


@pytest.fixture
def clip(tmp_path):
    p = tmp_path / "walk.fbx"
    p.write_bytes(FBX + b"\0" * 2000 + b"mixamorig:Hips")
    return p


@pytest.fixture
def mixamo(cfg, clip):
    cfg.mixamo, cfg.mixamo_timeout = True, 2
    return lambda mode="fine": Mixamo(cfg, [sys.executable, str(FAKE), mode, str(clip)], pause=0.01)


def put(cfg, clip, name="walk.fbx"):
    inbox = cfg.animations / "incoming"
    inbox.mkdir(parents=True, exist_ok=True)
    (inbox / name).write_bytes(clip.read_bytes())


def test_it_is_off_until_the_owner_turns_it_on(cfg):
    library = Library(cfg)
    with pytest.raises(ProviderError, match="Adobe does not allow"):
        library.online("mixamo")
    assert [p["ready"] for p in library.describe()["providers"]] == [True, True, False]
    cfg.mixamo, cfg.mixamo_dir = True, cfg.repo / "nowhere"
    assert "setup" in library.mixamo.unavailable()


def test_search_and_fetch(cfg, mixamo):
    library, m = Library(cfg), mixamo("slow-cards")
    assert m.search("orc") == [{"id": "101", "title": "Orc Walk"}, {"id": "102", "title": "Orc Idle"}]
    c = library.fetch(m, "101", "Orc Walk", "orc", {"overdrive": 70})
    assert c["id"] == "orc-walk" and c["source"]["id"] == "101" and "'overdrive': 70" in c["source"]["params"] and c["licence"]
    assert library.fetch(m, "101", "Again", "orc", {})["id"] == "orc-walk", "the same file is not stored twice"
    assert not list(cfg.animations.glob(".*")), "work folders are removed"


@pytest.mark.parametrize("mode, why", [("signed-out", "not signed in"), ("hang", "within 2 s"), ("crash", "browser is gone"), ("dead-slider", "overdrive is 70"),
                                       ("bad-file", "no complete FBX"), ("old", "has no close_upload_modal")])
def test_failures_are_named_and_leave_nothing(cfg, mixamo, mode, why):
    cfg.mixamo_timeout = 2 if mode == "hang" else 1
    library = Library(cfg)
    if mode == "dead-slider":  # the confirmation of a slider waits longer than the test should
        m = mixamo(mode)
        until = m._until
        m._until = lambda c, good, what, seconds=None, cancelled=None: until(c, good, what, 0.2, cancelled)
    else:
        m = mixamo(mode)
    with pytest.raises(ProviderError, match=why):
        library.fetch(m, "101", "Orc Walk", "orc", {"overdrive": 70})
    assert library.clips() == [] and not list(cfg.animations.glob("*"))


def test_auto_rigging(tmp_path, mixamo, clip):
    target = tmp_path / "rigged.fbx"
    mixamo().rig(clip, target)
    assert target.read_bytes() == clip.read_bytes()
    with pytest.raises(ProviderError, match="markers placed by hand"):
        mixamo("markers").rig(clip, tmp_path / "no.fbx")
    assert not (tmp_path / "no.fbx").exists()


def test_only_one_browser_and_it_is_closed(mixamo):
    m = mixamo("hang")
    t = threading.Thread(target=lambda: pytest.raises(ProviderError, m.search, "orc"))
    t.start()
    time.sleep(0.4)
    assert m._one.locked()
    t.join()
    assert not m._one.locked()


def test_the_library_takes_files_and_guards_them(cfg, clip):
    library = Library(cfg)
    put(cfg, clip)
    assert library.describe()["incoming"] == ["walk.fbx"]
    c = library.take("walk.fbx", "My Walk")
    assert c["id"] == "my-walk" and c["provider"] == "mixamo"
    for bad in ("../../secret.fbx", "none.fbx", "/etc/passwd"):
        with pytest.raises(ValueError):
            library.take(bad)
    (cfg.animations / "incoming/fake.fbx").write_bytes(b"no" * 900)
    with pytest.raises(ValueError, match="complete FBX"):
        library.take("fake.fbx")
    full = library.check({"move": {"clip": "my-walk", "mirror": True}, "attack": {"clip": "my-walk", "trim": [10, 60]}})
    assert full["move"] == {"clip": "my-walk", "in_place": True, "mirror": True, "trim": [0, 100], "speed": 1} and not full["attack"]["in_place"]
    for bad in ({"fly": {"clip": "my-walk"}}, {"move": {"clip": "../my-walk"}}, {"move": {"clip": "my-walk", "trim": [60, 10]}}, {"move": {"clip": "my-walk", "speed": 9}},
                {"move": {"clip": "my-walk", "path": "/x"}}, {"move": {"clip": "my-walk", "mirror": "yes"}}, []):
        with pytest.raises(ValueError):
            library.check(bad)
    p = cfg.animations / "my-walk/clip.fbx"
    p.chmod(0o644)
    p.write_bytes(p.read_bytes() + b"x")
    with pytest.raises(ValueError, match="was changed"):
        library.resolve(full)


def test_jobs_check_their_clips_and_rigs(runner, cfg, clip):
    from test_runner import drain
    runner.store.update_asset(ID, run_ahead=1)
    runner.submit(ID, "references", until="animate")
    drain(runner)
    assert not runner.store.versions(ID, "body"), "the rigging body is never made by itself"
    with pytest.raises(ValueError, match="no clip"):
        runner.submit(ID, "animate", params={"clips": {"move": {"clip": "nothing"}}})
    put(cfg, clip)
    runner.library.take("walk.fbx")
    runner.submit(ID, "animate", params={"clips": {"move": {"clip": "walk"}}})
    drain(runner)
    assert runner.submit(ID, "animate")["params"]["clips"]["move"]["clip"] == "walk", "a new rig keeps the chosen clips"
    assert runner.submit(ID, "animate", params={"clips": {}})["params"]["clips"] == {}
    with pytest.raises(GateError, match="plain body"):
        runner.submit(ID, "rig", params={"provider": "mixamo"})
    runner.submit(ID, "body")
    drain(runner)
    with pytest.raises(ProviderError, match="Off"):
        runner.submit(ID, "rig", params={"provider": "mixamo"})
    with pytest.raises(ValueError, match="not a file"):
        runner.submit(ID, "rig", params={"provider": "mixamo", "rigged": "../../x.fbx"})
    runner.submit(ID, "rig")  # the local way stays open
