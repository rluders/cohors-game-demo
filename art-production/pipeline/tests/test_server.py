import http.client
import json
import threading

import pytest
from conftest import ID, decide, drain, make

from factory.server import make_server


@pytest.fixture
def call(runner):
    runner.cfg.port = 0
    server = make_server(runner)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def go(method, path, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=10)
        raw = body if isinstance(body, str) else None if body is None else json.dumps(body)
        c.request(method, "/v1" + path, raw, {"Content-Type": "application/json", **{k.replace("_", "-"): v for k, v in headers.items()}})
        r = c.getresponse()
        return r.status, json.loads(r.read())
    yield go
    server.shutdown()
    server.server_close()


def test_routes(call, runner):
    assert call("GET", "/health")[1]["ok"]
    make(runner, "references")
    status, d = call("GET", f"/assets/{ID}")
    assert status == 200 and d["pending"] == [f"{ID}/references/v001"]
    status, d = call("POST", f"/assets/{ID}/jobs", {"stage": "generate", "variants": [{"seed": 1}, {"seed": 2}]})
    assert status == 200 and [j["params"]["seed"] for j in d["jobs"]] == [1, 2]
    assert call("POST", f"/jobs/{d['jobs'][0]['id']}/cancel", {})[1]["state"] == "cancelled"


@pytest.mark.parametrize("body", [
    {"stage": "nope"}, {}, {"stage": "generate", "params": {"seed": "1; rm"}}, {"stage": "generate", "params": {"faces": 10**9}},
    {"stage": "generate", "params": []}, {"stage": "generate", "variants": [{}] * 7}, "[1]", "{"])
def test_bad_requests(call, runner, body):
    make(runner, "references")
    status, d = call("POST", f"/assets/{ID}/jobs", body)
    assert status == 400 and d["error"]


def test_only_local_programs(call):
    assert call("GET", "/health", Host="evil.example")[0] == 403
    assert call("POST", "/verdicts", {"item": "x"}, Origin="https://evil.example")[0] == 403
    assert call("POST", "/verdicts", '{"item":"x"}', Content_Type="text/plain")[0] == 415
    assert call("GET", "/assets/..%2F..%2Fetc")[0] == 404


def test_the_service_cannot_be_told_a_verdict(call, runner):
    v = make(runner, "references")[0]
    assert call("POST", "/verdicts", {"item": v["item"], "status": "approved"})[0] == 200
    assert runner.store.version(v["id"])["status"] == "to_review"


def test_recipes(call, runner):
    refs, gen = make(runner, "references", "generate")
    assert gen["params"]["seed"] == 42  # the complete settings are stored with the version
    job = runner.submit(ID, "generate", params={"seed": 777, "remesh": "udf"})
    drain(runner)
    good = runner.store.version(runner.store.job(job["id"])["version"])
    decide(runner, good, "approved")  # what the owner approves is kept for this asset
    assert runner.submit(ID, "generate")["params"]["seed"] == 777
    assert call("POST", f"/assets/{ID}/recipe", {"version": gen["id"], "scope": "category"})[0] == 200
    assert runner.recipes.all()["characters"]["generate"]["seed"] == 42
    d = call("POST", f"/assets/{ID}/recipe", {"forget": "generate"})[1]
    assert d["recipes"]["generate"] == {"settings": {k: gen["params"][k] for k in d["recipes"]["generate"]["settings"]}, "from": "characters"}
    assert runner.submit(ID, "generate", params={"seed": 5})["params"]["seed"] == 5  # an explicit seed wins
    assert call("POST", f"/assets/{ID}/recipe", {"version": refs["id"]})[0] == 404


@pytest.mark.parametrize("category,id,stages", [("vehicles", "O-TST-UNIT-04", 7), ("buildings", "O-TST-BLD-01", 7)])
def test_solid_assets_skip_the_skeleton(call, runner, category, id, stages):
    (runner.cfg.repo / "art-production" / category / id.lower()).mkdir(parents=True)
    status, d = call("POST", "/assets", {"id": id, "category": category, "run_ahead": True})
    assert status == 200 and len(d["route"]) == stages
    assert call("POST", f"/assets/{id}/jobs", {"stage": "rig"})[0] == 400
    runner.submit(id, "references", until="export")
    drain(runner)
    lod = runner.store.versions(id, "lod")[0]
    assert set(lod["parents"]) == {"bake"} and runner.store.versions(id, "export")
    assert call("POST", "/assets/" + id, {"profile": {"lods": [1, 2]}})[0] == 400
