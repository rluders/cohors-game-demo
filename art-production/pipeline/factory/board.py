"""Client for the Review Board, the only place where verdicts are given. The factory submits and reads."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

AUTHOR = "asset factory"


class BoardError(RuntimeError):
    pass


class Board:
    def __init__(self, url: str):
        self.url = url.rstrip("/")

    def _call(self, path: str, body: dict | None = None) -> dict:
        req = urllib.request.Request(self.url + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            try:
                message = json.loads(e.read()).get("error", "")
            except ValueError:
                message = ""
            raise BoardError(f"the Review Board answered {e.code}: {message}") from None
        except (OSError, ValueError) as e:
            raise BoardError(f"no answer from the Review Board at {self.url}: {e}") from None

    def submit(self, item: dict) -> str:
        id = f"{item['asset_id'].upper()}|{item['slot']}|{item['path']}"
        try:
            return self._call("/api/items", {**item, "author": AUTHOR})["item"]["id"]
        except BoardError as e:
            if "already on the board" in str(e):
                return id
            raise

    def verdict(self, item: str) -> tuple[str, str]:
        """Status of an item and the newest reason of whoever may decide: the owner or the art critic."""
        d = self._call("/api/items/" + urllib.parse.quote(item, safe=""))
        said = next((h["comment"] for h in d["history"] if h.get("author") in ("owner", "art-critic") and h.get("verdict") != "comment" and h["comment"]), "")
        return d["item"]["status"], said
