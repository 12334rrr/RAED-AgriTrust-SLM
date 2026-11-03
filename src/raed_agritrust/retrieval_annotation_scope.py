"""Test-source candidates for annotation, never a qualified evaluation index."""
import hashlib,json,re,sqlite3
from collections import Counter,defaultdict
from pathlib import Path
from .data_completion import binding,dump,verify_binding,route_evidence
from .data_pipeline.contract import digest,text_hash
from .selection_view import verify
from .source_integrity import IntegrityView,active_integrity_view

VERSION='retrieval-annotation-source-scope-v2'


def build(root,run_id):
    root=Path(root).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid annotation scope ID')
    dest=root/'data/processed/retrieval-annotation-scope'/run_id;dest.mkdir(parents=True,exist_ok=False)
    names=('active-consolidated-index.json','active-evidence-roles.json','active-title-review.json','active-source-integrity.json');paths=[root/'data/manifests'/n for n in names];saved=[p.read_bytes()for p in paths];p,r,t,i=map(json.loads,saved)
    mp=verify(root,dict(path=p['consumption_path'],sha256=p['consumption_sha256']));m=json.loads(mp.read_text());base=root/'data/processed/acquisition-release'/p['run_id'];view=active_integrity_view(root)
    refs=[binding(root,x)for x in paths+[mp,base/'selection.sqlite',Path(__file__)]]+[r['manifest'],t['manifest'],i['manifest']]
    im=json.loads(verify(root,i['manifest']).read_text());refs.extend(im['outputs']);counts=Counter();splits=Counter();h=hashlib.sha256();db=sqlite3.connect(dest/'members.sqlite')
    r4=root/'data/eval/r4-evalset-20261031-01/items.jsonl';refs.append(binding(root,r4))
    with r4.open()as source:old_items=[json.loads(line)for line in source]
    r4families={item['source_family']for item in old_items};contexts=defaultdict(list);matched=defaultdict(list)
    for item in old_items:contexts[(text_hash(item['context']),item['source_family'])].append(item)
    db.executescript('''CREATE TABLE members(cid TEXT PRIMARY KEY,pkey TEXT NOT NULL,row_sha TEXT NOT NULL,doc_id TEXT NOT NULL,family TEXT NOT NULL,split TEXT NOT NULL CHECK(split IN ('dev','test')),doc_version TEXT NOT NULL,text_sha TEXT NOT NULL,index_rights_ref TEXT NOT NULL,quality_evidence_ref TEXT,length INTEGER NOT NULL);
    CREATE TABLE families(family TEXT PRIMARY KEY,split TEXT NOT NULL);
    CREATE TABLE documents(doc_id TEXT PRIMARY KEY,split TEXT NOT NULL);''')
    try:
        for cid,pkey,row_sha,length in view.db.execute('SELECT cid,pkey,row_sha,length FROM selected ORDER BY ordinal'):
            row=view.get(cid);split=row['split'];family=row['source_family'];doc=row['doc_id']
            if split not in ('train','dev','test'):raise ValueError('unknown source split')
            for table,key,value in [('families','family',family),('documents','doc_id',doc)]:
                found=db.execute(f'SELECT split FROM {table} WHERE {key}=?',(value,)).fetchone()
                if found and found[0]!=split:raise ValueError('source family/document crosses splits')
                if not found:db.execute(f'INSERT INTO {table} VALUES(?,?)',(value,split))
            counts['source_candidates_scanned']+=1;splits[split]+=1;h.update(json.dumps([cid,row_sha,family,split],separators=(',',':')).encode()+b'\n')
            for item in contexts.get((row['text_sha256'],family),[]):
                if item['context']!=row['text']:raise ValueError('R4 source context hash collision')
                matched[item['item_id']].append(dict(chunk_id=cid,row_sha256=row_sha,source_split=split,source_family=family,doc_version=row['doc_version'],parent_span=[row['char_start'],row['char_end']],index_rights_ref=row['rights_decision_ref']))
            reserved_non_test=family in r4families and split!='test'
            counts['reserved_r4_non_test_source_chunks']+=reserved_non_test
            if split in ('dev','test')and not reserved_non_test:
                if not row.get('rights_decision_ref')or text_hash(row['text'])!=row['text_sha256']:raise ValueError('test source lacks exact text/index rights reference')
                # Keep the actual formal gate closed: source-role and literal
                # screening are not a qualified quality_evidence_ref.
                try:route_evidence(dict(artifact_kind='independent_original_evidence',source_family=family,split=split,index_rights_ref=row['rights_decision_ref'],quality_evidence_ref=None),'evaluation_index',set())
                except ValueError:counts['formal_evaluation_gate_blocked']+=1
                else:raise ValueError('unqualified candidate passed formal evaluation gate')
                db.execute('INSERT INTO members VALUES(?,?,?,?,?,?,?,?,?,?,?)',(cid,pkey,row_sha,doc,family,split,row['doc_version'],row['text_sha256'],row['rights_decision_ref'],None,length));counts[split+'_source_candidates']+=1;counts[split+'_token_length']+=length
            if counts['source_candidates_scanned']%50000==0:db.commit();print('annotation source scan',counts['source_candidates_scanned'],'test candidates',counts['test_source_candidates'],flush=True)
        db.commit()
        if counts['source_candidates_scanned']!=view.n:raise ValueError('annotation source scan incomplete')
        conflicts=[]
        for family in r4families:
            found=db.execute('SELECT split FROM families WHERE family=?',(family,)).fetchone()
            if found and found[0]!='test':conflicts.append(dict(family=family,source_split=found[0]))
        test_families=db.execute("SELECT count(DISTINCT family) FROM members WHERE split='test'").fetchone()[0]
        if db.execute("SELECT count(*) FROM members WHERE split='dev' AND family IN ("+','.join('?'for _ in r4families)+')',tuple(r4families)).fetchone()[0]:raise ValueError('reserved R4 family entered dev annotation source')
    finally:view.close();db.close()
    for ref in refs:verify_binding(root,ref)
    if [x.read_bytes()for x in paths]!=saved:raise ValueError('candidate snapshot changed while building annotation scope')
    dispositions=Counter();proposals=dest/'r4-split-proposals.jsonl'
    with proposals.open('x',encoding='utf-8')as out:
        for item in old_items:
            matches=matched[item['item_id']]
            action='quarantine_missing_or_ambiguous_source_context'if len(matches)!=1 else 'quarantine_source_split_mismatch'if matches[0]['source_split']!=item['split']else 'retain_candidate_pending_expert_and_semantic_review'
            if matches and item['gold_evidence']and set(item['gold_evidence'])!={m['chunk_id']for m in matches}:action='quarantine_gold_context_binding_mismatch'
            dispositions[action]+=1;out.write(json.dumps(dict(item_id=item['item_id'],item_sha256=digest(item),original_query_split=item['split'],source_context_matches=matches,proposal=action,expert_review_status='none',formal_R4=False),ensure_ascii=False,sort_keys=True)+'\n')
    dump(dest/'reserved-r4-families.json',dict(source=binding(root,r4),families=sorted(r4families),original_non_test_families=conflicts,scope='Keep all prior R4 families reserved; do not relabel their original evidence or reuse held-out QA for training.'))
    report=dict(schema_version=VERSION,status='complete',active_snapshot=m['output_id'],counts=dict(counts),source_splits=dict(splits),test_source_families=test_families,source_scan_logical_sha256=h.hexdigest(),cross_split_families=0,cross_split_documents=0,r4_family_non_test_conflicts=len(conflicts),r4_split_proposals=dict(dispositions),formal_evaluation_index=False,formal_R2_eligible=False,hit_at_5=None,confidence_interval=None,limitation='Separate dev/test annotation candidates only; train and reserved non-test R4 families excluded. Source quality is unqualified, formal evaluation gate rejects every member. Existing R4 original split mismatches are recorded, not silently relabeled or passed.')
    dump(dest/'report.json',report);dump(dest/'manifest.json',dict(schema_version=VERSION,active_snapshot=m['output_id'],corpus_sha256=m['corpus_sha256'],selection_sha256=m['selection_sha256'],role_manifest=r['manifest'],topic_manifest=t['manifest'],integrity_manifest=i['manifest'],inputs=refs,outputs=[binding(root,x)for x in (dest/'members.sqlite',proposals,dest/'reserved-r4-families.json',dest/'report.json')]))
    return report


class AnnotationView(IntegrityView):
    def __init__(self,root,manifest,base,role_ref,topic_ref,integrity_ref,annotation_ref,source_split='test'):
        if source_split not in ('dev','test'):raise ValueError('annotation source split must be dev or test')
        self.annotation_split=source_split
        root=Path(root).resolve();am=json.loads(verify(root,annotation_ref).read_text())
        if am.get('schema_version')!=VERSION or am.get('active_snapshot')!=manifest['output_id']or am.get('corpus_sha256')!=manifest['corpus_sha256']or am.get('selection_sha256')!=manifest['selection_sha256']or am.get('role_manifest')!=role_ref or am.get('topic_manifest')!=topic_ref or am.get('integrity_manifest')!=integrity_ref:raise ValueError('annotation source scope does not bind current candidate snapshot')
        path=verify(root,next(r for r in am['outputs']if r['path'].endswith('/members.sqlite')))
        super().__init__(root,manifest,base,role_ref,topic_ref,integrity_ref)
        try:
            self.db.execute('ATTACH DATABASE ? AS annotationdb',(path.as_uri()+'?mode=ro',))
            bad=self.db.execute('''SELECT count(*) FROM annotationdb.members e WHERE e.split NOT IN ('dev','test') OR e.quality_evidence_ref IS NOT NULL OR NOT EXISTS(SELECT 1 FROM frozen.selected s JOIN rolesdb.roles r ON r.pkey=s.pkey JOIN topicdb.topics t ON t.pkey=s.pkey WHERE s.cid=e.cid AND s.pkey=e.pkey AND s.row_sha=e.row_sha AND r.r1_candidate=1 AND t.blocked=0 AND NOT EXISTS(SELECT 1 FROM integritydb.flags f WHERE f.cid=s.cid))''').fetchone()[0]
            if bad:raise ValueError('annotation source has invalid members, split or invented qualification')
            self.db.execute('PRAGMA query_only=OFF');self.db.execute('DROP VIEW selected')
            self.db.execute("CREATE TEMP VIEW selected AS SELECT s.* FROM title_selected s JOIN annotationdb.members e ON e.cid=s.cid AND e.pkey=s.pkey AND e.row_sha=s.row_sha WHERE e.split='"+source_split+"' AND NOT EXISTS(SELECT 1 FROM integritydb.flags f WHERE f.cid=s.cid)")
            self.db.execute('PRAGMA query_only=ON');self.allowed={}
            # Split is an original-row field, not a scalar in selection.sqlite.
            # Verify it against every original row before computing scoped DF.
            for cid, in self.db.execute('SELECT cid FROM selected'):self.get(cid)
            self.n,self.total_length=self.db.execute('SELECT count(*),coalesce(sum(length),0) FROM selected').fetchone()
        except BaseException:self.close();raise

    def get(self,cid):
        row=super().get(cid);found=self.db.execute('SELECT doc_id,family,split,doc_version,text_sha,index_rights_ref FROM annotationdb.members WHERE cid=?',(cid,)).fetchone()
        if found!=(row['doc_id'],row['source_family'],self.annotation_split,row['doc_version'],row['text_sha256'],row['rights_decision_ref'])or row['split']!=self.annotation_split:raise ValueError('annotation member changed source identity/split')
        return row


def open_annotation_view(root,annotation_ref,source_split='test'):
    root=Path(root).resolve();p=json.loads((root/'data/manifests/active-consolidated-index.json').read_text());r=json.loads((root/'data/manifests/active-evidence-roles.json').read_text());t=json.loads((root/'data/manifests/active-title-review.json').read_text());i=json.loads((root/'data/manifests/active-source-integrity.json').read_text());m=json.loads(verify(root,dict(path=p['consumption_path'],sha256=p['consumption_sha256'])).read_text())
    return AnnotationView(root,m,root/'data/processed/acquisition-release'/p['run_id'],r['manifest'],t['manifest'],i['manifest'],annotation_ref,source_split)
