import tempfile
import time
import json
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from mas import web
from mas.demo import demo_provider


class DurableJobTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = patch.object(web, 'DB', Path(self.tmp.name) / 'jobs.sqlite3')
        self.patch.start()
        web.init()
        self.client = TestClient(web.app)

    def tearDown(self):
        self.client.close()
        self.patch.stop()
        self.tmp.cleanup()

    def test_demo_job_persists_progress_and_fixture_cannot_be_approved(self):
        self.assertEqual(self.client.get('/').status_code, 200)
        self.assertEqual(self.client.get('/api/module').status_code, 200)
        items=self.client.get('/api/deliverables').json()
        sample=next(x for x in items if x['id']=='synthetic_sample')
        self.assertEqual(self.client.get(sample['material']).status_code,200)
        self.assertEqual(self.client.get(sample['docx']).headers['content-type'],'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
        self.client.post('/api/profiles', json={'name':'job-smoke','domain':'demo','constraints':[]}).raise_for_status()
        created=self.client.post('/api/runs',json={'profile':'job-smoke','lesson_id':'SYN-LR1','mode':'demo'})
        self.assertEqual(created.status_code,200)
        job_id=created.json()['job_id']
        state=None
        for _ in range(100):
            state=self.client.get('/api/jobs/'+job_id).json()
            if state['result'] or state['status'] in ('failed','cancelled'):break
            time.sleep(.03)
        self.assertIsNotNone(state['result'])
        self.assertEqual(state['progress'],100)
        self.assertEqual(state['result']['mode'],'offline_demo_fixture')
        self.assertGreaterEqual(len(state['result']['trace']),6)
        self.assertGreaterEqual(len(state['partial_trace']),6)
        approval=self.client.post('/api/runs/'+job_id+'/decision',json={'decision':'approved'})
        self.assertEqual(approval.status_code,409)

    def test_cancel_unknown_job_is_404(self):
        self.assertEqual(self.client.post('/api/jobs/missing/cancel').status_code,404)

    def test_queued_cancel_is_persistent_and_prevents_start(self):
        now='2026-12-23T00:00:00Z'
        with web.db() as c:c.execute('INSERT INTO jobs(id,profile,lesson,mode,status,stage,progress,request_json,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?)',('queued-cancel','cancel-smoke','ЛР2','demo','queued','queued',0,'{}',now,now))
        response=self.client.post('/api/jobs/queued-cancel/cancel')
        self.assertEqual(response.status_code,200)
        state=self.client.get('/api/jobs/queued-cancel').json()
        self.assertEqual(state['status'],'cancelled')
        self.assertEqual(state['cancel_requested'],1)

    def test_startup_recovers_interrupted_stage_from_saved_events(self):
        request={'profile':'recover','lesson_id':'ЛР2','constraints':[],'evidence':[]}
        with web.db() as c:
            c.execute('INSERT INTO jobs(id,profile,lesson,mode,status,stage,progress,request_json,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?)',('interrupted','recover','ЛР2','codex','running','developer',35,json.dumps(request),'2026-12-23T00:00:00Z','2026-12-23T00:00:00Z'))
            c.execute('INSERT INTO events(run_id,role,payload,created) VALUES(?,?,?,?)',('interrupted','researcher',json.dumps({'output':{'evidence_ids':['E1'],'findings':['saved'],'uncertainties':[]}}),'2026-12-23T00:00:01Z'))
        web.init()
        state=self.client.get('/api/jobs/interrupted').json()
        self.assertEqual(state['status'],'failed')
        self.assertEqual(state['result']['trace'][-1]['role'],'developer')
        self.assertIn('restart',state['result']['trace'][-1]['error'].lower())

    def test_cancel_during_completed_provider_call_checkpoints_then_resumes_after_restart(self):
        started=threading.Event();release=threading.Event()
        class SlowProvider:
            mode='codex_cli'
            def __call__(self,role,instruction,data):
                if role=='researcher':
                    started.set();release.wait(3)
                return demo_provider(role,instruction,data)
        with patch.object(web,'CodexCLIProvider',return_value=SlowProvider()):
            created=self.client.post('/api/runs',json={'profile':'Информационная безопасность · синтетический пример','lesson_id':'SYN-LR1','mode':'codex'})
            self.assertEqual(created.status_code,200)
            job_id=created.json()['job_id']
            self.assertTrue(started.wait(2))
            self.client.post(f'/api/jobs/{job_id}/cancel').raise_for_status()
            release.set()
            state=None
            for _ in range(100):
                state=self.client.get(f'/api/jobs/{job_id}').json()
                if state['status']=='cancelled':break
                time.sleep(.02)
        self.assertEqual(state['status'],'cancelled')
        self.assertTrue(state['resumable'])
        roles=[entry['role'] for entry in state['result']['trace']]
        self.assertEqual(roles[:2],['researcher','methodist'])
        self.assertIn('findings',state['result']['trace'][0]['output'])
        self.assertTrue(state['result']['trace'][1]['error'])
        web.init()  # process-restart boundary; checkpoint is SQLite-backed
        demo_provider.mode='codex_cli'
        with patch.object(web,'CodexCLIProvider',return_value=demo_provider):
            resumed=self.client.post(f'/api/jobs/{job_id}/resume')
            self.assertEqual(resumed.status_code,200)
            for _ in range(100):
                state=self.client.get(f'/api/jobs/{job_id}').json()
                if state['result'] and state['status']!='queued' and state['status']!='running':break
                time.sleep(.02)
        self.assertEqual(state['status'],'awaiting_human_review')
        self.assertEqual(state['result']['trace'][0]['role'],'researcher')
        self.assertEqual(state['result']['trace'][0]['output']['findings'],['Использованы только локальные искусственные данные из паспорта набора.'])


if __name__ == '__main__':
    unittest.main()
