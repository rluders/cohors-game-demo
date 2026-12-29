"""The animation library, and the providers that fill it.

A clip in the library is a folder with the file and clip.json (where it came from, its settings, its hash). A provider only
has to deliver such a file: blender/factory/retarget.py turns every clip into one of CrimsonSkeleton, so the later steps and
the game never see which provider it was.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
import threading
import time
from pathlib import Path
from typing import Protocol

from .config import Config
from .mcp import McpClient, McpError
from .store import now

# The last one is only for healers: nothing is made up for it when no clip is chosen.
SLOTS = ("idle", "move", "run", "attack", "hit", "death", "heal")
KEY = r"[a-z0-9]+(?:-[a-z0-9]+)*"
TYPES = (".fbx", ".glb", ".blend")
FBX = b"Kaydara FBX Binary"
TERMS = "Royalty free in games under Adobe's Mixamo terms; the raw file may not be passed on, so it stays out of Git."


class ProviderError(RuntimeError):
    """An outside service did not do what was asked. Nothing that already exists was changed."""


class Provider(Protocol):
    """What the library needs from an online source of clips."""

    id: str
    title: str

    def session(self) -> dict: ...
    def search(self, query: str) -> list[dict]: ...
    def fetch(self, id: str, query: str, settings: dict, target: Path) -> dict: ...


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "clip"


class Library:
    def __init__(self, cfg: Config):
        self.cfg, self.root = cfg, cfg.animations
        self.mixamo = Mixamo(cfg)
        self._writing = threading.Lock()

    # --- providers
    def online(self, id: str) -> "Mixamo":
        if id != self.mixamo.id:
            raise LookupError(f"no online provider {id}")
        if why := self.mixamo.unavailable():
            raise ProviderError(why)
        return self.mixamo

    def describe(self) -> dict:
        why = self.mixamo.unavailable()
        inbox = self.root / "incoming"
        return {
            "slots": SLOTS,
            "providers": [
                {"id": "local", "title": "Files of our own", "ready": True, "about": "Clips made or downloaded by hand, as .fbx, .glb or .blend."},
                {"id": "formula", "title": "Formulas", "ready": True, "about": "Placeholders that every unit gets where no clip is chosen."},
                {"id": "mixamo", "title": "Mixamo", "ready": not why, "about": why or "Searches and downloads through a browser with its own profile."}],
            "clips": self.clips(), "incoming_folder": inbox.relative_to(self.cfg.repo).as_posix(),
            "incoming": sorted(p.name for p in inbox.glob("*") if p.is_file() and p.suffix.lower() in TYPES) if inbox.is_dir() else [],
        }

    # --- clips
    def clips(self) -> list[dict]:
        out = []
        for p in sorted(self.root.glob("*/clip.json")):
            try:
                out.append(json.loads(p.read_text()))
            except (OSError, ValueError):
                continue
        return out

    def clip(self, key: str) -> dict:
        if not isinstance(key, str) or not re.fullmatch(KEY, key) or not (p := self.root / key / "clip.json").is_file():
            raise ValueError(f"no clip {key!r} in the animation library")
        return json.loads(p.read_text())

    def _keep(self, source: Path, title: str, provider: str, about: dict) -> dict:
        """Store a checked file under a new name. Clips are never overwritten: a version of a unit may stand on them."""
        with self._writing:
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            for c in self.clips():
                if c["sha256"] == digest:
                    return c
            key, n = slug(title), 1
            while (self.root / key).exists():
                n += 1
                key = f"{slug(title)}-{n}"
            work = Path(tempfile.mkdtemp(prefix=".new-", dir=self.root))
            try:
                name = "clip" + source.suffix.lower()
                shutil.copyfile(source, work / name)
                (work / name).chmod(0o444)
                record = {"id": key, "title": title, "provider": provider, "file": name, "sha256": digest, "added": now(), **about}
                (work / "clip.json").write_text(json.dumps(record, indent=2) + "\n")
                work.chmod(0o755)
                work.rename(self.root / key)
            except BaseException:
                shutil.rmtree(work, ignore_errors=True)
                raise
            return record

    def take(self, name: str, title: str | None = None) -> dict:
        """Take a file from the folder `incoming` into the library."""
        inbox = (self.root / "incoming").resolve()
        p = (inbox / name).resolve()
        if p.parent != inbox or not p.is_file() or p.suffix.lower() not in TYPES:
            raise ValueError(f"not an animation file in {inbox.name}: {name}")
        check_file(p)
        names = p.read_bytes()
        return self._keep(p, title or p.stem, "mixamo" if b"mixamorig" in names else "local",
                          {"source": {"by": "hand", "name": p.name}, **({"licence": "Assumed from its Mixamo bone names. " + TERMS} if b"mixamorig" in names else {})})

    def fetch(self, provider: Provider, id: str, title: str, query: str, settings: dict) -> dict:
        self.root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".fetch-", dir=self.root) as d:
            target = Path(d) / "clip.fbx"
            source = provider.fetch(id, query or title, settings, target)
            return self._keep(target, title, provider.id, {"source": source, "licence": TERMS})

    # --- clips on a unit
    def check(self, chosen) -> dict:
        """The clips that a unit shall use, checked and complete: {slot: {clip, in_place, mirror, trim, speed}}."""
        if not isinstance(chosen, dict):
            raise ValueError("clips must name a clip for each movement")
        out = {}
        for slot, c in chosen.items():
            if slot not in SLOTS:
                raise ValueError(f"{slot} is not one of {', '.join(SLOTS)}")
            if not isinstance(c, dict) or set(c) - {"clip", "in_place", "mirror", "trim", "speed"}:
                raise ValueError(f"{slot}: only clip, in_place, mirror, trim and speed can be set")
            self.clip(c.get("clip"))
            trim, speed = c.get("trim", [0, 100]), c.get("speed", 1)
            if not (isinstance(trim, list) and len(trim) == 2 and all(type(v) in (int, float) for v in trim) and 0 <= trim[0] <= trim[1] - 2 <= 98):
                raise ValueError(f"{slot}: trim must be two rising percentages from 0 to 100")
            if type(speed) not in (int, float) or not 0.25 <= speed <= 4:
                raise ValueError(f"{slot}: speed must be 0.25 to 4")
            flags = {k: c.get(k, d) for k, d in (("in_place", slot in ("idle", "move", "run")), ("mirror", False))}
            if not all(isinstance(v, bool) for v in flags.values()):
                raise ValueError(f"{slot}: in_place and mirror must be true or false")
            out[slot] = {"clip": c["clip"], **flags, "trim": trim, "speed": speed}
        return out

    def resolve(self, chosen: dict) -> dict:
        """The same with the file, for Blender. The file must still be the one that was added."""
        out = {}
        for slot, c in chosen.items():
            record = self.clip(c["clip"])
            p = self.root / record["id"] / record["file"]
            if hashlib.sha256(p.read_bytes()).hexdigest() != record["sha256"]:
                raise ValueError(f"the library file of {record['id']} was changed; add it again under a new name")
            out[slot] = {**c, "file": str(p), "title": record["title"], "provider": record["provider"]}
        return out


def check_file(p: Path) -> None:
    head = p.open("rb").read(32)
    good = {".fbx": head.startswith(FBX), ".glb": head.startswith(b"glTF"), ".blend": head.startswith((b"BLENDER", b"\x28\xb5\x2f\xfd"))}[p.suffix.lower()]
    if not good or p.stat().st_size < 1000:
        raise ValueError(f"{p.name} is not a complete {p.suffix[1:].upper()} file")


class Mixamo:
    """Mixamo through the community project V1xel/mixamo-mcp, which clicks through the website in its own browser profile.

    There is no public API behind this. The website can change on any day, and the server says "done" even when a control was
    not there. So every step is confirmed by reading the state of the page back. The checkout stays outside this repository:
    it has no licence that would allow us to include it.
    """

    id, title = "mixamo", "Mixamo"
    NEEDED = {"status", "list_animations", "select_animation", "set_param", "download_animation", "upload_character", "confirm_review", "close_upload_modal"}

    def __init__(self, cfg: Config, command: list[str] | None = None, pause: float = 1.5):
        self.cfg, self._command, self.pause = cfg, command, pause
        self._one = threading.Lock()  # one browser, one profile

    # --- readiness
    def unavailable(self) -> str | None:
        """Why Mixamo cannot be used now; None when it can be tried."""
        if not self.cfg.mixamo:
            return "Off. Adobe does not allow automated access without its permission. Download clips by hand, or see the Mixamo section of pipeline/README.md."
        if self._command:
            return None
        home = self.cfg.mixamo_home()
        if not (home / "mcp_server.py").is_file() or not self._python().is_file():
            return "Not installed: python3 art-production/pipeline/scripts/mixamo.py setup"
        return None

    def _python(self) -> Path:
        return self.cfg.mixamo_home() / ".venv/bin/python"

    # --- the browser
    def _browse(self, work, cancelled: threading.Event | None = None):
        """Run `work(client)` with a fresh server, which is always closed again."""
        if not self._one.acquire(timeout=2):
            raise ProviderError("Mixamo is busy with another request")
        client = None
        try:
            command = self._command or [str(self._python()), "mcp_server.py"]
            client = McpClient(command, self.cfg.mixamo_home() if not self._command else self.cfg.repo)
            if lost := self.NEEDED - set(client.open()):
                raise ProviderError(f"this version of mixamo-mcp has no {', '.join(sorted(lost))}; the tested one is named in scripts/mixamo.py")
            if self._state(client, tries=2).get("logged_in") != "True":
                raise ProviderError("not signed in to Adobe: uv run scripts/mixamo.py login (in art-production/pipeline)")
            return work(client)
        except McpError as e:
            raise ProviderError(f"Mixamo: {e}. Existing versions are untouched; the local rig and clips work without it.") from e
        except OSError as e:
            raise ProviderError(f"mixamo-mcp does not start: {e}") from e
        finally:
            if client:
                client.close()
            self._one.release()

    def _call(self, client: McpClient, tool: str, tries: int = 1, **arguments) -> str:
        """Call a tool; repeat only what can be repeated without harm."""
        for left in range(tries - 1, -1, -1):
            try:
                return client.call(tool, self.cfg.mixamo_timeout, **arguments)
            except McpError as e:
                if not left or "server stopped" in str(e):
                    raise
                time.sleep(self.pause)
        raise AssertionError

    def _state(self, client: McpClient, tries: int = 3) -> dict:
        lines = [l.strip().split(": ", 1) for l in self._call(client, "status", tries).splitlines()]
        return {l[0]: l[1] for l in lines if len(l) == 2}

    def _until(self, client: McpClient, good, what: str, seconds: float | None = None, cancelled=None) -> dict:
        end = time.monotonic() + (seconds or self.cfg.mixamo_timeout)
        while True:
            s = self._state(client)
            if good(s):
                return s
            if cancelled is not None and cancelled.is_set():
                raise ProviderError("cancelled")
            if time.monotonic() > end:
                raise ProviderError(f"Mixamo did not confirm: {what}. The page shows {s.get('screen', 'nothing known')}{', ' + s['message'] if s.get('message') else ''}.")
            time.sleep(self.pause)

    # --- what the factory asks for
    def session(self) -> dict:
        """Diagnostics: starts the browser, signs nobody in, changes nothing."""
        begun = time.monotonic()
        s = self._browse(lambda c: self._state(c))
        return {"signed_in": True, "screen": s.get("screen", ""), "character": s.get("character", ""), "seconds": round(time.monotonic() - begun, 1)}

    def search(self, query: str) -> list[dict]:
        return self._browse(lambda c: self._search(c, query))

    def _search(self, client: McpClient, query: str) -> list[dict]:
        if not re.fullmatch(r"[\w \-]{0,60}", query):
            raise ValueError("search with letters, digits and spaces only")
        for left in (2, 1, 0):  # the page may answer before its cards are drawn
            text = self._call(client, "list_animations", 2, query=query)
            found = [{"id": m[1], "title": m[2]} for m in re.finditer(r"^\[[* ]\] (\d+)\s+(.+)$", text, re.M)]
            if found or "(0 total)" in text and not left:
                return found
            time.sleep(self.pause)
        return []

    def fetch(self, id: str, query: str, settings: dict, target: Path) -> dict:
        """Download one clip without skin. Mirror, in place and trim are done in Blender, where the result can be checked."""
        overdrive = settings.get("overdrive")
        if set(settings) - {"overdrive"} or not (overdrive is None or type(overdrive) is int and 0 <= overdrive <= 100):
            raise ValueError("the only setting is overdrive, 0 to 100")
        if not id.isdigit():
            raise ValueError("a Mixamo clip has a number")

        def work(client):
            if not any(f["id"] == id for f in self._search(client, query)):
                raise ProviderError(f"Mixamo does not show clip {id} for the search “{query}”")
            if not self._call(client, "select_animation", 2, animation_id=id).startswith("Selected"):
                raise ProviderError(f"clip {id} could not be chosen")
            state = self._until(client, lambda s: f"(id={id})" in s.get("animation", ""), f"clip {id} is chosen")
            if overdrive is not None:
                self._call(client, "set_param", 2, name="overdrive", value=str(overdrive))
                state = self._until(client, lambda s: re.search(rf"'overdrive': {overdrive}\b", s.get("params", ""), re.I), f"overdrive is {overdrive}", 20)
            self._download(client, target, skin=False)
            return {"by": "mixamo-mcp", "id": id, "query": query, "character": state.get("character", ""), "params": state.get("params", ""), "settings": settings}
        return self._browse(work)

    def _download(self, client: McpClient, target: Path, skin: bool) -> None:
        self._call(client, "download_animation", output_path=str(target), format="fbx", skin=skin, fps=30)
        try:
            check_file(target)
        except (OSError, ValueError):
            raise ProviderError("Mixamo delivered no complete FBX file") from None

    def rig(self, plain: Path, target: Path, tell=lambda part, text: None, cancelled: threading.Event | None = None) -> None:
        """Upload the plain body, wait for the auto-rigger and download the rigged figure. The upload is never repeated by itself."""
        def work(client):
            tell(0.1, "uploading the plain body")
            answer = self._call(client, "upload_character", file_path=str(plain))
            if not answer.startswith("Upload started"):
                raise ProviderError(f"the upload was refused: {answer[:200]}")
            confirmed = 0
            end = time.monotonic() + 6 * self.cfg.mixamo_timeout
            while True:
                s = self._until(client, lambda s: s.get("state") in ("review", "markers", "error", "change_character") or s.get("screen") == "animations",
                                "the figure is rigged", max(1, end - time.monotonic()), cancelled)
                state = s.get("state")
                if s.get("screen") == "animations":
                    if not confirmed:
                        raise ProviderError("Mixamo closed the upload without a result")
                    break
                if state == "markers":
                    self._call(client, "close_upload_modal")
                    raise ProviderError("Mixamo wants its markers placed by hand, which mixamo-mcp cannot do. Upload the body with our skeleton instead, "
                                        "or rig it on mixamo.com and give the downloaded file here.")
                if state == "error" or confirmed >= 4:
                    raise ProviderError(f"Mixamo could not rig this body: {s.get('message', 'no reason given')}")
                confirmed += 1
                tell(0.5 + 0.1 * confirmed, "confirming the rig")
                self._call(client, "confirm_review")
                time.sleep(self.pause)
            tell(0.95, "downloading the rigged body")
            self._download(client, target, skin=True)
        self._browse(work, cancelled)
