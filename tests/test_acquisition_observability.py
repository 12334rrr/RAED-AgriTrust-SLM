"""Completed snapshots and live leases override historical phase snapshots."""
import json
from pathlib import Path
import tempfile
import unittest
from raed_agritrust.acquisition import lease
from raed_agritrust.dashboard.acquisition import status,live_lease


class AcquisitionObservabilityTests(unittest.TestCase):
    def setup_run(self,root,phase):
        def write(path,data):
            p=root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(data))
        write('data/manifests/catalog.json',{'sources':[]})
        write('data/manifests/acquisition-runs.json',{'source_catalog':'data/manifests/catalog.json','runs':[{'name':'fixture','status_ref':'data/interim/fixture-run/_status.json'}]})
        write('data/interim/fixture-run/_status.json',{'status':phase,'at':'old','formal_R1':0})
        return write

    def test_completion_marker_does_not_turn_candidate_counts_into_r1(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();write=self.setup_run(root,'normalizing')
            self.assertEqual(status(root)['runs'][0]['status'],'normalizing')
            write('data/processed/full-unification/fixture-run/COMPLETED',{'scope':'selected_primary_inputs'})
            write('docs/research/full-unification/fixture-run/reviewed-summary.json',{'counts':{'canonical_unique_records':3831509,'candidate_unique_chunks':1045022}})
            write('data/processed/full-unification/fixture-run/run_manifest.json',{'finished_at':'completed-at'})
            result=status(root)['runs'][0]
            self.assertEqual(result['status'],'normalization_completed')
            self.assertEqual(result['observed_status'],'normalizing')
            self.assertEqual(result['candidate_unique_chunks'],1045022)
            self.assertEqual(result['formal_R1'],0)
            self.assertEqual(result['at'],'completed-at')

    def test_stale_lock_file_is_not_a_live_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();write=self.setup_run(root,'waiting_for_completed_normalization')
            path=root/'data/interim/fixture-run/_worker.lock';path.write_text('{"pid":1}')
            if live_lease(path) is None:self.skipTest('POSIX lease observation unavailable')
            self.assertFalse(live_lease(path))
            self.assertEqual(status(root)['runs'][0]['status'],'waiting_for_completed_normalization')
            with lease(path):
                self.assertTrue(live_lease(path))
                self.assertEqual(status(root)['runs'][0]['status'],'release_in_progress')
                self.assertNotIn('index_eligible_chunks',status(root)['runs'][0])
            self.assertFalse(live_lease(path))

    def test_completed_wave_is_visible_without_a_manual_registry_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();write=self.setup_run(root,'normalizing')
            write('data/manifests/new-wave-index/consumption.json',{'schema_version':'acquisition-index-release-v1','status':'partial_ready','index_eligible_chunks':12,'formal_R1':0})
            rows=status(root)['runs']
            self.assertEqual(len(rows),2)
            self.assertEqual(rows[1]['index_eligible_chunks'],12)
            self.assertEqual(rows[1]['formal_R1'],0)

    def test_published_consumption_replaces_same_run_interim_without_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();write=self.setup_run(root,'waiting_for_completed_normalization')
            write('data/manifests/acquisition-runs.json',{'source_catalog':'data/manifests/catalog.json','runs':[{'name':'Known release','status_ref':'data/interim/known-index/_status.json'}]})
            write('data/interim/known-index/_status.json',{'status':'waiting_for_completed_normalization'})
            write('data/manifests/known-index/consumption.json',{'schema_version':'acquisition-index-release-v1','status':'partial_ready','index_eligible_chunks':12,'formal_R1':0})
            rows=status(root)['runs']
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['name'],'Known release')
            self.assertEqual(rows[0]['status'],'partial_ready')
            self.assertEqual(rows[0]['index_eligible_chunks'],12)
