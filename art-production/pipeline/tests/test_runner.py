import json
import stat

import pytest
from conftest import FREE, ID, decide, drain, make

from factory.runner import GateError, lifecycle, sha256
from factory.stages import ORDER, STAGES

MAIN = [s for s in ORDER if s not in ("weapon", "body")]


def test_version_is_immutable_and_traceable(runner):
    refs, gen = make(runner, "references", "generate")
    d = runner.cfg.repo / gen["dir"]
    assert not (d / "m.glb").stat().st_mode & stat.S_IWUSR
    m = json.loads((d / "manifest.json").read_text())
    assert m["parents"]["references"]["version"] == refs["id"]
    assert m["parents"]["references"]["sha256"]["main"] == sha256(runner.cfg.repo / refs["dir"] / "m.glb")
    assert m["files"]["main"]["sha256"] == sha256(d / "m.glb")
    again = make(runner, "generate")[0]
    assert (gen["n"], again["n"]) == (1, 2) and d.exists()


def test_gate_waits_for_approval_without_run_ahead(runner):
    refs = make(runner, "references")[0]
    runner.store.update_asset(ID, run_ahead=0)
    with pytest.raises(GateError, match="waiting for approval"):
        runner.submit(ID, "generate")
    decide(runner, refs, "approved")
    assert runner.submit(ID, "generate")["parents"] == {"references": refs["id"]}


@pytest.mark.parametrize("verdict", ["rejected", "changes_requested"])
def test_refused_versions_stop_the_chain_and_mark_it_stale(runner, verdict):
    refs, gen, geo = make(runner, "references", "generate", "inspect")
    assert runner.store.standing(geo)["provisional"]
    decide(runner, refs, verdict, "wrong pose")
    s = runner.store.standing(runner.store.version(geo["id"]))
    assert s["stale"] and s["stale_because"] == [refs["id"]]
    with pytest.raises(GateError):
        runner.submit(ID, "retopo", {"inspect": geo["id"]})
    decide(runner, refs, "to_review")  # the owner changed their mind
    assert not runner.store.standing(runner.store.version(geo["id"]))["stale"]


def test_choosing_another_candidate_leaves_the_first_chain_behind(runner):
    refs, first, geo = make(runner, "references", "generate", "inspect")
    second = make(runner, "generate")[0]
    decide(runner, second, "approved")
    assert runner.store.standing(runner.store.version(geo["id"]))["stale_because"] == [first["id"]]
    decide(runner, geo, "approved")  # the old inspection stays out of date and does not outrank a new one
    fresh = make(runner, "inspect")[0]
    assert fresh["parents"] == {"generate": second["id"]}
    low = make(runner, "retopo")[0]
    assert low["parents"] == {"inspect": fresh["id"]} and not runner.store.standing(runner.store.version(low["id"]))["stale"]
    decide(runner, first, "approved")  # both are good: nothing is out of date
    assert not runner.store.standing(runner.store.version(geo["id"]))["stale"]


def test_a_verdict_while_queued_stops_the_job(runner):
    refs = make(runner, "references")[0]
    job = runner.submit(ID, "generate")
    decide(runner, refs, "rejected", "no")
    drain(runner)
    assert runner.store.job(job["id"])["state"] == "failed"
    assert not runner.store.versions(ID, "generate")


def test_run_ahead_until_and_auto_advance(runner):
    runner.submit(ID, "references", until="rig")
    drain(runner)
    assert [bool(runner.store.versions(ID, s)) for s in MAIN] == [True] * 6 + [False] * 3
    runner.store.update_asset(ID, auto_advance=1)
    decide(runner, runner.store.versions(ID, "rig")[0], "approved")
    drain(runner)
    assert runner.store.versions(ID, "animate")
    n = len(runner.store.jobs(ID))
    runner.reconcile()
    assert len(runner.store.jobs(ID)) == n  # an approval advances once


def test_failure_retry_cancel(runner):
    job = runner.submit(ID, "references", params={"fail": True})
    drain(runner)
    job = runner.store.job(job["id"])
    assert job["state"] == "failed" and "it broke" in job["error"]
    assert not list(runner.home(runner.store.asset(ID)).glob(".job-*"))
    new = runner.retry(job["id"])
    assert new["attempt"] == 2 and new["retry_of"] == job["id"]
    assert runner.cancel(new["id"])["state"] == "cancelled"
    drain(runner)
    assert not runner.store.versions(ID)
    with pytest.raises(GateError):
        runner.cancel(new["id"])


def test_interrupted_job_resumes(runner):
    job = runner.submit(ID, "references")
    runner.store.update_job(job["id"], state="running", prompts={"main": "p1"})
    assert runner.store.requeue_interrupted() == [job["id"]]
    assert runner.store.job(job["id"])["prompts"] == {"main": "p1"}
    drain(runner)
    assert runner.store.job(job["id"])["state"] == "done"


def test_a_resumed_job_does_not_wait_for_its_own_memory(runner):
    runner.guard.probe = lambda *_: dict(FREE, vram_free_gb=1.0)
    job = runner.submit(ID, "references")
    runner.store.update_job(job["id"], prompts={"main": "p1"})
    runner.comfy.is_running = lambda prompt: prompt == "p1"
    drain(runner)
    assert runner.store.job(job["id"])["state"] == "done"


def test_board_down_is_caught_up(runner):
    runner.board.up = False
    refs = make(runner, "references")[0]
    assert refs["item"] is None
    runner.board.up = True
    runner.reconcile()
    assert runner.store.version(refs["id"])["item"] in runner.board.items


def test_publish_needs_every_gate_and_check(runner):
    versions = make(runner, *MAIN)
    decide(runner, versions[-1], "approved")
    with pytest.raises(GateError, match="not approved yet"):
        runner.publish(ID)
    for v in versions[:-1]:
        decide(runner, v, "approved")
    assert runner.describe(ID)["state"] == "COMPLETED"
    target = runner.cfg.repo / "godot/assets/models" / ID.lower() / f"{ID.lower()}.glb"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"older model")
    with pytest.raises(GateError, match="replacement"):
        runner.publish(ID)
    assert target.read_bytes() == b"older model"
    record = json.loads((runner.cfg.repo / runner.publish(ID, replace=True)["manifest"]).read_text())
    assert record["sha256"] == sha256(target) and set(record["source"]) == set(MAIN)


def test_publish_refuses_failed_checks(runner):
    versions = make(runner, *MAIN[:-1])
    job = runner.submit(ID, "export", params={"bad": True})
    drain(runner)
    for v in (*versions, runner.store.version(runner.store.job(job["id"])["version"])):
        decide(runner, v, "approved")
    with pytest.raises(GateError, match="mandatory checks failed"):
        runner.publish(ID)


def test_cleanup_only_takes_refused_versions(runner):
    refs, gen = make(runner, "references", "generate")
    other = make(runner, "generate")[0]
    decide(runner, gen, "rejected", "bad")
    decide(runner, other, "approved")
    assert [r["id"] for r in runner.removable(ID)] == [gen["id"]]
    for keep in (refs, other):
        with pytest.raises(GateError):
            runner.clean(ID, [keep["id"]])
    runner.clean(ID, [gen["id"]])
    assert not (runner.cfg.repo / gen["dir"]).exists() and (runner.cfg.repo / other["dir"]).exists()


def test_quota_and_disk_stop_a_job(runner):
    make(runner, "references")
    runner.cfg.asset_quota_gb = 0
    job = runner.submit(ID, "generate")
    drain(runner)
    assert "clean up" in runner.store.job(job["id"])["error"]
    runner.cfg.asset_quota_gb, runner.cfg.min_free_disk_gb = 5, 1000
    job = runner.submit(ID, "generate")
    drain(runner)
    assert runner.store.job(job["id"])["state"] == "failed"


def test_paths_stay_in_the_asset_folder(runner, tmp_path):
    a = runner.store.asset(ID)
    (tmp_path / "secret.blend").write_text("x")
    (runner.folder(a) / "link.blend").symlink_to(tmp_path / "secret.blend")
    for bad in ("../../../secret.blend", str(tmp_path / "secret.blend"), "link.blend", "missing.blend"):
        with pytest.raises(ValueError):
            runner.submit(ID, "retopo", params={"corrected": bad})


def test_lifecycle_words(runner):
    assert lifecycle([], []) == "CREATED"
    make(runner, "references", "generate")
    assert runner.describe(ID)["state"] == STAGES["references"].review
    decide(runner, runner.store.versions(ID, "references")[0], "approved")
    assert runner.describe(ID)["state"] == "GENERATION_REVIEW"
