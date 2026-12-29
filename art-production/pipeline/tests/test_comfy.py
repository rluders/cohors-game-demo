"""The ComfyUI client against a small stand-in server. It knows no websocket, so polling is tested too."""
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from factory.comfy import Cancelled, Comfy, ComfyError, is_oom
from factory.config import REPO

INFO = {"Load": {"input": {"required": {"name": [["a.safetensors"], {}]}}, "output": ["MODEL"]},
        "Save": {"input": {"required": {"model": ["MODEL", {}]}}, "output": [], "output_node": True},
        "Cloud": {"input": {"required": {}}, "output": ["MODEL"], "api_node": True}}
GOOD = {"1": {"class_type": "Load", "inputs": {"name": "a.safetensors"}}, "2": {"class_type": "Save", "inputs": {"model": ["1", 0]}}}


@pytest.fixture
def fake(cfg):
    state = SimpleNamespace(history={}, submitted=[], cancelled=[], outcome="success")

    class H(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def _send(self, d, code=200):
            raw = json.dumps(d).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path.startswith("/history/"):
                pid = self.path.rsplit("/", 1)[1]
                return self._send({pid: state.history[pid]} if pid in state.history else {})
            if self.path == "/object_info":
                return self._send(INFO)
            if self.path == "/queue":
                waiting = [[0, p, {}, {}, []] for p in state.submitted if p not in state.history]
                return self._send({"queue_running": waiting, "queue_pending": []})
            return self._send({"system": {}, "devices": []}, 200 if "stats" in self.path else 404)

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if self.path == "/prompt":
                pid = f"p{len(state.submitted) + 1}"
                state.submitted.append(pid)
                if state.outcome == "success":
                    state.history[pid] = {"status": {"status_str": "success", "completed": True, "messages": []}, "outputs": {"2": {}}}
                elif state.outcome == "oom":
                    state.history[pid] = {"status": {"status_str": "error", "completed": False, "messages": [
                        ["execution_error", {"node_type": "KSampler", "exception_type": "torch.OutOfMemoryError",
                                             "exception_message": "HIP out of memory"}]]}, "outputs": {}}
                return self._send({"prompt_id": pid, "node_errors": {}})
            state.cancelled.append(self.path)
            return self._send({})

    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    cfg.comfy_url, cfg.comfy_autostart = f"http://127.0.0.1:{s.server_address[1]}", False
    state.comfy = Comfy(cfg)
    yield state
    s.shutdown()


def go(fake, cancelled=None, **k):
    return fake.comfy.run(GOOD, watch=SimpleNamespace(abort=None, peak={}), cancelled=cancelled or threading.Event(),
                          timeout=k.pop("timeout", 20), **k)


def test_validation(fake):
    v = fake.comfy.validate
    assert v(GOOD) == []
    assert v({"1": {"class_type": "Gone", "inputs": {}}})
    assert v({**GOOD, "1": {"class_type": "Load", "inputs": {"name": "missing.safetensors"}}})
    assert any("Cloud" in p for p in v({**GOOD, "1": {"class_type": "Cloud", "inputs": {}}}))
    assert v({**GOOD, "2": {"class_type": "Save", "inputs": {"model": ["9", 0]}}})


def test_run_and_reattach(fake):
    seen = []
    assert "2" in go(fake, on_submit=seen.append)["outputs"]
    go(fake, saved=seen[0])  # after a restart of the service: no second submission
    assert fake.submitted == ["p1"] == seen


def test_lost_prompt_is_submitted_again(fake):
    go(fake, saved="from-before-comfyui-restarted")
    assert fake.submitted == ["p1"]


def test_oom_is_recognised(fake):
    fake.outcome = "oom"
    with pytest.raises(ComfyError) as e:
        go(fake)
    assert is_oom(e.value)


def test_cancel_only_stops_our_prompt(fake):
    fake.outcome, stop = "never", threading.Event()
    threading.Timer(1, stop.set).start()
    with pytest.raises(Cancelled):
        go(fake, cancelled=stop)
    assert fake.cancelled and all("p1" in c for c in fake.cancelled)


def test_timeout(fake):
    fake.outcome = "never"
    with pytest.raises(Exception, match="no result after"):
        go(fake, timeout=1)


@pytest.mark.parametrize("method", ["pixal", "trellis", "multiview"])
def test_every_method_gives_a_complete_prompt(method, tmp_path, monkeypatch):
    art = REPO / "art-production"
    monkeypatch.syspath_prepend(str(art / "comfyui/scripts"))
    import image_to_3d as i3

    from PIL import Image
    monkeypatch.setattr(i3, "upload", lambda *a, **k: "x.png")
    for v in ("front", "left", "back", "right"):
        Image.new("RGB", (64, 64)).save(tmp_path / f"{v}.png")
    a = SimpleNamespace(server="", views=tmp_path if method == "multiview" else None, fov=20.0, pixal=method == "pixal", pixal_unet="p", mv_unet="m", seed=5,
                        part=None, tex=2048, upsample=1024, remesh="solid", remesh_res=512, decimate="midpoint", crease=35.0)
    prompt = i3.build_prompt(json.loads((art / "comfyui/workflows/WF-01-image-to-3d.json").read_text()), a, "X-1", 9000, "x.png")
    prompt = i3.ancestors(prompt, (i3.SAVE_GLB, i3.MESH_INFO, "9203"))
    missing = [(id, k) for id, n in prompt.items() for k, v in n["inputs"].items() if isinstance(v, list) and len(v) == 2 and str(v[0]) not in prompt]
    assert not missing


def test_workflow_files_match_the_script():
    """WF-01 is the same graph that image_to_3d.py runs, so both build the same prompt from it."""
    art = REPO / "art-production"
    sys.path.insert(0, str(art / "comfyui/scripts"))
    import image_to_3d as i3

    base = json.loads((art / "comfyui/workflows/trellis2-native.api.json").read_text())
    ours = json.loads((art / "comfyui/workflows/WF-01-image-to-3d.json").read_text())
    a = SimpleNamespace(server="", views=None, fov=20.0, pixal=True, pixal_unet="p.safetensors", mv_unet="", seed=5, part=None, tex=2048,
                        upsample=1024, remesh="solid", remesh_res=512, decimate="midpoint", crease=35.0)
    want, got = (i3.build_prompt(json.loads(json.dumps(g)), a, "X-1", 9000, "x.png") for g in (base, ours))
    for id, node in got.items():
        if id in want and id not in (i3.SAVE_GLB,):
            assert node == want[id], id
