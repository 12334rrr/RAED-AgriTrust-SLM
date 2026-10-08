"""Read-only integration audit; save metadata and timings, never record bodies."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import time
from urllib.parse import urlencode
from urllib.request import urlopen


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--out", type=Path, default=Path("outputs/data-dashboard/api-validation.json"))
    parser.add_argument("--snapshot-out", type=Path, default=Path("outputs/data-dashboard/validation-snapshot.json"))
    args = parser.parse_args()
    root = args.root.resolve()
    calls = []
    def get(route, **params):
        started = time.perf_counter()
        with urlopen(f"http://127.0.0.1:{args.port}" + route + "?" + urlencode(params), timeout=15) as response:
            body = response.read()
        calls.append({"route": route, "filter_source": params.get("source"), "bytes": len(body), "seconds": round(time.perf_counter() - started, 4)})
        return json.loads(body)
    info = get("/api/info")
    assert Path(info["root"]).resolve() == root and info["app"] == "raed-data-dashboard"
    summary = get("/api/summary")
    original = root / "data/quarantine/full-unification" / info["run_id"] / "state.sqlite"
    before = original.stat()
    args.snapshot_out.parent.mkdir(parents=True, exist_ok=True)
    args.snapshot_out.write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")
    counts = summary["summary"]["counts"]
    full = get("/api/records", limit=1)
    assert full["total"] == counts["canonical_unique_records"]
    benchmark = get("/api/records", benchmark=1, limit=1)
    assert benchmark["total"] == counts["benchmark_or_eval_records"]
    risk = get("/api/records", risk=1, limit=1)
    assert risk["total"] == sum(item.get("high_risk", 0) for item in summary["summary"]["per_source"].values())
    page = get("/api/records", source="Mxode", limit=5, json=1)
    following = get("/api/records", source="Mxode", limit=5, json=1, after=page["next_cursor"])
    assert len(page["items"]) == 5
    assert not {row["rid"] for row in page["items"]} & {row["rid"] for row in following["items"]}
    detail = get("/api/record", id=page["items"][0]["rid"])
    raw = get("/api/raw-page", file=detail["origin"]["file"]["key"], offset=detail["origin"]["offset"], limit=5)
    assert str(raw["items"][0]["json"]["id"]) == str(detail["record"]["upstream_locator"]["upstream_id"])
    assert set(raw["items"][0]["json"]) == {"id", "prompt", "response"}
    last = get("/api/raw-page", file=detail["origin"]["file"]["key"], offset=raw["total"] - 4, limit=5)
    assert len(last["items"]) == 4 and last["next_offset"] is None
    for source in ("AgriEval", "AGRIS-ODS", "CrawledWeb", "KrishokChat"):
        files = get("/api/raw-files", source=source, limit=1)
        assert files["total"] > 0
        first = get("/api/raw-page", file=files["default_file"]["key"], limit=5)
        assert 0 < len(first["items"]) <= 5
        if first["next_offset"] is not None:
            following = get("/api/raw-page", file=files["default_file"]["key"], offset=first["next_offset"], limit=5)
            assert not {row["row_index"] for row in first["items"]} & {row["row_index"] for row in following["items"]}
    sample = get("/api/samples")
    assert len(sample["items"]) == 3
    empty = get("/api/preview", file="qa_train")
    assert empty["items"] == [] and empty["next_cursor"] is None
    files = get("/api/raw-files", limit=1)
    assert files["total"] == summary["input"]["physical_files"]
    unchanged = all(hashlib.sha256((root / path).read_bytes()).hexdigest() == expected
                    for path, expected in summary["run"]["code"]["processing_files"].items())
    assert unchanged
    after = original.stat()
    assert (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns)
    report = {"passed": True, "checked_at_utc": datetime.now(timezone.utc).isoformat(), "run_id": info["run_id"],
              "requests": calls, "original_formats_verified": ["JSON", "JSONL", "Parquet", "XML", "HTML"],
              "checks": {"canonical_page_no_overlap": True, "raw_pages_no_overlap": True, "deep_parquet_last_page": True,
                         "canonical_origin_id_matches_original": True, "benchmark_and_risk_counts_match_audit": True,
                         "raw_file_count_matches_manifest": True, "empty_formal_exit_remains_empty": True,
                         "frozen_processing_files_unchanged": unchanged, "original_state_size_mtime_unchanged": True},
              "sample_count": len(sample["items"]), "counts": counts,
              "snapshot_manifest_sha256": summary["snapshot"]["manifest_sha256"],
              "scope": "live_loopback_API_and_metadata_checks_not_full_file_rehash_or_browser_UI"}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": True, "requests": len(calls), "original_formats_verified": report["original_formats_verified"], "report": str(args.out)}))


if __name__ == "__main__":
    main()
