"""Apply the existing two-pass rank-blind review to the newly searched pool."""
import json
from pathlib import Path
import sqlite3
from xml.etree import ElementTree

import run_codex_retrieval_review as worker

ROOT = worker.ROOT
from raed_agritrust.data_completion import binding, verify_binding, dump
from raed_agritrust.data_pipeline.contract import text_hash
from raed_agritrust.retrieval_annotation_pool import item_signature
from raed_agritrust.selection_view import unpack
from raed_agritrust.source_math import parent_findings, overlap_findings


def prepare(out):
    pool = ROOT / 'data/processed/retrieval-outside-pool/outside-pool-20261118-01'
    manifest = json.loads((pool / 'manifest.json').read_text())
    refs = [binding(ROOT, pool / 'manifest.json'), *manifest['inputs'], *manifest['outputs']]
    refs.extend(binding(ROOT, path) for path in (
        Path(__file__), Path(worker.__file__), Path(worker.codex.__file__),
        ROOT / 'src/raed_agritrust/model_qrels.py', ROOT / 'src/raed_agritrust/codex_aliases.py'))
    for ref in refs:
        verify_binding(ROOT, ref)
    prepared, excluded = [], []
    databases, parents = {}, {}
    try:
        with (pool / 'pairs.jsonl').open() as stream:
            for item in map(json.loads, stream):
                record = item['record']
                if (item_signature(item) != item['item_sha256'] or record['split'] not in ('dev', 'test')
                        or item['source_split'] != record['split'] or item['query']['split'] != record['split']):
                    raise ValueError('frozen held-out pair differs')
                if record.get('license') != 'CC-BY-4.0' or not record['source_id'].startswith('pmc-'):
                    reason = 'external_processing_scope_not_established'
                else:
                    provenance = record['context_metadata_provenance']
                    path = ROOT / provenance['parent_reference']['path']
                    key = path, provenance['parent_record_id']
                    if key not in parents:
                        if path not in databases:
                            databases[path] = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
                        found = databases[path].execute('SELECT payload FROM records WHERE rid=?', (key[1],)).fetchone()
                        if found is None:
                            raise ValueError('missing frozen source parent')
                        parent = unpack(found[0])
                        findings, source_ref = parent_findings(ROOT, parent)
                        refs.append(source_ref)
                        xml = ElementTree.parse(ROOT / source_ref['path']).getroot()
                        primary = [node for node in xml.findall('./front/article-meta/permissions/license')
                            if any('creativecommons.org/licenses/by/4.0' in value
                                   for element in node.iter() for value in element.attrib.values())]
                        evidence = ElementTree.tostring(primary[0], encoding='unicode') if primary else None
                        parents[key] = parent, findings, evidence
                    parent, findings, license_xml = parents[key]
                    parent_text = parent['content']['text']
                    start, end = record['char_start'], record['char_end']
                    if (not 0 <= start < end <= len(parent_text) or parent_text[start:end] != record['text']
                            or text_hash(parent_text) != record['doc_version']
                            or text_hash(record['text']) != record['text_sha256']
                            or parent['source_hash'] != record['source_hash']):
                        raise ValueError('original source span or hash differs')
                    reason = None
                    if not license_xml:
                        reason = 'primary_permission_unresolved'
                    elif overlap_findings(record, findings):
                        reason = 'source_math_requires_review'
                    if reason is None:
                        prepared.append(dict(item, external_processing_basis=dict(
                            license='CC-BY-4.0', primary_permission=license_xml,
                            scope='original narrative, Codex model qrels only, held-out evaluation')))
                if reason:
                    excluded.append(dict(id=item['annotation_id'], query_id=item['query_id'],
                                         chunk_id=record['chunk_id'], reason=reason))
    finally:
        for database in databases.values():
            database.close()
    refs = list({ref['path']: ref for ref in refs}.values())
    for name, rows in [('sources.jsonl', prepared), ('excluded.jsonl', excluded)]:
        with (out / name).open('w') as stream:
            for row in rows:
                stream.write(json.dumps(row, ensure_ascii=False) + '\n')
    for stage in ('generation', 'review'):
        dump(out / f'{stage}.schema.json', worker.schema())
    dump(out / 'inputs.json', dict(inputs=refs, outputs=[
        binding(ROOT, out / name) for name in ('sources.jsonl', 'excluded.jsonl')],
        counts=dict(prepared=len(prepared), excluded=len(excluded), total=len(prepared) + len(excluded)),
        formal_R2_eligible=False))


if __name__ == '__main__':
    worker.prepare = prepare
    worker.main()
