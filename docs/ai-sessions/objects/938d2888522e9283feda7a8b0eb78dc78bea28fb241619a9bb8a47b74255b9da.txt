"""Release a completed AGRIS batch; optionally await its completion marker."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from raed_agritrust.auto_release.agris_metadata import release
from raed_agritrust.data_pipeline.contract import file_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.acquisition import lease

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--base-run', required=True)
    ap.add_argument('--output-id', required=True)
    ap.add_argument('--config', type=Path, default=ROOT / 'configs/acquisition/global-expansion-20261024/agris-metadata-release.json')
    ap.add_argument('--wait-hours', type=float, default=0)
    args = ap.parse_args()
    if not 0 <= args.wait_hours <= 24:
        ap.error('wait-hours must be in [0,24]')
    if not all(__import__('re').fullmatch('[a-z0-9][a-z0-9-]{2,90}', x) for x in (args.base_run, args.output_id)):
        ap.error('invalid run ID')
    directory = ROOT / 'data/interim' / args.output_id
    with lease(directory / '_controller.lock'):
        binding = {str(p.relative_to(ROOT)): file_hash(p) for p in [Path(__file__), ROOT / 'src/raed_agritrust/auto_release/agris_metadata.py', args.config.resolve()]}
        atomic_json(directory / '_release-binding.json', dict(at=now(), files=binding, base_run=args.base_run))
        deadline = time.time() + args.wait_hours * 3600
        marker = ROOT / 'data/processed/full-unification' / args.base_run / 'COMPLETED'
        while not marker.exists() and time.time() < deadline:
            atomic_json(directory / '_status.json', dict(status='waiting_for_completed_normalization', at=now(), base_run=args.base_run))
            time.sleep(30)
        if any(file_hash(ROOT / p) != sha for p, sha in binding.items()):
            raise ValueError('frozen release implementation/config changed while waiting')
        result = release(ROOT, args.base_run, args.output_id, args.config)
        atomic_json(directory / '_status.json', result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
