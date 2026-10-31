"""Render the R1 context-field-layer audit JSON as a Chinese markdown report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def render(report: dict) -> str:
    fields = report["fields"]
    total = report["total_chunks"]
    lines: list[str] = []
    add = lines.append
    add("# R1 上下文字段层审计（自动生成）")
    add("")
    add(f"运行标识：`{report['run_id']}`　模式：`{report.get('mode', 'full')}`　状态：`{report['status']}`")
    add(f"词表版本：`{report['lexicon_version']}`　层版本：`{report['schema_version']}`")
    add("")
    add("## 一 做了什么")
    add("")
    add(
        "对活动索引中的每一个片段（不去重、不改写、不重排）补齐五类上下文口径："
        "作物、地区、生育期、时效、适用条件。原语料中这五个字段对全部片段都是字面 `null`，"
        "“没有提到”与“无法判断”混在一起；本层把两者分开，并给每个已填值留下原文证据片段与字符位置。"
    )
    add("")
    add(f"覆盖片段总数：**{total:,}**。语言字段沿用片段自带声明值，本层只做脚本一致性核对，不重新判定语种。")
    add("")
    add("## 二 覆盖率")
    add("")
    add("| 字段 | 已填 | 覆盖率 | 显式空值原因 |")
    add("|---|---:|---:|---|")
    for name, value in fields.items():
        reasons = "、".join(f"`{k}`={v:,}" for k, v in value["null_reasons"].items()) or "—"
        add(f"| `{name}` | {value['filled']:,} | {pct(value['coverage'])} | {reasons} |")
    add("")
    core = report.get("core_context", {})
    add(
        f"同时具作物与地区：**{core.get('crop_and_region', 0):,}**；"
        f"再加生育期：**{core.get('crop_region_and_stage', 0):,}**。"
        "这组数字是“能直接用于按作物—地区检索与分层评测”的片段量，明显小于 100 万，"
        "差额是显式缺失，不是被隐藏的合格量。"
    )
    add("")
    add("## 三 空值口径")
    add("")
    add("| 原因码 | 含义 |")
    add("|---|---|")
    add("| `no_lexicon_match` | 片段可读，但闭词表中没有命中，视为“未提到” |")
    add("| `no_temporal_anchor` | 片段未写出任何年份，不把采集日期当作农艺时效 |")
    add("| `unsupported_language` | 脚本（西里尔、阿拉伯等）不在闭词表可读范围内，属“无法判断”而非“未提到” |")
    add("")
    add("## 四 语言分层（前 20）")
    add("")
    add("| 声明语言 | 片段 | 词表可读 | 作物命中 | 地区命中 |")
    add("|---|---:|---:|---:|---:|")
    for language, value in report["by_language"].items():
        add(
            f"| `{language}` | {value['chunks']:,} | {value['supported']:,} | "
            f"{value['crop']:,} | {value['region']:,} |"
        )
    add("")
    add("脚本分布：" + "、".join(f"`{k}`={v:,}" for k, v in report["script_distribution"].items()))
    add("")
    conflicts = report.get("declared_script_conflicts", {})
    if conflicts:
        pairs = "、".join(f"`{k}`={v:,}" for k, v in conflicts.get("by_pair", {}).items()) or "—"
        add(
            f"声明语言与实际脚本冲突：**{conflicts.get('total', 0):,}** 条（{pairs}）。"
            "这类片段被记为 `unsupported_language`，属“本层读不了”，不是“没提到作物”；"
            "它同时是上游语料的语种声明缺陷，需在采集侧修复。"
        )
        add("")
    add("## 五 来源族分层")
    add("")
    add("| 来源族（批次） | 片段 | 作物 | 地区 | 生育期 | 年份 |")
    add("|---|---:|---:|---:|---:|---:|")
    for cohort, value in list(report["by_cohort"].items()):
        add(
            f"| `{cohort}` | {value['chunks']:,} | {value['crop']:,} | {value['region']:,} | "
            f"{value['stage']:,} | {value['year']:,} |"
        )
    add("")
    add("## 六 方法边界（必须与数字一起读）")
    add("")
    add("- **闭词表**：命中即记录，未命中即显式缺失。词表不扩充，覆盖率不会凭抽取技巧提高。")
    add("- **不做跨片段继承**：父文档出现过的作物不会扩散到同文档其他片段，否则一次提及会被算成全文证据。")
    add("- **不做主体判定**：`crop` 记录的是“片段提到了该作物”，不是“该片段研究该作物”。证据片段与字符位置随值存储，供复核者逐条判断。")
    add("- **时效只取片段自述年份**：不取出版年、不取采集时间，避免把书目时间冒充农艺有效期。")
    add("- **不改变 R1 的计数**：本层不新增也不删除任何片段，100 万量级不变；变化的是缺失从“不可见”变成“可统计”。")
    add(
        "- **偏移坐标系**：匹配在 NFKC 归一化文本上进行（全角数字与兼容字形按 ASCII 处理），"
        "因此 `evidence` 的字符位置是归一化文本内坐标，payload 用 `text_coordinate_system` 显式声明，"
        "同时给出 `raw_chars` 与 `chars`。复核时先做同一归一化，再比对偏移。"
    )
    add("")
    add("## 七 复现")
    add("")
    add("```bash")
    add("PYTHONPATH=src python scripts/build_field_layer.py --run-id field-layer-20261031-01")
    add("```")
    add("")
    add("输入绑定：")
    add("")
    add("```json")
    add(json.dumps(report.get("input_bindings", {}), ensure_ascii=False, indent=2, sort_keys=True))
    add("```")
    add("")
    add("产物：`data/processed/field-layer/<run-id>/fields.sqlite`，逐片段一行，`payload` 为 zlib 压缩的 JSON，"
        "含 `values` / `evidence`（原文表面串与起始字符）/ `null_reason`。")
    add("")
    add(f"自查：按步长 {report['recheck']['stride']} 抽样 {report['recheck']['rows']} 行复算，"
        f"不一致 {report['recheck']['payload_flag_mismatches']} 行。")
    add("")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    root = Path(args.root)
    source = root / "docs/research" / args.run_id / "field-layer.json"
    report = json.loads(source.read_text(encoding="utf-8"))
    target = root / "docs/research" / args.run_id / "field-layer.zh-CN.md"
    target.write_text(render(report), encoding="utf-8")
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
