#!/usr/bin/env bash
# 安全提交与推送脚本：只提交经检查的“代码 / 文档 / 脚本 / 会话证据”，
# 不提交 data/ 下的数据产物（原始数据、manifest、SQLite、JSONL、模型回执）。
#
# 用法：
#   bash scripts/commit_and_push.sh -m "提交说明"          # 预览 + 提交 + 推送
#   bash scripts/commit_and_push.sh -m "说明" --dry-run    # 只预览，不提交
#   bash scripts/commit_and_push.sh -m "说明" --no-push    # 提交但不推送
set -euo pipefail

PROJECT_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"
MESSAGE=""
DRY_RUN=0
NO_PUSH=0
while [ $# -gt 0 ]; do
  case "$1" in
    -m) MESSAGE="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --no-push) NO_PUSH=1; shift ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "未知参数：$1" >&2; exit 2 ;;
  esac
done
if [ -z "$MESSAGE" ]; then echo "错误：必须用 -m \"提交说明\" 提供提交信息。" >&2; exit 2; fi

echo "==> 仓库：$(git remote get-url origin 2>/dev/null || echo '(无 origin)')"
echo "==> 当前 HEAD：$(git rev-parse --short HEAD)"

# 1) 根目录白名单检查：根目录只允许白名单项（.cache/.DS_Store 为已忽略的工具状态）。
EXTRA="$(ls -1A | grep -vE '^(\.git|\.github|\.claude|\.env\.example|\.gitattributes|\.gitignore|AGENTS\.md|README\.md|pyproject\.toml|src|tests|configs|docs|data|scripts|prompts|experiments|infra|outputs|\.workbuddy|\.env|\.cache|\.DS_Store)$' || true)"
if [ -n "$EXTRA" ]; then
  echo "错误：根目录存在白名单外条目，请先处理：" >&2; echo "$EXTRA" >&2; exit 1
fi
echo "==> 根目录白名单：通过"

# 2) 收集本次改动中的“代码 / 文档 / 脚本 / 会话证据”（相对路径）。
#    只包含白名单顶层目录；data/ 整目录排除。
CODE_PATHS="src scripts tests configs prompts docs README.md AGENTS.md pyproject.toml"
SAFE=()
while IFS= read -r p; do
  [ -z "$p" ] && continue
  case "$p" in
    docs/research/full-unification/*) continue ;;   # 规范化数据产物
    *.jsonl|*.sqlite|*.sqlite.gz|*.parquet|*.log) continue ;;
    *) SAFE+=("$p") ;;
  esac
done < <(git status --porcelain -- $CODE_PATHS | sed 's/^...//' | sed 's/.* -> //' | sort -u)

if [ ${#SAFE[@]} -eq 0 ]; then
  echo "==> 没有需要提交的代码/文档改动，退出。"
  exit 0
fi

echo "==> 将提交 ${#SAFE[@]} 个代码/文档/脚本/会话项："
for p in "${SAFE[@]}"; do echo "    $p"; done
echo "==> 明确排除：data/ 全部数据产物、docs/research/full-unification/ 规范化产物、所有 .jsonl/.sqlite/.log"

if [ "$DRY_RUN" -eq 1 ]; then echo "==> --dry-run：预览结束，未提交。"; exit 0; fi

# 3) 逐项暂存并用 -- 前缀避免路径歧义；数据目录绝不进入暂存区。
git add -- "${SAFE[@]}"

# 4) 校验暂存区：无 data/ 路径、无大文件、无凭证模式。
STAGED="$(git diff --cached --name-only)"
if echo "$STAGED" | grep -qE '^data/'; then
  echo "错误：暂存区出现 data/ 路径，已中止。" >&2; git reset >/dev/null; exit 1
fi
BIG="$(git diff --cached --numstat | awk '$1+$2>200000 {print}')"
if [ -n "$BIG" ]; then
  echo "错误：暂存区出现超大文本改动（疑似数据产物），已中止：" >&2; echo "$BIG" >&2; git reset >/dev/null; exit 1
fi
CRED="$(git diff --cached | grep -iE 'sk-[a-zA-Z0-9]{20,}|api[_-]?key["'"'"']?\s*[:=]\s*["'"'"'][A-Za-z0-9]{16,}|Bearer [A-Za-z0-9._-]{20,}' || true)"
if [ -n "$CRED" ]; then
  echo "错误：暂存区疑似包含凭证，已中止：" >&2; echo "$CRED" >&2; git reset >/dev/null; exit 1
fi
echo "==> 暂存区检查：无 data/ 路径、无超大文件、无凭证模式"

# 5) 提交。
git commit -m "$MESSAGE"
echo "==> 已提交：$(git rev-parse --short HEAD)"

# 6) 推送（私有 SSH 远程）。
if [ "$NO_PUSH" -eq 1 ]; then
  echo "==> --no-push：跳过推送。"
else
  BRANCH="$(git branch --show-current)"
  git push origin "$BRANCH"
  echo "==> 已推送 origin/$BRANCH"
fi
