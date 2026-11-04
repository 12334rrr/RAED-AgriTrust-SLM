"""Bounded-memory consumer and read-only viewer for real paragraph training."""
from collections import OrderedDict
import json
from pathlib import Path
import sqlite3

from .auto_release.corpus_context import merge
from .auto_release.index_v2 import ShardedBM25Index
from .data_pipeline.contract import row_hash,text_hash
from .reference_library import serving_binding
from .selection_view import unpack,json_rows
from .paragraph_cpt import VERSION

ROLES={'knowledge':'records.jsonl','cpt_train':'cpt-train.jsonl'}


class ParagraphData:
    def __init__(self,root,manifest_ref=None):
        self.root=Path(root).resolve()
        if manifest_ref is None:
            p=json.loads((self.root/'data/manifests/active-paragraph-cpt.json').read_text())
            if p.get('schema_version')!='active-paragraph-cpt-v1':raise ValueError('unknown active paragraph release')
            manifest_ref=p['manifest']
        serving_binding(self.root,manifest_ref);self.m=json.loads((self.root/manifest_ref['path']).read_text());self.view=manifest_ref['sha256'];self.base=(self.root/manifest_ref['path']).parent
        if self.m.get('schema_version')!=VERSION or self.m.get('formal_R1_granted')is not False:raise ValueError('unknown paragraph data scope')
        self.outputs={r['path']:r for r in self.m['outputs']}
        for ref in self.outputs.values():serving_binding(self.root,ref)
        for p in self.base.rglob('*'):
            if p.is_file()and p.name!='manifest.json'and str(p.relative_to(self.root))not in self.outputs:raise ValueError('unbound paragraph artifact')
        for name in (*ROLES.values(),'corpus.sqlite','report.json'):
            if str((self.base/name).relative_to(self.root))not in self.outputs:raise ValueError('unbound paragraph role')
        self.db=sqlite3.connect((self.base/'corpus.sqlite').as_uri()+'?mode=ro',uri=True)
        self.report=json.loads((self.base/'report.json').read_text());self.n=self.db.execute('SELECT count(*) FROM rows').fetchone()[0]
        if self.n==0 or any(self.report[k]!=self.n for k in ('knowledge','cpt_train'))or self.report.get('human_review_performed')is not False or self.report.get('formal_R1_R4_completion')is not False or self.report.get('expert_verified')!=0 or self.report.get('teacher_distillation')!=0: self.db.close();raise ValueError('actual paragraph count or review claim differs')
        self.index=ShardedBM25Index(self.base/'index');self.index.candidate_cap=max(self.n,self.index.candidate_cap);self.rights=OrderedDict()

    def close(self):self.index.close();self.db.close()

    def require_view(self,expected):
        if expected!=self.view:raise ValueError('paragraph version changed; refresh')

    def summary(self):return dict(self.report,view=self.view)

    def row(self,cid):
        found=self.db.execute('SELECT pkey,payload FROM rows WHERE cid=?',(cid,)).fetchone()
        if found is None:raise ValueError('paragraph outside released training data')
        r=unpack(found[1]);q=r['quality'];key=r['source_key']
        if r['text_sha256']!=text_hash(r['text'])or r['split']!='train'or q['status']!='accepted_auto'or q['human_review_performed']is not False or q['expert_verified']is not False or q['teacher_distillation']is not False or q['formal_R1_qualified']is not False:raise ValueError('invalid paragraph text, split or review')
        if key not in self.rights:
            proof=self.db.execute('SELECT payload FROM rights WHERE source_key=?',(key,)).fetchone()
            if proof is None:raise ValueError('missing actual source permission')
            self.rights[key]=unpack(proof[0])
            if len(self.rights)>256:self.rights.popitem(last=False)
        proof=self.rights[key]
        if proof['decision_id']!=r['rights_decision_id']or any(proof['purposes'].get(p)!='yes'for p in ('index','train'))or proof['basis']['article_sha256']!=r['source_hash']:raise ValueError('paragraph source purpose differs')
        return found[0],r,proof

    def page(self,expected,q='',after=0,limit=10):
        self.require_view(expected)
        if not isinstance(q,str)or len(q)>120 or type(after)is not int or after<0 or type(limit)is not int or not 1<=limit<=20:raise ValueError('invalid paragraph page')
        if q:
            matches=self.index.search(q,top_k=self.n);total=len(matches);ids=[h.chunk_id for h in matches[after:after+limit]]
        else:
            total=self.n;ids=[cid for cid, in self.db.execute('SELECT cid FROM rows ORDER BY ordinal LIMIT ? OFFSET ?',(limit,after))]
        return dict(view=self.view,total=total,items=[self.row(cid)[1]for cid in ids],next_cursor=after+limit if total>after+limit else None)

    def detail(self,cid,expected):
        self.require_view(expected);pkey,r,proof=self.row(cid);rows=[unpack(p)for p, in self.db.execute('SELECT payload FROM rows WHERE pkey=? ORDER BY ordinal',(pkey,))]
        segments,ids=merge(rows)
        return dict(view=self.view,record=r,rights=proof,context=dict(segments=segments,chunk_ids=ids,scope='Released complete paragraphs only; gaps are not filled from unqualified source intervals.'))

    def export(self,role,expected):
        self.require_view(expected)
        if role not in ROLES:raise ValueError('unknown paragraph export role')
        path=self.base/ROLES[role];serving_binding(self.root,self.outputs[str(path.relative_to(self.root))]);return path

    def batches(self,batch_size=32):
        if type(batch_size)is not int or not 1<=batch_size<=256:raise ValueError('invalid paragraph batch size')
        path=self.export('cpt_train',self.view);batch=[];count=0
        for sample in json_rows(path):
            _,r,proof=self.row(sample['sample_id'])
            if sample.get('row_sha256')!=row_hash(sample)or sample.get('text')!=r['text']or sample.get('split')!='train'or sample.get('source_attribution')!=r['source_attribution']or sample.get('rights_decision_id')!=r['rights_decision_id']or sample.get('source_family')!=r['source_family']or sample.get('teacher_distillation')is not False or sample.get('human_review_performed')is not False:raise ValueError('actual training sample differs from released source')
            batch.append(sample);count+=1
            if len(batch)==batch_size:yield batch;batch=[]
        if batch:yield batch
        if count!=self.n:raise ValueError('complete training export count differs')
