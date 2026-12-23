import unittest
from mas.core import ROOT,load_json,validate_baseline,adapt,active_baseline

class Fixture:
    mode='mock_test'
    def __init__(self, bad=False): self.bad=bad
    def __call__(self, role, instruction, data):
        result={'evidence_ids':[x['id'] for x in data['context']['evidence']],'competence_ids':data['context']['pair']['competencies']}
        if role=='researcher': result.update(findings=['fixture'],uncertainties=[])
        if role=='methodist': result.update(outcomes=['fixture'],plan=['fixture'])
        if role in ('developer','reviser'):
            result.update({'title':'fixture','goal':'fixture','tasks':['fixture'],'methodology':{'steps':['fixture']},'data':{'path':'data/lab2/demo.csv'},'code_example':{'language':'python','code':'print(1)'},'expected_results':['fixture'],'questions':['fixture'],'rubric':{'criteria':['fixture']},'safety':['synthetic data only'],'revision_notes':['reviewed'],'evidence_ids':[x['id'] for x in data['context']['evidence']]})
            result['competencies']=data['context']['pair']['competencies']
            if self.bad: result.update(competencies=['КЗ1'],evidence_ids=['fake'])
        if role=='critic': result.update(issues=[],strengths=[])
        if role=='verifier': result.update(verdict='pass',issues=[],checks=[])
        return result

class Tests(unittest.TestCase):
    def setUp(self): self.base=active_baseline();self.req=load_json(ROOT/'data/sample_request.json')
    def test_baseline(self): validate_baseline(self.base)
    def test_hours(self):
        self.base['hours']['contact']=44
        with self.assertRaises(ValueError): validate_baseline(self.base)
    def test_workflow(self):
        result=adapt(self.base,self.req,Fixture()); self.assertEqual(result['status'],'awaiting_human_review'); self.assertFalse(result['approved']);self.assertGreaterEqual(len(result['trace']),6)
    def test_reject(self):
        result=adapt(self.base,self.req,Fixture(True)); self.assertEqual(result['status'],'needs_revision'); self.assertGreaterEqual(len(result['structural_issues']),2)
    def test_resume_from_first_failed_role(self):
        calls=[]
        def fail_methodist(role,instruction,data):
            calls.append(role)
            if role=='methodist':raise RuntimeError('temporary outage')
            return {'evidence_ids':[x['id'] for x in data['context']['evidence']],'findings':['known'],'uncertainties':[]}
        failed=adapt(self.base,self.req,fail_methodist)
        self.assertEqual(failed['status'],'failed')
        before=len(calls)
        resumed=adapt(self.base,self.req,Fixture(),resume_trace=failed['trace'])
        self.assertEqual(resumed['status'],'awaiting_human_review')
        self.assertEqual(calls[:before],['researcher','methodist','methodist'])
    def test_saved_revision_rechecks_competencies_evidence_and_full_structure(self):
        from mas.core import revise_saved
        def needs_fix(role,instruction,data):
            value=Fixture(True)(role,instruction,data)
            if role=='verifier':value.update(verdict='revise',issues=['competency mismatch'])
            return value
        initial=adapt(self.base,self.req,needs_fix)
        self.assertEqual(initial['status'],'needs_revision')
        revised=revise_saved(initial,self.req,Fixture(),max_rounds=1)
        self.assertEqual(revised['status'],'awaiting_human_review')
        self.assertEqual(revised['structural_issues'],[])
        self.assertEqual(revised['code_verification']['status'],'untested')
    def test_duplicate_sources(self):
        self.req['evidence']*=2
        with self.assertRaises(ValueError): adapt(self.base,self.req,Fixture())
    def test_domain_switch_preserves_competency_contract(self):
        from mas.demo import request_for_profile,demo_provider
        expected=list(self.base['pairs'][0]['competencies'])
        results=[]
        for profile in ('Информационная безопасность · синтетический пример','Машиностроение · синтетический образец'):
            request=request_for_profile(profile);request['profile']=profile;request['lesson_id']=self.base['pairs'][0]['practice_id']
            results.append(adapt(self.base,request,demo_provider))
        self.assertEqual(results[0]['material']['competencies'],expected)
        self.assertEqual(results[1]['material']['competencies'],expected)
        self.assertIn('machinery_sample',results[1]['material']['data'][0])
    def test_code_validation_is_bound_to_exact_original_and_current_hash(self):
        from mas.core import code_verification_record,code_fingerprint,deterministic_code_edit,code_verification_matches
        original={'language':'python','code':'print(1)'};current={'language':'python','code':'print(2)'}
        record=code_verification_record(original,current)
        self.assertNotEqual(record['original_code_sha256'],record['current_code_sha256'])
        self.assertIsNone(record['validated_code_sha256'])
        edit=deterministic_code_edit(original,current,'maintainer','Fix the dataset path from the published sample passport.',stdout='path updated',exit_code=0)
        self.assertEqual(edit['before_sha256'],code_fingerprint(original))
        self.assertEqual(edit['after_sha256'],code_fingerprint(current))
        self.assertEqual(edit['author'],'maintainer')
        record['deterministic_edits']=[edit]
        result={'material':{'code_example':current},'code_verification':record}
        self.assertFalse(code_verification_matches(result))
        record.update({'status':'passed','validated_code_sha256':record['current_code_sha256'],'exit_code':0,'runner':'restricted runner','isolation':{'network_disabled':True,'read_only_root':True,'resource_limits':{'timeout_seconds':5}}})
        self.assertTrue(code_verification_matches(result))
        result['material']['code_example']={'language':'python','code':'print(3)'}
        self.assertFalse(code_verification_matches(result))
