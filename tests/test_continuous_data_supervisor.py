"""Test that restarts reuse workers and choose reproducible audit boundaries."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import run_continuous_data_preparation as supervisor


class ContinuousSupervisorTests(unittest.TestCase):
    def test_reuses_running_worker_found_after_supervisor_restart(self):
        job = supervisor.active_jobs()[1]
        with patch.object(supervisor, 'live_lease', return_value=True), \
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
