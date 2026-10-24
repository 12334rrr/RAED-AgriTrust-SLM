import json
import tempfile
import unittest
import urllib.error
from raed_agritrust.pmc_discovery import Discovery,split_dates


class DiscoveryTests(unittest.TestCase):
    def config(self):return dict(query='wheat[Title/Abstract]',scope='test',date_partitions=[['2020-01-01','2020-01-02']],max_requests_per_run=10)

    def test_subdivision_deduplication_and_zero_network_resume(self):
        with tempfile.TemporaryDirectory() as temp:
            bodies=iter([{'count':'10001','idlist':[]},{'count':'2','idlist':['1','2']},{'count':'2','idlist':['2','3']}])
            run=Discovery(temp,self.config(),fetch=lambda term:json.dumps({'esearchresult':next(bodies)}).encode())
            result=run.run();self.assertEqual(result['selected_unique_ids'],3)
            self.assertEqual(len(result['partitions']),2)
            resumed=Discovery(temp,self.config(),fetch=lambda term:(_ for _ in ()).throw(AssertionError('network')))
            self.assertEqual(resumed.run()['network_requests_total'],3)

    def test_rate_limit_stops_subsequent_uncached_requests(self):
        with tempfile.TemporaryDirectory() as temp:
            config=self.config();config['date_partitions'].append(['2021-01-01','2021-12-31'])
            def limited(term):raise urllib.error.HTTPError('https://eutils.ncbi.nlm.nih.gov/',429,'limit',{'Retry-After':'86400'},None)
            result=Discovery(temp,config,fetch=limited).run()
            self.assertEqual(result['network_requests_total'],1);self.assertEqual(result['status'],'partial')

    def test_date_boundaries_are_disjoint(self):
        self.assertEqual(split_dates('2020-02-28','2020-03-01'),(('2020-02-28','2020-02-29'),('2020-03-01','2020-03-01')))
        self.assertIsNone(split_dates('2020-01-01','2020-01-01'))


if __name__=='__main__':unittest.main()
