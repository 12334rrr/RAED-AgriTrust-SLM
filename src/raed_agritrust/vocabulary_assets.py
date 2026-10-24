"""AGROVOC CORE N-Triples as a typed local graph, never knowledge chunks.

Lexical rules follow https://www.w3.org/TR/n-triples/. No RDF directives,
remote imports, network resolution, inference or source instructions execute.
Unsupported/malformed syntax fails the complete wave rather than dropping rows.
"""
from io import TextIOWrapper
import json
from pathlib import Path
import re
import shutil
import sqlite3
import zipfile

from .archives import zip_members
from .data_pipeline.contract import file_hash
from .data_pipeline.inventory import now

UCHAR=r'\\(?:u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8})'
IRI=r'<(?:[^\x00-\x20<>"{}|^`\\]|'+UCHAR+r')*>'
BASE=r'A-Za-z\u00C0-\u00D6\u00D8-\u00F6\u00F8-\u02FF\u0370-\u037D\u037F-\u1FFF\u200C-\u200D\u2070-\u218F\u2C00-\u2FEF\u3001-\uD7FF\uF900-\uFDCF\uFDF0-\uFFFD\U00010000-\U000EFFFF'
PN=BASE+r'_0-9\-\u00B7\u0300-\u036F\u203F-\u2040'
BLANK=r'_:['+BASE+r'_0-9](?:['+PN+r'.]*['+PN+r'])?'
STRING=r'"(?:[^"\\\r\n]|\\[tbnrf"\x27\\]|'+UCHAR+r')*"'
LITERAL=STRING+r'(?:@[a-zA-Z]+(?:-[a-zA-Z0-9]+)*|\^\^'+IRI+r')?'
TRIPLE=re.compile(r'^[ \t]*(?P<s>'+IRI+'|'+BLANK+r')[ \t]+(?P<p>'+IRI+r')[ \t]+(?P<o>'+IRI+'|'+BLANK+'|'+LITERAL+r')[ \t]*\.[ \t]*(?:#.*)?$')
LIT=re.compile(r'^(?P<value>'+STRING+r')(?:(?:@(?P<lang>[a-zA-Z]+(?:-[a-zA-Z0-9]+)*))|(?:\^\^(?P<type>'+IRI+r')))?$')
ESCAPE=re.compile(r'\\(?:u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8}|[tbnrf"\x27\\])')
SKOS='http://www.w3.org/2004/02/skos/core#'
XL='http://www.w3.org/2008/05/skos-xl#'
FAO_LANGUAGES=('en','fr','es','ar','ru','zh')


def unescape(value):
    def replace(match):
        code=match[0][1:]
        if code[0] in ('u','U'):
            n=int(code[1:],16)
            if n>0x10ffff or 0xd800<=n<=0xdfff:raise ValueError('invalid Unicode scalar')
            return chr(n)
        return {'t':'\t','b':'\b','n':'\n','r':'\r','f':'\f','"':'"',"'":"'",'\\':'\\'}[code]
    return ESCAPE.sub(replace,value)


def iri(token):
    value=unescape(token[1:-1])
    if not re.match(r'[a-zA-Z][a-zA-Z0-9+.-]*:',value):raise ValueError('relative RDF IRI')
    return value


def parse_line(line):
    line=line.rstrip('\r\n')
    if not line.strip() or line.lstrip().startswith('#'):return None
    match=TRIPLE.fullmatch(line)
    if not match:raise ValueError('unsupported or malformed N-Triples line')
    s,p,o=(match[k] for k in ('s','p','o'))
    subject=iri(s) if s.startswith('<') else s
    predicate=iri(p)
    if o.startswith('<'):return subject,predicate,iri(o),'iri','',''
    if o.startswith('_:'):return subject,predicate,o,'blank','',''
    literal=LIT.fullmatch(o)
    return (subject,predicate,unescape(literal['value'][1:-1]),'literal',literal['lang'] or '',
            iri(literal['type']) if literal['type'] else ('http://www.w3.org/1999/02/22-rdf-syntax-ns#langString' if literal['lang'] else 'http://www.w3.org/2001/XMLSchema#string'))


def build_graph(path, destination, *, expanded_max, reserve_bytes=0, progress=None):
    path,destination=Path(path),Path(destination)
    if destination.exists():raise FileExistsError(destination)
    destination.parent.mkdir(parents=True,exist_ok=True)
    partial=destination.with_suffix('.sqlite.part')
    if partial.exists():partial.unlink()
    db=sqlite3.connect(partial)
    db.execute('PRAGMA journal_mode=OFF');db.execute('PRAGMA synchronous=OFF')
    db.execute('CREATE TABLE triples(line_number INTEGER PRIMARY KEY, subject TEXT,predicate TEXT,object TEXT,kind TEXT,language TEXT,datatype TEXT)')
    count=0
    try:
        with zipfile.ZipFile(path) as archive:
            members=zip_members(archive,expanded_max)
            nts=[i for i in members if i.filename.endswith('.nt') and not i.is_dir()]
            if len(nts)!=1:raise ValueError('expected exactly one N-Triples document')
            batch=[]
            with archive.open(nts[0]) as binary, TextIOWrapper(binary,encoding='utf-8-sig',newline='') as stream:
                for line_number,line in enumerate(stream,1):
                    if len(line)>2**20:raise ValueError('N-Triples line budget exceeded')
                    row=parse_line(line)
                    if row is None:continue
                    count+=1;batch.append((line_number,*row))
                    if len(batch)>=10000:
                        if shutil.disk_usage(destination.parent).free<reserve_bytes+128*2**20:
                            raise OSError('vocabulary disk reserve boundary')
                        db.executemany('INSERT INTO triples VALUES (?,?,?,?,?,?,?)',batch);db.commit();batch=[]
                        if progress:progress({'triples':count,'line':line_number,'phase':'normalizing'})
            if batch:db.executemany('INSERT INTO triples VALUES (?,?,?,?,?,?,?)',batch)
        db.execute('CREATE INDEX subject_predicate ON triples(subject,predicate)')
        db.execute('CREATE INDEX predicate_object ON triples(predicate,object)')
        # SKOS-XL reified labels and direct SKOS literals stay linked to source lines.
        db.execute('CREATE TABLE labels AS SELECT subject AS concept,predicate AS role,object AS label,language,line_number AS link_line,line_number AS literal_line FROM triples WHERE kind=\'literal\' AND predicate IN (?,?,?)',
                   tuple(SKOS+p for p in ('prefLabel','altLabel','hiddenLabel')))
        db.execute('INSERT INTO labels SELECT a.subject,a.predicate,b.object,b.language,a.line_number,b.line_number FROM triples a JOIN triples b ON a.object=b.subject WHERE a.predicate IN (?,?,?) AND b.predicate=? AND b.kind=\'literal\'',
                   (*tuple(XL+p for p in ('prefLabel','altLabel','hiddenLabel')),XL+'literalForm'))
        db.execute('CREATE INDEX label_lookup ON labels(language,label)')
        db.execute('CREATE INDEX concept_lookup ON labels(concept)')
        languages=dict(db.execute('SELECT language,COUNT(*) FROM labels GROUP BY language'))
        summary=dict(schema_version='agrovoc-graph-v1',status='normalized_typed_graph',at=now(),
                     source_path=str(path),source_sha256=file_hash(path),member=nts[0].filename,
                     triples=count,label_rows=sum(languages.values()),label_rows_by_language=languages,
                     distinct_concepts_with_labels=db.execute('SELECT COUNT(DISTINCT concept) FROM labels').fetchone()[0],
                     formal_R1=0,formal_R3=0,formal_R4=0,scope='Local typed vocabulary; no document chunk/training/teacher use',
                     license_evidence='https://aims.fao.org/standards/agrovoc/access-agrovoc',
                     language_rights={lang:('FAO CC BY IGO 3.0; local glossary lookup only, downstream review pending' if lang.lower() in FAO_LANGUAGES else 'quarantine_other_institution_rights_unresolved') for lang in languages})
        db.execute('CREATE TABLE provenance(payload TEXT)');db.execute('INSERT INTO provenance VALUES (?)',(json.dumps(summary,ensure_ascii=False),))
        db.commit()
        if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('graph integrity check failed')
        db.close();partial.replace(destination)
        summary.update(database=str(destination),database_bytes=destination.stat().st_size,database_sha256=file_hash(destination))
        return summary
    except BaseException:
        db.close();raise


def query_labels(database,label,language='en',limit=10,*,review=None):
    if (language not in FAO_LANGUAGES or not review
            or review.get('rights_by_language',{}).get(language,{}).get('index')!='yes'):
        raise ValueError('language rights unresolved; explicit scoped review required')
    if review.get('database_sha256')!=file_hash(Path(database)):
        raise ValueError('glossary review database hash mismatch')
    if not 1<=limit<=100:raise ValueError('limit outside 1..100')
    with sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro',uri=True) as db:
        provenance=json.loads(db.execute('SELECT payload FROM provenance').fetchone()[0])
        if provenance['source_sha256']!=review.get('source_sha256'):
            raise ValueError('glossary review source hash mismatch')
        rows=db.execute('SELECT concept,role,label,language,link_line,literal_line FROM labels WHERE language=? AND label=? LIMIT ?',
                        (language,label,limit)).fetchall()
        records=[]
        for concept,role,text,lang,link_line,literal_line in rows:
            relations=db.execute('SELECT predicate,object,line_number FROM triples WHERE subject=? AND predicate IN (?,?,?)',
                                 (concept,SKOS+'broader',SKOS+'narrower',SKOS+'related')).fetchall()
            records.append(dict(concept=concept,role=role,label=text,language=lang,link_line=link_line,literal_line=literal_line,relations=relations))
    return dict(records=records,formal_R1=0,attribution='FAO AGROVOC; CC BY IGO 3.0 for the six FAO languages',
                notice='Terminology lookup only; not an agronomic prescription or qualified knowledge chunk.')
