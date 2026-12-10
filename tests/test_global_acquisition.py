"""Downloader boundary tests use local fake responses; no network."""
import bz2
from io import BytesIO
import json
import shutil
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

from raed_agritrust.acquisition import Queue, ResourceLimit, SCHEMA, retry_after, validate_asset, lease
from raed_agritrust.data_pipeline.contract import digest


class Response(BytesIO):
    def __init__(self, body, status=200, **headers):
        super().__init__(body)
        self.status, self.headers = status, headers
    def geturl(self):
        return 'https://example.org/a'


class DownloaderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.body = bz2.compress(b'<mediawiki><page><title>Wheat</title></page></mediawiki>')
        self.spec = dict(object_id='a', source_id='wiki', url='https://example.org/a',
            path='data/raw/a.xml.bz2', expected_sha256=__import__('hashlib').sha256(self.body).hexdigest(),
            expected_bytes=len(self.body), max_bytes=4096, format='xml.bz2',
            dataset='wiki [百科原件]', rights={'download':'yes'})
        self.plan = dict(schema_version=SCHEMA, run_id='test-run', spend_cap=0,
            sources=[{'source_id':'wiki'}], objects=[self.spec], allowed_hosts=['example.org'],
            expanded_max_bytes=4096, reserve_bytes=0, timeout_seconds=1, max_requests=3,
            max_attempts=3, max_transfer_bytes=8192, min_interval_seconds=0)
        self.queue = Queue(self.root, self.plan)
        self.queue.directory.mkdir(parents=True)

    def download(self, response):
        opener = unittest.mock.Mock()
        opener.open.return_value = response
        return self.queue.download(self.spec, opener, 8192), opener

    def test_dry_run_zero_network_and_no_files(self):
        with patch('urllib.request.urlopen', side_effect=AssertionError('network')):
            before = list(self.root.rglob('*'))
            self.assertEqual(self.queue.dry_run()['network_requests'], 0)
            self.assertEqual(list(self.root.rglob('*')), before)

    def test_atomic_success_and_file_metadata_registration(self):
        result, _ = self.download(Response(self.body, **{'Content-Length':str(len(self.body)), 'ETag':'"v1"'}))
        self.assertEqual(result['bytes'], len(self.body))
        self.assertFalse((self.root/'data/raw/a.xml.bz2.part').exists())
        manifest = json.loads((self.root/'data/manifests/dashboard-raw-extensions.json').read_text())
        self.assertEqual(manifest['files'][0]['adapter'], 'file_asset')

    def test_content_length_above_fixed_size_never_writes(self):
        with self.assertRaisesRegex(ValueError, "upstream byte count mismatch"):
            self.download(Response(self.body + b"x", **{"Content-Length": str(len(self.body) + 1)}))
        self.assertFalse((self.root / self.spec["path"]).exists())
        self.assertFalse((self.root / (self.spec["path"] + ".part")).exists())

    def test_disk_reserve_refuses_before_network(self):
        self.plan["reserve_bytes"] = shutil.disk_usage(self.root).free + 1
        opener = unittest.mock.Mock()
        with self.assertRaisesRegex(ResourceLimit, "disk reserve boundary"):
            self.queue.download(self.spec, opener, 8192)
        opener.open.assert_not_called()
        self.assertFalse((self.root / self.spec["path"]).exists())

    def test_source_forbidden_remains_unpublished(self):
        refused = urllib.error.HTTPError(self.spec["url"], 403, "Forbidden", {}, None)
        with patch("urllib.request.build_opener") as build:
            build.return_value.open.side_effect = refused
            result = self.queue.run()
        self.assertEqual(result["objects"][0]["state"], "blocked_access")
        self.assertEqual(result["verified_objects"], 0)
        self.assertFalse((self.root / self.spec["path"]).exists())

    def test_dashboard_redownloads_corrupt_target_after_cached_success(self):
        self.plan["dashboard_snapshot"] = True
        self.spec["dashboard_version"] = "frozen"
        target = self.root / self.spec["path"]
        target.parent.mkdir(parents=True)
        target.write_bytes(b"x" * len(self.body))
        db = self.queue.connect()
        db.execute("UPDATE object SET state='downloaded_verified',bytes=?,sha256=?",
                   (len(self.body), self.spec["expected_sha256"]))
        db.commit()
        db.close()
        db = self.queue.connect()
        self.assertEqual(db.execute("SELECT state FROM object").fetchone()[0], "retry_wait")
        db.close()
        result, _ = self.download(Response(self.body))
        self.assertEqual(target.read_bytes(), self.body)
        self.assertEqual(result["sha256"], self.spec["expected_sha256"])
        self.assertTrue(list((self.root / "data/interim/pipeline-download-ui/quarantine").rglob(target.name)))

    def test_complete_owned_partial_validates_without_range_416(self):
        part=self.root/(self.spec['path']+'.part');part.parent.mkdir(parents=True)
        part.write_bytes(self.body)
        (self.queue.directory/('_partial-'+digest(self.spec)+'.json')).write_text(json.dumps({'spec_sha256':digest(self.spec),'etag':'"v1"'}))
        opener=unittest.mock.Mock()
        result=self.queue.download(self.spec,opener,8192)
        self.assertEqual(result['transferred'],0)
        opener.open.assert_not_called()

    def test_complete_md5_bound_partial_with_unknown_length_needs_no_network(self):
        self.spec.update(expected_bytes=None,expected_sha256=None,
            expected_md5=__import__('hashlib').md5(self.body).hexdigest())
        part=self.root/(self.spec['path']+'.part');part.parent.mkdir(parents=True);part.write_bytes(self.body)
        (self.queue.directory/('_partial-'+digest(self.spec)+'.json')).write_text(json.dumps({'spec_sha256':digest(self.spec),'etag':'"v1"'}))
        opener=unittest.mock.Mock()
        result=self.queue.download(self.spec,opener,8192)
        self.assertEqual(result['transferred'],0)
        opener.open.assert_not_called()

    def test_rate_limit_persists_full_delay_and_next_source_continues(self):
        from copy import deepcopy
        second=deepcopy(self.spec);second.update(object_id='b',source_id='second',path='data/raw/b.xml.bz2')
        self.plan['sources'].append({'source_id':'second'});self.plan['objects'].append(second)
        opener=unittest.mock.Mock()
        opener.open.side_effect=[urllib.error.HTTPError(self.spec['url'],429,'limited',{'Retry-After':'86400'},None),Response(self.body)]
        with patch('urllib.request.build_opener',return_value=opener):
            result=self.queue.run()
        rows={r['id']:r for r in result['objects']}
        self.assertEqual(rows['a']['state'],'retry_wait')
        self.assertGreater(rows['a']['next_retry'],__import__('time').time()+86000)
        self.assertEqual(rows['b']['state'],'downloaded_verified')
        self.assertEqual(result['requests'],2)

    def test_verified_but_deleted_file_is_reset_for_redownload(self):
        db=self.queue.connect()
        db.execute("UPDATE object SET state='downloaded_verified',bytes=?,sha256=? WHERE id='a'",
                   (len(self.body),self.spec['expected_sha256']))
        db.commit();db.close()
        db=self.queue.connect()
        row=db.execute("SELECT state,attempts,bytes,sha256 FROM object WHERE id='a'").fetchone()
        self.assertEqual(row['state'],'retry_wait')
        self.assertEqual(row['attempts'],0)
        self.assertIsNone(row['bytes'])
        db.close()

    def test_transient_tls_timeout_is_retried_in_same_run(self):
        import types
        opener=unittest.mock.Mock()
        opener.open.side_effect=[urllib.error.URLError('_ssl.c:1015: The handshake operation timed out'),
                                 Response(self.body)]
        clock=types.SimpleNamespace(now=__import__('time').time())
        def fake_sleep(seconds):
            clock.now += max(0.0, seconds) + 1
        fake_time=types.SimpleNamespace(time=lambda: clock.now, sleep=fake_sleep,
                                        monotonic=__import__('time').monotonic)
        with patch('urllib.request.build_opener',return_value=opener), \
             patch('raed_agritrust.acquisition.time',fake_time):
            result=self.queue.run()
        rows={r['id']:r for r in result['objects']}
        self.assertEqual(rows['a']['state'],'downloaded_verified')
        self.assertEqual(result['status'],'snapshot_complete')
        self.assertEqual(opener.open.call_count,2)

    def test_long_server_backoff_is_not_waited_in_same_run(self):
        opener=unittest.mock.Mock()
        opener.open.side_effect=urllib.error.HTTPError(self.spec['url'],429,'limited',
                                                       {'Retry-After':'86400'},None)
        with patch('urllib.request.build_opener',return_value=opener), \
             patch('raed_agritrust.acquisition.time.sleep') as sleep:
            result=self.queue.run()
        rows={r['id']:r for r in result['objects']}
        self.assertEqual(rows['a']['state'],'retry_wait')
        self.assertGreater(rows['a']['next_retry'],__import__('time').time()+86000)
        self.assertFalse(any(c.args and c.args[0] > 60 for c in sleep.call_args_list))

    def test_md5_mismatch_refuses_publication(self):
        self.spec['expected_md5']='0'*32
        with self.assertRaisesRegex(ValueError,'MD5'):
            self.download(Response(self.body))

    def test_dashboard_writer_contention_retries_without_redownloading(self):
        with patch('raed_agritrust.acquisition.register_batch',side_effect=[FileExistsError('busy'),{}]) as register, \
                patch('raed_agritrust.acquisition.time.sleep'):
            result,opener=self.download(Response(self.body))
        self.assertEqual(register.call_count,2)
        self.assertEqual(opener.open.call_count,1)
        self.assertEqual(result['bytes'],len(self.body))

    def test_bad_hash_never_publishes(self):
        self.spec['expected_sha256'] = '0'*64
        with self.assertRaisesRegex(ValueError, 'SHA256'):
            self.download(Response(self.body))
        self.assertFalse((self.root/self.spec['path']).exists())

    def test_worker_records_non_http_failure_and_remains_resumable(self):
        self.spec['expected_sha256']='0'*64
        opener=unittest.mock.Mock();opener.open.return_value=Response(self.body)
        with patch('urllib.request.build_opener',return_value=opener):
            result=self.queue.run()
        self.assertEqual(result['objects'][0]['state'],'retry_wait')
        self.assertIn('SHA256 mismatch',result['objects'][0]['error'])
        self.assertEqual(result['requests'],1)

    def test_html_fake_pdf(self):
        self.spec.update(format='pdf', expected_sha256=None, expected_bytes=None)
        with self.assertRaisesRegex(ValueError, 'HTML'):
            self.download(Response(b'<html>captcha</html>', **{'Content-Type':'text/html'}))

    def test_text_response_must_be_plain_utf8_without_nul(self):
        path=self.root/'body.txt'
        for body in (b'<html>captcha</html>',b'a\x00b',b'\xff'):
            path.write_bytes(body)
            with self.assertRaises(ValueError):validate_asset(path,{'format':'utf8-text'},8192)
        path.write_bytes('wheat 小麦'.encode())
        self.assertEqual(len(validate_asset(path,{'format':'utf8-text'},8192)),64)

    def test_range_ignored_restarts_instead_of_appending(self):
        part = self.root / (self.spec['path']+'.part')
        part.parent.mkdir(parents=True)
        part.write_bytes(self.body[:10])
        (self.queue.directory/('_partial-'+digest(self.spec)+'.json')).write_text(json.dumps({'spec_sha256':digest(self.spec),'etag':'"v1"'}))
        result,_ = self.download(Response(self.body, ETag='"v2"'))
        self.assertEqual((self.root/self.spec['path']).read_bytes(), self.body)

    def test_range_wrong_or_changed_version_refused(self):
        part = self.root / (self.spec['path']+'.part')
        part.parent.mkdir(parents=True)
        part.write_bytes(self.body[:10])
        (self.queue.directory/('_partial-'+digest(self.spec)+'.json')).write_text(json.dumps({'spec_sha256':digest(self.spec),'etag':'"v1"'}))
        with self.assertRaisesRegex(ValueError, 'ETag'):
            self.download(Response(self.body[10:], status=206, **{'Content-Range':f'bytes 10-{len(self.body)-1}/{len(self.body)}', 'ETag':'"v2"'}))

    def test_long_retry_after_and_date(self):
        self.assertEqual(retry_after('86400',100),86500)
        self.assertEqual(retry_after('Thu, 01 Jan 1970 01:00:00 GMT',100),3600)

    def test_lock_and_plan_binding(self):
        with lease(self.queue.directory/'_lock'):
            with self.assertRaisesRegex(ValueError, 'running'):
                with lease(self.queue.directory/'_lock'):
                    pass
        self.queue.connect().close()
        self.plan['max_requests'] += 1
        with self.assertRaisesRegex(ValueError, 'plan changed'):
            self.queue.connect()

    def test_xml_entities_and_expansion_budget(self):
        path = self.root/'bad.xml.bz2'
        path.write_bytes(bz2.compress(b'<!DOCTYPE a [<!ENTITY e "x">]><a>&e;</a>'))
        spec = dict(format='xml.bz2')
        with self.assertRaisesRegex(ValueError,'unsafe'):
            validate_asset(path,spec,10000)
        path.write_bytes(self.body)
        with self.assertRaisesRegex(ValueError,'budget'):
            validate_asset(path,spec,1)

    def test_rights_unknown_does_not_execute(self):
        self.spec['rights']['download'] = 'unknown'
        with patch('urllib.request.build_opener') as opener:
            result = self.queue.run()
        self.assertEqual(result['verified_objects'],0)
        self.assertEqual(result['objects'][0]['state'],'rights_unknown')
        opener.return_value.open.assert_not_called()


if __name__ == '__main__':
    unittest.main()
