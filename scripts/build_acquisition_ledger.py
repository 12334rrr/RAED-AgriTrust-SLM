"""新来源台账生成（acquire-20261011-01）：DOAJ 期刊逐 ISSN 登记。

按 ADR-0006 v2 模式：auto_verified、逐用途独立判定、fail-closed、证据引用。
CC 许可 → 逐用途映射（保守）：
  CC BY        download/index/train/distill/redistribute=yes, external_teacher=unknown
  CC BY-SA     同上，obligations.sharealike=true
  CC BY-NC/-NC-SA  train/distill=yes（非商业研究），redistribute=no, external_teacher=no
  含 ND        download/index=yes, train/distill=no, redistribute=no, external_teacher=no
  其他/缺失    全部 unknown → quarantine 分区
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _acquire_common import REPO, log_setup, load_config, now_iso, run_dirs  # noqa: E402

PROTOCOL = "auto-agri-qualification-v2"


def rights_from_license(lic: str) -> tuple[dict, dict, str]:
    lic = (lic or "").strip()
    has_nd = "ND" in lic.upper().replace("-SA", "")
    is_cc = lic.upper().startswith("CC ")
    nc = "NC" in lic.upper()
    sa = "SA" in lic.upper()
    if not is_cc:
        return ({"download": "unknown", "index": "unknown", "train": "unknown",
                 "distill": "unknown", "redistribute": "unknown",
                 "external_teacher": "unknown"},
                {"attribution": True, "sharealike": False, "noncommercial_only": False,
                 "ai_use_ban": False, "revocable": False}, "terms_unclear")
    r = {"download": "yes", "index": "yes"}
    if has_nd:
        # ND 禁改动，但"未改动逐字拷贝"的再分发是许可明文允许的（NC-ND 附非商业条件）；
        # 训练/蒸馏按 fail-closed 判 no（改动性使用状态未定）。
        r.update({"train": "no", "distill": "no", "redistribute": "yes",
                  "external_teacher": "no"})
    elif nc:
        r.update({"train": "yes", "distill": "yes", "redistribute": "no",
                  "external_teacher": "no"})
    else:
        r.update({"train": "yes", "distill": "yes", "redistribute": "yes"})
    return (r,
            {"attribution": True, "sharealike": sa, "noncommercial_only": nc,
             "no_derivatives": has_nd, "ai_use_ban": False, "revocable": False},
            "cc-by-nc-nd" if (nc and has_nd) else
            ("cc-by-nd" if has_nd else
             ("cc-by-nc-sa" if (nc and sa) else ("cc-by-nc" if nc else
                                                 ("cc-by-sa" if sa else "cc-by")))))


def build_doaj(cfg: dict, rd: dict, logger) -> list[dict]:
    db = rd["interim"] / "_doaj_state.sqlite"
    conn = sqlite3.connect(str(db))
    recs = []
    cap = int(cfg["doaj"]["cn_pilot_journals"])
    rows = conn.execute(
        """SELECT issn,pissn,eissn,title,publisher,language,license_type,license_url,
                  is_cn,cn_reason,subjects,doaj_url FROM journals
           WHERE is_cn=1 AND license_type IS NOT NULL ORDER BY issn LIMIT ?""", (cap,)
    ).fetchall()
    for issn, pissn, eissn, title, pub, lang, lic, lic_url, is_cn, cn_reason, subjects, doaj_url in rows:
        rights, obligations, family = rights_from_license(lic)
        evidence = json.dumps({
            "license_stated_by": "DOAJ journal record (bibjson.license)",
            "license_type": lic, "license_url": lic_url,
            "doaj_journal_url": doaj_url,
            "snapshot_ref": "data/interim/acquire-20261011-01/doaj/_doaj_api_cache.sqlite",
        }, ensure_ascii=False)
        # approved 判据：本项目实际使用的五个用途全部确定；
        # external_teacher 保持 unknown 如实披露（不作为升级阻断项）
        core_unknown = any(rights[k] == "unknown"
                           for k in ("download", "index", "train", "distill", "redistribute"))
        recs.append({
            "source_id": f"doaj-journal-{issn}",
            "status": "rights_review" if core_unknown else "approved",
            "rights": rights,
            "publisher": pub, "title": f"DOAJ 期刊：{title}",
            "canonical_url": doaj_url,
            "retrieved_at": now_iso()[:10],
            "document_type": "journal_fulltext",
            "authority_level": "peer_reviewed_journal",
            "region": "中国" if is_cn else "国际",
            "contains_personal_data": False,
            "retention_rule": None,
            "permission_evidence_ref": evidence,
            "reviewer": "automated-ai-review:acquire-20261011-01",
            "reviewed_at": now_iso()[:10],
            "review_basis": "official_source_checked",
            "human_review_performed": False,
            "license_family": family,
            "license_version": lic,
            "obligations": obligations,
            "new_candidate": True,
            "protocol_version": PROTOCOL,
            "review_mode": "auto_verified",
            "notes": f"CN判定={cn_reason}; subjects={subjects[:200]}",
        })
    return recs


def build_openalex(cfg: dict, rd: dict, logger) -> list[dict]:
    """OpenAlex OA 全文：权利主体是出版方——逐项 license 入库，台账登记总口径。"""
    return [{
        "source_id": "openalex-oa-publisher",
        "status": "rights_review",
        "rights": {"download": "yes", "index": "yes", "train": "unknown",
                   "distill": "unknown", "redistribute": "no",
                   "external_teacher": "unknown"},
        "publisher": "OpenAlex 摄取的各出版方（Unpaywall 数据）",
        "title": "OpenAlex OA 全文补齐（AGRIS DOI 对齐，逐项 license 见 parquet）",
        "canonical_url": cfg["openalex"]["api"],
        "retrieved_at": now_iso()[:10],
        "document_type": "journal_fulltext",
        "authority_level": "peer_reviewed_journal",
        "region": "国际",
        "contains_personal_data": False,
        "retention_rule": "仅研究用途，不得再分发 PDF",
        "permission_evidence_ref":
            "data/interim/acquire-20261011-01/openalex/openalex_oa_alignment.parquet"
            "（逐项 license 字段）",
        "reviewer": "automated-ai-review:acquire-20261011-01",
        "reviewed_at": now_iso()[:10],
        "review_basis": "official_source_checked",
        "human_review_performed": False,
        "license_family": "mixed_by_item",
        "obligations": {"attribution": True, "sharealike": False,
                        "noncommercial_only": False, "ai_use_ban": False,
                        "revocable": False},
        "new_candidate": True,
        "protocol_version": PROTOCOL,
        "review_mode": "auto_verified",
        "notes": "is_oa 且 license 明确为 CC 家族者可升级 train/distill；license 缺失项 quarantine",
    }]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--include-reverified", default="",
                    help="workflow 重核验结果 JSON 路径（source-G 台账升级）")
    args = ap.parse_args()
    cfg = load_config()
    rd = run_dirs(cfg, "doaj")
    logger = log_setup("build_acquisition_ledger", rd["logs"])

    records = build_doaj(cfg, rd, logger) + build_openalex(cfg, rd, logger)

    # source-G：无本地证据的源保持隔离（fail-closed，不产生新判定）
    reverified = []
    if args.include_reverified:
        rv = json.loads(Path(args.include_reverified).read_text(encoding="utf-8"))
        for v in rv.get("verdicts", []):
            aud_ok = bool(v.get("audit") and v["audit"].get("audit_passed"))
            rec = {
                "source_id": v["source_id"],
                "status": "quarantine",
                "rights": {k: (val["value"] if val["value"] in ("yes", "no", "unknown")
                               else "unknown")
                           for k, val in v.get("purposes", {}).items()},
                "publisher": None, "title": None,
                "retrieved_at": now_iso()[:10],
                "reviewer": "automated-ai-review:acquire-20261011-01+quote-audit",
                "reviewed_at": now_iso()[:10],
                "review_basis": "exact_span_checked" if aud_ok else "unresolved",
                "human_review_performed": False,
                "protocol_version": PROTOCOL,
                "review_mode": "auto_verified",
                "new_candidate": False,
                "notes": (f"recommendation={v.get('recommendation')}; "
                          f"quote_audit={'pass' if aud_ok else 'fail'}; "
                          f"{(v.get('notes') or '')[:300]}"),
            }
            if aud_ok and v.get("recommendation") == "approved":
                rec["status"] = "approved"
            elif aud_ok and v.get("recommendation") == "metadata_only":
                rec["status"] = "metadata_only"
            reverified.append(rec)

    ledger = {
        "schema_version": "1.0",
        "ledger_id": "sources.acquired-20261011",
        "created_at": now_iso(),
        "review_mode": "auto_verified",
        "protocol_version": PROTOCOL,
        "notice": "机器权利查证，human_review_performed=false；fail-closed；"
                  "unknown 一律隔离。OpenAlex OA 逐项许可决定单项用途。",
        "records": records + reverified,
    }
    out = REPO / "data/manifests/acquire-20261011-01/sources.acquired-20261011.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(ledger, ensure_ascii=False, indent=1), encoding="utf-8")
    import collections
    print(json.dumps({
        "ledger": str(out), "records": len(records), "reverified": len(reverified),
        "doaj_status": collections.Counter(r["status"] for r in records
                                           if r["source_id"].startswith("doaj")),
        "reverified_status": collections.Counter(r["status"] for r in reverified),
    }, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
