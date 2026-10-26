from hashlib import blake2b
from itertools import combinations
import json
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

from raed_agritrust.data_pipeline.contract import file_hash
from raed_agritrust.near_duplicate_audit import (
    MASK, VERSION, band_pairs, band_value, run, signature, tokens,
)


class NearDuplicateTests(unittest.TestCase):
    def test_parallel_bit_counters_equal_independent_naive_simhash(self):
        for count in [1,2,3,4,7,8,31,32,127,128,257]:
            features = {(str(i),'soil','yield') for i in range(count)}
            hashes = [int.from_bytes(blake2b(json.dumps(f,ensure_ascii=False,separators=(',',':')).encode(),
                                           digest_size=8,person=b'raed-near-v1').digest(),'big') for f in features]
            expected = sum((1<<bit) for bit in range(64) if sum((h>>bit)&1 for h in hashes)*2>count)
            self.assertEqual(signature(features),expected)
        self.assertIsNone(signature(set()))

    def test_radius_enumeration_across_all_positions_is_once(self):
        base = 0x123456789abcdef0
        positions = [(i,) for i in range(64)] + list(combinations(range(64),2))
        rng = random.Random(57)
        positions += [tuple(rng.sample(range(64),3)) for _ in range(500)]
        for flips in positions:
            other = base
            for bit in flips:
                other ^= 1<<bit
            hits = []
            for band in range(4):
                if band_value(base,band)==band_value(other,band):
                    hits += list(band_pairs([(0,base),(1,other)],band))
            self.assertEqual(hits,[(0,1,len(flips))])
        other = base ^ 15
        self.assertFalse(any(list(band_pairs([(0,base),(1,other)],band)) for band in range(1,4)))

    def test_pair_older_than_4000_rows_remains_searchable(self):
        signatures = [int.from_bytes(blake2b(str(i).encode(),digest_size=8).digest(),'big') for i in range(5002)]
        signatures[-1] = signatures[0]
        hits = []
        for band in range(4):
            buckets = {}
            for i,value in enumerate(signatures):
                buckets.setdefault(band_value(value,band),[]).append((i,value))
            for bucket in buckets.values():
                hits.extend(band_pairs(bucket,band))
        self.assertIn((0,5001,0),hits)

    def test_family_closure_and_numeric_difference_are_audit_only(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); corpus=root/'corpus.jsonl'; manifest=root/'manifest.json'; config=root/'config.json'
            body = ' '.join('word'+chr(97+i//26)+chr(97+i%26) for i in range(180))
            rows = [dict(chunk_id='a',source_family='family-a',split_group_id='group-a',split='train',text=body+' dose 40 mg'),
                    dict(chunk_id='b',source_family='family-a',split_group_id='group-a',split='train',text='unrelated leaf content remains in its original source family'),
                    dict(chunk_id='c',source_family='family-c',split_group_id='group-c',split='test',text=body+' dose 4 mg')]
            corpus.write_text(''.join(json.dumps(row)+'\n' for row in rows))
            original=corpus.read_bytes()
            manifest.write_text(json.dumps(dict(corpus_sha256=file_hash(corpus),index_eligible_chunks=3,indexed_id_coverage=1.0)))
            cfg=dict(schema_version=VERSION,hamming_radius=3,shingle_width=3,min_features=5,jaccard_min_percent=90,
                     corpus_path='corpus.jsonl',corpus_sha256=file_hash(corpus),consumption_path='manifest.json',
                     consumption_sha256=file_hash(manifest),reserve_bytes=0)
            config.write_text(json.dumps(cfg))
            with patch('raed_agritrust.near_duplicate_audit.signature',return_value=MASK):
                result=run(root,config,'fixture-near-audit')
            self.assertEqual(result['metrics']['lexical_near_relations'],1)
            self.assertEqual(result['metrics']['relations_with_number_or_condition_difference'],1)
            self.assertEqual(result['metrics']['records_in_potential_cross_split_components'],3)
            output=root/result['artifacts'][1]['path']; members=[json.loads(s) for s in output.read_text().splitlines()]
            self.assertEqual(len({r['lexical_family_cluster_id'] for r in members}),1)
            self.assertEqual([r['original_split'] for r in members],['train','train','test'])
            self.assertEqual(corpus.read_bytes(),original)
            self.assertEqual(result['formal_R1'],0)
            with self.assertRaises(FileExistsError):
                run(root,config,'fixture-near-audit')
            corpus.write_text(corpus.read_text()+'\n')
            with self.assertRaisesRegex(ValueError,'frozen input changed'):
                run(root,config,'fixture-drift-audit')

    def test_unicode_not_erased(self):
        self.assertEqual(tokens('土壤 含水量 Wheat m²'),['土','壤','含','水','量','wheat','m²'])

    def test_short_record_is_observed_and_explicitly_outside_near_search(self):
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory);corpus=root/'corpus.jsonl';manifest=root/'manifest.json';config=root/'config.json'
            corpus.write_text(json.dumps(dict(chunk_id='short',source_family='f',split_group_id='g',split='train',text='土壤'))+'\n')
            manifest.write_text(json.dumps(dict(corpus_sha256=file_hash(corpus),index_eligible_chunks=1,indexed_id_coverage=1.0)))
            config.write_text(json.dumps(dict(schema_version=VERSION,hamming_radius=3,shingle_width=3,min_features=20,
                jaccard_min_percent=90,corpus_path='corpus.jsonl',corpus_sha256=file_hash(corpus),
                consumption_path='manifest.json',consumption_sha256=file_hash(manifest),reserve_bytes=0)))
            result=run(root,config,'fixture-short-audit')
            self.assertEqual(result['metrics']['observed_records'],1)
            self.assertEqual(result['metrics']['fingerprinted_records'],0)
            self.assertEqual(result['metrics']['short_records_not_in_near_search'],1)
            self.assertEqual(result['metrics']['unique_radius_candidates'],0)
