#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
version=2.11.1
name="MiniZinc-$version-x86_64-linux-gnu.tar.gz"
sha=6112a15f42f69fbe1bb284348ae7f73a6b5f5c8aaafbabca7f3efe8017133e1c
[[ "$(uname -s)" == Linux && "$(uname -m)" == x86_64 ]] || { echo "Supply a native MiniZinc $version runtime on this platform." >&2; exit 2; }
mkdir -p "$ROOT/.build"
archive="${MZN_ARCHIVE:-$ROOT/.build/$name}"
if [[ ! -f "$archive" ]]; then
  [[ -z "${MZN_ARCHIVE:-}" ]] || { echo "Archive does not exist" >&2; exit 2; }
  curl --fail --location --retry 2 --connect-timeout 20 --continue-at - --max-time 240 \
    "https://github.com/MiniZinc/libminizinc/releases/download/$version/$name" -o "$archive.part"
  mv -- "$archive.part" "$archive"
fi
printf '%s  %s\n' "$sha" "$archive" | sha256sum -c
stage="$(mktemp -d "$ROOT/.build/unpack.XXXXXX")"
trap 'rm -rf -- "$stage"' EXIT
tar -xzf "$archive" -C "$stage" --strip-components=1
"$stage/bin/minizinc" --version | grep -F "version $version"
if [[ -e "$ROOT/.build/runtime" ]]; then
  echo "Runtime already exists; verify its version instead of overwriting."
  "$ROOT/.build/runtime/bin/minizinc" --version | grep -F "version $version"
else
  mv "$stage" "$ROOT/.build/runtime"
fi
