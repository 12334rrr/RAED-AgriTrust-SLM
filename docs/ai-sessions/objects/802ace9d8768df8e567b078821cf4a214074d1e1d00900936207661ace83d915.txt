"""Independent training contract and mechanical citation audit.

These checks establish schema/provenance, never semantic entailment. No result
from this module counts as expert grounding calibration or formal R3.
"""
from __future__ import annotations
from datetime import datetime
import json
from pathlib import Path
from .data_pipeline.contract import row_hash, text_hash, digest, file_hash
from .data_pipeline.quality import PII

VERSION='grounded-distillation-sample-v1'
REQUIRED=('sample_id','source_family','split','snapshot_id','question','confirmed_conditions',
          'context_chunks','decision','answer','claims','missing_information','safety_flags',
          'teacher_provider','model_or_endpoint','model_revision_if_available','prompt_hash',
          'generation_parameters','generated_at','usage','cost','validator_versions','review_status','row_sha256')


def audit_sample(sample, evidence, excluded_families=()):
    """Recompute each check against frozen original evidence, not saved booleans.

    Citation positions are half-open original Unicode character indices relative
    to the chunk. Parent offsets, if needed, add the chunk's original char_start.
    No NFKC coordinate conversion is silently performed.
    """
    errors={'format_safety':[],'evidence_grounding':[],'consistency':[]}
    f,g,c=(errors[k] for k in ('format_safety','evidence_grounding','consistency'))
    if not isinstance(sample,dict):return dict(mechanical_pass=False,errors={'format_safety':['not_object']},formal_r3_eligible=False)
    missing=[k for k in REQUIRED if k not in sample]
    if missing:f.append('missing:'+','.join(missing))
    if sample.get('schema_version')!=VERSION:f.append('schema_version')
    try:
        if sample.get('row_sha256')!=row_hash(sample):f.append('row_hash')
    except (TypeError,ValueError):f.append('non_canonical_json')
    for k in ('sample_id','source_family','snapshot_id','question','answer','model_or_endpoint','prompt_hash'):
        if not isinstance(sample.get(k),str) or not sample[k].strip():f.append('invalid_text:'+k)
    for k in ('context_chunks','claims','missing_information','safety_flags'):
        if not isinstance(sample.get(k),list):f.append('invalid_list:'+k)
    for k in ('confirmed_conditions','generation_parameters','usage','cost','validator_versions'):
        if not isinstance(sample.get(k),dict):f.append('invalid_object:'+k)
    if sample.get('model_revision_if_available') is not None and not isinstance(sample.get('model_revision_if_available'),str):f.append('model_revision_type')
    usage=sample.get('usage',{})
    if isinstance(usage,dict) and any(type(usage.get(k)) is not int or usage[k]<0 for k in ('input_tokens','output_tokens')):f.append('unverified_token_usage')
    cost=sample.get('cost',{})
    if isinstance(cost,dict) and (type(cost.get('amount_micro')) is not int or cost.get('amount_micro',-1)<0 or not all(cost.get(k) for k in ('currency','rate_version','request_id'))):f.append('unverified_cost')
    if sample.get('decision') not in ('answer','clarify','abstain'):f.append('decision')
    if sample.get('teacher_provider') not in ('ark','deepseek','mock'):f.append('provider')
    if sample.get('teacher_provider')=='mock' and sample.get('synthetic') is not True:f.append('mock_requires_synthetic')
    if sample.get('review_status') not in ('pending_expert_review','reviewed'):f.append('review_status')
    try:
        when=datetime.fromisoformat(sample.get('generated_at',''))
        if when.tzinfo is None:f.append('generation_timezone')
        elif when>datetime.now(when.tzinfo):f.append('future_generation')
    except (ValueError,TypeError):f.append('generation_timestamp')
    if PII.search(json.dumps({k:sample.get(k) for k in ('question','answer','claims')},ensure_ascii=False)):f.append('sensitive_signal')
    if sample.get('split')!='train':c.append('split_not_train')
    if sample.get('source_family') in excluded_families:c.append('frozen_eval_family')
    if not isinstance(sample.get('context_chunks'),list) or not isinstance(sample.get('claims'),list):
        return dict(mechanical_pass=False,errors=errors,formal_r3_eligible=False)
    contexts={}
    for ref in sample['context_chunks']:
        if not isinstance(ref,dict):f.append('context_not_object');continue
        cid=ref.get('chunk_id');original=evidence.get(cid)
        if not original:g.append('missing_original_evidence');continue
        if cid in contexts:g.append('duplicate_context')
        contexts[cid]=original
        if original.get('artifact_kind')!='independent_original_evidence':c.append('qa_or_derived_evidence')
        for k in ('doc_version','source_hash','text_sha256','snapshot_id','source_family','split'):
            if not original.get(k) or ref.get(k)!=original.get(k):g.append('context_version:'+k)
        if text_hash(original.get('text',''))!=original.get('text_sha256'):g.append('original_text_hash')
        if original.get('source_family') in excluded_families or original.get('split')!='train':c.append('evidence_family_or_split')
        if original.get('snapshot_id')!=sample.get('snapshot_id'):c.append('sample_snapshot_mismatch')
        for p in ('train','distill','external_teacher'):
            v=original.get('rights',{}).get(p,{})
            if v.get('eligible') is not True or not v.get('evidence_ref'):c.append('unproven_purpose:'+p)
    if sample.get('source_family') not in {r.get('source_family') for r in contexts.values()}:c.append('primary_family_not_in_context')
    claim_ids=set()
    if sample.get('decision')=='answer' and not sample['claims']:g.append('answer_without_claims')
    if sample.get('decision') in ('clarify','abstain') and not sample.get('missing_information'):f.append('missing_decision_reason')
    for claim in sample['claims']:
        if not isinstance(claim,dict):f.append('claim_not_object');continue
        claim_id=claim.get('claim_id')
        if not isinstance(claim_id,str) or not claim_id or claim_id in claim_ids:f.append('claim_id')
        else:claim_ids.add(claim_id)
        if not isinstance(claim.get('text'),str) or not claim['text'].strip():f.append('claim_text')
        citations=claim.get('citations')
        if not isinstance(citations,list) or not citations:g.append('uncited_claim');continue
        for cite in citations:
            if not isinstance(cite,dict):f.append('citation_not_object');continue
            original=contexts.get(cite.get('chunk_id'))
            if not original:g.append('citation_outside_context');continue
            if cite.get('doc_version')!=original.get('doc_version'):g.append('citation_doc_version')
            p=cite.get('position',{})
            if not isinstance(p,dict):g.append('citation_position');continue
            a=p.get('start');b=p.get('end')
            if p.get('coordinate_system')!='original_unicode_characters':g.append('citation_coordinate_system')
            if type(a)is not int or type(b)is not int or not 0<=a<b<=len(original['text']):g.append('citation_range')
            elif original['text'][a:b]!=cite.get('evidence_span'):g.append('citation_span')
    # All three can pass mechanically while the claim contradicts its quote.
    # Semantic consistency/completeness and pesticide applicability require calibrated review.
    return dict(schema_version=VERSION,mechanical_pass=not any(errors.values()),errors=errors,
                semantic_support='not_measured',semantic_consistency='not_measured',core_claim_completeness='not_measured',
                pesticide_safety='not_measured',formal_r3_eligible=False,
                limitation='Exact citation and permission provenance checks do not establish claim entailment or agricultural applicability.')


def audit_jsonl(samples_path, evidence_path, output_dir, excluded_families=()):
    """Stream sample audit; duplicate question/sample IDs are quarantined."""
    out=Path(output_dir);out.mkdir(parents=True,exist_ok=False)
    inputs={str(Path(p)):file_hash(Path(p)) for p in (samples_path,evidence_path)}
    evidence={}
    with Path(evidence_path).open() as f:
        for line in f:
            row=json.loads(line)
            if row['chunk_id'] in evidence:raise ValueError('duplicate evidence id')
            evidence[row['chunk_id']]=row
    seen=set();questions=set();counts={'rows':0,'mechanical_candidates':0,'quarantined':0,'formal_R3':0}
    with Path(samples_path).open() as src,(out/'mechanical_candidates.jsonl').open('w') as passed,(out/'quarantined.jsonl').open('w') as rejected:
        for line in src:
            try:
                sample=json.loads(line)
            except json.JSONDecodeError:
                counts['rows']+=1;counts['quarantined']+=1
                rejected.write(json.dumps(dict(raw=line,audit={'mechanical_pass':False,'error':'invalid_json','formal_r3_eligible':False}))+'\n');continue
            audit=audit_sample(sample,evidence,excluded_families)
            if not isinstance(sample,dict):
                counts['rows']+=1;counts['quarantined']+=1
                rejected.write(json.dumps(dict(sample=sample,audit=audit))+'\n');continue
            sid=sample.get('sample_id');q=digest(''.join(str(sample.get('question','')).split()))
            if sid in seen or q in questions:
                audit['errors']['consistency'].append('duplicate_sample_or_question');audit['mechanical_pass']=False
            seen.add(sid);questions.add(q);counts['rows']+=1
            key='mechanical_candidates' if audit['mechanical_pass'] else 'quarantined';counts[key]+=1
            (passed if audit['mechanical_pass'] else rejected).write(json.dumps(dict(sample=sample,audit=audit),ensure_ascii=False)+'\n')
    if any(file_hash(Path(p))!=sha for p,sha in inputs.items()):raise ValueError('input changed during contract audit')
    (out/'report.json').write_text(json.dumps(dict(counts=counts,inputs=inputs,scope='mechanical_contract_only_not_formal_r3'),indent=2)+'\n')
    return counts
