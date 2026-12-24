#!/usr/bin/env python3
"""Installs the free effect packs listed in vfx.lock.json. The game runs without them, with simpler effects.

Their licenses allow use in a game but not redistribution, so Git ignores them and everyone downloads their own copy
from the Godot Asset Store. Only the scenes the game uses, and the files those need, are kept.

  sync_vfx.py           install what is missing or changed in the lock
  sync_vfx.py --check   only report whether the packs are installed (exit 1 when not)
"""
import argparse
import hashlib
import io
import json
import re
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "vfx.lock.json"
STAMP = ".vfx-pack.json"
TEXT = {".tscn", ".tres", ".gd", ".gdshader", ".gdshaderinc"}
REFERENCE = re.compile(rb'res://([^"\r\n]+)|#include\s+"(?!res://)([^"]+)"')
MAX_BYTES = 100 * 1024 * 1024


def is_installed(pack: dict) -> bool:
    stamp = ROOT / pack["folder"] / STAMP
    return stamp.is_file() and json.loads(stamp.read_text()) == pack


def download(name: str, pack: dict) -> zipfile.ZipFile:
    request = urllib.request.Request(pack["url"], headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=120) as response:
        data = response.read(MAX_BYTES + 1)
    if hashlib.sha256(data).hexdigest() != pack["sha256"]:
        sys.exit(f"{name}: the download is not the file in the lock. See {pack['page']}")
    return zipfile.ZipFile(io.BytesIO(data))


def needed_files(archive: zipfile.ZipFile, pack: dict) -> set[str]:
    """The scenes, everything they refer to, and the license."""
    names = set(archive.namelist())
    found = {pack["license"]}
    open_files = list(pack["scenes"])
    while open_files:
        name = open_files.pop()
        if name in found or name not in names or name.endswith("/"):
            continue
        found.add(name)
        if PurePosixPath(name).suffix in TEXT:
            content = archive.read(name)
            for absolute, relative in REFERENCE.findall(content):
                open_files.append(absolute.decode() if absolute else str(PurePosixPath(name).parent / relative.decode()))
            # Scripts refer to each other by class name.
            for script in names:
                if script.endswith(".gd") and script.startswith(pack["folder"]) and script not in found:
                    match = re.search(rb"^class_name (\w+)", archive.read(script), re.M)
                    if match and re.search(rb"\b" + match[1] + rb"\b", content):
                        open_files.append(script)
    missing = [scene for scene in pack["scenes"] if scene not in found]
    if missing:
        sys.exit(f"The pack has no {missing}")
    # Godot's import settings and ids belong to their file.
    return found | {name + extra for name in found for extra in (".import", ".uid") if name + extra in names}


def install(name: str, pack: dict) -> None:
    folder = (ROOT / pack["folder"]).resolve()
    archive = download(name, pack)
    files = needed_files(archive, pack)
    for file in files:
        if not (ROOT / file).resolve().is_relative_to(folder):
            sys.exit(f"{name}: {file} is outside {pack['folder']}")
    shutil.rmtree(folder, ignore_errors=True)
    for file in files:
        target = ROOT / file
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(archive.read(file))
    (folder / STAMP).write_text(json.dumps(pack, indent=2) + "\n")
    size = sum(path.stat().st_size for path in folder.rglob("*") if path.is_file())
    print(f"Installed {name}: {len(files)} files, {size / 1e6:.1f} MB. License: {pack['license']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args()
    packs = json.loads(LOCK.read_text())["packs"]
    missing = {name: pack for name, pack in packs.items() if not is_installed(pack)}
    if options.check:
        sys.exit(f"Not installed: {', '.join(missing)}. Run tools/sync_vfx.py" if missing else 0)
    for name, pack in missing.items():
        install(name, pack)
    if not missing:
        print("Effect packs are up to date")


if __name__ == "__main__":
    main()
