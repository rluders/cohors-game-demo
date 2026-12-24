#!/usr/bin/env bash
# Everything that has to pass before a change to godot/ is done: addons, generated content, build, import, tests.
set -euo pipefail
cd "$(dirname "$0")/.."
godot="${GODOT:-godot}"

echo "== Addons match cohors.lock.json"
python3 tools/sync_addons.py --check
echo "== Content matches the design tables"
python3 tools/build_content.py --check
echo "== Build"
dotnet build AgeOfTheRift.csproj --nologo --verbosity quiet
echo "== Import"
log="$(mktemp)"
trap 'rm -f "$log"' EXIT
"$godot" --headless --path . --import >"$log" 2>&1 || { cat "$log"; exit 1; }
if grep -E '^(ERROR|SCRIPT ERROR|USER ERROR):' "$log"; then
	exit 1
fi
echo "== Tests"
GODOT="$godot" python3 tools/run_tests.py
