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
    # 大田作物
    "水稻", "小麦", "玉米", "大豆", "棉花", "油菜", "花生", "马铃薯", "甘薯", "高粱",
    "谷子", "大麦", "荞麦", "燕麦", "甘蔗", "甜菜", "烟草", "茶树", "蚕桑", "麻类", "苜蓿",
    # 蔬菜 园艺
    "蔬菜", "白菜", "甘蓝", "番茄", "黄瓜", "辣椒", "茄子", "菜豆", "萝卜", "胡萝卜",
    "芹菜", "韭菜", "菠菜", "西瓜", "甜瓜", "苹果", "梨", "桃", "葡萄", "柑橘",
    "香蕉", "荔枝", "龙眼", "芒果", "枣", "柿子", "核桃", "食用菌",
    # 植保
    "病虫害", "害虫", "病害", "杂草", "鼠害", "植保", "农药", "杀虫剂", "杀菌剂", "除草剂",
    "生物防治", "天敌", "疫情测报", "小麦条锈病", "稻瘟病", "稻飞虱", "玉米螟", "棉铃虫",
    "草地贪夜蛾", "蝗虫", "蚜虫", "红蜘蛛", "霜霉病", "白粉病", "炭疽病", "软腐病",
    "根腐病", "病毒病",
    # 土壤 肥料 灌溉
    "土壤", "肥料", "化肥", "有机肥", "复合肥", "测土配方施肥", "水肥一体化", "灌溉",
    "节水灌溉", "滴灌", "喷灌", "旱作", "耕地质量", "盐碱地", "秸秆还田", "保护性耕作",
    "土壤墒情",
    # 育种 栽培 产后
    "育种", "品种", "选育", "杂交种", "制种", "栽培", "播种", "育苗", "移栽", "密植",
    "田间管理", "收获", "储藏", "保鲜", "种子检验", "品种审定", "种质资源",
    # 畜牧 水产 兽医
    "生猪", "肉牛", "奶牛", "羊", "蛋鸡", "肉鸡", "鸭", "鹅", "兔", "蜜蜂",
    "水产养殖", "鱼类", "虾", "蟹", "贝类", "藻类", "网箱养殖", "饲料", "饲草", "青贮",
    "兽药", "疫苗", "动物疫病", "非洲猪瘟", "禽流感", "口蹄疫",
    # 机械 经济 其他
    "农业机械", "收获机械", "植保机械", "灌溉设备", "智慧农业", "数字农业", "遥感",
    "农产品加工", "农产品市场", "农业经济", "合作社", "家庭农场", "高标准农田",
    "高效农业", "生态农业", "循环农业", "有机农业", "绿色食品", "农产品质量安全",
    "残留检测", "气象灾害", "干旱", "洪涝", "冻害",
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
            logger, progress: dict) -> int:
    """按 (type, kw) 收割全部分页，返回新增条数。从 progress 记录的偏移续跑。"""
    key = f"{st}|{kw}"
    d = search_list(cookie, st, kw, 1, 100)
    total = int(d.get("total") or 0)
    if total == 0:
        # 疑似限流软封锁：冷却 5 分钟后重试一次
        logger.info("%s|%s total=0 — cooldown 300s then retry once", st, kw)
        time.sleep(300)
        d = search_list(cookie, st, kw, 1, 100)
        total = int(d.get("total") or 0)
    target = total if per_query_cap <= 0 else min(total, per_query_cap)
    if not target:
        logger.info("%s|%s target=0 skip (total=%d)", st, kw, total)
        return 0
    n_new = 0
    zero_streak = 0
    start = int(progress.get(key, 0)) + 1
    if start > 1:
        logger.info("%s|%s resume from offset %d (total=%d)", st, kw, start, total)
        d = search_list(cookie, st, kw, start, 100)
    while start <= target:
        if start > 1:
            d = search_list(cookie, st, kw, start, 100)
        rows = d.get("data") or []
        if not rows:
            break
        new_this_page = 0
        for r in rows:
            gid = r.get("gid") or ""
            if gid and gid in seen:
                continue
            new_this_page += 1
            if gid:
                seen.add(gid)
            r["_query_type"] = st
            r["_query_kw"] = kw
            r["_source_id"] = f"nongzhi-{st}"
            r["_captured_at"] = now_iso()
            out.write(json.dumps(r, ensure_ascii=False) + "\n")
            n_new += 1
        out.flush()
        progress[key] = start + 100 - 1
        try:
            (RUN / "progress.json").write_text(
                json.dumps(progress, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
        start += 100
        if new_this_page == 0:
            zero_streak += 1
            if zero_streak >= 3:  # 连续 3 页全为已知记录 → 已覆盖区，跳到下一查询
                logger.info("%s|%s early-stop at start=%d (covered region)", st, kw, start)
                break
        else:
            zero_streak = 0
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
    ap.add_argument("--per-query-cap", type=int, default=0)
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
    progress = {}
    prog_path = RUN / "progress.json"
    if prog_path.exists():
        try:
            progress = json.loads(prog_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            progress = {}
    # 启动自检：会话有效性探针
    probe = search_list(cookie, "casdd", "水稻", 1, 3)
    if int(probe.get("total") or 0) == 0:
        logger.error("启动自检失败：探针 total=0，会话无效或被限流，退出（resume 可续）")
        return 1
    logger.info("startup probe OK: 水稻 total=%d", int(probe["total"]))
    jobs = []
    if args.dry_run:
        print(json.dumps({"types": args.types.split(","), "domain_queries": len(DOMAIN_QUERIES),
                          "known_gids": len(seen)}, ensure_ascii=False))
        return 0
    stored_total = 0
    zero_streak_q = 0  # 连续 total=0 的查询数 → 疑似软封锁，立即中止避免空转
    with out_path.open("a", encoding="utf-8") as out:
        for st in args.types.split(","):
            kws = [""] if st == "SpecialService" else DOMAIN_QUERIES
            for kw in kws:
                n = harvest(cookie, st, kw, out, seen, args.per_query_cap, args.delay,
                            logger, progress)
                stored_total += n
                if n == 0 and stored_total == 0:
                    zero_streak_q += 1
                else:
                    zero_streak_q = 0
                logger.info("%s|%s done +%d (cum=%d)", st, kw, n, stored_total)
                if zero_streak_q >= 5:
                    logger.error("连续 %d 个查询 total=0 — 疑似会话失效/软封锁，中止（resume 可续）",
                                 zero_streak_q)
                    return 1
    print(json.dumps({"stored_total": stored_total, "out": str(out_path)},
                     ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
