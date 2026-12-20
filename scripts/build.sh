#!/bin/sh
# Builds the binary by direct swiftc (works in the sandbox, unlike swift build).
# Usage: scripts/build.sh [out]   (default: $TMPDIR/sonari-build/sonari)
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=${1:-${TMPDIR:-/tmp}/sonari-build/sonari}
B=$(dirname "$OUT")
mkdir -p "$B"
swiftc -swift-version 6 -O -module-cache-path "$B/mc" -module-name SonariCore -parse-as-library \
  -emit-module -emit-module-path "$B/SonariCore.swiftmodule" -emit-library -static -o "$B/libSonariCore.a" \
  "$ROOT"/Sources/SonariCore/*.swift
swiftc -swift-version 6 -O -module-cache-path "$B/mc" -module-name sonari -I "$B" "$B/libSonariCore.a" \
  "$ROOT"/Sources/sonari/*.swift -o "$OUT"
echo "$OUT"
