"""Read-only evidence and readiness for the local pilot dashboard."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import shutil
import sqlite3
from time import monotonic
from urllib.parse import urlencode

from .pilot_consult import CHINA_TIME, DATASETS, SLOTS, PilotUnavailable, Reference, consult

PAGES = ("/pilot", "/pilot/consult", "/pilot/knowledge", "/pilot/distill", "/pilot/eval", "/pilot/model")
DOCUMENTS = {
    "requirements": "docs/requirements.md",
    "architecture": "docs/architecture.md",
    "baseline": "configs/baseline.json",
    "audit": "docs/ai-sessions/2026-12-07-workbuddy-resume-wave27-audit.md",
    "remediation": "prompts/DATA_REMEDIATION_AND_ACCEPTANCE.zh-CN.md",
    "pesticide": "docs/research/pesticide-evidence-20261104-01/report.json",
    "pesticide-notes": "docs/research/pesticide-evidence-20261104-01/progress.md",
    "rights-history": "docs/research/2026-11-16-data-readiness.md",
    "media": "docs/data/pilot-demo-data.zh-CN.md",
}
INPUTS = {
    "overview": set(), "ledger": set(), "distill": set(), "eval": set(), "model": set(),
    "knowledge": {"q", "limit"}, "consult": {"q", *SLOTS}, "evidence": {"document"},
    "fao": {"dataset", "area", "item", "element", "year"},
}
DIMENSIONS = ("事实与实体", "数值与单位", "适用条件及时效", "证据与引用")
PESTICIDE_PREPARATION = (
    ("登记原页", "register_pages", "页"), ("不同原件", "unique_original_notices", "份"),
    ("内容页", "unique_content_pages", "页"), ("字面线索", "unique_literal_cues", "条"),
    ("登记字段", "register_fields", "个"), ("来源复核目标", "source_review_targets", "个"),
    ("合格完整标签", "complete_approved_labels", "份"),
)


def timestamp(value=None):
    return (datetime.now(CHINA_TIME) if value is None else datetime.fromtimestamp(value, CHINA_TIME)).isoformat(timespec="seconds")


def item(label, value, unit, grade, evidence):
    return {"label": label, "value": value, "unit": unit, "grade": grade, "evidence": evidence}


def read_config(root, name):
    return json.loads((root / "configs" / name).read_text(encoding="utf-8"))


def document(root, key):
    relative = DOCUMENTS[key]
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise PilotUnavailable("local_evidence_unavailable")
    data = path.read_bytes()
    evidence = {
        "path": relative, "sha256": hashlib.sha256(data).hexdigest(),
        "mtime": timestamp(path.stat().st_mtime),
        "url": "/api/pilot/evidence?" + urlencode({"document": key}),
    }
    return evidence, data.decode("utf-8")


def manifest_evidence(root, reference):
    path = reference.release.base / "manifest.json"
    return {
        "path": path.relative_to(root).as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "mtime": timestamp(path.stat().st_mtime), "url": "/api/project-knowledge",
    }


def ledger(root, settings):
    requirements, _ = document(root, "requirements")
    audit, _ = document(root, "audit")
    rows = []
    for row in settings["rows"]:
        rows.append({
            **row, "target_evidence": requirements, "evidence": audit if row["id"] in {"R1", "R2", "R3", "R4"} else requirements,
            "gap_value": (row["numeric_target"] - row["current"]) if row["numeric_target"] is not None else None,
            "progress": min(row["current"] / row["numeric_target"], 1) if row["numeric_target"] is not None else None,
        })
    return {"rows": rows, "evidence": requirements}


def asset_counts(root, deadline):
    reference = Reference(root, deadline)
    release = reference.release
    evidence = manifest_evidence(root, reference)
    summary = release.manifest
    inputs = summary["inputs"].values()
    foods = sum(asset["foods"] for asset in inputs if asset["adapter"] == "foundation")
    fao = [asset for asset in inputs if asset["adapter"] == "faostat"]
    return reference, evidence, [
        {**item("参考卡片", summary["reference_cards"], "条", "measured", evidence), "note": "来源说明和统计口径卡片"},
        {**item("食品成分参考", foods, "条版本记录", "measured", evidence), "note": "按发布版本累计"},
        {**item("FAOSTAT 观测", summary["statistical_observations"], "条", "measured", evidence), "note": "按统计表观测计量"},
        item("FAOSTAT 数据集", len(fao), "个", "measured", evidence),
    ]


def overview(root, settings, index, deadline, lexicon):
    result = ledger(root, settings)
    reference, source, metrics = asset_counts(root, deadline)
    inventory = index.overview()
    raw_evidence = {"path": "data/raw", "url": "/api/raw/overview", "mtime": inventory["scanned_at"]}
    result.update({
        "title": settings["title"], "context": settings["context"], "stage": settings["stage"],
        "stage_basis": settings["stage_basis"], "targets": settings["targets"],
        "release": reference.release.manifest["run_id"], "release_evidence": source,
        "metrics": [item("本机原始文件", inventory["files"], "个", "measured", raw_evidence), *metrics],
        "milestones": settings["milestones"], "plan_evidence": document(root, "architecture")[0],
        "deliverables": settings["deliverables"], "examples": lexicon["examples"],
        "selectors": {slot: lexicon[key] for slot, key in
                      (("crop", "items"), ("area", "areas"), ("element", "elements"))},
        "flow": [
            ["语料获取", "可查", "/#raw"], ["解析清洗", "试运行", "/#workbench/project-knowledge"],
            ["语义切块", "试运行", "/pilot/knowledge"], ["混合检索", "待实测", "/pilot/knowledge"],
            ["证据蒸馏", "未达成", "/pilot/distill"], ["三重过滤", "待样本", "/pilot/distill"],
            ["学生微调", "未达成", "/pilot/model"], ["单卡服务", "未达成", "/pilot/model"],
        ],
        "research": [
            ["可信知识与检索", "核对原件、结构化观测及参考卡片的来源。", "/pilot/knowledge"],
            ["证据约束蒸馏", "记录主张到证据跨度的对齐及用途门禁。", "/pilot/distill"],
            ["安全评测与单卡服务", "准备独立题卡，并按冻结协议测量模型与部署表现。", "/pilot/eval"],
        ],
    })
    return result


def distill(root, settings):
    source, _ = document(root, "audit")
    baseline, _ = document(root, "baseline")
    version = read_config(root, "baseline.json")
    samples = []
    for label, phrase in (("甲", "示例资料登记了甲字段。"), ("乙", "示例资料登记了乙字段。")):
        samples.append({
            "synthetic_demo": True, "sample_id": "示例" + label, "source_family": "结构演示",
            "split": None, "question": "示例材料登记了什么？", "context_chunks": [phrase],
            "evidence_spans": [{"start": 0, "end": len(phrase), "text": phrase}],
            "answer": phrase, "claims": [phrase], "citations": ["示例片段"],
            "decision": "answer", "safety_flags": [], "teacher_revision": None,
            "prompt_hash": None, "validator_versions": {},
        })
    count = settings["rows"][2]["current"]
    return {
        "evidence": source, "funnel": [{"label": name, "input": count, "passed": count, "rejected": count, "reasons": []}
                                       for name in ("证据接地", "主张一致性", "格式安全")],
        "samples": samples, "rates": [item(name, "未测", "", "unmet", source) for name in ("样本级接地率", "主张级支持率")],
        "grounding_target": settings["targets"]["grounding"], "target_evidence": document(root, "requirements")[0],
        "teacher": {"status": "关闭" if not version["teacher"]["enabled"] else "本试运营未接入", "evidence": baseline,
                    "history": {"sources": 19, "candidate_intersection": 0,
                                "evidence": document(root, "rights-history")[0]}},
    }


def evaluation(root, settings):
    from ..pesticide_sources import current

    audit, _ = document(root, "audit")
    evidence, historical = document(root, "pesticide")
    grade = "historical"
    try:
        prepared = current(root)
    except (OSError, ValueError, KeyError, StopIteration):
        prepared = {}
    source_date = "2026-11-04"
    if prepared.get("status") == "ready":
        evidence, grade = {"path": "data/manifests/active-pesticide-evidence.json", "url": "/api/pesticide-evidence"}, "measured"
        source_date = timestamp()[:10]
    else:
        prepared = json.loads(historical)["new_source_summary"]
    counts = {**prepared["counts"], "complete_approved_labels": prepared["complete_approved_labels"]}
    names = ("幻觉发生率", "检出 Precision", "检出 Recall", "农药安全违规率", "拒答率", "回答覆盖率")
    count = settings["rows"][3]["current"]
    return {
        "evidence": audit,
        "dimensions": [item(name, count, "正式题", "unmet", audit) for name in DIMENSIONS],
        "illustrative_target": settings["rows"][3]["numeric_target"] // len(DIMENSIONS),
        "target_evidence": document(root, "requirements")[0],
        "pesticide": {"target": settings["targets"]["pesticide"], "current": item("正式农药题", count, "题", "unmet", audit),
                      "mounted": grade == "measured", "source_date": source_date, "evidence": evidence,
                      "preparation": [item(label, counts[key], unit, grade, evidence) for label, key, unit in PESTICIDE_PREPARATION]},
        "metrics": [item(name, "未测", "", "unmet", audit) for name in names],
        "example": {"synthetic_demo": True, "question": "示例地区的观测能外推到其他地区吗？", "context": "结构示例仅登记一个地区。",
                    "gold": "适用范围字段", "label": "适用条件及时效", "answerability": "需补证据", "source_family": "结构演示", "expert_basis": None},
    }


def model(root, settings):
    baseline, _ = document(root, "baseline")
    config = read_config(root, "baseline.json")
    tools = [
        {"label": tool, "value": "本机命令可发现" if shutil.which(tool) else "本机进程 PATH 中未发现命令"}
        for tool in ("ollama", "vllm")
    ]
    return {
        "evidence": baseline, "student": config["student"], "targets": settings["targets"],
        "target_evidence": document(root, "requirements")[0], "tools": tools, "service": "未部署",
        "checklist": [item(name, "未测", "", "unmet", baseline) for name in
                      ("总参数量", "有效 revision", "量化精度", "GPU 型号与容量", "上下文长度", "并发",
                       "KV cache", "峰值显存", "首 token 延迟", "吞吐")],
        "comparisons": [item(name, "未测", "", "unmet", baseline) for name in ("农业知识准确率差", "幻觉指标变化")],
    }


def request(root, index, name, query):
    """Return (HTTP status, JSON payload) without starting jobs or calling models."""
    started = monotonic()
    deadline = started + 3
    root = Path(root).resolve()
    if name not in INPUTS:
        return 404, {"status": "not_found", "error": "没有此试运营接口。"}
    if set(query) - INPUTS[name] or any(len(values) != 1 or len(values[0]) > 200 for values in query.values()):
        return 400, {"status": "invalid", "error": "请核对参数名称与长度，每项只传一个值。"}
    args = {key: values[0].strip() for key, values in query.items()}
    try:
        if name == "evidence":
            if args.get("document") not in DOCUMENTS:
                raise ValueError("请选择已登记的证据文档。")
            evidence, body = document(root, args["document"])
            data = {"content": body, "evidence": evidence}
        elif name in {"fao", "knowledge", "consult"}:
            if name == "consult":
                lexicon = read_config(root, "pilot-demo-lexicon.json")
                data = consult(root, args.get("q", ""), args, lexicon, deadline=deadline)
                data["evidence_basis"] = document(root, "baseline")[0]
            elif name == "knowledge":
                limit = int(args.get("limit", "5"))
                if not 1 <= limit <= 5:
                    raise ValueError("结果上限为五条。")
                reference, evidence, metrics = asset_counts(root, deadline)
                data = {"items": reference.search(args.get("q", ""), limit), "metrics": metrics,
                        "release": reference.release.manifest["run_id"], "evidence": evidence}
            else:
                if any(not args.get(key) for key in ("area", "item", "element", "year")) or not re.fullmatch(r"(?:19|20)\d{2}", args["year"]):
                    raise ValueError("请填写地区、作物、指标及四位年份。")
                if args.get("dataset", "QCL") not in DATASETS:
                    raise ValueError("请选择已知的 FAOSTAT 数据集。")
                data = Reference(root, deadline).fao(args.get("dataset", "QCL"), area=args["area"], item=args["item"],
                                                     element=args["element"], year=args["year"])
        else:
            settings = read_config(root, "pilot-ledger.json")
            if name == "overview":
                data = overview(root, settings, index, deadline, read_config(root, "pilot-demo-lexicon.json"))
            else:
                data = {"ledger": ledger, "distill": distill, "eval": evaluation, "model": model}[name](root, settings)
        if monotonic() > deadline:
            raise PilotUnavailable("timeout")
        grade = "measured" if name == "fao" else "unmet" if name in {"distill", "eval", "model", "ledger"} else "pilot"
        return 200, {"schema": "raed-pilot-" + name + "-v1", "generated_at": timestamp(), "source": "本机只读证据", "grade": grade, **data}
    except PilotUnavailable as error:
        reason = str(error)
    except (json.JSONDecodeError, OSError, KeyError, TypeError, sqlite3.DatabaseError):
        reason = "local_evidence_unavailable"
    except ValueError as error:
        return 400, {"status": "invalid", "error": str(error)}
    return 503, {"status": "unavailable", "reason": reason,
                 "action": "请确认本机已挂载对应的校验数据后重新检查。"}
