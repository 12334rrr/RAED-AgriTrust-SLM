"""Actual source-bound training consumer, independent of expert/teacher branches."""
import json
from pathlib import Path
from .data_pipeline.contract import row_hash
from .selection_view import verify
from .auto_release.index_v2 import ShardedBM25Index

ROLES={'knowledge':'knowledge.jsonl','evidence_qa':'evidence-qa-train.jsonl','messages_train':'messages-train.jsonl'}


class TrainingData:
    def __init__(self,root,manifest_ref=None):
        self.root=Path(root).resolve()
        if manifest_ref is None:
            p=json.loads((self.root/'data/manifests/active-source-bound-training.json').read_text())
            if p.get('schema_version')!='active-source-bound-training-v1':raise ValueError('unknown active training release')
            manifest_ref=p['manifest']
        self.ref=manifest_ref;self.m=json.loads(self.frozen(manifest_ref).read_text());self.base=(self.root/manifest_ref['path']).parent
        if self.m.get('schema_version')not in ('source-bound-training-v1','typed-definition-training-v1'):raise ValueError('unknown local training contract')
        extension=self.m.get('extension')
        if extension is not None and (not isinstance(extension,dict)or extension.get('schema_version')!='paragraph-definition-scope-v1'):raise ValueError('unreleased or unknown training extension; definition candidates require scope refinement')
        self.outputs={r['path']:r for r in self.m['outputs']}
        for ref in self.outputs.values():self.frozen(ref)
        for path in [self.base/n for n in ROLES.values()]+[self.base/'report.json']+list((self.base/'index').glob('*')):
            if path.is_file()and str(path.relative_to(self.root))not in self.outputs:raise ValueError('unbound training artifact')
        self.report=json.loads((self.base/'report.json').read_text());self.view=manifest_ref['sha256']
        self.knowledge={r['chunk_id']:r for r in self.rows('knowledge')}
        self.qas=self.rows('evidence_qa');self.messages=self.rows('messages_train')
        ids=[r['sample_id']for r in self.qas]
        if not self.knowledge or not ids or len(ids)!=len(set(ids))or len(ids)!=len(self.messages):raise ValueError('empty or duplicate training role')
        if set(ids)!={r['sample_id']for r in self.messages}:raise ValueError('training samples do not match evidence')
        for role,rows in [('evidence_qa',self.qas),('messages_train',self.messages)]:
            for row in rows:
                if row.get('row_sha256')!=row_hash(row)or row.get('split')!='train':raise ValueError('training row hash/split mismatch')
                if role=='messages_train':
                    if [m.get('role')for m in row.get('messages',[])]!=['system','user','assistant']or not all(m.get('content','').strip()for m in row['messages']):raise ValueError('invalid actual training messages')
        if (self.report['accepted_knowledge'],self.report['evidence_qa_train'],self.report['messages_train'])!=(len(self.knowledge),len(self.qas),len(self.messages)):raise ValueError('training report count differs from actual rows')
        self.index=ShardedBM25Index(self.base/'index')
        # This bounded release viewer paginates every match, rather than the
        # production retriever's top-64-per-shard candidate pool.
        self.index.candidate_cap=max(self.index.candidate_cap,len(self.knowledge))

    def frozen(self,ref):
        path=verify(self.root,ref);st=path.stat()
        if (st.st_size,st.st_mtime_ns)!=(ref['bytes'],ref['mtime_ns']):raise ValueError('training frozen metadata differs')
        return path

    def close(self):self.index.close()

    def rows(self,role):
        path=self.base/ROLES[role]
        rel=str(path.relative_to(self.root))
        if rel not in self.outputs:raise ValueError('unbound training role')
        self.frozen(self.outputs[rel])
        with path.open()as f:return [json.loads(line)for line in f]

    def require_view(self,expected):
        if expected!=self.view:raise ValueError('training data version changed; refresh')

    def summary(self):return dict(self.report,view=self.view)

    def page(self,expected,q='',after=0,limit=10):
        self.require_view(expected)
        if not isinstance(q,str)or len(q)>120 or type(after)is not int or after<0 or type(limit)is not int or not 1<=limit<=20:raise ValueError('invalid training page')
        items=self.qas
        if q:
            ranked=self.index.search(q,top_k=len(self.knowledge));order={h.chunk_id:i for i,h in enumerate(ranked)}
            items=sorted((r for r in items if r['citation']['chunk_id']in order),key=lambda r:order[r['citation']['chunk_id']])
        return dict(view=self.view,items=items[after:after+limit],total=len(items),next_cursor=after+limit if len(items)>after+limit else None)

    def detail(self,sample_id,expected):
        self.require_view(expected)
        item=next((r for r in self.qas if r['sample_id']==sample_id),None)
        if item is None:raise ValueError('sample outside current training release')
        return dict(view=self.view,evidence_qa=item,knowledge=self.knowledge[item['citation']['chunk_id']],messages=next(r for r in self.messages if r['sample_id']==sample_id))

    def export(self,role,expected):
        self.require_view(expected)
        if role not in ROLES:raise ValueError('unknown training export role')
        path=self.base/ROLES[role];self.frozen(self.outputs[str(path.relative_to(self.root))]);return path

    def batches(self,batch_size=8):
        if type(batch_size)is not int or not 1<=batch_size<=64:raise ValueError('invalid training batch size')
        for i in range(0,len(self.messages),batch_size):yield self.messages[i:i+batch_size]
