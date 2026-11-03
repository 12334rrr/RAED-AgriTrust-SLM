"""Golden-set retrieval evaluation under a frozen protocol.

The protocol this module enforces is written down in
``docs/protocols/retrieval-evaluation-protocol.md``. The guards below are not
convenience checks: they are the mechanisms that stop a retrieval number from
being reported when the data behind it is contaminated or when the metric means
something other than what its name says.

Two properties are worth stating explicitly because they are easy to get wrong:

* Only queries whose ``split`` is the frozen evaluation split may be scored.
  Judged chunks must live in that same split, so a relevance judgement can never
  point at material that was also available for tuning or training.
* Unanswerable queries are scored separately and are excluded from the Hit@k,
  Recall@k and nDCG denominators. The topic requirements state that a question
  with no usable evidence is a clarification/refusal case, not a retrieval miss.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from . import metrics
from .retrieval import RankedChunk, Retriever

PROTOCOL_VERSION = "retrieval-eval-v1"
SCHEMA_VERSION = "1.0"

EVALUATION_SPLIT = "test"
KNOWN_SPLITS = ("train", "dev", "test")

SCOPE_HARNESS = "harness_validation"
SCOPE_EXPERIMENT = "experiment"
SCOPES = (SCOPE_HARNESS, SCOPE_EXPERIMENT)

DEFAULT_LIMITATIONS = (
    "本报告只覆盖检索阶段，不含答案正确率、接地率或农药安全结论。",
    "指标为单次运行的宏平均；bootstrap 区间是估计区间，不是显著性检验。",
    "语料切块、来源授权与专家标注状态未在本文件中验证，须由数据卡与授权台账另行证明。",
)


class EvaluationError(ValueError):
    """Raised when a dataset or run configuration violates the frozen protocol."""


@dataclass(frozen=True)
class Chunk:
    """One indexed unit of evidence."""

    chunk_id: str
    doc_id: str
    text: str
    split: str
    source_id: str


@dataclass(frozen=True)
class Query:
    """One evaluation question with its answerability label."""

    query_id: str
    question: str
    split: str
    answerable: bool


@dataclass(frozen=True)
class Dataset:
    """A corpus, a query set and graded relevance judgements, already validated."""

    corpus: list[Chunk]
    queries: list[Query]
    qrels: dict[str, dict[str, int]]
    synthetic: bool
    manifest: dict

    @property
    def answerable_queries(self) -> list[Query]:
        return [query for query in self.queries if query.answerable]

    @property
    def unanswerable_queries(self) -> list[Query]:
        return [query for query in self.queries if not query.answerable]


def load_dataset(
    corpus_path: str | Path,
    queries_path: str | Path,
    qrels_path: str | Path,
    *,
    manifest_path: str | Path | None = None,
) -> Dataset:
    """Read the three JSONL files plus an optional manifest, then validate them."""
    corpus = [
        Chunk(
            chunk_id=str(row["chunk_id"]),
            doc_id=str(row["doc_id"]),
            text=str(row["text"]),
            split=str(row["split"]),
            source_id=str(row.get("source_id", "")),
        )
        for row in _read_jsonl(corpus_path)
    ]
    query_rows = _read_jsonl(queries_path)
    if any(type(row.get("answerable")) is not bool for row in query_rows):
        raise EvaluationError("查询 answerable 必须是实际审核的布尔值；null/字符串不能当成不可答。")
    queries = [
        Query(
            query_id=str(row["query_id"]),
            question=str(row["question"]),
            split=str(row["split"]),
            answerable=row["answerable"],
        )
        for row in query_rows
    ]
    qrels: dict[str, dict[str, int]] = {}
    for row in _read_jsonl(qrels_path):
        query_id = str(row["query_id"])
        chunk_id = str(row["chunk_id"])
        grade = row["relevance"]
        if type(grade) is not int or grade < 0:
            raise EvaluationError("相关性等级必须为非负整数；不得转换字符串、浮点或布尔值。")
        judged = qrels.setdefault(query_id, {})
        if chunk_id in judged:
            raise EvaluationError("重复 query/chunk 相关判定，不能用最后一行覆盖已有判定。")
        judged[chunk_id] = grade
    manifest: dict = {}
    if manifest_path is not None:
        manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
        # A manifest that stays silent about synthetic-ness proves nothing, and
        # silence used to be read as "real data". That is the same
        # missing-means-yes mistake the source gate forbids, so a supplied
        # manifest must declare the flag explicitly.
        if not isinstance(manifest.get("synthetic"), bool):
            raise EvaluationError(
                "语料清单必须显式声明布尔字段 synthetic=true/false；缺失或非布尔不得默认为真实语料。"
            )
    dataset = Dataset(corpus=corpus, queries=queries, qrels=qrels,
                      synthetic=bool(manifest.get("synthetic", False)), manifest=manifest)
    validate_dataset(dataset)
    return dataset


def validate_dataset(dataset: Dataset) -> None:
    """Enforce every protocol guard; raise :class:`EvaluationError` on violation."""
    if not dataset.corpus:
        raise EvaluationError("语料为空")
    if not dataset.queries:
        raise EvaluationError("查询集为空")

    chunk_ids = [chunk.chunk_id for chunk in dataset.corpus]
    if len(set(chunk_ids)) != len(chunk_ids):
        raise EvaluationError("语料存在重复 chunk_id")
    by_id = {chunk.chunk_id: chunk for chunk in dataset.corpus}
    split_of_document: dict[str, str] = {}
    for chunk in dataset.corpus:
        if chunk.split not in KNOWN_SPLITS:
            raise EvaluationError(f"未知 split：{chunk.chunk_id} -> {chunk.split}")
        previous = split_of_document.setdefault(chunk.doc_id, chunk.split)
        if previous != chunk.split:
            raise EvaluationError(f"同一文档的 chunk 跨 split：{chunk.doc_id}")

    query_ids = [query.query_id for query in dataset.queries]
    if len(set(query_ids)) != len(query_ids):
        raise EvaluationError("查询集存在重复 query_id")
    for query in dataset.queries:
        if type(query.answerable) is not bool:
            raise EvaluationError(f"查询可答性仍未审核：{query.query_id}")
        if query.split != EVALUATION_SPLIT:
            raise EvaluationError(
                f"评测查询必须来自冻结的 {EVALUATION_SPLIT} split：{query.query_id} -> {query.split}"
            )

    known_queries = set(query_ids)
    for query_id, judged in dataset.qrels.items():
        if query_id not in known_queries:
            raise EvaluationError(f"qrels 指向未知查询：{query_id}")
        if not judged:
            raise EvaluationError(f"查询 {query_id} 的相关判定为空")
        for chunk_id in judged:
            if type(judged[chunk_id]) is not int or judged[chunk_id] < 0:
                raise EvaluationError("相关性等级必须为非负整数。")
            chunk = by_id.get(chunk_id)
            if chunk is None:
                raise EvaluationError(f"qrels 指向语料中不存在的片段：{chunk_id}")
            if chunk.split != EVALUATION_SPLIT:
                raise EvaluationError(
                    f"相关判定泄漏：{chunk_id} 属于 {chunk.split} split，不是 {EVALUATION_SPLIT}"
                )

    for query in dataset.queries:
        judged = dataset.qrels.get(query.query_id)
        if query.answerable and not judged:
            raise EvaluationError(f"可答查询缺少相关判定：{query.query_id}")
        if query.answerable and not any(grade > 0 for grade in judged.values()):
            raise EvaluationError(f"可答查询缺少正相关证据：{query.query_id}")
        if not query.answerable and judged:
            raise EvaluationError(
                f"不可答查询不得带相关判定，否则会污染拒答统计：{query.query_id}"
            )


def evaluate(
    dataset: Dataset,
    retrievers: Sequence[Retriever],
    *,
    scope: str,
    k_values: Sequence[int] = (5,),
    primary_k: int = 5,
    config: dict | None = None,
    tokenizer_id: str | None = None,
    generated_at: str | None = None,
    git_sha: str | None = None,
    seed: int = 42,
    iterations: int = 2000,
) -> dict:
    """Score every retriever over the answerable queries and return a report.

    ``scope`` must be :data:`SCOPE_HARNESS` or :data:`SCOPE_EXPERIMENT`. A run over
    a corpus whose manifest declares ``synthetic: true`` is forced to stay a
    harness validation; synthetic fixtures may never be reported as an experiment.
    """
    if scope not in SCOPES:
        raise EvaluationError(f"未知 result_scope：{scope}")
    if dataset.synthetic and scope == SCOPE_EXPERIMENT:
        raise EvaluationError("合成夹具不得作为实验结论上报，只能标记为 harness_validation")
    if scope == SCOPE_EXPERIMENT and not dataset.manifest:
        raise EvaluationError(
            "标记为 experiment 需要随附语料清单并显式声明 synthetic=false；"
            "没有清单就无法证明语料不是合成夹具。"
        )
    if not retrievers:
        raise EvaluationError("至少需要一个检索器")
    ordered_k = sorted({int(k) for k in k_values})
    if not ordered_k or ordered_k[0] < 1:
        raise EvaluationError("k_values 必须为正整数")
    if primary_k not in ordered_k:
        raise EvaluationError("primary_k 必须出现在 k_values 中")

    answerable = dataset.answerable_queries
    unanswerable = dataset.unanswerable_queries
    limit = max(ordered_k)

    reports = []
    for retriever in retrievers:
        reports.append(
            _score_retriever(
                retriever, answerable, unanswerable, dataset.qrels,
                ordered_k=ordered_k, limit=limit, primary_k=primary_k,
                seed=seed, iterations=iterations,
            )
        )

    report = {
        "schema_version": SCHEMA_VERSION,
        "protocol_version": PROTOCOL_VERSION,
        "result_scope": scope,
        "synthetic_corpus": dataset.synthetic,
        "dataset": {
            "corpus_chunks": len(dataset.corpus),
            "documents": len({chunk.doc_id for chunk in dataset.corpus}),
            "queries": len(dataset.queries),
            "answerable_queries": len(answerable),
            "unanswerable_queries": len(unanswerable),
            "qrels_rows": sum(len(judged) for judged in dataset.qrels.values()),
            "evaluation_split": EVALUATION_SPLIT,
        },
        "k_values": ordered_k,
        "primary_k": primary_k,
        "tokenizer_id": tokenizer_id,
        "retrievers": reports,
        "config": config or {},
        "config_sha256": _canonical_sha256(config or {}),
        "git_sha": git_sha,
        "limitations": list(DEFAULT_LIMITATIONS),
    }
    if generated_at is not None:
        report["generated_at"] = generated_at
    if dataset.manifest:
        report["dataset_manifest"] = {
            key: dataset.manifest.get(key)
            for key in ("name", "synthetic", "source", "notice", "schema_version")
            if key in dataset.manifest
        }
    return report


def _score_retriever(
    retriever: Retriever,
    answerable: list[Query],
    unanswerable: list[Query],
    qrels: dict[str, dict[str, int]],
    *,
    ordered_k: list[int],
    limit: int,
    primary_k: int,
    seed: int,
    iterations: int,
) -> dict:
    per_query: list[dict] = []
    collected: dict[str, list[float]] = {
        f"{name}@{k}": [] for k in ordered_k for name in ("hit", "recall", "ndcg", "mrr")
    }
    for query in answerable:
        judged = qrels[query.query_id]
        relevant = {chunk_id for chunk_id, grade in judged.items() if grade > 0}
        hits: list[RankedChunk] = retriever.retrieve(query.question, limit)
        ranked_ids = [hit.chunk_id for hit in hits]
        if len(set(ranked_ids)) != len(ranked_ids):
            raise EvaluationError(
                f"检索器 {retriever.retriever_id} 对查询 {query.query_id} 返回了重复 chunk_id；"
                "重复候选会使指标失真，应修复检索器，而不是在评测层静默去重。"
            )
        row: dict = {"query_id": query.query_id, "retrieved": ranked_ids}
        for k in ordered_k:
            values = {
                "hit": metrics.hit_at_k(ranked_ids, relevant, k),
                "recall": metrics.recall_at_k(ranked_ids, relevant, k),
                "ndcg": metrics.ndcg_at_k(ranked_ids, {cid: float(g) for cid, g in judged.items()}, k),
                "mrr": metrics.mrr_at_k(ranked_ids, relevant, k),
            }
            for name, value in values.items():
                collected[f"{name}@{k}"].append(value)
                row[f"{name}@{k}"] = value
        per_query.append(row)

    metric_means = {name: metrics.mean(values) for name, values in collected.items()}
    intervals = {
        f"hit@{primary_k}": list(
            metrics.bootstrap_mean_ci(collected[f"hit@{primary_k}"], seed=seed, iterations=iterations)
        ),
        f"ndcg@{primary_k}": list(
            metrics.bootstrap_mean_ci(collected[f"ndcg@{primary_k}"], seed=seed, iterations=iterations)
        ),
    }

    unanswerable_rows = []
    for query in unanswerable:
        hits = retriever.retrieve(query.question, limit)
        unanswerable_rows.append(
            {
                "query_id": query.query_id,
                "retrieved": [hit.chunk_id for hit in hits],
                "returned_any": bool(hits),
            }
        )
    returned_any = sum(1 for row in unanswerable_rows if row["returned_any"])

    return {
        "retriever_id": retriever.retriever_id,
        "metrics": metric_means,
        "confidence_intervals": intervals,
        "per_query": per_query,
        "unanswerable": {
            "count": len(unanswerable_rows),
            "returned_any": returned_any,
            "rows": unanswerable_rows,
            "note": "不可答查询不计入 hit/recall/ndcg 分母，单独统计是否仍返回了候选片段。",
        },
    }


def _read_jsonl(path: str | Path) -> list[dict]:
    rows = []
    with Path(path).open("r", encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                rows.append(json.loads(stripped))
            except json.JSONDecodeError as error:
                raise EvaluationError(f"{path}:{number} 不是合法 JSON：{error}") from error
    return rows


def _canonical_sha256(payload: dict) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
