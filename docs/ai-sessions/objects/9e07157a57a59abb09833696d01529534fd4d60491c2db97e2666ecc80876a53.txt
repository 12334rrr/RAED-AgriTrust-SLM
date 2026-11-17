import json
from datetime import datetime,timezone
from pathlib import Path
import tempfile
import unittest

from raed_agritrust.codex_recovery import archive_failed_attempts,recovery_delay


class RecoveryTests(unittest.TestCase):
    def test_only_canonical_failed_receipts_are_archived_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);name='a'*24+'-review'
            (root/(name+'.receipt.json')).write_text(json.dumps(dict(status='failed')))
            (root/(name+'.request.json')).write_text('{}')
            historical=root/(name+'.attempt-old.receipt.json')
            historical.write_text(json.dumps(dict(status='failed')))
            succeeded=root/('b'*24+'-generate.receipt.json')
            succeeded.write_text(json.dumps(dict(status='succeeded')))
            moved=archive_failed_attempts(root)
            self.assertEqual(len(moved),2)
            self.assertTrue(historical.exists())
            self.assertTrue(succeeded.exists())
            self.assertEqual(archive_failed_attempts(root),[])
            for item in moved:self.assertLess(len(Path(item['retained']).name.encode()),256)

    def test_waits_until_announced_reset(self):
        reason='You have hit your usage limit; try again at 4:42 PM.'
        delay=recovery_delay(reason,'2026-11-17T06:19:13+00:00',
                             datetime(2026,11,17,7,0,tzinfo=timezone.utc),3)
        self.assertEqual(delay,6150)

    def test_elapsed_reset_allows_resume(self):
        delay=recovery_delay('usage limit; try again at 4:42 PM.',
             '2026-11-17T06:19:13+00:00',datetime(2026,11,17,9,0,tzinfo=timezone.utc),1)
        self.assertEqual(delay,0)

    def test_network_backoff_is_bounded(self):
        for attempt in (1,3,100):
            delay=recovery_delay('Codex request timed out','',datetime.now(timezone.utc),attempt)
            self.assertGreaterEqual(delay,60)
            self.assertLessEqual(delay,1800)


if __name__=='__main__':unittest.main()
