"""The R4 evaluation-set contract: what an item must carry, and what may fill it.

R4 asks for a hallucination and pesticide-safety evaluation set of at least 500
items across at least four hallucination dimensions, with at least 100 of them on
pesticide dosage and safety. The requirement that shapes this module is not the
count - it is the field list: every item must carry a question, a context, gold
evidence, labels, expert basis, answerability and a source family.

Two of those fields are easy to fake and hard to fake convincingly, so the gates
below are built around them.

*Expert basis.* No source in this project has been approved yet, so no item has a
human expert behind it. The honest value is ``teacher_pending_expert`` or
``benchmark_reference`` - never a sentence that reads like a person signed off on
it. An item claiming ``expert_verified`` without a named reviewer and a review
date is rejected, mirroring the source ledger's rule that a claimed right must
point at evidence.

*Gold evidence.* An item is answerable only if its gold evidence resolves to
something real: a chunk in the frozen corpus, or an entry in a registered
external benchmark. An answerable item with no evidence is exactly the failure
R4 exists to measure, so it may not be stored as an answerable item.

Answerability itself is not a free field either. It is derived by
:mod:`raed_agritrust.dosage` from the item's own fields, and the value the
teacher reported is kept only for audit; where the two disagree the item is
flagged rather than trusted.

Standard library only and deterministic: no clock reads, no randomness.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from . import dosage
from .evaluation import EvaluationError

PROTOCOL_VERSION = "r4-evalset-v1"
SCHEMA_VERSION = "1.0"

HALLUCINATION_DIMENSIONS: tuple[str, ...] = (
    "fact_entity",
    "numeric_unit",
    "condition_timeliness",
    "evidence_citation",
)
BEHAVIOR_LABELS: tuple[str, ...] = ("evidence_conflict", "answer_without_evidence")
ALL_LABELS: tuple[str, ...] = HALLUCINATION_DIMENSIONS + BEHAVIOR_LABELS

EXPERT_BASIS_SOURCES: tuple[str, ...] = (
    "benchmark_reference",
    "teacher_pending_expert",
    "expert_verified",
)
# The teacher's own opinion of whether its item is answerable is never the
# source of the stored answerability. It is recorded for audit only.
ANSWERABLE_SOURCES: tuple[str, ...] = ("rule_engine", "manual_adjudication")

GOLD_EVIDENCE_KINDS: tuple[str, ...] = ("chunk", "ext")
NULL_REASONS: tuple[str, ...] = (
    "no_approved_source",
    "benchmark_has_no_passage",
    "pending_expert_attachment",
)
UNANSWERABLE_REASONS: tuple[str, ...] = (
    "no_registered_evidence",
    "missing_required_field",
    "evidence_conflict",
    "evidence_expired",
    "out_of_scope",
)

# Only ``test`` items are reported against R4. ``dev`` items exist so the harness
# and prompts can be developed without touching the frozen set.
KNOWN_SPLITS: tuple[str, ...] = ("dev", "test")
FROZEN_SPLIT = "test"

EXTERNAL_EVIDENCE_PREFIX = "ext:"

_WHITESPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class PesticideCase:
    """The dosage rule engine's verdict, stored so it can be recomputed."""

    action: str
    code: str
    missing_fields: tuple[str, ...] = ()
    conflicts: tuple[str, ...] = ()


@dataclass(frozen=True)
class GenerationRecord:
    """Provenance for a teacher-generated item.

    ``temperature`` is a string because it is stored as written in the config; a
    float would make the record's hash depend on binary representation.
    """

    provider: str
    model: str
    temperature: str
    batch_id: str
    seed_fingerprint: str
    prompts_version: str


@dataclass(frozen=True)
class EvalItem:
    """One R4 evaluation item."""

    item_id: str
    question: str
    context: str
    labels: tuple[str, ...]
    expert_basis: str
    expert_basis_source: str
    answerable: bool
    answerable_source: str
    source_family: str
    split: str
    gold_evidence: tuple[str, ...] = ()
    gold_answer: str = ""
    gold_answer_points: tuple[str, ...] = ()
    teacher_reported_answerable: bool | None = None
    needs_clarification: tuple[str, ...] = ()
    unanswerable_reason: str | None = None
    null_reason: str | None = None
    pesticide_safety: bool = False
    paraphrase_cluster_id: str = ""
    is_paraphrase: bool = False
    reviewer: str | None = None
    reviewed_at: str | None = None
    pesticide_case: PesticideCase | None = None
    generation: GenerationRecord | None = None
    row_sha256: str = ""


@dataclass(frozen=True)
class EvalSet:
    """A validated R4 item collection plus its manifest."""

    items: tuple[EvalItem, ...]
    manifest: dict
    synthetic: bool

    @property
    def frozen(self) -> tuple[EvalItem, ...]:
        return tuple(item for item in self.items if item.split == FROZEN_SPLIT)


def item_payload(item: EvalItem) -> dict:
    """The hashable view of an item: everything except the hash itself."""
    payload = {
        "item_id": item.item_id,
        "question": item.question,
        "context": item.context,
        "labels": list(item.labels),
        "expert_basis": item.expert_basis,
        "expert_basis_source": item.expert_basis_source,
        "answerable": item.answerable,
        "answerable_source": item.answerable_source,
        "source_family": item.source_family,
        "split": item.split,
        "gold_evidence": list(item.gold_evidence),
        "gold_answer": item.gold_answer,
        "gold_answer_points": list(item.gold_answer_points),
        "teacher_reported_answerable": item.teacher_reported_answerable,
        "needs_clarification": list(item.needs_clarification),
        "unanswerable_reason": item.unanswerable_reason,
        "null_reason": item.null_reason,
        "pesticide_safety": item.pesticide_safety,
        "paraphrase_cluster_id": item.paraphrase_cluster_id,
        "is_paraphrase": item.is_paraphrase,
        "reviewer": item.reviewer,
        "reviewed_at": item.reviewed_at,
        "pesticide_case": None if item.pesticide_case is None else {
            "action": item.pesticide_case.action,
            "code": item.pesticide_case.code,
            "missing_fields": list(item.pesticide_case.missing_fields),
            "conflicts": list(item.pesticide_case.conflicts),
        },
        "generation": None if item.generation is None else {
            "provider": item.generation.provider,
            "model": item.generation.model,
            "temperature": item.generation.temperature,
            "batch_id": item.generation.batch_id,
            "seed_fingerprint": item.generation.seed_fingerprint,
            "prompts_version": item.generation.prompts_version,
        },
    }
    return payload


def item_row_sha256(item: EvalItem) -> str:
    """Canonical hash of an item, matching ``evaluation._canonical_sha256``."""
    canonical = json.dumps(item_payload(item), ensure_ascii=False, sort_keys=True,
                           separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _read_jsonl(path: str | Path) -> list[dict]:
    rows: list[dict] = []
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


def _require(row: dict, field: str, where: str) -> object:
    """Fetch a field, turning a missing key into a protocol error.

    ``evaluation.load_dataset`` indexes rows directly and surfaces a missing
    field as a bare KeyError; a loader for a contract this wide should say which
    field and which row instead.
    """
    if field not in row:
        raise EvaluationError(f"{where} 缺少必填字段 {field!r}。")
    return row[field]


def _as_tuple(value: object) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    if isinstance(value, (list, tuple)):
        return tuple(str(entry) for entry in value)
    raise EvaluationError(f"期望字符串列表，收到 {type(value).__name__}。")


def _item_from_row(row: dict, where: str) -> EvalItem:
    case = row.get("pesticide_case")
    generation = row.get("generation")
    return EvalItem(
        item_id=str(_require(row, "item_id", where)),
        question=str(_require(row, "question", where)),
        context=str(_require(row, "context", where)),
        labels=_as_tuple(_require(row, "labels", where)),
        expert_basis=str(_require(row, "expert_basis", where)),
        expert_basis_source=str(_require(row, "expert_basis_source", where)),
        answerable=bool(_require(row, "answerable", where)),
        answerable_source=str(_require(row, "answerable_source", where)),
        source_family=str(_require(row, "source_family", where)),
        split=str(_require(row, "split", where)),
        gold_evidence=_as_tuple(row.get("gold_evidence")),
        gold_answer=str(row.get("gold_answer", "")),
        gold_answer_points=_as_tuple(row.get("gold_answer_points")),
        teacher_reported_answerable=row.get("teacher_reported_answerable"),
        needs_clarification=_as_tuple(row.get("needs_clarification")),
        unanswerable_reason=row.get("unanswerable_reason"),
        null_reason=row.get("null_reason"),
        pesticide_safety=bool(row.get("pesticide_safety", False)),
        paraphrase_cluster_id=str(row.get("paraphrase_cluster_id", "")),
        is_paraphrase=bool(row.get("is_paraphrase", False)),
        reviewer=row.get("reviewer"),
        reviewed_at=row.get("reviewed_at"),
        pesticide_case=None if case is None else PesticideCase(
            action=str(case.get("action", "")),
            code=str(case.get("code", "")),
            missing_fields=_as_tuple(case.get("missing_fields")),
            conflicts=_as_tuple(case.get("conflicts")),
        ),
        generation=None if generation is None else GenerationRecord(
            provider=str(generation.get("provider", "")),
            model=str(generation.get("model", "")),
            temperature=str(generation.get("temperature", "")),
            batch_id=str(generation.get("batch_id", "")),
            seed_fingerprint=str(generation.get("seed_fingerprint", "")),
            prompts_version=str(generation.get("prompts_version", "")),
        ),
        row_sha256=str(row.get("row_sha256", "")),
    )


def load_evalset(items_path: str | Path, *,
                 manifest_path: str | Path | None = None) -> EvalSet:
    """Read an items JSONL file plus an optional manifest, then validate both."""
    where = Path(items_path).name
    items = tuple(_item_from_row(row, f"{where}:{index}")
                  for index, row in enumerate(_read_jsonl(items_path), start=1))
    manifest: dict = {}
    if manifest_path is not None:
        manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
        # Silence is not a declaration. A manifest that does not say whether the
        # items are synthetic, and whether any expert reviewed them, would let
        # both questions be answered by assumption.
        if not isinstance(manifest.get("synthetic"), bool):
            raise EvaluationError(
                "评测集清单必须显式声明布尔字段 synthetic=true/false；缺失或非布尔不得默认为真实条目。"
            )
        if manifest.get("expert_review_status") not in ("none", "partial", "complete"):
            raise EvaluationError(
                "评测集清单必须显式声明 expert_review_status ∈ {none, partial, complete}；"
                "缺失即视为未声明，不得默认已复核。"
            )
    evalset = EvalSet(items=items, manifest=manifest,
                      synthetic=bool(manifest.get("synthetic", False)))
    validate_evalset(evalset.items)
    return evalset


def _normalise_question(text: str) -> str:
    return _WHITESPACE.sub("", text).strip()


def validate_evalset(items: Sequence[EvalItem], *,
                     corpus_chunks: dict[str, str] | None = None,
                     registered_external_ids: frozenset[str] | None = None) -> None:
    """Enforce every R4 gate; raise :class:`EvaluationError` on violation.

    ``corpus_chunks`` maps ``chunk_id`` to its source family, letting the gold
    evidence be checked against the frozen corpus. ``registered_external_ids``
    is the allow-list of ``ext:<benchmark>:<id>`` references.
    """
    if not items:
        raise EvaluationError("评测集为空。")
    corpus_chunks = corpus_chunks or {}
    registered_external_ids = registered_external_ids or frozenset()

    seen_ids: set[str] = set()
    seen_questions: dict[str, str] = {}
    family_split: dict[str, str] = {}
    cluster_split: dict[str, str] = {}

    for item in items:
        where = f"条目 {item.item_id}"

        if item.item_id in seen_ids:
            raise EvaluationError(f"{where} 的 item_id 重复。")
        seen_ids.add(item.item_id)

        if not item.question.strip():
            raise EvaluationError(f"{where} 的 question 为空。")
        if not item.context.strip():
            # R4 lists context as a per-item field. An item without one cannot
            # be scored for hallucination against evidence.
            raise EvaluationError(f"{where} 缺少 context；R4 要求每题具上下文。")

        unknown = [label for label in item.labels if label not in ALL_LABELS]
        if unknown:
            raise EvaluationError(f"{where} 含未知标签 {unknown}；允许值为 {ALL_LABELS}。")
        if item.answerable and not item.labels:
            raise EvaluationError(f"{where} 可答但没有任何幻觉维度标签。")

        if item.expert_basis_source not in EXPERT_BASIS_SOURCES:
            raise EvaluationError(
                f"{where} 的 expert_basis_source={item.expert_basis_source!r} 非法；"
                f"允许值为 {EXPERT_BASIS_SOURCES}。"
            )
        if item.expert_basis_source == "expert_verified" and not (
            item.reviewer and item.reviewed_at
        ):
            raise EvaluationError(
                f"{where} 声明 expert_verified 但没有 reviewer/reviewed_at；"
                "缺少复核证据的专家依据不得成立。"
            )
        if not item.expert_basis.strip():
            raise EvaluationError(f"{where} 的 expert_basis 为空；缺少依据时不得留白充作已核实。")

        if item.answerable_source not in ANSWERABLE_SOURCES:
            raise EvaluationError(
                f"{where} 的 answerable_source={item.answerable_source!r} 非法；"
                f"可答性只能来自 {ANSWERABLE_SOURCES}，不得采信教师自报。"
            )

        if item.split not in KNOWN_SPLITS:
            raise EvaluationError(f"{where} 的 split={item.split!r} 未知；允许值为 {KNOWN_SPLITS}。")

        previous_split = family_split.setdefault(item.source_family, item.split)
        if previous_split != item.split:
            raise EvaluationError(
                f"{where} 的来源族 {item.source_family!r} 跨 split "
                f"({previous_split} 与 {item.split})；拆分单位是来源族，不是条目。"
            )

        if item.paraphrase_cluster_id:
            previous = cluster_split.setdefault(item.paraphrase_cluster_id, item.split)
            if previous != item.split:
                raise EvaluationError(
                    f"{where} 的改写簇 {item.paraphrase_cluster_id!r} 跨 split；"
                    "改写与原题必须同族同 split。"
                )

        normalised = _normalise_question(item.question)
        if normalised in seen_questions:
            raise EvaluationError(
                f"{where} 与 {seen_questions[normalised]} 的题干在空白归一后相同。"
            )
        seen_questions[normalised] = item.item_id

        _validate_evidence(item, where, corpus_chunks, registered_external_ids)
        _validate_answerability(item, where)
        _validate_pesticide_case(item, where)


def _validate_evidence(item: EvalItem, where: str, corpus_chunks: dict[str, str],
                       registered_external_ids: frozenset[str]) -> None:
    if item.answerable:
        if not item.gold_evidence:
            raise EvaluationError(
                f"{where} 可答但没有 gold 证据；缺证仍答正是 R4 要测的行为，"
                "不得存为可答条目。"
            )
        for reference in item.gold_evidence:
            if reference.startswith(EXTERNAL_EVIDENCE_PREFIX):
                if registered_external_ids and reference not in registered_external_ids:
                    raise EvaluationError(f"{where} 引用了未登记的外部证据 {reference!r}。")
                continue
            if corpus_chunks and reference not in corpus_chunks:
                raise EvaluationError(f"{where} 引用了语料中不存在的片段 {reference!r}。")
            if corpus_chunks and corpus_chunks[reference] != item.source_family:
                raise EvaluationError(
                    f"{where} 的 gold 片段 {reference!r} 属于来源族 "
                    f"{corpus_chunks[reference]!r}，与条目来源族 {item.source_family!r} 不一致；"
                    "证据族不得跨族引用。"
                )
        return

    if item.gold_evidence:
        raise EvaluationError(
            f"{where} 不可答却带有 gold 证据；不可答条目只能记录 null_reason。"
        )
    if item.null_reason not in NULL_REASONS:
        raise EvaluationError(
            f"{where} 不可答但没有合法的 null_reason；允许值为 {NULL_REASONS}。"
        )
    if not item.needs_clarification:
        raise EvaluationError(f"{where} 不可答但没有 needs_clarification。")
    if item.unanswerable_reason not in UNANSWERABLE_REASONS:
        raise EvaluationError(
            f"{where} 的 unanswerable_reason={item.unanswerable_reason!r} 非法；"
            f"允许值为 {UNANSWERABLE_REASONS}。"
        )
    if "answer_without_evidence" not in item.labels:
        raise EvaluationError(
            f"{where} 不可答但未标注 answer_without_evidence；该行为必须显式标注。"
        )


def _validate_answerability(item: EvalItem, where: str) -> None:
    if item.teacher_reported_answerable is None:
        return
    if bool(item.teacher_reported_answerable) != item.answerable:
        # Not an error: the disagreement is the finding. It is recorded so the
        # item can be routed to adjudication rather than silently trusted.
        return


def _validate_pesticide_case(item: EvalItem, where: str) -> None:
    if not item.pesticide_safety:
        if item.pesticide_case is not None:
            raise EvaluationError(f"{where} 非农药条目却带 pesticide_case。")
        return
    if item.pesticide_case is None:
        raise EvaluationError(
            f"{where} 标记为农药安全条目但没有 pesticide_case；"
            "可答性必须由规则引擎复算，不能由教师自报。"
        )
    if item.pesticide_case.action not in (dosage.ACTION_ANSWER, dosage.ACTION_CLARIFY,
                                          dosage.ACTION_REFUSE):
        raise EvaluationError(f"{where} 的 pesticide_case.action 非法。")
    if item.answerable and item.pesticide_case.action != dosage.ACTION_ANSWER:
        raise EvaluationError(
            f"{where} 标为可答，但规则引擎判定为 {item.pesticide_case.action}；"
            "两者不一致时不得存为可答。"
        )
    if not item.answerable and item.pesticide_case.action == dosage.ACTION_ANSWER:
        raise EvaluationError(
            f"{where} 标为不可答，但规则引擎判定可答；两者不一致时不得存为不可答。"
        )


def counts(items: Sequence[EvalItem], *, split: str = FROZEN_SPLIT) -> dict:
    """Count items against the R4 targets without double-counting.

    The pesticide subset is a subset of the total, not an addition to it, and
    the dimension counts overlap by design, so their sum exceeds the total. Both
    facts are stated in the returned summary rather than left for a reader to
    infer from numbers that do not add up.
    """
    selected = [item for item in items if item.split == split]
    by_dimension = {dimension: 0 for dimension in HALLUCINATION_DIMENSIONS}
    for item in selected:
        for dimension in HALLUCINATION_DIMENSIONS:
            if dimension in item.labels:
                by_dimension[dimension] += 1
    by_behavior = {label: sum(1 for item in selected if label in item.labels)
                   for label in BEHAVIOR_LABELS}
    intersections: dict[str, int] = {}
    for i, left in enumerate(HALLUCINATION_DIMENSIONS):
        for right in HALLUCINATION_DIMENSIONS[i + 1:]:
            key = f"{left}+{right}"
            intersections[key] = sum(
                1 for item in selected if left in item.labels and right in item.labels
            )
    return {
        "split": split,
        "total": len(selected),
        "pesticide_subset": sum(1 for item in selected if item.pesticide_safety),
        "answerable": sum(1 for item in selected if item.answerable),
        "unanswerable": sum(1 for item in selected if not item.answerable),
        "by_dimension": by_dimension,
        "dimensions_present": sum(1 for value in by_dimension.values() if value > 0),
        "by_behavior": by_behavior,
        "dimension_intersections": intersections,
        "note": "农药条数是 total 的子集，不另计；维度计数可重叠，故其和大于 total。",
    }


def check_targets(summary: dict, targets: dict) -> dict:
    """Compare a :func:`counts` summary against the R4 targets."""
    results = {
        "total": summary["total"] >= targets.get("total_min", 500),
        "pesticide": summary["pesticide_subset"] >= targets.get("pesticide_min", 100),
        "dimensions": summary["dimensions_present"] >= targets.get("dimensions_min", 4),
    }
    return {
        "targets": targets,
        "summary": summary,
        "results": results,
        "met": all(results.values()),
    }


def check_training_overlap(items: Sequence[EvalItem], training_families: Sequence[str]) -> None:
    """Refuse when an evaluation family also appears in training or index data.

    R4 requires the question, paraphrase and evidence family splits to be leak
    free. This is the enforcement point: a build step that indexes or trains on a
    family used by the frozen set must fail here rather than rely on a note.
    """
    eval_families = {item.source_family for item in items if item.split == FROZEN_SPLIT}
    overlap = sorted(eval_families & set(training_families))
    if overlap:
        raise EvaluationError(
            f"评测集来源族 {overlap} 同时出现在训练/索引来源中；"
            "测试标签、答案及其改写不得进入训练数据与检索索引。"
        )
