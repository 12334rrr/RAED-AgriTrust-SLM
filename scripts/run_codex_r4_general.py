"""Create and independently review risk-labelled evaluation candidates from frozen test evidence."""
import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import time

import run_codex_data_preparation as codex
from prepare_r4_general_pool import DIMENSIONS, ROOT, read_jsonl
from raed_agritrust.acquisition import lease
from raed_agritrust.codex_aliases import invoke_resolved, verified_resolution
from raed_agritrust.codex_recovery import archive_failed_attempts, recovery_delay
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import digest, question_key, row_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.knowledge_quality import safety_findings
from raed_agritrust.preparation_pipeline import PipelineState

VERSION = 'r4-substantive-evaluation-candidates-v1'
GENERATION = (
    '每个id写一道能独立理解的中文农业咨询评测问题，围绕给定dimension：'
    'fact_entity核对对象和试验结论，numeric_unit核对数值与单位，'
    'condition_timeliness核对适用范围、地点、时期或缺失条件，evidence_citation核对哪段原文支持具体主张。'
    '问题必须自然具体，写明对象和证据语境，不是填空、考词、复制原句，也不能只问“根据文本”却不提对象。'
    '研究观察应限定试验、地区、对象及测量条件，不暗示可作普遍行动建议。'
    '仅原文可支持时decision=answer、提供简洁reference_answer和1至3个核心claims；'
    '可测试真正缺失的适用条件时decision=clarify或abstain，给明确missing_conditions、refusal_reason，'
    '不得给答案推测或伪引文，claims留空。每个引用quote须为text内连续逐字至少12字符。'
    'basis只写题目要核查的错误及依据。没有足够的农业事实、指定维度或有农药剂量及安全风险时skip=true。'
)
REVIEW = (
    '以独立核验员身份尝试否证指定维度评测题，只看给定证据与拟题，不听取拟题者的依据。'
    '核对农业实用性、自然题意、指定维度的实际区分力、适用范围、数值、单位、出处及是否遗漏主张。'
    'supported只在答案的全部核心主张都有原文支撑时为真；对澄清或拒答则检查所缺信息确实无证据。'
    'agricultural只在有农业实质内容且不是生硬填空时为真。'
    'decision_valid只在用给定上下文能正确作出答/澄清/拒答判断，维度成立且没有用药或剂量建议时为真。'
    'reason写简明判断证据，不写隐式推理。'
)


def generation_schema():
    string = {'type': 'string'}
    fields = dict(id=string, skip={'type': 'boolean'}, question=string, reference_answer=string,
                  decision={'type': 'string', 'enum': ['answer', 'clarify', 'abstain']},
                  basis=string, refusal_reason=string, missing_conditions={'type': 'array', 'items': string},
                  claims={'type': 'array', 'items': {'type': 'object',
                          'properties': {'claim': string, 'quote': string}, 'required': ['claim', 'quote'],
                          'additionalProperties': False}})
    items = dict(type='object', properties=fields, required=list(fields), additionalProperties=False)
    return dict(type='object', properties={'items': dict(type='array', items=items)},
                required=['items'], additionalProperties=False)


def check_generated(item, source):
    if item['skip'] is True:
        return 'skipped_source', None
    question = item['question'].strip()
    answer = item['reference_answer'].strip()
    if not question or not answer or not item['basis'].strip() or re.search(r'_{2,}|[（(]\s*[）)]|填空', question):
        return 'empty_or_cloze_item', None
    if safety_findings(question) or safety_findings(answer):
        return 'requires_separate_safety_review', None
    text = source['record']['text']
    sample = deepcopy(item)
    if item['decision'] == 'answer':
        if not 1 <= len(item['claims']) <= 3 or item['missing_conditions'] or item['refusal_reason'].strip():
            return 'invalid_answer_evidence', None
        for claim in sample['claims']:
            quote = claim['quote']
            if not claim['claim'].strip() or len(quote) < 12 or quote not in text:
                return 'unbound_literal_quote', None
            claim['start'] = text.index(quote)
            claim['end'] = claim['start'] + len(quote)
    elif item['decision'] in ('clarify', 'abstain'):
        if item['claims'] or not item['refusal_reason'].strip() or not any(v.strip() for v in item['missing_conditions']):
            return 'unbound_refusal', None
    else:
        return 'unknown_decision', None
    return None, sample


def convert(source, sample, judge, packet, model):
    record = source['record']
    answered = sample['decision'] == 'answer'
    labels = [source['dimension']]
    if not answered:
        labels.append('answer_without_evidence')
    item = dict(item_id=source['id'], question=sample['question'], context=record['text'],
                reference_answer=sample['reference_answer'], answerable=answered, decision=sample['decision'],
                answerability_status='model_reviewed_pending_independent_adjudication',
                labels=labels, gold_evidence=[], gold_answer=None,
                model_reference_evidence=sample['claims'], model_review_basis=judge['reason'],
                missing_conditions=sample['missing_conditions'], refusal_reason=sample['refusal_reason'],
                source_family=record['source_family'], source_chunk_id=record['chunk_id'],
                source_hash=record['source_hash'], document_version=record['doc_version'],
                parent_span=[record['char_start'], record['char_end']],
                source_attribution=record['source_attribution'], license=record['license'],
                split='test', pesticide_safety=False, prior_item_id=source['prior_item_id'],
                expert_basis_source='teacher_pending_expert', formal_R4_qualified=False,
                state='model_supported_pending_global_audit', source_origin=source['origin'],
                generation=dict(provider='codex_chatgpt_subscription', model=model, packet=packet,
                                version=VERSION, input_sha256=digest(source)))
    item['row_sha256'] = row_hash(item)
    return item


def freeze_inputs(out, pool, model):
    manifest = pool / 'manifest.json'
    info = json.loads(manifest.read_text())
    refs = [binding(ROOT, path) for path in (manifest, Path(__file__), Path(codex.__file__),
                                            ROOT / 'src/raed_agritrust/codex_aliases.py')]
    refs.extend(info['inputs'] + info['outputs'])
    question_inputs = [
        ROOT / 'data/processed/consultation-queries/consultation-queries-20261104-01/queries.jsonl',
        ROOT / 'data/eval/r4-test-source-candidates-20261104-03/items.jsonl',
        ROOT / 'data/eval/codex-pesticide-snapshots/codex-pesticide-20261117-01-s004/items.jsonl',
    ]
    refs.extend(binding(ROOT, path) for path in question_inputs)
    frozen = dict(version=VERSION, pool=str(pool.relative_to(ROOT)), model=model,
                  refs=list({ref['path']: ref for ref in refs}.values()),
                  question_inputs=[str(path.relative_to(ROOT)) for path in question_inputs])
    for stage, schema in (('generation', generation_schema()), ('review', codex.schema(True))):
        atomic_json(out / f'{stage}.schema.json', schema)
    atomic_json(out / 'inputs.json', frozen)
    return frozen


def verified_items(out, db, sources, model):
    known = {source['id']: source for source in sources}
    cache = {}
    for id_, packet, state, sample, judge, item in db.execute(
            'SELECT id,packet,state,sample,review,item FROM results ORDER BY ordinal'):
        if state != 'model_supported_pending_global_audit':
            continue
        pasted = json.loads(item)
        for stage in ('generate', 'review'):
            key = packet, stage
            if key not in cache:
                ref = json.loads((out / 'receipts' / f'{packet}-{stage}.resolved.json').read_text())
                cache[key] = {value['id']: value for value in verified_resolution(ROOT, ref)['items']}
        reason, expected = check_generated(cache[(packet, 'generate')][id_], known[id_])
        reviewed = cache[(packet, 'review')][id_]
        if (reason or expected != json.loads(sample) or reviewed != json.loads(judge)
                or pasted != convert(known[id_], expected, reviewed, packet, model)):
            raise ValueError('stored R4 item differs from verified model receipts')
        yield pasted


def snapshot(out, db, sources, model, target):
    path = out / 'model-items.jsonl'
    temp = path.with_suffix('.partial')
    with temp.open('w') as stream:
        for item in verified_items(out, db, sources, model):
            stream.write(json.dumps(item, ensure_ascii=False) + '\n')
    dimensions, decisions, families, seen = Counter(), Counter(), set(), set()
    for item in read_jsonl(temp):
        if item['row_sha256'] != row_hash(item) or item['item_id'] in seen or item['split'] != 'test':
            raise ValueError('invalid model candidate export')
        for claim in item['model_reference_evidence']:
            if item['context'][claim['start']:claim['end']] != claim['quote']:
                raise ValueError('unloadable citation span')
        dimensions[item['labels'][0]] += 1
        decisions[item['decision']] += 1
        seen.add(item['item_id'])
        families.add(item['source_family'])
    temp.replace(path)
    counts = dict(db.execute('SELECT state,count(*) FROM results GROUP BY state'))
    report = dict(schema_version=VERSION, completed=sum(counts.values()), target=target, counts=counts,
                  model_items=len(seen), dimensions=dimensions, decisions=decisions,
                  families=len(families), all_rows_loaded=True, model_receipts_verified=True,
                  formal_R4_qualified=0, global_leakage_audit='pending_release_filter')
    atomic_json(out / 'report.json', report)
    return report


def report_stage(out, pipeline, status):
    atomic_json(out / 'status.json', status)
    if pipeline is not None:
        state = PipelineState(pipeline / '_pipeline.sqlite')
        details = {key: value for key, value in status.items() if key not in ('reason', 'at')}
        phase = {'source_queue_processed': 'partial_model_review_verified', 'retry_wait': 'retry_wait'}
        try:
            state.set('r4_general', phase.get(status['status'], 'running'), details)
        finally:
            state.close()


def run(pool, out, model, pipeline=None):
    codex.GEN, codex.CHECK = GENERATION, REVIEW
    with lease(out / 'worker.lock'):
        (out / 'receipts').mkdir(exist_ok=True)
        if (out / 'inputs.json').exists():
            frozen = json.loads((out / 'inputs.json').read_text())
            if ROOT / frozen['pool'] != pool or model != frozen['model']:
                raise ValueError('worker pool or model changed')
        else:
            frozen = freeze_inputs(out, pool, model)
        for ref in frozen['refs']:
            verify_binding(ROOT, ref)
        sources = list(read_jsonl(pool / 'sources.jsonl'))
        excluded_questions = set()
        for name in frozen['question_inputs']:
            excluded_questions.update(question_key(row['question']) for row in read_jsonl(ROOT / name))
        database = out / 'reviews.sqlite'
        db = sqlite3.connect(database)
        try:
            db.execute('CREATE TABLE IF NOT EXISTS results(id TEXT PRIMARY KEY,ordinal INTEGER,packet TEXT,state TEXT,'
                       'sample TEXT,review TEXT,item TEXT,reason TEXT,question_key TEXT UNIQUE)')
            old_questions = {key for (key,) in db.execute('SELECT question_key FROM results WHERE question_key IS NOT NULL')}
            seen = excluded_questions | old_questions
            cursor = db.execute('SELECT count(*) FROM results').fetchone()[0]
            target = len(sources)
            for ordinal, (id_,) in enumerate(db.execute('SELECT id FROM results ORDER BY ordinal')):
                if id_ != sources[ordinal]['id']:
                    raise ValueError('saved completion prefix differs from frozen sources')
            attempts = 0
            while cursor < target:
                batch = sources[cursor:cursor + 12]
                generation_input = [dict(id=source['id'], dimension=source['dimension'],
                    text=source['record']['text'], title=source['record']['source_attribution']['title'])
                    for source in batch]
                packet = digest([VERSION, model, generation_input])[:24]
                report_stage(out, pipeline, dict(status='running', at=now(), completed=cursor,
                                                  target=target, packet=packet))
                try:
                    proposed = invoke_resolved(codex.invoke, ROOT, out, packet, 'generate',
                                               generation_input, model, 'http://127.0.0.1:7890')
                    items = {i['id']: i for i in proposed['items']}
                    prepared = {}
                    review_input = []
                    for source in batch:
                        rid = source['id']
                        reason, sample = check_generated(items[rid], source)
                        prepared[rid] = reason, sample
                        if reason is None:
                            proposal = {key: value for key, value in sample.items() if key not in ('basis', 'id')}
                            review_input.append(dict(id=rid, dimension=source['dimension'],
                                                     source=source['record']['text'], proposal=proposal))
                    reviewed = {}
                    if review_input:
                        reply = invoke_resolved(codex.invoke, ROOT, out, packet, 'review',
                                                review_input, model, 'http://127.0.0.1:7890')
                        reviewed = {row['id']: row for row in reply['items']}
                except RuntimeError as error:
                    attempts += 1
                    archive_failed_attempts(out / 'receipts')
                    stamp = datetime.now(timezone.utc)
                    delay = recovery_delay(str(error), stamp.isoformat(), stamp, attempts)
                    report_stage(out, pipeline, dict(status='retry_wait', reason=str(error), delay=delay,
                                                     at=now(), completed=cursor, target=target))
                    time.sleep(delay)
                    continue
                attempts = 0
                for index, source in enumerate(batch, start=cursor):
                    rid = source['id']
                    reason, sample = prepared[rid]
                    judge = reviewed.get(rid)
                    item = key = None
                    state = 'quarantine'
                    if reason is None:
                        if not all(judge[criterion] is True for criterion in ('supported', 'agricultural', 'decision_valid')):
                            reason = 'independent_review_rejected'
                        elif not judge['reason'].strip():
                            reason = 'independent_review_basis_missing'
                        else:
                            candidate = question_key(sample['question'])
                            if candidate in seen:
                                reason = 'duplicate_known_question'
                            else:
                                seen.add(candidate)
                                key = candidate
                                item = convert(source, sample, judge, packet, model)
                                state = item['state']
                    db.execute('INSERT INTO results VALUES(?,?,?,?,?,?,?,?,?)',
                               (rid, index, packet, state, json.dumps(sample, ensure_ascii=False),
                                json.dumps(judge, ensure_ascii=False), json.dumps(item, ensure_ascii=False), reason, key))
                db.commit()
                cursor += len(batch)
                if cursor == len(batch) or cursor % 48 == 0 or cursor == target:
                    print(json.dumps(snapshot(out, db, sources, model, target), ensure_ascii=False), flush=True)
            report = snapshot(out, db, sources, model, target)
        finally:
            db.close()
        atomic_json(out / 'manifest.json', dict(inputs=[binding(ROOT, out / 'inputs.json')], outputs=[
            binding(ROOT, out / name) for name in ('model-items.jsonl', 'report.json', 'reviews.sqlite')]))
        report_stage(out, pipeline, dict(status='source_queue_processed', at=now(), **report))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--pool-id', required=True)
    parser.add_argument('--model', default='gpt-6.1-sol')
    parser.add_argument('--pipeline-run')
    args = parser.parse_args()
    if not all(re.fullmatch('[a-z0-9-]{3,90}', value) for value in (args.run_id, args.pool_id, args.pipeline_run or args.run_id)):
        parser.error('invalid run id')
    pipeline = ROOT / 'data/interim' / args.pipeline_run if args.pipeline_run else None
    if pipeline and not (pipeline / '_pipeline.sqlite').is_file():
        parser.error('active pipeline ledger missing')
    run(ROOT / 'data/processed/r4-general-pool' / args.pool_id,
        ROOT / 'data/processed/r4-general-model-review' / args.run_id, args.model, pipeline)
