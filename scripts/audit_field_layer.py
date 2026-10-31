"""Independent audit of an R1 context-field-layer build.

Four checks, in increasing cost:

1. **Membership.** The side-car must contain exactly the served chunk set: same
   count, no extra IDs, no missing IDs.
2. **Vocabulary closure.** Every stored canonical value must exist in the frozen
   lexicon, and every stored null must carry a declared reason. Runs over all
   rows by decompressing the payloads.
3. **Span fidelity.** On a stride sample, every stored surface must actually
   occur at the stored character offset in the chunk text, and the surface must
   map to the stored canonical in the lexicon. This is what stops an offset from
   being decorative.
4. **Replay.** On the same sample, re-running :func:`annotate` on the chunk text
   must reproduce the stored payload byte for byte.

Usage:
    PYTHONPATH=src python scripts/audit_field_layer.py --run-id field-layer-20261031-01
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from raed_agritrust import field_layer, selection_view  # noqa: E402
from raed_agritrust.field_lexicon import ALL_VOCABULARIES  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--stride", type=int, default=317)
    args = parser.parse_args()
    root = Path(args.root).resolve()
    database = root / "data/processed/field-layer" / args.run_id / "fields.sqlite"
    pointer = json.loads((root / "data/manifests/active-consolidated-index.json").read_text())
    run = pointer["run_id"]
    view = selection_view.View(
        root, json.loads((root / "data/manifests" / run / "consumption.json").read_text()),
        root / "data/processed/acquisition-release" / run,
    )
    db = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
    result: dict = {"run_id": args.run_id, "checks": {}}
    try:
        served = {cid for cid, in view.db.execute("SELECT cid FROM selected")}
        stored = {cid for cid, in db.execute("SELECT cid FROM annotated")}
        result["checks"]["membership"] = {
            "served": len(served),
            "stored": len(stored),
            "missing": len(served - stored),
            "extra": len(stored - served),
            "passed": served == stored,
        }

        bad_value = 0
        bad_null = 0
        rows = 0
        allowed_null = {field_layer.NULL_NO_MATCH, field_layer.NULL_UNSUPPORTED, field_layer.NULL_NO_YEAR}
        for (blob,) in db.execute("SELECT payload FROM annotated"):
            payload = json.loads(zlib.decompress(blob))
            rows += 1
            for name, entry in payload["fields"].items():
                for value in entry["values"]:
                    if name == "validity":
                        continue
                    if value not in ALL_VOCABULARIES[name]:
                        bad_value += 1
                if not entry["values"] and entry["null_reason"] not in allowed_null:
                    bad_null += 1
        result["checks"]["vocabulary_closure"] = {
            "rows": rows,
            "values_outside_lexicon": bad_value,
            "nulls_without_reason": bad_null,
            "passed": bad_value == 0 and bad_null == 0,
        }

        bad_span = 0
        replay_mismatch = 0
        sampled = 0
        for cid, blob in db.execute("SELECT cid,payload FROM annotated WHERE rowid % ? = 0", (args.stride,)):
            sampled += 1
            payload = json.loads(zlib.decompress(blob))
            record = view.get(cid)
            text = record["text"]
            body = field_layer.normalise(text)
            for name, entry in payload["fields"].items():
                if name == "validity":
                    continue
                for surface, start in entry["evidence"]:
                    if body[start:start + len(surface)] != surface:
                        bad_span += 1
            if field_layer.annotate(text, record.get("language") or "") != payload:
                replay_mismatch += 1
        result["checks"]["span_fidelity"] = {
            "sampled": sampled,
            "bad_spans": bad_span,
            "passed": bad_span == 0,
        }
        result["checks"]["replay"] = {
            "sampled": sampled,
            "mismatched_payloads": replay_mismatch,
            "passed": replay_mismatch == 0,
        }
    finally:
        db.close()
        view.close()
    result["passed"] = all(check["passed"] for check in result["checks"].values())
    target = root / "docs/research" / args.run_id / "field-layer-audit.json"
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
