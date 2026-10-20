"""Render the verified preparation snapshot as a publication-size PNG.

Requires Pillow. Fonts may be overridden for other operating systems.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--facts', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cjk-font', default='/System/Library/Fonts/Supplemental/Songti.ttc')
    parser.add_argument('--number-font', default='/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf')
    args = parser.parse_args()
    facts = json.loads(args.facts.read_text(encoding='utf-8'))['facts']
    assert 0 < facts['retrieval_chunks'] <= facts['candidate_chunks']
    assert 0 < facts['canonical_records'] <= facts['input_records']
    width, height = 4500, 1950
    im = Image.new('RGB', (width, height), 'white')
    d = ImageDraw.Draw(im)
    ink, muted = '#111C32', '#5B6575'
    blue, green, gold, pale = '#1E70B5', '#269879', '#D5AE52', '#DCE2E7'

    def font(size: int, bold: bool = False, number: bool = False):
        return ImageFont.truetype(args.number_font if number else args.cjk_font,
                                  size, index=0 if number else (1 if bold else 6))

    def text(x, y, s, size=48, fill=ink, bold=False, anchor='mm', number=False):
        d.text((x, y), s, font=font(size, bold, number), fill=fill, anchor=anchor)

    text(2250, 115, '农业可信咨询课题前期数据准备情况', 86, bold=True)
    text(2250, 220, '公开农业问答  ·  FAO AGRIS文献元数据与摘要  ·  农业评测资料  ·  农药登记公告与标准目录', 44, fill=muted)
    text(2250, 295, '现有处理快照  2026年10月20日', 38, fill=muted)

    # Panel (a): a zero-based linear axis; exact labels avoid rounded-count ambiguity.
    x0, x1, y0, yt = 230, 1420, 1340, 500
    ymax = 1200000
    for tick in range(0, 1200001, 200000):
        y = y0 - tick / ymax * (y0 - yt)
        d.line((x0, y, x1, y), fill='#E9EDF1', width=2)
        d.line((x0-13, y, x0, y), fill=ink, width=4)
        text(x0-28, y, '0' if tick == 0 else f'{tick // 10000}万', 42, anchor='rm')
    d.line((x0, yt-20, x0, y0, x1, y0), fill=ink, width=5)
    text(x0, yt-80, '记录数量（条）', 44, anchor='lm')
    for x, key, label, color in [(550, 'input_records', '输入记录', blue),
                                  (1110, 'canonical_records', '规范记录', green)]:
        val = facts[key]
        y = y0 - val / ymax * (y0 - yt)
        d.rectangle((x-165, y, x+165, y0-3), fill=color)
        text(x, y-62, f'{val:,}', 64, bold=True, number=True)
        text(x, y0+68, label, 53)
    text(830, 1580, '（a）多源资料汇聚与规范化整理', 58, bold=True)

    # Panel (b): the ring denominator is candidate chunks, not input records.
    cx, cy, radius, inner = 2225, 900, 450, 315
    bbox = (cx-radius, cy-radius, cx+radius, cy+radius)
    frac = facts['retrieval_chunks'] / facts['candidate_chunks']
    d.ellipse(bbox, fill=pale)
    d.pieslice(bbox, start=-90, end=-90+360*frac, fill=green)
    d.ellipse((cx-inner, cy-inner, cx+inner, cy+inner), fill='white')
    text(cx, 790, f'{facts["candidate_chunks"]:,}', 92, fill='#076A4C', number=True)
    text(cx, 885, '候选文本片段（个）', 48)
    text(cx, 1000, f'{frac:.1%}', 76, fill=green, number=True)
    text(cx, 1080, '已纳入本地试验索引', 42, fill=muted)
    d.rectangle((1740, 1378, 1785, 1423), fill=green)
    text(1810, 1400, f'试验索引片段  {facts["retrieval_chunks"]:,}', 47, anchor='lm')
    d.rectangle((1740, 1445, 1785, 1490), fill=pale)
    text(1810, 1467, f'其余候选片段    {facts["candidate_chunks"]-facts["retrieval_chunks"]:,}', 47, anchor='lm')
    text(cx, 1580, '（b）候选知识与检索准备', 58, bold=True)

    # Panel (c): number cards avoid implying a common scale or an additive total.
    text(3650, 435, '问答研究与安全评测材料', 52, bold=True)
    cards = [
        (3020, 535, 'ordinary_qa', '普通农业问答', '问答格式与流程准备', blue, '#F1F7FC'),
        (3690, 535, 'rule_evidence_qa', '规则抽取问答样例', '附原文证据位置', green, '#EFF8F4'),
        (3020, 1000, 'candidate_eval', '候选评测题', '农业咨询评测准备', gold, '#FCF8EE'),
        (3690, 1000, 'perturbations', '数值扰动诊断样例', '数值与单位错误分析', blue, '#F1F7FC'),
    ]
    for x, y, key, label, purpose, color, bg in cards:
        d.rounded_rectangle((x, y, x+610, y+390), radius=22, fill=bg, outline='#D6E0E7', width=2)
        d.line((x+35, y+35, x+130, y+35), fill=color, width=9)
        text(x+305, y+117, f'{facts[key]:,}', 86, fill=color, number=True)
        text(x+305, y+210, label, 44, bold=True)
        text(x+305, y+285, purpose, 37, fill=muted)
        text(x+555, y+345, '条', 33, fill=muted)
    text(3650, 1580, '（c）问答与评测样例积累', 58, bold=True)

    d.line((1600, 430, 1600, 1600), fill='#E6EBEF', width=2)
    d.line((2880, 430, 2880, 1600), fill='#E6EBEF', width=2)
    d.rounded_rectangle((150, 1685, 4350, 1800), radius=24, fill='#F4F8F7')
    text(2250, 1742, '已具备的处理基础：多格式解析  →  规范化与去重  →  候选切块与检索  →  问答及评测样例整理', 47, fill='#235D50')
    text(2250, 1875, '统计口径：记录、片段与样例分别统计，不作加总；试验索引片段为候选片段的子集。', 38, fill=muted)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    im.save(args.output, dpi=(300, 300))
    print(args.output.resolve())


if __name__ == '__main__':
    main()
