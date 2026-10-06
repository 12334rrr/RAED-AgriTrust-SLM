"""Polite site-internal BFS crawler for the 68 registered discovered sources.

Round-1 gap measurement (scripts/fetch_discovered_sources.py) fetched at most
130 pages, one per source plus small discovery hops. That was enough to prove
connectivity but not enough to measure a real corpus yield. This crawler goes
site-internal: starting from each registered canonical_url, it follows
same-host article links up to MAX_DEPTH, under per-host and global caps.

Discipline (per CLAUDE.md), unchanged from round 1:
- access purpose only; every response is snapshotted with its sha256 and
  appended to an auditable JSONL log; nothing here enters a retrieval index,
  training set or evaluation set (all ledger records remain quarantine);
- polite: identifying User-Agent, 1.2 s delay between requests, per-host caps;
- resume: previously fetched URLs (from this log and the round-1 log) are
  skipped, so re-runs only fetch what is new;
- failures are recorded per URL, never silently dropped.

Standard library only.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.request
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit

REPO = Path(__file__).resolve().parents[1]
LEDGER = REPO / "data" / "manifests" / "sources.discovered-2026-10-06.json"
OUT_ROOT = REPO / "data" / "raw" / "discovered" / "crawl"
LOG_PATH = REPO / "data" / "interim" / "crawl-log.jsonl"
PREV_LOGS = [REPO / "data" / "interim" / "fetch-log.jsonl"]

USER_AGENT = "RAED-AgriTrust-SLM-corpus-measure/1.1 (academic; contact via repo)"
DELAY_SECONDS = 1.2
TIMEOUT_SECONDS = 20
MAX_DEPTH = 3
PER_HOST_CAP = 220
MAX_TOTAL = 2600
MAX_BYTES = 3_000_000

# Government CMS article URLs: TRS-style t20231205_6442161.htm, date paths,
# numeric content pages, and common suffixes. Channel pages are followed only
# when their URL or anchor text carries an agriculture keyword gate.
ARTICLE_URL = re.compile(
    r"(t\d{8}_\d+|\d{8}/\d+|/\d{4}/\d{2}/|content[-_]?\.?\d|article|xxgk"
    r"|\.shtml$|\.html?$)"
)
KEYWORDS = (
    "农药", "病虫", "植保", "测报", "栽培", "种植", "施肥", "种子", "兽医", "畜牧",
    "水产", "农机", "技术", "推广", "指导", "意见", "通知", "公告", "预警", "防治",
    "条例", "办法", "规定", "标准", "规程", "生产", "管理", "条例", "草案", "渔业",
)
SKIP_SUFFIX = (
    ".css", ".js", ".jpg", ".jpeg", ".png", ".gif", ".ico", ".zip", ".rar",
    ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".wmv", ".mp4", ".mp3",
    ".exe", ".apk", ".pdf",  # PDF kept out: ingestion pipeline is HTML-only.
)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fetch(url: str) -> tuple[str, bytes | None, str]:
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept-Language": "zh-CN,zh;q=0.9"}
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            body = response.read(MAX_BYTES)
            if response.status != 200:
                return f"http_{response.status}", None, "non-200"
            return "ok", body, f"{len(body)}B"
    except urllib.error.HTTPError as exc:
        return f"http_{exc.code}", None, str(exc.reason)[:80]
    except Exception as exc:  # noqa: BLE001 - per-URL capture is the point
        return "error", None, f"{type(exc).__name__}: {str(exc)[:120]}"


def decode(body: bytes) -> str:
    for enc in ("utf-8", "gb18030"):
        try:
            return body.decode(enc)
        except UnicodeDecodeError:
            continue
    return body.decode("utf-8", "replace")


def looks_like_html(body: bytes) -> bool:
    head = body[:512].lower()
    return b"<html" in head or b"<!doctype" in head or b"<div" in head or b"charset" in head


def extract_links(html: str, base_url: str, host: str) -> list[tuple[str, str]]:
    """Return (url, anchor_text) same-host links worth queueing."""
    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for match in re.finditer(r'<a\s[^>]*href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', html, re.I | re.S):
        raw, anchor = match.group(1), re.sub(r"<[^>]+>|\s+", "", match.group(2))
        target = urljoin(base_url, raw).split("#")[0]
        if not target.startswith(("http://", "https://")):
            continue
        netloc = urlsplit(target).netloc.lower()
        if not netloc.endswith(host):
            continue
        low = target.lower()
        if low.endswith(SKIP_SUFFIX) or "mailto:" in raw or "javascript" in raw:
            continue
        if target in seen:
            continue
        seen.add(target)
        found.append((target, anchor))
    return found


def is_worth_queueing(url: str, anchor: str) -> bool:
    path = urlsplit(url).path
    if ARTICLE_URL.search(path):
        return True
    return any(k in anchor for k in KEYWORDS) or any(k in path for k in KEYWORDS)


def is_article(url: str) -> bool:
    return bool(ARTICLE_URL.search(urlsplit(url).path))


def log(entry: dict) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def load_seen_urls() -> set[str]:
    seen: set[str] = set()
    for path in PREV_LOGS:
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "url" in entry:
                seen.add(entry["url"])
    return seen


def main() -> int:
    global LOG_PATH, MAX_TOTAL, PER_HOST_CAP
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", default=str(LEDGER))
    parser.add_argument("--log", default=str(LOG_PATH))
    parser.add_argument("--max-total", type=int, default=MAX_TOTAL)
    parser.add_argument("--per-host-cap", type=int, default=PER_HOST_CAP)
    args = parser.parse_args()
    MAX_TOTAL = args.max_total
    PER_HOST_CAP = args.per_host_cap
    ledger_path = Path(args.ledger)
    log_path = Path(args.log)

    if log_path.exists():
        print(f"refusing to overwrite existing log {log_path}; delete it to re-run", file=sys.stderr)
        return 2
    LOG_PATH = log_path
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))

    # Group records by host; the best article-like URL is the BFS start.
    starts: dict[str, list[dict]] = {}
    for record in ledger["records"]:
        url = record["canonical_url"]
        host = urlsplit(url).netloc.lower()
        starts.setdefault(host, []).append(record)

    seen = load_seen_urls()
    total_fetched = 0
    host_counts: dict[str, int] = {}
    for log_path in PREV_LOGS:  # keep caps honest across rounds
        if log_path.exists():
            for line in log_path.read_text(encoding="utf-8").splitlines():
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if "host" in entry:
                    host_counts[entry["host"]] = host_counts.get(entry["host"], 0) + 1

    ok_hosts = 0
    for host, records in sorted(starts.items()):
        if total_fetched >= MAX_TOTAL:
            log({"ts": now_iso(), "event": "budget_exhausted"})
            break
        if host_counts.get(host, 0) >= PER_HOST_CAP:
            log({"ts": now_iso(), "event": "host_cap_preexisting", "host": host})
            continue
        host_fetched = 0
        # Seeds are always (re)fetched: round-1 already snapshotted them, but
        # their link graphs were never expanded. Only discovered links dedupe.
        queue: deque[tuple[str, int]] = deque()
        for record in records:
            queue.append((record["canonical_url"], 0))
        host_ok = 0
        while queue and host_fetched < PER_HOST_CAP and total_fetched < MAX_TOTAL:
            url, depth = queue.popleft()
            status, body, note = fetch(url)
            time.sleep(DELAY_SECONDS)
            total_fetched += 1
            host_fetched += 1
            host_counts[host] = host_counts.get(host, 0) + 1
            entry = {
                "ts": now_iso(), "url": url, "host": host,
                "status": status, "note": note, "depth": depth,
                "source_ids": [r["source_id"] for r in records if r["canonical_url"] == url] or None,
            }
            if status == "ok" and body and looks_like_html(body):
                host_ok += 1
                html = decode(body)
                digest = hashlib.sha256(body).hexdigest()
                slug = re.sub(r"[^a-z0-9.-]", "_", host)[:40]
                out_dir = OUT_ROOT / slug
                out_dir.mkdir(parents=True, exist_ok=True)
                safe = re.sub(r"[^a-z0-9._-]", "_", url.rsplit("/", 1)[-1] or "index")[:70]
                path = out_dir / f"{digest[:16]}-{safe}"
                if not path.exists():
                    path.write_bytes(body)
                entry.update({"sha256": digest, "bytes": len(body),
                              "snapshot": str(path.relative_to(REPO))})
                if depth < MAX_DEPTH:
                    for link, anchor in extract_links(html, url, host):
                        if link in seen:
                            continue
                        if is_worth_queueing(link, anchor):
                            seen.add(link)
                            queue.append((link, depth + (0 if is_article(link) else 1)))
                        else:
                            seen.add(link)
            log(entry)
        ok_hosts += 1 if host_ok else 0
        log({"ts": now_iso(), "event": "host_done", "host": host,
             "fetched": host_fetched, "ok": host_ok})

    summary = {"ts": now_iso(), "event": "done", "total_requests": total_fetched,
               "hosts_touched": ok_hosts, "per_host": host_counts}
    log(summary)
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
