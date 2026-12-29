"""The job runner: one heavy job at a time, gates, versions, recovery."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

from . import blender
from .animations import Library
from .board import Board, BoardError
from .comfy import Cancelled, Comfy
from .config import Config
from .guards import Guard, ResourceError, Watch
from .kinds import SIDE, following, kind_of, needs
from .recipes import Recipes
from .stages import ORDER, STAGES
from .store import APPROVED, CANCELLED, CHANGES, DONE, FAILED, QUEUED, REJECTED, REVIEW, RUNNING, Store, now, version_id

log = logging.getLogger("factory.runner")


class GateError(ValueError):
    """The verdicts do not allow this step."""


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


class Context:
    """What a stage may use."""

    def __init__(self, runner: "Runner", job: dict, out: Path, watch: Watch, cancelled: threading.Event):
        self.runner, self.job, self.out, self.watch, self.cancelled = runner, job, out, watch, cancelled
        self.cfg, self.store, self.comfy = runner.cfg, runner.store, runner.comfy
        self.asset = self.store.asset(job["asset"])
        self.params = job["params"]
        self.folder = runner.folder(self.asset)
        self.workflows: dict[str, str] = {}
        self._told = 0.0

    def log(self, text: str) -> None:
        self.runner.write_log(self.job["id"], text)

    def progress(self, part: float, message: str) -> None:
        if time.monotonic() - self._told > 0.4 or part >= 0.95:  # the database need not see every sampler step
            self._told = time.monotonic()
            self.store.update_job(self.job["id"], progress=round(part, 3), message=message)

    def inside(self, relative: str) -> Path:
        """A file of this asset. Anything that leads outside its folder is refused."""
        return self.runner.inside(self.asset, relative)

    def lineage(self) -> dict[str, dict]:
        out = {}
        for id in self.job["parents"].values():
            v = self.store.version(id)
            out = {**self.store.ancestors(v), **out, v["stage"]: v}
        return dict(sorted(out.items(), key=lambda kv: ORDER.index(kv[0])))

    def parent(self, stage: str) -> dict:
        v = self.lineage().get(stage)
        if not v:
            raise ValueError(f"this job has no {stage} version")
        return v

    def path_of(self, version: dict) -> Path:
        return self.cfg.repo / version["dir"]

    def file(self, stage: str, role: str, optional: bool = False) -> Path | None:
        v = self.lineage().get(stage)
        if not v or role not in v["files"]:
            if optional:
                return None
            raise ValueError(f"no {role} from the stage {stage}")
        return self.path_of(v) / v["files"][role]

    def workflow(self, name: str) -> dict:
        p = self.cfg.art / "comfyui/workflows" / name
        self.workflows[name] = sha256(p)
        return json.loads(p.read_text())

    def execute(self, prompt: dict, label: str, span: tuple[float, float] = (0.0, 1.0)) -> dict:
        problems = self.comfy.validate(prompt)
        if problems:
            raise ValueError("the workflow does not fit the installed ComfyUI: " + "; ".join(problems[:6]))
        saved = self.job["prompts"].get(label)

        def submitted(pid: str) -> None:
            self.job["prompts"][label] = pid
            self.store.update_job(self.job["id"], prompts=self.job["prompts"])
            self.log(f"{label}: prompt {pid}")

        def tell(f: float, m: str) -> None:
            if span != (0.0, 1.0):
                self.progress(span[0] + (span[1] - span[0]) * f, m)

        return self.comfy.run(prompt, watch=self.watch, cancelled=self.cancelled, saved=saved, on_submit=submitted,
                              progress=tell, timeout=self.cfg.job_timeout)

    def blender(self, stage: str, job: dict) -> dict:
        return blender.run(self.cfg, stage, job, self.out, watch=self.watch, cancelled=self.cancelled, log=self.log,
                           progress=self.progress, timeout=self.cfg.job_timeout)

    def godot_check(self, glb: Path) -> dict:
        """Load the GLB with Godot's own importer (tools/inspect_model.gd) and compare it with the asset conventions."""
        script = self.cfg.repo / "godot/tools/inspect_model.gd"
        cmd = [self.cfg.godot, "--headless", "--path", str(self.cfg.repo / "godot"), "--script", str(script), "--", str(glb),
               str(self.asset["profile"].get("height", 0))]
        check = {"name": "Godot import", "level": "error"}
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
        except (OSError, subprocess.TimeoutExpired) as e:
            return {**check, "ok": False, "value": f"not run: {e}"}
        line = next((l for l in p.stdout.splitlines() if l.startswith("MODEL ")), "")
        if not line:
            self.log(p.stdout[-1500:] + p.stderr[-1500:])
            return {**check, "ok": False, "value": f"Godot stopped with code {p.returncode}; see the log"}
        data = json.loads(line[6:])
        (self.out / "godot.json").write_text(json.dumps(data, indent=2) + "\n")
        return {**check, "ok": not data["problems"], "value": "; ".join(data["problems"]) or
                f"{data['bones']} bones, {len(data['animations'])} clips, {data['height']:.2f} m"}


class Runner:
    def __init__(self, cfg: Config, store: Store | None = None, comfy=None, board=None, guard: Guard | None = None):
        self.cfg = cfg
        self.store = store or Store(cfg.data / "factory.db")
        self.comfy = comfy or Comfy(cfg)
        self.board = board or Board(cfg.board_url)
        self.guard = guard or Guard(cfg)
        self.recipes = Recipes(cfg.recipes)
        self.library = Library(cfg)
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._cancel: dict[int, threading.Event] = {}
        self._threads: list[threading.Thread] = []
        self._decide = threading.Lock()

    # --- life
    def start(self) -> None:
        for id in self.store.requeue_interrupted():
            log.info("job %s was interrupted; it resumes", id)
        self._sweep()
        for target in (self._work, self._reconcile_loop):
            t = threading.Thread(target=target, daemon=True)
            t.start()
            self._threads.append(t)

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    def _sweep(self) -> None:
        """Remove half-written output of jobs that did not finish."""
        for a in self.store.assets():
            for p in self.home(a).glob(".job-*"):
                shutil.rmtree(p, ignore_errors=True)

    def _work(self) -> None:
        while not self._stop.is_set():
            job = self.store.next_queued()
            if job:
                self.execute(job)
                continue
            self.comfy.stop_if_idle()
            self._wake.wait(3)
            self._wake.clear()

    def _reconcile_loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.reconcile()
            except Exception:  # the board may be down; it is asked again
                log.exception("reading verdicts failed")
            self._stop.wait(45)

    # --- folders
    def folder(self, asset: dict) -> Path:
        return self.cfg.art / asset["category"] / asset["id"].lower()

    def home(self, asset: dict) -> Path:
        return self.folder(asset) / "factory"

    def inside(self, asset: dict, relative: str) -> Path:
        root = self.folder(asset).resolve()
        p = (root / relative).resolve()
        if not p.is_relative_to(root) or not p.is_file():
            raise ValueError(f"not a file of {asset['id']}: {relative}")
        return p

    def write_log(self, job: int, text: str) -> None:
        d = self.cfg.data / "logs"
        d.mkdir(parents=True, exist_ok=True)
        with open(d / f"{job}.log", "a") as f:
            f.write(f"{now()} {text}\n")

    # --- gates
    def usable(self, asset: dict, version: dict) -> str | None:
        """Why this version may not be processed further; None when it may."""
        if version["status"] in (REJECTED, CHANGES):
            return f"{version['id']} was sent back ({version['status'].replace('_', ' ')})"
        s = self.store.standing(version)
        if s["stale"]:
            return f"{version['id']} was made from {', '.join(s['stale_because'])}, which was sent back or not chosen"
        if not asset["run_ahead"]:
            open_ = [version["id"]] * (version["status"] != APPROVED) + s["waiting_for"]
            if open_:
                return f"waiting for approval of {', '.join(open_)}"
        return None

    def pick(self, asset: dict, stage: str) -> dict | None:
        """The version to continue from: the newest approved one, else the newest usable one."""
        ok = [v for v in self.store.versions(asset["id"], stage) if not self.usable(asset, v)]
        return next((v for v in ok if v["status"] == APPROVED), ok[0] if ok else None)

    def resolve(self, asset: dict, stage: str, given: dict) -> dict:
        s, parents = STAGES[stage], {}
        required = needs(asset, stage, s.needs)
        for need in (*required, *s.optional):
            v = self.store.version(given[need]) if given.get(need) else self.pick(asset, need)
            if v and (v["asset"] != asset["id"] or v["stage"] != need):
                raise GateError(f"{v['id']} is not a {need} version of {asset['id']}")
            if given.get(need) and not v:
                raise GateError(f"no version {given[need]}")
            if not v:
                if need in required:
                    have = self.store.versions(asset["id"], need)
                    why = self.usable(asset, have[0]) if have else None
                    raise GateError(why or f"{s.title} needs a finished {STAGES[need].title.lower()}")
                continue
            if why := self.usable(asset, v):
                raise GateError(why)
            parents[need] = v["id"]
        return parents

    def submit(self, asset_id: str, stage: str, parents: dict | None = None, params: dict | None = None,
               until: str | None = None) -> dict:
        asset = self.store.asset(asset_id)
        if not asset:
            raise LookupError(f"no asset {asset_id}")
        route = kind_of(asset).stages
        if stage not in route:
            raise ValueError(f"{asset_id} has no stage {stage}")
        if until and (until not in route or ORDER.index(until) < ORDER.index(stage)):
            raise ValueError(f"cannot run from {stage} until {until}")
        params = params or {}
        if params.get("topology", "quads") not in ("quads", "detail") or params.get("turn", 0) not in (0, 90, 180, 270):
            raise ValueError("topology must be quads or detail; turn must be 0, 90, 180 or 270")
        if params.get("paint", "references") not in ("references", "generated"):
            raise ValueError("paint must be references or generated")
        if stage == "animate" and "clips" not in params and not params.get("corrected"):
            # A new mesh or rig keeps the clips that were chosen; an empty choice has to be sent as {}.
            last = next((v for v in self.store.versions(asset_id, "animate") if v["status"] != REJECTED), None)
            params = {**params, "clips": (last or {"params": {}})["params"].get("clips") or {}}
        if stage == "animate" and params.get("clips") is not None:
            params = {**params, "clips": self.library.check(params["clips"])}
        if stage == "rig":
            self._check_rig(asset, params, parents or {})
        if params.get("corrected"):
            if not STAGES[stage].corrects:
                raise ValueError(f"{stage} does not take corrected files")
            if self.inside(asset, params["corrected"]).suffix != ".blend":
                raise ValueError("a corrected file must be a .blend file")
        if stage in ("generate", "weapon"):
            from .stages.generate import options

            # The complete settings go into the job, so that a later change of a recipe cannot alter it.
            params = options({**self.recipes.find(asset, stage)[0], **params}, stage == "weapon", kind_of(asset).method)
        job = self.store.add_job(asset_id, stage, self.resolve(asset, stage, parents or {}), params, until)
        self._wake.set()
        return job

    def _check_rig(self, asset: dict, params: dict, parents: dict) -> None:
        provider = params.get("provider", "rigify")
        if provider not in ("rigify", "mixamo"):
            raise ValueError("provider must be rigify or mixamo")
        if params.get("upload", "plain") not in ("plain", "skeleton"):
            raise ValueError("upload must be plain (Mixamo rigs it) or skeleton (it brings our joints)")
        if provider == "rigify":
            return
        if not (parents.get("body") or self.pick(asset, "body")):
            raise GateError("Mixamo gets a plain body, never the armoured figure: make the rigging body first")
        if params.get("rigged"):  # downloaded by hand
            if self.inside(asset, params["rigged"]).suffix.lower() != ".fbx":
                raise ValueError("the rigged file must be an .fbx file")
        else:
            self.library.online("mixamo")

    def cancel(self, id: int) -> dict:
        job = self.store.job(id)
        if not job:
            raise LookupError(f"no job {id}")
        if job["state"] == QUEUED:
            self.store.update_job(id, state=CANCELLED, finished=now(), message="cancelled")
        elif job["state"] == RUNNING:
            self._cancel.setdefault(id, threading.Event()).set()
            self.store.update_job(id, message="cancelling")
        else:
            raise GateError(f"job {id} is already {job['state']}")
        return self.store.job(id)

    def retry(self, id: int) -> dict:
        job = self.store.job(id)
        if not job:
            raise LookupError(f"no job {id}")
        if job["state"] not in (FAILED, CANCELLED):
            raise GateError(f"job {id} is {job['state']}; only a failed or cancelled job can be retried")
        asset = self.store.asset(job["asset"])
        new = self.store.add_job(job["asset"], job["stage"], self.resolve(asset, job["stage"], job["parents"]), job["params"],
                                 job["until"], attempt=job["attempt"] + 1, retry_of=id)
        self._wake.set()
        return new

    # --- execution
    def execute(self, job: dict) -> None:
        id, stage = job["id"], STAGES[job["stage"]]
        cancelled = self._cancel.setdefault(id, threading.Event())
        asset = self.store.asset(job["asset"])
        out = self.home(asset) / f".job-{id}"
        begun = time.monotonic()
        self.store.update_job(id, state=RUNNING, started=now(), error="", message="starting")
        self.write_log(id, f"{job['asset']} {stage.id} parents={job['parents']} params={json.dumps(job['params'])}")
        try:
            for p in job["parents"].values():  # a verdict may have come since the job was queued
                if why := self.usable(asset, self.store.version(p)):
                    raise GateError(why)
            used = sum(v["bytes"] for v in self.store.versions(asset["id"])) / 1e9
            if used > self.cfg.asset_quota_gb:
                raise ResourceError(f"{asset['id']} already uses {used:.1f} GB of {self.cfg.asset_quota_gb:.0f} GB; clean up old versions first")
            say = lambda m: self.store.update_job(id, message=m)
            if stage.gpu and job["params"].get("masking") != "key":
                self.comfy.ensure(say)
                # After a restart the job's own prompt may still run: the memory in use is its own.
                if not any(self.comfy.is_running(p) for p in (job["prompts"] or {}).values()):
                    self.guard.wait(gpu=True, load=stage.vram is None, vram=stage.vram, notify=say, cancelled=cancelled,
                                    on_blocked=lambda: self.comfy.unload(results=True))
            else:
                self.guard.wait(gpu=False, notify=say, cancelled=cancelled,
                                on_blocked=lambda: self.comfy.unload(results=True) if self.comfy.alive() else None)
            if cancelled.is_set():
                raise Cancelled("cancelled")
            shutil.rmtree(out, ignore_errors=True)
            out.mkdir(parents=True)
            with Watch(self.guard) as watch:
                ctx = Context(self, self.store.job(id), out, watch, cancelled)
                report = stage.run(ctx)
            if cancelled.is_set():
                raise Cancelled("cancelled")
            v = self._keep(asset, stage, job, out, report, watch, ctx, time.monotonic() - begun)
            self.store.update_job(id, state=DONE, progress=1, message="done", version=v["id"], finished=now(), peaks=watch.peak)
            self.write_log(id, f"saved {v['id']}; peaks {watch.peak}")
            self._offer(v)
            self._advance(self.store.job(id), v)
        except Cancelled as e:
            self.store.update_job(id, state=CANCELLED, finished=now(), message=str(e))
            self.write_log(id, "cancelled")
        except Exception as e:  # a job must never take the service down
            if self._stop.is_set():
                return  # the service is going down: the job stays "running" and resumes at the next start
            log.warning("job %s failed: %s", id, e)
            self.store.update_job(id, state=FAILED, finished=now(), message="failed", error=(f"{type(e).__name__}: {e}" if isinstance(e, (KeyError, TypeError, AttributeError, IndexError)) else f"{e}" or type(e).__name__)[:2000])
            self.write_log(id, f"failed: {type(e).__name__}: {e}")
        finally:
            shutil.rmtree(out, ignore_errors=True)
            self._cancel.pop(id, None)

    def _keep(self, asset, stage, job, out: Path, report: dict, watch: Watch, ctx: Context, seconds: float) -> dict:
        """Turn the output of a job into an immutable version."""
        files = report.pop("files")
        for name in files.values():
            if not (out / name).is_file():
                raise RuntimeError(f"the stage promised {name} but did not write it")
        n = self.store.next_n(asset["id"], stage.id)
        while (final := self.home(asset) / stage.id / f"v{n:03}").exists():
            n += 1
        id = version_id(asset["id"], stage.id, n)
        tools = {}
        if stage.gpu and job["params"].get("masking") != "key":
            try:
                tools["comfyui"] = self.comfy.describe()
            except Exception as e:
                tools["comfyui"] = f"unknown: {e}"
        if "blender" in report:
            tools["blender"] = report.pop("blender")
        manifest = {
            "version": id, "asset": asset["id"], "stage": stage.id, "created": now(), "job": job["id"],
            "parents": {s: {"version": p, "sha256": {r: sha256(self.cfg.repo / v["dir"] / f) for r, f in v["files"].items() if r in ("model", "blend", "main")}}
                        for s, p in job["parents"].items() if (v := self.store.version(p))},
            "params": job["params"], "profile": asset["profile"], "workflows": ctx.workflows, "models": report.get("models", []),
            "seeds": report.get("seeds", {}), "prompts": ctx.job["prompts"], "tools": tools, "seconds": round(seconds, 1), "peaks": watch.peak,
            "files": {r: {"file": f, "sha256": sha256(out / f)} for r, f in files.items()}, "report": report,
        }
        (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        report["seconds"] = round(seconds, 1)
        final.parent.mkdir(parents=True, exist_ok=True)
        os.replace(out, final)
        size = 0
        for p in final.rglob("*"):
            if p.is_file():
                size += p.stat().st_size
                p.chmod(0o444)  # immutable: corrections are saved elsewhere and imported as a new version
        v = self.store.add_version(asset["id"], stage.id, n, final.relative_to(self.cfg.repo).as_posix(), files,
                                   job["parents"], job["params"], report, job["id"], size)
        self.write_state(asset["id"])
        return v

    def _advance(self, job: dict, version: dict) -> None:
        """Run ahead to `until`, when the asset allows it."""
        if not job["until"] or job["until"] == job["stage"]:
            return
        nxt = following(self.store.asset(job["asset"]), job["stage"])
        if nxt:
            try:
                self.submit(job["asset"], nxt, {job["stage"]: version["id"]}, {}, job["until"])
            except (GateError, ValueError) as e:
                self.store.update_job(job["id"], message=f"done; not continued: {e}")

    # --- the Review Board
    def _offer(self, v: dict) -> None:
        """Put a version on the board. A board that is down gets it at the next reconciliation."""
        s, asset, d = STAGES[v["stage"]], self.store.asset(v["asset"]), v["dir"]
        refs, up = [], {**self.store.ancestors(v)}
        if r := up.get("references"):
            refs = [{"label": f"{role.title()} (reference)", "path": f"{r['dir']}/{r['files'][role]}"}
                    for role in (("weapon",) if v["stage"] == "weapon" else ("front", "hero", "left", "back", "right")) if role in r["files"]]
        bad = [c for c in v["report"].get("checks", []) if not c["ok"]]
        notes = "; ".join([f"{c['name']}: {c['value']}" for c in bad] + v["report"].get("notes", []))
        meta = {"factory_version": v["id"], **{k: x for k, x in v["report"].get("stats", {}).items() if isinstance(x, (str, int, float, list))}}
        media = [{"label": label, "path": f"{d}/{v['files'][role]}", "kind": "image"} for role, label in
                 (("sheet", "Views"), ("wire", "Wireframe"), ("poses", "Test poses"), ("uv", "UV layout")) if role in v["files"]]
        try:
            item = self.board.submit({"asset_id": asset["id"], "asset_name": asset["name"], "category": asset["category"], "slot": s.slot,
                                      "kind": s.kind, "path": f"{d}/{v['files']['main']}", "title": f"{s.title} v{v['n']}",
                                      "thumb": f"{d}/{v['files']['thumb']}" if "thumb" in v["files"] else None,
                                      "refs": refs, "media": media, "meta": meta, "notes": notes[:1500]})
            self.store.update_version(v["id"], item=item)
        except BoardError as e:
            log.warning("%s is not on the board yet: %s", v["id"], e)

    def reconcile(self, item: str | None = None) -> list[str]:
        """Read verdicts back from the board. The board is asked, never believed on someone's word."""
        with self._decide:
            changed = []
            todo = [self.store.version_of_item(item)] if item else [v for a in self.store.assets() for v in self.store.versions(a["id"])]
            for v in filter(None, todo):
                if not v["item"]:
                    self._offer(v)
                    continue
                try:
                    status, comment = self.board.verdict(v["item"])
                except BoardError as e:
                    if item:
                        raise
                    log.info("%s", e)
                    break
                if status != v["status"] or (comment != v["comment"] and status != REVIEW):
                    self.store.update_version(v["id"], status=status, comment=comment, decided=None if status == REVIEW else now())
                    changed.append(v["id"])
                    if status == APPROVED and v["status"] != APPROVED:
                        self._approved(self.store.version(v["id"]))
                    self.write_state(v["asset"])
            return changed

    def _approved(self, v: dict) -> None:
        asset = self.store.asset(v["asset"])
        if v["stage"] in ("generate", "weapon") and self.recipes.find(asset, v["stage"])[1] != asset["id"]:
            self.recipes.keep(asset["id"], v["stage"], v["params"], v["id"])  # what was approved can be made again
        nxt = following(asset, v["stage"])
        if not nxt or not asset["auto_advance"]:
            return
        if any(c["stage"] == nxt for c in self.store.children(v["id"])):
            return
        try:
            self.submit(v["asset"], nxt, {v["stage"]: v["id"]})
        except (GateError, ValueError) as e:
            log.info("not continued after %s: %s", v["id"], e)

    # --- recipes
    def keep_recipe(self, asset_id: str, version: str, scope: str) -> dict:
        """Use the settings of a version from now on, for its asset or for the whole category."""
        asset, v = self.store.asset(asset_id), self.store.version(version)
        if not asset or not v or v["asset"] != asset_id or v["stage"] not in ("generate", "weapon"):
            raise LookupError(f"{version} is not a generated version of {asset_id}")
        if scope not in ("asset", "category"):
            raise ValueError("scope must be asset or category")
        self.recipes.keep(asset_id if scope == "asset" else asset["category"], v["stage"], v["params"], v["id"])
        self.store.touch()
        return self.describe(asset_id)

    def forget_recipe(self, asset_id: str, stage: str) -> dict:
        """Forget the recipe that the asset uses now."""
        asset = self.store.asset(asset_id)
        if not asset:
            raise LookupError(f"no asset {asset_id}")
        if key := self.recipes.find(asset, stage)[1]:
            self.recipes.forget(key, stage)
            self.store.touch()
        return self.describe(asset_id)

    # --- publishing and cleaning
    def publish(self, asset_id: str, replace: bool = False) -> dict:
        """Copy an approved final export into the game. Every required gate must be approved."""
        asset = self.store.asset(asset_id)
        if not asset:
            raise LookupError(f"no asset {asset_id}")
        self.reconcile()
        done = next((v for v in self.store.versions(asset_id, "export") if v["status"] == APPROVED), None)
        if not done:
            raise GateError("no approved final export")
        up = self.store.ancestors(done)
        missing = [s for s in kind_of(asset).stages if s not in (*SIDE, "export") and s not in up]
        open_ = [v["id"] for v in up.values() if v["status"] != APPROVED]
        if missing or open_:
            raise GateError("not approved yet: " + ", ".join(open_ + missing))
        failed = [f"{v['stage']}: {c['name']}" for v in (*up.values(), done) for c in v["report"].get("checks", [])
                  if not c["ok"] and c.get("level") == "error"]
        if failed:
            raise GateError("mandatory checks failed: " + "; ".join(failed))
        key = asset_id.lower()
        source = self.cfg.repo / done["dir"] / done["files"]["main"]
        target = self.cfg.repo / "godot/assets/models" / key / f"{key}.glb"
        if target.exists() and sha256(target) != sha256(source) and not replace:
            raise GateError(f"{target.relative_to(self.cfg.repo)} already holds another model; confirm the replacement")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        record = self.cfg.repo / "assets/manifests" / f"{key}.json"
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(json.dumps({
            "asset_id": asset_id, "name": asset["name"], "status": "approved", "published": now(),
            "export": target.relative_to(self.cfg.repo).as_posix(), "sha256": sha256(target),
            "source": {s: v["id"] for s, v in {**up, "export": done}.items()},
            "approvals": {v["id"]: {"at": v["decided"], "comment": v["comment"]} for v in (*up.values(), done)},
            "provenance": "Authored reference images; geometry and textures generated locally with ComfyUI and finished in Blender.",
            "validation": done["report"].get("checks", []),
        }, indent=2) + "\n")
        self.write_state(asset_id)
        return {"model": target.relative_to(self.cfg.repo).as_posix(), "manifest": record.relative_to(self.cfg.repo).as_posix()}

    def removable(self, asset_id: str) -> list[dict]:
        """Versions that may be deleted: refused or stale ones, and only when nothing usable was made from them."""
        out = []
        for v in self.store.versions(asset_id):
            s = self.store.standing(v)
            if v["status"] != APPROVED and (v["status"] in (REJECTED, CHANGES) or s["stale"]):
                out.append({"id": v["id"], "bytes": v["bytes"], "why": "stale" if s["stale"] else v["status"]})
        gone = {r["id"] for r in out}
        return [r for r in out if all(c["id"] in gone for c in self.store.children(r["id"]))]

    def clean(self, asset_id: str, ids: list[str]) -> int:
        allowed = {r["id"]: r["bytes"] for r in self.removable(asset_id)}
        if bad := [i for i in ids if i not in allowed]:
            raise GateError("these may not be deleted: " + ", ".join(bad))
        root, freed = self.home(self.store.asset(asset_id)).resolve(), 0
        busy = {p for j in self.store.jobs(asset_id) if j["state"] in (QUEUED, RUNNING) for p in j["parents"].values()}
        for id in ids:
            if id in busy:
                raise GateError(f"{id} is used by a waiting job")
            if any(c["id"] not in ids for c in self.store.children(id)):
                raise GateError(f"{id} is still the source of another version")
        for id in ids:
            d = (self.cfg.repo / self.store.version(id)["dir"]).resolve()
            if d.is_relative_to(root) and d != root:
                shutil.rmtree(d, ignore_errors=True)
            self.store.delete_version(id)
            freed += allowed[id]
        self.write_state(asset_id)
        return freed

    # --- what the world sees
    @staticmethod
    def _open_verdicts(versions: list[dict]) -> list[str]:
        """What still needs the owner: the newest usable version of every stage that has no approved one. Older tries do not count."""
        done, out = set(), []
        for v in versions:  # newest first
            if v["stale"] or v["stage"] in done:
                continue
            done.add(v["stage"])
            approved = any(o["stage"] == v["stage"] and o["status"] == APPROVED and not o["stale"] for o in versions)
            if v["status"] == REVIEW and not approved:
                out.append(v["id"])
        return out

    def describe(self, asset_id: str) -> dict:
        a = self.store.asset(asset_id)
        if not a:
            raise LookupError(f"no asset {asset_id}")
        versions = [{**v, **self.store.standing(v)} for v in self.store.versions(asset_id)]
        jobs = self.store.jobs(asset_id, 60)
        recipes = {s: dict(zip(("settings", "from"), self.recipes.find(a, s))) for s in ("generate", "weapon")}
        return {**a, "state": lifecycle(versions, jobs), "route": kind_of(a).stages, "method": kind_of(a).method, "recipes": recipes, "versions": versions, "jobs": jobs, "folder": self.home(a).relative_to(self.cfg.repo).as_posix(),
                "bytes": sum(v["bytes"] for v in versions), "pending": self._open_verdicts(versions)}

    def write_state(self, asset_id: str) -> None:
        """factory/manifest.json: the current state of the asset, for people and scripts."""
        d = self.describe(asset_id)
        keep = ("id", "stage", "status", "stale", "provisional", "parents", "comment", "created", "decided", "dir")
        p = self.cfg.repo / d["folder"] / "manifest.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps({"asset": asset_id, "name": d["name"], "state": d["state"], "updated": now(), "profile": d["profile"],
                                   "versions": [{k: v[k] for k in keep} for v in d["versions"]]}, indent=2) + "\n")
        tmp.replace(p)


def lifecycle(versions: list[dict], jobs: list[dict]) -> str:
    """One word for where the asset stands."""
    active = next((j for j in jobs if j["state"] == RUNNING), None) or next((j for j in jobs if j["state"] == QUEUED), None)
    if active:
        return STAGES[active["stage"]].busy
    if jobs and jobs[0]["state"] in (FAILED, CANCELLED):
        return jobs[0]["state"].upper()
    live = [v for v in versions if not v["stale"] and v["status"] not in (REJECTED, CHANGES)]
    if any(v["stage"] == "export" and v["status"] == APPROVED and not v["provisional"] for v in live):
        return "COMPLETED"
    waiting = [v for v in live if v["status"] == REVIEW]
    if waiting:  # the earliest open gate is the one that blocks everything else
        return STAGES[min(waiting, key=lambda v: ORDER.index(v["stage"]))["stage"]].review
    return "CREATED"
