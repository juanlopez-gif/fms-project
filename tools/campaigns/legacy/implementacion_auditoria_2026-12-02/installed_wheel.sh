#!/usr/bin/env bash
set -eu
phase=$(cd "$(dirname "$0")" && pwd)
name=$1
dir="$phase/builds/$name"
tree="$dir/source"
python3.12 -m venv "$dir/venv"
py="$dir/venv/bin/python"
unset PYTHONPATH
export PIP_NO_INDEX=1 PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
"$py" -m pip install --require-hashes --find-links "$phase/wheels" -r "$tree/requirements.lock"
"$py" -m pip wheel --no-build-isolation --no-deps "$tree" -w "$dir/dist"
"$py" -m pip install --no-deps "$dir"/dist/*.whl
"$py" -m pip check
cd "$dir/external"
"$py" -I "$tree/tools/check_installed.py" "$tree" "$dir/smoke"
