#!/usr/bin/env python3
"""Runs the gdUnit4 suites, several at a time, each in its own headless Godot.

    tools/run_tests.py              every suite
    tools/run_tests.py combat ai    suites whose file name contains one of the words

Godot is taken from $GODOT, then from PATH. Import the project once before the first run.
"""

import argparse
import concurrent.futures
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
REPORTS = PROJECT / "reports"
TIMEOUT_SECONDS = 600
ERROR = re.compile(r"^\s*(SCRIPT ERROR|USER ERROR|ERROR):")
# The runner is started with a debugger address that nobody listens on, so script errors do not stop it.
EXPECTED = ("remote port number must be", "Remote Debugger: Unable to connect")


def run(godot: str, suite: Path) -> tuple[Path, int, str]:
    resource = "res://" + suite.relative_to(PROJECT).as_posix()
    # Verbose, because only then does Godot name the resources that are left at exit.
    command = [godot, "--headless", "--verbose", "--path", str(PROJECT), "-s", "-d", "--remote-debug", "tcp://127.0.0.1:0",
               "res://addons/gdUnit4/bin/GdUnitCmdTool.gd", "--add", resource, "--ignoreHeadlessMode", "-c",
               "-rd", f"res://reports/{suite.stem}"]
    try:
        result = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        return suite, 1, f"timed out after {TIMEOUT_SECONDS} s"
    return suite, result.returncode, re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", result.stdout + result.stderr)


def main() -> int:
    godot = os.environ.get("GODOT") or shutil.which("godot")
    if not godot:
        sys.exit("Godot not found: set GODOT to the Godot 4.8 .NET binary")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("words", nargs="*")
    parser.add_argument("--jobs", type=int, default=int(os.environ.get("TEST_JOBS", 0)),
                        help="suites at a time (or $TEST_JOBS); 1 on a computer that is busy with something else")
    options = parser.parse_args()
    words = options.words
    suites = [s for s in sorted((PROJECT / "tests").rglob("test_*.gd")) if not words or any(w in s.stem for w in words)]
    if not suites:
        sys.exit("no suite matches")
    REPORTS.mkdir(exist_ok=True)
    failed = 0
    jobs = options.jobs or max(1, min(8, (os.cpu_count() or 2) // 3))
    with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        for suite, code, output in pool.map(lambda s: run(godot, s), suites):
            (REPORTS / f"{suite.stem}.log").write_text(output)
            summary = re.search(r"Overall Summary:(.*)", output)
            errors = [line for line in output.splitlines() if ERROR.match(line) and not any(e in line for e in EXPECTED)]
            ran = summary is not None and not re.search(r"\b0 test cases", summary[1])
            passed = code == 0 and ran and not errors
            failed += not passed
            print(f"{'ok  ' if passed else 'FAIL'} {suite.stem}:{summary[1] if summary else ' no summary'}")
            if not passed:
                print("\n".join(sorted(set(errors))[:20]))
                print(f"     log: {REPORTS / (suite.stem + '.log')}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
