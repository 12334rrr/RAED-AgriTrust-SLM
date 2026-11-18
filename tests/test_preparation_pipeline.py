import tempfile
from pathlib import Path
import unittest
from raed_agritrust.preparation_pipeline import PipelineState,TASKS,worker_state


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


if __name__=='__main__':unittest.main()
