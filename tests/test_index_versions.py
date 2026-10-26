import json
from pathlib import Path
import tempfile
import unittest
from raed_agritrust.auto_release.index_versions import replacement
from raed_agritrust.data_pipeline.contract import file_hash


class IndexVersionTests(unittest.TestCase):
    def setup(self,root):
        def write(rel,value):
            p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(value));return p
        old=write('data/processed/old/corpus.jsonl',{'old':True});new=write('data/processed/new/corpus.jsonl',{'new':True})
        m=write('data/manifests/new/consumption.json',dict(output_id='new-index',supersedes=['old-release'],prior_corpus_sha256=file_hash(old),corpus_sha256=file_hash(new)))
        write('data/processed/new/index/manifest.json',{'corpus_sha256':file_hash(new)})
        ref=dict(output_id='new-index',consumption_path=str(m.relative_to(root)),consumption_sha256=file_hash(m),prior_corpus_path=str(old.relative_to(root)),prior_corpus_sha256=file_hash(old),corpus_path=str(new.relative_to(root)),index_path='data/processed/new/index')
        reg=write('data/manifests/active-index-versions.json',dict(schema_version='active-index-versions-v1',replacements={'old-release':ref}));return old,new,m,reg

    def test_only_configured_verified_replacement_is_selected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();self.assertIsNone(replacement(root,'old-release'));self.setup(root)
            self.assertEqual(replacement(root,'old-release')['output_id'],'new-index');self.assertIsNone(replacement(root,'other-release'))

    def test_changed_corpus_or_lineage_is_not_silently_served(self):
        for target in ('corpus','manifest','lineage','index'):
            with self.subTest(target=target),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp).resolve();old,new,m,reg=self.setup(root)
                if target=='corpus':new.write_text('changed')
                elif target=='manifest':m.write_text('{}')
                elif target=='lineage':
                    data=json.loads(m.read_text());data['supersedes']=['unrelated'];m.write_text(json.dumps(data));r=json.loads(reg.read_text());r['replacements']['old-release']['consumption_sha256']=file_hash(m);reg.write_text(json.dumps(r))
                else:(root/'data/processed/new/index/manifest.json').write_text(json.dumps({'corpus_sha256':'mismatch'}))
                with self.assertRaises(ValueError):replacement(root,'old-release')

    def test_scope_recheck_blocks_old_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();_,_,_,reg=self.setup(root);r=json.loads(reg.read_text());r['replacements']['old-release']['blocked_pending_scope_recheck']=True;reg.write_text(json.dumps(r))
            with self.assertRaisesRegex(ValueError,'legacy fallback disabled'):replacement(root,'old-release')

    def test_two_step_lineage_requires_each_previous_corpus_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();old,new,m,reg=self.setup(root);r=json.loads(reg.read_text());ref=r['replacements']['old-release'];first=dict(ref)
            final=root/'data/processed/final.jsonl';final.write_text('final')
            last=root/'data/manifests/final.json';last.write_text(json.dumps(dict(output_id='final-index',supersedes=['new-index'],prior_corpus_sha256=file_hash(new),corpus_sha256=file_hash(final))))
            idx=root/'data/processed/final-index';idx.mkdir();(idx/'manifest.json').write_text(json.dumps({'corpus_sha256':file_hash(final)}))
            link=dict(output_id='final-index',consumption_path=str(last.relative_to(root)),consumption_sha256=file_hash(last))
            ref.update(link,corpus_path=str(final.relative_to(root)),index_path=str(idx.relative_to(root)),lineage=[first,link]);reg.write_text(json.dumps(r))
            self.assertEqual(replacement(root,'old-release')['output_id'],'final-index')
            ref['lineage'][0]['consumption_sha256']='bad';reg.write_text(json.dumps(r))
            with self.assertRaisesRegex(ValueError,'manifest changed'):replacement(root,'old-release')
