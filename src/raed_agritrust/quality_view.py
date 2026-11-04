"""Browse a frozen R1 qualification ledger without treating pending rows as gold."""
import json
from pathlib import Path

from .data_pipeline.contract import digest
from .selection_view import verify
from .source_integrity import active_integrity_view

NOTICE = ('机器筛查候选：可用于受控质量审查与检索诊断；语义质量未验收，'
          '不能据此用于正式训练、蒸馏或R1–R4验收。用途筛选仅表示来源权限。')
PURPOSES = ('index', 'train', 'distill', 'external_teacher', 'redistribute')


def frozen(root, ref):
    path = verify(root, ref)
    st = path.stat()
    if (st.st_size, st.st_mtime_ns) != (ref['bytes'], ref['mtime_ns']):
        raise ValueError('quality evidence metadata changed')
    return path


class QualityView:
    def __init__(self, root, purpose='index', scope='machine_screened'):
        self.root = Path(root).resolve()
        if purpose not in PURPOSES or scope not in ('machine_screened', 'qualified'):
            raise ValueError('unknown quality purpose or scope')
        pointer = json.loads((self.root/'data/manifests/active-knowledge-quality.json').read_text())
        self.ref = pointer['manifest']
        self.manifest = json.loads(frozen(self.root, self.ref).read_text())
        if self.manifest.get('schema_version') != 'r1-quality-evidence-v1':
            raise ValueError('unknown qualification evidence')
        for ref in self.manifest['inputs'] + self.manifest['outputs']:
            frozen(self.root, ref)
        self.view_id = digest([self.ref, purpose, scope])
        self.purpose, self.scope = purpose, scope
        self.view = active_integrity_view(self.root)
        try:
            if self.view.m['output_id'] != self.manifest['source_snapshot']:
                raise ValueError('quality evidence snapshot differs')
            dbref = next(r for r in self.manifest['outputs'] if r['path'].endswith('/qualification.sqlite'))
            db = self.view.db
            db.execute('ATTACH DATABASE ? AS qualitydb', (frozen(self.root, dbref).as_uri()+'?mode=ro',))
            # Preserve the exact existing filtered source expression. Membership
            # is changed before scoring, so N/DF/length and contexts use this set.
            sql = db.execute("SELECT sql FROM sqlite_temp_master WHERE name='selected'").fetchone()[0]
            db.execute('PRAGMA query_only=OFF')
            # Decode each source proof once, rather than its complete JSON for
            # every one of hundreds of thousands of child rows.
            db.execute('CREATE TEMP TABLE quality_purpose_sources(cohort TEXT,sid TEXT,PRIMARY KEY(cohort,sid)) WITHOUT ROWID')
            db.execute('INSERT INTO quality_purpose_sources SELECT cohort,sid FROM qualitydb.sources '
                       "WHERE json_extract(proof,?)=1", ('$.permission.purposes.'+purpose+'.eligible',))
            db.execute('CREATE TEMP VIEW pre_quality_selected AS '+sql.split(' AS ', 1)[1])
            db.execute('DROP VIEW selected')
            states = "('qualified')" if scope == 'qualified' else "('qualified','pending_semantic_validation')"
            db.execute("CREATE TEMP VIEW selected AS SELECT s.* FROM pre_quality_selected s "
                       "JOIN qualitydb.chunks q ON q.cid=s.cid AND q.pkey=s.pkey AND q.cohort=s.cohort "
                       "JOIN quality_purpose_sources p ON p.cohort=q.cohort AND p.sid=q.source_id "
                       "WHERE q.status IN "+states)
            db.execute('PRAGMA query_only=ON')
            self.view.n, self.view.total_length = db.execute('SELECT count(*),coalesce(sum(length),0) FROM selected').fetchone()
            self.view.allowed = {}
        except BaseException:
            self.view.close()
            raise

    def close(self):
        self.view.close()

    def summary(self):
        report = json.loads(frozen(self.root, self.manifest['report']).read_text())
        return dict(view=self.view_id, source_snapshot=self.manifest['source_snapshot'],
                    scope=self.scope, source_permission_purpose=self.purpose,
                    available=self.view.n, qualification=report, notice=NOTICE)

    def require_view(self, expected):
        if expected != self.view_id:
            raise ValueError('quality view changed; refresh before reading')

    def admission(self, cid):
        result = self.view.db.execute('SELECT status,reasons,row_sha,cohort,source_id FROM qualitydb.chunks WHERE cid=?', (cid,)).fetchone()
        if result is None:
            raise ValueError('record outside qualification scope')
        status, reasons, sha, cohort, sid = result
        proof = json.loads(self.view.db.execute('SELECT proof FROM qualitydb.sources WHERE cohort=? AND sid=?', (cohort, sid)).fetchone()[0])
        return dict(status=status, reasons=json.loads(reasons), source_row_sha256=sha,
                    source_permissions=proof['permission'], formal_R1_qualified=status == 'qualified')

    def detail(self, cid, expected):
        self.require_view(expected)
        row = self.view.get(cid)  # selected membership, not mere presence in qualitydb
        proof = self.admission(cid)
        if digest(row) != proof['source_row_sha256']:
            raise ValueError('qualification text/version differs')
        return dict(view=self.view_id, record=row, admission=proof,
                    context=self.view.context(cid), notice=NOTICE)

    def page(self, expected, query='', after=0, limit=10):
        self.require_view(expected)
        if not isinstance(query, str) or len(query) > 120:
            raise ValueError('invalid quality query')
        if query.strip():
            results = self.view.search(query, top_k=10)
            return dict(view=self.view_id, items=[dict(r, admission=self.admission(r['chunk_id'])) for r in results],
                        next_cursor=None, search_scope='top10_actual_membership_gated_BM25', notice=NOTICE)
        rows, cursor = self.view.page(after, limit)
        return dict(view=self.view_id, items=[dict(r, admission=self.admission(r['chunk_id'])) for r in rows],
                    next_cursor=cursor, notice=NOTICE)
