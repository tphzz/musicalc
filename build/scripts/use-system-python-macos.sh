#!/usr/bin/env bash
set -euo pipefail

# The Python.org framework is available to runner services without shell profiles.
python="${1-/Library/Frameworks/Python.framework/Versions/Current/bin/python3}"
if [[ $# == 0 && ! -x "$python" ]]; then
  python="$(command -v python3 || true)"
fi
if [[ ! -x "$python" || "${python##*/}" != python3 ]]; then
  printf '%s\n' "Python is missing or not executable: $python. Provision 64-bit Python 3.10 or newer; see build/docs/README-APPLE.md#python-runtime." >&2
  exit 1
fi
if ! details="$("$python" -I -c 'import struct, sys; print(".".join(map(str, sys.version_info[:3])), struct.calcsize("P") * 8)')"; then
  printf '%s\n' "Python could not run: $python. Repair the installed runtime." >&2
  exit 1
fi
if [[ ! "$details" =~ ^3\.([0-9]+)\.[0-9]+\ 64$ ]] || (( 10#${BASH_REMATCH[1]} < 10 )); then
  printf '%s\n' "Expected 64-bit Python 3.10 or newer; found '$details' at $python." >&2
  exit 1
fi

python_dir="$(cd "$(dirname "$python")" && pwd)"
if [[ -n "${GITHUB_PATH:-}" ]]; then
  printf '%s\n' "$python_dir" >> "$GITHUB_PATH"
fi
printf '%s\n' "Using installed Python $details: $python"
