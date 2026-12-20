#!/bin/sh
# Lane A: all of SonariCore, by direct swiftc (works in the sandbox; SwiftPM does not).
# Usage: scripts/test-core.sh [repo-root]   (default: this script's repo)
set -eu
ROOT=${1:-$(cd "$(dirname "$0")/.." && pwd)}
B="${TMPDIR:-/tmp}/sonari-core-$(printf %s "$ROOT" | cksum | cut -d' ' -f1)"
CLT=/Library/Developer/CommandLineTools
FW=$CLT/Library/Developer/Frameworks
PL=$CLT/usr/lib/swift/host/plugins/testing
mkdir -p "$B"
rm -f "$B/tests"
swiftc -swift-version 6 -module-cache-path "$B/mc" -enable-testing -parse-as-library -module-name SonariCore \
  -emit-module -emit-module-path "$B/SonariCore.swiftmodule" -emit-library -o "$B/libSonariCore.dylib" \
  "$ROOT"/Sources/SonariCore/*.swift
swiftc -swift-version 6 -module-cache-path "$B/mc" -parse-as-library -I "$B" -L "$B" -lSonariCore -F "$FW" -plugin-path "$PL" \
  -Xlinker -rpath -Xlinker "$FW" -Xlinker -rpath -Xlinker "$B" -Xlinker -rpath -Xlinker "$CLT/Library/Developer/usr/lib" \
  "$ROOT"/Tests/SonariCoreTests/*.swift "$ROOT/scripts/entry.swift" -o "$B/tests"
cd "$ROOT" && "$B/tests"
