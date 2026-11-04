"""Rebinding a fabricated summary cannot replace a readiness evidence replay."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from raed_agritrust.data_completion import binding,dump
from raed_agritrust.data_readiness import verify,VERSION


class ReadinessReplayTests(unittest.TestCase):
    def test_summary_tamper_rejected_after_outer_ref_rebound(self):
        with tempfile.TemporaryDirectory()as d:
            root=Path(d);actual=dict(status='in_progress',formal_data_completion=False,R1=dict(qualified=0))
            dump(root/'report.json',actual)
            m=dict(schema_version=VERSION,inputs=[],r1_manifest=dict(path='r1'),reference_manifest=dict(path='reference'),report=binding(root,root/'report.json'))
            dump(root/'manifest.json',m)
            with patch('raed_agritrust.data_readiness.inspect',return_value=actual):
                self.assertEqual(verify(root,root/'manifest.json'),actual)
                dump(root/'report.json',dict(status='passed',formal_data_completion=True,R1=dict(qualified=1000000)))
                m['report']=binding(root,root/'report.json');dump(root/'manifest.json',m)
                with self.assertRaisesRegex(ValueError,'actual evidence'):verify(root,root/'manifest.json')


if __name__=='__main__':unittest.main()
