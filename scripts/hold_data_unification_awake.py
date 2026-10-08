"""Hold a temporary Windows system-awake request while one data worker runs.

No power plan, display setting, or user sleep action is changed. The thread
request is released on completion/worker exit and when this process ends.
API reference: https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-setthreadexecutionstate
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import time
from ctypes import wintypes
from datetime import datetime, timezone
from pathlib import Path

from measure_data_unification_resources import process_memory


def now():
    return datetime.now(timezone.utc).isoformat()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--pid", required=True, type=int)
    args = parser.parse_args()
    if os.name != "nt" or args.pid <= 0 or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{1,100}", args.run_id):
        raise ValueError("valid Windows worker and run ID required")
    root = args.root.resolve()
    interim = root / "data/interim/full-unification" / args.run_id
    lock = interim / "RUNNING.lock"
    if json.loads(lock.read_text(encoding="utf-8"))["pid"] != args.pid or process_memory(args.pid) is None:
        raise ValueError("run lock must identify a live worker")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.SetThreadExecutionState.argtypes = [wintypes.DWORD]
    kernel.SetThreadExecutionState.restype = wintypes.DWORD
    continuous, system_required = 0x80000000, 0x00000001
    result = {"worker_pid": args.pid, "helper_pid": os.getpid(), "started_at": now(),
              "scope": "temporary_thread_system_awake_request", "power_plan_changed": False,
              "display_required": False, "manual_user_sleep_respected": True, "released": False}
    destination = interim / ("awake-request-" + str(os.getpid()) + ".json")
    if not kernel.SetThreadExecutionState(continuous | system_required):
        raise OSError(ctypes.get_last_error(), "SetThreadExecutionState failed")
    try:
        destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(json.dumps(result), flush=True)
        completion = root / "data/processed/full-unification" / args.run_id / "COMPLETED"
        while not completion.exists() and lock.exists() and process_memory(args.pid) is not None:
            time.sleep(30)
        result["exit_reason"] = "completed" if completion.exists() else "worker_exit_or_lock_removed"
    finally:
        result["released"] = bool(kernel.SetThreadExecutionState(continuous))
        result["finished_at"] = now()
        destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
