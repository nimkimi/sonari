#!/bin/sh
# The repo's gate runner. Runs in the sandbox.
#   1. No code raises, focuses or scripts a window.
#   2. Lane A green on the working tree.
#   3. Red probe: each new or changed core test file, overlaid alone on <base>,
#      must fail (a compile error counts as red).
# The mutation pass is the reviewer's hand pass, not this script.
# Usage: scripts/gates.sh <base>
set -eu
BASE=${1:?usage: scripts/gates.sh <base>}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
FAIL=0

echo "== window ban"
if grep -rnE 'activate\(|NSAppleScript|osascript|AXUIElement|NSWorkspace\.shared\.open' Sources/; then
  echo "FAIL: window code is forbidden: the lines above"; FAIL=1
else echo "ok"; fi

echo "== lane A"
if scripts/test-core.sh > "${TMPDIR:-/tmp}/sonari-gates-laneA.txt" 2>&1; then
  grep -E "Test run with" "${TMPDIR:-/tmp}/sonari-gates-laneA.txt"
else
  grep -E "error:|✘" "${TMPDIR:-/tmp}/sonari-gates-laneA.txt" | head -20; echo "FAIL: lane A"; FAIL=1
fi

echo "== red probe vs $BASE"
CHANGED=$(git diff --name-only --diff-filter=AM "$BASE" -- Tests/SonariCoreTests | grep '\.swift$' || true)
[ -z "$CHANGED" ] && echo "no changed core tests"
for f in $CHANGED; do
  W=$(mktemp -d "${TMPDIR:-/tmp}/sonari-red.XXXXXX")
  git archive "$BASE" | tar -x -C "$W"
  mkdir -p "$W/Tests/SonariCoreTests" "$W/scripts"
  cp "$f" "$W/$f"
  cp scripts/entry.swift "$W/scripts/entry.swift"
  if scripts/test-core.sh "$W" > "$W/log" 2>&1; then
    echo "FAIL: $f passes on $BASE (it proves nothing)"; FAIL=1
  else
    if grep -q "error:" "$W/log"; then echo "red (compile): $f"; else echo "red: $f"; fi
  fi
  rm -rf "$W"
done

[ $FAIL = 0 ] && echo "gates: PASS" || { echo "gates: FAIL"; exit 1; }
