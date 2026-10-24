"""DOAJ 中文（及国际）农业 OA 期刊抓取：期刊表 → 中文刊试点 → 文章元数据 → 全文下载。

子命令：
  journals  --dry-run | --resume   主题词拉期刊全表（分页 pageSize=100，间隔 1s）
  articles  --dry-run | --resume [--limit-journals N] [--limit-articles N]
                                   对中文试点期刊逐刊拉文章元数据（issn: 检索）
  fulltext  --dry-run | --resume [--limit N] [--limit-journals N]
                                   下载 fulltext 链接 HTML/PDF 到 data/fulltext/doaj/<issn>/

许可：期刊和文章许可分别保留；缺文章许可不以期刊补全。正文只执行已审核的显式资产计划。
红线：≥1s 间隔；403/人机验证立即停止该 host；失败重试 ≤3；--dry-run 零请求目标。
计数全部来自真实请求与文件。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _acquire_common import (  # noqa: E402
    REPO, ApiCache, Checkpoint, FetchError, HostRateLimiter, has_cjk, log_setup,
    load_config, now_iso, polite_fetch, run_dirs, sha256_hex, write_parquet,
)

PARQUET_FIELDS = [
    "doc_id", "title", "abstract", "doi", "license", "oa_status", "oa_url",
    "local_path", "source_db", "evidence_level", "crawl_time", "source_id",
]


def init_db(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS journals (
          issn TEXT PRIMARY KEY,
          pissn TEXT, eissn TEXT,
          title TEXT, alt_title TEXT, publisher TEXT,
          language TEXT,
          license_type TEXT, license_nc INTEGER, license_nd INTEGER, license_sa INTEGER,
          license_boai INTEGER, license_url TEXT,
          subjects TEXT,
          doaj_url TEXT, from_subjects TEXT, is_cn INTEGER DEFAULT 0, cn_reason TEXT,
          first_seen TEXT);
        CREATE TABLE IF NOT EXISTS articles (
          art_key TEXT PRIMARY KEY,
          issn TEXT NOT NULL, doi TEXT DEFAULT '',
          title TEXT, abstract TEXT, year TEXT, fulltext_url TEXT,
          license_type TEXT,
          doaj_id TEXT, created_date TEXT, fetched_at TEXT);
        CREATE INDEX IF NOT EXISTS idx_articles_issn ON articles(issn);
        CREATE INDEX IF NOT EXISTS idx_articles_doi ON articles(doi) WHERE doi != '';
        CREATE TABLE IF NOT EXISTS fulltext_status (
          art_key TEXT PRIMARY KEY, issn TEXT, url TEXT,
          status TEXT NOT NULL,
          http_status INTEGER, bytes INTEGER, local_path TEXT, reason TEXT,
          attempts INTEGER DEFAULT 0, updated_at TEXT);
        CREATE TABLE IF NOT EXISTS journal_article_total (issn TEXT PRIMARY KEY, total INTEGER);
        CREATE TABLE IF NOT EXISTS blocked_hosts (host TEXT PRIMARY KEY, reason TEXT, at TEXT);
        """
    )
    conn.commit()
    return conn


def doaj_get(cfg: dict, cache: ApiCache, path_qs: str) -> dict:
    url = cfg["doaj"]["base_api"] + path_qs
    key = "doaj:" + path_qs
    hit = cache.get(key)
    if hit is not None:
        return hit
    limiter = _doaj_limiter(cfg)
    body = polite_fetch(url, cfg=cfg, limiter=limiter, binary=False, timeout_s=60)
    data = json.loads(body)
    cache.put(key, data)
    return data


_DOAJ_RL = {}


def _doaj_limiter(cfg: dict):
    from _acquire_common import RateLimiter

    key = "doaj"
    if key not in _DOAJ_RL:
        _DOAJ_RL[key] = RateLimiter(float(cfg["rate_limit"]["doaj_api"]))
    return _DOAJ_RL[key]


def classify_cn(jr: dict) -> tuple[int, str]:
    """中文刊判定：language 含 ZH/ZHO/CHI 或 title/alt_title/publisher 含 CJK。"""
    lang = [str(x).upper() for x in (jr.get("language") or [])]
    if any(x in ("ZH", "ZHO", "CHI", "CHINESE", "ZH-HANS", "ZH-HANT") for x in lang):
        return 1, "language:" + ",".join(lang)
    for fld in ("title", "alt_title", "publisher"):
        v = jr.get(fld)
        if isinstance(v, list):
            v = ";".join(str(x) for x in v)
        if has_cjk(str(v or "")):
            return 1, f"cjk:{fld}"
    return 0, ""


def upsert_journal(conn: sqlite3.Connection, jr: dict, subject: str) -> str | None:
    jb = jr.get("bibjson", {})
    pissn = (jb.get("pissn") or "").strip()
    eissn = (jb.get("eissn") or "").strip()
    issn = pissn or eissn
    if not issn:
        return None
    lic = (jb.get("license") or [{}])[0]
    title = jb.get("title") or ""
    alt = jb.get("alt_title") or ""
    if isinstance(alt, list):
        alt = ";".join(str(x) for x in alt)
    is_cn, cn_reason = classify_cn(jb)
    subjects = json.dumps([s.get("term") for s in (jb.get("subject") or []) if s.get("term")],
                          ensure_ascii=False)
    lang_field = jb.get("language")
    if not isinstance(lang_field, (list, tuple)):
        lang_field = [lang_field] if lang_field else []
    pub = jb.get("publisher")
    if isinstance(pub, dict):
        pub_name = pub.get("name") or ""
        pub_country = pub.get("country") or ""
    else:
        pub_name = str(pub or "")
        pub_country = ""
    conn.execute(
        """
        INSERT INTO journals (issn, pissn, eissn, title, alt_title, publisher, language,
          license_type, license_nc, license_nd, license_sa, license_boai, license_url,
          subjects, doaj_url, from_subjects, is_cn, cn_reason, first_seen)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(issn) DO UPDATE SET
          from_subjects = from_subjects || CASE
            WHEN instr(from_subjects, ?) = 0 THEN ? ELSE '' END,
          is_cn = MAX(is_cn, excluded.is_cn),
          cn_reason = CASE WHEN excluded.is_cn=1 THEN excluded.cn_reason ELSE cn_reason END
        """,
        (issn, pissn, eissn, title, alt, f"{pub_name}|{pub_country}" if pub_country else pub_name,
         json.dumps(lang_field, ensure_ascii=False), lic.get("type"),
         int(bool(lic.get("NC"))), int(bool(lic.get("ND"))), int(bool(lic.get("SA"))),
         int(bool(lic.get("BOAI"))), lic.get("url") or "", subjects,
         f"https://doaj.org/toc/{issn}" if eissn else f"https://doaj.org/toc/{pissn}",
         subject, is_cn, cn_reason, now_iso(), subject, "," + subject),
    )
    return issn


def cmd_journals(cfg: dict, rd: dict, cache: ApiCache, conn: sqlite3.Connection,
                 logger, dry_run: bool, resume: bool) -> int:
    subjects = cfg["doaj"]["subjects"]
    page_size = int(cfg["doaj"]["page_size"])
    ck = Checkpoint(rd["interim"] / "_doaj_journals_checkpoint.json")
    totals = {}
    if dry_run:
        print(json.dumps({"mode":"dry-run","network_requests":0,"subjects":subjects,"totals":"not_probed"}))
        return 0
    # Live discovery probes
    for subj in subjects:
        q = urllib.parse.quote(f'bibjson.subject.term:"{subj}"')
        try:
            first = doaj_get(cfg, cache, f"/search/journals/{q}?pageSize=1")
            totals[subj] = int(first.get("total") or 0)
        except FetchError as exc:
            totals[subj] = 0
            logger.warning("subject=%s probe failed reason=%s", subj, exc.reason)
    est_requests = sum(-(-t // page_size) for t in totals.values() if t)
    print(json.dumps({
        "mode": "dry-run" if dry_run else "journals",
        "subject_totals": totals,
        "estimated_api_requests": est_requests,
        "estimated_minutes": round(est_requests * float(cfg["rate_limit"]["doaj_api"]) / 60, 1),
        "politeness_s": cfg["rate_limit"]["doaj_api"],
    }, ensure_ascii=False, indent=1))
    if dry_run:
        return 0
    # 实拉
    n_new = 0
    for subj in subjects:
        if totals.get(subj, 0) == 0:
            logger.info("subject=%s total=0 skip reason=no_result", subj)
            continue
        q = urllib.parse.quote(f'bibjson.subject.term:"{subj}"')
        start_page = 1
        if resume and ck.data.get("journals", {}).get(subj):
            start_page = ck.data["journals"][subj]
        page = start_page
        while True:
            data = doaj_get(cfg, cache, f"/search/journals/{q}?pageSize={page_size}&page={page}")
            results = data.get("results") or []
            for jr in results:
                if upsert_journal(conn, jr, subj):
                    n_new += 1
            conn.commit()
            logger.info("subject=%s page=%d got=%d upserts=%d", subj, page, len(results), n_new)
            ck.data.setdefault("journals", {})[subj] = page + 1
            ck.save()
            if page * page_size >= int(data.get("total") or 0) or not results:
                break
            page += 1
    n_all = conn.execute("SELECT COUNT(*) FROM journals").fetchone()[0]
    n_cn = conn.execute("SELECT COUNT(*) FROM journals WHERE is_cn=1").fetchone()[0]
    # 期刊 parquet + 中文刊清单
    rows = []
    for row in conn.execute(
            "SELECT issn,title,publisher,language,license_type,license_url,is_cn,cn_reason,"
            "subjects,doaj_url FROM journals"):
        rows.append({"issn": row[0], "title": row[1], "publisher": row[2],
                     "language": row[3], "license_type": row[4], "license_url": row[5],
                     "is_cn": row[6], "cn_reason": row[7], "subjects": row[8],
                     "doaj_url": row[9]})
    write_parquet([dict(r) for r in rows], rd["interim"] / "doaj_journals.parquet",
                  ["issn", "title", "publisher", "language", "license_type", "license_url",
                   "is_cn", "cn_reason", "subjects", "doaj_url"])
    cn = [r for r in rows if r["is_cn"]]
    (rd["interim"] / "cn_journals.json").write_text(
        json.dumps(cn, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"journals_total": n_all, "cn_journals": n_cn,
                      "subject_results": totals}, ensure_ascii=False, indent=1))
    return 0


def pick_pilot(conn: sqlite3.Connection, cap: int) -> list[str]:
    """中文刊试点：优先有 license 的；ISSN 排序取前 cap 个（可复现）。"""
    rows = conn.execute(
        "SELECT issn FROM journals WHERE is_cn=1 AND license_type IS NOT NULL ORDER BY issn"
    ).fetchall()
    issns = [r[0] for r in rows]
    if cap:
        issns = issns[:cap]
    return issns


def cmd_articles(cfg: dict, rd: dict, cache: ApiCache, conn: sqlite3.Connection,
                 logger, dry_run: bool, resume: bool, limit_journals: int,
                 limit_articles: int) -> int:
    cap = int(cfg["doaj"]["cn_pilot_journals"])
    issns = pick_pilot(conn, cap)
    if limit_journals:
        issns = issns[:limit_journals]
    if not issns:
        print(json.dumps({"error": "no_cn_pilot", "hint": "先运行 journals 子命令"},
                         ensure_ascii=False))
        return 1
    if dry_run:
        print(json.dumps({"mode":"dry-run","network_requests":0,"pilot_issns":issns}))
        return 0
    # Live discovery probes
    totals = {}
    for issn in issns:
        row = conn.execute("SELECT total FROM journal_article_total WHERE issn=?", (issn,)).fetchone()
        if row:
            totals[issn] = row[0]
            continue
        try:
            q = urllib.parse.quote(f"issn:{issn}")
            data = doaj_get(cfg, cache, f"/search/articles/{q}?pageSize=1")
            totals[issn] = int(data.get("total") or 0)
            conn.execute("INSERT OR REPLACE INTO journal_article_total VALUES (?,?)",
                         (issn, totals[issn]))
            conn.commit()
        except FetchError as exc:
            totals[issn] = 0
            logger.warning("issn=%s total probe failed reason=%s", issn, exc.reason)
    req_est = sum(-(-t // int(cfg["doaj"]["page_size"])) for t in totals.values())
    lic_missing = conn.execute(
        "SELECT COUNT(*) FROM journals WHERE is_cn=1 AND license_type IS NULL").fetchone()[0]
    print(json.dumps({
        "mode": "dry-run" if dry_run else "articles",
        "pilot_issns": issns,
        "article_totals": totals,
        "articles_total": sum(totals.values()),
        "estimated_api_requests": req_est,
        "estimated_minutes": round(req_est * float(cfg["rate_limit"]["doaj_api"]) / 60, 1),
        "cn_journals_without_license": lic_missing,
    }, ensure_ascii=False, indent=1))
    if dry_run:
        return 0
    # resume 语义：所有已抓页面都在 api_cache（doaj_get 命中缓存零请求零延迟），
    # INSERT OR IGNORE 保证幂等；故重跑即续跑，不另设 page 断点。
    page_size = int(cfg["doaj"]["page_size"])
    delay = float(cfg["rate_limit"]["doaj_api"])
    paging_window = 1000  # DOAJ 限制 page*pageSize<=1000，深分页按年细分
    total_stored = 0
    skipped = []
    for issn in issns:
        total = totals.get(issn, 0)
        if not total:
            logger.info("issn=%s articles=0 skip reason=no_articles", issn)
            continue
        lic_row = conn.execute("SELECT license_type FROM journals WHERE issn=?", (issn,)).fetchone()
        lic_type = lic_row[0] if lic_row else None
        stored_this = 0

        def _store_page(query: str, page: int, label: str) -> bool:
            nonlocal stored_this
            data = doaj_get(cfg, cache,
                            f"/search/articles/{urllib.parse.quote(query)}"
                            f"?pageSize={page_size}&page={page}")
            results = data.get("results") or []
            for rec in results:
                jb = rec.get("bibjson", {})
                doi = ""
                for ident in jb.get("identifier") or []:
                    if ident.get("type") == "doi":
                        doi = ident.get("value", "")
                ft = ""
                for link in jb.get("link") or []:
                    if link.get("type") == "fulltext":
                        ft = link.get("url", "")
                art_key = rec.get("id") or sha256_hex(
                    f"{issn}|{doi}|{jb.get('title','')}".encode())[:24]
                conn.execute(
                    """INSERT OR IGNORE INTO articles (art_key,issn,doi,title,abstract,year,
                       fulltext_url,license_type,doaj_id,created_date,fetched_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    (art_key, issn, doi, (jb.get("title") or ""),
                     (jb.get("abstract") or ""), str(jb.get("year") or ""), ft,
                     json.dumps(jb.get("license"), ensure_ascii=False) if jb.get("license") else None,
                     rec.get("id"), rec.get("created_date"), now_iso()))
                stored_this += 1
            conn.commit()
            logger.info("issn=%s %s page=%d got=%d stored=%d",
                        issn, label, page, len(results), stored_this)
            if limit_articles and stored_this >= limit_articles:
                logger.info("issn=%s reached limit-articles=%d (calibration)", issn,
                            limit_articles)
                return False
            return bool(results) and page * page_size < int(data.get("total") or 0)

        if total <= paging_window:
            page = 1
            cont = True
            while cont:
                cont = _store_page(f"issn:{issn}", page, "plain")
                page += 1
                time_sleep(delay)
        else:
            # 深分页：按年细分；单年仍超窗则按月；仍超窗记 skipped
            covered = 0
            for year in range(1900, 2027):
                yq = f"issn:{issn} AND bibjson.year:{year}"
                try:
                    ydata = doaj_get(cfg, cache,
                                     f"/search/articles/{urllib.parse.quote(yq)}?pageSize=1")
                except FetchError as exc:
                    logger.warning("issn=%s year=%s probe failed reason=%s",
                                   issn, year, exc.reason)
                    continue
                yt = int(ydata.get("total") or 0)
                if yt == 0:
                    continue
                if yt <= paging_window:
                    page = 1
                    cont = True
                    while cont:
                        cont = _store_page(yq, page, f"y{year}")
                        page += 1
                        time_sleep(delay)
                    covered += yt
                else:
                    done_m = 0
                    for month_name in ("January", "February", "March", "April", "May",
                                       "June", "July", "August", "September", "October",
                                       "November", "December"):
                        mq = f"{yq} AND bibjson.month:{month_name}"
                        mdata = doaj_get(cfg, cache, f"/search/articles/"
                                         f"{urllib.parse.quote(mq)}?pageSize=1")
                        mt = int(mdata.get("total") or 0)
                        if mt == 0:
                            continue
                        if mt > paging_window:
                            skipped.append({"issn": issn, "year": year, "month": month_name,
                                            "count": mt, "reason": "paging_window_exhausted"})
                            continue
                        page = 1
                        cont = True
                        while cont:
                            cont = _store_page(mq, page, f"y{year}m{month_name[:3]}")
                            page += 1
                            time_sleep(delay)
                        done_m += mt
                    covered += min(done_m, yt)
                if limit_articles and stored_this >= limit_articles:
                    break
            if covered < total:
                skipped.append({"issn": issn, "shortfall": total - covered,
                                "reason": "year_window_split_incomplete"})
        total_stored += stored_this
        logger.info("issn=%s done stored=%d (total=%d)", issn, stored_this, total)
    n_art = conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
    if skipped:
        (rd["interim"] / "articles_skipped.json").write_text(
            json.dumps(skipped, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"articles_in_db": n_art, "stored_this_run": total_stored,
                      "skipped": skipped}, ensure_ascii=False, indent=1))
    return 0


def time_sleep(seconds: float):
    import time as _t
    _t.sleep(seconds)


def cmd_fulltext(cfg: dict, rd: dict, cache: ApiCache, conn: sqlite3.Connection,
                 logger, dry_run: bool, resume: bool, limit: int, limit_journals: int) -> int:
    ft_dir = rd["fulltext"]
    limiter = HostRateLimiter(float(cfg["rate_limit"]["fulltext_download"]),
                              float(cfg["rate_limit"]["per_host_min_interval"]))
    ft_attempts = int(cfg["retry"].get("fulltext_max_attempts", 3))
    # 候选：试点期刊、有 fulltext_url、尚未 ok
    issns = pick_pilot(conn, int(cfg["doaj"]["cn_pilot_journals"]))
    if limit_journals:
        issns = issns[:limit_journals]
    ph = ",".join("?" * len(issns))
    rows = conn.execute(
        f"""SELECT a.art_key,a.issn,a.fulltext_url,a.doi,a.title FROM articles a
            LEFT JOIN fulltext_status s ON s.art_key=a.art_key
            WHERE a.issn IN ({ph}) AND a.fulltext_url != ''
              AND COALESCE(s.status,'') != 'ok'
            ORDER BY a.issn, a.art_key""",
        issns).fetchall()
    # 跳过重试超限的
    rows = [r for r in rows if _attempts(conn, r[0]) < ft_attempts] if resume else rows
    blocked = {row[0] for row in conn.execute("SELECT host FROM blocked_hosts")}
    rows = [r for r in rows if urllib.parse.urlsplit(r[2]).netloc.lower() not in blocked]
    n_no_url = conn.execute(
        f"SELECT COUNT(*) FROM articles WHERE issn IN ({ph}) AND fulltext_url=''", issns
    ).fetchone()[0]
    est = {"candidates": len(rows), "no_fulltext_url": n_no_url,
           "blocked_hosts_tracked": len(blocked),
           "estimated_minutes": round(len(rows) * float(
               cfg["rate_limit"]["fulltext_download"]) / 60, 1)}
    print(json.dumps({"mode": "dry-run" if dry_run else "fulltext", **est},
                     ensure_ascii=False, indent=1))
    if dry_run:
        return 0
    ok = fail = blocked_n = skipped_n = 0
    consec_fail: dict[str, int] = {}
    HOST_FAIL_BREAK = 20  # 同 host 连续失败熔断：礼貌停止，不继续轰击
    for art_key, issn, url, doi, title in rows:
        host = urllib.parse.urlsplit(url).netloc.lower()
        if host in blocked:
            _mark(conn, art_key, issn, url, "skipped", None, 0, "",
                  "host_blocked_after_repeated_failures")
            skipped_n += 1
            continue
        ext = ".pdf" if url.lower().endswith(".pdf") else ".html"
        dest = ft_dir / issn / (sha256_hex(url.encode())[:16] + ext)
        status, http, nbytes, reason = "failed", None, 0, ""
        try:
            body = polite_fetch(url, cfg=cfg, limiter=limiter, binary=True, timeout_s=90,
                                max_attempts=ft_attempts)
            head = body[:5]
            if dest.suffix == ".html" and head.startswith(b"%PDF-"):
                dest = dest.with_suffix(".pdf")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(body)
            status, http, nbytes = "ok", 200, len(body)
            ok += 1
            consec_fail[host] = 0
        except FetchError as exc:
            status, http, reason = (
                "blocked" if exc.reason == "forbidden" else "failed",
                exc.status, exc.reason)
            if exc.reason == "forbidden":
                conn.execute("INSERT OR REPLACE INTO blocked_hosts VALUES (?,?,?)",
                             (host, "403/401 forbidden", now_iso()))
                blocked.add(host)
                blocked_n += 1
            fail += 1
            consec_fail[host] = consec_fail.get(host, 0) + 1
            if consec_fail[host] >= HOST_FAIL_BREAK:
                conn.execute("INSERT OR REPLACE INTO blocked_hosts VALUES (?,?,?)",
                             (host, f"{consec_fail[host]} consecutive failures "
                                    f"(last http={http}, reason={reason})", now_iso()))
                blocked.add(host)
                blocked_n += 1
                logger.warning("host=%s circuit-break after %d consecutive failures "
                               "(reason=%s) — 后续条目记 skipped", host,
                               consec_fail[host], reason)
        _mark(conn, art_key, issn, url, status, http, nbytes,
              str(dest) if status == "ok" else "", reason)
        if ok and ok % 100 == 0:
            logger.info("progress ok=%d fail=%d blocked_hosts=%d", ok, fail, len(blocked))
        if limit and (ok + fail) >= limit:
            logger.info("reached --limit=%d (calibration stop)", limit)
            break
    # 统一 parquet 输出（含既有 ok 行）
    out_rows = []
    for row in conn.execute(
            """SELECT a.art_key,a.title,a.abstract,a.doi,a.license_type,'gold' AS oa_status,
                      a.fulltext_url,COALESCE(s.local_path,''),'DOAJ',s.status,a.issn
               FROM articles a
               JOIN journals j ON j.issn=a.issn
               LEFT JOIN fulltext_status s ON s.art_key=a.art_key
               WHERE a.issn IN (""" + ",".join("?" * len(issns)) + ")", issns):
        out_rows.append({
            "doc_id": "doaj-" + row[0], "title": row[1], "abstract": row[2], "doi": row[3],
            "license": row[4] or "unknown", "oa_status": "gold", "oa_url": row[5],
            "local_path": row[6], "source_db": "DOAJ",
            "evidence_level": "fulltext" if row[7] == "ok" else
                              ("abstract_only" if (row[2] or row[1]) else "metadata_only"),
            "crawl_time": now_iso(),
            "source_id": "doaj-journal-" + row[10],
            "ft_status": row[9],
        })
    n = write_parquet(out_rows, rd["interim"] / "doaj_fulltext_records.parquet", PARQUET_FIELDS)
    summary = {"downloaded_this_run": ok, "failed_this_run": fail,
               "skipped_this_run": skipped_n, "newly_blocked_hosts": blocked_n,
               "parquet_rows": n}
    logger.info("done %s", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


def _attempts(conn: sqlite3.Connection, art_key: str) -> int:
    row = conn.execute("SELECT attempts FROM fulltext_status WHERE art_key=?", (art_key,)).fetchone()
    return row[0] if row else 0


def _mark(conn: sqlite3.Connection, art_key, issn, url, status, http, nbytes, path, reason):
    conn.execute(
        """INSERT INTO fulltext_status (art_key,issn,url,status,http_status,bytes,local_path,
           reason,attempts,updated_at) VALUES (?,?,?,?,?,?,?,?,1,?)
           ON CONFLICT(art_key) DO UPDATE SET status=excluded.status,
             http_status=excluded.http_status, bytes=excluded.bytes,
             local_path=excluded.local_path, reason=excluded.reason,
             attempts=attempts+1, updated_at=excluded.updated_at""",
        (art_key, issn, url, status, http, nbytes, path, reason, now_iso()))
    conn.commit()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=["journals", "articles", "fulltext"])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="fulltext 校准：最多处理 N 条")
    ap.add_argument("--limit-journals", type=int, default=0, help="校准：只处理前 N 刊")
    ap.add_argument("--limit-articles", type=int, default=0, help="校准：每刊最多 N 条")
    ap.add_argument("--asset-plan", type=Path, help="versioned article-level reviewed acquisition plan")
    args = ap.parse_args()
    if args.dry_run:
        print(json.dumps({"mode":"dry-run","network_requests":0,"command":args.command}))
        return 0
    if args.command == "fulltext":
        if not args.asset_plan:
            ap.error("Fulltext requires --asset-plan; journal/OA flags do not grant publisher rights")
        sys.path.insert(0, str(REPO / "src"))
        from raed_agritrust.acquisition import Queue
        result = Queue(REPO, json.loads(args.asset_plan.read_text())).run()
        print(json.dumps({k:v for k,v in result.items() if k != "objects"}))
        return 0

    cfg = load_config()
    rd = run_dirs(cfg, "doaj")
    logger = log_setup(f"crawl_doaj.{args.command}", rd["logs"])
    cache = ApiCache(rd["interim"] / "_doaj_api_cache.sqlite")
    conn = init_db(rd["interim"] / "_doaj_state.sqlite")
    if args.command == "journals":
        rc = cmd_journals(cfg, rd, cache, conn, logger, args.dry_run, args.resume)
    elif args.command == "articles":
        rc = cmd_articles(cfg, rd, cache, conn, logger, args.dry_run, args.resume,
                          args.limit_journals, args.limit_articles)
    else:
        rc = cmd_fulltext(cfg, rd, cache, conn, logger, args.dry_run, args.resume,
                          args.limit, args.limit_journals)
    cache.close()
    conn.close()
    return rc


if __name__ == "__main__":
    sys.exit(main())
