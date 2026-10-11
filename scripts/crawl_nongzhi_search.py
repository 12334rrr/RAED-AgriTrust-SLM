"""农知系统 unifieds/searchList.html 结构化收割（登录态会话）。

范围决策（2026-10-12）：
  - SpecialService（专题数据）39,499 条全量；
  - casdd（casdd 空查询=4,137 万为全平台索引，含大量非农内容，全量 16 天不可行）
    → 按农业领域关键词分片收割，每查询上限 20,000 条；
  - 统计数据类型未暴露，顺延。
礼貌：3s/请求；会话=用户本人注册账号；结果仅元数据层（题录+摘要）。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
import urllib.parse
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
from _acquire_common import log_setup  # noqa: E402

RUN = REPO / "data/interim/acquire-20261011-01/nongzhi"

DOMAIN_QUERIES = [
    "水稻", "小麦", "玉米", "大豆", "棉花", "油菜", "花生", "蔬菜", "果树", "园艺",
    "病虫害", "农药", "化肥", "肥料", "土壤", "灌溉", "育种", "栽培", "种植制度", "植保",
    "畜禽", "生猪", "奶牛", "家禽", "水产", "养殖", "饲料", "兽药", "农机", "农业机械",
    "农业经济", "农产品质量", "食品安全", "气候变化", "节水农业", "生态农业",
]


def load_cookie() -> str:
    p = RUN / "cookie.txt"
    cookie = p.read_text(encoding="utf-8").strip()
    if not cookie:
        raise SystemExit("cookie.txt 为空")
    return cookie


def search_list(cookie: str, st: str, kw: str, start: int, end: int):
    H = {"User-Agent": "RAED-AgriTrust-Research/1.0 (academic research; "
                       "contact: raed-automation@users.noreply.github.com)",
         "Cookie": cookie, "X-Requested-With": "XMLHttpRequest",
         "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
         "Origin": "https://agri.nais.net.cn",
         "Referer": "https://agri.nais.net.cn/unifieds/search.html"}
    form = {"searchText": kw, "searchType": st, "before_searchText": "", "searchs": "",
            "facetFilter": "", "order_by": "default", "start": str(start), "end": str(end)}
    req = urllib.request.Request(
        "https://agri.nais.net.cn/unifieds/searchList.html",
        data=urllib.parse.urlencode(form).encode(), headers=H, method="POST")
    with urllib.request.urlopen(req, timeout=45) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def harvest(cookie: str, st: str, kw: str, out, seen, per_query_cap: int, delay: float,
            logger) -> int:
    """按 (type, kw) 收割全部分页，返回新增条数。page=1 拿 total。"""
    d = search_list(cookie, st, kw, 1, 100)
    total = int(d.get("total") or 0)
    target = min(total, per_query_cap)
    if not target:
        logger.info("%s|%s total=0 skip", st, kw)
        return 0
    n_new = 0
    start = 1
    while start <= target:
        if start > 1:
            d = search_list(cookie, st, kw, start, 100)
        rows = d.get("data") or []
        if not rows:
            break
        for r in rows:
            gid = r.get("gid") or ""
            if gid and gid in seen:
                continue
            if gid:
                seen.add(gid)
            r["_query_type"] = st
            r["_query_kw"] = kw
            r["_source_id"] = f"nongzhi-{st}"
            r["_captured_at"] = now_iso()
            out.write(json.dumps(r, ensure_ascii=False) + "\n")
            n_new += 1
        out.flush()
        start += 100
        time.sleep(delay)
        if (start // 100) % 20 == 1:
            logger.info("%s|%s %d/%d new=%d", st, kw, min(start, target), target, n_new)
    return n_new


def now_iso():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--types", default="SpecialService,casdd")
    ap.add_argument("--delay", type=float, default=3.0)
    ap.add_argument("--per-query-cap", type=int, default=20000)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    logger = log_setup("crawl_nongzhi_search", REPO / "data/interim/acquire-20261011-01/logs")
    cookie = load_cookie()
    out_path = REPO / "data/raw/external/nongzhi/search_results.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    seen = set()
    if out_path.exists():  # 断点：跳过已收 gid
        for line in out_path.open(encoding="utf-8"):
            try:
                g = json.loads(line).get("gid")
                if g:
                    seen.add(g)
            except json.JSONDecodeError:
                continue
    logger.info("resume with %d known gids", len(seen))
    jobs = []
    if args.dry_run:
        print(json.dumps({"types": args.types.split(","), "domain_queries": len(DOMAIN_QUERIES),
                          "known_gids": len(seen)}, ensure_ascii=False))
        return 0
    stored_total = 0
    with out_path.open("a", encoding="utf-8") as out:
        for st in args.types.split(","):
            kws = [""] if st == "SpecialService" else DOMAIN_QUERIES
            for kw in kws:
                n = harvest(cookie, st, kw, out, seen, args.per_query_cap, args.delay, logger)
                stored_total += n
                logger.info("%s|%s done +%d (cum=%d)", st, kw, n, stored_total)
    print(json.dumps({"stored_total": stored_total, "out": str(out_path)},
                     ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
