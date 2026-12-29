"""A small client for one MCP server that runs as a child process and speaks JSON-RPC over its standard input and output.

Written out instead of using the SDK, because this service must survive a server that hangs: every call has a deadline, and
closing kills the whole process group, the browser included.
"""
from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
import time
from pathlib import Path

from .blender import stop

PROTOCOL = "2025-06-18"


class McpError(RuntimeError):
    pass


class McpClient:
    def __init__(self, command: list[str], cwd: Path, log=lambda text: None):
        keep = ("PATH", "HOME", "LANG", "DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "XDG_RUNTIME_DIR", "XDG_CACHE_HOME", "PLAYWRIGHT_BROWSERS_PATH")
        self._p = subprocess.Popen(command, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace",
                                   env={k: os.environ[k] for k in keep if k in os.environ}, start_new_session=True)
        self._answers: queue.Queue = queue.Queue()
        self._id, self._last = 0, ""
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._errors, args=(log,), daemon=True).start()

    def _read(self) -> None:
        for line in self._p.stdout:
            try:
                self._answers.put(json.loads(line))
            except ValueError:
                pass  # a stray print of the server
        self._answers.put(None)

    def _errors(self, log) -> None:
        for line in self._p.stderr:
            if line.strip():
                self._last = line.strip()[:300]
                log(self._last)

    def _send(self, message: dict) -> None:
        try:
            self._p.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
            self._p.stdin.flush()
        except (BrokenPipeError, OSError, ValueError):
            raise McpError(f"the server stopped: {self._last or 'no message'}") from None

    def _ask(self, method: str, params: dict, timeout: float) -> dict:
        self._id += 1
        self._send({"id": self._id, "method": method, "params": params})
        end = time.monotonic() + timeout
        while True:
            try:
                m = self._answers.get(timeout=max(0.01, end - time.monotonic()))
            except queue.Empty:
                raise McpError(f"no answer to {params.get('name', method)} within {timeout:.0f} s") from None
            if m is None:
                self._answers.put(None)  # for the next one who asks
                raise McpError(f"the server stopped: {self._last or 'no message'}")
            if m.get("id") != self._id or "method" in m:
                continue  # a notification, or the late answer to a call that was given up
            if "error" in m:
                raise McpError(str(m["error"].get("message", m["error"]))[:400])
            return m["result"]

    def open(self, timeout: float = 30) -> list[str]:
        """Shake hands. Returns the names of the tools."""
        self._ask("initialize", {"protocolVersion": PROTOCOL, "capabilities": {}, "clientInfo": {"name": "asset-factory", "version": "1"}}, timeout)
        self._send({"method": "notifications/initialized"})
        return [t["name"] for t in self._ask("tools/list", {}, timeout)["tools"]]

    def call(self, tool: str, timeout: float, **arguments) -> str:
        r = self._ask("tools/call", {"name": tool, "arguments": arguments}, timeout)
        text = "\n".join(c.get("text", "") for c in r.get("content", []) if c.get("type") == "text")
        if r.get("isError"):
            raise McpError(text[:400] or f"{tool} failed")
        return text

    def close(self) -> None:
        if self._p.poll() is None:
            stop(self._p)
        for pipe in (self._p.stdin, self._p.stdout, self._p.stderr):
            try:
                pipe.close()
            except (OSError, ValueError):
                pass
