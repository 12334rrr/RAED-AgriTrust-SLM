"""Convert a source-discovery export into a validateable source ledger.

Discovery output is a list of candidate sources with metadata and a rights
concern. This script turns it into the ledger shape that
``raed_agritrust.sources`` validates, applying the project's fail-closed
defaults: every discovered source enters as ``quarantine`` with all six
purposes set to ``unknown``, because a page being readable on the open web is
not authorisation to index, train, redistribute or send to an external model.

Usage:
    python scripts/build_source_ledger.py --input discovery.json \
        --output data/manifests/sources.discovered.json \
        --discovered-on 2026-10-06

The input is expected to hold {"categories": [{"key": ..., "candidates":
[{...}]}]}. Nothing here fetches anything.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

PURPOSES = ("download", "index", "train", "distill", "redistribute", "external_teacher")


def source_id_for(url: str) -> str:
    """A stable, lowercase ASCII id derived from the URL."""
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    return f"disc-{digest}"


def build_record(candidate: dict, discovered_on: str) -> dict:
    url = str(candidate.get("url", "")).strip()
    if not url:
        raise ValueError(f"candidate without a url: {candidate.get('title')!r}")
    return {
        "source_id": source_id_for(url),
        "status": "quarantine",
        "rights": {purpose: "unknown" for purpose in PURPOSES},
        "publisher": str(candidate.get("publisher", "")).strip(),
        "title": str(candidate.get("title", "")).strip(),
        "canonical_url": url,
        "retrieved_at": discovered_on,
        "document_type": str(candidate.get("document_type", "other")),
        "authority_level": str(candidate.get("authority_level", "unknown")),
        "crop": candidate.get("crop"),
        "region": candidate.get("region"),
        "contains_personal_data": False,
        "retention_rule": None,
        "permission_evidence_ref": None,
        "reviewer": None,
        "reviewed_at": None,
        "review_due_at": None,
        "rejection_reason": None,
        "notes": str(candidate.get("notes", "")).strip(),
        "rights_concern": str(candidate.get("rights_concern", "")).strip(),
        "discovered_on": discovered_on,
        "discovery_stage_only": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--discovered-on", required=True, help="ISO date, e.g. 2026-10-06")
    args = parser.parse_args()

    payload = json.loads(args.input.read_text(encoding="utf-8"))
    # Workflow exports nest the payload under "result"; a plain hand-written
    # file puts "categories" at the top level. Accept both.
    if isinstance(payload.get("result"), dict):
        payload = payload["result"]
    categories = payload.get("categories") or []
    records: list[dict] = []
    seen_urls: set[str] = set()
    for category in categories:
        for candidate in category.get("candidates") or []:
            record = build_record(candidate, args.discovered_on)
            record["discovery_category"] = category.get("key", "unknown")
            if record["canonical_url"] in seen_urls:
                continue
            seen_urls.add(record["canonical_url"])
            records.append(record)

    ledger = {
        "schema_version": "1.0",
        "notice": (
            "发现清单，不是已授权清单。每个来源状态为 quarantine、六项用途均为 unknown，"
            "须逐项完成权利审核并登记 permission_evidence_ref 后才能放行任何用途。"
            "公开可访问不等于可检索、可训练、可再分发或可交外部模型处理。"
        ),
        "discovered_on": args.discovered_on,
        "discovery_method": "Tavily search; metadata only, no page bodies were downloaded",
        "records": records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(ledger, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(f"wrote {len(records)} quarantined source record(s) to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
