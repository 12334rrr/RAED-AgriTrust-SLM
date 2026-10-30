"""Completed snapshots and live leases override historical phase snapshots."""
import json
from pathlib import Path
import tempfile
import unittest
from raed_agritrust.acquisition import lease
from raed_agritrust.dashboard.acquisition import status,live_lease
from raed_agritrust.data_pipeline.contract import file_hash


class AcquisitionObservabilityTests(unittest.TestCase):
    def test_old_context_snapshot_is_historical_after_index_advances(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp).resolve();write=self.setup_run(root,'context_ready')
            write('data/interim/fixture-run/_status.json',dict(status='context_ready',run_id='old-index',parent_contexts=12,context_chunks=15,formal_R1=0))
            write('data/manifests/new-index/consumption.json',dict(schema_version='frozen-selection-index-view-v1',index_role='consolidated_view',output_id='new-index',index_eligible_chunks=20))
            mp=root/'data/manifests/new-index/consumption.json'
            write('data/manifests/active-consolidated-index.json',dict(run_id='new-index',consumption_path=str(mp.relative_to(root)),consumption_sha256=file_hash(mp)))
            row=status(root)['runs'][0]
            self.assertFalse(row['active_release']);self.assertEqual(row['context_chunks'],15);self.assertEqual(row['formal_R1'],0)

    def test_candidate_detail_counts_do_not_become_knowledge_counts(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp).resolve();write=self.setup_run(root,'acquiring_and_parsing_publication_details')
            write('data/interim/fixture-run/_status.json',dict(status='acquiring_and_parsing_publication_details',
                expected_unique_urls=14192,verified_objects=25,parsed_records=25,parsed_abstract_records=22,
                unacquired_urls=14167,parse_review_records=3,parse_failures=0,formal_R1=0))
            row=status(root)['runs'][0]
            self.assertEqual(row['parsed_abstract_records'],22)
            self.assertEqual(row['expected_unique_urls'],14192)
            self.assertEqual(row['formal_R1'],0)
            self.assertNotIn('index_eligible_chunks',row)

    def test_audit_relations_are_not_treated_as_deleted_or_qualified_rows(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp).resolve();write=self.setup_run(root,'lexical_audit_complete')
            write('data/interim/fixture-run/_status.json',dict(status='lexical_audit_complete',
                audit_records=801220,lexical_relations=5096,potential_cross_split_components=161,
                potential_cross_split_records=748,formal_R1=0))
            row=status(root)['runs'][0]
            self.assertEqual(row['potential_cross_split_records'],748)
            self.assertEqual(row['audit_records'],801220)
            self.assertNotIn('index_eligible_chunks',row)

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

    def test_versioned_article_replacement_preserves_history_without_addition(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();write=self.setup_run(root,'normalizing')
            write('data/manifests/old-index/consumption.json',dict(schema_version='acquisition-index-release-v1',base_run='same-base',corpus_sha256='old-hash',index_eligible_chunks=12))
            new=dict(schema_version='acquisition-index-release-v2',base_run='same-base',corpus_sha256='new-hash',prior_corpus_sha256='old-hash',supersedes=['old-index'],index_eligible_chunks=20,retained_vs_prior=10,newly_indexed_vs_prior=10,removed_vs_prior=2,formal_R1=0)
            write('data/manifests/new-index/consumption.json',new)
            rows=status(root)['runs'];old=next(r for r in rows if r['name'].startswith('old-index'));current=next(r for r in rows if r['name'].startswith('new-index'))
            self.assertFalse(old['active_release']);self.assertEqual(old['superseded_by'],['new-index'])
            self.assertTrue(current['active_release']);self.assertEqual(current['index_eligible_chunks'],20)
            self.assertEqual(current['retained_vs_prior'],10);self.assertEqual(current['formal_R1'],0)
            for key,value in [('base_run','unrelated-base'),('prior_corpus_sha256','mismatch')]:
                bad={**new,key:value};write('data/manifests/new-index/consumption.json',bad)
                old=next(r for r in status(root)['runs'] if r['name'].startswith('old-index'))
                self.assertTrue(old['active_release']);self.assertNotIn('superseded_by',old)

    def test_boundary_replacement_requires_exact_frozen_prior_manifest(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp).resolve();write=self.setup_run(root,'normalizing')
            write('data/manifests/old-index/consumption.json',dict(schema_version='acquisition-index-release-v2',corpus_sha256='old-body',index_eligible_chunks=12))
            ref=dict(run_id='old-index',sha256='old-body',consumption_path='data/manifests/old-index/consumption.json',consumption_sha256=file_hash(root/'data/manifests/old-index/consumption.json'))
            new=dict(schema_version='acquisition-index-release-v2',base_run='old-index',supersedes=['old-index'],input=ref,index_eligible_chunks=10)
            write('data/manifests/new-index/consumption.json',new)
            self.assertFalse(next(r for r in status(root)['runs']if r['name'].startswith('old-index'))['active_release'])
            new['input']={**ref,'consumption_sha256':'wrong'};write('data/manifests/new-index/consumption.json',new)
            self.assertTrue(next(r for r in status(root)['runs']if r['name'].startswith('old-index'))['active_release'])

    def test_old_unified_views_are_historical_when_active_pointer_is_bound(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp).resolve();write=self.setup_run(root,'normalizing')
            for name in ('old-index','new-index'):
                write(f'data/manifests/{name}/consumption.json',dict(schema_version='consolidated-index-release-v1',index_role='consolidated_view',output_id=name,index_eligible_chunks=10))
            mp=root/'data/manifests/new-index/consumption.json'
            write('data/manifests/active-consolidated-index.json',dict(run_id='new-index',consumption_path=str(mp.relative_to(root)),consumption_sha256=file_hash(mp)))
            rows=status(root)['runs']
            self.assertFalse(next(r for r in rows if r['name'].startswith('old-index'))['active_release'])
            self.assertTrue(next(r for r in rows if r['name'].startswith('new-index'))['active_release'])
