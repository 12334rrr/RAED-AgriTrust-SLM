"""Recheck R3 release boundaries and blind-audit a frozen diagnostic sample."""
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack, closing
from datetime import datetime
import json
from pathlib import Path
import re
import sqlite3
import time
from xml.etree import ElementTree

import publish_r3_boundary_checked_candidates as r3
import run_codex_data_preparation as codex

from raed_agritrust.acquisition import lease
from raed_agritrust.codex_aliases import invoke_resolved
from raed_agritrust.codex_recovery import archive_failed_attempts, recovery_delay
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import digest, question_key, text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.evaluation_reservations import load_active
from raed_agritrust.selection_view import unpack

ROOT, BASE = r3.ROOT, r3.BASE
MODEL = 'gpt-6.1-sol'
QUOTAS = {'clarify': 8, 'abstain': 8, 'answer': 20}
VERSION = 'r3-grounding-diagnostic-v1'
JUDGMENTS = ('supported', 'unsupported', 'uncertain')
PROMPT = (
    '独立审核问答与给定的唯一证据。对claims中每个从1开始编号的主张核对实体、数值、单位、'
    '时点、地点、条件、因果强度及适用范围。只要证据缺少必要条件即判unsupported或uncertain。'
    '逐项输出index、verdict及quote。supported必须给source中至少12个字符的连续逐字原文，'
    '其他verdict的quote为空。逐项扫描实际answer，遗漏核心可验证陈述时将omitted_core_claim置为true。'
    'decision_supported只在回答、澄清或拒答的选择均与问题和证据适当对应时为true。reason提供可审计的短说明。'
    '不提供替代答案或施药建议，不引用其他来源。'
)


def read(path):
    return json.loads(path.read_text())


def schema():
    def object_schema(fields):
        return dict(type='object', properties=fields, required=list(fields), additionalProperties=False)
    details = object_schema(dict(index={'type': 'integer'}, verdict={'type': 'string', 'enum': list(JUDGMENTS)},
                                 quote={'type': 'string'}))
    item = object_schema(dict(id={'type': 'string'}, claims={'type': 'array', 'items': details},
                              omitted_core_claim={'type': 'boolean'}, decision_supported={'type': 'boolean'},
                              reason={'type': 'string'}))
    return object_schema({'items': {'type': 'array', 'items': item}})


def stratified(rows, seed):
    used, selected = set(), []
    for decision, quota in QUOTAS.items():
        ordered = sorted(rows[decision], key=lambda item: (digest([seed, item['id']]), item['id']))
        for item in ordered:
            if item['family'] in used:
                continue
            used.add(item['family'])
            selected.append(item)
            if sum(sample['decision'] == decision for sample in selected) == quota:
                break
    return selected


def replay_original(context, dbs, raw_files, refs, stack):
    pref = context['parent_reference']
    path = ROOT / pref['path']
    if path not in dbs:
        verify_binding(ROOT, pref)
        refs.append(pref)
        dbs[path] = stack.enter_context(closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)))
    payload, = dbs[path].execute('SELECT payload FROM records WHERE rid=?', (context['record_id'],)).fetchone()
    parent = unpack(payload)
    raw = ROOT / context['upstream_locator']['path']
    if raw not in raw_files:
        ref = binding(ROOT, raw)
        xml = ElementTree.parse(raw)
        licenses = xml.findall('./front/article-meta/permissions/license')
        urls = {'http://creativecommons.org/licenses/by/4.0', 'https://creativecommons.org/licenses/by/4.0'}
        if not any(value.rstrip('/') in urls for node in licenses for child in node.iter()
                   for value in child.attrib.values()):
            raise ValueError('primary article permission no longer verifiable')
        raw_files[raw] = ref
        refs.append(ref)
    if (digest(parent) != context['parent_payload_sha256']
            or raw_files[raw]['sha256'] != context['source_hash']
            or parent['source_hash'] != context['source_hash']
            or parent['content']['text'][context['char_start']:context['char_end']] != context['text']):
        raise ValueError('sample failed original article and parent span replay')


def prepare(out, snapshot, audit, evaluation):
    refs = [binding(ROOT, Path(__file__)), binding(ROOT, Path(codex.__file__)),
            binding(ROOT, Path(r3.__file__)), *r3.frozen_outputs(snapshot / 'manifest.json'),
            *r3.frozen_outputs(audit / '_manifest.json'), *r3.frozen_outputs(evaluation / 'manifest.json')]
    rules, reservations = load_active(ROOT)
    refs.extend(reservations)
    registry = BASE / 'consultation-queries/consultation-queries-20261104-01/queries.jsonl'
    refs.append(binding(ROOT, registry))
    heldout = {question_key(row['question']) for p in (registry, evaluation / 'items.jsonl') for row in r3.read_rows(p)}
    with closing(sqlite3.connect((audit / '_audit.sqlite').as_uri() + '?mode=ro', uri=True)) as db:
        blocked = r3.boundary_keys(db)
    groups, dispositions, contexts = defaultdict(list), Counter(), {}
    populations = Counter()
    for row in r3.read_rows(snapshot / 'messages.jsonl'):
        question, answer, reasons = r3.mechanical_checks(row)
        context, item = row['context'], row['sample_id']
        reasons += r3.reasons_for_boundary(context, blocked, rules)
        if question_key(question) in heldout:
            reasons.append('consistency:active_heldout_question')
        populations[row['decision']] += 1
        if reasons:
            dispositions.update(set(reasons))
            continue
        contexts[item] = context
        groups[row['decision']].append(dict(id=item, family=row['source_family'], decision=row['decision'],
            question=question, answer=answer, source=context['text'], attribution=context['source_attribution'],
            claims=[dict(index=i, statement=claim['claim']) for i, claim in enumerate(row['claims'], start=1)]))
    if sum(populations.values()) != read(snapshot / 'report.json')['research_candidates']:
        raise ValueError('incomplete published query population')
    selected = stratified(groups, digest([VERSION, snapshot.name, audit.name, evaluation.name]))
    if not selected:
        raise ValueError('no eligible items for selected scope')
    with ExitStack() as stack:
        dbs, raws = {}, {}
        for row in selected:
            replay_original(contexts[row['id']], dbs, raws, refs, stack)
    for stage in ('generation', 'review'):
        atomic_json(out / f'{stage}.schema.json', schema())
    selection = out / 'sample.json'
    atomic_json(selection, selected)
    atomic_json(out / '_inputs.json', dict(version=VERSION, snapshot=snapshot.name, audit=audit.name,
                evaluation=evaluation.name, population=populations, boundary_flags=dispositions,
                eligible=sum(len(rows) for rows in groups.values()), quotas=QUOTAS, model=MODEL,
                inputs=list({ref['path']: ref for ref in refs}.values()), sample=binding(ROOT, selection)))


def supported(item, result):
    expected = {claim['index'] for claim in item['claims']}
    claims = result['claims']
    if (len(claims) != len(expected) or {c['index'] for c in claims} != expected
            or not result['reason'].strip()):
        return None
    for claim in claims:
        verdict, quote = claim['verdict'], claim['quote']
        if verdict not in JUDGMENTS or (verdict == 'supported' and (len(quote.strip()) < 12 or quote not in item['source'])):
            return None
        if verdict != 'supported' and quote:
            return None
    return (not result['omitted_core_claim'] and result['decision_supported']
            and all(c['verdict'] == 'supported' for c in claims))


def review(out, frozen):
    for ref in [*frozen['inputs'], frozen['sample']]:
        verify_binding(ROOT, ref)
    sample = read(ROOT / frozen['sample']['path'])
    codex.GEN = PROMPT
    codex.CHECK = PROMPT + ' 重点尝试否证答案是否过度推广。独立作答，不预设其他审核判断。'
    results, refs = [], []
    for start in range(0, len(sample), 12):
        batch = [{k: v for k, v in item.items() if k != 'family'} for item in sample[start:start + 12]]
        packet = digest([VERSION, batch])[:24]
        stages = []
        for stage in ('generate', 'review'):
            attempt = 0
            while True:
                try:
                    output = invoke_resolved(codex.invoke, ROOT, out, packet, stage, batch, MODEL, 'http://127.0.0.1:7890')
                    break
                except RuntimeError as error:
                    attempt += 1
                    archive_failed_attempts(out / 'receipts')
                    delay = recovery_delay(str(error), now(), datetime.fromisoformat(now()), attempt)
                    atomic_json(out / 'status.json', dict(at=now(), status='retry_wait', done=len(results), target=len(sample)))
                    time.sleep(delay)
            stages.append({item['id']: item for item in output['items']})
            resolved = out / 'receipts' / f'{packet}-{stage}.resolved.json'
            receipt = read(resolved)
            refs.extend([binding(ROOT, resolved), receipt['receipt'], receipt['result']])
        for item in batch:
            first, second = (stage[item['id']] for stage in stages)
            outcomes = [supported(item, verdict) for verdict in (first, second)]
            disposition = ('review_output_invalid' if None in outcomes else
                           'both_support' if all(outcomes) else 'disagreement' if any(outcomes) else 'neither_support')
            results.append(dict(id=item['id'], decision=item['decision'], first=first, second=second,
                                disposition=disposition, packet=packet))
        atomic_json(out / 'partial-results.json', results)
        atomic_json(out / 'status.json', dict(at=now(), status='running', done=len(results), target=len(sample)))
    counts = Counter(item['disposition'] for item in results)
    report = dict(version=VERSION, at=now(), tested=len(results), counts=counts, population=frozen['population'],
                  by_decision=Counter(item['decision'] for item in results), boundary_flags=frozen['boundary_flags'],
                  audited_source_families=len({item['family'] for item in sample}),
                  formal_grounding_rate=None, independent_human_review=False, new_formal_R3_records=0)
    atomic_json(out / 'report.json', report)
    atomic_json(out / 'manifest.json', dict(inputs=[binding(ROOT, out / '_inputs.json'), *refs], outputs=[
        binding(ROOT, out / name) for name in ('sample.json', 'partial-results.json', 'report.json')]))
    atomic_json(out / 'status.json', dict(at=now(), status='verified', done=len(results), target=len(sample)))
    print(json.dumps(report), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('run-id', 'snapshot', 'audit', 'r4'):
        parser.add_argument(f'--{name}', required=True)
    args = parser.parse_args()
    if not all(re.fullmatch('[a-z0-9-]{3,90}', value) for value in vars(args).values()):
        parser.error('invalid frozen input or run identity')
    out = BASE / 'r3-grounding-diagnostic' / args.run_id
    with lease(out / 'worker.lock'):
        if (out / 'manifest.json').is_file():
            r3.frozen_outputs(out / 'manifest.json')
            return
        path = out / '_inputs.json'
        if not path.is_file():
            prepare(out, BASE / 'r3-boundary-checked-candidates' / args.snapshot,
                    ROOT / 'data/interim' / args.audit, ROOT / 'data/eval/r4-model-candidate-bundles' / args.r4)
        frozen = read(path)
        if (frozen['snapshot'], frozen['audit'], frozen['evaluation'], frozen['model']) != (
                args.snapshot, args.audit, args.r4, MODEL):
            raise ValueError('resumed diagnostic scope differs')
        (out / 'receipts').mkdir(exist_ok=True)
        review(out, frozen)


if __name__ == '__main__':
    main()
