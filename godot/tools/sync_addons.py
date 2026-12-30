#!/usr/bin/env python3
"""Install the addons pinned in cohors.lock.json into godot/addons/ (which is not versioned).

  sync_addons.py                 install what the lock names; does nothing when already installed
  sync_addons.py --check         exit 1 unless the installed files are exactly the pinned ones
  sync_addons.py --update REF    repin the lock to a commit, tag or branch, then install it

COHORS_REPOSITORY overrides the repository of a git lock (a local clone or a mirror). The pinned tree
hashes still have to match, so an override can never install different content.

A lock with "source": "package" installs a release archive instead (see docs: Cohors dependency).
"""
import argparse
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
LOCK = PROJECT / "cohors.lock.json"
ADDONS = PROJECT / "addons"
STAMP = ADDONS / ".cohors-installed.json"
# Files Godot writes next to addon sources when it imports the project; they are not addon content.
GENERATED = (".import", ".uid")


def git(*args, cwd, **kwargs):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, **kwargs).stdout


def digest(directory: Path) -> str:
    """Hash of every addon file. Files the editor generates and the compiled native extension are left out."""
    total = hashlib.sha256()
    for path in sorted(p for p in directory.rglob("*") if p.is_file()):
        relative = path.relative_to(directory).as_posix()
        if path.suffix in GENERATED:
            continue
        # tools/build_native_cohors.py generates the extension manifest and libraries.
        if relative == "native/cohors_native.gdextension" or relative.startswith("native/bin/"):
            continue
        total.update(relative.encode() + b"\0")
        total.update(hashlib.sha256(path.read_bytes()).digest())
    return total.hexdigest()


def installed_problem(lock: dict) -> str:
    """Empty when the installed addons are the pinned ones, untouched; otherwise what is wrong."""
    if not STAMP.exists():
        return "addons are not installed"
    stamp = json.loads(STAMP.read_text())
    for name, expected in stamp["digests"].items():
        if not (ADDONS / name).is_dir():
            return f"addons/{name} is missing"
        if digest(ADDONS / name) != expected:
            return f"addons/{name} was modified locally"
    # Checked last, so repinning never discards local changes silently.
    if stamp["lock"] != lock:
        return "installed addons come from a different lock"
    return ""


def unpack_tar(data: bytes, target: Path) -> None:
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        archive.extractall(target, filter="data")


def fetch(lock: dict, ref: str, repo: Path) -> str:
    url = os.environ.get("COHORS_REPOSITORY", lock["repository"])
    git("init", "--quiet", cwd=repo)
    git("fetch", "--quiet", "--depth", "1", url, ref, cwd=repo)
    return git("rev-parse", "FETCH_HEAD^{commit}", cwd=repo, text=True).strip()


def stage_git(lock: dict, work: Path) -> dict:
    repo = work / "repo"
    repo.mkdir()
    fetch(lock, lock["commit"], repo)
    staged = {}
    for name, addon in lock["addons"].items():
        tree = git("rev-parse", f"{lock['commit']}:{addon['path']}", cwd=repo, text=True).strip()
        if tree != addon["tree"]:
            sys.exit(f"{name}: tree {tree} does not match the pinned {addon['tree']}")
        out = work / name
        out.mkdir()
        unpack_tar(git("archive", "--format=tar", tree, cwd=repo), out)
        staged[name] = out
    return staged


def stage_package(lock: dict, work: Path) -> dict:
    staged = {}
    for name, addon in lock["addons"].items():
        with urllib.request.urlopen(addon["url"]) as response:
            data = response.read()
        actual = hashlib.sha256(data).hexdigest()
        if actual != addon["sha256"]:
            sys.exit(f"{name}: sha256 {actual} does not match the pinned {addon['sha256']}")
        out = work / f"package-{name}"
        out.mkdir()
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            archive.extractall(out)  # zipfile drops absolute paths and ".." components
        staged[name] = out / addon["path"]
        if not staged[name].is_dir():
            sys.exit(f"{name}: the package has no {addon['path']}")
    return staged


def install(lock: dict) -> None:
    ADDONS.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        staged = stage_package(lock, work) if lock["source"] == "package" else stage_git(lock, work)
        STAMP.unlink(missing_ok=True)
        digests = {}
        for name, source in staged.items():
            shutil.rmtree(ADDONS / name, ignore_errors=True)
            shutil.copytree(source, ADDONS / name)
            digests[name] = digest(ADDONS / name)
        STAMP.write_text(json.dumps({"lock": lock, "digests": digests}, indent=2) + "\n")


def update(lock: dict, ref: str) -> None:
    if lock["source"] != "git":
        sys.exit("--update repins git locks; edit the url and sha256 of a package lock by hand")
    with tempfile.TemporaryDirectory() as temporary:
        repo = Path(temporary)
        lock["commit"] = fetch(lock, ref, repo)
        for addon in lock["addons"].values():
            addon["tree"] = git("rev-parse", f"{lock['commit']}:{addon['path']}", cwd=repo, text=True).strip()
    LOCK.write_text(json.dumps(lock, indent=2) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--update", metavar="REF")
    parser.add_argument("--force", action="store_true", help="replace addons that were modified locally")
    options = parser.parse_args()
    lock = json.loads(LOCK.read_text())
    if options.update:
        update(lock, options.update)
    problem = installed_problem(lock)
    if options.check:
        sys.exit(problem or 0)
    if not problem:
        print("Addons are up to date")
        return
    if "modified locally" in problem and not options.force:
        sys.exit(f"{problem}. Send framework changes to the Cohors repository, or pass --force to discard them.")
    install(lock)
    print(f"Installed {', '.join(lock['addons'])} from {lock.get('commit', 'package')}")


if __name__ == "__main__":
    main()
