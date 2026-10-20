"""下载中文维基百科全量转储（multistream bz2，~3.4GB，CC BY-SA 4.0）。

断点续传：HTTP Range + 本地已收字节对齐；20s 退避重试；单实例。
"""

from __future__ import annotations

import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
from _acquire_common import load_config, log_setup  # noqa: E402

DUMP_DATE = "20261001"  # 最近一个已完成快照（md5sums 存在）
BASE = f"https://dumps.wikimedia.org/zhwiki/{DUMP_DATE}"
FILES = [
    ("zhwiki-20261001-pages-articles-multistream.xml.bz2", None),  # 运行时 HEAD 取 total
    ("zhwiki-20261001-categorylinks.sql.gz", None),
    ("zhwiki-20261001-page.sql.gz", None),
    ("zhwiki-20261001-category.sql.gz", None),
]


def main() -> int:
    cfg = load_config()
    logger = log_setup("download_zhwiki", REPO / cfg["paths"]["logs_root"])
    (REPO / "data/raw/external/wikipedia").mkdir(parents=True, exist_ok=True)
    ua = cfg["user_agent_template"].format(contact_email=cfg["contact_email"])
    for fname, _known in FILES:
        dest = REPO / "data/raw/external/wikipedia" / fname
        url = f"{BASE}/{fname}"
        total = None
        while True:
            done = dest.stat().st_size if dest.exists() else 0
            headers = {"User-Agent": ua, "Accept": "*/*"}
            if done:
                headers["Range"] = f"bytes={done}-"
            try:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=180) as resp:
                    cr = resp.headers.get("Content-Range", "")
                    cl = resp.headers.get("Content-Length", "")
                    if cr.rsplit("/", 1)[-1].isdigit():
                        total = int(cr.rsplit("/", 1)[-1])
                    elif cl.isdigit() and resp.status == 200:
                        total = int(cl)
                    mode = "ab" if (done and resp.status == 206) else "wb"
                    logger.info("%s status=%s mode=%s done=%.2fGB total=%s",
                                fname, resp.status, mode, done / 2**30,
                                f"{total / 2**30:.2f}GB" if total else "?")
                    with dest.open(mode) as f:
                        while True:
                            chunk = resp.read(1 << 20)
                            if not chunk:
                                break
                            f.write(chunk)
                            done += len(chunk)
                            if done % (100 << 20) < (1 << 20):
                                logger.info("%.2f / %.2f GB", done / 2**30,
                                            (total or 0) / 2**30)
                if total and done >= total:
                    logger.info("COMPLETE %s %.2f GB", fname, done / 2**30)
                    break
                logger.warning("%s connection closed early at %.2f GB / %s — resume",
                               fname, done / 2**30,
                               f"{total / 2**30:.2f}GB" if total else "?")
            except Exception as exc:  # noqa: BLE001
                logger.warning("%s chunk failed at %.2f GB: %s — retry 20s",
                               fname, done / 2**30, repr(exc)[:90])
                time.sleep(20)
    return 0


if __name__ == "__main__":
    sys.exit(main())
