import json,sqlite3,unittest
from unittest.mock import patch
from raed_agritrust.dashboard import candidates
from raed_agritrust.data_completion import binding,dump
from raed_agritrust.topic_scope import VERSION as TOPIC_SCOPE_VERSION
from tests import test_source_integrity as integrity_fixtures


class CandidateBrowserTests(unittest.TestCase):
    def fixture(self):
        helper=integrity_fixtures.SourceIntegrityTests();self.addCleanup(helper.doCleanups);f,m,base,dest,rr,tr,ir,original,qa=helper.fixture()
        pointers=f.root/'data/manifests';pointers.mkdir(parents=True,exist_ok=True)
        for name,ref in [('active-evidence-roles.json',rr),('active-title-review.json',tr),('active-source-integrity.json',ir)]:dump(pointers/name,dict(manifest=ref))
        # The live browser is fail-closed: a frozen topic-scope release must
        # exist before any candidate (including review/engineering) is served.
        topic_dir=f.root/'topic-scope-fixture';topic_dir.mkdir(parents=True,exist_ok=True)
        flags=topic_dir/'candidate-flags.sqlite'
        with sqlite3.connect(flags) as db:
            db.execute('CREATE TABLE flags(cid TEXT,pkey TEXT,row_sha TEXT,origin INTEGER,cohort TEXT,source_path TEXT,reason TEXT)')
        dump(topic_dir/'manifest.json',dict(schema_version=TOPIC_SCOPE_VERSION,formal_R1_granted=False,
                                            outputs=[binding(f.root,flags)]))
        dump(pointers/'active-topic-scope.json',dict(manifest=binding(f.root,topic_dir/'manifest.json')))
        mock=patch.object(candidates,'_active',return_value=(dict(run_id=m['output_id']),m,base));mock.start();self.addCleanup(mock.stop)
        return f,m,dest,original,qa

    def test_default_browse_and_explicit_review_have_distinct_membership(self):
        f,m,dest,original,qa=self.fixture();default=candidates.records(f.root);self.assertEqual(default['scope_chunks'],0);self.assertEqual(default['items'],[])
        review=candidates.records(f.root,'integrity_review');self.assertEqual(review['scope_chunks'],1);self.assertEqual(review['items'][0]['chunk_id'],original[0]);self.assertFalse(review['formal_R1'])
        self.assertNotEqual(review['view_sha256'],default['view_sha256']);self.assertTrue(candidates.records(f.root,'integrity_review','wheat')['results'])
        engine=candidates.records(f.root,'engineering');self.assertGreater(engine['scope_chunks'],review['scope_chunks'])

    def test_context_cannot_bypass_scope_or_stale_revision(self):
        f,m,dest,original,qa=self.fixture();review=candidates.records(f.root,'integrity_review');ctx=candidates.context(f.root,original[0],'integrity_review',expected_view=review['view_sha256'],full=True)
        self.assertEqual(ctx['evidence_scope'],'integrity_review');self.assertEqual(ctx['context']['chunk_ids'],[original[0]])
        with self.assertRaises(ValueError):candidates.context(f.root,original[0])
        with self.assertRaises(ValueError):candidates.context(f.root,qa[0],'integrity_review')
        with self.assertRaisesRegex(ValueError,'版本已更新'):candidates.records(f.root,'integrity_review',expected_view='0'*64)

    def test_same_base_but_new_quality_manifest_invalidates_old_browse_token(self):
        f,m,dest,original,qa=self.fixture();old=candidates.records(f.root,'integrity_review');im=json.loads((dest/'integrity-manifest.json').read_text());im['review_revision']='new';dump(dest/'integrity-new.json',im);dump(f.root/'data/manifests/active-source-integrity.json',dict(manifest=binding(f.root,dest/'integrity-new.json')))
        new=candidates.records(f.root,'integrity_review');self.assertEqual(new['run_id'],old['run_id']);self.assertNotEqual(new['view_sha256'],old['view_sha256'])
        with self.assertRaisesRegex(ValueError,'版本已更新'):candidates.context(f.root,original[0],'integrity_review',expected_view=old['view_sha256'])

    def test_invalid_scope_cursor_and_changed_base_fail(self):
        f,m,dest,original,qa=self.fixture()
        for kwargs in [dict(scope='bad'),dict(after=-1),dict(limit=21),dict(expected_run='old')]:
            with self.assertRaises(ValueError):candidates.records(f.root,**kwargs)
