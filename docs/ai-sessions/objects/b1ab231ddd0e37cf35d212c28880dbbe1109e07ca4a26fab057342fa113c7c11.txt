"""Versioned, per-chunk qualification evidence, separate from readable data.

Rule signals never invent semantic review. Chinese variants are matched in the
original string, so every finding retains original Unicode coordinates.
"""
from collections import Counter
import json
from pathlib import Path
import re
import sqlite3
import math
from datetime import datetime

from . import sources
from .auto_release.ledger_v2 import AutoLedger
from .auto_release.index_v2 import build_sharded_index, ShardedBM25Index
from .data_completion import binding, dump, verify_binding, language_disposition
from .data_pipeline.contract import digest, normalize, file_hash
from .data_pipeline.quality import RISK, PII
from .evaluation_reservations import load_active
from .selection_view import unpack, verify, json_rows
from .source_integrity import active_integrity_view
from .data_pipeline.contract import text_hash

VERSION = 'r1-quality-evidence-v1'
CRITERIA = ('agricultural_relevance', 'independent_comprehension', 'faithful_source',
            'conditions_and_roles', 'timeliness', 'information_density', 'safety_applicability', 'semantic_duplicates')
# No script conversion and no NFKC coordinate reuse. Match real surface forms.
ADDITIONAL = re.compile(r'農藥|殺蟲|殺菌劑|除草劑|殺蟎|獸藥|休藥期|安全間隔|施藥|噴藥|用藥|'
    r'治疗|治療|过敏|過敏|臨床|临床|患病|疾病|止血|止漏血|抗炎|抗癌|神经保护|神經保護|'
    r'甲醛|秋水仙素|吉貝素|\b(?:nasal|bladder|catheter|surgery|clinical|patient|rhinosinusitis|therapeutic|endodontic)\b', re.I)


def error_statistics(errors, total):
    if type(errors)is not int or type(total)is not int or not 0<=errors<=total:raise ValueError('invalid calibration counts')
    if not total:return dict(errors=0,total=0,error_rate=None,confidence_interval=None,interval_method='Wilson95')
    p=errors/total;z=1.959963984540054;d=1+z*z/total;c=(p+z*z/(2*total))/d;h=z*math.sqrt(p*(1-p)/total+z*z/(4*total*total))/d
    return dict(errors=errors,total=total,error_rate=p,confidence_interval=[max(0.,c-h),min(1.,c+h)],interval_method='Wilson95')


def safety_findings(text):
    found = {}
    for pattern, name in ((RISK, 'existing_risk'), (ADDITIONAL, 'expanded_safety_scope'), (PII, 'sensitive_signal')):
        for m in pattern.finditer(text):
            found[m.start(), m.end(), name] = dict(kind=name, start=m.start(), end=m.end(), surface=m.group(), coordinate_system='original_chunk_unicode_characters')
    return list(found.values())


def calibration_check(row, reviewer, protocol, people, root):
    ref=people[reviewer].get('calibration_evidence')
    if not isinstance(ref,dict):return ['automated_quality_calibration_missing']
    verify_binding(root,ref);cal=json.loads((root/ref['path']).read_text())
    if cal.get('schema_version')!='r1-quality-calibration-v1' or cal.get('protocol_sha256')!=digest(protocol)or cal.get('reviewer')!=reviewer:
        return ['automated_quality_calibration_missing']
    for key in ('independent_gold_manifest','judgments','predictions','corpus'):verify_binding(root,cal[key])
    gold_manifest=json.loads((root/cal['independent_gold_manifest']['path']).read_text())
    if gold_manifest.get('protocol_sha256')!=digest(protocol)or gold_manifest.get('synthetic')is not False:
        return ['quality_calibration_not_independent_real_gold']
    if any(gold_manifest.get(k)!=cal[k]for k in ('corpus','judgments')):
        return ['quality_calibration_gold_binding_missing']
    if row.get('consolidation_source_run')not in cal.get('scope_cohorts',[])or row.get('language')not in cal.get('languages',[]):
        return ['outside_quality_calibration_scope']
    def rows(key):
        result={}
        for item in json_rows(root/cal[key]['path']):
            cid=item['chunk_id']
            if cid in result:raise ValueError('duplicate quality calibration member')
            result[cid]=item
        return result
    texts=rows('corpus');gold=rows('judgments');predicted=rows('predictions')
    if set(gold)!=set(predicted)or set(gold)!=set(texts)or len(gold)<protocol['calibration_min_examples']:
        return ['quality_calibration_incomplete']
    errors=0;observed_strata=set()
    for cid,g in gold.items():
        sample=texts[cid];observed_strata.add((sample.get('consolidation_source_run'),sample.get('language')))
        if sample.get('consolidation_source_run')not in cal['scope_cohorts']or sample.get('language')not in cal['languages']:
            return ['quality_calibration_sample_outside_declared_scope']
        who=people.get(g.get('reviewer'),{})
        if g.get('reviewer')==reviewer or who.get('role')not in ('data_quality_reviewer','domain_expert')or who.get('human_review_performed')is not True:
            return ['quality_calibration_gold_identity_not_independent']
        for key in ('authorization_evidence','independent_identity_ref'):verify_binding(root,who[key])
        p=predicted[cid];text=texts[cid]['text']
        if g.get('method')!='human_quality_review'or g.get('protocol_sha256')!=digest(protocol)or p.get('reviewer')!=reviewer or p.get('protocol_sha256')!=digest(protocol):
            return ['quality_calibration_review_provenance_missing']
        try:
            when=datetime.fromisoformat(g.get('reviewed_at',''))
            if when.tzinfo is None or when>datetime.now(when.tzinfo):raise ValueError('invalid time')
        except(ValueError,TypeError):return ['quality_calibration_gold_timestamp_invalid']
        if g.get('text_sha256')!=texts[cid]['text_sha256']or p.get('text_sha256')!=g['text_sha256']or text_hash(text)!=texts[cid]['text_sha256']:
            raise ValueError('quality calibration text/version changed')
        mismatch=False
        for criterion in CRITERIA:
            actual=g.get('criteria',{}).get(criterion,{});prediction=p.get('criteria',{}).get(criterion)
            if actual.get('decision')not in ('passed','failed')or not actual.get('basis')or not actual.get('evidence_spans')or prediction not in ('passed','failed'):
                return ['quality_calibration_labels_missing']
            for span in actual['evidence_spans']:
                a,b=span['start'],span['end']
                if type(a)is not int or type(b)is not int or not 0<=a<b<=len(text)or text[a:b]!=span['surface']:raise ValueError('calibration gold quote changed')
            mismatch |= prediction!=actual['decision']
        errors+=int(mismatch)
    if (row.get('consolidation_source_run'),row.get('language'))not in observed_strata:
        return ['quality_calibration_stratum_unrepresented']
    # Recompute the certificate's point estimate and uncertainty from labels.
    if cal.get('observations')!=error_statistics(errors,len(gold)):raise ValueError('quality calibration observations differ from actual labels')
    if errors/len(gold)>protocol['calibration_max_error_rate']:return ['quality_calibration_error_rate_failed']
    return []


def semantic_review(row, review, protocol, people, root):
    """Validate review evidence, not a saved accepted/expert_verified boolean.

    Low-risk R1 does not require an agricultural expert per row. It does
    require an accountable data-quality review or an independently calibrated
    automated reviewer. Uncalibrated AI screening remains screening.
    """
    if review is None: return ['semantic_quality_not_reviewed']
    if review.get('chunk_id') != row['chunk_id'] or review.get('text_sha256') != row['text_sha256'] or review.get('protocol_sha256') != digest(protocol):
        raise ValueError('quality review version differs')
    if review.get('method') == 'model_assisted_uncalibrated': return ['semantic_review_uncalibrated']
    who = people.get(review.get('reviewer'), {})
    if who.get('role') not in ('data_quality_reviewer', 'domain_expert', 'calibrated_automated_reviewer'):
        return ['quality_reviewer_authority_missing']
    for name in ('authorization_evidence', 'independent_identity_ref'):
        if not isinstance(who.get(name), dict): return ['quality_reviewer_authority_missing']
        verify_binding(root, who[name])
    if who['role'] == 'calibrated_automated_reviewer':
        failed=calibration_check(row,review['reviewer'],protocol,people,root)
        if failed:return failed
    elif who.get('human_review_performed')is not True or review.get('method')!='human_quality_review':
        return ['quality_review_identity_or_method_unverified']
    try:
        dt=datetime.fromisoformat(review.get('reviewed_at',''))
        if dt.tzinfo is None or dt>datetime.now(dt.tzinfo):raise ValueError('review time invalid')
    except (ValueError,TypeError):return ['quality_review_timestamp_invalid']
    failed=[]
    for criterion in CRITERIA:
        c=review.get('criteria',{}).get(criterion,{})
        if c.get('decision')!='passed' or not c.get('basis') or not c.get('evidence_spans'):failed.append('quality_pending:'+criterion);continue
        for span in c['evidence_spans']:
            a,b=span.get('start'),span.get('end')
            if type(a)is not int or type(b)is not int or not 0<=a<b<=len(row['text']) or row['text'][a:b]!=span.get('surface'):
                raise ValueError('quality assessment quote/coordinates differ')
    if review.get('decision')!='accept' or not review.get('reviewed_at'):failed.append('quality_review_incomplete')
    return sorted(set(failed))


def ledger_for(root, cohort):
    """Follow frozen boundary/legacy wrappers to their actual effective ledger."""
    queue=[root/'data/manifests'/cohort/'consumption.json'];seen=set();refs=[]
    while queue and len(seen)<10:
        path=queue.pop(0)
        if str(path)in seen:continue
        seen.add(str(path));m=json.loads(path.read_text());refs.append(binding(root,path))
        auto=path.parent/'sources.auto-verified.json';researched=path.parent/'sources.researched.json'
        if not auto.exists():
            auto_ref=m.get('inputs',{}).get('v2_ledger') if isinstance(m.get('inputs'),dict) else None
            researched_ref=m.get('inputs',{}).get('researched_ledger') if isinstance(m.get('inputs'),dict) else None
            if auto_ref and researched_ref:
                auto=verify(root,auto_ref);researched=verify(root,researched_ref)
        if auto.exists()and researched.exists():
            if m.get('ledger_sha256')and file_hash(auto)!=m['ledger_sha256']:raise ValueError('frozen effective ledger changed')
            refs.extend([binding(root,auto),binding(root,researched)])
            return AutoLedger(root,[],str(researched.relative_to(root)),str(auto.relative_to(root))),refs
        wrappers=[]
        if isinstance(m.get('input'),dict):wrappers.append(m['input'])
        if isinstance(m.get('inputs'),dict):wrappers.extend(v for k,v in m['inputs'].items()if 'consumption'in k and isinstance(v,dict))
        for ref in wrappers:
            if ref.get('consumption_path'):ref=dict(path=ref['consumption_path'],sha256=ref['consumption_sha256'])
            if str(ref.get('path','')).endswith('/consumption.json'):queue.append(verify(root,ref))
    return None,refs


def machine_reasons(row, permission, source, reserved, as_of):
    reasons=[];safety=safety_findings(row['text']);language=language_disposition(row['text'],row.get('language')or'')
    if safety:reasons.append('safety_or_sensitive_scope_requires_review')
    if language['conflict']or not language['supported']:reasons.append('language_review_pending')
    if row.get('split')!='train'or row.get('source_family')in reserved:reasons.append('not_production_index_family')
    if permission is None or source is None:reasons.append('effective_source_permission_unresolved')
    else:
        if permission['decision_ref']!=row.get('rights_decision_ref'):reasons.append('effective_permission_ref_differs')
        if not permission['purposes']['index']['eligible']:reasons.append('index_permission_not_granted')
        if any(i.severity=='error'for i in sources.validate_record(source)):reasons.append('source_ledger_invalid')
        if source.get('valid_until','')<as_of or source.get('valid_from',as_of)>as_of:reasons.append('source_permission_outside_review_period')
    if not row.get('upstream_locator',{}).get('path')or not row.get('source_hash'):reasons.append('original_provenance_missing')
    if len(row['text'].strip())<30:reasons.append('insufficient_standalone_information')
    return reasons,safety,language


def build(root, protocol_path, reviews_path, roster_path, run_id):
    root=Path(root).resolve();protocol_path=Path(protocol_path).resolve();reviews_path=Path(reviews_path).resolve();roster_path=Path(roster_path).resolve()
    protocol=json.loads(protocol_path.read_text());people=json.loads(roster_path.read_text())
    if protocol.get('schema_version')!=VERSION or protocol.get('criteria')!=list(CRITERIA)or not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid R1 quality protocol/run')
    out=root/'data/processed/knowledge-quality'/run_id;out.mkdir(parents=True,exist_ok=False)
    refs=[binding(root,p)for p in(protocol_path,reviews_path,roster_path,Path(__file__))];reviews={}
    for review in json_rows(reviews_path):
        cid=review['chunk_id']
        if cid in reviews:raise ValueError('duplicate semantic review')
        reviews[cid]=review
    reserved,resrefs=load_active(root);refs.extend(resrefs);view=active_integrity_view(root)
    db=sqlite3.connect(out/'qualification.sqlite');db.executescript('CREATE TABLE chunks(cid TEXT PRIMARY KEY,ordinal INTEGER,pkey TEXT,cohort TEXT,source_id TEXT,family TEXT,split TEXT,text_sha TEXT,row_sha TEXT,status TEXT,reasons TEXT,safety TEXT,language TEXT,permission_ref TEXT,review_ref TEXT);CREATE INDEX strata ON chunks(cohort,language,status);CREATE TABLE sources(cohort TEXT,sid TEXT,proof TEXT,PRIMARY KEY(cohort,sid));')
    counts=Counter();reason_counts=Counter();found=set();ledgers={};source_cache={};sampling={};permission_counts=Counter()
    try:
        for name in('active-consolidated-index.json','active-evidence-roles.json','active-title-review.json','active-source-integrity.json'):
            p=root/'data/manifests'/name;refs.append(binding(root,p));ptr=json.loads(p.read_text())
            if 'manifest'in ptr:refs.append(ptr['manifest'])
        ptr=json.loads((root/'data/manifests/active-consolidated-index.json').read_text());refs.append(binding(root,root/ptr['consumption_path']));refs.append(binding(root,view.base/'selection.sqlite'))
        with (out/'qualified-corpus.jsonl').open('x')as qualified,(out/'qualified-ids.jsonl').open('x')as ids,(out/'language-issues.jsonl').open('x')as langs,(out/'safety-findings.jsonl').open('x')as risks:
            for ordinal,cid,pkey,cohort in view.db.execute('SELECT ordinal,cid,pkey,cohort FROM selected ORDER BY ordinal'):
                row=view.get(cid);found.add(cid)if cid in reviews else None
                if cohort not in ledgers:
                    ledger,lrefs=ledger_for(root,cohort);ledgers[cohort]=ledger;refs.extend(lrefs)
                key=(cohort,row['source_id'])
                if key not in source_cache:
                    ledger=ledgers[cohort];source=ledger.effective_record(row['source_id'])if ledger else None;permission=ledger.decisions([row['source_id']])if ledger and source else None
                    source_cache[key]=(source,permission);db.execute('INSERT INTO sources VALUES(?,?,?)',(*key,json.dumps(dict(source=source,permission=permission),ensure_ascii=False)))
                source,permission=source_cache[key];reasons,safety,language=machine_reasons(row,permission,source,reserved,protocol['as_of'])
                for purpose in sources.PURPOSES:
                    permission_counts[purpose+(':source_permitted'if permission and permission['purposes'][purpose]['eligible']else':source_blocked_or_unresolved')]+=1
                semantic=semantic_review(row,reviews.get(cid),protocol,people,root);reasons+=semantic
                status='qualified'if not reasons else'pending_semantic_validation'if all(x in ('semantic_quality_not_reviewed','semantic_review_uncalibrated')for x in reasons)else'quarantine'
                proof=dict(chunk_id=cid,text_sha256=row['text_sha256'],source_row_sha256=digest(row),status=status,reasons=reasons,review_sha256=digest(reviews[cid])if cid in reviews else None)
                db.execute('INSERT INTO chunks VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(cid,ordinal,pkey,cohort,row['source_id'],row['source_family'],row['split'],row['text_sha256'],digest(row),status,json.dumps(reasons),json.dumps(safety,ensure_ascii=False),json.dumps(language,ensure_ascii=False),permission['decision_ref']if permission else None,proof['review_sha256']))
                if safety:risks.write(json.dumps(dict(chunk_id=cid,findings=safety),ensure_ascii=False)+'\n')
                if language['conflict']or not language['supported']:langs.write(json.dumps(dict(chunk_id=cid,language=language),ensure_ascii=False)+'\n')
                if status=='qualified':qualified.write(json.dumps(row,ensure_ascii=False)+'\n');ids.write(json.dumps(proof,ensure_ascii=False)+'\n')
                counts['scanned']+=1;counts[status]+=1;reason_counts.update(reasons)
                # Frozen diagnosis/calibration sample, no population quality claim.
                stratum=(cohort,language['script'],bool(safety));score=digest([VERSION,cid]);sample=sampling.setdefault(stratum,[]);sample.append((score,cid))
                if len(sample)>protocol['sample_per_stratum']:sample.sort();sample.pop()
                if counts['scanned']%25000==0:db.commit();print('R1 qualification rows',counts['scanned'],flush=True)
        if set(reviews)!=found:raise ValueError('review outside frozen current candidate scope')
        db.commit()
        with (out/'review-sample.jsonl').open('x')as f:
            for stratum,items in sorted(sampling.items()):
                for score,cid in sorted(items):f.write(json.dumps(dict(chunk_id=cid,stratum=stratum,selection_score=score,record=view.get(cid),criteria={c:None for c in CRITERIA},status='unreviewed'),ensure_ascii=False)+'\n')
        if counts['qualified']:
            build_sharded_index(out/'qualified-corpus.jsonl',out/'index',corpus_sha256=file_hash(out/'qualified-corpus.jsonl'),n_shards=protocol['index_shards'])
        report=dict(schema_version=VERSION,run_id=run_id,snapshot=view.m['output_id'],counts=dict(counts),reasons=dict(reason_counts),source_decisions=len(source_cache),source_permission_counts_by_chunk=dict(permission_counts),review_rows=len(reviews),sample_rows=sum(map(len,sampling.values())),quality_population_estimate=None,confidence_interval=None,formal_R1=counts['qualified'],status='qualified_subset_ready'if counts['qualified']else'in_progress',limitation='Qualification is computed from source gates and version-bound substantive review, not candidate count. Uncalibrated AI screening is not accepted for acceptance. No expert-per-row requirement for ordinary low-risk R1; safety and other tasks have their own gates. Source permission counts are not row qualification or new train/distill/egress grants.')
        dump(out/'report.json',report)
        refs=list({r['path']:r for r in refs}.values())
        # The active selected view already validates its physical sources. Bind
        # those dependencies as well, so later acceptance can replay that proof.
        for spec in view.m['index_sources']:
            for ref in spec['dependencies']:
                verify(root,ref);refs.append(binding(root,root/ref['path']))
        refs=list({r['path']:r for r in refs}.values())
        for ref in refs:verify_binding(root,ref)
        dump(out/'manifest.json',dict(schema_version=VERSION,run_id=run_id,inputs=refs,outputs=[binding(root,p)for p in sorted(out.rglob('*'))if p.is_file()],protocol=binding(root,protocol_path),reviews=binding(root,reviews_path),roster=binding(root,roster_path),source_snapshot=view.m['output_id'],report=binding(root,out/'report.json')))
        return out/'manifest.json'
    finally:db.close();view.close()


def verify_qualification(root, manifest_path):
    root=Path(root).resolve();path=Path(manifest_path).resolve();m=json.loads(path.read_text())
    if m.get('schema_version')!=VERSION:raise ValueError('unknown qualification protocol')
    for ref in m['inputs']+m['outputs']:verify_binding(root,ref)
    db=sqlite3.connect((path.parent/'qualification.sqlite').as_uri()+'?mode=ro',uri=True)
    view=None;parents={};ledgers={}
    try:
        counts=dict(db.execute('SELECT status,count(*) FROM chunks GROUP BY status'));report=json.loads((root/m['report']['path']).read_text());qualified=counts.get('qualified',0)
        if sum(counts.values())!=report['counts']['scanned']or qualified!=report['formal_R1']:raise ValueError('actual qualification database/report mismatch')
        protocol=json.loads((root/m['protocol']['path']).read_text());people=json.loads((root/m['roster']['path']).read_text());reviews={}
        for review in json_rows(root/m['reviews']['path']):
            if review['chunk_id']in reviews:raise ValueError('duplicate quality review')
            reviews[review['chunk_id']]=review
        db.executescript('CREATE TEMP TABLE exported_ids(cid TEXT PRIMARY KEY,payload TEXT);CREATE TEMP TABLE exported_rows(cid TEXT PRIMARY KEY,text_key TEXT UNIQUE);CREATE TEMP TABLE indexed(cid TEXT PRIMARY KEY);')
        for item in json_rows(path.parent/'qualified-ids.jsonl'):
            db.execute('INSERT INTO exported_ids VALUES(?,?)',(item['chunk_id'],json.dumps(item)))
        if qualified:
            view=active_integrity_view(root)
            if view.m['output_id']!=m['source_snapshot']:raise ValueError('qualification source snapshot changed')
        reserved,_=load_active(root)
        for row in json_rows(path.parent/'qualified-corpus.jsonl'):
            cid=row['chunk_id'];db.execute('INSERT INTO exported_rows VALUES(?,?)',(cid,normalize(row['text'])))
            saved=db.execute('SELECT row_sha,reasons,cohort FROM chunks WHERE cid=?',(cid,)).fetchone()
            if saved is None or digest(row)!=saved[0]or json.loads(saved[1])or view is None or view.get(cid)!=row:raise ValueError('qualified record/content/source mismatch')
            proof=json.loads(db.execute('SELECT payload FROM exported_ids WHERE cid=?',(cid,)).fetchone()[0])
            if proof.get('source_row_sha256')!=digest(row):raise ValueError('qualified ID row digest differs')
            cohort=saved[2]
            if cohort not in ledgers:ledgers[cohort]=ledger_for(root,cohort)[0]
            ledger=ledgers[cohort];source=ledger.effective_record(row['source_id'])if ledger else None;permission=ledger.decisions([row['source_id']])if source else None
            if machine_reasons(row,permission,source,reserved,protocol['as_of'])[0]or semantic_review(row,reviews.get(cid),protocol,people,root):raise ValueError('qualified row no longer has complete admission evidence')
            pkey=view.db.execute('SELECT pkey FROM selected WHERE cid=?',(cid,)).fetchone()[0];md=unpack(view.db.execute('SELECT payload FROM metadata WHERE pkey=?',(pkey,)).fetchone()[0]);pref=md['parent_reference']
            if pref['path']not in parents:parents[pref['path']]=sqlite3.connect(verify(root,pref).as_uri()+'?mode=ro',uri=True)
            parent=unpack(parents[pref['path']].execute('SELECT payload FROM records WHERE rid=?',(row['record_id'],)).fetchone()[0]);a,b=row['char_start'],row['char_end']
            if digest(parent)!=md['parent_payload_sha256']or parent['source_hash']!=row['source_hash']or text_hash(parent['content']['text'])!=row['doc_version']or not 0<=a<b<=len(parent['content']['text'])or parent['content']['text'][a:b]!=row['text']:raise ValueError('qualified parent/source span changed')
            verify(root,dict(path=row['upstream_locator']['path'],sha256=row['source_hash']))
        if qualified:
            index=ShardedBM25Index(path.parent/'index')
            try:
                for shard in index._connections():
                    for cid, in shard.execute('SELECT chunk_id FROM docs'):db.execute('INSERT INTO indexed VALUES(?)',(cid,))
            finally:index.close()
        for table in('exported_ids','exported_rows','indexed'):
            n=db.execute('SELECT count(*) FROM '+table).fetchone()[0]
            extra=db.execute("SELECT count(*) FROM(SELECT cid FROM "+table+" EXCEPT SELECT cid FROM chunks WHERE status='qualified')").fetchone()[0]
            missing=db.execute("SELECT count(*) FROM(SELECT cid FROM chunks WHERE status='qualified' EXCEPT SELECT cid FROM "+table+")").fetchone()[0]
            if n!=qualified or extra or missing:raise ValueError('qualified IDs/corpus/actual index coverage differs')
        return dict(schema_version=VERSION,status='passed'if qualified>=1000000 else'in_progress',qualified=qualified,candidate_scanned=sum(counts.values()),target=1000000,actual_ids_and_exports='passed',actual_index_members=qualified,missing=['semantic quality/review evidence or qualifying corpus volume']if qualified<1000000 else[])
    finally:
        db.close()
        if view is not None:view.close()
        for connection in parents.values():connection.close()
