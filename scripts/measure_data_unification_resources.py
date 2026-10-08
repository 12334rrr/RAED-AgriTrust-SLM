"""Sample a local data run's storage and Windows process memory, read-only.

Logical file bytes sampled at an interval are not an exact allocation high
water mark. This observer changes neither data nor processing configuration.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import shutil
import sqlite3
import time
from ctypes import wintypes
from datetime import datetime, timezone
from pathlib import Path


def process_memory(pid):
    if os.name != "nt":
        raise ValueError("this observer implements Windows process memory only")
    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in (
                "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
                "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    handle = kernel.OpenProcess(0x0400 | 0x0010, False, pid)
    if not handle:
        return None
    try:
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        if not psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
            raise OSError(ctypes.get_last_error(), "GetProcessMemoryInfo failed")
        return {"working_set_bytes": counters.WorkingSetSize, "process_peak_working_set_bytes": counters.PeakWorkingSetSize}
    finally:
        kernel.CloseHandle(handle)


def footprint(directory):
    total, count = 0, 0
    for current, _, names in os.walk(directory):
        for name in names:
            try:
                total += (Path(current) / name).stat().st_size
                count += 1
            except FileNotFoundError:
                # Atomic shard/temporary-file rename during the sample.
                pass
    return {"logical_file_bytes": total, "files": count}


def sample(root, run_id, pid):
    interim = root / "data/interim/full-unification" / run_id
    state = root / "data/quarantine/full-unification" / run_id / "state.sqlite"
    memory = process_memory(pid)
    progress, flags = None, {}
    if state.exists():
        with sqlite3.connect("file:" + state.as_posix() + "?mode=ro", uri=True, timeout=2) as db:
            progress = db.execute("SELECT sum(next_position) FROM progress").fetchone()[0]
            flags = {key: json.loads(value) for key, value in db.execute("SELECT key,value FROM meta WHERE key LIKE '%_done'")}
    paths = {name: root / path / run_id for name, path in (
        ("interim", "data/interim/full-unification"), ("quarantine", "data/quarantine/full-unification"),
        ("processed", "data/processed/full-unification"), ("report", "docs/research/full-unification"))}
    return {"at": datetime.now(timezone.utc).isoformat(), "observed_pid": pid, "memory": memory,
            "committed_input_cursor": progress, "stage_done_flags": flags,
            "storage": {key: footprint(path) for key, path in paths.items()},
            "workspace_disk_free_bytes": shutil.disk_usage(root).free,
            "full_completion_marker": (paths["processed"] / "COMPLETED").exists()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--pid", type=int, required=True)
    parser.add_argument("--interval-seconds", type=int, default=45)
    args = parser.parse_args()
    import re
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{1,100}", args.run_id) or args.interval_seconds < 5:
        raise ValueError("invalid observer arguments")
    root = args.root.resolve()
    directory = root / "data/interim/full-unification" / args.run_id
    destination = directory / ("resource-observer-" + str(args.pid) + ".jsonl")
    with destination.open("x", encoding="utf-8", newline="\n") as handle:
        while True:
            row = sample(root, args.run_id, args.pid)
            row["sample_interval_seconds"] = args.interval_seconds
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
            handle.flush()
            print(json.dumps({"at": row["at"], "cursor": row["committed_input_cursor"], "done": row["stage_done_flags"],
                              "logical_run_gib": round(sum(x["logical_file_bytes"] for x in row["storage"].values()) / 2**30, 3)}, separators=(",", ":")), flush=True)
            if row["full_completion_marker"] or row["memory"] is None:
                break
            time.sleep(args.interval_seconds)


if __name__ == "__main__":
    main()
