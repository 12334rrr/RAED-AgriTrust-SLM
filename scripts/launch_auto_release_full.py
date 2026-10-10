# -*- coding: utf-8 -*-
"""Launcher for the full auto-release run (auto-release-20261010-01).

Reuses the calibration run's binding-checked rstate projection when its
binding matches (skipping a second 47 GB scan), then runs the complete v2
stage chain. Kept in scripts/ as the reproducible entry point; the run
itself writes only into its own run directories.
"""
import json
import shutil
import subprocess
import sqlite3
import sys
from pathlib import Path

ROOT = Path(r"G:\Code\RAED-AgriTrust-SLM")
PY = r"G:\Languages\Anaconda\Anaconda\python.exe"
CAL = "auto-release-20261010-01-cal"
FULL = "auto-release-20261010-01"


def main():
    src_rstate = ROOT / "data/interim/auto-release" / CAL / "rstate.sqlite"
    dst_dir = ROOT / "data/interim/auto-release" / FULL
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst_rstate = dst_dir / "rstate.sqlite"
    if src_rstate.exists() and not dst_rstate.exists():
        shutil.copyfile(src_rstate, dst_rstate)
        print(f"reused rstate projection from {CAL} ({src_rstate.stat().st_size} bytes)")
    cmd = [PY, "-X", "utf8", "-u", "-c",
           "import os, sys\n"
           f"sys.path.insert(0, os.path.join(r'{ROOT}', 'src'))\n"
           "pkg = [n for n in os.listdir(os.path.join(r'" + str(ROOT) + "', 'src')) if n.startswith('raed')][0]\n"
           "import importlib\n"
           "importlib.import_module(pkg + '.cli').main()\n",
           "auto-release",
           "--root", str(ROOT),
           "--config", str(ROOT / "configs/auto-release.json"),
           "--run-id", FULL]
    print("launching:", " ".join(cmd[:8]), "...")
    return subprocess.call(cmd, cwd=str(ROOT))


if __name__ == "__main__":
    sys.exit(main())
