"""Materialize the frozen R1 triage into evidence-review data, without granting quality."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from raed_agritrust.data_completion import binding, verify_binding, dump
from raed_agritrust.data_pipeline.contract import text_hash

ROOT = Path(__file__).resolve().parents[1]
TRIAGE = "data/interim/data-prep-handoff-20261116-01/_triage.json"
QUEUE = "data/interim/data-prep-handoff-20261116-01/_r1-preparation-queue.jsonl"


def build(run_id):
    triage = json.loads((ROOT / TRIAGE).read_text())
    for ref in triage["inputs"].values():
        verify_binding(ROOT, ref)
    queue = ROOT / QUEUE
    if hashlib.sha256(queue.read_bytes()).hexdigest() != triage["queue_sha256"]:
        raise ValueError("triage queue changed")
    pointer = ROOT / "data/manifests/active-r1-auto-qualification.json"
    ref = json.loads(pointer.read_text())["manifest"]
    verify_binding(ROOT, ref)
    manifest = json.loads((ROOT / ref["path"]).read_text())
    source = next(r for r in manifest["outputs"] if r["path"].endswith("/qualified-corpus.jsonl"))
    verify_binding(ROOT, source)
    disposition = {}
    for line in queue.open():
        row = json.loads(line)
        if row["chunk_id"] in disposition:
            raise ValueError("duplicate queue member")
        disposition[row["chunk_id"]] = row
    out = ROOT / "data/processed/evidence-review" / run_id
    out.mkdir(parents=True, exist_ok=False)
    counts = Counter()
    language = Counter()
    db = sqlite3.connect(out / "members.sqlite")
    db.execute("CREATE TABLE members(cid TEXT PRIMARY KEY, queue TEXT, offset INTEGER, length INTEGER, sha TEXT)")
    inputs = [binding(ROOT, ROOT / TRIAGE), binding(ROOT, queue), binding(ROOT, pointer),
              source, ref, binding(ROOT, Path(__file__)), *triage["inputs"].values()]
    with (out / "review-corpus.jsonl").open("wb") as accepted, (out / "repair.jsonl").open("wb") as repair:
        for line in (ROOT / source["path"]).open():
            row = json.loads(line)
            pending = disposition.pop(row["chunk_id"])
            if text_hash(row["text"]) != row["text_sha256"] or row["split"] != "train":
                raise ValueError("invalid input text or split")
            item = dict(record=row, queue=pending["queue"], reasons=pending["flags"],
                        review_status="not_reviewed", model_review=None,
                        semantic_accuracy=None, formal_R1_qualified=False)
            raw = (json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n").encode()
            stream = accepted if item["queue"] == "await_semantic_review" else repair
            offset = stream.tell()
            stream.write(raw)
            db.execute("INSERT INTO members VALUES(?,?,?,?,?)",
                       (row["chunk_id"], item["queue"], offset, len(raw), hashlib.sha256(raw).hexdigest()))
            counts[item["queue"]] += 1
            language[(item["queue"], row["language"])] += 1
    if disposition or dict(counts) != triage["counts"]:
        raise ValueError("input coverage differs")
    db.commit()
    db.close()
    for r in inputs:
        verify_binding(ROOT, r)
    dump(out / "report.json", dict(counts=counts, inherited_languages={str(k): v for k,v in language.items()},
         semantic_review_performed=False, formal_qualified=0, teacher_calls=0,
         purposes="index only under original per-record rights; train/distill/egress not granted"))
    outputs = [binding(ROOT, p) for p in sorted(out.iterdir())]
    dump(out / "manifest.json", dict(schema_version="evidence-review-input-v1", inputs=inputs, outputs=outputs))
    return out / "manifest.json"


def verify(path):
    m = json.loads(path.read_text())
    for ref in m["inputs"] + m["outputs"]:
        verify_binding(ROOT, ref)
    db = sqlite3.connect((path.parent / "members.sqlite").as_uri() + "?mode=ro", uri=True)
    n = 0
    for name, queue in [("review-corpus.jsonl", "await_semantic_review"), ("repair.jsonl", "repair_before_review")]:
        with (path.parent / name).open("rb") as stream:
            while True:
                offset = stream.tell()
                line = stream.readline()
                if not line:
                    break
                item = json.loads(line)
                r = item["record"]
                expected = db.execute("SELECT queue,offset,length,sha FROM members WHERE cid=?", (r["chunk_id"],)).fetchone()
                if expected != (queue, offset, len(line), hashlib.sha256(line).hexdigest()):
                    raise ValueError("index differs from evidence row")
                if item["model_review"] is not None or item["formal_R1_qualified"]:
                    raise ValueError("unexpected review grant")
                if text_hash(r["text"]) != r["text_sha256"]:
                    raise ValueError("text differs")
                n += 1
    if db.execute("SELECT count(*) FROM members").fetchone()[0] != n:
        raise ValueError("membership mismatch")
    db.close()
    return dict(rows=n, status="verified", formal_qualified=0)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--run-id")
    g.add_argument("--manifest", type=Path)
    a = p.parse_args()
    if a.run_id and (not a.run_id.replace("-", "").isalnum() or len(a.run_id) > 90):
        p.error("invalid run ID")
    path = build(a.run_id) if a.run_id else a.manifest.resolve()
    print(json.dumps(dict(manifest=str(path), **verify(path))))
