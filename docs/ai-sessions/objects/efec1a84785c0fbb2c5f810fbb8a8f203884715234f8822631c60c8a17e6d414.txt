"""Acquire and license-check a deterministic AGRIS-linked PMC article batch."""
import argparse
import json
from pathlib import Path
import re

import acquire_pmc
import locate_agris_pmc_originals as discovery

from raed_agritrust.acquisition import lease
from raed_agritrust.auto_release.licensed_articles import release
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import digest
from raed_agritrust.data_pipeline.inventory import atomic_json, now

ROOT, INTERIM = discovery.ROOT, discovery.INTERIM
MANIFESTS = ROOT / 'data/manifests'
BASELINE = ROOT / 'configs/acquisition/global-expansion-20261024/frozen-selection-41-wiki-sections-20261103.json'
SIZE = 24


def metadata_proof(work, decisions_ref, members, run_id):
    verify_binding(ROOT, decisions_ref)
    selected = {'PMC' + pid for pid in members}
    expected = {}
    with (ROOT / decisions_ref['path']).open(encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line)
            if row['state'] == 'official_version_awaiting_article_permission_check':
                for pmcid in selected.intersection(row['pmcids']):
                    if pmcid in expected:
                        raise ValueError('ambiguous DOI in acquisition membership')
                    expected[pmcid] = row['doi']
    if set(expected) != selected:
        raise ValueError('acquisition members lack frozen DOI evidence')
    queue = INTERIM / (run_id + '-metadata') / '_status.json'
    queue_ref = binding(ROOT, queue)
    refs = []
    for item in discovery.read(queue)['objects']:
        if item['state'] != 'downloaded_verified':
            continue
        raw = ROOT / item['spec']['path']
        ref = binding(ROOT, raw)
        meta = discovery.read(raw)
        if (ref['sha256'] != item['sha256'] or meta['pmcid'] not in expected
                or (meta.get('doi') or '').strip().casefold() != expected.pop(meta['pmcid'])):
            raise ValueError('PMC article metadata DOI differs from discovery record')
        refs.append(ref)
    proof = work / '_doi-metadata-proof.json'
    acquire_pmc.frozen(proof, dict(matched=len(refs), inputs=[decisions_ref, queue_ref, *refs]))
    return proof


def run(work, version_ref, decisions_ref, batch, run_id):
    verify_binding(ROOT, version_ref)
    versions = discovery.read(ROOT / version_ref['path'])['selected_versions']
    members = sorted(versions, key=lambda pid: (digest(pid), pid))[(batch - 1) * SIZE:batch * SIZE]
    if not members or not all(re.fullmatch(r'\d+', item) for item in members):
        raise ValueError('empty or invalid acquisition batch')
    search = work / '_members.json'
    acquire_pmc.frozen(search, dict(esearchresult=dict(count=str(len(members)), idlist=members),
                                    provenance='AGRIS DOI to official PMC identifiers and S3 inventory',
                                    inventory_ref=version_ref, batch=batch, batch_size=SIZE))
    prior = MANIFESTS / (run_id + '-index') / 'consumption.json'
    original_status = work / '_acquisition.json'
    if not prior.is_file() and not original_status.is_file():
        result = acquire_pmc.run(ROOT, search, run_id, work, ROOT / version_ref['path'])
        if result['status'] == 'no_usable_data' and result['metadata'] != len(members):
            raise RuntimeError('upstream metadata acquisition has outstanding records')
        atomic_json(original_status, dict(at=now(), **result))
    proof = metadata_proof(work, decisions_ref, members, run_id)
    licensed = run_id + '-licensed-index'
    final = MANIFESTS / licensed / 'consumption.json'
    if prior.is_file() and not final.is_file():
        baseline = discovery.read(BASELINE)['inputs']
        license_plan = work / '_license.json'
        acquire_pmc.frozen(license_plan, dict(schema_version='licensed-article-release-v2',
            baseline_corpora=[dict(path=ref['path'], sha256=ref['sha256']) for ref in baseline],
            terms_evidence='data/manifests/article-open-license-terms-20261026-01/evidence.json',
            index_shards=4, reserve_bytes=20 * 2**30,
            additional_risk_pattern=r'\b(?:pesticides?|herbicides?|insecticides?|fungicides?|LD50)\b'))
        ledger = (MANIFESTS / run_id / 'sources.normalization.json').relative_to(ROOT).as_posix()
        release(ROOT, run_id + '-normalized', licensed, work / 'pmc-fulltext.json',
                ledger, license_plan, run_id + '-index')
    if not prior.is_file() and discovery.read(original_status).get('status') != 'no_usable_data':
        raise RuntimeError('acquisition has no indexed wave and is still pending')
    refs = [version_ref, decisions_ref, binding(ROOT, search), binding(ROOT, proof), binding(ROOT, Path(__file__))]
    outputs = [binding(ROOT, p) for p in (prior, final, original_status) if p.is_file()]
    atomic_json(work / '_manifest.json', dict(at=now(), batch=batch, selected=len(members), formal_R1_qualified=0,
                inputs=refs, outputs=outputs,
                local_research_index_candidates=discovery.read(final)['index_eligible_chunks'] if final.is_file() else 0))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--discovery', required=True)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--batch', type=int, required=True)
    args = parser.parse_args()
    if not all(re.fullmatch('[a-z0-9-]{3,60}', v) for v in (args.discovery, args.run_id)) or args.batch < 1:
        parser.error('invalid discovery, batch or run ID')
    discovery_manifest = discovery.OUTPUT / args.discovery / 'manifest.json'
    outputs = {Path(ref['path']).name: ref for ref in discovery.read(discovery_manifest)['outputs']}
    work = INTERIM / args.run_id
    with lease(work / '_controller.lock'):
        if (work / '_manifest.json').exists():
            raise FileExistsError('immutable article-batch manifest')
        run(work, outputs['versions.json'], outputs['doi-decisions.jsonl'], args.batch, args.run_id)


if __name__ == '__main__':
    main()
