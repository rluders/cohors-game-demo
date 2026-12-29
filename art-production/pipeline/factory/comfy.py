"""Client for the local ComfyUI: validation, execution with progress, cancelling, and (only when nothing runs
on the configured address) a headless instance that the factory starts and stops itself."""
from __future__ import annotations

import hashlib
import json
import logging
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import websocket

from .config import Config
from .guards import ResourceError, Watch

log = logging.getLogger("factory.comfy")
OOM = ("out of memory", "ALLOC_FAILED", "OutOfMemory")
MODEL_SUFFIXES = (".safetensors", ".pth", ".ckpt", ".gguf", ".pt")


class ComfyError(RuntimeError):
    pass


class ComfyDown(ComfyError):
    """ComfyUI does not answer."""


class PromptLost(ComfyError):
    """ComfyUI restarted and no longer knows the prompt."""


class Cancelled(RuntimeError):
    pass


def is_oom(e: BaseException) -> bool:
    return any(s.lower() in str(e).lower() for s in OOM)


class Comfy:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.url = cfg.comfy_url.rstrip("/")
        self.own: subprocess.Popen | None = None
        self.last_used = time.monotonic()
        self._info: dict | None = None
        self._lock = threading.Lock()

    # --- plain HTTP
    def http(self, path: str, body=None, timeout: float = 30, headers: dict | None = None) -> bytes:
        data = body if body is None or isinstance(body, bytes) else json.dumps(body).encode()
        head = headers or ({"Content-Type": "application/json"} if data is not None else {})
        try:
            with urllib.request.urlopen(urllib.request.Request(self.url + path, data=data, headers=head), timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            raise ComfyError(f"ComfyUI answered {e.code} for {path.split('?')[0]}: {e.read()[:1500].decode(errors='replace')}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            raise ComfyDown(f"no answer from ComfyUI at {self.url}: {e}") from None

    def get(self, path: str, timeout: float = 30) -> dict:
        return json.loads(self.http(path, timeout=timeout) or b"{}")

    def alive(self) -> bool:
        try:
            self.http("/system_stats", timeout=5)
            return True
        except ComfyError:
            return False

    def object_info(self, refresh: bool = False) -> dict:
        if self._info is None or refresh:
            self._info = self.get("/object_info", timeout=120)
        return self._info

    def describe(self) -> dict:
        """What is installed, for diagnostics and manifests."""
        s = self.get("/system_stats", timeout=5)
        sys_, dev = s.get("system", {}), (s.get("devices") or [{}])[0]
        return {"comfyui": sys_.get("comfyui_version"), "pytorch": sys_.get("pytorch_version"),
                "python": str(sys_.get("python_version", "")).split(" ")[0], "device": dev.get("name"),
                "started_by_factory": self.own is not None}

    # --- lifecycle of our own instance
    def ensure(self, notify=lambda m: None) -> None:
        """Make sure a ComfyUI answers. A running one (the owner's) is used as it is."""
        with self._lock:
            self.last_used = time.monotonic()
            if self.alive():
                return
            install = self.cfg.comfy_install() if self.cfg.comfy_autostart else None
            if not install:
                raise ComfyDown(f"no ComfyUI at {self.url} and no installation to start; start it or set COHORS_FACTORY_COMFY_DIR")
            at = urlsplit(self.url)
            if at.hostname not in ("127.0.0.1", "localhost"):
                raise ComfyDown(f"no ComfyUI at {self.url}; only a local one can be started")
            code = Path(install["dir"])
            python = next((p for p in (code / ".venv/bin/python3", code / "venv/bin/python3") if p.exists()), None)
            if not python:
                raise ComfyDown(f"{code} has no virtual environment")
            cmd = [str(python), "main.py", "--listen", "127.0.0.1", "--port", str(at.port or 8188), "--disable-auto-launch"]
            if install["models"]:
                cmd += ["--extra-model-paths-config", str(install["models"])]
            if install["shared"]:
                cmd += ["--input-directory", str(install["shared"] / "input"), "--output-directory", str(install["shared"] / "output")]
            notify("starting ComfyUI")
            self.cfg.data.mkdir(parents=True, exist_ok=True)
            with open(self.cfg.data / "comfyui.log", "ab") as out:
                self.own = subprocess.Popen(cmd, cwd=code, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
            for _ in range(180):
                if self.own.poll() is not None:
                    self.own = None
                    raise ComfyDown("ComfyUI stopped while starting; see data/comfyui.log")
                if self.alive():
                    self._info = None
                    return
                time.sleep(1)
            self.stop_own()
            raise ComfyDown("ComfyUI did not answer within 3 minutes; see data/comfyui.log")

    def stop_own(self) -> None:
        """Stop the instance that ensure() started. Never anyone else's."""
        if self.own and self.own.poll() is None:
            self.own.terminate()
            try:
                self.own.wait(20)
            except subprocess.TimeoutExpired:
                self.own.kill()
        self.own = None

    def stop_if_idle(self) -> None:
        if self.own and time.monotonic() - self.last_used > self.cfg.comfy_idle_stop:
            log.info("stopping our idle ComfyUI")
            self.stop_own()

    def busy_with_others(self) -> bool:
        q = self.get("/queue", timeout=10)
        return bool(q.get("queue_running") or q.get("queue_pending"))

    def is_running(self, prompt_id: str) -> bool:
        q = self.get("/queue", timeout=10)
        return any(entry[1] == prompt_id for entry in q.get("queue_running", []) + q.get("queue_pending", []))

    def unload(self, results: bool = False) -> None:
        """Give VRAM back, and with `results` also the RAM that holds finished node results. Skipped while someone's
        prompt is running."""
        if not self.busy_with_others():
            self.http("/free", {"unload_models": True, "free_memory": results})
            time.sleep(8)

    # --- validation
    def validate(self, prompt: dict) -> list[str]:
        """Problems of an API prompt against the installed nodes and models. Cloud nodes are refused."""
        info, out = self.object_info(), []
        for id, node in prompt.items():
            cls = node.get("class_type")
            spec = info.get(cls)
            if spec is None:
                out.append(f"node {id}: {cls} is not installed")
                continue
            if spec.get("api_node"):
                out.append(f"node {id}: {cls} calls a paid cloud service")
            required = spec.get("input", {}).get("required", {})
            for name, kind in required.items():
                if name not in node["inputs"]:
                    optional_ok = len(kind) > 1 and isinstance(kind[1], dict) and "default" in kind[1]
                    if not optional_ok:
                        out.append(f"node {id}: {cls} needs the input {name}")
            for name, value in node["inputs"].items():
                if isinstance(value, list) and len(value) == 2 and isinstance(value[0], str):
                    if value[0] not in prompt:
                        out.append(f"node {id}: {name} comes from the missing node {value[0]}")
                elif isinstance(value, str) and value.endswith(MODEL_SUFFIXES):
                    kind = required.get(name) or [[]]
                    options = kind[0] if isinstance(kind[0], list) else (kind[1] if len(kind) > 1 else {}).get("options", [])
                    if value not in options:
                        out.append(f"node {id}: the model {value} is not installed")
        return out

    # --- files
    def upload(self, path: Path, name: str, subfolder: str = "") -> str:
        b = uuid.uuid4().hex
        fields = [("overwrite", "true")] + ([("subfolder", subfolder)] if subfolder else [])
        body = b"".join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields)
        body += (f'--{b}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\n'
                 "Content-Type: application/octet-stream\r\n\r\n").encode() + path.read_bytes() + f"\r\n--{b}--\r\n".encode()
        r = json.loads(self.http("/upload/image", body, 120, {"Content-Type": f"multipart/form-data; boundary={b}"}))
        return f"{r['subfolder']}/{r['name']}" if r.get("subfolder") else r["name"]

    def fetch(self, ref: dict, dest: Path) -> Path:
        q = urllib.parse.urlencode({"filename": ref["filename"], "subfolder": ref.get("subfolder", ""), "type": ref.get("type", "output")})
        data = self.http(f"/view?{q}", timeout=300)
        dest.write_bytes(data)
        self._drop_output(ref, data)
        return dest

    def _drop_output(self, ref: dict, data: bytes) -> None:
        """Remove the copy in ComfyUI's output folder once ours is safe. Only files that we named (cohors_factory/)."""
        install = self.cfg.comfy_install()
        if not (install and install["shared"] and ref.get("type") == "output" and ref.get("subfolder", "").split("/")[0] == "cohors_factory"):
            return
        root = (install["shared"] / "output").resolve()
        copy = (root / ref["subfolder"] / ref["filename"]).resolve()
        if copy.is_relative_to(root / "cohors_factory") and copy.is_file():
            if hashlib.sha256(copy.read_bytes()).digest() == hashlib.sha256(data).digest():
                copy.unlink()

    # --- execution
    def submit(self, prompt: dict, client: str) -> str:
        r = json.loads(self.http("/prompt", {"prompt": prompt, "client_id": client}))
        if r.get("node_errors"):
            raise ComfyError(f"ComfyUI refused the workflow: {json.dumps(r['node_errors'])[:1500]}")
        return r["prompt_id"]

    def result(self, pid: str) -> dict | None:
        """The history entry of a finished prompt; None while it is unfinished. Raises when it failed or is unknown."""
        h = self.get(f"/history/{pid}").get(pid)
        if h is None:
            q = self.get("/queue")
            if any(pid == item[1] for part in ("queue_running", "queue_pending") for item in q.get(part, [])):
                return None
            h = self.get(f"/history/{pid}").get(pid)  # it may have finished between the two questions
            if h is None:
                raise PromptLost(f"ComfyUI does not know the prompt {pid} any more")
        st = h.get("status", {})
        if st.get("status_str") == "error":
            for kind, data in reversed(st.get("messages", [])):
                if kind == "execution_error":
                    raise ComfyError(f"{data.get('node_type')} failed: {str(data.get('exception_message')).strip()[:1500]}")
                if kind == "execution_interrupted":
                    raise Cancelled("the prompt was interrupted in ComfyUI")
            raise ComfyError(f"ComfyUI reported an error: {json.dumps(st)[:800]}")
        return h if st.get("completed") else None

    def cancel(self, pid: str) -> None:
        self.http(f"/api/jobs/{pid}/cancel", {})

    def run(self, prompt: dict, *, watch: Watch, cancelled: threading.Event, saved: str | None = None, on_submit=lambda pid: None,
            progress=lambda f, m: None, timeout: float = 3600, down_grace: float = 180) -> dict:
        """Execute a prompt and return its history entry. `saved` re-attaches to an earlier submission."""
        client = uuid.uuid4().hex
        feed = _Feed(self.url, client, prompt, progress)
        try:
            for attempt in range(2):
                pid = saved
                if not pid:
                    feed.reset()
                    pid = self.submit(prompt, client)
                    on_submit(pid)
                feed.pid = pid
                try:
                    return self._follow(pid, watch, cancelled, timeout, down_grace)
                except PromptLost:
                    if attempt or not self.alive():
                        raise
                    progress(0.0, "ComfyUI restarted; submitting again")
                    saved = None
            raise PromptLost("the prompt was lost twice")
        finally:
            feed.close()
            self.last_used = time.monotonic()

    def _follow(self, pid: str, watch: Watch, cancelled: threading.Event, timeout: float, down_grace: float) -> dict:
        end, down = time.monotonic() + timeout, None
        while time.monotonic() < end:
            if cancelled.is_set() or watch.abort:
                try:
                    self.cancel(pid)
                except ComfyError:
                    pass
                if cancelled.is_set():
                    raise Cancelled("cancelled")
                raise ResourceError(f"stopped to protect the machine: {watch.abort}")
            try:
                if done := self.result(pid):
                    return done
                down = None
            except ComfyDown:
                down = down or time.monotonic()
                if time.monotonic() - down > down_grace:
                    raise
                if self.own is not None and self.own.poll() is not None:
                    self.own = None
                    self.ensure()
            cancelled.wait(1.0)
        self.cancel(pid)
        raise TimeoutError(f"no result after {timeout:.0f} s")


class _Feed:
    """Progress from ComfyUI's websocket. Best effort: the result always comes from the history."""

    def __init__(self, url: str, client: str, prompt: dict, progress):
        self.prompt, self.progress = prompt, progress
        self.pid: str | None = None
        self.reset()
        self._open = True
        self._ws: websocket.WebSocket | None = None
        self._address = "ws" + url[4:] + f"/ws?clientId={client}"
        self._connect()
        threading.Thread(target=self._loop, daemon=True).start()

    def reset(self) -> None:
        self.done: set[str] = set()

    def _connect(self) -> None:
        try:
            self._ws = websocket.create_connection(self._address, timeout=5)
        except (OSError, websocket.WebSocketException):
            self._ws = None

    def close(self) -> None:
        self._open = False
        if self._ws:
            self._ws.close()

    def _loop(self) -> None:
        while self._open:
            if self._ws is None:
                time.sleep(3)
                if self._open:
                    self._connect()
                continue
            try:
                raw = self._ws.recv()
            except websocket.WebSocketTimeoutException:
                continue
            except (OSError, websocket.WebSocketException):
                self._ws = None
                continue
            if isinstance(raw, str) and raw:
                try:
                    self._message(json.loads(raw))
                except (ValueError, KeyError, TypeError):
                    continue

    def _message(self, m: dict) -> None:
        kind, d = m.get("type"), m.get("data") or {}
        if self.pid and d.get("prompt_id") not in (None, self.pid):
            return
        if kind == "execution_cached":
            self.done.update(d.get("nodes", []))
        elif kind == "executing" and d.get("node"):
            self._tell(d["node"], 0.0)
        elif kind == "executed" and d.get("node"):
            self.done.add(d["node"])
        elif kind == "progress" and d.get("max"):
            self._tell(d.get("node"), d["value"] / d["max"])
        elif kind == "progress_state":
            for id, n in (d.get("nodes") or {}).items():
                if n.get("state") == "finished":
                    self.done.add(id)
                elif n.get("state") == "running" and n.get("max"):
                    self._tell(id, n["value"] / n["max"])

    def _tell(self, node: str | None, part: float) -> None:
        name = self.prompt.get(str(node), {}).get("class_type", "ComfyUI")
        self.progress(min(0.99, (len(self.done) + part) / max(1, len(self.prompt))), name)
