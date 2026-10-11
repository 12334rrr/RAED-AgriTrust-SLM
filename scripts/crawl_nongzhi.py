"""农知系统（agri.nais.net.cn）检索结果抓取——基于用户浏览器导出的 cURL 复放。

用法（用户操作一次）：
  1. 在已登录的浏览器里打开 https://agri.nais.net.cn/senior/seniorsearch.html?nt=数据
     （或 unifieds/search.html?searchText=&nt=数据），F12 → Network → 刷新，
     找到返回结果列表/计数的那个 XHR 请求 → 右键 Copy → Copy as cURL (bash)
  2. 把整段 cURL 存入 data/interim/acquire-20261011-01/nongzhi/capture.sh
     （该目录 git 忽略；Cookie 仅本地使用，不打印、不入库、不外传）
  3. 运行：
     PYTHONPATH=src python -X utf8 scripts/crawl_nongzhi.py --dry-run
     PYTHONPATH=src python -X utf8 scripts/crawl_nongzhi.py --max-pages 50

行为：复放捕获请求 → 解析 total → 按 URL/表单里的分页参数翻页；
     间隔 --delay 秒（默认 3s）；结果存 JSONL；计数全部来自实际响应。
"""

from __future__ import annotations

import argparse
import json
import shlex
import sys
import time
import urllib.request
import urllib.parse
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
from _acquire_common import log_setup, now_iso  # noqa: E402

RUN = REPO / "data/interim/acquire-20261011-01/nongzhi"
PAGE_PARAMS = ["pageNo", "page", "curPage", "currentPage", "pageIndex", "start", "offset"]
SIZE_PARAMS = ["pageSize", "limit", "rows", "perPage", "size"]


def parse_curl(text: str):
    """解析浏览器 Copy as cURL (bash)：返回 (method, url, headers, data)。"""
    text = text.strip().rstrip(";")
    # 去掉行继续符的换行差异由 shlex 处理
    tokens = shlex.split(text)
    method, url, headers, data = "GET", None, {}, None
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t in ("-H", "--header"):
            k, _, v = tokens[i + 1].partition(":")
            headers[k.strip()] = v.strip()
            i += 2
        elif t in ("--data", "--data-raw", "--data-binary", "-d"):
            data = tokens[i + 1]
            method = "POST"
            i += 2
        elif t == "-X" or t == "--request":
            method = tokens[i + 1].upper()
            i += 2
        elif t in ("-A", "--user-agent"):
            headers["User-Agent"] = tokens[i + 1]
            i += 2
        elif t in ("-b", "--cookie"):
            headers["Cookie"] = tokens[i + 1]
            i += 2
        elif t == "--compressed":
            i += 1
        elif t == "curl":
            i += 1
        elif t.startswith("$"):
            i += 1
        elif t.startswith("-"):
            i += 1  # 其他 flag 跳过其值由下一个循环决定——保守跳过单个
            if i < len(tokens) and not tokens[i].startswith("-") and t not in ("-s", "-S", "-L", "-k", "-v", "-i"):
                i += 1
        elif t.startswith("http"):
            url = t
            i += 1
        else:
            i += 1
    if url is None:
        raise SystemExit("cURL 里没找到 URL")
    if data is not None and "Content-Type" not in headers and "=" in data:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    return method, url, headers, data


def set_param(qs: str, key: str, value: str) -> str:
    params = urllib.parse.parse_qsl(qs, keep_blank_values=True)
    params = [(k, v) for k, v in params if k != key]
    params.append((key, value))
    return urllib.parse.urlencode(params)


def replay(method: str, url: str, headers: dict, data, delay: float):
    time.sleep(delay)
    req = urllib.request.Request(url, data=data.encode() if isinstance(data, str) else data,
                                 headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = resp.read()
    return body


def find_total(obj, depth=0):
    """在响应 JSON 里找最像总数的大数字字段。"""
    if depth > 6:
        return []
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, (int, float)) and k.lower() in (
                    "total", "totalcount", "totalhits", "count", "numfound", "recordcount", "totalnum"):
                out.append((k, int(v)))
            out.extend(find_total(v, depth + 1))
    elif isinstance(obj, list):
        for v in obj[:5]:
            out.extend(find_total(v, depth + 1))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--curl-file", default=str(RUN / "capture.sh"))
    ap.add_argument("--cookie-file", default=str(RUN / "cookie.txt"),
                    help="备选：只粘贴登录态 Cookie 头（F12→Network→任一请求→Cookie 头整行值）")
    ap.add_argument("--out", default=str(REPO / "data/raw/external/nongzhi/search_results.jsonl"))
    ap.add_argument("--max-pages", type=int, default=0, help="0=按 total 跑满")
    ap.add_argument("--delay", type=float, default=3.0)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    logger = log_setup("crawl_nongzhi", REPO / "data/interim/acquire-20261011-01/logs")
    capture = Path(args.curl_file)
    cookie_file = Path(args.cookie_file)
    if capture.is_file():
        method, url, headers, data = parse_curl(capture.read_text(encoding="utf-8"))
        logger.info("capture: %s %s data=%s", method, url[:120], (data or "")[:120])
    elif cookie_file.is_file():
        cookie = cookie_file.read_text(encoding="utf-8").strip()
        if not cookie:
            print(json.dumps({"error": "cookie_file_empty"}, ensure_ascii=False))
            return 1
        method = "GET"
        url = ("https://agri.nais.net.cn/senior/seniorsearchgo.html?nt="
               + urllib.parse.quote("数据") + "&search_=&searchType=")
        headers = {"User-Agent": "RAED-AgriTrust-Research/1.0 (academic research; "
                                 "contact: raed-automation@users.noreply.github.com)",
                   "Cookie": cookie,
                   "Referer": "https://agri.nais.net.cn/index.html"}
        data = None
        logger.info("cookie mode: GET seniorsearchgo (cookie=%d chars)", len(cookie))
    else:
        print(json.dumps({"error": "no_session_input",
                          "howto": ["方案A：F12→Network→结果 XHR→Copy as cURL(bash)→存 capture.sh",
                                    "方案B：F12→Network→任一 agri.nais.net.cn 请求→复制 Cookie 头整行→存 cookie.txt"]},
                         ensure_ascii=False, indent=1))
        return 1

    # 第一次复放：拿原始响应与 total
    body = replay(method, url, headers, data, 1.0)
    (RUN / "capture_response.bin").write_bytes(body)
    (RUN / "capture_response.html").write_bytes(body)
    parsed = None
    try:
        parsed = json.loads(body.decode("utf-8", "replace"))
    except json.JSONDecodeError:
        pass
    if parsed is not None:
        totals = find_total(parsed)
        print(json.dumps({"replayed": True, "bytes": len(body), "is_json": True,
                          "totals_found": totals[:5]}, ensure_ascii=False, indent=1))
        if args.dry_run:
            return 0
        if not totals:
            print(json.dumps({"error": "total_field_not_found"}, ensure_ascii=False))
            return 1
        field, total = totals[0]
    else:
        # HTML 路径：登录态下检查计数是否已填充
        import re as _re
        text = body.decode("utf-8", "replace")
        m = _re.search(r'共检索到[^0-9]{0,80}?([\d,，\s]{1,20}?)条', _re.sub(r'<[^>]+>', '', text))
        shown = _re.search(r'权限内显示[^0-9]{0,40}?([\d,，\s]{1,20}?)条',
                           _re.sub(r'<[^>]+>', '', text))
        cnt = m.group(1).replace(',', '').replace('，', '').strip() if m else ''
        print(json.dumps({"replayed": True, "bytes": len(body), "is_json": False,
                          "total_text": cnt or None,
                          "shown_text": (shown.group(1).strip() if shown else None),
                          "note": "数字已填充=登录态生效；仍为空=cookie 无效"},
                         ensure_ascii=False, indent=1))
        if args.dry_run:
            return 0
        if not cnt:
            print(json.dumps({"error": "cookie_invalid_or_results_js_rendered",
                              "fallback": "请改用方案A（Copy as cURL），可拿到真实 XHR 端点"},
                             ensure_ascii=False))
            return 1
        total = int(cnt)
        parsed = {"_html_total": total}
        print(json.dumps({"note": "HTML 结果页可解析，进入 HTML 行抽取模式（下一轮实现行解析）"},
                         ensure_ascii=False))
        return 0
    # 找分页参数
    split = urllib.parse.urlsplit(url)
    qs_params = dict(urllib.parse.parse_qsl(split.query, keep_blank_values=True))
    page_key = next((p for p in PAGE_PARAMS if p in qs_params), None)
    size_key = next((p for p in SIZE_PARAMS if p in qs_params), None)
    if data and not page_key:
        form = dict(urllib.parse.parse_qsl(data, keep_blank_values=True))
        page_key = next((p for p in PAGE_PARAMS if p in form), None)
        size_key = size_key or next((p for p in SIZE_PARAMS if p in form), None)
    if not page_key:
        print(json.dumps({"error": "page_param_not_found",
                          "url_params": list(qs_params)[:15],
                          "form_params": list(form)[:15] if data else []}, ensure_ascii=False))
        return 1
    page_size = int(qs_params.get(size_key) or (form.get(size_key) if data and size_key else 0) or 20)
    n_pages = -(-total // page_size)
    if args.max_pages:
        n_pages = min(n_pages, args.max_pages)
    print(json.dumps({"total": total, "field": field, "page_key": page_key,
                      "page_size": page_size, "pages": n_pages,
                      "eta_minutes": round(n_pages * args.delay / 60, 1)}, ensure_ascii=False))

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    stored = 0
    with out.open("a", encoding="utf-8") as f:
        for page in range(1, n_pages + 1):
            if "?" in url or page_key in qs_params:
                new_q = set_param(split.query, page_key, str(page))
                purl = urllib.parse.urlsplit(url)._replace(query=new_q).geturl()
                pdata = data
            else:
                purl = url
                form = dict(urllib.parse.parse_qsl(data, keep_blank_values=True))
                form[page_key] = str(page)
                pdata = urllib.parse.urlencode(form)
            try:
                body = replay(method, purl, headers, pdata, args.delay)
                rows = json.loads(body.decode("utf-8", "replace"))
            except Exception as exc:  # noqa: BLE001
                logger.warning("page=%d failed: %s", page, repr(exc)[:100])
                continue
            # 行抽取：优先常见列表字段，否则把整个响应记一行
            docs = None
            if isinstance(rows, dict):
                for k in ("docLs", "list", "rows", "result", "data", "records"):
                    v = rows.get(k)
                    if isinstance(v, list):
                        docs = v
                        if isinstance(rows.get("data"), dict):
                            for k2 in ("docLs", "list", "rows", "records"):
                                if isinstance(rows["data"].get(k2), list):
                                    docs = rows["data"][k2]
                        break
            elif isinstance(rows, list):
                docs = rows
            if docs is None:
                docs = [rows]
            for d in docs:
                d["_page"] = page
                d["_source_id"] = "nongzhi-nais-search"
                d["_captured_at"] = now_iso()
                f.write(json.dumps(d, ensure_ascii=False) + "\n")
                stored += 1
            f.flush()
            if page % 10 == 0:
                logger.info("page %d/%d stored=%d", page, n_pages, stored)
    print(json.dumps({"stored": stored, "pages": n_pages, "out": str(out)},
                     ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
