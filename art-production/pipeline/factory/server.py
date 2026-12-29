"""The HTTP API, version 1. It listens on this machine only and is used through the Review Board."""
from __future__ import annotations

import json
import logging
import re
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

from .animations import Library, ProviderError
from .board import BoardError
from .comfy import ComfyError
from .guards import snapshot
from .kinds import KINDS, OF_CATEGORY, building_budget
from .runner import GateError, Runner
from .stages import STAGES, references
from .stages.generate import DEFAULTS, LIMITS, METHODS

log = logging.getLogger("factory.server")
MAX_BODY = 256 * 1024
ID = r"[A-Z0-9]+(?:-[A-Z0-9]+)+"
CATEGORIES = tuple(OF_CATEGORY)


def _need(body: dict, key: str, kind: type, default=...):
    value = body.get(key, default)
    if value is ...:
        raise ValueError(f"missing {key}")
    if value is not None and (not isinstance(value, kind) or (kind is int and isinstance(value, bool))):
        raise ValueError(f"{key} must be a {kind.__name__}")
    return value


def check_profile(p: dict, kind: str) -> dict:
    base = {**KINDS[kind].profile, "kind": kind}
    if unknown := set(p) - set(base):
        raise ValueError(f"unknown profile settings: {', '.join(sorted(unknown))}")
    if p.get("kind", kind) != kind:
        raise ValueError(f"the kind of this asset is {kind}")
    p = {**base, **p}
    for key, (lo, hi) in {"height": (0.2, 30), "weapon_length": (0.1, 10)}.items():
        if key in p and (isinstance(p[key], bool) or not isinstance(p[key], (int, float)) or not lo <= p[key] <= hi):
            raise ValueError(f"{key} must be {lo} to {hi} m")
    if "footprint" in p and not (isinstance(p["footprint"], list) and len(p["footprint"]) == 2 and all(type(n) is int and 1 <= n <= 40 for n in p["footprint"])):
        raise ValueError("footprint must be two whole numbers of metres, 1 to 40")
    lods = p["lods"]
    if not (isinstance(lods, list) and 1 <= len(lods) <= 4 and all(type(n) is int and 200 <= n <= 100_000 for n in lods)
            and lods == sorted(lods, reverse=True)):
        raise ValueError("lods must be one to four falling triangle counts, at most 100000")
    if p.get("weapon_hold", "melee") not in ("melee", "gun"):
        raise ValueError("weapon_hold must be melee (held at the end) or gun (held at the grip, muzzle in front)")
    if "weapon_grip" in p and (isinstance(p["weapon_grip"], bool) or not isinstance(p["weapon_grip"], (int, float)) or not 0 <= p["weapon_grip"] <= 0.9):
        raise ValueError("weapon_grip must be 0 to 0.9: how far along the weapon the hand is")
    if p["texture"] not in (1024, 2048, 4096) or p.get("weapon_texture", 1024) not in (512, 1024, 2048):
        raise ValueError("texture must be 1024, 2048 or 4096; weapon_texture 512, 1024 or 2048")
    return p


class Api:
    """Routes. Every method gets the request body (or {}) and returns something JSON can carry."""

    def __init__(self, runner: Runner):
        self.r = runner
        self.library: Library = runner.library
        self.routes = [
            ("GET", r"/v1/health", self.health), ("GET", r"/v1/diagnostics", self.diagnostics), ("GET", r"/v1/stages", self.stages),
            ("GET", r"/v1/assets", self.assets), ("POST", r"/v1/assets", self.add_asset),
            ("GET", rf"/v1/assets/({ID})", self.asset), ("POST", rf"/v1/assets/({ID})", self.change_asset),
            ("GET", rf"/v1/assets/({ID})/references", self.references), ("POST", rf"/v1/assets/({ID})/jobs", self.add_jobs),
            ("POST", rf"/v1/assets/({ID})/publish", self.publish), ("GET", rf"/v1/assets/({ID})/cleanup", self.cleanup_list),
            ("POST", rf"/v1/assets/({ID})/cleanup", self.cleanup), ("GET", r"/v1/jobs/(\d+)", self.job), ("GET", r"/v1/jobs/(\d+)/log", self.log),
            ("POST", r"/v1/jobs/(\d+)/cancel", self.cancel), ("POST", r"/v1/jobs/(\d+)/retry", self.retry),
            ("POST", r"/v1/verdicts", self.verdict), ("GET", r"/v1/animations", self.animations),
            ("POST", r"/v1/animations/(session|search|fetch|import)", self.animation_do), ("POST", rf"/v1/assets/({ID})/recipe", self.recipe),
        ]

    def dispatch(self, method: str, path: str, body: dict):
        for m, pattern, fn in self.routes:
            if found := re.fullmatch(pattern, path):
                if m == method:
                    return fn(body, *found.groups())
        raise LookupError("no such route")

    def health(self, _b):
        return {"ok": True, "service": "cohors-asset-factory", "api": 1}

    def diagnostics(self, _b):
        cfg, out = self.r.cfg, {"machine": snapshot(self.r.cfg.repo)}
        try:
            out["comfyui"] = {"running": True, **self.r.comfy.describe()}
        except ComfyError as e:
            out["comfyui"] = {"running": False, "error": str(e), "can_start": bool(cfg.comfy_autostart and cfg.comfy_install())}
        out["blocked_by"] = self.r.guard.problems(gpu=True, load=True)
        out["limits"] = {k: getattr(cfg, k) for k in ("min_free_vram_gb", "min_free_ram_gb", "min_free_ram_load_gb", "min_free_disk_gb",
                                                       "max_gpu_temp", "max_cpu_temp", "asset_quota_gb")}
        return out

    def stages(self, _b):
        return {"stages": [{"id": s.id, "title": s.title, "needs": s.needs, "optional": s.optional, "corrects": s.corrects} for s in STAGES.values()],
                "generate": {"methods": METHODS, "defaults": DEFAULTS, "limits": LIMITS}}

    def assets(self, _b):
        found = []
        for cat in CATEGORIES:
            for d in sorted((self.r.cfg.art / cat).glob("*")):
                if d.is_dir() and re.fullmatch(ID, d.name.upper()):
                    found.append({"id": d.name.upper(), "category": cat, "references": sum((d / "refs" / n).exists() for n in ("hero.png", "ortho.png", "materials.png")), "name": self._facts(d.name.upper())[0]})
        known = []
        for a in self.r.store.assets():
            d = self.r.describe(a["id"])
            newest = next((v for v in d["versions"] if "thumb" in v["files"] and not v["stale"]), None)
            job = next((j for j in d["jobs"] if j["state"] in ("running", "queued")), d["jobs"][0] if d["jobs"] else None)
            known.append({k: d[k] for k in ("id", "name", "category", "state", "bytes", "run_ahead", "auto_advance")} | {
                "pending": len(d["pending"]), "job": job, "version": newest and newest["id"],
                "thumb": newest and f"{newest['dir']}/{newest['files']['thumb']}",
                "failed_checks": sum(not c["ok"] for c in newest["report"].get("checks", [])) if newest else 0})
        ids = {a["id"] for a in known}
        return {"assets": known, "available": [f for f in found if f["id"] not in ids]}

    def add_asset(self, b):
        id, cat = _need(b, "id", str).upper(), _need(b, "category", str)
        if not re.fullmatch(ID, id) or cat not in CATEGORIES:
            raise ValueError("bad asset id or category")
        if not (self.r.cfg.art / cat / id.lower()).is_dir():
            raise LookupError(f"no folder art-production/{cat}/{id.lower()}")
        if self.r.store.asset(id):
            raise GateError(f"{id} is already in production")
        name, facts = self._facts(id)
        profile = check_profile({**facts, **_need(b, "profile", dict, {})}, OF_CATEGORY[cat])
        self.r.store.add_asset(id, cat, _need(b, "name", str, None) or name or id, profile, bool(_need(b, "run_ahead", bool, False)),
                               bool(_need(b, "auto_advance", bool, False)))
        self.r.write_state(id)
        return self.r.describe(id)

    def _facts(self, id: str) -> tuple[str | None, dict]:
        """Name and size from the game data."""
        content = self.r.cfg.repo / "godot/content"
        for f in sorted((*(content / "units").glob("*.tres"), *(content / "buildings").glob("*.tres"))):
            text = f.read_text()
            if f'asset_id = "{id}"' in text:
                name, size = re.search(r'display_name = "(.+?)"', text), {}
                if m := re.search(r"^height = ([\d.]+)", text, re.M):
                    size["height"] = float(m[1])
                if m := re.search(r"^footprint = Vector2i\((\d+), (\d+)\)", text, re.M):
                    w, d = int(m[1]), int(m[2])
                    size = {"footprint": [w, d], "lods": [round(building_budget(w * d) * f) for f in (1, 0.5, 0.3)]}
                return name and name[1], size
        return None, {}

    def asset(self, _b, id):
        return self.r.describe(id)

    def change_asset(self, b, id):
        a = self.r.store.asset(id)
        if not a:
            raise LookupError(f"no asset {id}")
        values = {k: int(_need(b, k, bool)) for k in ("run_ahead", "auto_advance") if k in b}
        if "profile" in b:
            values["profile"] = check_profile({**a["profile"], **_need(b, "profile", dict)}, a["profile"]["kind"])
        if values:
            self.r.store.update_asset(id, **values)
        return self.r.describe(id)

    def references(self, _b, id):
        a = self.r.store.asset(id)
        if not a:
            raise LookupError(f"no asset {id}")
        d = self.r.folder(a)
        return {"folder": d.relative_to(self.r.cfg.repo).as_posix(), "roles": references.ROLES, "suggested": references.suggest(d, a["profile"]["kind"]),
                "available": references.available(d)}

    def add_jobs(self, b, id):
        params, until = _need(b, "params", dict, {}), _need(b, "until", str, None)
        stage, parents = _need(b, "stage", str), _need(b, "parents", dict, {})
        variants = _need(b, "variants", list, None) or [{}]
        if len(variants) > 6 or not all(isinstance(v, dict) for v in variants):
            raise ValueError("at most six variants, each a set of parameters")
        if len(variants) > 1 and until:
            raise ValueError("choose one candidate before running ahead")
        return {"jobs": [self.r.submit(id, stage, parents, {**params, **v}, until) for v in variants]}

    def recipe(self, b, id):
        if _need(b, "forget", str, None):
            return self.r.forget_recipe(id, b["forget"])
        return self.r.keep_recipe(id, _need(b, "version", str), _need(b, "scope", str, "asset"))

    def publish(self, b, id):
        return self.r.publish(id, bool(_need(b, "replace", bool, False)))

    def cleanup_list(self, _b, id):
        items = self.r.removable(id)
        return {"versions": items, "bytes": sum(i["bytes"] for i in items)}

    def cleanup(self, b, id):
        ids = _need(b, "versions", list)
        if not self.r.store.asset(id):
            raise LookupError(f"no asset {id}")
        return {"freed": self.r.clean(id, [str(i) for i in ids])}

    def job(self, _b, id):
        j = self.r.store.job(int(id))
        if not j:
            raise LookupError(f"no job {id}")
        return j

    def log(self, _b, id):
        p = self.r.cfg.data / "logs" / f"{int(id)}.log"
        return {"log": p.read_text(errors="replace")[-60_000:] if p.exists() else ""}

    def cancel(self, _b, id):
        return self.r.cancel(int(id))

    def retry(self, _b, id):
        return self.r.retry(int(id))

    def animations(self, _b):
        return self.library.describe()

    def animation_do(self, b, what):
        """Work with the animation library. Only `session`, `search` and `fetch` may leave this machine, and only when the owner turned that on."""
        if what == "import":
            return self.library.take(_need(b, "file", str), _need(b, "title", str, None))
        provider = self.library.online(_need(b, "provider", str, "mixamo"))
        if what == "session":
            return provider.session()
        if what == "search":
            return {"found": provider.search(_need(b, "query", str))}
        return self.library.fetch(provider, _need(b, "id", str), _need(b, "title", str), _need(b, "query", str, ""), _need(b, "settings", dict, {}))

    def verdict(self, b):
        """The board says that an item changed. The verdict itself is read from the board."""
        return {"changed": self.r.reconcile(_need(b, "item", str))}


def make_server(runner: Runner) -> ThreadingHTTPServer:
    api, cfg = Api(runner), runner.cfg
    local = {"127.0.0.1", "localhost", "[::1]", cfg.host}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            log.debug(fmt, *args)

        def _reply(self, status: int, data) -> None:
            raw = json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _allowed(self) -> bool:
            """Only programs on this machine, and no web page: neither a foreign host name nor a foreign origin."""
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            origin = self.headers.get("Origin")
            return host in local and (origin is None or urlsplit(origin).hostname in ("127.0.0.1", "localhost"))

        def _handle(self, method: str) -> None:
            url = urlsplit(self.path)
            path = unquote(url.path)
            try:
                body, length = {}, int(self.headers.get("Content-Length") or 0)
                if length > MAX_BODY:
                    self.close_connection = True
                    return self._reply(413, {"error": "the request is too large"})
                raw = self.rfile.read(length) if length else b""
                if not self._allowed():
                    return self._reply(403, {"error": "only local programs may use the factory"})
                if method == "GET" and path == "/v1/events":
                    return self._events(parse_qs(url.query))
                if method == "POST":
                    if "application/json" not in (self.headers.get("Content-Type") or ""):
                        return self._reply(415, {"error": "send JSON"})
                    body = json.loads(raw or b"{}")
                    if not isinstance(body, dict):
                        raise ValueError("send a JSON object")
                return self._reply(200, api.dispatch(method, path, body))
            except LookupError as e:
                return self._reply(404, {"error": str(e).strip("'")})
            except GateError as e:
                return self._reply(409, {"error": str(e)})
            except ProviderError as e:
                return self._reply(502, {"error": str(e)})
            except ValueError as e:
                return self._reply(400, {"error": str(e)})
            except BoardError as e:
                return self._reply(502, {"error": str(e)})
            except (BrokenPipeError, ConnectionResetError):
                return None
            except Exception:
                log.exception("%s %s", method, path)
                return self._reply(500, {"error": "internal error; see the service log"})

        def _events(self, _query) -> None:
            """Server-sent events: a revision number whenever anything changed. Clients then fetch what they show."""
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            store, seen = runner.store, -1
            try:
                while True:
                    revision = store.wait_change(seen, 15)
                    active = [{k: j[k] for k in ("id", "asset", "stage", "state", "progress", "message")} for j in store.jobs(limit=30)
                              if j["state"] in ("running", "queued")]
                    self.wfile.write((f"data: {json.dumps({'revision': revision, 'jobs': active})}\n\n" if revision != seen else ": alive\n\n").encode())
                    self.wfile.flush()
                    seen = revision
            except (BrokenPipeError, ConnectionResetError, socket.timeout):
                return

        def do_GET(self):
            self._handle("GET")

        def do_POST(self):
            self._handle("POST")

    server = ThreadingHTTPServer((cfg.host, cfg.port), Handler)
    server.daemon_threads = True
    return server
