"""Append a JSON batch of raw entries without replacing frozen registrations.

Batch: {"files": [{"path": "data/raw/...", "dataset": "... [隔离:许可未知]",
"adapter": "html", "source_id": "...", "parsed_records": 1}]}.
This registers local inputs only; it grants no data usage rights.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from raed_agritrust.dashboard.registration import register_batch


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--batch", required=True, type=Path)
    parser.add_argument("--dry-run", action="store_true", help="validate local files without writing or network")
    args = parser.parse_args(argv)
    payload = json.loads(args.batch.read_text(encoding="utf-8"))
    print(json.dumps(register_batch(args.root, payload["files"], dry_run=args.dry_run), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
