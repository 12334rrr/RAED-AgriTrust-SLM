"""Feed the long-running evidence audits into the unified data preparation ledger."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from raed_agritrust.acquisition import lease
from raed_agritrust.dashboard.acquisition import live_lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.preparation_pipeline import PipelineState

AUDIT = ROOT / 'data/interim/preparation-leakage-20261118-02'
POOL = ROOT / 'data/processed/retrieval-outside-pool/outside-pool-20261118-01'
REVIEW = ROOT / 'data/processed/codex-retrieval-review/codex-outside-pool-20261118-01'
EXCLUSIONS = ROOT / 'data/processed/preparation-split-exclusions/preparation-leakage-20261118-02'


def read(path):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError:
        # Older worker status writers replace contents directly. Leave the
        # previous observation intact if this read overlaps a write.
        return None


def verified_output(path):
    manifest = json.loads(path.read_text())
    for ref in manifest['outputs']:
        verify_binding(ROOT, ref)
    return binding(ROOT, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once', action='store_true')
    args = parser.parse_args()
    pipeline = ROOT / 'data/interim/data-preparation-pipeline-20261118-03'
    if not (pipeline / '_pipeline.sqlite').is_file():
        raise FileNotFoundError('active pipeline ledger required')
    with lease(AUDIT / '_tracker.lock'):
        state = PipelineState(pipeline / '_pipeline.sqlite')
        try:
            audit_manifest = review_manifest = exclusions_manifest = None
            pool_manifest = verified_output(POOL / 'manifest.json')
            while True:
                audit = read(AUDIT / '_status.json')
                review = read(REVIEW / 'status.json')
                audit_live = live_lease(AUDIT / '_worker.lock') is True
                review_live = live_lease(REVIEW / 'worker.lock') is True
                if audit is not None:
                    if (AUDIT / '_manifest.json').exists():
                        if audit_manifest is None:
                            audit_manifest = verified_output(AUDIT / '_manifest.json')
                        if exclusions_manifest is None:
                            subprocess.run([sys.executable, str(ROOT / 'scripts/publish_preparation_split_exclusions.py'),
                                            '--audit-run', AUDIT.name], cwd=ROOT, check=True)
                            exclusions_manifest = verified_output(EXCLUSIONS / 'manifest.json')
                        stage = 'partial_audit_verified'
                    else:
                        stage = 'running' if audit_live else 'needs_diagnosis'
                    audit_fields = {key: value for key, value in audit.items() if key not in ('at', 'reason')}
                    state.set('global_dedup_split', stage, dict(
                        worker_live=audit_live, audit=audit_fields, frozen_scope_manifest=audit_manifest,
                        split_exclusions_manifest=exclusions_manifest,
                        remaining='new waves, post-closure releasable membership, question and cross-language similarity'))
                if review is not None:
                    if (REVIEW / 'manifest.json').exists():
                        if review_manifest is None:
                            review_manifest = verified_output(REVIEW / 'manifest.json')
                        stage = 'partial_model_review_verified'
                    elif review_live and review.get('status') == 'retry_wait':
                        stage = 'waiting_quota'
                    else:
                        stage = 'running' if review_live else 'needs_diagnosis'
                    review_fields = {key: value for key, value in review.items() if key not in ('at', 'reason')}
                    state.set('r2_completion', stage, dict(
                        pool=pool_manifest, review=review_fields, worker_live=review_live,
                        frozen_model_review_manifest=review_manifest,
                        remaining='scope-excluded pairs, per-query answerability and independent calibration'))
                atomic_json(AUDIT / '_tracker-status.json', dict(
                    at=now(), audit_live=audit_live, review_live=review_live,
                    observed_stages=['global_dedup_split', 'r2_completion']))
                if args.once or (audit_manifest and review_manifest):
                    break
                time.sleep(30)
        finally:
            state.close()


if __name__ == '__main__':
    main()
