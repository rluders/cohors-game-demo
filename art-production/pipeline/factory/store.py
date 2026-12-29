"""SQLite store: assets, versions (what a stage produced) and jobs (attempts to produce one).

Whether a version is provisional or stale is never stored: it follows from the verdicts on its ancestors.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

REVIEW, APPROVED, CHANGES, REJECTED = "to_review", "approved", "changes_requested", "rejected"
VERDICTS = (REVIEW, APPROVED, CHANGES, REJECTED)
QUEUED, RUNNING, DONE, FAILED, CANCELLED = "queued", "running", "done", "failed", "cancelled"
_JSON = {"profile", "parents", "params", "report", "prompts", "peaks", "files"}

SCHEMA = """
PRAGMA journal_mode = WAL;
CREATE TABLE IF NOT EXISTS assets (
  id TEXT PRIMARY KEY, category TEXT NOT NULL, name TEXT NOT NULL, profile TEXT NOT NULL,
  run_ahead INTEGER NOT NULL DEFAULT 0, auto_advance INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS versions (
  id TEXT PRIMARY KEY, asset TEXT NOT NULL REFERENCES assets(id), stage TEXT NOT NULL, n INTEGER NOT NULL,
  dir TEXT NOT NULL, files TEXT NOT NULL, status TEXT NOT NULL, parents TEXT NOT NULL, params TEXT NOT NULL,
  report TEXT NOT NULL, item TEXT, comment TEXT NOT NULL DEFAULT '', job INTEGER, bytes INTEGER NOT NULL DEFAULT 0,
  created TEXT NOT NULL, decided TEXT, UNIQUE (asset, stage, n));
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, asset TEXT NOT NULL, stage TEXT NOT NULL, state TEXT NOT NULL,
  parents TEXT NOT NULL, params TEXT NOT NULL, prompts TEXT NOT NULL DEFAULT '{}', progress REAL NOT NULL DEFAULT 0,
  message TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '', version TEXT, until TEXT,
  attempt INTEGER NOT NULL DEFAULT 1, retry_of INTEGER, peaks TEXT NOT NULL DEFAULT '{}',
  created TEXT NOT NULL, started TEXT, finished TEXT);
CREATE INDEX IF NOT EXISTS jobs_state ON jobs(state);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _row(r: sqlite3.Row | None) -> dict | None:
    if r is None:
        return None
    return {k: json.loads(r[k]) if k in _JSON else r[k] for k in r.keys()}


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        self._db.executescript(SCHEMA)
        self.changed = threading.Condition()
        self.revision = 0

    def _run(self, sql: str, *args) -> list[dict]:
        with self._lock:
            return [_row(r) for r in self._db.execute(sql, args).fetchall()]

    def touch(self) -> None:
        """Announce a change that is not in this database."""
        with self.changed:
            self.revision += 1
            self.changed.notify_all()

    def _write(self, sql: str, *args) -> int:
        with self._lock:
            cur = self._db.execute(sql, args)
        self.touch()
        return cur.lastrowid or 0

    def _update(self, table: str, key, values: dict) -> None:
        cols = ", ".join(f"{k} = ?" for k in values)  # keys come from our own code only
        self._write(f"UPDATE {table} SET {cols} WHERE id = ?",
                    *[json.dumps(v) if k in _JSON else v for k, v in values.items()], key)

    # assets
    def add_asset(self, id: str, category: str, name: str, profile: dict, run_ahead=False, auto_advance=False) -> dict:
        self._write("INSERT INTO assets VALUES (?, ?, ?, ?, ?, ?, ?)", id, category, name, json.dumps(profile),
                    int(run_ahead), int(auto_advance), now())
        return self.asset(id)

    def asset(self, id: str) -> dict | None:
        return next(iter(self._run("SELECT * FROM assets WHERE id = ?", id)), None)

    def assets(self) -> list[dict]:
        return self._run("SELECT * FROM assets ORDER BY id")

    def update_asset(self, id: str, **values) -> None:
        self._update("assets", id, values)

    # versions
    def add_version(self, asset: str, stage: str, n: int, dir: str, files: dict, parents: dict, params: dict,
                    report: dict, job: int | None, size: int) -> dict:
        id = version_id(asset, stage, n)
        self._write("INSERT INTO versions (id, asset, stage, n, dir, files, status, parents, params, report, job, bytes, created)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", id, asset, stage, n, dir, json.dumps(files), REVIEW,
                    json.dumps(parents), json.dumps(params), json.dumps(report), job, size, now())
        return self.version(id)

    def next_n(self, asset: str, stage: str) -> int:
        with self._lock:
            r = self._db.execute("SELECT MAX(n) FROM versions WHERE asset = ? AND stage = ?", (asset, stage)).fetchone()
        return (r[0] or 0) + 1

    def version(self, id: str | None) -> dict | None:
        found = self._run("SELECT * FROM versions WHERE id = ?", id) if id else []
        return found[0] if found else None

    def version_of_item(self, item: str) -> dict | None:
        return next(iter(self._run("SELECT * FROM versions WHERE item = ?", item)), None)

    def versions(self, asset: str, stage: str | None = None) -> list[dict]:
        if stage:
            return self._run("SELECT * FROM versions WHERE asset = ? AND stage = ? ORDER BY n DESC", asset, stage)
        return self._run("SELECT * FROM versions WHERE asset = ? ORDER BY created DESC, n DESC", asset)

    def update_version(self, id: str, **values) -> None:
        self._update("versions", id, values)

    def delete_version(self, id: str) -> None:
        self._write("DELETE FROM versions WHERE id = ?", id)

    # lineage
    def ancestors(self, version: dict) -> dict[str, dict]:
        """Every version this one was made from, by stage."""
        out, stack = {}, list(version["parents"].values())
        while stack:
            v = self.version(stack.pop())
            if v and v["stage"] not in out:
                out[v["stage"]] = v
                stack += v["parents"].values()
        return out

    def children(self, id: str) -> list[dict]:
        v = self.version(id)
        return [c for c in self.versions(v["asset"]) if id in c["parents"].values()] if v else []

    def standing(self, version: dict) -> dict:
        """`stale`: made from something refused, or from a candidate while another one was chosen. `provisional`: made
        from something not approved yet."""
        up = self.ancestors(version).values()
        stages = {a["stage"] for a in up if a["status"] == REVIEW}
        # An approved version that is out of date itself is no choice. Ancestors are in earlier stages, so this ends.
        chosen = {v["stage"] for v in (self.versions(version["asset"]) if stages else [])
                  if v["stage"] in stages and v["status"] == APPROVED and not self.standing(v)["stale"]}
        stale = [a["id"] for a in up if a["status"] in (REJECTED, CHANGES) or (a["status"] == REVIEW and a["stage"] in chosen)]
        return {"stale": bool(stale), "stale_because": stale,
                "provisional": any(a["status"] != APPROVED for a in up), "waiting_for": [a["id"] for a in up if a["status"] != APPROVED]}

    # jobs
    def add_job(self, asset: str, stage: str, parents: dict, params: dict, until: str | None = None, *, attempt=1,
                retry_of: int | None = None) -> dict:
        id = self._write("INSERT INTO jobs (asset, stage, state, parents, params, until, attempt, retry_of, created)"
                         " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", asset, stage, QUEUED, json.dumps(parents), json.dumps(params),
                         until, attempt, retry_of, now())
        return self.job(id)

    def job(self, id: int) -> dict | None:
        return next(iter(self._run("SELECT * FROM jobs WHERE id = ?", id)), None)

    def jobs(self, asset: str | None = None, limit: int = 100) -> list[dict]:
        if asset:
            return self._run("SELECT * FROM jobs WHERE asset = ? ORDER BY id DESC LIMIT ?", asset, limit)
        return self._run("SELECT * FROM jobs ORDER BY id DESC LIMIT ?", limit)

    def next_queued(self) -> dict | None:
        return next(iter(self._run("SELECT * FROM jobs WHERE state = 'queued' ORDER BY id LIMIT 1")), None)

    def update_job(self, id: int, **values) -> None:
        self._update("jobs", id, values)

    def requeue_interrupted(self) -> list[int]:
        """Jobs that were running when the service stopped. They keep their prompt ids, so finished work is found again."""
        ids = [j["id"] for j in self._run("SELECT * FROM jobs WHERE state = 'running'")]
        for id in ids:
            self.update_job(id, state=QUEUED, message="resuming after a service restart")
        return ids

    def wait_change(self, revision: int, timeout: float) -> int:
        end = time.monotonic() + timeout
        with self.changed:
            while self.revision == revision and (left := end - time.monotonic()) > 0:
                self.changed.wait(left)
            return self.revision


def version_id(asset: str, stage: str, n: int) -> str:
    return f"{asset}/{stage}/v{n:03}"
