"""R3 teacher pilot: small-batch grounded QA generation (100-500 items).

Runs ONLY under an explicit, recorded user authorization (the ``.env`` gate
``RAED_TEACHER_ENABLED`` stays untouched; this module requires a
``teacher_route.pilot_authorization`` block in the run config naming the
authorization date and scope). Provider order follows the project rule:
火山引擎 Ark primary, DeepSeek fallback only on transport/rate-limit errors —
never on rights/budget failures.

Each sample: one accepted, distill-eligible CJK corpus chunk as evidence; the
teacher generates a grounded question/answer/claims JSON using the frozen
``prompts/teacher-grounded.md`` template. Generated text is treated as
untrusted input: JSON-parsed, citations span-checked verbatim against the
chunk, then passed through the frozen three-way filter. Rows land in
``training/teacher_pilot.jsonl`` with ``expert_support_status=
"teacher_pending_expert"`` — a pilot, never counted as formal R3, and never
presented as expert-verified.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .. import filters as three_filter
from ..providers import ArkClient, DeepSeekClient, TeacherWithFallback, load_env
from ..data_pipeline.contract import digest, question_key, seal
from ..evalset import EvalItem
from .qa_build import apply_three_filters
from ..evaluation_reservations import load_active
from ..data_completion import verify_binding

PILOT_SCHEMA = "auto-agri-teacher-pilot-v2"
PROMPT_PATH = "prompts/teacher-grounded.md"
_JSON_FENCE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.S)
_MAX_ANSWER_CHARS = 600


def _extract_json(text: str) -> dict | None:
    text = text.strip()
    match = _JSON_FENCE.search(text)
    if match:
        text = match.group(1)
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        payload = json.loads(text[start:end + 1])
        return payload if isinstance(payload, dict) else None
    except json.JSONDecodeError:
        return None


def _select_chunks(corpus_path: Path, elig, distill_sids: set[str],
                   target: int, seed_tag: str, excluded_families=()) -> list[dict]:
    """Deterministic bottom-k of accepted CJK chunks from distill-yes sources.

    Selection uses the v2 ledger's ``rights.distill == yes`` (the recorded
    pilot authorization covers the teacher call) plus the eligibility
    sidecar's INDEX quality bit; the sidecar's distill bit is uninformative
    here because it embeds ``policy_v2_teacher_gate_closed`` for every row.
    The source id comes from the eligibility sidecar (recmap), not from the
    chunk payload — Mxode chunks carry ``source_id=None`` because the dataset
    ledger entry postdates the unification run.
    """
    seen: list[tuple[str, dict]] = []
    with corpus_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            chunk = json.loads(line)
            hit = elig.execute("SELECT sid, ok FROM e WHERE rid=?",
                               (chunk["record_id"],)).fetchone()
            if not hit:
                continue
            sid, ok = hit
            if sid not in distill_sids or chunk.get("split") != "train" or chunk.get('source_family') in excluded_families:
                continue
            if ok[1] != "1":  # index quality/rights bit
                continue
            text = chunk.get("text") or ""
            if sum(1 for ch in text[:200] if "一" <= ch <= "鿿") < 40:
                continue
            if len(text) < 60 or len(text) > 2000:
                continue
            seen.append((digest([seed_tag, chunk["chunk_id"]]), chunk))
    seen.sort(key=lambda pair: pair[0])
    return [chunk for _, chunk in seen[:target]]


def _build_client(cfg: dict, env: dict):
    from ..providers import require_env
    if env.get("RAED_TEACHER_ENABLED", "").strip().lower() != "true":
        raise ValueError("teacher gate closed; neither provider may be constructed")
    primary = ArkClient(
        api_key=require_env(env, "ARK_API_KEY"),
        base_url=require_env(env, "ARK_BASE_URL"),
        model=require_env(env, "ARK_MODEL"),
        teacher_enabled=True)
    fallback = None
    if cfg["teacher_route"].get("deepseek_fallback", True):
        try:
            fallback = DeepSeekClient(
                api_key=require_env(env, "DEEPSEEK_API_KEY"),
                base_url=require_env(env, "DEEPSEEK_BASE_URL"),
                model=require_env(env, "DEEPSEEK_MODEL"),
                teacher_enabled=True)
        except Exception:
            fallback = None
    if fallback is None:
        return primary
    return TeacherWithFallback(primary=primary, fallback=fallback)


def _generate_one(client, system: str, chunk: dict, temperature: float):
    user = json.dumps({
        "task": "证据接地训练样本生成（证据已通过权利与质量闸门）",
        "说明": ("下面提供一段农业资料作为唯一证据。你的任务是从农户视角新造一条问答题："
                 "自行提出问题并作答，答案必须完全由该证据支持，不得引入证据外的知识。"
                 "证据足以形成问答题时 decision 必须为 answer；"
                 "仅当证据确实无法形成任何有意义的问答时才输出 clarify 或 abstain。"),
        "context_chunks": [{"chunk_id": chunk["chunk_id"], "text": chunk["text"]}],
        "输出要求": ["question: 你新提出的问题（不要复述证据原文的问句）",
                     "answer: 面向农户的简洁答复",
                     "claims: 每条主张附 citations，evidence_span 必须逐字摘自证据原文",
                     "decision: answer"],
    }, ensure_ascii=False)
    result = client.complete(system, user, temperature=temperature)
    # TeacherWithFallback returns (text, provider_name); a bare client
    # returns the text string. Normalize here so callers see both.
    if isinstance(result, tuple):
        text, provider = result
    else:
        text, provider = result, "ark"
    return _extract_json(text), len(system) + len(user), len(text), provider


def run_pilot(root: Path, cfg: dict, paths: dict) -> dict:
    started = time.perf_counter()
    auth = (cfg["teacher_route"] or {}).get("pilot_authorization") or {}
    if not auth.get("authorized"):
        raise ValueError("teacher pilot requires teacher_route.pilot_authorization in config")
    max_requests = int(auth.get("max_requests", 320))
    temperature = float(cfg["teacher_route"].get("temperature", 0.3))
    target = int(auth.get("target_items", 240))

    env = load_env(root / ".env")
    if env.get("RAED_TEACHER_ENABLED", "").strip().lower() != "true":
        raise ValueError("teacher gate closed; neither Ark nor DeepSeek may generate")
    excluded_families,reservation_refs=load_active(root)
    system = (root / PROMPT_PATH).read_text(encoding="utf-8")
    prompt_sha = digest([system])

    # distill-yes sources straight from the run's v2 ledger
    from . import ledger_v2
    from .stages import baseline_ledger_paths
    rights_v2 = json.loads((paths["interim"] / "rights-v2.json").read_text(encoding="utf-8"))
    v2_rel = (rights_v2.get("v2_ledger") or {}).get("path")
    ledger = ledger_v2.AutoLedger(root, baseline_ledger_paths(root),
                                  cfg["rights"]["researched_ledger"], v2_rel)
    distill_sids: set[str] = set()
    for sid in sorted({*(ledger.researched or {}), *(ledger.baseline_refs or {})}):
        record = ledger.effective_record(sid)
        if record:
            decisions = ledger.decisions([sid])["purposes"]
            if all(decisions.get(p, {}).get("eligible") is True
                   for p in ("train", "distill", "external_teacher")):
                distill_sids.add(sid)

    elig = sqlite3_connect_ro(paths["interim"] / "elig-v2.sqlite")
    corpus_path = paths["processed"] / "corpus" / "chunks.jsonl"
    chunks = _select_chunks(corpus_path, elig, distill_sids, target,
                            auth.get("scope", "pilot"),excluded_families)
    elig.close()
    stats: Counter = Counter()
    if not chunks:
        raise ValueError("no distill-eligible CJK chunks found for the pilot")

    for ref in reservation_refs:verify_binding(root,ref)
    client = _build_client(cfg, env)
    results: list[dict] = []
    import threading
    lock = threading.Lock()

    def work(chunk: dict) -> dict:
        # A registry/version failure stops locally, before either provider.
        for ref in reservation_refs:verify_binding(root,ref)
        with lock:
            if stats["requests"] >= max_requests:
                return {"skipped": True}
            stats["requests"] += 1
        try:
            payload, prompt_chars, completion_chars, provider = _generate_one(
                client, system, chunk, temperature)
        except Exception as exc:  # noqa: BLE001 - recorded per item
            stats["request_errors"] += 1
            return {"error": str(exc)[:200]}
        stats["request_ok"] += 1
        stats["completion_chars"] += completion_chars
        stats["prompt_chars"] += prompt_chars
        if not payload:
            stats["bad_json"] += 1
            return {"error": "unparseable JSON"}
        stats[f"decision_{str(payload.get('decision') or 'none')}"] += 1
        decision = str(payload.get("decision") or "").strip()
        answer = str(payload.get("answer") or "").strip()
        question = str(payload.get("question") or "").strip()
        claims = payload.get("claims") or []
        if decision != "answer" or not question or not answer:
            stats["not_answer"] += 1
            return {"error": f"decision={decision or 'empty'}"}
        if not (6 <= len(question) <= 200) or len(answer) > _MAX_ANSWER_CHARS:
            stats["length_reject"] += 1
            return {"error": "length"}
        qk = question_key(question)
        if not qk:
            stats["empty_question"] += 1
            return {"error": "empty question key"}
        # citation span check: every claim citation must quote the chunk verbatim
        chunk_text = chunk["text"]
        span_ok = True
        claim_rows = []
        for claim in claims[:4]:
            ctext = str(claim.get("text") or "").strip()
            for cite in (claim.get("citations") or [])[:2]:
                span = str(cite.get("evidence_span") or "").strip()
                cid = str(cite.get("chunk_id") or "")
                if cid != chunk["chunk_id"] or not span or span not in chunk_text:
                    span_ok = False
            if ctext:
                claim_rows.append({"text": ctext})
        if not span_ok:
            stats["bad_citation_span"] += 1
            return {"error": "citation span not verbatim in chunk"}
        item = EvalItem(
            item_id="pilot-" + digest([chunk["chunk_id"], question])[:24],
            question=question, context=chunk_text, labels=("fact_entity",),
            expert_basis="教师生成试点样本；专家复核未执行",
            expert_basis_source="teacher_pending_expert",
            answerable=True, answerable_source="rule_engine",
            source_family=chunk["source_family"], split="train",
            gold_evidence=(chunk["chunk_id"],), gold_answer=answer,
            gold_answer_points=tuple(c["text"] for c in claim_rows) or (answer,),
        )
        verdict = apply_three_filters(item, {chunk["chunk_id"]: chunk_text},
                                      claim_bigram_min_overlap=0.2)
        if not verdict["accepted"]:
            stats["three_filter_reject"] += 1
            return {"error": "three_filter", "stage": verdict["failed_stage"]}
        stats["accepted"] += 1
        return {"row": {
            "sample_id": item.item_id,
            "question": question, "answer": answer,
            "decision": "answer",
            "claims": claim_rows,
            "evidence": {"chunk_id": chunk["chunk_id"], "doc_id": chunk["doc_id"],
                         "source_family": chunk["source_family"],
                         "text_sha256": chunk["text_sha256"]},
            "source_family": chunk["source_family"],
            "split": "train",
            "counts_as_r3": "pending_expert_support",  # NOT formal R3 yet
            "expert_support_status": "teacher_pending_expert",
            "human_review_performed": False,
            "three_filter_verdicts": verdict["verdicts"],
            "provider": provider,
            "model": "env:ARK_MODEL (primary)" if provider == "ark"
            else "env:DEEPSEEK_MODEL (fallback)",
            "temperature": temperature,
            "prompt_sha256": prompt_sha,
            "protocol_version": PILOT_SCHEMA,
        }}

    with ThreadPoolExecutor(max_workers=int(cfg["teacher_route"].get("concurrency", 4))) as pool:
        for result in pool.map(work, chunks):
            if result.get("row"):
                results.append(result["row"])

    out_path = paths["processed"] / "training" / "teacher_pilot.jsonl"
    for ref in reservation_refs:verify_binding(root,ref)
    grounding_rate = (stats["accepted"] / stats["request_ok"]) if stats["request_ok"] else None
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="\n") as fh:
        for row in results:
            seal(row)
            fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True,
                                separators=(",", ":")) + "\n")
    meta_path = paths["processed"] / "training" / "teacher_pilot_meta.json"
    meta_path.write_text(json.dumps({
        "schema_version": PILOT_SCHEMA,
        "stats": dict(stats),
        "accepted_samples": len(results),
        "three_filter_pass_rate": grounding_rate,
        "chunks_selected": len(chunks),
        "evaluation_reservations": reservation_refs,
        "elapsed_seconds": round(time.perf_counter() - started, 1),
    }, ensure_ascii=False, indent=1), encoding="utf-8")

    return {
        "schema_version": PILOT_SCHEMA,
        "authorization": {"authorized": True, "date": auth.get("date"),
                          "scope": auth.get("scope"), "max_requests": max_requests},
        "env_gate_untouched": True,
        "disclosed_incidents": [
            "第1次试点运行：240 次请求已计费生成，但因返回值解包 bug（tuple 未拆）全部"
            "被丢弃，未保留任何输出；已修复后重跑本批。该 240 次消耗计入试点成本披露。"
        ],
        "chunks_selected": len(chunks),
        "stats": dict(stats),
        "accepted_samples": len(results),
        "three_filter_pass_rate": grounding_rate,
        "token_estimate_note": "token数为字符估算（completion_chars/prompt_chars），供应商计费口径未核",
        "file": out_path.relative_to(root).as_posix(),
        "not_formal_r3": True,
        "elapsed_seconds": round(time.perf_counter() - started, 1),
    }


def sqlite3_connect_ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)


class _StoreShim:
    """Minimal get/set store for ledger construction inside the pilot."""

    def __init__(self, path: Path):
        self._db = __import__("sqlite3").connect(path)
        self._db.execute("CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)")

    def get(self, key, default=None):
        row = self._db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, key, value):
        self._db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)",
                         (key, json.dumps(value, ensure_ascii=False)))
        self._db.commit()
