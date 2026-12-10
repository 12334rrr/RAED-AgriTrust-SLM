from argparse import ArgumentParser
from pathlib import Path

from .raw_only import serve_raw


def main():
    parser = ArgumentParser(description="本机数据观测台、来源下载与研究快照")
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--run-id", default="rebuild-20261020-01-full",
                        help="研究总览使用的加工快照 ID；没有完成快照时仍可浏览与获取原件。")
    parser.add_argument("--port", type=int, default=8767)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("端口必须在 0–65535 之间。")
    try:
        serve_raw(args.root, args.port, args.run_id)
    except (OSError, FileNotFoundError) as error:
        parser.exit(1, f"无法启动：{error}\n")


if __name__ == "__main__":
    main()
