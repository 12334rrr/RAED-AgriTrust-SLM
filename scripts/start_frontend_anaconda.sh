#!/usr/bin/env bash
# RAED-AgriTrust-SLM 前端数据展示一键启动脚本（要求已安装 Anaconda）。
#
# 用法：
#   bash scripts/start_frontend_anaconda.sh                 # 默认 8767 端口，重启并打开浏览器
#   bash scripts/start_frontend_anaconda.sh --download      # 启动后直接定位到原始数据采集区
#   bash scripts/start_frontend_anaconda.sh --defense       # 启动后直接打开开题答辩总览页
#   bash scripts/start_frontend_anaconda.sh --port 8790     # 指定端口
#   bash scripts/start_frontend_anaconda.sh --no-open       # 不自动打开浏览器
#   bash scripts/start_frontend_anaconda.sh --stop          # 只停止本脚本启动的 8767 服务
#   bash scripts/start_frontend_anaconda.sh --foreground    # 前台运行（Ctrl+C 停止）
#
# 说明：原始数据只读浏览、仅监听 127.0.0.1；不上传任何数据。下载由已登记的采集流水线从原始 HTTPS 源执行。
set -euo pipefail

PROJECT_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
PROJECT_NAME="raed-agritrust-migration"
PORT=8767
DO_OPEN=1
STOP_ONLY=0
FOREGROUND=0
OPEN_DOWNLOAD=0
OPEN_DEFENSE=0

while [ $# -gt 0 ]; do
  case "$1" in
    --port) PORT="${2:?--port 需要一个端口号}"; shift 2 ;;
    --download) OPEN_DOWNLOAD=1; shift ;;
    --defense) OPEN_DEFENSE=1; shift ;;
    --no-open) DO_OPEN=0; shift ;;
    --stop) STOP_ONLY=1; shift ;;
    --foreground) FOREGROUND=1; shift ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "未知参数：$1（用 --help 查看用法）" >&2; exit 2 ;;
  esac
done

if ! [[ "$PORT" =~ ^[1-9][0-9]{0,4}$ ]] || [ "$PORT" -gt 65535 ]; then
  echo "错误：端口须在 1–65535 之间。" >&2
  exit 2
fi

echo "==> 项目目录：$PROJECT_ROOT"
echo "==> 端口：$PORT"

# 1) 要求 Anaconda：优先 conda 命令，其次常见安装路径。
CONDA=""
if command -v conda >/dev/null 2>&1; then
  CONDA="$(command -v conda)"
elif [ -x /opt/anaconda3/bin/conda ]; then
  CONDA=/opt/anaconda3/bin/conda
elif [ -x "$HOME/anaconda3/bin/conda" ]; then
  CONDA="$HOME/anaconda3/bin/conda"
elif [ -x "$HOME/miniconda3/bin/conda" ]; then
  CONDA="$HOME/miniconda3/bin/conda"
fi
if [ -z "$CONDA" ]; then
  echo "错误：未检测到 Anaconda/Miniconda。请先安装 Anaconda 后重试。" >&2
  exit 1
fi
echo "==> Anaconda：$($CONDA --version)"

# 2) 定位项目环境解释器；缺失时明确报错，不静默改用其它 Python。
CONDA_BASE="$($CONDA info --base 2>/dev/null)"
ENV_DIR="$($CONDA env list --json | "$CONDA_BASE/bin/python" -c \
  'import json,sys; d=json.load(sys.stdin)["envs"]; print(next((e for e in d if e.rstrip("/").endswith("/raed-agritrust-migration")), ""))' 2>/dev/null || true)"
ENV_PY=""
if [ -n "$ENV_DIR" ] && [ -x "$ENV_DIR/bin/python" ]; then ENV_PY="$ENV_DIR/bin/python"; fi
if [ -z "$ENV_PY" ] || [ ! -x "$ENV_PY" ]; then
  if [ -x /opt/anaconda3/envs/$PROJECT_NAME/bin/python ]; then
    ENV_PY=/opt/anaconda3/envs/$PROJECT_NAME/bin/python
  else
    echo "错误：未找到 conda 环境 '$PROJECT_NAME'。请先创建该环境并装好项目依赖。" >&2
    exit 1
  fi
fi
echo "==> Python：$ENV_PY ($($ENV_PY --version 2>&1))"

# 3) 停止本脚本在该端口启动的旧服务（按命令行精确匹配，避免误停其它服务）。
stop_port() {
  local pids
  pids="$(lsof -nP -tiTCP:"$PORT" -sTCP:LISTEN 2>/dev/null || true)"
  if [ -z "$pids" ]; then echo "==> 端口 $PORT 无监听进程"; return 0; fi
  for pid in $pids; do
    local cmd
    cmd="$(ps -p "$pid" -o command= 2>/dev/null || true)"
    case "$cmd" in
      *raed_agritrust.dashboard*"--root $PROJECT_ROOT --run-id "*) echo "==> 停止旧前端 PID=$pid"; kill "$pid" 2>/dev/null || true ;;
      *) echo "==> 端口 ${PORT} 被其他进程占用（PID=${pid}），可用 --port 指定端口。" >&2; return 1 ;;
    esac
  done
  sleep 1
}
stop_port
if [ "$STOP_ONLY" -eq 1 ]; then echo "==> 已停止，退出。"; exit 0; fi

# 4) 启动前端。
export PYTHONPATH="$PROJECT_ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONIOENCODING=utf-8
LOG="$PROJECT_ROOT/data/interim/data-preparation-pipeline-20261118-03/_frontend-$PORT.log"
mkdir -p "$(dirname "$LOG")"
URL="http://127.0.0.1:$PORT/"
OPEN_URL="$URL"
if [ "$OPEN_DOWNLOAD" -eq 1 ]; then OPEN_URL="${URL}#download"; fi
if [ "$OPEN_DEFENSE" -eq 1 ]; then OPEN_URL="${URL}defense"; fi

cd "$PROJECT_ROOT"
if [ "$FOREGROUND" -eq 1 ]; then
  echo "==> 前台启动：${OPEN_URL}（Ctrl+C 停止）"
  exec "$ENV_PY" -u -m raed_agritrust.dashboard --root "$PROJECT_ROOT" \
    --run-id rebuild-20261020-01-full --port "$PORT"
fi

nohup "$ENV_PY" -u -m raed_agritrust.dashboard --root "$PROJECT_ROOT" \
  --run-id rebuild-20261020-01-full --port "$PORT" >"$LOG" 2>&1 &
PID=$!
echo "==> 已在后台启动 PID=${PID}，日志：$LOG"

# 5) 等待监听就绪（最多 30 秒）。
ok=0
for _ in $(seq 1 30); do
  if ! kill -0 "$PID" 2>/dev/null; then break; fi
  if curl -fsS --max-time 2 "${URL}api/info" 2>/dev/null |
    "$ENV_PY" -c 'import json,sys; d=json.load(sys.stdin); raise SystemExit(d.get("root") != sys.argv[1] or d.get("app") != "raed-agritrust-raw-only")' "$PROJECT_ROOT" 2>/dev/null
  then ok=1; break; fi
  sleep 1
done
if [ "$ok" -ne 1 ]; then
  echo "错误：前端未能在 $PORT 端口就绪，请查看日志：$LOG" >&2
  tail -20 "$LOG" >&2 || true
  exit 1
fi
echo "==> 已就绪：$URL"

# 6) 打开浏览器（macOS/Linux 自动；可选关闭）。
if [ "$DO_OPEN" -eq 1 ]; then
  if command -v open >/dev/null 2>&1; then open "$OPEN_URL"
  elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$OPEN_URL"
  fi
  echo "==> 已请求浏览器打开：$OPEN_URL"
fi
if [ "$OPEN_DEFENSE" -eq 1 ]; then
  echo "==> 开题答辩总览：${URL}defense"
elif [ "$OPEN_DOWNLOAD" -eq 1 ]; then
  echo "==> 原始数据采集区：${URL}#download"
else
  echo "==> 原始数据观测台：${URL}（原始目录、下载区和研究数据）"
fi
