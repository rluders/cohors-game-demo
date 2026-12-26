#!/usr/bin/env python3
"""Plays a series of matches between two computer players and counts who won.

    GODOT=/path/to/godot python3 tools/play_matches.py <first> <last> [arguments of bench_balance ...]
    python3 tools/play_matches.py --sum <file> ...

MATCH_JOBS sets how many run at once (default 1: every match keeps a processor core busy). The import must be clean.
"""
import collections
import concurrent.futures
import os
import pathlib
import subprocess
import sys

PROJECT = pathlib.Path(__file__).resolve().parent.parent
SCENE = "res://tests/benchmarks/bench_balance.tscn"


def play(number: int, arguments: list[str]) -> tuple[list[str], str]:
    """The result row of a match, and what went wrong. A match that ended counts, even if Godot failed to close after it."""
    command = [os.environ.get("GODOT", "godot"), "--headless", "--path", str(PROJECT), SCENE, "--", str(number), *arguments]
    output = subprocess.run(command, capture_output=True, text=True, timeout=3600)
    lines = (output.stdout + output.stderr).splitlines()
    rows = [line for line in lines if line.startswith("|")]
    problems = [line for line in lines if "SCRIPT ERROR" in line or "FATAL" in line or "crash" in line.lower()]
    if output.returncode == 0 and len(rows) == 1 and not problems:
        return rows, ""
    if len(rows) != 1 or any("SCRIPT ERROR" in line for line in problems):
        rows = []
    text = "\n".join(problems[:20] or lines[-20:])
    return rows, f"match {number}: exit code {output.returncode}, {'counted' if rows else 'NOT counted'}\n{text}"


def summary(rows: list[str]) -> str:
    cells = [[cell.strip() for cell in row.strip("|").split("|")] for row in rows]
    winners = collections.Counter(row[1] for row in cells)
    minutes = [int(row[3].split(":")[0]) + int(row[3].split(":")[1]) / 60 for row in cells]
    wins = ", ".join(f"{name} {count}" for name, count in sorted(winners.items()))
    return f"{len(rows)} matches: {wins}; {sum(minutes) / len(rows):.1f} minutes on average"


def main() -> None:
    if sys.argv[1] == "--sum":
        rows = [line for path in sys.argv[2:] for line in pathlib.Path(path).read_text().splitlines() if line.startswith("|")]
        print(summary(rows) if rows else "no matches")
        return
    numbers = range(int(sys.argv[1]), int(sys.argv[2]) + 1)
    rows = []
    with concurrent.futures.ThreadPoolExecutor(int(os.environ.get("MATCH_JOBS", "1"))) as pool:
        for result, problem in pool.map(lambda number: play(number, sys.argv[3:]), numbers):
            print(*result, sep="\n", end="\n" if result else "", flush=True)
            rows += result
            if problem:
                print(problem, file=sys.stderr, flush=True)
    print(summary(rows) if rows else "no matches")
    if len(rows) < len(numbers):
        sys.exit(f"{len(numbers) - len(rows)} matches are missing")


if __name__ == "__main__":
    main()
