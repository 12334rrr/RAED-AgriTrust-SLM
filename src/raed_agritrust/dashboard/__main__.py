from argparse import ArgumentParser
from pathlib import Path

from .raw_only import serve_raw


def main():
    parser = ArgumentParser(description="本地原始数据观测台（只读浏览 data/raw）")
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--run-id", default="raw-only",
                        help="兼容旧启动脚本；当前只看原始数据，忽略该参数。")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("端口必须在 0–65535 之间。")
    try:
        serve_raw(args.root, args.port)
    except (OSError, FileNotFoundError) as error:
        parser.exit(1, f"无法启动：{error}\n")


if __name__ == "__main__":
    main()
