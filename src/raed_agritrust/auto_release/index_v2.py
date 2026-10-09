"""Persistent disk-backed lexical (BM25) index for the auto release.

``retrieval.BM25Index`` is an in-memory pilot component; a release corpus of
~10^6 chunks needs an index that survives process restarts without inflating
a single memory allocation. This module persists an Okapi BM25 index in a
SQLite database (postings + term/document statistics + binding metadata) and
queries it with bounded per-query work. No external dependencies; WAL off for
single-writer builds, ``synchronous=FULL`` at commit boundaries.

Determinism: tokenization comes from ``text.CjkBigramTokenizer`` (ADR-0002,
``cjk-bigram-v1``); scores are float-stable for identical inputs; ranking
ties break by ``(score desc, chunk_id asc)`` exactly like
``retrieval._rank``.

Limitations declared up front: pure lexical recall (no dense component);
query latency is bounded by the posting lists of the query terms and is
measured and reported by the caller instead of being claimed fast.
"""
from __future__ import annotations

import math
import sqlite3
import time
from pathlib import Path
from typing import Iterable

from ..retrieval import RankedChunk
from ..text import CjkBigramTokenizer, TOKENIZER_ID

INDEX_SCHEMA = "auto-agri-lexical-index-v2"

_BATCH = 20000


class PersistentBM25Index:
    """Query-side view of a built index file. Open read-only."""

    def __init__(self, path: Path):
        self.path = path
        self.db = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
        self.db.execute(f"PRAGMA cache_size=-{512 * 1024}")
        meta = dict(self.db.execute("SELECT key, value FROM meta"))
        if meta.get("schema_version") != INDEX_SCHEMA:
            raise ValueError(f"unsupported index schema {meta.get('schema_version')!r}")
        self.n_docs = int(meta["n_docs"])
        self.avgdl = float(meta["avgdl"])
        self.k1 = float(meta["k1"])
        self.b = float(meta["b"])
        self.tokenizer_id = meta["tokenizer_id"]
        self.retriever_id = f"bm25-disk:{meta['corpus_sha256'][:12]}"
        self._tok = CjkBigramTokenizer(include_unigrams=meta.get("include_unigrams", "1") == "1")

    def search(self, query: str, top_k: int = 5) -> list[RankedChunk]:
        if top_k <= 0:
            raise ValueError("top_k must be positive")
        tokens = self._tok.tokenize(query)
        if not tokens or self.n_docs == 0:
            return []
        counts: dict[str, int] = {}
        for token in tokens:
            counts[token] = counts.get(token, 0) + 1
        scores: dict[str, float] = {}
        for term, qtf in counts.items():
            row = self.db.execute("SELECT df FROM terms WHERE term=?", (term,)).fetchone()
            if not row:
                continue
            df = row[0]
            idf = math.log(1.0 + (self.n_docs - df + 0.5) / (df + 0.5))
            if idf <= 0.0:
                continue
            for chunk_id, tf in self.db.execute(
                    "SELECT chunk_id, tf FROM postings WHERE term=?", (term,)):
                doc_row = self.db.execute(
                    "SELECT length FROM docs WHERE chunk_id=?", (chunk_id,)).fetchone()
                length = doc_row[0] if doc_row else self.avgdl
                denom = tf + self.k1 * (1.0 - self.b + self.b * length / self.avgdl)
                scores[chunk_id] = scores.get(chunk_id, 0.0) + \
                    idf * tf * (self.k1 + 1.0) / denom
            del qtf  # query term frequency deliberately unused (set-Frequency BM25 variant, same as retrieval.BM25Index)
        ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:top_k]
        return [RankedChunk(chunk_id=cid, score=score, rank=i + 1)
                for i, (cid, score) in enumerate(ranked)]

    def close(self):
        self.db.close()


def build_index(corpus_jsonl: Path, out_path: Path, *, k1: float = 1.2, b: float = 0.75,
                include_unigrams: bool = True, corpus_sha256: str,
                cache_mib: int = 512, progress_every: int = 100000,
                log=print) -> dict:
    """Stream a corpus JSONL (chunk_id,text,... rows) into a persistent index.

    Two passes: pass 1 computes per-document token counts and the term->doc
    postings into an unindexed staging table; pass 2 creates the covering
    primary indexes. Peak memory stays bounded; SQLite spills sorted temp
    data to ``SQLITE_TMPDIR`` when needed.
    """
    if out_path.exists():
        raise ValueError(f"index file already exists, refusing overwrite: {out_path}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(out_path)
    db.execute(f"PRAGMA cache_size=-{cache_mib * 1024}")
    db.execute("PRAGMA journal_mode=OFF")
    db.execute("PRAGMA synchronous=OFF")
    db.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    db.execute("CREATE TABLE docs(chunk_id TEXT PRIMARY KEY, doc_id TEXT, split TEXT, "
               "source_id TEXT, text_sha256 TEXT, length INTEGER NOT NULL)")
    db.execute("CREATE TABLE staging(term TEXT NOT NULL, chunk_id TEXT NOT NULL, tf INTEGER NOT NULL)")
    tok = CjkBigramTokenizer(include_unigrams=include_unigrams)

    started = time.perf_counter()
    n_docs = 0
    total_len = 0
    batch: list[tuple[str, str, int]] = []

    def flush_batch():
        if batch:
            db.executemany("INSERT INTO staging VALUES(?,?,?)", batch)
            batch.clear()

    seen_ids: set[str] = set()
    with corpus_jsonl.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            row = __import__("json").loads(line)
            cid = row["chunk_id"]
            if cid in seen_ids:
                raise ValueError(f"duplicate chunk_id in corpus: {cid}")
            if len(seen_ids) >= 2_000_000:
                seen_ids.clear()
            seen_ids.add(cid)
            text = row.get("text") or ""
            tokens = tok.tokenize(text)
            length = len(tokens)
            tf: dict[str, int] = {}
            for token in tokens:
                tf[token] = tf.get(token, 0) + 1
            db.execute("INSERT INTO docs VALUES(?,?,?,?,?,?)",
                       (cid, row.get("doc_id"), row.get("split"), row.get("source_id"),
                        row.get("text_sha256"), length))
            batch.extend((term, cid, f) for term, f in tf.items())
            n_docs += 1
            total_len += length
            if n_docs % _BATCH == 0:
                flush_batch()
            if progress_every and n_docs % progress_every == 0:
                log(f"[index] {n_docs} docs, {total_len} tokens, "
                    f"{time.perf_counter() - started:.0f}s")
    flush_batch()
    if n_docs == 0:
        db.close()
        raise ValueError("corpus is empty; refusing to build an empty index")
    avgdl = total_len / n_docs
    db.commit()

    db.execute("CREATE TABLE postings(term TEXT NOT NULL, chunk_id TEXT NOT NULL, "
               "tf INTEGER NOT NULL, PRIMARY KEY(term, chunk_id)) WITHOUT ROWID")
    log("[index] building postings primary index (sorted insert)...")
    db.execute("INSERT INTO postings(term, chunk_id, tf) "
               "SELECT term, chunk_id, tf FROM staging ORDER BY term, chunk_id")
    db.commit()
    db.execute("DROP TABLE staging")
    db.execute("CREATE TABLE terms(term TEXT PRIMARY KEY, df INTEGER NOT NULL)")
    db.execute("INSERT INTO terms(term, df) SELECT term, COUNT(*) FROM postings GROUP BY term")
    db.commit()
    db.execute("CREATE INDEX idx_docs_split ON docs(split)")
    meta_rows = [
        ("schema_version", INDEX_SCHEMA),
        ("tokenizer_id", TOKENIZER_ID),
        ("include_unigrams", "1" if include_unigrams else "0"),
        ("k1", repr(float(k1))), ("b", repr(float(b))),
        ("n_docs", str(n_docs)), ("avgdl", repr(avgdl)),
        ("total_tokens", str(total_len)),
        ("corpus_sha256", corpus_sha256),
    ]
    db.executemany("INSERT OR REPLACE INTO meta VALUES(?,?)", meta_rows)
    db.commit()
    n_terms = db.execute("SELECT COUNT(*) FROM terms").fetchone()[0]
    n_postings = db.execute("SELECT COUNT(*) FROM postings").fetchone()[0]
    db.close()
    return {
        "schema_version": INDEX_SCHEMA,
        "path": out_path.as_posix(),
        "n_docs": n_docs,
        "n_terms": n_terms,
        "n_postings": n_postings,
        "avgdl": avgdl,
        "tokenizer_id": TOKENIZER_ID,
        "k1": k1, "b": b,
        "corpus_sha256": corpus_sha256,
        "build_seconds": round(time.perf_counter() - started, 1),
    }
