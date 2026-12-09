"""只读数据下载中心：统一暴露当前已发布、经绑定校验的可下载数据集。

设计约束（与现有看板一致）：
- 只消费已激活、已冻结、逐字节绑定校验的发布视图；任何视图不可用时该数据集标记 unavailable，
  不退回未核验候选、不伪造数量。
- 目录只报告真实字节数、真实行数，数量不相加；正式 R1–R4 仍为 0，各数据集用途边界原样透出。
- 样例分页每页上限 10 条；限量下载按 NDJSON 行流式写出，带上限，避免整文件读入内存。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..data_completion import verify_binding

# 每个数据集：id -> 打开视图的工厂、用途说明、字段来源。
# count/bytes 由视图实际内容读出，不写死；这样发布版本切换后数字自动跟随且仍经绑定校验。
_PAGE = 10
_MAX_DOWNLOAD = 2_000_000  # 单次限量下载硬上限（行）；全量下载走原始导出接口。


class DatasetError(ValueError):
    pass


def _root(root):
    return Path(root).resolve()


def _open(root, dataset):
    """返回 (view, close_fn)。视图构造内部完成活动指针与全部输出绑定校验。"""
    if dataset == "library":
        from ..reference_library import Library
        v = Library(root)
        rel = "records.jsonl"
        ref = next((r for r in v.manifest["outputs"] if r["path"].endswith("/" + rel)), None)
        if ref is None:
            v.close()
            raise DatasetError("阅读资料导出未绑定")
        verify_binding(root, ref)
        return v, v.close, root / ref["path"], v.summary().get("records", 0)

    if dataset == "text_training":
        from ..paragraph_data import ParagraphData
        v = ParagraphData(root)
        path = v.export("cpt_train", v.view)
        return v, v.close, path, v.summary().get("cpt_train", 0)

    if dataset == "evidence_qa":
        from ..training_data import TrainingData
        v = TrainingData(root)
        path = v.export("messages_train", v.view)
        return v, v.close, path, v.summary().get("messages_train", 0)

    if dataset == "r1_qualification":
        from ..r1_active_guard import open_qualification
        v = open_qualification(root)
        path = v.export("qualified_corpus")
        return v, v.close, path, v.summary().get("qualified_by_task_spec", 0)

    if dataset == "data_foundation":
        from ..data_foundation import Foundation
        v = Foundation(root)
        path = v.export("members")
        return v, v.close, path, v.summary().get("scanned", 0)

    if dataset == "expert_review":
        from .. import expert_review_package as erp
        v = erp.Package(root)
        path = v.export("review_items")
        return v, v.close, path, v.summary().get("scanned", 0)

    raise DatasetError("未知数据集")


_CATALOG = (
    dict(id="library", name="本地农业资料库", unit="条",
         description="已核对许可与来源的阅读正文；可用于本机阅读、引用和检索实验，训练用途未放行。",
         purpose="本机阅读 / 引用 / 检索"),
    dict(id="text_training", name="完整农业正文训练", unit="段",
         description="来自开放许可论文的完整英文段落，已核对出处、许可与来源族拆分；可用于本机继续预训练。",
         purpose="本机继续预训练"),
    dict(id="evidence_qa", name="定义证据问答 SFT", unit="组",
         description="带原文引用与训练 messages 的证据问答；问答与 messages 是同一批数据。",
         purpose="本机证据使用 SFT"),
    dict(id="r1_qualification", name="R1 任务书口径资格原文", unit="条",
         description="按任务书 11 条机器规则重放后判定合格的原文语料；非专家语义审核，正式 R1 仍为 0。",
         purpose="任务书口径资格（机器规则）"),
    dict(id="data_foundation", name="逐用途数据交付", unit="行",
         description="逐条落盘的四种终态与六项用途判定；download/index 已判定，train 等仍为 unknown。",
         purpose="逐用途本机交付"),
    dict(id="expert_review", name="农业专家送审包", unit="条",
         description="统一格式的送审材料，评审区为空白；human_review_performed=false，不是合格数据。",
         purpose="专家送审（未评审）"),
)


def catalog(root):
    """数据集清单：真实字节数、真实记录数、用途、可用性。单个失败不影响其它数据集。"""
    root = _root(root)
    items = []
    for spec in _CATALOG:
        item = dict(spec)
        try:
            view, close, path, count = _open(root, spec["id"])
            try:
                item.update(available=True, bytes=path.stat().st_size, records=int(count),
                            filename=path.name, notice=_notice(view))
            finally:
                close()
        except Exception as exc:  # noqa: BLE001 - 单个数据集失败只降级自身
            item.update(available=False, bytes=0, records=0, filename="",
                        error=type(exc).__name__ + ": " + str(exc)[:120])
        items.append(item)
    return dict(schema_version="download-center-v1", root=str(root),
                page_size=_PAGE, max_download=_MAX_DOWNLOAD,
                formal_release="R1-R4 formal release is 0; figures are local-purpose only.",
                items=items)


def _notice(view):
    report = getattr(view, "report", None)
    if isinstance(report, dict) and isinstance(report.get("notice"), str):
        return report["notice"]
    return ""


def _sample(root, dataset, after, limit):
    root = _root(root)
    view, close, _path, _count = _open(root, dataset)
    try:
        if dataset == "library":
            page = view.page("", "", after, limit)
            rows = [it["record"] for it in page["items"]]
        elif dataset in ("text_training", "evidence_qa"):
            page = view.page(view.view, "", after, limit)
            rows = page["items"]
        elif dataset == "r1_qualification":
            # 清单只报机器规则合格数，样例也只看 qualified，避免混入被排除项。
            page = view.query("qualified", "", limit, after)
            rows = page["items"]
        elif dataset == "data_foundation":
            page = view.query("", "", "", "", "", limit, after)
            rows = page["items"]
        elif dataset == "expert_review":
            page = view.query("", "", "", limit, after)
            rows = page["items"]
        else:
            raise DatasetError("未知数据集")
        return dict(dataset=dataset, total=int(page.get("total", 0)), items=rows,
                    next_cursor=page.get("next_cursor"))
    finally:
        close()


def sample(root, dataset, after=0, limit=_PAGE):
    if dataset not in {s["id"] for s in _CATALOG}:
        raise DatasetError("未知数据集")
    if type(limit) is not int or not 1 <= limit <= _PAGE:
        raise DatasetError("样例每页最多 10 条")
    if type(after) is not int or after < 0:
        raise DatasetError("分页游标无效")
    return _sample(root, dataset, after, limit)


def export_path(root, dataset):
    """返回经绑定校验的导出文件绝对路径与文件名。供全量下载与限量下载共用。"""
    root = _root(root)
    if dataset not in {s["id"] for s in _CATALOG}:
        raise DatasetError("未知数据集")
    view, close, path, count = _open(root, dataset)
    close()  # 路径已校验并取出；文件本身由调用方按只读方式打开
    return path, path.name, int(count)


def iter_lines(path, limit):
    """按行流式读取 NDJSON，最多 limit 行；limit<=0 表示不设行数上限（全量）。"""
    n = 0
    with Path(path).open("rb") as fh:
        for line in fh:
            if limit and n >= limit:
                break
            yield line
            n += 1
