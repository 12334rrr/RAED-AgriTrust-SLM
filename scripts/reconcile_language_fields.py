"""Reconcile every archived language conflict against exact frozen fields/XML."""
import argparse,json,sqlite3,zlib
from pathlib import Path
from collections import Counter,defaultdict
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.selection_view import View,verify
from raed_agritrust.data_completion import binding,dump,verify_binding
from raed_agritrust.data_pipeline.contract import digest,text_hash
from raed_agritrust.data_pipeline.adapters import iter_agris
from raed_agritrust.language_reconciliation import reconcile,VERSION
import raed_agritrust.language_reconciliation as language_module
from raed_agritrust.jats_language import reconcile_jats
from raed_agritrust.data_pipeline import jats
import raed_agritrust.jats_language as jats_language_module


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--run-id',required=True)
    p.add_argument('--issues',default='data/processed/data-completion/data-completion-20261103-02/language-review.jsonl')
    a=p.parse_args();root=Path(a.root).resolve()
    import re
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',a.run_id):p.error('invalid run id')
    dest=root/'data/processed/language-review'/a.run_id;dest.mkdir(parents=True,exist_ok=False)
    issues_path=root/a.issues;refs=[binding(root,issues_path),binding(root,Path(__file__)),binding(root,Path(language_module.__file__)),binding(root,Path(jats_language_module.__file__)),binding(root,Path(jats.__file__))];issues=[json.loads(s) for s in issues_path.read_text().splitlines()]
    if len({r['chunk_id'] for r in issues})!=len(issues):raise ValueError('duplicate issue id')
    pp=root/'data/manifests/active-consolidated-index.json';pointer=json.loads(pp.read_text());mp=verify(root,dict(path=pointer['consumption_path'],sha256=pointer['consumption_sha256']))
    refs.extend([binding(root,pp),binding(root,mp)]);m=json.loads(mp.read_text());v=View(root,m,root/'data/processed/acquisition-release'/pointer['run_id'])
    parents={};handles={};wanted=defaultdict(dict);jats_records={};rows=[];counts=Counter();reasons=Counter();readable_old_unsupported=0
    try:
        for issue in issues:
            row=v.get(issue['chunk_id']);md=row['context_metadata_provenance'];ref=md['parent_reference'];key=(ref['path'],md['parent_record_id'])
            if key not in parents:
                if ref['path'] not in handles:
                    path=verify(root,ref);refs.append(binding(root,path));handles[ref['path']]=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
                par=json.loads(zlib.decompress(handles[ref['path']].execute('SELECT payload FROM records WHERE rid=?',(key[1],)).fetchone()[0]));parents[key]=par
                if digest(par)!=md['parent_payload_sha256']:raise ValueError('archived parent changed')
                loc=par['upstream_locator']
                if loc['type']=='agris':
                    wanted[loc['path']].setdefault((loc['upstream_id'],loc['position']),[]).append(par)
            par=parents[key]
            if text_hash(row['text'])!=issue['text_sha256']:raise ValueError('issue/text binding differs')
            if par['upstream_locator']['type']=='jats_xml':
                loc=par['upstream_locator'];key_xml=(loc['path'],par['source_hash'])
                if key_xml not in jats_records:
                    raw=verify(root,dict(path=loc['path'],sha256=par['source_hash']));refs.append(binding(root,raw));jats_records[key_xml]=jats.read(raw)
                result=reconcile_jats(par,row,jats_records[key_xml])
            else:
                result=reconcile(par,row)
            result.update(original_declared_language=issue['declared'],original_coarse_script=issue['script'],
                                                   old_vocabulary_supported=issue['supported'],parent_reference=ref,parent_record_id=key[1],
                                                   source_hash=par['source_hash'],source_locator=par['upstream_locator'],text_sha256=issue['text_sha256'])
            rows.append(result);counts[result['status']]+=1;counts['mixed_field_scripts']+=int(result.get('mixed_field_scripts',False))
            counts['has_readable_tagged_segment']+=int(result.get('readable_tagged_chars',0)>0)
            if not issue['supported'] and result.get('readable_tagged_chars',0)>0:readable_old_unsupported+=1
            for s in result['segments']:reasons.update(s['review_reasons'])
        print('parents and field spans checked',len(rows),flush=True)
        verified=0
        for rel,targets in sorted(wanted.items()):
            expected={par['source_hash'] for ps in targets.values() for par in ps}
            if len(expected)!=1:raise ValueError('one raw path bound to differing versions')
            raw=verify(root,dict(path=rel,sha256=next(iter(expected))));refs.append(binding(root,raw));found=set()
            for rec in iter_agris(raw,{key[0] for key in targets}):
                key=(rec['record_id'],rec['_source_ordinal'])
                if key not in targets:continue
                for par in targets[key]:
                    if rec['titles']!=par['metadata']['titles'] or rec['descriptions']!=par['metadata']['abstracts']:raise ValueError('XML field text/language differs from archived parent')
                    verified+=1
                found.add(key)
            if found!=set(targets):raise ValueError('raw resource id/ordinal missing')
            print('XML verified',rel,len(found),flush=True)
    finally:
        v.close()
        for h in handles.values():h.close()
    for r in rows:r['xml_fields_verified']=r['source_locator']['type']=='agris' or r.get('raw_reparse_verified',False)
    for ref in refs:verify_binding(root,ref)
    output=dest/'field-language-review.jsonl'
    with output.open('w') as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n')
    report=dict(schema_version=VERSION,rows=len(rows),unique_parents=len(parents),raw_xml_files=len(wanted),xml_parent_bindings_verified=verified,
                jats_raw_files=len(jats_records),jats_chunks_verified=sum(r.get('raw_reparse_verified',False) for r in rows),
                jats_readable_tagged_chars=sum(r.get('readable_tagged_chars',0) for r in rows if r.get('raw_reparse_verified')),
                jats_excluded_token_occurrences=sum(len(r.get('excluded_non_latin_tokens',[])) for r in rows if r['source_locator']['type']=='jats_xml'),
                wiki_excluded_token_occurrences=sum(len(r.get('excluded_non_latin_tokens',[])) for r in rows if r['source_locator']['type']=='wiki_parsed_prose'),
                statuses=dict(counts),segment_review_reasons=dict(reasons),old_unsupported_with_readable_tagged_segment=readable_old_unsupported,
                formal_R1=0,language_confusion_matrix=None,limitation='Exact source field tag/range evidence, not expert language identification. Existing chunk labels and active index unchanged; English vocabulary cannot be globally applied to multilingual title text.')
    dump(dest/'report.json',report);dump(dest/'manifest.json',dict(inputs=refs,outputs=[binding(root,output),binding(root,dest/'report.json')]))
    print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':main()
