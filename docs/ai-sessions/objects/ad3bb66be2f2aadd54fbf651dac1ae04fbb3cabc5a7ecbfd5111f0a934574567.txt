"""Literal source integrity findings and a reversible chunk-level review view."""
import json,re
from pathlib import Path
from .short_context import METADATA,CITATION
from .topic_view import TopicView
from .selection_view import verify

VERSION='selected-source-integrity-v1'
SCOPES={'agri_candidate','integrity_review'}


class IntegrityPolicy:
    def __init__(self,config):
        if config.get('schema_version')!='source-integrity-policy-v1' or config.get('numeric_scope')!='wiki_parsed_prose_only':raise ValueError('invalid integrity policy')
        self.patterns=[re.compile(p)for p in config['numeric_patterns']]

    def findings(self,text,is_wiki):
        result=[];folded=' '.join(text.split())
        for reason,rule in [('publication_declaration_only',METADATA),('citation_or_link_only',CITATION)]:
            if rule.fullmatch(folded):result.append(dict(reason=reason,chunk_span=[0,len(text)],surface=text,basis='entire_chunk_whitespace_folded_fullmatch'))
        if is_wiki:
            for i,rule in enumerate(self.patterns):
                for match in rule.finditer(text):result.append(dict(reason='suspect_source_numeric_transcription',chunk_span=list(match.span()),surface=match.group(),pattern_index=i,basis='literal_original_parsed_text_no_number_repair'))
        return result


class IntegrityView(TopicView):
    def __init__(self,root,manifest,base,role_ref,topic_ref,integrity_ref,scope='agri_candidate'):
        if scope not in SCOPES:raise ValueError('unknown source integrity scope')
        root=Path(root).resolve();im=json.loads(verify(root,integrity_ref).read_text())
        if (im.get('schema_version')!=VERSION or im.get('active_snapshot')!=manifest['output_id'] or im.get('corpus_sha256')!=manifest['corpus_sha256'] or im.get('selection_sha256')!=manifest['selection_sha256']
                or im.get('role_manifest')!=role_ref or im.get('topic_manifest')!=topic_ref):raise ValueError('integrity review does not bind this role/title/selection snapshot')
        path=verify(root,next(r for r in im['outputs']if r['path'].endswith('/flags.sqlite')))
        super().__init__(root,manifest,base,role_ref,topic_ref)
        self.title_scope_n=self.n
        try:
            self.db.execute('ATTACH DATABASE ? AS integritydb',(path.as_uri()+'?mode=ro',))
            invalid=self.db.execute('''SELECT count(*) FROM integritydb.flags f WHERE NOT EXISTS(SELECT 1 FROM frozen.selected s JOIN rolesdb.roles r ON r.pkey=s.pkey WHERE s.cid=f.cid AND r.r1_candidate=1 AND s.pkey=f.pkey AND s.row_sha=f.row_sha)''').fetchone()[0]
            if invalid:raise ValueError('integrity flags contain foreign or changed selected rows')
            self.db.execute('PRAGMA query_only=OFF');self.db.execute('CREATE TEMP VIEW title_selected AS SELECT s.* FROM original_selected s JOIN topicdb.topics t ON t.pkey=s.pkey WHERE t.blocked=0');self.db.execute('DROP VIEW selected')
            sql='SELECT s.* FROM title_selected s WHERE NOT EXISTS(SELECT 1 FROM integritydb.flags f WHERE f.cid=s.cid)'if scope=='agri_candidate'else'SELECT s.* FROM original_selected s JOIN integritydb.flags f ON f.cid=s.cid'
            self.db.execute('CREATE TEMP VIEW selected AS '+sql);self.db.execute('PRAGMA query_only=ON');self.allowed={}
            self.n,self.total_length=self.db.execute('SELECT count(*),coalesce(sum(length),0) FROM selected').fetchone();self.integrity_scope=scope
        except BaseException:self.close();raise


def active_integrity_view(root,scope='agri_candidate'):
    root=Path(root).resolve();ptr=json.loads((root/'data/manifests/active-consolidated-index.json').read_text());roles=json.loads((root/'data/manifests/active-evidence-roles.json').read_text());titles=json.loads((root/'data/manifests/active-title-review.json').read_text());integrity=json.loads((root/'data/manifests/active-source-integrity.json').read_text())
    m=json.loads(verify(root,dict(path=ptr['consumption_path'],sha256=ptr['consumption_sha256'])).read_text())
    return IntegrityView(root,m,root/'data/processed/acquisition-release'/ptr['run_id'],roles['manifest'],titles['manifest'],integrity['manifest'],scope)
