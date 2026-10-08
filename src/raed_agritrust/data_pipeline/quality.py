"""Conservative, explainable signals; these are not agricultural truth labels."""
from __future__ import annotations

import re
from .contract import normalize

LANG_CODES = {"eng": "en", "zho": "zh", "chi": "zh", "fra": "fr", "fre": "fr",
              "spa": "es", "rus": "ru", "por": "pt", "ara": "ar", "deu": "de", "ger": "de"}
PLACEHOLDER = re.compile(r"(?=.*[A-Z])(?=.*[a-z])(?=.*\d)[A-Za-z0-9_-]{10,}\Z")
RISK = re.compile(r"农药|杀虫剂|杀菌剂|除草剂|杀螨|兽药|休药期|安全间隔|施药|喷药|用药|吡虫啉|多菌灵|草甘膦|敌敌畏|氧乐果|毒死蜱|阿维菌素|百菌清|代森锰锌|三环唑|稻瘟灵|井冈霉素|辛硫磷|乐果|氯虫|甲维盐|虱螨脲|茚虫威|\b(?:pesticide|herbicide|insecticide|fungicide|veterinary drug)\b", re.I)
PII = re.compile(r"\b(?:sk-[A-Za-z0-9]{20,}|AKIA[A-Z0-9]{16})\b|-----BEGIN .*PRIVATE KEY-----|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")


def language(meta: dict, text: str) -> str:
    code = (meta.get("language") or "").lower().split("-", 1)[0]
    if code:
        return LANG_CODES.get(code, code)
    sample = text[:800]
    if not sample:
        return "unknown"
    if any("\u4e00" <= c <= "\u9fff" for c in sample):
        return "zh"
    if any("\u0980" <= c <= "\u09ff" for c in sample):
        return "bn"
    if sum(c.isascii() and c.isalpha() for c in sample) > len(sample) * .35:
        return "en"
    return "unknown"


class QualityRules:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.config_hash = "unbound"
        self.zh = re.compile("|".join(re.escape(s) for s in cfg["strong_zh_terms"]))
        self.en = re.compile(r"\b(?:" + "|".join(cfg["strong_en_patterns"]) + r")\b", re.I)
        self.weak = re.compile("|".join(re.escape(s) for s in cfg["context_zh_terms"]) +
                               r"|\b(?:" + "|".join(cfg["context_en_patterns"]) + r")\b", re.I)

    def judge(self, content: dict, meta: dict, kind: str) -> dict:
        text = content.get("text", "")
        detection_text = "\n".join((content.get("question", ""), content.get("answer", ""))) if kind == "qa" else text
        lang = language(meta, detection_text)
        reasons = []
        strong = sorted(set(self.zh.findall(text) + self.en.findall(text)))
        context = sorted(set(self.weak.findall(text)))
        risky = bool(RISK.search(text))
        signals = {"language": lang, "domain_terms": strong[:20], "context_terms": context[:20],
                   "high_risk": risky, "numeric_validation": "not_measured",
                   "factual_accuracy": "not_measured", "contains_sensitive_signal": bool(PII.search(text))}
        unvalidated_fields = [f for f in meta.get("language_fields", []) if f.get("language") and
                              LANG_CODES.get(f["language"].lower(), f["language"].lower().split("-", 1)[0]) not in self.cfg["validated_languages"]]
        if kind == "metadata":
            state, status, reasons = "metadata_only", "normalized_only", ["metadata_discovery_only"]
        elif not text.strip():
            state, status, reasons = "rejected_content", "rejected", ["empty_text"]
        elif any(PLACEHOLDER.fullmatch(normalize(content.get(k, ""))) for k in ("question", "answer", "text")):
            state, status, reasons = "rejected_content", "rejected", ["whole_field_placeholder"]
        elif kind == "qa" and normalize(content["question"]) == normalize(content["answer"]):
            state, status, reasons = "rejected_content", "rejected", ["answer_repeats_question"]
        elif lang not in self.cfg["validated_languages"]:
            state, status, reasons = "needs_review", "needs_review", ["language_validator_unavailable"]
        elif unvalidated_fields:
            state, status, reasons = "needs_review", "needs_review", ["mixed_language_validation_pending"]
        elif len(text) < self.cfg["min_chars"]:
            state, status, reasons = "needs_review", "needs_review", ["short_content"]
        elif meta.get("requires_image"):
            state, status, reasons = "needs_review", "needs_review", ["image_dependent_question"]
        elif not strong and len(context) < self.cfg["min_context_terms"]:
            state, status, reasons = "rejected_content", "rejected", ["no_domain_context"]
        elif signals["contains_sensitive_signal"]:
            state, status, reasons = "needs_review", "needs_review", ["sensitive_content_review"]
        elif risky:
            state, status, reasons = "needs_review", "needs_review", ["high_risk_requires_label_and_expert"]
        else:
            state, status = "content_candidate", "agri_candidate"
        return {"status": status, "terminal_state": state, "rule_signals": signals,
                "reason_codes": reasons, "review_refs": [], "expert_review_status": "none"}


def chunk_ranges(text: str, cfg: dict):
    """Sentence/paragraph/table-row aware spans, relative to normalized text.

    No hard slicing of long sentences. Soft maximum and overlap are explicit.
    Paragraph breaks retain table rows as indivisible units.
    """
    spans, start = [], 0
    for match in re.finditer(r"[。！？!?](?:[”’\"']*)|(?<=[^\d])\.(?=\s+[A-Z])|\n", text):
        end = match.end()
        if text[start:end].strip():
            spans.append((start, end))
        start = end
    if text[start:].strip():
        spans.append((start, len(text)))
    i = 0
    while i < len(spans):
        j = i + 1
        while j < len(spans) and spans[j-1][1] - spans[i][0] < cfg["target_chars"]:
            if spans[j][1] - spans[i][0] > cfg["soft_max_chars"]:
                break
            j += 1
        s, e = spans[i][0], spans[j-1][1]
        yield s, e
        if j == len(spans):
            break
        i = max(i + 1, j - cfg["overlap_sentences"])
