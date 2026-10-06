"""Fetch the registered discovered sources for gap measurement (access purpose).

Every fetch target here is already registered in
``data/manifests/sources.discovered-2026-10-06.json`` or is one of the small set
of site-internal discovery start pages listed in DISCOVERY_STARTS below. The
round-1 discovery report records why site-internal discovery is needed for
natesc/openstd: general search engines do not index their article pages.

Discipline, per CLAUDE.md:
- access purpose only; snapshots are archived for measurement, nothing enters a
  retrieval index, training set or evaluation set (all sources are quarantine);
- polite: identifying User-Agent, per-host page caps, delay between requests;
- every response is snapshotted with its sha256 and appended to a JSONL log so
  the run can be audited and re-run idempotently;
- failures are recorded per URL, never silently dropped.

Standard library only.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

REPO = Path(__file__).resolve().parents[1]
LEDGER = REPO / "data" / "manifests" / "sources.discovered-2026-10-06.json"
OUT_DIR = REPO / "data" / "raw" / "discovered"
LOG_PATH = REPO / "data" / "interim" / "fetch-log.jsonl"

USER_AGENT = "RAED-AgriTrust-SLM-gap-measure/1.0 (academic; contact via repo)"
DELAY_SECONDS = 1.5
TIMEOUT_SECONDS = 25
PER_HOST_CAP = 30
MAX_TOTAL = 130

# Site-internal discovery starts (1 level of same-domain links, keyword-gated).
# Keyword lists are in Chinese because the target sites are Chinese government
# portals whose channel names are the only stable pointer to article pages.
DISCOVERY_STARTS = {
    "www.natesc.org.cn": {
        "start": "http://www.natesc.org.cn/",
        "link_keywords": ("技术", "测报", "植保", "病虫", "粮食", "指导", "意见", "推广"),
        "cap": 20,
    },
    "openstd.samr.gov.cn": {
        "start": "https://openstd.samr.gov.cn/bzgk/gb/",
        "link_keywords": ("23391", "std_list", "std_detail"),
        "cap": 12,
    },
    "www.chinapesticide.org.cn": {
        "start": "http://www.chinapesticide.org.cn/",
        "link_keywords": ("登记", "查询", "公告"),
        "cap": 8,
    },
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fetch(url: str) -> tuple[str, bytes | None, str]:
    """Return (status, body_or_None, note). status is 'ok' or a short code."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            body = response.read()
            if response.status != 200:
                return f"http_{response.status}", None, "non-200"
            return "ok", body, f"{len(body)}B"
    except urllib.error.HTTPError as exc:
        return f"http_{exc.code}", None, str(exc.reason)[:80]
    except Exception as exc:  # noqa: BLE001 - per-URL error capture is the point
        kind = type(exc).__name__
        return "error", None, f"{kind}: {str(exc)[:120]}"


def looks_like_html(body: bytes) -> bool:
    head = body[:512].lower()
    return b"<html" in head or b"<!doctype" in head or b"<div" in head or b"charset" in head


def same_host(url: str, host: str) -> bool:
    return urlparse(url).netloc.lower().endswith(host)


def discover_links(html: str, base_url: str, host: str, keywords: tuple[str, ...]) -> list[str]:
    found: list[str] = []
    for match in re.finditer(r'href=["\']([^"\'#]+)["\']', html):
        target = urljoin(base_url, match.group(1)).split("?")[0]
        if not target.startswith(("http://", "https://")):
            continue
        if not same_host(target, host):
            continue
        if any(word in target for word in keywords) or any(
            word in match.group(0) for word in keywords
        ):
            if target not in found:
                found.append(target)
    return found


def log(entry: dict) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def main() -> int:
    if LOG_PATH.exists():
        LOG_PATH.unlink()
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    ledger = json.loads(LEDGER.read_text(encoding="utf-8"))
    queue: list[tuple[str, str]] = [
        (record["source_id"], record["canonical_url"]) for record in ledger["records"]
    ]
    seen: set[str] = {url for _, url in queue}

    total_fetched = 0
    host_counts: dict[str, int] = {}

    for source_id, url in queue:
        if total_fetched >= MAX_TOTAL:
            log({"ts": now_iso(), "event": "budget_exhausted", "skipped_remaining": len(queue) - total_fetched})
            break
        host = urlparse(url).netloc
        if host_counts.get(host, 0) >= PER_HOST_CAP:
            continue
        status, body, note = fetch(url)
        time.sleep(DELAY_SECONDS)
        total_fetched += 1
        host_counts[host] = host_counts.get(host, 0) + 1
        entry = {
            "ts": now_iso(), "source_id": source_id, "url": url, "host": host,
            "status": status, "note": note,
        }
        if status == "ok" and body and looks_like_html(body):
            digest = hashlib.sha256(body).hexdigest()
            path = OUT_DIR / f"{source_id}.html"
            path.write_bytes(body)
            entry.update({"sha256": digest, "bytes": len(body), "snapshot": str(path.relative_to(REPO))})
        log(entry)

    # Site-internal discovery for the three start pages.
    for host, spec in DISCOVERY_STARTS.items():
        if total_fetched >= MAX_TOTAL:
            break
        status, body, note = fetch(spec["start"])
        time.sleep(DELAY_SECONDS)
        total_fetched += 1
        log({"ts": now_iso(), "source_id": f"disc-{host}", "url": spec["start"],
             "host": host, "status": status, "note": note, "role": "discovery_start"})
        if status != "ok" or not body:
            continue
        html = body.decode("utf-8", "replace")
        links = discover_links(html, spec["start"], host, spec["link_keywords"])
        log({"ts": now_iso(), "event": "discovered_links", "host": host, "count": len(links)})
        fetched_here = 0
        for link in links:
            if fetched_here >= spec["cap"] or total_fetched >= MAX_TOTAL:
                break
            if link in seen:
                continue
            seen.add(link)
            page_status, page_body, page_note = fetch(link)
            time.sleep(DELAY_SECONDS)
            total_fetched += 1
            fetched_here += 1
            entry = {"ts": now_iso(), "source_id": f"disc-{host}-{fetched_here:02d}",
                     "url": link, "host": host, "status": page_status,
                     "note": page_note, "role": "discovered_page"}
            if page_status == "ok" and page_body and looks_like_html(page_body):
                digest = hashlib.sha256(page_body).hexdigest()
                safe = re.sub(r"[^a-z0-9.-]", "_", link.rsplit("/", 1)[-1] or "index")[:60]
                path = OUT_DIR / f"disc-{host}-{safe}.html"
                path.write_bytes(page_body)
                entry.update({"sha256": digest, "bytes": len(page_body),
                              "snapshot": str(path.relative_to(REPO))})
            log(entry)

    summary = {"ts": now_iso(), "event": "done", "total_requests": total_fetched,
               "per_host": host_counts}
    log(summary)
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
