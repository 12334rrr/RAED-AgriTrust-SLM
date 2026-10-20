"""Consumer entry points for the auto release: load, query, status.

These are the ``auto-release-load`` / ``auto-release-query`` /
``auto-release-status`` CLI backends. They only read released artifacts and
prove the data package is consumable in the current environment (CPU only,
no GPU, no network).
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .index_v2 import ShardedBM25Index

RELEASE_ROOT = "data/processed/auto-release"


def _release_dir(root: Path, run_id: str) -> Path:
    import re
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{1,100}", run_id):
        raise ValueError("unsafe run_id")
    path = root / RELEASE_ROOT / run_id
    if not path.exists():
        raise FileNotFoundError(f"release run not found: {path}")
    return path


def load_role(root: Path, run_id: str, role: str, *, limit: int = 5) -> dict:
    """Stream a released role file, validating structure of each row."""
    processed = _release_dir(root, run_id)
    role_files = {
        "knowledge_corpus": "corpus/chunks.jsonl",
        "metadata_search": "corpus/metadata_search.jsonl",
        "retrieval_corpus": "retrieval/retrieval-corpus.jsonl",
        "ordinary_qa": "training/ordinary_qa_train.jsonl",
        "evidence_qa": "training/evidence_qa_train.jsonl",
        "messages_train": "training/messages_train.jsonl",
        "messages_dev": "training/messages_dev.jsonl",
        "automatic_eval": "evaluation/automatic_eval.jsonl",
        "perturbations": "evaluation/perturbations.jsonl",
        "queries": "evaluation/queries.jsonl",
        "qrels": "evaluation/qrels.jsonl",
        "license_refs": "provenance/source_and_license_refs.jsonl",
    }
    if role not in role_files:
        raise ValueError(f"unknown role {role!r}; expected one of {sorted(role_files)}")
    path = processed / role_files[role]
    if not path.exists():
        raise FileNotFoundError(f"role file missing: {path}")
    rows = []
    seen_ids: set[str] = set()
    total = 0
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            total += 1
            if len(rows) < limit:
                row = json.loads(line)
                _validate_row(role, row, seen_ids)
                rows.append(row)
    return {"role": role, "file": role_files[role], "total_rows": total,
            "validated_sample_rows": len(rows), "rows": rows}


def _validate_row(role: str, row: dict, seen: set[str]):
    if role in ("knowledge_corpus", "retrieval_corpus"):
        cid = row.get("chunk_id")
        if not cid or cid in seen:
            raise ValueError(f"bad or duplicate chunk_id: {cid!r}")
        seen.add(cid)
        if not (row.get("text") or "").strip():
            raise ValueError("empty chunk text")
        if row.get("split") not in ("train", "dev", "test"):
            raise ValueError(f"bad split {row.get('split')!r}")
    elif role in ("ordinary_qa", "evidence_qa"):
        if not (row.get("question") or "").strip() or not (row.get("answer") or "").strip():
            raise ValueError("empty QA field")
        if row.get("human_review_performed") is not False:
            raise ValueError("released QA must carry human_review_performed=false")
        if role == "evidence_qa":
            ev = row.get("evidence") or {}
            if not ev.get("chunk_id") or "char_start" not in ev or "char_end" not in ev:
                raise ValueError("evidence QA missing citation span")
            if not row.get("three_filter_verdicts"):
                raise ValueError("evidence QA missing three-filter verdicts")
    elif role == "messages_train" or role == "messages_dev":
        roles = [m.get("role") for m in row.get("messages", [])]
        if roles != ["system", "user", "assistant"]:
            raise ValueError("bad message roles")
        if not all((m.get("content") or "").strip() for m in row["messages"]):
            raise ValueError("empty message content")
    elif role == "automatic_eval":
        if row.get("human_review_performed") is not False:
            raise ValueError("eval rows must be marked machine-produced")
        if row.get("answerable") and not row.get("gold_evidence"):
            raise ValueError("answerable eval item without evidence")


def query_index(root: Path, run_id: str, query: str, *, top_k: int = 5) -> dict:
    processed = _release_dir(root, run_id)
    index_dir = processed / "retrieval" / "index"
    if not (index_dir / "manifest.json").exists():
        raise FileNotFoundError("index not built; run the index stage first")
    index = ShardedBM25Index(index_dir)
    try:
        hits = index.search(query, top_k=top_k)
        corpus = processed / "retrieval" / "retrieval-corpus.jsonl"
        wanted = {h.chunk_id for h in hits}
        texts: dict[str, dict] = {}
        with corpus.open("r", encoding="utf-8") as fh:
            for line in fh:
                row = json.loads(line)
                if row.get("chunk_id") in wanted:
                    texts[row["chunk_id"]] = {
                        "text": (row.get("text") or "")[:600],
                        "doc_id": row.get("doc_id"), "split": row.get("split"),
                        "source_id": row.get("source_id"),
                    }
                    if len(texts) == len(wanted):
                        break
        # Older baseline chunks can carry a null source_id even after v2
        # qualification resolved it. Read the same run's actual mapping;
        # never infer a source from a dataset name or alter frozen exports.
        unresolved = {cid for cid, row in texts.items() if not row.get("source_id")}
        sidecar = root / "data/interim/auto-release" / run_id / "elig-v2.sqlite"
        knowledge = processed / "corpus/chunks.jsonl"
        if unresolved and sidecar.is_file() and knowledge.is_file():
            with sqlite3.connect(sidecar.resolve().as_uri() + "?mode=ro&immutable=1", uri=True) as db:
                with knowledge.open("r", encoding="utf-8") as fh:
                    for line in fh:
                        chunk = json.loads(line)
                        cid = chunk.get("chunk_id")
                        if cid not in unresolved or chunk.get("doc_id") != texts[cid].get("doc_id"):
                            continue
                        rid = chunk.get("record_id")
                        mapping = db.execute("SELECT sid,ok FROM e WHERE rid=?", (rid,)).fetchone()
                        if mapping and mapping[0] and len(mapping[1]) > 1 and mapping[1][1] == "1":
                            texts[cid].update(source_id=mapping[0], record_id=rid,
                                              source_id_basis="same_run_v2_eligibility_sidecar")
                        unresolved.remove(cid)
                        if not unresolved:
                            break
        return {
            "query": query, "retriever": index.retriever_id,
            "tokenizer": index.tokenizer_id,
            "results": [{"rank": h.rank, "chunk_id": h.chunk_id,
                         "score": round(h.score, 4), **texts.get(h.chunk_id, {})}
                        for h in hits],
        }
    finally:
        index.close()


def status(root: Path, run_id: str) -> dict:
    processed = _release_dir(root, run_id)
    ready_path = processed / "READY.json"
    manifest_path = processed / "release_manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError("release_manifest.json missing; run not finished")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    ready = json.loads(ready_path.read_text(encoding="utf-8")) if ready_path.exists() else None
    return {
        "run_id": run_id,
        "overall_status": manifest.get("overall_status"),
        "role_status": manifest.get("role_status"),
        "role_counts": (ready or {}).get("counts") or {},
        "release_version": manifest.get("release_version"),
        "limitations": manifest.get("limitations"),
        "files": {rel: {"rows": f.get("rows"), "bytes": f.get("bytes")}
                  for rel, f in (manifest.get("files") or {}).items()},
    }
