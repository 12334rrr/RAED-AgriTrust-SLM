"""Single resumable entry point for the preparation controller and product workers."""
import argparse
from dataclasses import dataclass
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from raed_agritrust.acquisition import lease
from raed_agritrust.dashboard.acquisition import live_lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import digest
from raed_agritrust.data_pipeline.inventory import atomic_json, now

PIPELINE_RUN = 'data-preparation-pipeline-20261118-03'
INTERIM = ROOT / 'data/interim'
PIPELINE = INTERIM / PIPELINE_RUN
PROCESSED = ROOT / 'data/processed'
R2_RUN = 'retrieval-pmc-expansion-20261122-01'
R2_FOCUSED = 'r2-focused-pmc-w011-20261123-01'
R4_RUN = 'r4-general-20261118-01'
R4_FINAL = 'r4-model-candidates-20261118-02'
R4_FOLLOWUP = 'r4-pmc-followup-w010-w011'
AUDIT = 'preparation-leakage-20261122-01'
R3_QUEUE = 'codex-preparation-20261117-01'
R3_DIAGNOSTIC = 'r3-auto13-w025-diagnostic'
AGRIS_REPLAY = 'agris-replay-20261203-01'
AGRIS_PMC = 'agris-pmc-discovery-20261203-01'
AGRIS_SERIES = 'agris-pmc-series-20261203-01'
AGRIS_PILOTS = ('agris-pmc-originals-20261203-p01', 'agris-pmc-originals-20261203-p02')
AGRIS_RECOVERY = 'agris-pmc-recovery-20261203'
AGRIS_UNLISTED = 'agris-pmc-unlisted-20261203-01'
R1_PMC_QUEUES = (
    ('r1-new-pmc-review', 'preparation-leakage-pmc-w011', 1, 11),
    ('r1-later-pmc-review', 'preparation-leakage-pmc-w016', 12, 16),
)


@dataclass
class Job:
    name: str
    command: list[str]
    lock: Path
    output: Path | None = None
    observation: Path | None = None


def pmc_review_dir(first, last):
    return PROCESSED / 'codex-knowledge-review' / f'r1-pmc-review-w{first:03d}-w{last:03d}'


def active_jobs(cohorts=R1_PMC_QUEUES):
    r4_worker = PROCESSED / 'r4-general-model-review' / R4_RUN
    r4_release = ROOT / 'data/eval/r4-model-candidate-bundles' / R4_FINAL
    pmc_recovery = 'pmc-recover-empty-20261123-01'
    r2_hse = 'r2-hse-procedures-20261123-01'
    pmc_disk_recovery = 'pmc-recover-disk-gaps-20261202-01'
    agris = PROCESSED / 'r1-agris-source-replay' / AGRIS_REPLAY
    return (
        Job('r3-parallel', ['run_r3_parallel_preparation.py'],
            INTERIM / (R3_QUEUE + '-supervisor') / '_controller.lock',
            INTERIM / (R3_QUEUE + '-supervisor') / '_parallel-verified-terminal.json',
            PROCESSED / 'codex-preparation' / R3_QUEUE / 'status.json'),
        Job('pmc-disk-gap-recovery', ['recover_pmc_disk_gaps.py'],
            INTERIM / 'pmc-data-continuation-20261117-01' / '_controller.lock',
            INTERIM / pmc_disk_recovery / '_manifest.json',
            INTERIM / pmc_disk_recovery / '_status.json'),
        Job('controller', ['run_data_preparation_pipeline.py', '--run-id', PIPELINE_RUN],
            PIPELINE / '_controller.lock'),
        Job('r1-agris-replay', ['replay_r1_agris_sources.py', '--inventory', 'preparation-leakage-pmc-w016',
                               '--run-id', AGRIS_REPLAY], agris / 'worker.lock', agris / 'manifest.json'),
        Job('retrieval', ['run_retrieval_pmc_expansion.py', '--run-id', R2_RUN,
                          '--audit-run', AUDIT, '--pipeline-run', PIPELINE_RUN],
            INTERIM / R2_RUN / '_controller.lock',
            PROCESSED / 'r2-model-review-bundles' / R2_RUN / 'manifest.json'),
        Job('r4-general', ['run_codex_r4_general.py', '--run-id', R4_RUN, '--pool-id',
                           'r4-general-pool-20261118-01', '--pipeline-run', PIPELINE_RUN],
            r4_worker / 'worker.lock', r4_worker / 'manifest.json'),
        Job('r4-publication', ['publish_r4_model_candidate_bundle.py', '--worker-run', R4_RUN,
                                '--snapshot', R4_FINAL, '--wait-terminal'],
            r4_release / 'worker.lock', r4_release / 'manifest.json'),
        Job('pmc-recovery', ['recover_empty_pmc_waves.py', '--run-id', pmc_recovery,
                             '--waves', '12', '13', '14'],
            INTERIM / pmc_recovery / '_controller.lock', INTERIM / pmc_recovery / '_manifest.json'),
        *(Job(name, ['run_r1_pmc_source_review.py', '--inventory', inventory,
                     '--first', str(first), '--last', str(last)],
              pmc_review_dir(first, last) / 'worker.lock', pmc_review_dir(first, last) / 'manifest.json')
          for name, inventory, first, last in cohorts),
        Job('r4-followup', ['publish_r4_pmc_followup_v2.py'], INTERIM / R4_FOLLOWUP / '_controller.lock',
            ROOT / 'data/eval/r4-model-candidate-bundles' / R4_FOLLOWUP / 'manifest.json'),
        Job('r2-focused-review', ['run_r2_focused_pmc_review.py'], INTERIM / R2_FOCUSED / '_controller.lock',
            PROCESSED / 'r2-model-review-bundles' / R2_FOCUSED / 'manifest.json'),
        Job('r2-authority-procedures', ['acquire_r2_hse_procedures.py', '--publish'],
            INTERIM / r2_hse / '_authority-controller.lock',
            PROCESSED / 'r2-procedure-evidence' / r2_hse / 'manifest.json'),
    )


def snapshot_job(stages, agris_reference=None):
    components = {}
    identities = []
    for kind in ('r1', 'r2', 'r3', 'r4'):
        ref = stages[f'{kind}_release']['details'].get('manifest')
        if kind == 'r1' and agris_reference:
            ref = binding(ROOT, agris_reference)
        if not ref:
            return None
        components[kind] = Path(ref['path']).parent.name
        identities.append(ref['sha256'])
    tag = 'unified-candidates-' + digest(identities)[:20]
    target = PROCESSED / 'unified-data-preparation' / tag
    command = ['publish_unified_candidate_data.py', 'build', '--snapshot', tag]
    for kind, snapshot in components.items():
        command.extend(['--' + kind, snapshot])
    return Job('unified-publication', command, target / 'worker.lock', target / 'manifest.json')


def read_worker_status(path):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def later_r2_job(parent, gaps, audit_ref, audited):
    if not audit_ref or not (gaps / 'manifest.json').is_file():
        return None
    if parent != R2_FOCUSED and not re.fullmatch(r'r2-preparation-leakage-pmc-w\d{3}', parent):
        return None
    through = read_worker_status(PROCESSED / 'retrieval-outside-pool' / parent / 'report.json').get('through_wave')
    if through is None or audited <= through:
        return None
    audit = Path(audit_ref['path']).parent.name
    name = 'r2-' + audit
    work = INTERIM / name
    lock = work / '_controller.lock'
    if any(other != lock and live_lease(other) is True
           for other in INTERIM.glob('r2-preparation-leakage-pmc-w*/_controller.lock')):
        return None
    return Job('r2-later-pmc-review', ['run_r2_later_pmc_review.py', '--run-id', name, '--audit-run', audit,
               '--previous', parent, '--pipeline-run', PIPELINE_RUN], lock, work / '_registered.json')


def agris_split_job(audit_ref, names):
    if not audit_ref or not names:
        return None
    run_id = 'agris-pmc-split-' + digest([audit_ref['sha256'], names])[:20]
    work = INTERIM / run_id
    lock = work / '_worker.lock'
    if any(other != lock and live_lease(other) is True
           for other in INTERIM.glob('agris-pmc-split-*/_worker.lock')):
        return None
    command = ['extend_agris_pmc_split_audit.py', '--audit', Path(audit_ref['path']).parent.name, '--run-id', run_id]
    for name in names:
        command.extend(['--batch', name])
    return Job('r1-agris-pmc-split', command, lock, work / '_manifest.json')


def agris_recovery_job(series_batches):
    first_wave = AGRIS_SERIES + '-w001'
    first = next((batch for batch in series_batches if batch == first_wave or batch.startswith(first_wave + '-r')),
                 None)
    if first is None:
        return None
    groups = [(AGRIS_RECOVERY + '-01', [*AGRIS_PILOTS, first])]
    groups.extend((AGRIS_RECOVERY + '-' + batch.removeprefix(AGRIS_SERIES + '-'), [batch])
                  for batch in series_batches if batch != first)
    for name, batches in groups:
        work = INTERIM / name
        manifest = work / '_recovery-manifest.json'
        if manifest.is_file() or not all((INTERIM / batch / '_manifest.json').is_file() for batch in batches):
            continue
        command = ['run_agris_pmc_recovery.py', '--run-id', name]
        for batch in batches:
            command.extend(['--batch', batch])
        return Job('r1-agris-pmc-recovery', command, work / '_controller.lock', manifest)
    return None


def agris_review_job(audit):
    source = read_worker_status(audit / '_inputs.json')
    for batch in source.get('batches', []):
        screen = PROCESSED / 'pmc-continuation-screen' / (batch + '-screen') / 'manifest.json'
        out = PROCESSED / 'codex-knowledge-review' / (batch + '-review')
        if (out / 'manifest.json').is_file() or not screen.is_file():
            continue
        frozen = read_worker_status(out / 'preparation-inputs.json')
        return Job('r1-agris-pmc-review', ['run_r1_agris_pmc_review.py', '--batch', batch,
                                          '--audit', frozen.get('audit', audit.name)],
                   out / 'worker.lock', out / 'manifest.json')
    return None


def agris_reference_job(stages, audit):
    base = stages['r1_release']['details'].get('manifest')
    if not base or not (audit / '_manifest.json').is_file():
        return None
    batches = {}
    for batch in read_worker_status(audit / '_inputs.json').get('batches', []):
        out = PROCESSED / 'codex-knowledge-review' / (batch + '-review')
        status = read_worker_status(out / 'status.json')
        positives = status.get('counts', {}).get('model_supported_pending_global_audit', 0)
        if positives:
            batches[batch] = (('complete', positives) if status['status'] == 'source_queue_processed'
                              else ('in_progress', (positives - 1) // 50))
    if not batches:
        return None
    digest_inputs = [base['sha256'], binding(ROOT, audit / '_manifest.json')['sha256'], list(batches.items())]
    tag = 'r1-agris-reviewed-' + digest(digest_inputs)[:20]
    out = PROCESSED / 'r1-reviewed-reference' / tag
    command = ['publish_r1_agris_reference.py', '--snapshot', tag, '--base', Path(base['path']).parent.name,
               '--audit', audit.name]
    for batch in batches:
        command.extend(['--batch', batch])
    return Job('r1-agris-pmc-reference', command, out / 'worker.lock', out / 'manifest.json')


def r1_review_cohorts(inventory_stage):
    """Assign each new audited wave once, including across runs and restarts."""
    path = PIPELINE / '_r1-pmc-review-cohorts.json'
    additions = [tuple(row) for row in json.loads(path.read_text())] if path.is_file() else []
    last = R1_PMC_QUEUES[-1][-1]
    for name, snapshot, first, end in additions:
        if (first != last + 1 or not first <= end <= 145 or snapshot != f'preparation-leakage-pmc-w{end:03d}'
                or name != f'r1-pmc-review-{first:03d}-{end:03d}'):
            raise ValueError('invalid persisted PMC review wave assignment')
        last = end
    details = inventory_stage['details']
    through_wave = details.get('summary', {}).get('through_pmc_wave', 0)
    if through_wave > last:
        snapshot = f'preparation-leakage-pmc-w{through_wave:03d}'
        ref = details['manifest']
        expected = PROCESSED / 'r1-source-inventory' / snapshot / 'manifest.json'
        if through_wave > 145 or ROOT / ref['path'] != expected:
            raise ValueError('new PMC review waves require the matching audited inventory')
        verify_binding(ROOT, ref)
        first = last + 1
        additions.append((f'r1-pmc-review-{first:03d}-{through_wave:03d}', snapshot, first, through_wave))
        atomic_json(path, additions)
    return (*R1_PMC_QUEUES, *additions)


def r1_merge_job(stages, cohorts=R1_PMC_QUEUES):
    release = stages['r1_release']['details']
    inventory = stages['existing_inventory']['details']
    reference, inventory_ref = release.get('manifest'), inventory.get('manifest')
    report = release.get('summary', {})
    through_wave = inventory.get('summary', {}).get('through_pmc_wave', 0)
    if not reference or not inventory_ref or through_wave < report.get('audited_through_wave', 0):
        return None
    baseline = report.get('baseline_snapshot') or Path(reference['path']).parent.name
    tag = Path(inventory_ref['path']).parent.name
    previous_counts = report.get('queue_model_positive_inputs', {})
    batches = {}
    needed = tag != report.get('inventory_snapshot')
    for _, _, first, last in cohorts:
        if last > through_wave:
            continue
        path = pmc_review_dir(first, last)
        status = read_worker_status(path / 'status.json')
        count = status.get('counts', {}).get('model_supported_pending_global_audit', 0)
        if not count:
            continue
        terminal = status.get('status') == 'source_queue_processed'
        past = previous_counts.get(path.name, 0)
        batch = (count + 49) // 50
        batches[path.name] = f'final-{count}' if terminal else str(batch)
        needed |= count > past and (batch > (past + 49) // 50 or terminal)
    if not batches or not needed:
        return None
    snapshot = 'r1-pmc-multiqueue-' + digest([baseline, tag, batches])[:20]
    out = PROCESSED / 'r1-reviewed-reference' / snapshot
    command = ['publish_r1_pmc_multiqueue.py', '--snapshot', snapshot, '--baseline', baseline, '--inventory', tag]
    for name in batches:
        command.extend(['--queue', name])
    return Job('r1-combined-publication', command, out / 'worker.lock', out / '_published.json')


def release_jobs(stages, cohorts=R1_PMC_QUEUES):
    routing = PROCESSED / 'r1-agris-doi-routing' / 'agris-doi-preparation-leakage-pmc-w016'
    discovery = PROCESSED / 'r1-agris-pmc-discovery' / AGRIS_PMC
    if (routing / 'manifest.json').is_file():
        yield Job('r1-agris-pmc-discovery', ['locate_agris_pmc_originals.py', '--routing', routing.name,
                                           '--run-id', AGRIS_PMC], discovery / 'worker.lock', discovery / 'manifest.json')
    if (discovery / 'manifest.json').is_file():
        refresh = discovery.parent / AGRIS_UNLISTED
        yield Job('r1-agris-pmc-refresh', ['refresh_agris_pmc_inventory.py', '--day', '2026-12-02',
                                         '--run-id', AGRIS_UNLISTED], refresh / 'worker.lock', refresh / 'manifest.json')
        if (refresh / 'manifest.json').is_file():
            count = read_worker_status(refresh / 'report.json')['counts'].get(
                'official_version_awaiting_article_permission_check', 0)
            for number in range(1, (count + 23) // 24 + 1):
                batch = INTERIM / f'{AGRIS_UNLISTED}-w{number:03d}'
                if not (batch / '_manifest.json').is_file():
                    yield Job('r1-agris-pmc-current-versions', ['run_agris_pmc_originals.py', '--discovery',
                              AGRIS_UNLISTED, '--run-id', batch.name, '--batch', str(number)],
                              batch / '_controller.lock', batch / '_manifest.json')
                    break
        for number, name in enumerate(AGRIS_PILOTS, start=1):
            batch = INTERIM / name
            yield Job(f'r1-agris-pmc-pilot-{number}', ['run_agris_pmc_originals.py', '--discovery', AGRIS_PMC,
                                                     '--run-id', name, '--batch', str(number)],
                      batch / '_controller.lock', batch / '_manifest.json')
        if all((INTERIM / name / '_manifest.json').is_file() for name in AGRIS_PILOTS):
            series = INTERIM / AGRIS_SERIES
            yield Job('r1-agris-pmc-series', ['run_agris_pmc_series.py'],
                      series / '_controller.lock', series / '_manifest.json', series / '_status.json')
    knowledge = read_worker_status(
        PROCESSED / 'codex-knowledge-review/codex-knowledge-20261118-01/status.json')
    qa = read_worker_status(PROCESSED / 'codex-preparation' / R3_QUEUE / 'status.json')
    knowledge_count = knowledge.get('counts', {}).get('model_supported_pending_global_audit', 0)
    qa_count = qa.get('counts', {}).get('model_supported_uncalibrated', 0)
    previous_knowledge = stages['r1_release']['details'].get('summary', {}).get('model_positive_input', 0)
    previous_qa = stages['r3_release']['details'].get('summary', {}).get('input_rows', 0)
    audit_ref = stages['global_dedup_split']['details'].get('frozen_scope_manifest')
    audited = stages['global_dedup_split']['details'].get('through_wave', 0)
    inventoried = stages['existing_inventory']['details'].get('summary', {}).get('through_pmc_wave', 0)
    agris_names = [name for name in AGRIS_PILOTS if (INTERIM / name / '_manifest.json').is_file()]
    series_batches = [p.parent.name for p in sorted(INTERIM.glob(AGRIS_SERIES + '-w*/_manifest.json'))
                      if re.fullmatch(re.escape(AGRIS_SERIES) + r'-w\d{3}(?:-r\d{3,})?', p.parent.name)]
    recovery = agris_recovery_job(series_batches)
    if recovery:
        yield recovery
    agris_names.extend(series_batches)
    agris_names.extend(p.parent.name for p in sorted(INTERIM.glob(AGRIS_RECOVERY + '-*/_manifest.json')))
    agris_names.extend(p.parent.name for p in sorted(INTERIM.glob(AGRIS_UNLISTED + '-w[0-9][0-9][0-9]/_manifest.json')))
    agris_audit = agris_split_job(audit_ref, agris_names)
    if agris_audit:
        yield agris_audit
        if agris_audit.output.is_file():
            review_job = agris_review_job(agris_audit.output.parent)
            if review_job:
                yield review_job
            reference_job = agris_reference_job(stages, agris_audit.output.parent)
            if reference_job:
                yield reference_job
    if audit_ref and audited > inventoried:
        tag = Path(audit_ref['path']).parent.name
        out = PROCESSED / 'r1-source-inventory' / tag
        lock = PIPELINE / f'_r1-inventory-{tag}.lock'
        older_running = any(path != lock and live_lease(path) is True
                            for path in PIPELINE.glob('_r1-inventory-*.lock'))
        if not older_running:
            yield Job('r1-inventory', ['build_r1_source_inventory.py', '--audit-run', tag,
                                       '--pipeline-run', PIPELINE_RUN], lock, out / 'manifest.json')
    replay = PROCESSED / 'r1-agris-source-replay' / AGRIS_REPLAY / 'manifest.json'
    inventory_ref = stages['existing_inventory']['details'].get('manifest')
    if audit_ref and inventory_ref and replay.is_file():
        audit = Path(audit_ref['path']).parent.name
        if audit == Path(inventory_ref['path']).parent.name:
            tag = 'agris-doi-' + audit
            out = PROCESSED / 'r1-agris-doi-routing' / tag
            yield Job('r1-agris-doi-routing', ['reconcile_agris_doi_discovery.py', '--replay', AGRIS_REPLAY,
                                               '--audit', audit, '--run-id', tag],
                      out / 'worker.lock', out / 'manifest.json')
    retrieval_ref = stages['r2_release']['details'].get('manifest')
    if retrieval_ref:
        snapshot = Path(retrieval_ref['path']).parent.name
        out = PROCESSED / 'r2-source-gaps' / snapshot
        yield Job('r2-source-gap', ['build_r2_source_gap_queue.py', '--snapshot', snapshot],
                  out / 'worker.lock', out / 'manifest.json')
        followup = later_r2_job(snapshot, out, audit_ref, audited)
        if followup:
            yield followup
    r4_details = stages['r4_release']['details']
    r4_ref = r4_details.get('manifest')
    if audit_ref and audited > r4_details.get('summary', {}).get('through_wave', 11) and r4_ref:
        current = Path(r4_ref['path']).parent.name
        if current == R4_FOLLOWUP or current.startswith('r4-split-preparation-leakage-pmc-'):
            audit = Path(audit_ref['path']).parent.name
            output = ROOT / 'data/eval/r4-model-candidate-bundles' / ('r4-split-' + audit)
            yield Job('r4-latest-split', ['revalidate_r4_split_release.py', '--audit', audit, '--pipeline-run',
                      PIPELINE_RUN], output / 'worker.lock', output / '_registered.json')
    # Aggregate a batch before repeatedly rereading the frozen source audit and receipts.
    prior_audited = stages['r1_release']['details'].get('summary', {}).get('audited_through_wave', 0)
    knowledge_terminal = knowledge.get('status') == 'source_queue_processed'
    if audit_ref and knowledge_count and (audited > prior_audited or (
            knowledge_count > previous_knowledge and
            (knowledge_count // 100 > previous_knowledge // 100 or knowledge_terminal))):
        audit = Path(audit_ref['path']).parent.name
        batch = f'final-{knowledge_count}' if knowledge_terminal else str(knowledge_count // 100)
        tag = f'r1-reviewed-auto-{audit}-{batch}'
        out = PROCESSED / 'r1-reviewed-reference' / tag
        yield Job('r1-publication', ['publish_r1_reviewed_reference.py', '--snapshot', tag, '--audit-run', audit],
                  out / 'worker.lock', out / 'manifest.json')
    else:
        combined = r1_merge_job(stages, cohorts)
        if combined:
            yield combined
    qa_terminal = qa.get('status') in ('source_exhausted', 'candidate_target_reached')
    if qa_count > previous_qa and (qa_count // 250 > previous_qa // 250 or qa_terminal):
        batch = f'final-{qa_count}' if qa_terminal else str(qa_count // 250)
        tag = f'r3-reviewed-auto-{batch}'
        out = PROCESSED / 'r3-boundary-checked-candidates' / tag
        yield Job('r3-publication', [Path(__file__).name, '--seal-r3', tag],
                  PIPELINE / f'_{tag}.lock', out / 'manifest.json')
    diagnostic_snapshot = 'r3-reviewed-auto-13'
    diagnostic_audit = 'preparation-leakage-pmc-w025'
    diagnostic_r4 = 'r4-split-' + diagnostic_audit
    if all(path.is_file() for path in (
            PROCESSED / 'r3-boundary-checked-candidates' / diagnostic_snapshot / 'manifest.json',
            INTERIM / diagnostic_audit / '_manifest.json',
            ROOT / 'data/eval/r4-model-candidate-bundles' / diagnostic_r4 / 'manifest.json')):
        out = PROCESSED / 'r3-grounding-diagnostic' / R3_DIAGNOSTIC
        yield Job('r3-grounding-diagnostic', ['run_r3_grounding_spotcheck.py', '--run-id', R3_DIAGNOSTIC,
                  '--snapshot', diagnostic_snapshot, '--audit', diagnostic_audit, '--r4', diagnostic_r4],
                  out / 'worker.lock', out / 'manifest.json', out / 'status.json')
        if (out / 'manifest.json').is_file():
            repair = PROCESSED / 'r3-grounding-repair' / R3_DIAGNOSTIC
            yield Job('r3-grounding-repair', ['build_r3_grounding_repair_queue.py', '--diagnostic', R3_DIAGNOSTIC],
                      repair / 'worker.lock', repair / 'manifest.json')


def seal_r3(tag):
    snapshots = PROCESSED / 'codex-preparation-snapshots'
    draft = snapshots / tag
    with lease(PIPELINE / f'_{tag}.lock'):
        manifest = read_worker_status(draft / 'export-manifest.json')
        complete = any(Path(ref['path']).name == 'verification.json' for ref in manifest.get('outputs', []))
        if not complete:
            if draft.is_dir():
                draft.rename(PIPELINE / f'_{tag}-interrupted-{time.time_ns()}')
            subprocess.run([sys.executable, str(ROOT / 'scripts/publish_codex_preparation_v2.py'),
                            '--run-id', R3_QUEUE, '--snapshot', tag], cwd=ROOT, check=True)
        subprocess.run([sys.executable, str(ROOT / 'scripts/publish_r3_boundary_checked_candidates.py'),
                        '--source-snapshot', tag, '--snapshot', tag], cwd=ROOT, check=True)


def next_split_audit(stage):
    details = stage['details']
    last_wave = details.get('through_wave', 0)
    screens = PROCESSED / 'pmc-continuation-screen'
    completed_wave = last_wave
    while (screens / f'pmc-data-screen-20261117-01-w{completed_wave + 1:03d}' / 'manifest.json').is_file():
        completed_wave += 1
    acquisition = read_worker_status(INTERIM / 'pmc-data-continuation-20261117-01/_status.json')
    acquisition_terminal = acquisition.get('status') == 'frozen_remaining_discovery_processed'
    # Re-audits replay the whole disk-backed corpus, so grow the interval with corpus size.
    step = 2 if last_wave <= 9 else max(3, last_wave // 2)
    if completed_wave == last_wave or (completed_wave - last_wave < step and not acquisition_terminal):
        return None
    target_wave = min(last_wave + step, completed_wave)
    tag = f'preparation-leakage-pmc-w{target_wave:03d}'
    frozen_base = ROOT / details['frozen_scope_manifest']['path'] if last_wave else INTERIM / AUDIT / '_manifest.json'
    source_parameters = read_worker_status(frozen_base.with_name('_inputs.json'))
    if not source_parameters:
        return None
    output = PROCESSED / 'preparation-split-exclusions' / tag / 'manifest.json'
    extra = ['--parent-audit', frozen_base.parent.name] if last_wave else []
    return Job('split-audit', ['run_preparation_audit_release.py', '--audit-run', tag,
                               '--last-wave', str(target_wave), '--pesticide-snapshot',
                               source_parameters['pesticide_snapshot'], '--pipeline-run', PIPELINE_RUN, *extra],
               INTERIM / tag / '_release-controller.lock', output)


def observe_live_worker(job):
    if job.observation is None:
        return {}
    sample = read_worker_status(job.observation)
    owner = read_worker_status(job.lock)
    try:
        if datetime.fromisoformat(sample['at']) < datetime.fromisoformat(owner['started_at']):
            return {}
    except (KeyError, TypeError, ValueError):
        return {}
    state = sample.get('status')
    if state not in ('waiting_for_disk', 'retry_wait'):
        return {}
    details = {key: sample[key] for key in ('wave', 'batch', 'free_bytes', 'frozen_reserve_bytes',
                                            'counts', 'target') if key in sample}
    return dict(status=state, observed_at=sample['at'], **details)


def supervise(job, work, pending, history):
    key = digest(job.command)
    prior = history.setdefault(key, {})
    if job.name in pending:
        started_key, child = pending[job.name]
        if child.poll() is not None:
            pending.pop(job.name)
            history[started_key]['exit_code'] = child.returncode
    leased = live_lease(job.lock) is True
    if leased or job.name in pending:
        observed = observe_live_worker(job) if leased else {}
        return {'status': 'running', 'output': str(job.output.relative_to(ROOT)) if job.output else None,
                **observed}
    if job.output and job.output.is_file():
        return {'status': 'published', 'output': str(job.output.relative_to(ROOT))}
    attempts = prior.get('attempts', 0)
    if time.time() - prior.get('started', 0) < min(900, 30 * (2 ** min(attempts, 5))):
        return {'status': 'recovering', 'attempts': attempts, 'last_exit_code': prior.get('exit_code')}
    method, *args = job.command
    with (work / ('_' + job.name + '.log')).open('ab') as log:
        child = subprocess.Popen([sys.executable, '-u', str(ROOT / 'scripts' / method), *args],
                                 cwd=ROOT, env={**os.environ, 'PYTHONPATH': str(ROOT / 'src')},
                                 stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                 start_new_session=True)
    pending[job.name] = (key, child)
    prior.update(attempts=attempts + 1, started=time.time())
    return {'status': 'started', 'pid': child.pid, 'attempts': prior['attempts']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once', action='store_true')
    parser.add_argument('--seal-r3')
    args = parser.parse_args()
    if args.seal_r3:
        if not re.fullmatch(r'r3-reviewed-auto-(?:final-)?\d+', args.seal_r3):
            parser.error('invalid R3 snapshot name')
        seal_r3(args.seal_r3)
        return
    work = PIPELINE
    history_path = work / '_supervisor-attempts.json'
    pending = {}
    with lease(work / '_whole-pipeline.lock'):
        history = json.loads(history_path.read_text()) if history_path.is_file() else {}
        while True:
            stages = None
            if (PIPELINE / '_status.json').is_file():
                stages = json.loads((PIPELINE / '_status.json').read_text())
                if stages['full_data_preparation_complete']:
                    atomic_json(work / '_supervisor-status.json', dict(at=now(), workers={},
                                full_data_preparation_complete=True, next_required_products=[]))
                    break
                by_stage = {row['id']: row for row in stages['stages']}
                cohorts = r1_review_cohorts(by_stage['existing_inventory'])
                jobs = [*active_jobs(cohorts), *release_jobs(by_stage, cohorts)]
                audit_job = next_split_audit(by_stage['global_dedup_split'])
                if audit_job:
                    jobs.append(audit_job)
                agris_reference = next((job.output for job in jobs if job.name == 'r1-agris-pmc-reference'), None)
                active_bundle = by_stage['final_bundle']['details'].get('manifest')
                active_products = read_worker_status(ROOT / active_bundle['path']).get('products', {}) if active_bundle else {}
                active_agris = active_products.get('r1', {}).get('snapshot', '').startswith('r1-agris-reviewed-')
                agris_pending = (not agris_reference.is_file()) if agris_reference else active_agris
                job = None if agris_pending else snapshot_job(by_stage, agris_reference)
                # Do not seal an intermediate baseline while its audited PMC rows are being merged.
                r1_summary = by_stage['r1_release']['details'].get('summary', {})
                r1_merge_pending = any(scheduled.name == 'r1-combined-publication' for scheduled in jobs)
                inventory_wave = by_stage['existing_inventory']['details'].get('summary', {}).get('through_pmc_wave', 0)
                r1_merge_pending |= not r1_summary.get('baseline_snapshot') and 11 <= inventory_wave < r1_summary.get(
                    'audited_through_wave', 0)
                if job and not r1_merge_pending:
                    jobs.append(job)
            else:
                jobs = list(active_jobs())
            states = {job.name: supervise(job, work, pending, history) for job in jobs}
            atomic_json(history_path, history)
            atomic_json(work / '_supervisor-status.json', dict(at=now(), workers=states,
                        full_data_preparation_complete=False,
                        next_required_products=stages['next_required_products'] if stages else None))
            if args.once:
                break
            time.sleep(30)


if __name__ == '__main__':
    main()
