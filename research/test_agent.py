import tempfile
import unittest
import os
from unittest.mock import patch
from pathlib import Path
from research.tasks import TaskStore, WorkerBusy, LeaseLost, validate_request
from research.agent import validate_report, Rejected, run_task

class TaskLifecycleTest(unittest.TestCase):
    def test_durable_claim_and_success_cannot_be_retried(self):
        with tempfile.TemporaryDirectory() as d:
            store = TaskStore(Path(d))
            task = store.create({'question': 'What changed?', 'execution': 'evidence_extract'})
            lease = store.claim(task['id'])
            self.assertEqual(TaskStore(Path(d)).get(task['id'])['state'], 'running')
            with self.assertRaises(WorkerBusy):
                store.claim(task['id'])
            store.finish(task['id'], lease, 'succeeded', report={'claims': []})
            self.assertEqual(store.retry(task['id'])['state'], 'succeeded')
            self.assertEqual(store.get(task['id'])['attempt'], 1)

    def test_expired_worker_is_interrupted_and_stale_worker_cannot_finish(self):
        with tempfile.TemporaryDirectory() as d:
            store = TaskStore(Path(d))
            task = store.create({'question': 'What changed?'})
            token = store.claim(task['id'], lease_seconds=0)
            self.assertEqual(store.get(task['id'])['state'], 'interrupted')
            self.assertEqual(store.retry(task['id'])['state'], 'queued')
            with self.assertRaises(LeaseLost):
                store.finish(task['id'], token, 'succeeded', report={})

    def test_unconfigured_model_task_has_no_fake_report(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {}, clear=True):
            store = TaskStore(Path(d))
            task = store.create({'question': 'What changed?'})
            result = run_task(store, task['id'], Path(d) / 'nonexistent.json')
            self.assertEqual(result['state'], 'needs_configuration')
            self.assertIsNone(result['report'])
            self.assertEqual(result['events'][-1]['type'], 'needs_configuration')

    def test_dates_accept_aware_iso_and_reject_unbounded_span(self):
        request = validate_request({'question': 'What changed?', 'start': '2026-11-01T00:00:00+08:00', 'end': '2026-12-05T00:00:00Z', 'mode': 'vector'})
        self.assertEqual(request['mode'], 'vector')
        for start, end in [('2026-01-01T00:00:00', '2026-12-05'), ('2020-01-01', '2026-12-05')]:
            with self.assertRaises(ValueError):
                validate_request({'question': 'x', 'start': start, 'end': end})

    def test_report_rejects_invented_number_and_quote(self):
        chunks = {'c1': {'chunk_id': 'c1', 'article_id': 'a1', 'text': 'The new model has 8 GB memory.', 'start': 40, 'body_version': 1, 'content_hash': 'abc', 'source_url': 'https://example.org/a'}}
        valid = {'title': 'Evidence', 'claims': [{'text': 'The new model has 8 GB memory.', 'verification': 'source_report', 'citations': [{'chunk_id': 'c1', 'quote': 'The new model has 8 GB memory.'}]}]}
        checked = validate_report(valid, chunks, extractive=True)
        self.assertEqual(checked['claims'][0]['citations'][0]['start_char'], 40)
        valid['claims'][0]['text'] = 'The new model has 80 GB memory.'
        with self.assertRaises(Rejected):
            validate_report(valid, chunks)
        valid['claims'][0]['text'] = 'The new model has 8 GB memory.'
        valid['claims'][0]['citations'][0]['quote'] = 'The new model is perfect.'
        with self.assertRaises(Rejected):
            validate_report(valid, chunks)

if __name__ == '__main__': unittest.main()
