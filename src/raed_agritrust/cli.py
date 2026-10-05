"""Small dependency-free evidence CLI; this is not an agricultural inference API."""

import argparse
from pathlib import Path

from .evidence import record_session, verify_manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    record = commands.add_parser("record")
    record.add_argument("--root", type=Path, default=Path("."))
    record.add_argument("--session", required=True)
    record.add_argument("--file", action="append", required=True)
    verify = commands.add_parser("verify-all")
    verify.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    if args.command == "record":
        print(record_session(args.root, args.session, args.file))
    else:
        root = args.root.resolve()
        manifests = sorted((root / "docs/ai-sessions").glob("*/manifest.json"))
        if not manifests:
            raise SystemExit("No session manifests found")
        total = sum(verify_manifest(root, p.relative_to(root).as_posix()) for p in manifests)
        print(f"Verified {len(manifests)} session manifest(s), {total} archived artifact(s)")


if __name__ == "__main__":
    main()
