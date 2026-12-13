"""Real isolated unittest subprocesses; other pipeline inputs are SYNTHETIC.

No live provider, production identity, baseline publication or human approval.
"""
from copy import deepcopy
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from jsonschema import Draft202012Validator, ValidationError

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))


class ComplianceExecution(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(prefix='axiom-compliance-SYNTHETIC-')
        self.addCleanup(self.temporary.cleanup);self.root=Path(self.temporary.name)
        (self.root/'scripts').mkdir();(self.root/'tests').mkdir()
        script=self.root/'scripts/generate_governance_compliance_result.py'
        shutil.copyfile(ROOT/'scripts/generate_governance_compliance_result.py',script)
        spec=importlib.util.spec_from_file_location('SYNTHETIC_compliance',script)
        self.module=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.module)
        self.validator=Draft202012Validator(json.loads((ROOT/'schemas/governance-compliance-result.schema.json').read_text()))

    def fixture(self,kind):
        p=self.root/'tests/test_fixture.py'
        if kind=='empty':p.unlink(missing_ok=True);return
        body={'pass':'self.assertTrue(True)','fail':'self.assertTrue(False)',
              'skip':"self.skipTest('SYNTHETIC unavailable dependency')",
              'abort':"__import__('os').kill(__import__('os').getpid(), __import__('signal').SIGTERM)"}[kind]
        p.write_text('import unittest\nclass Fixture(unittest.TestCase):\n def test_fixture(self):\n  '+body+'\n')

    def envelope(self,record,status='fail'):
        return {'schema_version':'2.0.0','governance_repo':'SYNTHETIC-governance',
            'target_repo':'SYNTHETIC-target','timestamp':'2026-12-13T00:00:00Z','status':status,
            'checks':[{'check_id':'SYNTHETIC','description':'Synthetic integration input','status':'pass'}],
            'execution':{'validator':{'status':'pass','command':'SYNTHETIC validator'},
                         'opa_check':{'status':'pass','command':'SYNTHETIC OPA'},'unit_tests':record}}

    def test_explicit_skip_never_invokes_tests_and_is_not_pass(self):
        with patch.object(self.module,'run',side_effect=AssertionError('must not execute')):
            record=self.module.unit_test_execution(True)
        self.assertEqual(record['status'],'skipped');self.assertFalse(record['executed'])
        self.assertIsNone(record['exit_code']);self.assertIsNone(record['summary'])
        self.validator.validate(self.envelope(record))

    def test_actual_success_has_nonempty_observed_summary(self):
        self.fixture('pass');record=self.module.unit_test_execution(False)
        self.assertEqual(record['status'],'pass');self.assertTrue(record['executed'])
        self.assertEqual(record['exit_code'],0);self.assertEqual(record['summary']['tests'],1)
        self.assertEqual(record['summary']['skipped'],0)
        self.validator.validate(self.envelope(record,'pass'))

    def test_actual_failure_keeps_exit_and_failure_counts(self):
        self.fixture('fail');record=self.module.unit_test_execution(False)
        self.assertEqual(record['status'],'fail');self.assertEqual(record['exit_code'],1)
        self.assertEqual(record['summary']['failures'],1)
        self.validator.validate(self.envelope(record))

    def test_owned_unit_process_abort_keeps_signal_and_unknown_summary(self):
        self.fixture('abort');record=self.module.unit_test_execution(False)
        self.assertEqual(record['status'],'fail');self.assertEqual(record['exit_code'],-15)
        self.assertTrue(record['executed']);self.assertIsNone(record['summary'])
        self.validator.validate(self.envelope(record))

    def test_actual_empty_or_skipped_suite_cannot_pass(self):
        for kind,reason in [('empty','unit_tests_no_cases'),('skip','unit_tests_incomplete')]:
            with self.subTest(kind=kind):
                self.fixture(kind);record=self.module.unit_test_execution(False)
                self.assertIn(record['status'],('fail','incomplete'))
                if record['exit_code']==0:
                    self.assertEqual(record['status'],'incomplete');self.assertEqual(record['reason'],reason)
                else:
                    # Newer unittest CLIs return nonzero for empty discovery.
                    self.assertEqual(kind,'empty');self.assertEqual(record['summary']['tests'],0)
                    self.assertEqual(record['status'],'fail')
                self.validator.validate(self.envelope(record))

    def test_stdout_or_invalid_summary_cannot_claim_execution_pass(self):
        good='Ran 1 test in 0.1s\n\nOK\n'
        for stderr in ('',good+'SYNTHETIC trailing text\n',
                       'Ran 1 test in 0.1s\n\nOK (skipped=-1)\n',
                       'Ran 1 test in 0.1s\n\nOK (skipped=0, skipped=0)\n'):
            with self.subTest(stderr=stderr),patch.object(self.module,'run',return_value=subprocess.CompletedProcess([],0,good,stderr)):
                record=self.module.unit_test_execution(False)
                self.assertEqual(record['status'],'incomplete');self.assertIsNone(record['summary'])

    def test_summary_is_bounded_and_inconsistent_success_is_refused(self):
        cases=[('Ran 1 test in 0.1s\n\nFAILED (errors=1)\n','fail'),
               ('Ran 0 tests in 0.1s\n\nOK\n','incomplete'),
               ('Ran 1 test in 0.1s\n\nOK (expected failures=1)\n','incomplete'),
               ('SYNTHETIC PRIVATE '+('X'*100000)+'\nRan 1 test in 0.1s\n\nOK\n','pass')]
        for stderr,status in cases:
            with self.subTest(status=status),patch.object(self.module,'run',return_value=subprocess.CompletedProcess([],0,'',stderr)):
                record=self.module.unit_test_execution(False);self.assertEqual(record['status'],status)
                self.assertNotIn('SYNTHETIC PRIVATE',json.dumps(record));self.assertLess(len(json.dumps(record)),1024)

    def test_only_complete_actual_unit_execution_can_make_whole_report_pass(self):
        original=self.module.run
        def partial_run(argv,*args,**kwargs):
            if any(str(arg).endswith('check_repo_governance_integration.py') for arg in argv):
                payload={'status':'pass','checks':[{'check_id':'SYNTHETIC','description':'Synthetic integration input','status':'pass'}]}
                code=23 if integration=='failed' else 0
                if integration=='empty':payload['checks']=[]
                if integration=='contradictory':payload['status']='fail'
                if integration=='invalid-row':payload['checks']=[{'status':'pass'}]
                if integration=='duplicate':payload['checks']*=2
                raw='SYNTHETIC invalid scanner response' if integration=='malformed' else json.dumps(payload)
                return subprocess.CompletedProcess(argv,code,raw,'SYNTHETIC private scanner diagnostic')
            return original(argv,*args,**kwargs)
        control={'summary':{'total_controls':1,'pass':1,'fail':0,'not_tested':0,'not_applicable':0,
                            'applicable_controls':1,'tested_controls':1},
                 'controls':[{'control_id':'SYNTHETIC','level':'L1','verification_method':'fixture',
                              'status':'pass','message':'SYNTHETIC input, not a real assessment'}]}
        cases=[('pass',False,0,'valid'),('pass',True,1,'valid'),('empty',False,1,'valid'),
               ('skip',False,1,'valid'),('fail',False,1,'valid'),('abort',False,1,'valid')]
        cases.extend(('pass',False,1,mode) for mode in ('failed','empty','malformed','contradictory','invalid-row','duplicate'))
        for kind,skip,expected,integration in cases:
            with self.subTest(kind=kind,skip=skip,integration=integration):
                self.fixture(kind);output=self.root/'result.json'
                argv=['generate','--target-repo',str(self.root),'--output-file',str(output)]+(['--skip-unit-tests'] if skip else [])
                with patch.object(sys,'argv',argv),patch.object(self.module,'run',side_effect=partial_run),\
                     patch.object(self.module,'command_status',return_value=('pass','SYNTHETIC')) ,\
                     patch.object(self.module,'evaluate_policy',return_value={'status':'pass','deny_count':0}),\
                     patch.object(self.module,'generate_control_evaluation_report',return_value=control),\
                     patch.object(self.module,'render_control_evaluation_markdown',return_value='SYNTHETIC'),\
                     contextlib.redirect_stdout(io.StringIO()):
                    code=self.module.main()
                self.assertEqual(code,expected)
                payload=json.loads(output.read_text());self.validator.validate(payload)
                self.assertEqual(payload['schema_version'],'2.0.0')
                self.assertEqual(payload['status'],'pass' if expected==0 else 'fail')
                self.assertNotIn('SYNTHETIC private scanner diagnostic',json.dumps(payload))
                if integration!='valid':
                    self.assertTrue(any(row['check_id']=='governance_integration_execution' and row['status']=='fail' for row in payload['checks']))

    def test_new_schema_rejects_false_pass_and_legacy_use_of_new_statuses(self):
        record=self.module.unit_test_execution(True)
        with self.assertRaises(ValidationError):self.validator.validate(self.envelope(record,'pass'))
        old=self.envelope(record);old['schema_version']='1.0.0'
        with self.assertRaises(ValidationError):self.validator.validate(old)
        self.fixture('pass');good=self.envelope(self.module.unit_test_execution(False),'pass')
        for version in ('1.1.0','2.1.0','3.0.0','unknown'):
            bad=deepcopy(good);bad['schema_version']=version
            with self.subTest(version=version),self.assertRaises(ValidationError):self.validator.validate(bad)
        bad=deepcopy(good);bad.pop('execution')
        with self.assertRaises(ValidationError):self.validator.validate(bad)
        bad=deepcopy(good);bad['checks']=[]
        with self.assertRaises(ValidationError):self.validator.validate(bad)
        for change in ({'executed':False},{'exit_code':2},{'summary':None}):
            bad=deepcopy(good);bad['execution']['unit_tests'].update(change)
            with self.assertRaises(ValidationError):self.validator.validate(bad)
        bad=deepcopy(good);bad['execution']['unit_tests']['summary']['tests']=0
        with self.assertRaises(ValidationError):self.validator.validate(bad)
        bad=deepcopy(good);bad['execution']['unit_tests']['summary']['skipped']=1
        with self.assertRaises(ValidationError):self.validator.validate(bad)

    def test_existing_historical_artifacts_still_validate(self):
        for name in ('docs/examples/governance-compliance-result.example.json',
                     'docs/examples/governance-compliance-result.extended.example.json',
                     'generated/governance-compliance-result.json',
                     'docs/examples/governance-compliance-result.skipped.example.json'):
            with self.subTest(path=name):self.validator.validate(json.loads((ROOT/name).read_text()))
        legacy=json.loads((ROOT/'docs/examples/governance-compliance-result.example.json').read_text())
        legacy['execution']={'unit_tests':{'status':'pass','command':'SYNTHETIC legacy metadata',
                                         'executed':'opaque extra field in the historical contract'}}
        self.validator.validate(legacy)
