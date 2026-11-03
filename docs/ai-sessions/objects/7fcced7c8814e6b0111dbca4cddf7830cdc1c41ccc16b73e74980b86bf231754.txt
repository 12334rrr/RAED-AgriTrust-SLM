"""Rebuild actual-test span candidates with literal cue and same-sentence guards."""
import argparse,json,re,sys
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
sys.path.insert(0,str(Path(__file__).resolve().parent))
import build_r4_evalset as legacy
from raed_agritrust import r4_construction as guards,evalset
from raed_agritrust.data_completion import binding,dump,verify_binding
from raed_agritrust.data_pipeline.contract import digest
from raed_agritrust.retrieval_annotation_scope import open_annotation_view


def make_span(row,sentence,dimension,start,end,ordinal):
    if sentence not in row['text']:return None
    if dimension=='fact_entity'and not guards.plausible_name_cue(sentence[start:end]):return None
    item=legacy.build_item(row,sentence,dimension,start,end,ordinal)
    if dimension=='evidence_citation':
        cues=[m.group(0)for m in legacy._BINOMIAL.finditer(sentence)if guards.plausible_name_cue(m.group(0))]
        if not cues:cues=[m.group(0)for m in legacy._QUANTITY.finditer(sentence)]
        if not cues:return None
        item['question']=f'请从上下文中原样引用提到「{cues[0]}」的那一句，不得改写或补写。'
    item['item_id']=f'r4v4t-{ordinal:06d}'
    if guards.item_findings(item):raise ValueError('literal construction guard failed')
    return item


def pesticide(row,sentence):
    if sentence not in row['text']:return None
    product=guards.PESTICIDE.search(sentence)
    doses=[m for m in legacy._QUANTITY.finditer(sentence)if m[2]in guards.DOSE_UNITS]
    if not product or not doses:return None
    crops=legacy.field_layer._MATCHERS['crop'].find(row['text'],limit=1)
    item=legacy.pesticide_item(row,sentence,product[0],crops[0][0].replace('_',' ')if crops else None,doses[0][0])
    if guards.item_findings(item):raise ValueError('pesticide construction guard failed')
    return item


def build(root,scope_path,run_id):
    root=Path(root).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid immutable run ID')
    out=root/'data/eval'/run_id
    if out.exists():raise FileExistsError('immutable candidate release exists')
    pp=root/'data/manifests/active-consolidated-index.json';pointer=json.loads(pp.read_text());mp=root/pointer['consumption_path'];scope=binding(root,Path(scope_path).resolve())
    inputs=[binding(root,p)for p in (Path(__file__),Path(legacy.__file__),Path(guards.__file__),Path(legacy.dosage.__file__),Path(evalset.__file__),Path(legacy.field_layer.__file__),mp,pp)]+[scope]
    remaining=dict(legacy.QUOTAS);pesti_left=legacy.PESTICIDE_QUOTA;family_usage=Counter();seen=set();items=[];bindings=[];skips=Counter();corpus={}
    def add(item,row):
        nonlocal pesti_left
        key=legacy.normalise_question(item['question'])
        if item['answerable']and item['gold_answer']not in row['text']:raise ValueError('constructed answer lost original source coordinates')
        if key in seen:return False
        seen.add(key);items.append(item);family_usage[row['source_family']]+=1;corpus[row['chunk_id']]=row['source_family']
        bindings.append(dict(item_id=item['item_id'],source=legacy.source_binding(row),evidence_role='gold'if item['answerable']else'background_not_gold',expert_review_status='none'))
        return True
    view=open_annotation_view(root,scope,'test')
    try:
        for cid, in view.db.execute('SELECT cid FROM selected ORDER BY ordinal'):
            row=view.get(cid);family=row['source_family'];text=row['text']
            if len(text)<legacy.MIN_CONTEXT_CHARS or family_usage[family]>=legacy.MAX_ITEMS_PER_FAMILY:continue
            sentences=[s for s in legacy.sentences(text)if s in text];placed=False
            if pesti_left and guards.PESTICIDE.search(text):
                for sentence in sentences:
                    item=pesticide(row,sentence)
                    if item is None:continue
                    item['item_id']=f'r4v4t-p{len(items)+1:06d}'
                    if add(item,row):pesti_left-=1;placed=True;break
            if placed:continue
            for dimension in legacy.QUOTAS:
                if not remaining[dimension]or family_usage[family]>=legacy.MAX_ITEMS_PER_FAMILY:continue
                placed=False
                for sentence in sentences:
                    for found,a,b in legacy.candidate_spans(sentence):
                        if found!=dimension:continue
                        item=make_span(row,sentence,dimension,a,b,len(items)+1)
                        if item is None:skips['literal_cue_rejected']+=1;continue
                        if add(item,row):remaining[dimension]-=1;placed=True;break
                    if placed:break
            if not any(remaining.values())and not pesti_left:break
    finally:view.close()
    for ref in inputs:verify_binding(root,ref)
    out.mkdir(parents=True,exist_ok=False);ip=out/'items.jsonl';sp=out/'source_bindings.jsonl'
    for path,rows in ((ip,items),(sp,bindings)):
        with path.open('x',encoding='utf-8')as f:
            for row in rows:f.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
    loaded=evalset.load_evalset(ip);evalset.validate_evalset(loaded.items,corpus_chunks=corpus);summary=evalset.counts(loaded.items);targets=evalset.check_targets(summary,dict(total_min=500,pesticide_min=100,dimensions_min=4))
    for ref in inputs:verify_binding(root,ref)
    dump(out/'manifest.json',dict(schema_version=evalset.PROTOCOL_VERSION,run_id=run_id,synthetic=False,constructed=True,expert_review_status='none',formal_R4=0,formal_R4_eligible=False,target_scope='candidate_structure_only_not_acceptance',source_split_policy='Actual original test evidence only; no query-only relabeling',source_bindings=binding(root,sp),items_file=binding(root,ip),inputs=inputs,prompts_version='r4-deterministic-test-source-span-v3',items_sha256=digest(items),counts=summary,targets=targets,remaining_quota=remaining,pesticide_left=pesti_left,skipped=dict(skips),eval_source_families=sorted({r['source_family']for r in items}),corpus_binding=dict(index_run_id=pointer['run_id'],consumption_sha256=pointer['consumption_sha256'],pointer_sha256=binding(root,pp)['sha256']),construction=dict(method='Deterministic source-span masking; literal function-word exclusion and explicit pesticide+quantity in the same sentence; no model calls',dimensions=list(legacy.QUOTAS),max_items_per_family=legacy.MAX_ITEMS_PER_FAMILY,pesticide_answerability='dosage-rules-v1; PHI never inferred from research mentions',independent_consultation_queries=False,limitations='Entity candidates are not taxonomically verified. Same-sentence pesticide/quantity co-occurrence does not establish registered product, dose applicability or safety. All semantic relevance, gold and coverage remain pending real expert review.')))
    print(json.dumps(dict(counts=summary,remaining_quota=remaining,pesticide_left=pesti_left,formal_R4=0),ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--annotation-scope',required=True);p.add_argument('--run-id',required=True);a=p.parse_args();build(a.root,a.annotation_scope,a.run_id)
