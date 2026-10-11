# -*- coding: utf-8 -*-
"""Build Chinese name/description notes for every released source.

Reads the v2 ledger (publisher/title/url) + the v2 audit files (license
family + Chinese scope_summary produced during the quote-verified audit)
and writes ``provenance/source_notes_zh.json``:

    {source_id: {"name_zh": str, "note_zh": str, "license_zh": str}}

Notes are composed from audited facts only — no invented permissions.
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(r"G:\Code\RAED-AgriTrust-SLM")
RUN = "auto-release-20261010-01"

LICENSE_ZH = {
    "cc-by": "CC BY 署名许可",
    "cc-by-sa": "CC BY-SA 署名-相同方式共享",
    "cc-by-nc": "CC BY-NC 署名-非商业",
    "cc-by-nc-sa": "CC BY-NC-SA 署名-非商业-相同方式共享",
    "cc0": "CC0 公共领域贡献",
    "public_domain": "公有领域（美国联邦政府作品）",
    "open_government_statute": "公开法规/公告文本（著作权法第五条范畴）",
    "open_government_site": "政府网站内容（站点条款约束）",
    "custom_community": "自定义社区许可",
    "all_rights_reserved": "版权全部保留（默认著作权）",
    "all_rights_reserved_ai_ban": "版权全部保留且明令禁止AI使用",
    "terms_unclear": "许可条款不明",
    "none": "未找到任何许可条款",
}

# host/title keyword -> 中文名。仅覆盖可确证的知名来源；未命中者回退到原标题。
NAME_MAP = [
    ("agris", "FAO AGRIS 国际农业科技书目系统（开放数据集）"),
    ("mxode", "HuggingFace 中文农林牧渔问答数据集（Mxode/Chinese-QA-AFAF）"),
    ("agrieval", "AgriEval/AgriBench 农业大模型评测基准"),
    ("yanpioneer", "AgriEval/AgriBench 农业大模型评测基准（GitHub）"),
    ("paperharvester", "AgriEval/AgriBench 农业评测基准（HuggingFace 镜像）"),
    ("ai4agr/crop", "CROP 农业语言理解基准（NeurIPS 2024）"),
    ("crop-benchmark", "CROP 农业语言理解基准（NeurIPS 2024）"),
    ("crop-dataset", "CROP 农业问答数据集（NeurIPS 2024）"),
    ("llmlivestock", "LIVED 畜牧业多任务评测数据集"),
    ("agmmu", "AgMMU 农业多模态理解数据集"),
    ("cmmlu", "CMMLU 中文多任务语言理解测评"),
    ("ceval", "C-Eval 中文基础模型评测"),
    ("krishokchat", "KrishokChat 孟加拉农业问答数据集"),
    ("fgs.moa.gov.cn", "农业农村部法规司（农药法规文本）"),
    ("moa.gov.cn", "农业农村部（农药管理法规与公告）"),
    ("mara", "农业农村部"),
    ("natesc", "全国农业技术推广服务中心"),
    ("moj.gov.cn", "中华人民共和国司法部（法律法规库）"),
    ("npc.gov.cn", "全国人民代表大会（法律文本）"),
    ("gov.cn", "中国政府网（国务院政策文件）"),
    ("mofcom", "商务部（含禁止自动采集条款）"),
    ("mendeley", "Mendeley Data 数据存储（Elsevier，CC BY）"),
    ("datacite", "DataCite DOI 注册元数据"),
    ("elsevier", "Elsevier 文本与数据挖掘政策"),
    ("epa.gov", "美国环境保护署（EPA，公有领域）"),
    ("fao.org", "联合国粮农组织（FAO）"),
    ("openknowledge.fao", "FAO 知识库（Open Access 政策）"),
    ("cabi.org", "CABI 国际应用生物科学中心（含AI使用禁令）"),
    ("plantwise", "CABI Plantwise 植物诊所知识库"),
    ("herts.ac.uk", "PPDB 农药特性数据库（赫特福德大学）"),
    ("sitem.herts", "PPDB 农药特性数据库（赫特福德大学）"),
    ("eppo.int", "EPPO 欧洲和地中海植物保护组织"),
    ("gd.eppo", "EPPO 全球数据库"),
    ("pubag", "美国国家农业图书馆 PubAg"),
    ("nal.usda", "美国国家农业图书馆（NAL）"),
    ("usda", "美国农业部（USDA）"),
    ("agrilifeextension", "德州农工大学 AgriLife 推广（被验证拦截）"),
    ("tamu", "德州农工大学（AgriLife 推广）"),
    ("extension.iastate", "爱荷华州立大学推广（ISU Extension）"),
    ("shop.iastate", "爱荷华州立大学推广商店"),
    ("canr.msu.edu", "密歇根州立大学推广（被验证拦截）"),
    ("ohioline", "俄亥俄州立大学 Ohioline 推广手册"),
    ("usu.edu", "犹他州立大学（版权条款禁止复制）"),
    ("uc ipm", "加州大学 IPM 有害生物治理（UC IPM）"),
    ("ipm.ucanr", "加州大学 IPM 有害生物治理（UC IPM）"),
    ("openstd", "国家标准全文公开系统（openstd.samr.gov.cn）"),
    ("agridata", "农业农村部数据分平台（agridata）"),
    ("icama", "中国农药信息网（ICAMA）"),
    ("data.stats.gov", "国家统计局数据平台"),
    ("cnopendata", "CNOpenData 开放数据社区"),
    ("sppt", "SPPT 标准专利服务平台"),
    ("moe.gov.cn", "中华人民共和国教育部（公文）"),
    ("nync.shandong", "山东省农业农村厅"),
    ("shandong", "山东省农业农村厅"),
    ("nhc.gov.cn", "国家卫生健康委"),
    ("aqsc", "中国农产品质量安全网"),
    ("agri.cn", "中国农业信息网（农业部信息中心）"),
    ("caas.cn", "中国农业科学院"),
    ("jaas.ac.cn", "江苏省农业科学院"),
    ("saas.sh.cn", "上海市农业科学院"),
    ("gdaas.cn", "广东省农业科学院"),
    ("hnagri", "湖南省农业农村厅"),
    ("zaas.org", "浙江省农业科学院"),
    ("chinariceinfo", "中国水稻信息网"),
    ("ricedata", "水稻品种数据库"),
    ("ippcaas", "中国农科院植物保护研究所"),
    ("zgnjx", "中国农业科技信息网"),
    ("agritech", "农业科技信息网"),
    ("agricoop", "农业农村部国际合作司"),
    ("cau.edu.cn", "中国农业大学"),
    ("kaifeng", "开封市政府网"),
    ("qiluguquan", "齐鲁网·普法栏目"),
    ("baoqing", "宝清县人民政府（法律声明）"),
    ("szlhq", "深圳市龙华区政府（非商业许可）"),
    ("longhua", "深圳市龙华区政府（非商业许可）"),
    ("jiangyan", "姜堰区（稻米产业技术指导）"),
    ("sj.qq.com", "腾讯应用宝页面（开发者条款）"),
    ("stb.mae", "摩洛哥农业网站（bare © 页脚）"),
    ("12316", "全国农业系统公益服务热线 12316"),
    ("njtg", "全国农业科教云平台（NJTG）"),
    ("agsoso", "农业搜索镜像站"),
]


def name_zh_for(record: dict) -> str:
    blob = " ".join(str(record.get(k) or "") for k in
                    ("canonical_url", "publisher", "title", "document_type")).lower()
    for needle, zh in NAME_MAP:
        if needle in blob:
            return zh
    title = str(record.get("title") or "").strip()
    publisher = str(record.get("publisher") or "").strip()
    if title:
        return (publisher + "：" + title[:60]) if publisher and publisher not in title else title[:80]
    return publisher[:60] or record.get("source_id", "")


def main() -> int:
    ledger_path = ROOT / "data/manifests" / RUN / f"sources.auto-verified-{RUN}.json"
    audit_dir = ROOT / "data/interim/auto-release" / RUN / "rights-audit"
    out_path = ROOT / "data/processed/auto-release" / RUN / "provenance" / "source_notes_zh.json"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))

    audits: dict[str, dict] = {}
    for path in sorted(audit_dir.glob("*.v2.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        for finding in payload.get("sources", []):
            audits[finding["source_id"]] = finding

    notes = {}
    matched_named = 0
    for record in ledger["records"]:
        sid = record["source_id"]
        audit = audits.get(sid, {})
        license_family = audit.get("license_family") or record.get("license_family") or "none"
        scope = (audit.get("scope_summary") or "").strip()
        license_zh = LICENSE_ZH.get(license_family, license_family)
        name_zh = name_zh_for(record)
        if name_zh != record.get("source_id"):
            matched_named += 1
        parts = []
        if scope:
            parts.append("许可范围：" + scope)
        ob = record.get("obligations") or {}
        ob_bits = []
        if ob.get("attribution"):
            ob_bits.append("须署名")
        if ob.get("sharealike"):
            ob_bits.append("衍生数据须同许可共享（ShareAlike）")
        if ob.get("noncommercial_only"):
            ob_bits.append("仅限非商业使用")
        if ob.get("ai_use_ban"):
            ob_bits.append("禁止用于AI训练")
        if ob.get("revocable"):
            ob_bits.append("许可可撤销")
        if ob_bits:
            parts.append("义务：" + "、".join(ob_bits))
        rights = record.get("rights") or {}
        yes = [p for p in ("download", "index", "train", "distill", "redistribute", "external_teacher")
               if rights.get(p) == "yes"]
        zh_purpose = {"download": "下载", "index": "检索索引", "train": "训练",
                      "distill": "蒸馏", "redistribute": "再分发", "external_teacher": "外部教师"}
        if record.get("status") == "approved":
            parts.append("已放行用途：" + ("、".join(zh_purpose[p] for p in yes) if yes else "无"))
        elif record.get("status") == "rejected":
            parts.append("全部用途拒绝（无许可证据）")
        else:
            parts.append("状态：待核验（全部用途隔离）")
        note_zh = (license_zh + "。" + " ".join(parts)).strip()
        notes[sid] = {
            "name_zh": name_zh,
            "note_zh": note_zh[:600],
            "license_zh": license_zh,
        }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({
        "schema_version": "auto-agri-source-notes-zh-v1",
        "run_id": RUN,
        "human_review_performed": False,
        "note": "中文名与说明由审计结论（scope_summary）与台账义务合成，未引入新许可判断",
        "sources": notes,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"sources: {len(notes)} | named via map: {matched_named} | -> {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
