from argparse import ArgumentParser
from pathlib import Path

from .data import DashboardError, Snapshot
from .server import serve


def main():
    parser = ArgumentParser(description="本地农业数据可视化看板（只读、无需运行时下载）")
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--run-id", default="full-20261008-v3")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("端口必须在 0–65535 之间。")
    try:
        serve(Snapshot(args.root, args.run_id), args.port)
    except (DashboardError, FileNotFoundError) as error:
        parser.exit(1, f"无法启动：{error}\n")


if __name__ == "__main__":
    main()
