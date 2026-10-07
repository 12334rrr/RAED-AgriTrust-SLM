"""Download the external datasets named in the user's pipeline prompt.

Scope decisions (2026-10-07):
- Mxode/Chinese-QA-AFAF: HF card says CC BY-SA 4.0, but crawl provenance is
  undocumented (datasets survey 2026-10-06 flagged this). Downloaded for
  measurement/KB-candidate use, registered quarantine.
- BAAI/IndustryCorpus2 agriculture subset: anonymous resolve returns 403 ->
  needs an HF token; NOT downloaded automatically (manual step).
- FAO AGRIS: bibliographic API, CC BY 3.0 IGO metadata; sampled via API.
- AgriEval / CROP / LIVED: already acquired locally (see round-1 reports).
- 山东农药安全间隔期: data.shandong.gov.cn returned 503/502 on 2026-10-07 ->
  manual list.

Standard library only; downloads land in data/raw/external/ (Git 外).
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "data" / "raw" / "external"
OUT.mkdir(parents=True, exist_ok=True)
UA = "RAED-AgriTrust-SLM-pipeline/1.0 (academic; contact via repo)"

MXODE_URL = (
    "https://hf-mirror.com/datasets/Mxode/Chinese-QA-Agriculture_Forestry_Animal_Husbandry_Fishery"
    "/resolve/main/Chinese-QA-AFAF-train-v2.parquet"
)


def fetch(url: str, dest: Path, *, timeout: int = 60) -> str:
    if dest.exists() and dest.stat().st_size > 0:
        return f"cached {dest.stat().st_size}B"
    request = urllib.request.Request(url, headers={"User-Agent": UA})
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(request, timeout=timeout) as response, tmp.open("wb") as handle:
        while True:
            chunk = response.read(1 << 20)
            if not chunk:
                break
            handle.write(chunk)
    tmp.replace(dest)
    digest = hashlib.sha256(dest.read_bytes()).hexdigest()[:16]
    return f"ok {dest.stat().st_size}B sha256:{digest}"


def agris_sample() -> str:
    """Sample AGRIS bibliographic records (CC BY 3.0 IGO metadata) via API."""
    dest = OUT / "agris_sample.json"
    if dest.exists():
        return "cached"
    base = "https://api.agramondware.fao.org/agris/search?"
    params = urllib.parse.urlencode({"q": "agriculture pest management china", "size": 200, "from": 0})
    request = urllib.request.Request(base + params, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            data = json.load(response)
        dest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        total = data.get("hits", {}).get("total", {}).get("value", "?")
        return f"ok records_total={total} saved={len(data.get('hits', {}).get('hits', []))}"
    except Exception as exc:  # noqa: BLE001
        return f"error {type(exc).__name__}: {str(exc)[:100]}"


def main() -> int:
    results: dict[str, str] = {}
    print("downloading Mxode Chinese-QA-AFAF (172MB) ...", flush=True)
    try:
        results["mxode_parquet"] = fetch(MXODE_URL, OUT / "mxode-chinese-qa-afaf.parquet", timeout=120)
    except Exception as exc:  # noqa: BLE001
        results["mxode_parquet"] = f"error {type(exc).__name__}: {str(exc)[:100]}"
    print(results["mxode_parquet"], flush=True)

    print("sampling FAO AGRIS API ...", flush=True)
    results["agris"] = agris_sample()
    print(results["agris"], flush=True)

    results["industry_corpus2"] = "NOT_DOWNLOADED: resolve returns 403; requires HF token (manual)"
    (OUT / "README.txt").write_text(
        "\n".join(f"{k}: {v}" for k, v in results.items()), encoding="utf-8"
    )
    print(json.dumps(results, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
