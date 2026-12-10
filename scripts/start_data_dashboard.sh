#!/usr/bin/env bash
# Activate the project environment first, or set RAED_PYTHON to its interpreter.
set -euo pipefail
task_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export PYTHONPATH="$task_root/src${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONIOENCODING=utf-8
cd -- "$task_root"
exec "${RAED_PYTHON:-python}" -u -m raed_agritrust.dashboard \
  --root "$task_root" --run-id rebuild-20261020-01-full --port 8767 "$@"
