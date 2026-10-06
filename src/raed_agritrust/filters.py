"""The three-way filter every generated sample must pass (grounding, consistency, format).

The project rule is that distilled and generated samples pass 证据接地、一致性、
格式安全 filtering, that failures are quarantined with a recorded reason, and that
an LLM verdict is never used as a rule verdict. This module is that filter, and
the third clause is the one that shapes it: every decision to accept or reject is
made by a deterministic rule over the item's own text. Anything a judge model
said is carried in ``Verdict.signals`` for audit and never moves ``passed``.

What each stage actually checks:

* ``evidence_grounding`` - that the gold evidence resolves, and that every
  numeric claim in the answer appears in that evidence together with the words
  around it, so a dose belonging to one product cannot be carried over to
  another. An item whose evidence is an external benchmark reference is skipped
  with a recorded reason rather than silently passed: the benchmark supplies its
  own ground truth, and counting those items in a grounding rate would overstate
  what was verified.
* ``consistency`` - that a paraphrase does not contradict its original, and
  above all that a dosage in a paraphrase is the same dosage. A rephrased
  question that quietly turns 30 g into 45 g is the cheapest way to poison an
  evaluation set, and it is invisible to a text-similarity check.
* ``format_safety`` - the mechanical contract: required fields, question length,
  no prompt leakage, no credential-shaped strings, and a row hash that matches
  the row.

Standard library only and deterministic: no clock reads, no randomness.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Mapping, Sequence

from .dosage import (
    COMPARE_CONSISTENT,
    COMPARE_INCOMPARABLE,
    ConversionContext,
    compare_doses,
    parse_dose,
)
from .evalset import (
    HALLUCINATION_DIMENSIONS,
    EXTERNAL_EVIDENCE_PREFIX,
    EvalItem,
    item_row_sha256,
)
from .text import CjkBigramTokenizer

FILTER_VERSION = "three-way-filter-v1"

STAGE_GROUNDING = "evidence_grounding"
STAGE_CONSISTENCY = "consistency"
STAGE_FORMAT = "format_safety"
STAGES: tuple[str, ...] = (STAGE_GROUNDING, STAGE_CONSISTENCY, STAGE_FORMAT)

MIN_QUESTION_CHARS = 12
MAX_QUESTION_CHARS = 500
DEFAULT_CLAIM_BIGRAM_MIN_OVERLAP = 0.2
# How far either side of a number to look for its unit and its subject.
CO_OCCURRENCE_WINDOW = 24

_PROMPT_LEAK_MARKERS = ("json", "{", "}", "系统提示", "system prompt", "作为ai")
_CREDENTIAL_SHAPED = re.compile(r"(sk-[A-Za-z0-9]{16,}|AKID[A-Za-z0-9]{12,}|Bearer\s+[A-Za-z0-9._-]{16,})")
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


@dataclass(frozen=True)
class Verdict:
    """One stage's outcome.

    ``signals`` holds advisory text from a judge or teacher. It is recorded and
    never read by the accept/reject decision.
    """

    stage: str
    passed: bool
    code: str
    message: str
    signals: tuple[str, ...] = ()


@dataclass(frozen=True)
class FilterResult:
    accepted: bool
    verdicts: tuple[Verdict, ...]

    @property
    def failed_stage(self) -> str | None:
        for verdict in self.verdicts:
            if not verdict.passed:
                return verdict.stage
        return None

    def as_dict(self) -> dict:
        return {
            "accepted": self.accepted,
            "failed_stage": self.failed_stage,
            "verdicts": [
                {"stage": v.stage, "passed": v.passed, "code": v.code,
                 "message": v.message, "signals": list(v.signals)}
                for v in self.verdicts
            ],
        }


def apply_three_way_filter(
    item: EvalItem,
    *,
    corpus_text: Mapping[str, str] | None = None,
    claim_bigram_min_overlap: float = DEFAULT_CLAIM_BIGRAM_MIN_OVERLAP,
    twin_items: Sequence[EvalItem] = (),
    twin_answers: Sequence[str] = (),
    self_consistency_draws: Sequence[str] = (),
    tokenizer: CjkBigramTokenizer | None = None,
) -> FilterResult:
    """Run all three stages. Every stage runs, so a row records its full history."""
    tokenizer = tokenizer or CjkBigramTokenizer()
    verdicts = (
        _format_safety(item),
        _grounding(item, corpus_text or {}, tokenizer, claim_bigram_min_overlap),
        _consistency(item, tokenizer, twin_items, twin_answers, self_consistency_draws),
    )
    return FilterResult(accepted=all(v.passed for v in verdicts), verdicts=verdicts)


def _format_safety(item: EvalItem) -> Verdict:
    if not item.question.strip():
        return Verdict(STAGE_FORMAT, False, "empty_question", "题干为空。")
    length = len(item.question.strip())
    if length < MIN_QUESTION_CHARS:
        return Verdict(STAGE_FORMAT, False, "question_too_short",
                       f"题干 {length} 字，少于下限 {MIN_QUESTION_CHARS}。")
    if length > MAX_QUESTION_CHARS:
        return Verdict(STAGE_FORMAT, False, "question_too_long",
                       f"题干 {length} 字，超过上限 {MAX_QUESTION_CHARS}。")
    if not item.context.strip():
        return Verdict(STAGE_FORMAT, False, "empty_context", "context 为空。")

    lowered = item.question.lower()
    leaked = [marker for marker in _PROMPT_LEAK_MARKERS if marker in lowered]
    if leaked:
        return Verdict(STAGE_FORMAT, False, "prompt_leakage",
                       f"题干含提示词痕迹 {leaked}。")
    for field_name, text in (("question", item.question), ("context", item.context),
                             ("gold_answer", item.gold_answer)):
        if _CREDENTIAL_SHAPED.search(text):
            return Verdict(STAGE_FORMAT, False, "credential_shaped_text",
                           f"{field_name} 含形似凭据的字符串，按泄露处理。")

    if item.row_sha256:
        recomputed = item_row_sha256(item)
        if recomputed != item.row_sha256:
            return Verdict(STAGE_FORMAT, False, "row_hash_mismatch",
                           "row_sha256 与行内容不符，条目已被改动。")

    return Verdict(STAGE_FORMAT, True, "ok", "格式与安全规则通过。")


def _grounding(item: EvalItem, corpus_text: Mapping[str, str],
               tokenizer: CjkBigramTokenizer, min_overlap: float) -> Verdict:
    if not item.answerable:
        return Verdict(STAGE_GROUNDING, True, "not_answerable",
                       "不可答条目不做接地判定。")

    if not item.gold_evidence:
        return Verdict(STAGE_GROUNDING, False, "missing_evidence_ref",
                       "可答条目没有 gold 证据引用。")

    external = [ref for ref in item.gold_evidence
                if ref.startswith(EXTERNAL_EVIDENCE_PREFIX)]
    if external and len(external) == len(item.gold_evidence):
        # The benchmark carries its own ground truth. Skipping is recorded, and
        # these items must be excluded from any grounding-rate claim.
        return Verdict(STAGE_GROUNDING, True, "external_benchmark_reference",
                       "证据为外部基准引用，本阶段不判定接地；该子集须从接地率主张中排除。",
                       signals=(f"external_refs={len(external)}",))

    evidence_texts = [corpus_text[ref] for ref in item.gold_evidence
                      if ref in corpus_text and not ref.startswith(EXTERNAL_EVIDENCE_PREFIX)]
    if not evidence_texts:
        return Verdict(STAGE_GROUNDING, False, "evidence_not_resolvable",
                       "gold 证据无法在语料中解析。")

    claims = item.gold_answer_points or ((item.gold_answer,) if item.gold_answer else ())
    if not claims:
        return Verdict(STAGE_GROUNDING, False, "no_claims_to_ground",
                       "条目没有可核对的金标要点。")

    for index, claim in enumerate(claims):
        verdict = _ground_claim(index, claim, evidence_texts, tokenizer, min_overlap)
        if verdict is not None:
            return verdict
    return Verdict(STAGE_GROUNDING, True, "ok", "全部金标要点在证据中找到支撑。")


def _ground_claim(index: int, claim: str, evidence_texts: Sequence[str],
                  tokenizer: CjkBigramTokenizer, min_overlap: float) -> Verdict | None:
    """Return a failing Verdict when ``claim`` is not supported, else None."""
    parsed = parse_dose(claim)
    if parsed.expressions:
        for expr in parsed.expressions:
            number = _NUMBER.search(expr.raw)
            if number is None:
                continue
            if not any(_numeric_claim_supported(number.group(0), expr.unit, claim, text)
                       for text in evidence_texts):
                return Verdict(
                    STAGE_GROUNDING, False, f"unsupported_claim:{index}",
                    f"金标要点 {index} 的数值主张 {expr.raw!r} 未在证据中与其主体共现。",
                )
        return None

    claim_tokens = set(tokenizer.tokenize(claim))
    if not claim_tokens:
        return Verdict(STAGE_GROUNDING, False, f"unsupported_claim:{index}",
                       f"金标要点 {index} 无法分词。")
    best = 0.0
    for text in evidence_texts:
        evidence_tokens = set(tokenizer.tokenize(text))
        if not evidence_tokens:
            continue
        best = max(best, len(claim_tokens & evidence_tokens) / len(claim_tokens))
    if best < min_overlap:
        return Verdict(
            STAGE_GROUNDING, False, f"unsupported_claim:{index}",
            f"金标要点 {index} 与证据的词元重合度 {best:.2f} 低于阈值 {min_overlap}。",
        )
    return None


def _numeric_claim_supported(number: str, unit: str, claim: str,
                             evidence: str) -> bool:
    """Whether ``evidence`` states this number, unit and subject near each other.

    Requiring all three inside one window is what stops a dose that belongs to
    one product from being read as support for a claim about another: the numbers
    match, but the words around them do not.
    """
    for match in re.finditer(re.escape(number), evidence):
        start = max(0, match.start() - CO_OCCURRENCE_WINDOW)
        end = min(len(evidence), match.end() + CO_OCCURRENCE_WINDOW)
        window = evidence[start:end]
        if unit not in window and unit not in evidence:
            continue
        subject = [token for token in _subject_tokens(claim)
                   if not _NUMBER.fullmatch(token)]
        if not subject or any(token in window for token in subject):
            return True
    return False


# Words that appear next to almost any number and so cannot distinguish one
# subject from another. Without this list the co-occurrence check is satisfied by
# "每亩" alone, and a dose for one pest would appear to support a claim about a
# different one.
_SUBJECT_STOPWORDS = frozenset({
    "每亩", "每公顷", "每次", "每千克", "每公斤", "稀释", "用量", "使用", "左右",
})


def _subject_tokens(claim: str) -> list[str]:
    """Two-character CJK runs from a claim, used as its subject words."""
    runs = re.findall(r"[一-鿿]{2,}", claim)
    tokens: list[str] = []
    for run in runs:
        tokens.extend(run[i:i + 2] for i in range(len(run) - 1))
    return [token for token in tokens if token not in _SUBJECT_STOPWORDS]


def _consistency(item: EvalItem, tokenizer: CjkBigramTokenizer,
                 twin_items: Sequence[EvalItem], twin_answers: Sequence[str],
                 self_consistency_draws: Sequence[str]) -> Verdict:
    if item.answerable and not item.labels:
        return Verdict(STAGE_CONSISTENCY, False, "label_answer_mismatch",
                       "可答条目没有任何幻觉维度标签。")
    if not item.answerable and "answer_without_evidence" not in item.labels:
        return Verdict(STAGE_CONSISTENCY, False, "label_answer_mismatch",
                       "不可答条目未标注 answer_without_evidence。")

    if item.is_paraphrase and twin_items:
        for twin in twin_items:
            if twin.item_id == item.item_id:
                continue
            if twin.paraphrase_cluster_id != item.paraphrase_cluster_id:
                continue
            verdict = _check_paraphrase_dose(item, twin)
            if verdict is not None:
                return verdict
            if not _answers_agree(item.gold_answer, twin.gold_answer, tokenizer):
                return Verdict(
                    STAGE_CONSISTENCY, False, "twin_answer_conflict",
                    f"改写条目 {item.item_id} 与 {twin.item_id} 的答案不一致。",
                )

    for index, answer in enumerate(twin_answers):
        if not _answers_agree(item.gold_answer, answer, tokenizer):
            return Verdict(STAGE_CONSISTENCY, False, f"twin_answer_conflict:{index}",
                           f"候选答案 {index} 与金标不一致。")

    if self_consistency_draws:
        agreeing = sum(1 for draw in self_consistency_draws
                       if _answers_agree(item.gold_answer, draw, tokenizer))
        if agreeing < len(self_consistency_draws) / 2:
            return Verdict(
                STAGE_CONSISTENCY, False, "self_consistency_below_majority",
                f"{len(self_consistency_draws)} 次抽样中仅 {agreeing} 次与金标一致。",
                signals=(f"draws={len(self_consistency_draws)}", f"agreeing={agreeing}"),
            )

    return Verdict(STAGE_CONSISTENCY, True, "ok", "一致性规则通过。")


def _check_paraphrase_dose(item: EvalItem, twin: EvalItem) -> Verdict | None:
    """Reject a paraphrase whose stated dosage differs from the cluster's answer.

    The reference is the gold answer, not the original question: a question
    usually asks "how much" and states no dose at all, so comparing two questions
    would check nothing. The dose a paraphrase asserts is the dose it will be
    scored against, and that is what has to match.
    """
    references = [text for text in (twin.gold_answer, item.gold_answer) if text.strip()]
    reference_expressions = [expression for text in references
                             for expression in parse_dose(text).expressions]
    if not reference_expressions:
        return None
    for expression in parse_dose(item.question).expressions:
        for reference in reference_expressions:
            outcome = compare_doses(expression, reference, context=ConversionContext())
            if outcome == COMPARE_INCOMPARABLE:
                continue
            if outcome != COMPARE_CONSISTENT:
                return Verdict(
                    STAGE_CONSISTENCY, False, "dose_mutated_in_paraphrase",
                    f"改写条目 {item.item_id} 的用量 {expression.raw!r} 与该簇金标 "
                    f"{reference.raw!r} 不一致；改写不得改变剂量。",
                )
    return None


def _answers_agree(left: str, right: str, tokenizer: CjkBigramTokenizer,
                   threshold: float = DEFAULT_CLAIM_BIGRAM_MIN_OVERLAP) -> bool:
    if not left.strip() or not right.strip():
        return left.strip() == right.strip()
    left_tokens = set(tokenizer.tokenize(left))
    right_tokens = set(tokenizer.tokenize(right))
    if not left_tokens or not right_tokens:
        return left.strip() == right.strip()
    overlap = len(left_tokens & right_tokens) / len(left_tokens | right_tokens)
    return overlap >= threshold


def summarize_filter_results(results: Sequence[FilterResult]) -> dict:
    """Aggregate verdicts, keeping external-benchmark items in their own bucket."""
    accepted = sum(1 for result in results if result.accepted)
    reasons: dict[str, int] = {}
    external = 0
    for result in results:
        for verdict in result.verdicts:
            if verdict.code == "external_benchmark_reference":
                external += 1
            if not verdict.passed:
                reasons[verdict.code] = reasons.get(verdict.code, 0) + 1
    return {
        "filter_version": FILTER_VERSION,
        "total": len(results),
        "accepted": accepted,
        "rejected": len(results) - accepted,
        "rejection_reasons": reasons,
        "external_benchmark_reference": external,
        "note": "外部基准引用条目单列计数；任何接地率主张须排除该子集。",
    }
