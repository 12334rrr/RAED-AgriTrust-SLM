"""Resume a frozen cross-product audit and publish its exclusion ledger."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import time
import advance_preparation_leakage as advance

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from raed_agritrust.acquisition import lease
from raed_agritrust.dashboard.acquisition import live_lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.preparation_pipeline import PipelineState


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audit-run', required=True)
    parser.add_argument('--last-wave', required=True, type=int)
    parser.add_argument('--pesticide-snapshot', required=True)
    parser.add_argument('--pipeline-run', required=True)
    parser.add_argument('--parent-audit')
    args = parser.parse_args()
    names = (args.audit_run, args.pesticide_snapshot, args.pipeline_run)
    if args.parent_audit:
        names += (args.parent_audit,)
    if not all(re.fullmatch('[a-z0-9-]{3,90}', name) for name in names) or not 1 <= args.last_wave <= 145:
        parser.error('invalid audit parameters')
    audit = ROOT / 'data/interim' / args.audit_run
    pipeline = ROOT / 'data/interim' / args.pipeline_run / '_pipeline.sqlite'
    if not pipeline.is_file():
        raise FileNotFoundError('pipeline database missing')
    with lease(audit / '_release-controller.lock'):
        while live_lease(audit / '_worker.lock') is True:
            time.sleep(30)
        if not (audit / '_manifest.json').is_file():
            method, extra = 'audit_preparation_leakage.py', []
            if args.parent_audit:
                parent = ROOT / 'data/interim' / args.parent_audit
                with lease(audit / '_worker.lock'):
                    current = advance.audit.freeze_inputs(audit / '_inputs.json', args.last_wave,
                                                          args.pesticide_snapshot)
                    previous = advance.read(parent / '_inputs.json')
                    programs = {str(Path(advance.audit.__file__).relative_to(ROOT)),
                                'src/raed_agritrust/near_duplicate_audit.py'}
                    def algorithm(scope):
                        return {ref['path']: ref for ref in scope['inputs'] if ref['path'] in programs}
                    try:
                        if algorithm(previous) != algorithm(current) or len(algorithm(current)) != len(programs):
                            raise ValueError('parent audit used a different implementation')
                        advance.added_sources(previous, current)
                    except ValueError:
                        # A changed source or reservation requires a full replay.
                        if (audit / '_advance-inputs.json').is_file():
                            raise
                    else:
                        method, extra = 'advance_preparation_leakage.py', ['--parent', args.parent_audit]
            command = [sys.executable, str(ROOT / 'scripts' / method),
                       '--run-id', args.audit_run, '--last-wave', str(args.last_wave),
                       '--pesticide-snapshot', args.pesticide_snapshot, *extra]
            subprocess.run(command, cwd=ROOT, check=True)
        frozen = json.loads((audit / '_inputs.json').read_text())
        if (frozen['last_wave'], frozen['pesticide_snapshot']) != (args.last_wave, args.pesticide_snapshot):
            raise ValueError('completed audit scope differs')
        subprocess.run([sys.executable, str(ROOT / 'scripts/publish_preparation_split_exclusions.py'),
                        '--audit-run', args.audit_run], cwd=ROOT, check=True)
        published = ROOT / 'data/processed/preparation-split-exclusions' / args.audit_run
        manifest = published / 'manifest.json'
        for ref in json.loads(manifest.read_text())['outputs']:
            verify_binding(ROOT, ref)
        state = PipelineState(pipeline)
        try:
            state.set('global_dedup_split', 'partial_audit_verified', dict(
                through_wave=args.last_wave, frozen_scope_manifest=binding(ROOT, audit / '_manifest.json'),
                split_exclusions_manifest=binding(ROOT, manifest),
                summary=json.loads((published / 'report.json').read_text()),
                remaining='later waves and cross-language, passage-similarity and question-paraphrase checks'))
        finally:
            state.close()


if __name__ == '__main__':
    main()
