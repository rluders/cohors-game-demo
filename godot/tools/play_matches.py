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


def play(number: int, arguments: list[str]) -> list[str]:
    command = [os.environ.get("GODOT", "godot"), "--headless", "--path", str(PROJECT), SCENE, "--", str(number), *arguments]
    output = subprocess.run(command, capture_output=True, text=True, timeout=3600)
    log = output.stdout + output.stderr
    rows = [line for line in log.splitlines() if line.startswith("|")]
    if output.returncode or len(rows) != 1 or "SCRIPT ERROR" in log:
        raise RuntimeError(f"match {number} failed:\n{log[-3000:]}")
    return rows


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
        for result in pool.map(lambda number: play(number, sys.argv[3:]), numbers):
            print(*result, sep="\n", flush=True)
            rows += result
    print(summary(rows))


if __name__ == "__main__":
    main()
