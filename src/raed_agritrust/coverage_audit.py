"""Literal coverage inventory for required South Xinjiang crop directions.

Positions establish text mentions only. Co-mentions do not confirm a crop's
region, agronomic applicability, factual correctness or formal R1 eligibility.
"""
from collections import Counter,defaultdict
import json
from pathlib import Path
import re

from .acquisition import lease
from .data_pipeline.contract import file_hash
from .data_pipeline.inventory import atomic_json,now

VERSION='literal-agri-coverage-audit-v2'
PATTERNS={
    'south_xinjiang':r'南疆|\b(?:southern|south)[ -]+Xinjiang\b',
    'xinjiang_literal':r'新疆|\bXinjiang\b',
    'tarim_basin':r'塔里木盆地|\bTarim[ -]+Basin\b',
    'cotton':r'棉花|棉田|\bcotton(?:seed)?\b',
    'wheat':r'小麦|冬麦|春麦|\bwheat\b',
    'orchard_fruit':r'林果|果树|果园|枣树|核桃|葡萄|石榴|\b(?:orchards?|jujubes?|walnuts?|grapes?|pomegranates?)\b',
    'protected_structure':r'温室|大棚|日光棚|\bgreenhouses?\b|\bprotected cultivation\b',
    'vegetable':r'蔬菜|番茄|黄瓜|辣椒|茄子|\b(?:vegetables?|tomato(?:es)?|cucumbers?|peppers?|eggplants?)\b',
}
COMPILED={key:re.compile(value,re.I) for key,value in PATTERNS.items()}


def mentions(text):
    found={name:[{'start':m.start(),'end':m.end()} for m in pattern.finditer(text)]
           for name,pattern in COMPILED.items()}
    found={name:spans for name,spans in found.items() if spans}
    if 'protected_structure'in found and 'vegetable'in found:
        found['protected_vegetable_co_mentions']=found['protected_structure']+found['vegetable']
    return found


def known_qa_source(row):
    if row.get('source_id')=='disc-mxode-chinese-qa-afaf':return True
    attribution=row.get('source_attribution')
    if not isinstance(attribution,dict):return False
    return attribution.get('canonical_url')=='https://huggingface.co/datasets/Mxode/Chinese-QA-AFAF'


CORE_CROPS=('cotton','wheat','orchard_fruit','protected_vegetable_co_mentions')


def document_co_mentions(documents):
    south=documents.get('south_xinjiang',set())
    return {crop:len(south & (documents.get('protected_structure',set()) & documents.get('vegetable',set())
                             if crop=='protected_vegetable_co_mentions'else documents.get(crop,set())))
            for crop in CORE_CROPS}


def audit(root,run_id,input_run):
    root=Path(root).resolve()
    if not all(re.fullmatch(r'[a-z0-9][a-z0-9-]{2,90}',value)for value in [run_id,input_run]):
        raise ValueError('invalid coverage/input run')
    manifest=root/'data/manifests'/input_run/'consumption.json';manifest_sha=file_hash(manifest)
    source=json.loads(manifest.read_text());corpus=root/'data/processed/acquisition-release'/input_run/'knowledge_corpus.jsonl'
    if source.get('indexed_id_coverage')!=1.0 or file_hash(corpus)!=source['corpus_sha256']:
        raise ValueError('coverage input not a complete frozen index')
    work=root/'data/interim'/run_id;destination=root/'data/quarantine/coverage'/run_id
    module_sha=file_hash(Path(__file__))
    with lease(work/'_worker.lock'):
        if destination.exists()or(root/'data/manifests'/run_id).exists()or(work/'_matches.jsonl').exists():
            raise FileExistsError('coverage audit is immutable')
        counts=Counter();documents=defaultdict(set);families=defaultdict(set);by_cohort=defaultdict(Counter)
        qa=Counter();co_mentions=Counter();co_qa=Counter();sample_ids=defaultdict(list);rows=0;attribution_formats=Counter()
        qa_documents=set()
        output=work/'_matches.jsonl'
        with corpus.open()as reader,output.open('w')as writer:
            for line in reader:
                row=json.loads(line);rows+=1;found=mentions(row['text'])
                attribution_formats[type(row.get('source_attribution')).__name__]+=1
                if not found:continue
                # This exact dataset is already documented as unverified QA;
                # absence of this identity does not prove another evidence type.
                is_qa=known_qa_source(row)
                if is_qa:qa_documents.add(row['doc_id'])
                cohort=row.get('consolidation_source_run','unclassified')
                for name in found:
                    counts[name]+=1;documents[name].add(row['doc_id']);families[name].add(row['source_family'])
                    by_cohort[name][cohort]+=1;qa[name]+=int(is_qa)
                    if len(sample_ids[name])<10:sample_ids[name].append(row['chunk_id'])
                if 'south_xinjiang'in found:
                    for crop in CORE_CROPS:
                        if crop in found:co_mentions[crop]+=1;co_qa[crop]+=int(is_qa)
                writer.write(json.dumps(dict(chunk_id=row['chunk_id'],doc_id=row['doc_id'],source_family=row['source_family'],
                            source_hash=row['source_hash'],source_run=cohort,known_unverified_qa_source=is_qa,
                            mentions=found,position_system='indexed_chunk_unicode_codepoints',
                            status='literal_mentions_not_confirmed_conditions'),ensure_ascii=False)+'\n')
        if rows!=source['index_eligible_chunks'] or file_hash(corpus)!=source['corpus_sha256'] or file_hash(manifest)!=manifest_sha:
            raise ValueError('coverage input changed or record coverage incomplete')
        if file_hash(Path(__file__))!=module_sha:raise ValueError('coverage implementation changed')
        destination.mkdir(parents=True);output.rename(destination/'matches.jsonl')
        dimensions={name:dict(chunk_mentions=counts[name],distinct_documents=len(documents[name]),
                             distinct_source_families=len(families[name]),known_unverified_qa_mentions=qa[name],
                             other_mentions_unclassified=counts[name]-qa[name],by_input_cohort=dict(by_cohort[name]),
                             sample_chunk_ids=sample_ids[name]) for name in list(PATTERNS)+['protected_vegetable_co_mentions']}
        result=dict(schema_version=VERSION,at=now(),run_id=run_id,status='literal_inventory_complete',
                    input_run=input_run,input_rows=rows,corpus_sha256=source['corpus_sha256'],
                    consumption_sha256=manifest_sha,module_sha256=module_sha,patterns=PATTERNS,
                    dimensions=dimensions,
                    south_xinjiang_same_chunk_crop_co_mentions={crop:co_mentions[crop]for crop in CORE_CROPS},
                    south_xinjiang_same_chunk_known_qa_co_mentions={crop:co_qa[crop]for crop in CORE_CROPS},
                    south_xinjiang_same_document_crop_co_mentions=document_co_mentions(documents),
                    south_xinjiang_same_document_known_qa_co_mentions=document_co_mentions(
                        {key:value & qa_documents for key,value in documents.items()}),
                    source_attribution_formats=dict(attribution_formats),
                    matches_path=str((destination/'matches.jsonl').relative_to(root)),
                    matches_sha256=file_hash(destination/'matches.jsonl'),formal_R1=0,
                    precision_and_recall='not_measured',
                    scope='Literal body mentions, same-chunk and same-indexed-document co-mentions only; '
                          'document intersections include separate indexed chunks, not unindexed parent content. '
                          'No topic/region/condition validation, '
                          'consultation coverage, geographic assignment or knowledge qualification. Tarim and general '
                          'Xinjiang remain distinct from explicit South Xinjiang. Known QA is separate; other sources '
                          'are not automatically classified as authoritative or factually verified.')
        atomic_json(root/'data/manifests'/run_id/'consumption.json',result)
        return result
