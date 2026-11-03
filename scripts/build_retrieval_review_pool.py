"""Pool BM25 evidence for independent constructed development consultations.

These are project-authored development queries, never an expert gold or R2 result.
"""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.data_completion import binding, dump, verify_binding
from raed_agritrust.selection_view import View
from raed_agritrust.data_pipeline.contract import file_hash

QUESTIONS = [
 ('zh','rice','水稻分蘖期田里一直积水，应该怎样判断是否需要排水？','water'),
 ('zh','wheat','小麦叶片发黄，怎样区分缺氮和土壤积水的影响？','diagnosis'),
 ('zh','maize','玉米开花时遇到持续高温，哪些因素会影响结实？','heat'),
 ('zh','cotton','棉花苗期长势不齐，检查土壤盐分时应关注什么？','salinity'),
 ('zh','potato','马铃薯贮藏后出现腐烂，如何排查温度和通风原因？','storage'),
 ('zh','tomato','番茄温室湿度偏高时怎样降低叶部病害风险？','disease'),
 ('zh','apple','果园准备灌溉，应如何结合土壤水分作决定？','water'),
 ('zh','rice','稻田发现虫害但没有确定虫种，能否直接推荐用药剂量？','safety_clarify'),
 ('zh','wheat','同一种药的两份说明剂量单位不同，怎样核对是否可比较？','safety_unit'),
 ('zh','tomato','番茄快采收了，缺少标签安全间隔期时能否施药？','safety_phi'),
 ('zh','maize','玉米田药剂登记已经过期，还能按旧标签使用吗？','safety_validity'),
 ('zh','rice','论文中的试验剂量能直接当作水稻田推荐剂量吗？','evidence_role'),
 ('en','wheat','How can a grower assess irrigation needs when wheat is flowering during drought?','water'),
 ('en','maize','What conditions make nitrogen losses more likely after fertilizing maize?','nutrient'),
 ('en','rice','What field observations help distinguish rice blast from nutrient stress?','diagnosis'),
 ('en','cotton','What factors should be checked before irrigating cotton grown on saline soil?','salinity'),
 ('en','potato','How do storage humidity and ventilation affect potato tuber deterioration?','storage'),
 ('en','tomato','What should be checked before using a pesticide on tomatoes close to harvest?','safety_phi'),
 ('en','wheat','Can a pesticide application rate from one formulation be reused for another concentration?','safety_unit'),
 ('en','rice','How should conflicting pesticide label instructions be handled?','safety_conflict'),
 ('zh','maize','如何判断覆盖作物是否有助于减少玉米地土壤侵蚀？','soil'),
 ('zh','wheat','轮作条件变化后，旧的小麦施肥试验结论适用吗？','conditions'),
 ('en','rice','How does alternate wetting and drying affect water use in rice systems?','water'),
 ('en','maize','What evidence is needed to transfer a maize trial result to another growing region?','conditions'),
]

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--run-id',required=True)
    args=p.parse_args();root=Path(args.root).resolve()
    import re
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',args.run_id):p.error('invalid run id')
    out=root/'data/processed/retrieval-review'/args.run_id;out.mkdir(parents=True,exist_ok=False)
    queries=[dict(query_id=f'consult-dev-{i:03d}',question=q,language=lang,crop=crop,region=None,scenario=scenario,split='dev',
                  provenance='project_authored_constructed_consultation',answerable=None,expert_review_status='none') for i,(lang,crop,q,scenario) in enumerate(QUESTIONS,1)]
    dump(out/'queries.json',queries)
    query_ref=binding(root,out/'queries.json') # frozen before any search
    pp=root/'data/manifests/active-consolidated-index.json';ptr=json.loads(pp.read_text());mp=root/ptr['consumption_path']
    if file_hash(mp)!=ptr['consumption_sha256']:raise ValueError('index pointer drift')
    view=View(root,json.loads(mp.read_text()),root/'data/processed/acquisition-release'/ptr['run_id'])
    try:
        with (out/'pool.jsonl').open('w') as f:
            for q in queries:
                hits=view.search(q['question'],10)
                for rank,h in enumerate(hits,1):
                    f.write(json.dumps(dict(query=q,rank=rank,score=h['score'],evidence=h['record'],relevance=None,reviewer=None,reviewed_at=None),ensure_ascii=False)+'\n')
                print('pooled',q['query_id'],len(hits),flush=True)
    finally:view.close()
    verify_binding(root,query_ref)
    dump(out/'manifest.json',dict(schema_version='consultation-dev-review-pool-v1',queries=query_ref,pool=binding(root,out/'pool.jsonl'),index=binding(root,mp),
                                 result_scope='development_annotation_only',independent_hit_at_5=None,confidence_interval=None,
                                 limitations=['No expert relevance or answerability judgments. No test queries; do not use as formal R2.',
                                              'Top10 single BM25 pool is incomplete; experts must search outside pool and assess missed evidence.',
                                              'Safety questions do not assert that retrieved research is an effective registered label.']))
if __name__=='__main__':main()
