import json
import sys
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from raed_agritrust.acquisition import lease
from raed_agritrust.preparation_pipeline import PipelineState,TASKS,worker_state

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import run_continuous_data_preparation as controller
from run_continuous_data_preparation import Job, supervise


class ContinuousPipelineTests(unittest.TestCase):
    def test_all_existing_workers_finished_cannot_complete_whole_goal(self):
        with tempfile.TemporaryDirectory()as d:
            s=PipelineState(Path(d)/'state.sqlite')
            for sid,_,_,kind in TASKS:
                if kind=='worker':s.set(sid,'worker_batch_finished',{'terminal':True})
            report=s.snapshot()
            self.assertFalse(report['full_data_preparation_complete'])
            self.assertIn('r1_semantics',report['next_required_products'])
            self.assertIn('final_bundle',report['next_required_products']);s.close()

    def test_restart_preserves_status_and_does_not_duplicate_events(self):
        with tempfile.TemporaryDirectory()as d:
            p=Path(d)/'state.sqlite';s=PipelineState(p)
            s.set('r3_generation','running',{'count':10});s.close();s=PipelineState(p)
            s.set('r3_generation','running',{'count':10})
            self.assertEqual(s.db.execute('SELECT count(*) FROM events').fetchone()[0],1)
            self.assertEqual(next(r for r in s.snapshot()['stages']if r['id']=='r3_generation')['state'],'running');s.close()

    def test_quota_and_dead_process_are_distinct(self):
        self.assertEqual(worker_state(True,False,'retry_wait'),'waiting_quota')
        self.assertEqual(worker_state(False,False,'running'),'not_running')
        self.assertEqual(worker_state(False,True,'source_queue_processed'),'worker_batch_finished')

    def test_live_report_uses_only_status_from_current_lease(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            lock, report = work / 'worker.lock', work / 'status.json'
            job = Job('acquisition', ['worker.py'], lock, observation=report)
            sample = {'at': '2000-01-01T00:00:00+00:00', 'status': 'waiting_for_disk',
                      'wave': 25, 'free_bytes': 123, 'error_details': 'internal diagnostics'}
            with lease(lock):
                report.write_text(json.dumps(sample))
                self.assertEqual(supervise(job, work, {}, {})['status'], 'running')
                sample['at'] = json.loads(lock.read_text())['started_at']
                report.write_text(json.dumps(sample))
                state = supervise(job, work, {}, {})
            self.assertEqual(state['status'], 'waiting_for_disk')
            self.assertEqual(state['wave'], 25)
            self.assertFalse('error_details' in state)

    def test_r2_followup_only_schedules_after_audit_advances_and_gaps_are_frozen(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            parent = controller.R2_FOCUSED
            pool = work / 'retrieval-outside-pool' / parent
            pool.mkdir(parents=True)
            (pool / 'report.json').write_text(json.dumps({'through_wave': 11}))
            gaps = work / 'r2-source-gaps' / parent
            gaps.mkdir(parents=True)
            audit = {'path': 'data/interim/preparation-leakage-pmc-w024/_manifest.json'}
            with patch.object(controller, 'PROCESSED', work), patch.object(controller, 'INTERIM', work):
                self.assertIsNone(controller.later_r2_job(parent, gaps, audit, 24))
                (gaps / 'manifest.json').write_text('{}')
                self.assertIsNone(controller.later_r2_job(parent, gaps, audit, 11))
                job = controller.later_r2_job(parent, gaps, audit, 24)
                self.assertEqual(job.output, work / 'r2-preparation-leakage-pmc-w024/_registered.json')
                self.assertIn(parent, job.command)


if __name__=='__main__':unittest.main()
