"""A reversible title-review layer over frozen original-source candidates."""
import json
from pathlib import Path
from .evidence_roles import RoleView
from .selection_view import verify
from .title_scope import VERSION

SCOPES={'agri_candidate','topic_review'}


class TopicView(RoleView):
    def __init__(self,root,manifest,base,role_ref,topic_ref,scope='agri_candidate'):
        if scope not in SCOPES:raise ValueError('unknown title-review scope')
        root=Path(root).resolve();tm=json.loads(verify(root,topic_ref).read_text())
        if (tm.get('schema_version')!=VERSION or tm.get('active_snapshot')!=manifest['output_id'] or tm.get('corpus_sha256')!=manifest['corpus_sha256']
                or tm.get('selection_sha256')!=manifest['selection_sha256'] or tm.get('role_manifest')!=role_ref):raise ValueError('title review does not bind this role/selection snapshot')
        dbref=next(r for r in tm['outputs'] if r['path'].endswith('/topics.sqlite'));topic_path=verify(root,dbref)
        super().__init__(root,manifest,base,role_ref,'original_evidence')
        self.source_role_n=self.n
        try:
            self.db.execute('ATTACH DATABASE ? AS topicdb',(topic_path.as_uri()+'?mode=ro',))
            if self.db.execute('SELECT count(*) FROM selected s LEFT JOIN topicdb.topics t ON t.pkey=s.pkey WHERE t.pkey IS NULL').fetchone()[0]:raise ValueError('title review coverage incomplete')
            self.db.execute('PRAGMA query_only=OFF')
            self.db.execute('CREATE TEMP VIEW original_selected AS SELECT s.* FROM frozen.selected s JOIN rolesdb.roles r ON r.pkey=s.pkey WHERE r.r1_candidate=1')
            self.db.execute('DROP VIEW selected')
            condition='t.blocked=0' if scope=='agri_candidate' else 't.blocked=1'
            self.db.execute('CREATE TEMP VIEW selected AS SELECT s.* FROM original_selected s JOIN topicdb.topics t ON t.pkey=s.pkey WHERE '+condition)
            self.db.execute('PRAGMA query_only=ON');self.allowed={}
            self.n,self.total_length=self.db.execute('SELECT count(*),coalesce(sum(length),0) FROM selected').fetchone();self.topic_scope=scope
        except BaseException:self.close();raise


def active_topic_view(root,scope='agri_candidate'):
    root=Path(root).resolve();ptr=json.loads((root/'data/manifests/active-consolidated-index.json').read_text());rptr=json.loads((root/'data/manifests/active-evidence-roles.json').read_text());tptr=json.loads((root/'data/manifests/active-title-review.json').read_text())
    m=json.loads(verify(root,dict(path=ptr['consumption_path'],sha256=ptr['consumption_sha256'])).read_text())
    return TopicView(root,m,root/'data/processed/acquisition-release'/ptr['run_id'],rptr['manifest'],tptr['manifest'],scope)
