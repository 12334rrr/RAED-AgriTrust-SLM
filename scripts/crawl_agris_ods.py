"""AGRIS ODS 增量：目录对比 → 只下新/变文件 → 解析 → 与库内 AGRIS ID 比对出新增。

数据源 D（P1）。本地基线：data/raw/external/agris_ods/（auto-release 前已全量 1242 文件）。
增量判据：DCAT 目录逐文件的 dct:modified vs 本地文件头 dct:modified。
去重：新记录 agris_id 对比 _agris_ods.sqlite 的 library_upstream_ids
（来源：full-unification source_links source=AGRIS-ODS，4,349,040 个 upstream_id）。
许可：CC BY 4.0（文件头 dc:license/dct:license 原样入库）。
断点：files_state 表；--resume 跳过已处理；--dry-run 零下载。
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _acquire_common import (  # noqa: E402
    FetchError, REPO, log_setup, load_config, now_iso, polite_fetch, polite_head,
    run_dirs, write_parquet,
)
from extract_agris_dois import init_db, parse_file  # noqa: E402

MODIFIED_RE = re.compile(r"<dct:modified>([^<]+)</dct:modified>")


def local_modified(path: Path) -> str:
    head = path.open("rb").read(4096).decode("utf-8", "replace")
    m = MODIFIED_RE.search(head)
    return m.group(1).strip() if m else ""


def init_state(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS files_state (
          file TEXT PRIMARY KEY, remote_modified TEXT, local_modified TEXT,
          status TEXT, records INTEGER, downloaded INTEGER, at TEXT);
        """
    )
    conn.commit()
    return conn


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    cfg = load_config()
    rd = run_dirs(cfg, "agris-ods")
    logger = log_setup("crawl_agris_ods", rd["logs"])
    local_dir = REPO / cfg["agris_ods"]["local_dir"]
    state = init_state(rd["interim"] / "_agris_increment_state.sqlite")
    lib = init_db(rd["interim"] / "_agris_ods.sqlite")  # 复用 library_upstream_ids 表

    # 1) 目录
    cat = polite_fetch(cfg["agris_ods"]["catalog"], cfg=cfg, limiter=_RateLimiter(cfg),
                       binary=False, timeout_s=60)
    remote = sorted(set(re.findall(
        r"https://agris\.fao\.org/ods/(AGRIS\.ODS\.[A-Z0-9]{3}\.xml)", cat)))
    # 目录只有顶层 dct:modified，逐文件修改时间不可得 → HEAD 探测远端大小做增量判据
    logger.info("catalog files=%d", len(remote))

    # 2) HEAD 对比远端大小 vs 本地（dry-run 不发 HEAD：仅报告枚举与预估请求量）
    new_files, changed_files, same = [], [], 0
    if args.dry_run:
        est_head = sum(
            1 for n in remote
            if not (local_dir / n).exists() or (local_dir / n).stat().st_size == 0
        ) + len(remote)
        print(json.dumps({
            "mode": "dry-run",
            "catalog_files": len(remote),
            "missing_locally": sum(1 for n in remote if not (local_dir / n).exists()),
            "estimated_requests": {"head_probes": len(remote),
                                   "downloads_if_changed": "由 HEAD 探测决定"},
            "estimated_minutes": round(len(remote) * float(cfg["rate_limit"]["agris_ods"])
                                       / 60, 1),
            "note": "dry-run 仅枚举；HEAD 对比与下载需实跑",
        }, ensure_ascii=False, indent=1))
        return 0

    rl = _RateLimiter(cfg)
    base = cfg["agris_ods"]["base"]

    # HEAD 逐文件对比远端大小 vs 本地（结果缓存进 head_state，--resume 跳过已探测）
    state.executescript(
        """
        CREATE TABLE IF NOT EXISTS head_state (
          file TEXT PRIMARY KEY, remote_size INTEGER, remote_lastmod TEXT,
          local_size INTEGER, verdict TEXT, at TEXT);
        """)
    state.commit()
    probed = {row[0]: (row[1], row[2]) for row in state.execute(
        "SELECT file, remote_size, verdict FROM head_state")}
    new_files, changed_files, same, head_err = [], [], 0, 0
    for i, name in enumerate(remote, 1):
        lp = local_dir / name
        local_size = lp.stat().st_size if lp.exists() else 0
        if not local_size:
            new_files.append(name)
            continue
        if name in probed and probed[name][1] == "ok":
            rsize = probed[name][0]
        else:
            try:
                h = polite_head(base + name, cfg=cfg, limiter=rl, timeout_s=30)
                cl = h.get("content-length", "")
                rsize = int(cl) if cl.isdigit() else -1
                state.execute("INSERT OR REPLACE INTO head_state VALUES (?,?,?,?,?,?)",
                              (name, rsize, h.get("last-modified", ""), local_size,
                               "ok", now_iso()))
                state.commit()
            except FetchError as exc:
                head_err += 1
                state.execute("INSERT OR REPLACE INTO head_state VALUES (?,?,?,?,?,?)",
                              (name, -1, "", local_size, f"head_{exc.reason}", now_iso()))
                state.commit()
                continue
        if rsize >= 0 and rsize != local_size:
            changed_files.append(name)
        else:
            same += 1
        if i % 200 == 0:
            logger.info("head %d/%d new=%d changed=%d same=%d err=%d",
                        i, len(remote), len(new_files), len(changed_files), same, head_err)
    logger.info("diff: new=%d changed=%d same=%d head_err=%d",
                len(new_files), len(changed_files), same, head_err)

    todo = new_files + changed_files
    if args.limit:
        todo = todo[: args.limit]
    dl_ok = dl_err = 0
    for i, name in enumerate(todo, 1):
        dest = local_dir / name
        try:
            body = polite_fetch(base + name, cfg=cfg, limiter=rl, binary=True, timeout_s=180)
            dest.write_bytes(body)
            dl_ok += 1
            state.execute("INSERT OR REPLACE INTO files_state VALUES (?,?,?,?,?,?,?)",
                          (name, "", local_modified(dest),
                           "downloaded", 0, 1, now_iso()))
        except Exception as exc:  # noqa: BLE001
            dl_err += 1
            logger.warning("download %s failed: %s", name, str(exc)[:100])
            state.execute("INSERT OR REPLACE INTO files_state VALUES (?,?,?,?,?,?,?)",
                          (name, "", "",
                           "download_failed", 0, 0, now_iso()))
        state.commit()
        if i % 20 == 0:
            logger.info("download %d/%d ok=%d err=%d", i, len(todo), dl_ok, dl_err)

    # 3) 解析新/变文件 → 与库内 upstream_id 比对
    total_rec = new_rec = updated_rec = 0
    new_rows = []
    lib_count = lib.execute("SELECT COUNT(*) FROM library_upstream_ids").fetchone()[0]
    logger.info("library upstream ids baseline=%d", lib_count)
    for name in todo:
        lp = local_dir / name
        if not lp.exists() or lp.stat().st_size == 0:
            continue
        recs = parse_file(lp)
        total_rec += len(recs)
        fresh = 0
        for r in recs:
            exists = lib.execute(
                "SELECT 1 FROM library_upstream_ids WHERE upstream_id=?", (r["agris_id"],)
            ).fetchone()
            if exists:
                updated_rec += 1  # 库内已有（含更新重下）
            else:
                fresh += 1
                lib.execute("INSERT OR IGNORE INTO library_upstream_ids VALUES (?)",
                            (r["agris_id"],))
                new_rows.append(r)
        total_rec += 0
        state.execute("INSERT OR REPLACE INTO files_state VALUES (?,?,?,?,?,?,?)",
                      (name, "", local_modified(lp), "parsed",
                       len(recs), 1, now_iso()))
        state.commit()
        logger.info("parsed %s records=%d fresh=%d", name, len(recs), fresh)
    new_rec = len(new_rows)
    fields = ["agris_id", "doi", "title", "year", "types", "source", "url", "has_abstract"]
    n_parquet = write_parquet(
        [{**r, "has_abstract": str(r["has_abstract"])} for r in new_rows],
        rd["interim"] / "agris_ods_new_records.parquet", fields)
    summary = {
        "generated_at": now_iso(), "catalog_files": len(remote),
        "downloaded_this_run": dl_ok, "download_failed": dl_err,
        "records_scanned_this_run": total_rec,
        "records_new_vs_library": new_rec, "records_already_in_library": updated_rec,
        "library_baseline": lib_count, "library_after": lib.execute(
            "SELECT COUNT(*) FROM library_upstream_ids").fetchone()[0],
        "parquet_rows": n_parquet,
    }
    (rd["interim"] / "agris_increment_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


class _RLStub:
    pass


def _RateLimiter(cfg: dict):
    from _acquire_common import RateLimiter

    return RateLimiter(float(cfg["rate_limit"]["agris_ods"]))


if __name__ == "__main__":
    sys.exit(main())
