"""Review every declared guidance candidate against one frozen queue snapshot.

Non-downloaded candidates remain explicit quarantine decisions. This produces
purpose-review evidence only; it neither builds an index nor grants training.
"""
import argparse
from collections import Counter
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.data_pipeline.contract import digest, file_hash, text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.govuk_content import html_text
from raed_agritrust.govuk_guidance_review import VERSION, review
import raed_agritrust.govuk_guidance_review as implementation


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--config', type=Path, required=True)
    ap.add_argument('--run-id', required=True)
    args = ap.parse_args()
    args.config = args.config.resolve()
    if not args.config.is_relative_to(ROOT):
        ap.error('config outside project')
    import re
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{2,70}', args.run_id):
        ap.error('invalid run ID')
    cfg = json.loads(args.config.read_text())
    bindings = [(args.config, file_hash(args.config)), (Path(__file__), file_hash(Path(__file__))),
                (Path(implementation.__file__), file_hash(Path(implementation.__file__)))]
    for field in ('landing_plan', 'terms_plan'):
        ref = cfg[field]
        path = (ROOT / ref['path']).resolve()
        assert path.is_relative_to(ROOT) and file_hash(path) == ref['sha256']
        bindings.append((path, ref['sha256']))
    plan = json.loads(bindings[3][0].read_text())
    terms_plan = json.loads(bindings[4][0].read_text())
    terms_state = json.loads((ROOT / 'data/interim' / terms_plan['run_id'] / '_status.json').read_text())
    assert terms_state['plan_sha256'] == digest(terms_plan) and terms_state['status'] == 'snapshot_complete'
    terms, = terms_state['objects']
    assert terms['state'] == 'downloaded_verified'
    assert terms['spec']['url'] == implementation.OGL
    terms_path = ROOT / terms['spec']['path']
    assert file_hash(terms_path) == terms['sha256'] and terms_path.stat().st_size == terms['bytes']
    terms_text = html_text(terms_path.read_text()).lower()
    assert all(t in terms_text for t in ('adapt the information', 'personal data', 'third party rights', 'acknowledge the source'))
    bindings.append((terms_path, terms['sha256']))
    snapshot_path = ROOT / 'data/interim' / plan['run_id'] / '_status.json'
    snapshot_bytes = snapshot_path.read_bytes()
    snapshot = json.loads(snapshot_bytes)
    assert snapshot['plan_sha256'] == digest(plan)
    objects = {o['id']: o for o in snapshot['objects']}
    assert len(objects) == len(plan['objects'])
    candidates = ROOT / plan['candidate_manifest']['path']
    assert file_hash(candidates) == plan['candidate_manifest']['sha256']
    bindings.append((candidates, plan['candidate_manifest']['sha256']))
    checked_at = now()
    work = ROOT / 'data/interim' / args.run_id
    dest = ROOT / 'data/quarantine/govuk' / args.run_id
    counts, reasons = Counter(), Counter()
    projected = {}
    source_hashes = {}
    with lease(work / '_worker.lock'):
        assert not dest.exists()
        dest.mkdir(parents=True)
        (work / '_source-queue-snapshot.json').write_bytes(snapshot_bytes)
        output = dest / 'purpose_reviews.jsonl'
        seen = set()
        with candidates.open() as reader, output.open('x') as writer:
            for line in reader:
                candidate = json.loads(line)
                oid = candidate['landing_object']
                assert oid not in seen
                seen.add(oid)
                obj = objects[oid]
                assert obj['spec']['url'] == candidate['canonical_url']
                counts['all_candidates'] += 1
                if obj['state'] != 'downloaded_verified':
                    counts['landing_not_verified'] += 1
                    decision = dict(status='quarantine', protocol_version=VERSION, content_id=candidate['content_id'],
                                    source_path=candidate['source_path'], source_sha256=candidate['source_sha256'],
                                    landing_object=oid, landing_state=obj['state'],
                                    index_eligible=False, reasons=['landing_not_verified_in_snapshot'])
                else:
                    raw = ROOT / candidate['source_path']
                    landing = ROOT / obj['spec']['path']
                    assert file_hash(raw) == candidate['source_sha256']
                    assert file_hash(landing) == obj['sha256'] and landing.stat().st_size == obj['bytes']
                    if candidate['projected_path'] not in projected:
                        path = ROOT / candidate['projected_path']
                        assert file_hash(path) == candidate['projected_sha256']
                        projected[candidate['projected_path']] = {row['content_id']: row for row in map(json.loads, path.open())}
                    original = json.loads(raw.read_bytes())
                    assert original['content_id'] == candidate['content_id']
                    decision = review(original, landing.read_text(), canonical_url=candidate['canonical_url'], checked_at=checked_at)
                    normalized = projected[candidate['projected_path']][candidate['content_id']]
                    assert decision['text'] == normalized['text'] and text_hash(decision['text']) == normalized['text_sha256']
                    decision.update(source_path=candidate['source_path'], source_sha256=candidate['source_sha256'],
                                    landing_path=obj['spec']['path'], landing_sha256=obj['sha256'],
                                    terms_sha256=terms['sha256'], checked_at=checked_at,
                                    index_eligible=decision['purposes']['index']['eligible'])
                    decision['decision_sha256'] = digest(decision)
                    source_hashes[candidate['source_path']] = candidate['source_sha256']
                    source_hashes[obj['spec']['path']] = obj['sha256']
                    counts['verified_landing_reviews'] += 1
                    counts['scoped_index_eligible_documents'] += decision['index_eligible']
                    reasons.update(decision['purposes']['index']['reason_codes'])
                counts[decision['status']] += 1
                writer.write(json.dumps(decision, ensure_ascii=False) + '\n')
        assert seen == set(objects)
        for path, sha in bindings:
            assert file_hash(path) == sha
        for rel, sha in source_hashes.items():
            assert file_hash(ROOT / rel) == sha
        result = dict(schema_version=VERSION, run_id=args.run_id, at=now(), counts=dict(counts),
                      status='all_candidates_reviewed_complete_landing_snapshot' if counts['landing_not_verified'] == 0 else 'all_candidates_accounted_partial_landing_snapshot',
                      quarantine_reasons=dict(reasons), review_path=str(output.relative_to(ROOT)), review_sha256=file_hash(output),
                      input_landing_queue=plan['run_id'], input_queue_snapshot_sha256=text_hash(snapshot_bytes.decode()),
                      input_plan_sha256=digest(plan), terms_sha256=terms['sha256'],
                      source_hashes_digest=digest(source_hashes), bindings=[dict(path=str(p.relative_to(ROOT)), sha256=sha) for p, sha in bindings],
                      indexed_chunks=0, train=0, formal_R1=0, formal_R3=0, formal_R4=0,
                      scope='Every declared candidate accounted for against one queue snapshot. Verified candidates screened for exact narrative/landing/license/publisher and conservative exceptions/quality; missing evidence remains quarantine. Scoped purpose-review decisions only: no actual index consumption, no training/teacher grant and no independent factual acceptance from this exporter.')
        atomic_json(ROOT / 'data/manifests' / args.run_id / 'consumption.json', result)
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
