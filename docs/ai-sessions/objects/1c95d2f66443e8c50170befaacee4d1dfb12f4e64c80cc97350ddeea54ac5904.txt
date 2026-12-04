"""Test that restarts reuse workers and choose reproducible audit boundaries."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import run_continuous_data_preparation as supervisor
from publish_r1_pmc_multiqueue import queue_ranges
from raed_agritrust.data_completion import binding


class ContinuousSupervisorTests(unittest.TestCase):
    def test_new_pmc_queue_triggers_merge_and_preserves_earlier_queue(self):
        first, second = (supervisor.pmc_review_dir(*row[2:]).name for row in supervisor.R1_PMC_QUEUES)
        summary = dict(baseline_snapshot='baseline-run', inventory_snapshot='inventory-run', audited_through_wave=16,
                       queue_model_positive_inputs={first: 59})
        stages = {
            'r1_release': {'details': {'manifest': {'path': 'references/frozen-run/manifest.json'}, 'summary': summary}},
            'existing_inventory': {'details': {'manifest': {'path': 'inventory/inventory-run/manifest.json'},
                                               'summary': {'through_pmc_wave': 16}}},
        }
        counts = {first: 71, second: 0}

        def status(path):
            return {'counts': {'model_supported_pending_global_audit': counts[path.parent.name]}}

        with patch.object(supervisor, 'read_worker_status', side_effect=status):
            self.assertIsNone(supervisor.r1_merge_job(stages))
            counts[second] = 6
            job = supervisor.r1_merge_job(stages)
            self.assertEqual(job.command[-4:], ['--queue', first, '--queue', second])
            self.assertEqual(job.output.name, '_published.json')
            summary['queue_model_positive_inputs'][second] = 6
            self.assertIsNone(supervisor.r1_merge_job(stages))

    def test_merge_refuses_overlapping_or_unaudited_pmc_queues(self):
        with self.assertRaisesRegex(ValueError, 'overlap'):
            queue_ranges(['r1-pmc-review-w001-w011', 'r1-pmc-review-w011-w016'], 16)
        with self.assertRaisesRegex(ValueError, 'frozen audit'):
            queue_ranges(['r1-pmc-review-w012-w017'], 16)

    def test_review_intervals_remain_disjoint_after_new_audits_and_restart(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            processed, pipeline = root / 'processed', root / 'pipeline'
            pipeline.mkdir()

            def inventory(wave):
                path = processed / 'r1-source-inventory' / f'preparation-leakage-pmc-w{wave:03d}' / 'manifest.json'
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('{}')
                return {'details': {'manifest': binding(root, path), 'summary': {'through_pmc_wave': wave}}}

            with patch.multiple(supervisor, ROOT=root, PROCESSED=processed, PIPELINE=pipeline):
                first = supervisor.r1_review_cohorts(inventory(24))
                self.assertEqual(first[-1][2:], (17, 24))
                self.assertEqual(supervisor.r1_review_cohorts(inventory(20)), first)
                second = supervisor.r1_review_cohorts(inventory(36))
                self.assertEqual(second[:-1], first)
                self.assertEqual(second[-1][2:], (25, 36))
                self.assertEqual(supervisor.r1_review_cohorts(inventory(36)), second)

    def test_reuses_running_worker_found_after_supervisor_restart(self):
        job = supervisor.active_jobs()[1]
        with patch.object(supervisor, 'live_lease', return_value=True), \
                patch.object(supervisor, 'read_worker_status', return_value={}), \
                patch.object(supervisor.subprocess, 'Popen') as start:
            result = supervisor.supervise(job, supervisor.PIPELINE, {}, {})
        self.assertEqual(result['status'], 'running')
        start.assert_not_called()

    def test_restart_preserves_retry_delay(self):
        job = supervisor.Job('fixture', ['fixture.py'], Path('worker.lock'))
        key = supervisor.digest(job.command)
        history = {key: {'attempts': 1, 'started': 1000, 'exit_code': 1}}
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            with patch.object(supervisor, 'live_lease', return_value=False), \
                    patch.object(supervisor.subprocess, 'Popen') as start, \
                    patch.object(supervisor.time, 'time', side_effect=[1059, 1061, 1061]):
                self.assertEqual(supervisor.supervise(job, work, {}, history)['status'], 'recovering')
                start.assert_not_called()
                self.assertEqual(supervisor.supervise(job, work, {}, history)['status'], 'started')
                start.assert_called_once()
        self.assertEqual(history[key]['attempts'], 2)

    def test_audit_skips_gaps_and_keeps_the_same_target_as_more_waves_arrive(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            interim = root / 'interim'
            processed = root / 'processed'
            prior = interim / 'earlier-audit/_inputs.json'
            prior.parent.mkdir(parents=True)
            prior.write_text(json.dumps({'pesticide_snapshot': 'frozen-notices'}))
            stage = {'details': {'through_wave': 9, 'frozen_scope_manifest': {
                'path': 'interim/earlier-audit/_manifest.json'}}}

            def screen(wave):
                manifest = (processed / 'pmc-continuation-screen' /
                            f'pmc-data-screen-20261117-01-w{wave:03d}' / 'manifest.json')
                manifest.parent.mkdir(parents=True)
                manifest.touch()

            with patch.multiple(supervisor, ROOT=root, PROCESSED=processed, INTERIM=interim):
                screen(11)
                self.assertIsNone(supervisor.next_split_audit(stage))
                screen(10)
                expected = supervisor.next_split_audit(stage)
                self.assertIn('preparation-leakage-pmc-w011', expected.command)
                screen(12)
                self.assertEqual(supervisor.next_split_audit(stage), expected)
