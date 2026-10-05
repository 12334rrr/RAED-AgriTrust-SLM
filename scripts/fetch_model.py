"""Fetch and pin model weights into a controlled directory outside Git.

This script is the ONLY component in this repository allowed to download model
weights. Its contract:

* The revision must be a 40-character lowercase hex commit SHA. Floating refs
  (main, latest, tags) are refused because the project forbids floating
  revisions as a basis for reproducible experiments.
* Weights never enter the Git working tree: a destination inside the repository
  is accepted only when .gitignore already covers it, and .gitignore itself is
  never modified. A controlled external directory is the recommended location.
* Downloads go through ``huggingface_hub`` (if importable) with ``token=False``:
  the script never authenticates, never uploads, and calls no Hub API other
  than the model file download. There is no fallback to any third-party mirror;
  the endpoint is configurable because huggingface.co was observed unreachable
  from the development machine on 2026-10-05, and the script must fail loudly
  instead of silently degrading to an unvetted source.
* After a successful download the script hashes every file under the
  destination, writes ``MANIFEST.sha256`` (``relpath  sha256`` lines), and
  verifies the optional ``--expected-sha256`` list, failing on any mismatch.

This script performs no network access during validation and refusal paths.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
from pathlib import Path

REVISION_PATTERN = re.compile(r"^[0-9a-f]{40}$")
DEFAULT_ENDPOINT = "https://huggingface.co"
MANIFEST_NAME = "MANIFEST.sha256"
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


def _is_windows() -> bool:
    return os.name == "nt"


def _pattern_regex(pattern: str) -> re.Pattern[str] | None:
    """Compile one .gitignore pattern; return None for unsupported constructs.

    The supported subset covers the patterns this repository actually uses
    (literal names, trailing-slash directories, ``*``/``?``/``**`` wildcards).
    Unsupported constructs make the pattern non-matching, which keeps the
    check conservative: an unproven destination is refused.
    """
    body = pattern[:-1] if pattern.endswith("/") else pattern
    if body.startswith("/"):
        body = body[1:]
    if not body or any(char in body for char in "![]{}\\"):
        return None
    parts = body.split("/")
    regex_parts = []
    for part in parts:
        if part == "**":
            regex_parts.append(".*")
            continue
        piece = ""
        for char in part:
            if char == "*":
                piece += "[^/]*"
            elif char == "?":
                piece += "[^/]"
            else:
                piece += re.escape(char)
        regex_parts.append(piece)
    return re.compile("/".join(regex_parts))


def _gitignore_covers(root: Path, dest: Path) -> tuple[bool, str | None]:
    """Report whether the root .gitignore already covers the destination path.

    Only the root .gitignore is consulted; if it cannot be read, the answer is
    "not covered" so that in-tree writes are refused.
    """
    try:
        rel = dest.relative_to(root).as_posix()
    except ValueError:
        return False, None
    if rel in ("", "."):
        return False, None
    gitignore = root / ".gitignore"
    try:
        lines = gitignore.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False, None
    patterns = []
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("!"):
            # Negation lines cannot widen coverage proof; base rules keep refusing.
            continue
        patterns.append(line)
    parts = rel.split("/")
    candidates = ["/".join(parts[: index + 1]) for index in range(len(parts))]
    fold = _is_windows()
    for pattern in patterns:
        regex = _pattern_regex(pattern.lower() if fold else pattern)
        if regex is None:
            continue
        for candidate in candidates:
            if regex.fullmatch(candidate.lower() if fold else candidate):
                return True, pattern
    return False, None


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _build_manifest(dest: Path) -> tuple[list[str], dict[str, str], int]:
    """Hash every regular file under dest; the manifest file itself is excluded."""
    lines: list[str] = []
    hashes: dict[str, str] = {}
    total_bytes = 0
    for path in sorted(dest.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(dest).as_posix()
        if rel == MANIFEST_NAME:
            continue
        digest = _sha256_file(path)
        lines.append(f"{rel}  {digest}")
        hashes[rel] = digest
        total_bytes += path.stat().st_size
    return lines, hashes, total_bytes


def _parse_expected(path: Path) -> list[tuple[str, str]]:
    """Parse 'relpath  sha256' lines; the hex field is auto-detected by position."""
    expected: list[tuple[str, str]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.split()
        if len(fields) != 2:
            raise ValueError(f"Expected-sha256 line must have 2 fields: {line!r}")
        if _SHA256_PATTERN.fullmatch(fields[0]):
            rel, digest = fields[1], fields[0]
        elif _SHA256_PATTERN.fullmatch(fields[1]):
            rel, digest = fields[0], fields[1]
        else:
            raise ValueError(f"Expected-sha256 line has no 64-hex field: {line!r}")
        expected.append((rel, digest))
    return expected


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Download model weights at a locked revision into a "
        "controlled directory (never into Git)."
    )
    parser.add_argument("--model", default="BAAI/bge-m3",
                        help="Model repository id (default: %(default)s)")
    parser.add_argument("--revision", required=True,
                        help="40-character lowercase hex commit SHA; main/latest/tags refused")
    parser.add_argument("--dest", required=True,
                        help="Target directory; inside the repo it must already be covered by .gitignore")
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT,
                        help="Hub endpoint (default: %(default)s); only vetted sources allowed")
    parser.add_argument("--expected-sha256", default=None, metavar="FILE",
                        help="Checksum list of 'relpath  sha256' lines verified after download")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if not REVISION_PATTERN.fullmatch(args.revision):
        parser.error(
            "revision must be a 40-character lowercase hex commit SHA; floating "
            "refs such as main/latest/tags are forbidden by project policy / "
            "revision 必须是 40 位十六进制 commit，禁止使用可浮动引用"
        )
    if not (args.endpoint.startswith("http://") or args.endpoint.startswith("https://")):
        parser.error("endpoint must be an http(s) URL")
    if args.endpoint != DEFAULT_ENDPOINT:
        print(
            "WARNING: using a non-default endpoint. No third-party mirror has "
            "been vetted for this project; proceed only with a formally "
            "approved source recorded in docs/compliance/model-fetch.md.\n"
            "警告：正在使用非默认 endpoint。本项目尚未审核任何第三方镜像，"
            "仅可在使用已正式登记批准的来源时继续。"
        )

    root = Path(__file__).resolve().parents[1]
    dest = Path(args.dest).expanduser().resolve()
    try:
        rel_to_root = dest.relative_to(root)
        inside_tree = True
    except ValueError:
        inside_tree = False
    if inside_tree:
        if rel_to_root.as_posix() == ".":
            print("Refusing: destination is the repository root itself.\n拒绝：目标路径是仓库根目录。")
            return 2
        covered, pattern = _gitignore_covers(root, dest)
        if not covered:
            print(
                f"Refusing to write inside the repository working tree: {dest} is "
                "not covered by .gitignore. Model weights must never be committed; "
                "use a path .gitignore already covers, or a controlled external "
                "directory. This tool does not modify .gitignore.\n"
                f"拒绝写入仓库工作树：{dest} 未被 .gitignore 覆盖。模型权重不得进入 Git，"
                "请改用 .gitignore 已覆盖的路径或受控外部目录；本工具不修改 .gitignore。"
            )
            return 2
        print(f"Destination is inside the repository and covered by .gitignore pattern: {pattern}")
    else:
        print("Destination is outside the repository working tree (recommended).")

    if dest.exists() and not dest.is_dir():
        print(f"Refusing: destination exists and is not a directory: {dest}\n拒绝：目标路径已存在且不是目录。")
        return 2

    os.environ["HF_ENDPOINT"] = args.endpoint
    try:
        from huggingface_hub import snapshot_download
    except ImportError:
        print(
            "huggingface_hub is not installed, so no download can be made. "
            "Install it inside the approved environment (for example: "
            "pip install huggingface_hub). This tool has no fallback to any "
            "third-party mirror.\n"
            "未安装 huggingface_hub，无法下载。请在批准的环境中安装"
            "（例如 pip install huggingface_hub）；本工具不回退到任何第三方镜像。"
        )
        return 3

    print(f"Downloading {args.model} at revision {args.revision} from {args.endpoint}")
    try:
        try:
            snapshot_download(
                repo_id=args.model,
                revision=args.revision,
                local_dir=str(dest),
                token=False,
                local_dir_use_symlinks=False,
            )
        except TypeError:
            # Newer huggingface_hub releases removed the deprecated symlink
            # flag; retry without it, still never authenticating.
            snapshot_download(
                repo_id=args.model,
                revision=args.revision,
                local_dir=str(dest),
                token=False,
            )
    except Exception as error:  # fail loudly; never degrade to a mirror
        print(
            f"Download failed: {error!r}\n"
            "Check endpoint reachability and the locked revision. "
            "huggingface.co was observed unreachable from the development "
            "machine on 2026-10-05 (connection timeout after 20s); no "
            "third-party mirror has been vetted, so the download must NOT "
            "proceed from an unapproved source.\n"
            "下载失败：请检查 endpoint 可达性与锁定的 revision。"
            "2026-10-05 观测到本机无法访问 huggingface.co（20 秒连接超时），"
            "且尚未审核任何第三方镜像，不得从未批准的来源继续下载。"
        )
        return 4

    lines, hashes, total_bytes = _build_manifest(dest)
    manifest_path = dest / MANIFEST_NAME
    manifest_path.write_text(
        "\n".join(lines) + ("\n" if lines else ""), encoding="utf-8", newline="\n"
    )
    for line in lines:
        print(line)

    if args.expected_sha256:
        try:
            expected = _parse_expected(Path(args.expected_sha256))
        except (OSError, ValueError) as error:
            print(f"Failed to read --expected-sha256 file: {error}\n无法读取 --expected-sha256 文件。")
            return 5
        failures = []
        for rel, digest in expected:
            actual = hashes.get(rel)
            if actual is None:
                failures.append(f"missing file: {rel}")
            elif actual != digest:
                failures.append(f"hash mismatch: {rel} expected {digest}, got {actual}")
        if failures:
            for failure in failures:
                print(f"EXPECTED-SHA256 FAIL: {failure}")
            print(
                "Verification failed; do not register these weights as usable.\n"
                "校验失败；不得将这些权重登记为可用。"
            )
            return 5
        print(f"Verified {len(expected)} expected file(s) against the downloaded manifest.")

    print(
        f"Done. model={args.model} revision={args.revision} "
        f"files={len(lines)} bytes={total_bytes} manifest={manifest_path}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
