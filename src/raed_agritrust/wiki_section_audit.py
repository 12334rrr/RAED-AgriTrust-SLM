"""Audit every selected Wiki prose span against archived wikitext Heading nodes."""
from collections import Counter
from pathlib import Path
import json
import re
import sqlite3

from .data_completion import binding, dump, verify_binding
from .data_pipeline.contract import digest, text_hash
from .data_pipeline.wiki_sections import section_intervals, non_prose_overlaps, VERSION as POLICY_VERSION
from .selection_view import View, verify, unpack
from .data_pipeline import wiki_sections
from .data_pipeline import wiki_plaintext

VERSION = 'selected-wiki-nonprose-audit-v1'


def audit(root, source_ref, run_id):
    root = Path(root).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}', run_id):
        raise ValueError('invalid Wiki section audit ID')
    output = root/'data/processed/wiki-section-review'/run_id
    output.mkdir(parents=True, exist_ok=False)
    mp = verify(root, source_ref)
    manifest = json.loads(mp.read_text())
    base = root/'data/processed/acquisition-release'/manifest['output_id']
    refs = [binding(root, mp), binding(root, base/'selection.sqlite'), binding(root, Path(__file__)), binding(root, Path(wiki_sections.__file__)), binding(root, Path(wiki_plaintext.__file__))]
    runtime_config=root/'configs/acquisition/global-expansion-20261024/wiki-structured-parse-20261028.json'
    runtime=json.loads(runtime_config.read_text())
    refs.append(binding(root,runtime_config))
    import mwparserfromhell as mw
    if not Path(mw.__file__).resolve().is_relative_to(root/runtime['parser_runtime']):
        raise ValueError('unexpected Wiki parser runtime')
    for ref in runtime['parser_artifacts']:
        refs.append(binding(root,verify(root,ref)))
    cohorts = {}
    handles = {}
    def database(ref):
        if ref['path'] not in handles:
            p = verify(root, ref)
            refs.append(binding(root,p))
            handles[ref['path']] = sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)
        return handles[ref['path']]
    for cohort in manifest['inputs']:
        path = verify(root, dict(path=cohort['consumption_path'], sha256=cohort['consumption_sha256']))
        leaf = json.loads(path.read_text())
        if not leaf.get('release_protocol','').startswith('wiki-selected-prose-release-'):
            continue
        refs.append(binding(root,path))
        parsed_manifest_path = verify(root,leaf['input_manifest'])
        refs.append(binding(root,parsed_manifest_path))
        parsed_manifest = json.loads(parsed_manifest_path.read_text())
        if parsed_manifest.get('parser_version') != 'wiki-structured-plaintext-v2':
            raise ValueError('unsupported archived Wiki parsed format')
        parsed_db = database(dict(path=parsed_manifest['database_path'],sha256=parsed_manifest['database_sha256']))
        parent_db = database(leaf['source_parent_database'])
        cohorts[cohort['run_id']] = (parsed_db,parent_db)
    if not cohorts:
        raise ValueError('no selected Wiki prose cohort')
    view = View(root,manifest,base)
    counts, titles = Counter(), Counter()
    exclusions = output/'exclusions.jsonl'
    checks = output/'checked.jsonl'
    last = None
    try:
        with exclusions.open('x',encoding='utf-8') as blocked, checks.open('x',encoding='utf-8') as checked:
            for cohort, (parsed_db,parent_db) in cohorts.items():
                for cid,pkey in view.db.execute('SELECT cid,pkey FROM selected WHERE cohort=? ORDER BY pkey,ordinal',(cohort,)):
                    chunk = view.get(cid)
                    md = chunk['context_metadata_provenance']
                    key = (cohort,pkey)
                    if key != last:
                        parent = unpack(parent_db.execute('SELECT payload FROM records WHERE rid=?',(md['parent_record_id'],)).fetchone()[0])
                        row = unpack(parsed_db.execute('SELECT payload FROM records WHERE id=?',(parent['record_id'],)).fetchone()[0])
                        derivation = parent['metadata']['wiki_derivation']
                        original_db = database(derivation['original_parent_ref'])
                        original = unpack(original_db.execute('SELECT payload FROM records WHERE rid=?',(derivation['original_parent_record_id'],)).fetchone()[0])
                        if (digest(parent) != md['parent_payload_sha256'] or parent['content']['text'] != row['parsed']['text']
                                or row['source_text'] != original['content']['text'] or text_hash(row['source_text']) != derivation['original_wikitext_sha256']
                                or original['source_hash'] != parent['source_hash'] or row['doc_id'] != parent['doc_id']
                                or row['parent_record_id'] != original['record_id'] or row['original_source_ref'] != derivation['original_parent_ref']):
                            raise ValueError('Wiki archived source/parsed/derived parent chain differs')
                        intervals = section_intervals(row['parsed'],row['source_text'])
                        counts['parents_checked'] += 1
                        last = key
                    a,b = chunk['char_start'],chunk['char_end']
                    if parent['content']['text'][a:b] != chunk['text'] or text_hash(parent['content']['text']) != chunk['doc_version']:
                        raise ValueError('Wiki selected span differs from frozen parent')
                    spans = [s for s in intervals if a < s['end'] and b > s['start']]
                    if not spans or any(s['section_path'] != chunk['position']['section_path'] for s in spans):
                        raise ValueError('Wiki selected section path differs from real Heading nodes: '+repr((cid,chunk['position']['section_path'],[s['section_path'] for s in spans])))
                    overlaps = non_prose_overlaps(chunk,intervals)
                    result = dict(chunk_id=cid,doc_version=chunk['doc_version'],text_sha256=text_hash(chunk['text']),
                                  parent_record_id=parent['record_id'],parent_span=[a,b],cohort=cohort,
                                  reason='non_prose_section' if overlaps else None,non_prose_overlaps=overlaps,
                                  source_wikitext_sha256=derivation['original_wikitext_sha256'],formal_R1=False)
                    checked.write(json.dumps(result,ensure_ascii=False,sort_keys=True)+'\n')
                    counts['selected_wiki_chunks_checked'] += 1
                    if overlaps:
                        blocked.write(json.dumps(result,ensure_ascii=False,sort_keys=True)+'\n')
                        counts['excluded_selected_chunks'] += 1
                        titles.update({title for s in overlaps for title in s['blocked_titles']})
        expected = sum(view.db.execute('SELECT count(*) FROM selected WHERE cohort=?',(cohort,)).fetchone()[0] for cohort in cohorts)
        if counts['selected_wiki_chunks_checked'] != expected:
            raise ValueError('Wiki cohort audit incomplete')
    finally:
        view.close()
        for handle in handles.values():handle.close()
    # Frozen code, parent, source, parsed DB and selection must remain unchanged.
    for ref in refs:verify_binding(root,ref)
    report = dict(schema_version=VERSION,status='complete',source_view=source_ref,
                  source_selection_sha256=manifest['selection_sha256'],source_corpus_sha256=manifest['corpus_sha256'],
                  all_selected_wiki_cohorts_evaluated=True,all_archived_heading_node_chains_verified=True,
                  policy_version=POLICY_VERSION,counts=dict(counts),blocked_titles=dict(titles),
                  exclusions=binding(root,exclusions),checked=binding(root,checks),dependencies=refs,formal_R1=0,
                  limitation='Archived source/parsed nodes verified, not raw bz2 replay, factual accuracy, language gold, semantic duplicate or expert acceptance.')
    dump(output/'report.json',report)
    return report
