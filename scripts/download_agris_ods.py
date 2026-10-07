"""Download the full AGRIS Open Data Set (ODS), CC-BY-4.0 (declared in-file).

Source: https://agris.fao.org/agris_ods/ — 1,242 provider-subset XML files
listed in the DCAT catalog https://agris.fao.org/ods/AGRIS.ODS.xml.
Each record carries dc:title/dc:description and a stable xml:id, which the
knowledge-base builder maps to KB chunks (license: cc-by-4.0).

Politeness: 0.4 s delay, identifying UA, resumable (skips existing files),
per-file error capture into a JSONL audit log. All files under
data/raw/external/agris_ods/ (Git 外).
"""

from __future__ import annotations

import json
import re
import ssl
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "data" / "raw" / "external" / "agris_ods"
OUT.mkdir(parents=True, exist_ok=True)
LOG = REPO / "data" / "interim" / "agris-download-log.jsonl"
CATALOG = "https://agris.fao.org/ods/AGRIS.ODS.xml"
UA = {"User-Agent": "RAED-AgriTrust-SLM/1.0 (academic; CC-BY-4.0 ODS reuse; contact via repo)"}
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE
DELAY = 1.0
RETRY_DELAYS = (20, 60, 120)  # FAO throttles with HTTP 429; back off and retry


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fetch(url: str) -> bytes:
    last: Exception | None = None
    for delay in (0,) + RETRY_DELAYS:
        if delay:
            time.sleep(delay)
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120, context=CTX)
            return r.read()
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code != 429:
                raise
        except Exception as exc:  # noqa: BLE001
            last = exc
            if not isinstance(exc, (urllib.error.URLError, TimeoutError)):
                raise
    raise last  # type: ignore[misc]


def main() -> int:
    req = urllib.request.Request(CATALOG, headers=UA)
    xml = urllib.request.urlopen(req, timeout=60, context=CTX).read().decode("utf-8", "replace")
    files = sorted(set(re.findall(r"https://agris\.fao\.org/ods/AGRIS\.ODS\.[A-Z0-9]{3}\.xml", xml)))
    print(f"{len(files)} subset files", flush=True)

    total_bytes = 0
    ok = err = skip = 0
    with LOG.open("a", encoding="utf-8") as log:
        for i, url in enumerate(files):
            name = url.rsplit("/", 1)[-1]
            dest = OUT / name
            if dest.exists() and dest.stat().st_size > 0:
                skip += 1
                continue
            try:
                body = fetch(url)
                dest.write_bytes(body)
                total_bytes += len(body)
                ok += 1
                log.write(json.dumps({"ts": now(), "file": name, "status": "ok",
                                      "bytes": len(body)}, ensure_ascii=False) + "\n")
            except Exception as exc:  # noqa: BLE001
                err += 1
                log.write(json.dumps({"ts": now(), "file": name, "status": "error",
                                      "error": str(exc)[:120]}, ensure_ascii=False) + "\n")
            if (i + 1) % 100 == 0:
                print(f"  {i+1}/{len(files)} ok={ok} err={err} skip={skip} "
                      f"downloaded={total_bytes/1e6:.1f}MB", flush=True)
            time.sleep(DELAY)

    print(f"DONE ok={ok} err={err} skip={skip} bytes={total_bytes}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
