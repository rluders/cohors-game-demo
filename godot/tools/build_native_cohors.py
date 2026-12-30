#!/usr/bin/env python3
"""Build the pinned Cohors native GDExtension (C++ kernels) into godot/addons/cohors/native/.

The addon installed by sync_addons.py contains the C# sources and GDScript, but not the compiled
native library. The C# backends default to Auto (native when the extension is loaded, managed
otherwise), so release builds compile this extension from the exact commit pinned in cohors.lock.json
to use the C++ kernels. No binaries are committed: everything lands in the gitignored addon folder.

Usage:
  build_native_cohors.py                 build debug + release libraries for the current platform
  build_native_cohors.py --check         exit 1 unless the current platform's libraries are present

COHORS_NATIVE_BUILD_DIR overrides the build/cache directory (default: godot/.godot/native-build).
"""
import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
LOCK = PROJECT / "cohors.lock.json"
DEST = PROJECT / "addons" / "cohors" / "native"
BUILD = Path(os.environ.get("COHORS_NATIVE_BUILD_DIR", PROJECT / ".godot" / "native-build")).resolve()


def run(*args: str, cwd: Path | None = None) -> None:
    print("+", " ".join(str(a) for a in args), flush=True)
    subprocess.run([str(a) for a in args], cwd=cwd, check=True)


def git(*args: str, cwd: Path) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def expected_libraries() -> list[str]:
    system = platform.system()
    if system == "Windows":
        return [
            "libcohors_native.windows.template_debug.x86_64.dll",
            "libcohors_native.windows.template_release.x86_64.dll",
        ]
    if system == "Darwin":
        return [
            "libcohors_native.macos.template_debug.dylib",
            "libcohors_native.macos.template_release.dylib",
        ]
    if system == "Linux":
        return [
            "libcohors_native.linux.template_debug.x86_64.so",
            "libcohors_native.linux.template_release.x86_64.so",
        ]
    sys.exit(f"unsupported platform: {system}")


def is_built() -> bool:
    return (DEST / "cohors_native.gdextension").is_file() and all(
        (DEST / "bin" / name).is_file() for name in expected_libraries()
    )


def checkout_source(lock: dict) -> Path:
    source = BUILD / "cohors-src"
    source.mkdir(parents=True, exist_ok=True)
    commit = lock["commit"]
    if (source / ".git").exists():
        fetched = git("rev-parse", "FETCH_HEAD^{commit}", cwd=source)
        if fetched == commit and (source / "native" / "CMakeLists.txt").is_file():
            return source
        shutil.rmtree(source)
        source.mkdir(parents=True)
    git("init", "--quiet", cwd=source)
    git("fetch", "--quiet", "--depth", "1", lock["repository"], commit, cwd=source)
    actual = git("rev-parse", "FETCH_HEAD^{commit}", cwd=source)
    if actual != commit:
        sys.exit(f"pinned commit mismatch: {actual} != {commit}")
    git("checkout", "--quiet", "FETCH_HEAD", cwd=source)
    return source


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args()
    if options.check:
        sys.exit(0 if is_built() else "native Cohors extension is not built")
    if is_built():
        print("Native Cohors extension is up to date")
        return

    lock = json.loads(LOCK.read_text())
    if lock.get("source") != "git":
        sys.exit("native extension build requires a git cohors.lock.json")
    source = checkout_source(lock)
    BUILD.mkdir(parents=True, exist_ok=True)
    DEST.mkdir(parents=True, exist_ok=True)

    cmake_args = [
        "-DCMAKE_BUILD_TYPE=Release",
        f"-DCOHORS_GODOT_PROJECT={PROJECT}",
        "-DCOHORS_BUILD_TESTS=OFF",
    ]
    if platform.system() == "Darwin":
        # Match the arm64 macOS export preset; .gdextension has no arch suffix.
        cmake_args.append("-DCMAKE_OSX_ARCHITECTURES=arm64")

    for target in ("template_debug", "template_release"):
        build_dir = BUILD / target
        run(
            "cmake",
            "-S",
            source / "native",
            "-B",
            build_dir,
            *cmake_args,
            f"-DGODOTCPP_TARGET={target}",
        )
        run("cmake", "--build", build_dir, "--config", "Release", "--parallel", "3")

    # godot-cpp appends the macOS architecture to the library suffix; .gdextension uses plain
    # macos.template_<target>.dylib. Normalize the name like the framework's release workflow.
    for lib in sorted((DEST / "bin").glob("*macos.template_*.dylib")):
        for suffix in (".universal.dylib", ".arm64.dylib"):
            if lib.name.endswith(suffix):
                renamed = lib.with_name(lib.name[: -len(suffix)] + ".dylib")
                lib.replace(renamed)
                print(f"Renamed {lib.name} -> {renamed.name}")

    missing = [name for name in expected_libraries() if not (DEST / "bin" / name).is_file()]
    if missing or not (DEST / "cohors_native.gdextension").is_file():
        sys.exit(f"native extension build did not produce: {', '.join(missing)}")
    print(f"Built native Cohors extension from {lock['commit'][:7]} into {DEST}")


if __name__ == "__main__":
    main()
