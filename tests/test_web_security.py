import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from mas import web


class ApprovalSecurityTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._patch = patch.object(web, "DB", Path(self._tmp.name) / "test.sqlite3")
        self._patch.start()
        web.init()

    def tearDown(self):
        self._patch.stop()
        self._tmp.cleanup()

    def _insert_run(self, run_id, *, mode="codex_cli", status="needs_revision", verdict="conditional_pass", issues=None):
        from mas.core import code_verification_record
        code = {'language':'python','code':'print(1)'}
        code_record=code_verification_record(code,code)
        code_record.update({'status':'passed','validated_code_sha256':code_record['current_code_sha256'],'exit_code':0,'stdout':'1\\n','stderr':'','runner':'unit test restricted runner','isolation':{'network_disabled':True,'read_only_root':True,'resource_limits':{'timeout_seconds':5}}})
        value = {
            "mode": mode,
            "status": status,
            "verification": {"verdict": verdict, "issues": issues if issues is not None else ["unresolved"]},
            "structural_issues": [],
            "material":{"code_example":code},
            "code_verification": code_record,
            "approved": False,
        }
        with web.db() as connection:
            connection.execute(
                "INSERT INTO runs(id,profile,lesson,status,result,created) VALUES(?,?,?,?,?,?)",
                (run_id, "infosec", "ЛР2", status, json.dumps(value), "2026-12-23T00:00:00Z"),
            )

    def test_refuse_approval_of_unresolved_material(self):
        self._insert_run("unresolved")
        with self.assertRaises(HTTPException) as captured:
            web.decision("unresolved", web.Decision(decision="approved"))
        self.assertEqual(captured.exception.status_code, 409)

    def test_refuse_approval_of_fixture_even_if_verifier_passes(self):
        self._insert_run("fixture", mode="offline_demo_fixture", status="awaiting_human_review", verdict="pass", issues=[])
        with self.assertRaises(HTTPException) as captured:
            web.decision("fixture", web.Decision(decision="approved"))
        self.assertEqual(captured.exception.status_code, 409)

    def test_allow_explicit_human_approval_of_verified_material(self):
        self._insert_run("verified", status="awaiting_human_review", verdict="pass", issues=[])
        response = web.decision("verified", web.Decision(decision="approved", notes="Reviewed manually"))
        self.assertEqual(response["decision"], "approved")
        with web.db() as connection:
            row = connection.execute("SELECT COUNT(*) FROM versions WHERE run_id='verified'").fetchone()
        self.assertEqual(row[0], 1)

    def test_refuse_approval_until_generated_code_has_sandbox_pass(self):
        value={"mode":"codex_cli","status":"awaiting_human_review","verification":{"verdict":"pass","issues":[]},"structural_issues":[],"code_verification":{"status":"untested"}}
        with web.db() as connection:
            connection.execute("INSERT INTO runs(id,profile,lesson,status,result,created) VALUES(?,?,?,?,?,?)",("code-unchecked","infosec","ЛР2",value['status'],json.dumps(value),"2026-12-23T00:00:00Z"))
        with self.assertRaises(HTTPException) as captured:web.decision("code-unchecked",web.Decision(decision="approved"))
        self.assertEqual(captured.exception.status_code,409)

    def test_refuse_approval_when_validation_hash_is_stale(self):
        self._insert_run('stale-code',status='awaiting_human_review',verdict='pass',issues=[])
        with web.db() as connection:
            value=json.loads(connection.execute("SELECT result FROM runs WHERE id='stale-code'").fetchone()[0])
            value['material']['code_example']={'language':'python','code':'print(2)'}
            connection.execute("UPDATE runs SET result=? WHERE id='stale-code'",(json.dumps(value),))
        with self.assertRaises(HTTPException) as captured:web.decision('stale-code',web.Decision(decision='approved'))
        self.assertEqual(captured.exception.status_code,409)

    def test_expert_review_is_separate_weighted_and_requires_each_rationale(self):
        self._insert_run('expert-separate',status='needs_revision',verdict='revise')
        scores={'competencies_objectives':4,'methodology':3,'domain_fit':2,'reproducibility':4,'assessment':3,'safety_ethics':4}
        rationales={key:'Observed evidence and a concrete improvement are documented for this criterion.' for key in scores}
        body={'scores':scores,'rationales':rationales,'conclusion':'Teacher review is separate from the model verdict and remains provisional.','reviewer_role':'Преподаватель'}
        saved=web.save_expert_review('expert-separate',web.ExpertReview(**body))
        self.assertAlmostEqual(saved['weighted_score'],3.25)
        self.assertEqual(saved['weights']['methodology'],25)
        self.assertEqual(web.get_expert_review('expert-separate')['review']['reviewer_role'],'Преподаватель')
        with web.db() as connection:
            run=json.loads(connection.execute("SELECT result FROM runs WHERE id='expert-separate'").fetchone()[0])
            decisions=connection.execute("SELECT COUNT(*) FROM versions WHERE run_id='expert-separate'").fetchone()[0]
        self.assertEqual(run['status'],'needs_revision')
        self.assertEqual(decisions,0)
        rationales['safety_ethics']='short'
        with self.assertRaises(HTTPException):web.save_expert_review('expert-separate',web.ExpertReview(**body))

    def test_model_output_not_interpolated_as_html(self):
        self.assertNotIn("innerHTML", (web.ROOT/'static/app.js').read_text(encoding='utf-8'))
        self.assertIn('/static/app.js', web.HTML)
        from fastapi.testclient import TestClient
        with TestClient(web.app) as client:
            self.assertEqual(client.get('/static/app.js').status_code,200)
        script=(web.ROOT/'static/app.js').read_text(encoding='utf-8')
        self.assertIn('revise', script)
        self.assertIn('cancel', script)


if __name__ == "__main__":
    unittest.main()
