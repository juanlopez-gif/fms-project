#!/usr/bin/env bash
set -eu
phase=$(cd "$(dirname "$0")" && pwd)
name=$1
b="$phase/builds/$name"
exec 9>"$b/build.lock"
flock -x 9
if test -f "$b/wheel.json"; then exit 0; fi
umask 022
unset PYTHONPATH
export PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONDONTWRITEBYTECODE=1 SOURCE_DATE_EPOCH=946684800
python3.12 -m venv "$b/venv"
py="$b/venv/bin/python"
"$py" -m pip install --require-hashes --find-links "$phase/wheels" -r "$b/source/requirements.lock"
"$py" -m pip wheel --no-build-isolation --no-deps "$b/source" -w "$b/dist"
"$py" -m pip install --no-deps "$b"/dist/*.whl
"$py" -m pip check
(cd "$b/external" && "$py" -I -m fms.cli snapshot)
