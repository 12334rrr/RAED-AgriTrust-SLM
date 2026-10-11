"""共享获取工具库：crawl_config 加载、礼貌抓取、缓存、断点、日志、Parquet 输出。

被 acquire-20261011-01 各脚本共用。仅标准库 + pyyaml + pyarrow（均已装）。
设计约束：固定 UA 含课题标识与联系邮箱；指数退避；SQLite api_cache；
每来源独立限速；不打印密钥。见 configs/crawl_config.yaml。
"""

from __future__ import annotations

import gzip
import hashlib
import json
import logging
import re
import sqlite3
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO / "configs" / "crawl_config.yaml"

# 长流水线在后台跑，stdout 缓冲会丢进度；强制行缓冲
sys.stdout.reconfigure(line_buffering=True)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_config(path: Path = CONFIG_PATH) -> dict:
    cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
    # .env 只解析需要的键，值不落日志
    env = {}
    env_path = REPO / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            env[k.strip()] = v.strip().strip('"').strip("'")
    cfg["_env"] = env
    return cfg


def user_agent(cfg: dict) -> str:
    ua = cfg["user_agent_template"].format(contact_email=cfg["contact_email"])
    return ua


class RateLimiter:
    """每来源（或每 host）最小间隔限速器。线程安全（跨线程共享时用锁保护）。"""

    def __init__(self, min_interval_s: float):
        import threading

        self.min_interval = max(0.0, float(min_interval_s))
        self._lock = threading.Lock()
        self._last = 0.0

    def wait(self):
        if self.min_interval <= 0:
            return
        with self._lock:
            delta = time.monotonic() - self._last
            if delta < self.min_interval:
                time.sleep(self.min_interval - delta)
            self._last = time.monotonic()


class HostRateLimiter:
    """全局间隔 + 每 host 间隔的双重礼貌限速。"""

    def __init__(self, global_interval_s: float, per_host_interval_s: float):
        self.global_rl = RateLimiter(global_interval_s)
        self.per_host = max(0.0, float(per_host_interval_s))
        self._last_by_host: dict[str, float] = {}

    def wait(self, url: str):
        host = urllib.parse.urlsplit(url).netloc.lower()
        self.global_rl.wait()
        if self.per_host > 0:
            last = self._last_by_host.get(host, 0.0)
            delta = time.monotonic() - last
            if delta < self.per_host:
                time.sleep(self.per_host - delta)
        self._last_by_host[host] = time.monotonic()


class ApiCache:
    """SQLite api_cache(cache_key PK, response_json, created_at)。命中即返回。线程安全。"""

    def __init__(self, db_path: Path):
        import threading

        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self.conn.execute(
                "CREATE TABLE IF NOT EXISTS api_cache ("
                " cache_key TEXT PRIMARY KEY, response_json TEXT NOT NULL,"
                " created_at TEXT NOT NULL)"
            )
            self.conn.commit()

    def get(self, key: str):
        with self._lock:
            row = self.conn.execute(
                "SELECT response_json FROM api_cache WHERE cache_key=?", (key,)
            ).fetchone()
        if row is None:
            return None
        return json.loads(row[0])

    def put(self, key: str, payload) -> None:
        with self._lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO api_cache VALUES (?,?,?)",
                (key, json.dumps(payload, ensure_ascii=False), now_iso()),
            )
            self.conn.commit()

    def close(self):
        self.conn.close()


class FetchError(Exception):
    def __init__(self, message: str, status: int | None = None, reason: str = "fetch_error"):
        super().__init__(message)
        self.status = status
        self.reason = reason


def polite_fetch(
    url: str,
    *,
    cfg: dict,
    limiter: RateLimiter | HostRateLimiter,
    binary: bool = False,
    timeout_s: float = 60.0,
    max_attempts: int | None = None,
    backoff_cap_s: float | None = None,
    accept_status: tuple = (200,),
    method: str = "GET",
    resume_from: int = 0,
) -> bytes | str:
    """礼貌 GET：固定 UA、限速、指数退避。429/503/超时重试；403 上抛（调用方停止该 host）。

    resume_from>0 时发送 Range 头（断点续传，仅 2xx 部分内容时返回原始 bytes）。
    """
    def _wait():
        if isinstance(limiter, HostRateLimiter):
            limiter.wait(url)
        else:
            limiter.wait()

    retry_cfg = cfg.get("retry", {})
    attempts = max_attempts or int(retry_cfg.get("max_attempts", 5))
    cap = backoff_cap_s or float(retry_cfg.get("backoff_cap_s", 60.0))
    delay = float(retry_cfg.get("backoff_initial_s", 2.0))
    headers = {"User-Agent": user_agent(cfg), "Accept": "*/*"}
    if resume_from > 0:
        headers["Range"] = f"bytes={resume_from}-"
    last_exc: Exception | None = None
    for attempt in range(1, attempts + 1):
        _wait()
        try:
            req = urllib.request.Request(url, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                status = resp.status
                if status in accept_status:
                    body = resp.read()
                    return body if binary else body.decode("utf-8", "replace")
                raise FetchError(f"unexpected status {status}", status=status)
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code in (403, 401):
                raise FetchError(f"forbidden {exc.code} — 立即停止该来源", status=exc.code,
                                 reason="forbidden") from exc
            if exc.code in (429, 503) and attempt < attempts:
                ra = exc.headers.get("Retry-After") if exc.headers else None
                sleep_s = float(ra) if ra and ra.isdigit() else min(delay, cap)
                logging.getLogger("polite_fetch").warning(
                    "HTTP %s on %s — retry in %.0fs (attempt %d/%d)",
                    exc.code, url[:100], sleep_s, attempt, attempts)
                time.sleep(sleep_s)
                delay = min(delay * 2, cap)
                continue
            raise FetchError(f"http {exc.code}", status=exc.code, reason="http_error") from exc
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last_exc = exc
            if attempt < attempts:
                time.sleep(min(delay, cap))
                delay = min(delay * 2, cap)
                continue
            raise FetchError(f"network: {exc}", reason="network_error") from exc
    raise FetchError(f"exhausted: {last_exc}", reason="retry_exhausted")


def polite_head(url: str, *, cfg: dict, limiter, timeout_s: float = 30.0) -> dict:
    """礼貌 HEAD，返回 headers dict（小写键）。403 等按 FetchError 上抛。"""
    def _wait():
        if isinstance(limiter, HostRateLimiter):
            limiter.wait(url)
        else:
            limiter.wait()

    retry_cfg = cfg.get("retry", {})
    attempts = int(retry_cfg.get("max_attempts", 5))
    delay = float(retry_cfg.get("backoff_initial_s", 2.0))
    cap = float(retry_cfg.get("backoff_cap_s", 60.0))
    headers = {"User-Agent": user_agent(cfg)}
    last_exc: Exception | None = None
    for attempt in range(1, attempts + 1):
        _wait()
        try:
            req = urllib.request.Request(url, headers=headers, method="HEAD")
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                return {k.lower(): v for k, v in resp.headers.items()}
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code in (403, 401):
                raise FetchError(f"forbidden {exc.code}", status=exc.code,
                                 reason="forbidden") from exc
            if exc.code in (429, 503) and attempt < attempts:
                time.sleep(min(delay, cap))
                delay = min(delay * 2, cap)
                continue
            raise FetchError(f"http {exc.code}", status=exc.code, reason="http_error") from exc
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last_exc = exc
            if attempt < attempts:
                time.sleep(min(delay, cap))
                delay = min(delay * 2, cap)
                continue
            raise FetchError(f"network: {exc}", reason="network_error") from exc
    raise FetchError(f"exhausted: {last_exc}", reason="retry_exhausted")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def log_setup(script: str, logs_root: Path) -> logging.Logger:
    logs_root.mkdir(parents=True, exist_ok=True)
    log_path = logs_root / f"{script}.log"
    logger = logging.getLogger(script)
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    fh = logging.FileHandler(log_path, encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    logger.addHandler(fh)
    logger.addHandler(sh)
    logger.propagate = False
    return logger


class JsonlAppend:
    """追加式 JSONL 审计日志。"""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._f = path.open("a", encoding="utf-8")

    def write(self, **rec) -> None:
        rec["ts"] = now_iso()
        self._f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self._f.flush()

    def close(self):
        self._f.close()


class Checkpoint:
    """JSON 断点；启动先读，--resume 续跑。"""

    def __init__(self, path: Path):
        self.path = path
        self.data: dict = {}
        if path.exists():
            try:
                self.data = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                self.data = {}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.path)


def write_parquet(rows: list[dict], path: Path, fields: list[str]) -> int:
    """统一输出 schema（全字符串列，规范第 3 节第 7 条）；空行集时写空 parquet。返回行数。"""
    import pyarrow as pa
    import pyarrow.parquet as pq

    path.parent.mkdir(parents=True, exist_ok=True)
    arrays = {f: pa.array([None if r.get(f) is None else str(r.get(f)) for r in rows],
                          type=pa.string()) for f in fields}
    table = pa.table(arrays)
    pq.write_table(table, path)
    return len(rows)


CJK_RE = re.compile(r"[一-鿿]")


def has_cjk(text: str) -> bool:
    return bool(text and CJK_RE.search(text))


def open_maybe_gzip(path: Path, mode: str = "rb"):
    """按扩展名透明打开 gzip 文件。"""
    if path.suffix == ".gz":
        return gzip.open(path, mode)
    return path.open(mode)


def doi_norm(doi: str) -> str:
    """小写、去 https://doi.org/ 前缀。"""
    d = (doi or "").strip().lower()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d)
    d = re.sub(r"^doi:\s*", "", d)
    return d


def run_dirs(cfg: dict, source: str) -> dict:
    """返回本 run 的标准目录集。

    日志放 data/interim/<run-id>/logs/（而非根目录 logs/）：CLAUDE.md 根目录白名单
    优先于 v3 规范第 3 节的 logs/ 约定，避免越界文件。
    """
    rid = cfg["run_id"]
    interim = REPO / cfg["paths"]["interim_root"] / rid / source
    raw = REPO / cfg["paths"]["raw_root"] / source
    fulltext = REPO / cfg["paths"]["fulltext_root"] / source
    for d in (interim, raw, fulltext):
        d.mkdir(parents=True, exist_ok=True)
    logs = REPO / cfg["paths"]["interim_root"] / rid / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    return {"interim": interim, "raw": raw, "fulltext": fulltext, "logs": logs}
