"""ICAMA（中国农药信息网）条款探测：robots.txt + 首页页脚/条款链接。

数据源 E（P2）。规范边界：如站点条款禁止自动采集或出现人机验证 → 立即停止自动化，
转人工申请路径。本探测 ≤2s/请求、最多 3 个请求、无登录、无绕过。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _acquire_common import (  # noqa: E402
    FetchError, log_setup, load_config, now_iso, polite_fetch, RateLimiter, run_dirs,
)

BASE = "https://www.icama.cn/"
FORBID_PATTERNS = [
    ("copyright_no_crawl", r"未经(授权|许可)[^。；;]*不得(转载|复制|采集|抓取|使用)"),
    ("no_crawler", r"禁止(爬虫|自动采集|抓取)"),
    ("robots_disallow_all", None),  # 由 robots 解析判定
]


def parse_robots(text: str) -> dict:
    """极简 robots 解析：对本项目 UA 与 '*' 的 Disallow 规则。"""
    groups: list[dict] = []
    cur: dict = {"agents": [], "disallow": [], "allow": []}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.lower().startswith("user-agent:"):
            if cur["disallow"] or cur["agents"]:
                groups.append(cur)
                cur = {"agents": [], "disallow": [], "allow": []}
            cur["agents"].append(line.split(":", 1)[1].strip())
        elif line.lower().startswith("disallow:"):
            cur["disallow"].append(line.split(":", 1)[1].strip())
        elif line.lower().startswith("allow:"):
            cur["allow"].append(line.split(":", 1)[1].strip())
    if cur["agents"]:
        groups.append(cur)
    star = [g for g in groups if "*" in g["agents"]]
    return {"groups": groups, "star_disallow": star[0]["disallow"] if star else []}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    cfg = load_config()
    rd = run_dirs(cfg, "icama")
    logger = log_setup("probe_icama_terms", rd["logs"])
    if args.dry_run:
        print(json.dumps({"planned_requests": 3, "max_delay_s": 2.0,
                          "note": "robots.txt + 首页 + 至多一个条款页"}, ensure_ascii=False))
        return 0
    rl = RateLimiter(float(cfg["rate_limit"]["icama"]))
    findings: dict = {"checked_at": now_iso(), "requests": []}

    # 1) robots.txt
    robots_url = BASE + "robots.txt"
    try:
        robots = polite_fetch(robots_url, cfg=cfg, limiter=rl, binary=False, timeout_s=30)
        parsed = parse_robots(robots)
        findings["robots"] = {
            "url": robots_url, "exists": True, "star_disallow": parsed["star_disallow"],
            "raw_head": robots[:500],
        }
        logger.info("robots.txt fetched, star_disallow=%s", parsed["star_disallow"])
    except FetchError as exc:
        findings["robots"] = {"url": robots_url, "exists": False, "reason": exc.reason}
        logger.info("robots.txt unavailable (%s) — 默认按无 robots 处理但仍需条款审查", exc.reason)

    # 2) 首页（含 JS 跳转桩跟随：/ -> /portal）
    home = polite_fetch(BASE, cfg=cfg, limiter=rl, binary=False, timeout_s=30)
    redirect_m = re.search(r'window\.location\.href="([^"]+)"', home)
    if redirect_m and len(home) < 500:
        target = redirect_m.group(1)
        logger.info("homepage is JS redirect stub -> %s", target)
        home = polite_fetch(target, cfg=cfg, limiter=rl, binary=False, timeout_s=30)
        findings["homepage_redirect"] = target
    text = re.sub(r"<[^>]+>", " ", home)
    text = re.sub(r"\s+", " ", text)
    hits = []
    for name, pat in FORBID_PATTERNS[:-1]:
        for m in re.finditer(pat, text):
            hits.append({"pattern": name, "quote": m.group(0)})
    links = sorted(set(re.findall(r'href="([^"]*(?:about|term|copyright|声明|条款|法律)[^"]*)"',
                                  home, re.I)))
    findings["homepage"] = {
        "url": BASE, "bytes": len(home),
        "forbidden_hits": hits,
        "terms_links": links[:10],
        "footer_excerpt": text[-1200:],
    }
    logger.info("homepage %dB forbidden_hits=%d terms_links=%d",
                len(home), len(hits), len(links))

    # 3) 至多一个条款页
    if links:
        u = links[0]
        if u.startswith("/"):
            u = BASE.rstrip("/") + u
        try:
            body = polite_fetch(u, cfg=cfg, limiter=rl, binary=False, timeout_s=30)
            t = re.sub(r"<[^>]+>", " ", body)
            t = re.sub(r"\s+", " ", t)
            findings["terms_page"] = {"url": u, "bytes": len(body), "excerpt": t[:3000]}
        except FetchError as exc:
            findings["terms_page"] = {"url": u, "reason": exc.reason}

    blocked = bool(findings.get("robots", {}).get("star_disallow")) or bool(hits)
    findings["automation_allowed_by_terms"] = not blocked
    findings["decision"] = ("stop_automation_use_manual_application" if blocked
                            else "low_freq_query_permitted_by_observed_terms_(not legal advice)")
    out = rd["interim"] / "icama_terms_findings.json"
    out.write_text(json.dumps(findings, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: findings[k] for k in
                      ["checked_at", "automation_allowed_by_terms", "decision"]},
                     ensure_ascii=False, indent=1))
    print("detail ->", str(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
