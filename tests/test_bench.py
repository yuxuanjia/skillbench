import json
from collections import Counter
from unittest import TestCase
from unittest.mock import patch

import bench


class Cases(TestCase):
    def test_coverage(self):
        items = bench.suite()
        self.assertEqual(len({r['id'] for r in items}), 68)
        for lang in ('en', 'zh'):
            labels = Counter(r['answer'] for r in items if r['task']=='route' and r['lang']==lang)
            self.assertEqual(labels.pop('none'), 3)
            self.assertEqual(labels, dict.fromkeys(bench.CARDS, 1))

    def test_blind(self):
        for r in bench.challenge()['requests']:
            self.assertEqual(set(r), {'task', 'id', 'query'})

    def test_grading(self):
        self.assertTrue(bench.grade('yes',' YES\n'))
        self.assertTrue(bench.grade('2.5','2.50'))
        for value in ['2.51','nan','infinity','2.5 m/s','2,5']:
            self.assertFalse(bench.grade('2.5',value))

    def test_insufficient_output_is_an_error(self):
        run = bench.evaluate('incomplete', 'recorded', predictions={})
        self.assertEqual(run['metrics']['route']['errors'],56)
        self.assertEqual(run['metrics']['check']['accuracy'],0)
        self.assertIsNone(run['metrics']['route']['cost_usd'])
        with self.assertRaises(ValueError):
            bench.evaluate('wrong','recorded', predictions={'x':'mock'})

    def test_route_pairing(self):
        a,b = [bench.evaluate(m,m) for m in ('overlap','tfidf')]
        delta = bench.compare(a,b)
        self.assertEqual(delta['paired'],56)
        self.assertEqual(len(delta['fixed'])-len(delta['regressed']),
                         b['metrics']['route']['correct']-a['metrics']['route']['correct'])
        with self.assertRaises(ValueError):
            bench.compare(a,dict(b,suite='changed'))

    def test_replay(self):
        predictions = json.loads((bench.DATA/'responses.json').read_text())
        run = bench.evaluate('sample','recorded',predictions=predictions)
        self.assertEqual(set(predictions),{r['id'] for r in run['rows']})
        self.assertIsNone(run['metrics']['route']['p95_ms'])
        self.assertIsNone(run['metrics']['check']['tokens'])

    @patch('http.client.HTTPConnection')
    def test_adapter(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status=200
        response.read.return_value=b'{"choices":[{"message":{"content":" yes "}}]}'
        self.assertEqual(bench.call_local(8080,'test',{'query':'sample','task':'check'}),('yes',{}))
        payload=json.loads(connection.return_value.request.call_args.args[2])
        self.assertEqual(payload['messages'][1]['content'],'check\nsample')
        response.status=302
        with self.assertRaises(ValueError):
            bench.call_local(8080,'test',{'query':'sample','task':'check'})

    @patch('bench.call_local')
    def test_rates(self, call):
        call.return_value=('none',dict(total_tokens=12,prompt_tokens=10,completion_tokens=2))
        run=bench.evaluate('mock','mock',port=8000,prices=[1.0,5.0])
        self.assertEqual(run['metrics']['route']['tokens'],56*12)
        self.assertAlmostEqual(run['metrics']['check']['cost_usd'],12*20/1e6)
        self.assertEqual(run['metrics']['route']['correct'],6)

    @patch('bench.call_local',side_effect=TimeoutError())
    def test_failed_calls_count(self, _):
        run=bench.evaluate('mock','mock',port=8000)
        self.assertEqual(run['metrics']['route']['errors'],56)
        self.assertEqual(run['metrics']['check']['correct'],0)
