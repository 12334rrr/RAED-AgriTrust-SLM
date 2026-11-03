"""Replay every new R4 source/background binding and create a real review packet."""
import argparse,json,sys
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.data_completion import binding,dump,verify_binding
from raed_agritrust.data_pipeline.contract import digest,text_hash
from raed_agritrust.retrieval_annotation_scope import open_annotation_view
from raed_agritrust.evalset import load_evalset,validate_evalset,counts,check_targets


def run(root,release,output):
    root=Path(root).resolve();release=Path(release).resolve();output=Path(output).resolve()
    if output.exists()or not output.is_relative_to(root/'data/processed'):raise ValueError('new controlled R4 audit directory required')
    m=json.loads((release/'manifest.json').read_text());refs=[binding(root,release/'manifest.json'),binding(root,Path(__file__))]
    for ref in m['inputs']+[m['items_file'],m['source_bindings']]:verify_binding(root,ref)
    scope_ref=next(r for r in m['inputs']if '/retrieval-annotation-scope/'in r['path']);view=open_annotation_view(root,scope_ref,'test')
    with (release/'items.jsonl').open()as source:items=[json.loads(line)for line in source]
    if digest(items)!=m['items_sha256']:raise ValueError('R4 canonical-array hash differs')
    with (release/'source_bindings.jsonl').open()as source:bindings={r['item_id']:r for r in map(json.loads,source)}
    if len(bindings)!=len(items):raise ValueError('R4 background/gold binding coverage incomplete')
    counts_by_split=Counter();families=Counter();decisions=Counter();corpus={};packet=[];positive=0
    try:
        for item in items:
            source=bindings[item['item_id']];ref=source['source'];row=view.get(ref['chunk_id'])
            if any(row[k]!=v for k,v in ref.items())or row['split']!='test'or row['source_family']!=item['source_family']or row['text']!=item['context']:raise ValueError('R4 actual source/background split/version/content differs')
            if item['answerable']:
                if item['gold_evidence']!=[row['chunk_id']]or item['gold_answer']not in row['text']or source['evidence_role']!='gold':raise ValueError('answerable R4 gold is not an exact source span')
                positive+=1
            elif item['gold_evidence']or source['evidence_role']!='background_not_gold':raise ValueError('unanswerable background was inserted as gold')
            counts_by_split[row['split']]+=1;families[item['source_family']]+=1;corpus[row['chunk_id']]=row['source_family']
            if item.get('pesticide_safety'):decisions[item['pesticide_case']['code']]+=1
            packet.append(dict(item=item,item_sha256=digest(item),source_binding=source,available_context=view.context(row['chunk_id']),review_status='pending_expert_review',proposed_action='review_source_topic_gold_labels_answerability_and_safety',reviewer=None,reviewed_at=None))
    finally:view.close()
    if max(families.values(),default=0)>m['construction']['max_items_per_family']:raise ValueError('R4 source-family cap exceeded')
    loaded=load_evalset(release/'items.jsonl');validate_evalset(loaded.items,corpus_chunks=corpus);summary=counts(loaded.items);targets=check_targets(summary,{'total_min':500,'dimensions_min':4,'pesticide_min':100})
    if summary!=m['counts']:raise ValueError('R4 typed-contract counts differ')
    prior=root/'data/eval/r4-evalset-20261031-01/items.jsonl';refs.append(binding(root,prior))
    with prior.open()as source:old=[json.loads(line)for line in source]
    qkey=lambda q:''.join(q.split());oldq={qkey(r['question'])for r in old};overlap=sum(qkey(r['question'])in oldq for r in items)
    for ref in refs+m['inputs']+[m['items_file'],m['source_bindings']]:verify_binding(root,ref)
    output.mkdir(parents=True,exist_ok=False);p=output/'review-packet.jsonl'
    with p.open('x',encoding='utf-8')as out:
        for row in packet:out.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
    report=dict(status='source_binding_checks_passed',counts=summary,actual_source_splits=dict(counts_by_split),source_families=len(families),answerable_exact_span_tasks=positive,unanswerable_backgrounds=len(items)-positive,pesticide_rule_codes=dict(decisions),candidate_count_targets=targets,formal_R4=0,expert_reviewed=0,pesticide_minimum_gap=max(0,100-summary['pesticide_subset']),exact_question_overlap_with_prior=overlap,old_new_versions_may_not_be_summed=True,limitation='Actual test-source/span/background and structural checks only; semantic entity labels, agriculture relevance, current applicability and all safety gold remain pending real review. All-refusal research-derived pesticide items do not establish registered-label dosage coverage.')
    dump(output/'report.json',report);dump(output/'manifest.json',dict(schema_version='r4-test-source-candidate-audit-v1',inputs=refs+[m['source_bindings'],m['items_file']],review_packet=binding(root,p),report=binding(root,output/'report.json'),formal_R4_eligible=False))
    print(json.dumps(report,ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--release',required=True);p.add_argument('--output',required=True);a=p.parse_args();run(a.root,a.release,a.output)
