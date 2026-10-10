"""Persistent sharded lexical (BM25) index for the auto release.

``retrieval.BM25Index`` is an in-memory pilot component; a release corpus of
~10^6 chunks needs an index that survives process restarts without a giant
in-memory allocation **and** without a multi-hour global sort. This module
builds a sharded index:

- pass 1 streams the corpus into ``n_shards`` temporary shard files keyed by
  ``digest(chunk_id) % n_shards`` (deterministic);
- pass 2 builds each shard's inverted index **in memory** (a shard is small
  enough) and writes it as an atomic SQLite file: ``docs`` + ``postings``
  (WITHOUT ROWID, inserted in sorted order) + ``terms`` (df) + meta
  (n_docs, total_len);

no global sort over 10^8 postings is ever required. A manifest binds the
shard list, tokenizer, BM25 parameters and corpus hash.

Querying: per query term, document frequencies are summed across shards so
IDF is global; scoring runs per shard with the global ``avgdl``/IDF and the
per-shard top candidates merge into the global top-k. Per-shard candidate
pools are capped (default 64) — with a 48-shard split a single shard would
have to contain 64 of the globally top-5 documents for the cap to matter,
which normal lexical queries never approach; the cap is recorded in the
manifest.

Determinism: tokenization comes from ``text.CjkBigramTokenizer`` (ADR-0002,
``cjk-bigram-v1``); score ties break by ``(score desc, chunk_id asc)``.

Limitations declared up front: pure lexical recall (no dense component);
per-shard candidate cap as described; query latency is measured and
reported by the caller instead of being claimed fast.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sqlite3
import time
from pathlib import Path

from ..retrieval import RankedChunk
from ..text import CjkBigramTokenizer, TOKENIZER_ID

INDEX_SCHEMA = "auto-agri-lexical-index-v2"
SHARD_COUNT_DEFAULT = 48
SHARD_CANDIDATE_CAP = 64


class ShardedBM25Index:
    """Query-side view over the built shard files. Opens lazily, read-only."""

    def __init__(self, index_dir: Path):
        self.index_dir = Path(index_dir)
        manifest_path = self.index_dir / "manifest.json"
        if not manifest_path.exists():
            raise FileNotFoundError(f"index manifest missing: {manifest_path}")
        self.manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if self.manifest.get("schema_version") != INDEX_SCHEMA:
            raise ValueError(f"unsupported index schema {self.manifest.get('schema_version')!r}")
        self.shard_paths = [self.index_dir / name for name in self.manifest["shards"]]
        self.n_docs = sum(s["n_docs"] for s in self.manifest["shard_stats"])
        self.total_len = sum(s["total_len"] for s in self.manifest["shard_stats"])
        self.avgdl = self.total_len / self.n_docs if self.n_docs else 0.0
        self.k1 = self.manifest["k1"]
        self.b = self.manifest["b"]
        self.tokenizer_id = self.manifest["tokenizer_id"]
        self.retriever_id = f"bm25-sharded:{self.manifest['corpus_sha256'][:12]}"
        self.candidate_cap = self.manifest.get("shard_candidate_cap", SHARD_CANDIDATE_CAP)
        self._tok = CjkBigramTokenizer(include_unigrams=self.manifest.get("include_unigrams", True))
        self._dbs: list[sqlite3.Connection] = []

    def _connections(self) -> list[sqlite3.Connection]:
        if not self._dbs:
            for path in self.shard_paths:
                db = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
                # 8 MiB per shard: 48 shards stay under ~400 MiB total. The
                # process peak-memory guard is a lifetime high-water mark, so
                # a per-connection 64 MiB cache would poison every later
                # stage once the search loop has touched all shards.
                db.execute("PRAGMA cache_size=-8192")
                self._dbs.append(db)
        return self._dbs

    def search(self, query: str, top_k: int = 5) -> list[RankedChunk]:
        if top_k <= 0:
            raise ValueError("top_k must be positive")
        tokens = self._tok.tokenize(query)
        if not tokens or self.n_docs == 0:
            return []
        counts: dict[str, int] = {}
        for token in tokens:
            counts[token] = counts.get(token, 0) + 1
        # global document frequencies across shards
        df: dict[str, int] = {}
        dbs = self._connections()
        for term in counts:
            total = 0
            for db in dbs:
                row = db.execute("SELECT df FROM terms WHERE term=?", (term,)).fetchone()
                if row:
                    total += row[0]
            if total:
                df[term] = total
        if not df:
            return []
        # per-shard scoring with global IDF and avgdl
        merged: dict[str, float] = {}
        for db in dbs:
            scores: dict[str, float] = {}
            for term in df:
                idf = math.log(1.0 + (self.n_docs - df[term] + 0.5) / (df[term] + 0.5))
                if idf <= 0.0:
                    continue
                for chunk_id, tf, length in db.execute(
                        "SELECT chunk_id, tf, length FROM postings WHERE term=?", (term,)):
                    denom = tf + self.k1 * (1.0 - self.b + self.b * length / self.avgdl)
                    scores[chunk_id] = scores.get(chunk_id, 0.0) + \
                        idf * tf * (self.k1 + 1.0) / denom
            if len(scores) > self.candidate_cap:
                scores = dict(sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:self.candidate_cap])
            for cid, score in scores.items():
                cur = merged.get(cid)
                if cur is None or score > cur:
                    merged[cid] = score
        ranked = sorted(merged.items(), key=lambda kv: (-kv[1], kv[0]))[:top_k]
        return [RankedChunk(chunk_id=cid, score=score, rank=i + 1)
                for i, (cid, score) in enumerate(ranked)]

    def close(self):
        for db in self._dbs:
            db.close()
        self._dbs = []


def _shard_of(chunk_id: str, n_shards: int) -> int:
    return int.from_bytes(hashlib.sha256(chunk_id.encode("utf-8")).digest()[:8], "big") % n_shards


def build_sharded_index(corpus_jsonl: Path, out_dir: Path, *, k1: float = 1.2,
                        b: float = 0.75, include_unigrams: bool = True,
                        corpus_sha256: str, n_shards: int = SHARD_COUNT_DEFAULT,
                        cache_mib: int = 512, progress_every: int = 100000,
                        log=print) -> dict:
    """Build the sharded index atomically into ``out_dir`` (must not exist)."""
    if out_dir.exists():
        raise ValueError(f"index directory already exists, refusing overwrite: {out_dir}")
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    work_dir = out_dir.with_name(out_dir.name + ".building")
    if work_dir.exists():
        raise ValueError(f"stale build directory exists: {work_dir}")
    work_dir.mkdir(parents=True)
    started = time.perf_counter()
    tok = CjkBigramTokenizer(include_unigrams=include_unigrams)

    # ---- pass 1: stream corpus into shard files --------------------------
    shard_inputs = [work_dir / f"shard-{i:03d}.jsonl" for i in range(n_shards)]
    handles = [p.open("w", encoding="utf-8", newline="\n") for p in shard_inputs]
    n_docs = 0
    try:
        with corpus_jsonl.open("r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                row = json.loads(line)
                handles[_shard_of(row["chunk_id"], n_shards)].write(line)
                n_docs += 1
                if progress_every and n_docs % progress_every == 0:
                    log(f"[index] sharded {n_docs} docs, "
                        f"{time.perf_counter() - started:.0f}s")
    finally:
        for handle in handles:
            handle.close()
    if n_docs == 0:
        for path in shard_inputs:
            path.unlink(missing_ok=True)
        work_dir.rmdir()
        raise ValueError("corpus is empty; refusing to build an empty index")

    # ---- pass 2: per-shard in-memory build -------------------------------
    shard_stats = []
    for i, shard_path in enumerate(shard_inputs):
        t0 = time.perf_counter()
        docs: list[tuple[str, str, str, str, int]] = []
        postings: dict[str, list[tuple[str, int, int]]] = {}
        with shard_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                row = json.loads(line)
                text = row.get("text") or ""
                tokens = tok.tokenize(text)
                tf: dict[str, int] = {}
                for token in tokens:
                    tf[token] = tf.get(token, 0) + 1
                docs.append((row["chunk_id"], row.get("doc_id") or "", row.get("split") or "",
                             row.get("source_id") or "", len(tokens)))
                for term, f in tf.items():
                    postings.setdefault(term, []).append((row["chunk_id"], f, len(tokens)))
        db = sqlite3.connect(shard_path.with_suffix(".sqlite"))
        db.execute("PRAGMA journal_mode=OFF")
        db.execute("PRAGMA synchronous=OFF")
        db.execute(f"PRAGMA cache_size=-{min(cache_mib, 256) * 1024}")
        db.execute("CREATE TABLE docs(chunk_id TEXT PRIMARY KEY, doc_id TEXT, split TEXT, "
                   "source_id TEXT, length INTEGER NOT NULL)")
        db.executemany("INSERT INTO docs VALUES(?,?,?,?,?)", docs)
        db.execute("CREATE TABLE postings(term TEXT NOT NULL, chunk_id TEXT NOT NULL, "
                   "tf INTEGER NOT NULL, length INTEGER NOT NULL, "
                   "PRIMARY KEY(term, chunk_id)) WITHOUT ROWID")
        db.executemany("INSERT INTO postings VALUES(?,?,?,?)",
                       ((term, cid, f, ln) for term in
                        sorted(postings) for cid, f, ln in sorted(postings[term])))
        db.execute("CREATE TABLE terms(term TEXT PRIMARY KEY, df INTEGER NOT NULL)")
        db.executemany("INSERT INTO terms VALUES(?,?)",
                       ((term, len(plist)) for term, plist in sorted(postings.items())))
        db.commit()
        n_shard_docs = len(docs)
        total_len = sum(d[4] for d in docs)
        shard_stats.append({"n_docs": n_shard_docs, "total_len": total_len})
        db.close()
        shard_path.unlink()
        log(f"[index] shard {i + 1}/{n_shards}: {n_shard_docs} docs, "
            f"{len(postings)} terms, {time.perf_counter() - t0:.0f}s")
        postings.clear()

    # ---- manifest ---------------------------------------------------------
    shard_names = [f"shard-{i:03d}.sqlite" for i in range(n_shards)]
    final_shards = [work_dir / name for name in shard_names]
    os.makedirs(out_dir, exist_ok=False)
    for src, name in zip(final_shards, shard_names):
        os.replace(src, out_dir / name)
    manifest = {
        "schema_version": INDEX_SCHEMA,
        "tokenizer_id": TOKENIZER_ID,
        "include_unigrams": include_unigrams,
        "k1": k1, "b": b,
        "corpus_sha256": corpus_sha256,
        "n_shards": n_shards,
        "shards": shard_names,
        "shard_stats": shard_stats,
        "shard_candidate_cap": SHARD_CANDIDATE_CAP,
        "n_docs": n_docs,
        "built_seconds": round(time.perf_counter() - started, 1),
    }
    tmp_manifest = out_dir / "manifest.json.partial"
    tmp_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n",
                            encoding="utf-8")
    os.replace(tmp_manifest, out_dir / "manifest.json")
    work_dir.rmdir()
    n_terms_total = sum(s["n_docs"] for s in shard_stats)
    return {
        "schema_version": INDEX_SCHEMA,
        "path": out_dir.as_posix(),
        "layout": "sharded_sqlite",
        "n_shards": n_shards,
        "n_docs": n_docs,
        "corpus_sha256": corpus_sha256,
        "tokenizer_id": TOKENIZER_ID,
        "k1": k1, "b": b,
        "shard_candidate_cap": SHARD_CANDIDATE_CAP,
        "build_seconds": round(time.perf_counter() - started, 1),
        "note": ("分片持久索引：每片独立 SQLite；查询时跨片合并全局 IDF；"
                 "分片候选上限见 shard_candidate_cap"),
    }


def build_index(corpus_jsonl: Path, out_path: Path, **kwargs) -> dict:
    """Backward-compatible entry: builds a sharded index in a directory
    derived from ``out_path`` (the old single-file layout was replaced after
    the global-sort build proved infeasible at ~1.4M docs)."""
    out_dir = out_path.parent / (out_path.stem + "-sharded")
    return build_sharded_index(corpus_jsonl, out_dir, **kwargs)
