"""Native assessment and real local authoring locks/journals; synthetic inputs.

Each child imports unchanged production modules from an isolated source copy.
No production helper is mocked, and no real normative approval is created.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
OPA = Path(os.environ.get('AXIOM_RUNTIME_TEST_OPA', str(ROOT / '.venv-validation/bin/opa')))
PREFIX = '''
import json, os, sys
from pathlib import Path
root = Path(sys.argv[1])
sys.path[:0] = [str(root/'scripts'), sys.argv[2]]
from lib.axiom_runtime import assessments as service
from lib.axiom_runtime.contracts import RuntimeFault, JobCancelled
from lib.requirement_publication import Publication
import test_axiom_runtime_assessments as fixture
opa = Path(os.environ['AXIOM_RUNTIME_TEST_OPA'])
value = fixture.bundle()
state = root/'.local/requirement-lifecycle'
def prepare(**kwargs):
    return service.prepare_assessment(value, fixture.REPOSITORY, opa=opa, **kwargs)
def assess(**kwargs):
    return service.assess(value, fixture.REPOSITORY, opa=opa, **kwargs)
def refused(call, code):
    try: call()
    except RuntimeFault as error:
        assert error.code == code, (error.code, code)
    else: raise AssertionError('authoring state was accepted')
'''


@unittest.skipUnless(OPA.is_file(), 'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
class AssessmentPublicationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='axiom-native-publication-')
        self.addCleanup(temporary.cleanup)
        self.source = Path(temporary.name) / 'source'
        self.source.mkdir()
        for name in ('scripts', 'schemas', 'model', 'policies', 'architecture', 'releases', 'config', 'services'):
            shutil.copytree(ROOT / name, self.source / name,
                            ignore=shutil.ignore_patterns('__pycache__', 'node_modules', '.DS_Store'))
        shutil.copytree(ROOT / 'docs/governance', self.source / 'docs/governance',
                        ignore=shutil.ignore_patterns('__pycache__', 'node_modules', '.DS_Store'))
        for name in ('requirements-validation.lock',):
            shutil.copy2(ROOT / name, self.source / name)

    def child(self, body, *, expected=0):
        result = subprocess.run([sys.executable, '-B', '-c', PREFIX + body,
            str(self.source), str(ROOT / 'tests/axiom_runtime')],
            env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'AXIOM_RUNTIME_TEST_OPA': str(OPA)},
            capture_output=True, text=True, timeout=90)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def test_clean_native_worker_and_preparation_create_no_authoring_state(self):
        self.child('''
binding = prepare()
assert binding['selected_item_count'] == 46
import test_axiom_runtime_domain_report_jobs as jobs
f = jobs.GeneralReportFixture(methodName='runTest')
try:
    f.setUp()
    job = f.create_parent(profile='repository-model')
    result = job['result']['evaluation']
    assert result['summary']['total_controls'] == 46
    assert result['execution'] == 'complete'
    assert result['governance_acceptance'] is False
finally: f.doCleanups()
assert not state.exists()
''')

    def test_actual_writer_blocks_preparation_and_execution_for_both_domains(self):
        self.child('''
with Publication(root):
    for domain in ('devsecops', 'architecture'):
        value = fixture.bundle(domain)
        refused(prepare, 'assessment_authoring_writer_active')
        refused(assess, 'assessment_authoring_writer_active')
assert not (state/'publication.json').exists()
''')

    def test_writer_after_preparation_fails_actual_queued_assessment_job(self):
        self.child('''
import base64
import test_axiom_runtime_domain_report_jobs as jobs
f = jobs.GeneralReportFixture(methodName='runTest')
try:
    f.setUp()
    original = f.run_job('intake_evidence', {
        'content_base64': base64.b64encode(json.dumps(value).encode()).decode(),
        'metadata': {'origin': 'SYNTHETIC authoring isolation fixture'}})
    queued = f.enqueue('assess_evidence', {'evidence_id': original['result']['id']})
    with Publication(root):
        completed = f.app.jobs.run_one(f.app.handlers, worker_id='SYNTHETIC-publication-worker')
    assert completed['id'] == queued['id']
    assert completed['state'] == 'failed', completed
    assert completed['error'] == 'assessment_authoring_writer_active', completed['error']
finally: f.doCleanups()
''')

    def test_real_prepared_journal_blocks_until_actual_recovery(self):
        self.child('''
path = root/'policies/opa/branch_protection.rego'
with Publication(root) as writer:
    before = writer._image(path)
    after = (before[0] + b'\\n# SYNTHETIC interrupted authoring fixture\\n', before[1])
    writer._save({'version': 1, 'state': 'prepared', 'entries': [
        {'path': str(path.relative_to(root)), 'before': writer._encode(before), 'after': writer._encode(after)}]})
    writer._replace(path, after)
assert path.read_bytes() == after[0]
journal = (state/'publication.json').read_bytes()
refused(prepare, 'assessment_authoring_incomplete')
refused(assess, 'assessment_authoring_incomplete')
assert (state/'publication.json').read_bytes() == journal
assert path.read_bytes() == after[0]
with Publication(root) as writer:
    assert writer.recover() == 'rolled_back'
assert path.read_bytes() == before[0]
assert assess()['evaluation']['execution'] == 'complete'
''')

    def test_first_authoring_state_appearing_during_prepare_or_execution_refuses(self):
        for operation, first in (('prepare', 1), ('assess', 2)):
            with self.subTest(operation=operation):
                # The cancellation port is real; it introduces state without
                # replacing source/OPA helpers or altering assessment bytes.
                self.child(f'''
calls = 0
def observe():
    global calls
    calls += 1
    if calls == {first}:
        with Publication(root): pass
    return False
refused(lambda: {operation}(cancelled=observe), 'assessment_authoring_state_changed')
assert calls >= {first}
''')
                shutil.rmtree(self.source / '.local')

    def test_first_appearing_dangling_state_symlink_fails_closed(self):
        self.child('''
def observe():
    if not state.is_symlink():
        state.parent.mkdir()
        state.symlink_to(root/'SYNTHETIC-missing-state', target_is_directory=True)
    return False
refused(lambda: prepare(cancelled=observe), 'assessment_authoring_state_invalid')
assert state.is_symlink()
''')

    def test_shared_guard_covers_all_execution_and_is_read_only(self):
        self.child('''
with Publication(root): pass
before = {p.name: p.read_bytes() for p in state.iterdir()}
calls = 0
blocked = 0
def observe():
    global calls, blocked
    calls += 1
    if calls > 1:
        try:
            with Publication(root): pass
        except BlockingIOError: blocked += 1
        else: raise AssertionError('native evaluation released its read guard')
    return False
assert assess(cancelled=observe)['evaluation']['execution'] == 'complete'
assert blocked > 2
assert {p.name: p.read_bytes() for p in state.iterdir()} == before
with Publication(root): pass
''')

    def test_cancellation_releases_the_real_shared_lock(self):
        self.child('''
with Publication(root): pass
calls = 0
def cancel():
    global calls
    calls += 1
    return calls > 1
try: assess(cancelled=cancel)
except JobCancelled as error: assert error.cleanup_confirmed
else: raise AssertionError('cancellation ignored')
with Publication(root): pass
''')

    def test_invalid_authoring_state_refuses_without_repair(self):
        self.child('''
with Publication(root): pass
lock = state/'lock'
lock.chmod(0o644)
refused(prepare, 'assessment_authoring_state_invalid')
refused(assess, 'assessment_authoring_state_invalid')
assert lock.stat().st_mode & 0o777 == 0o644
lock.chmod(0o600)
state.chmod(0o755)
refused(prepare, 'assessment_authoring_state_invalid')
state.chmod(0o700)
old = state.with_name('SYNTHETIC-renamed-state')
state.rename(old)
state.symlink_to(old, target_is_directory=True)
refused(prepare, 'assessment_authoring_state_invalid')
assert state.is_symlink()
''')

    def test_released_profile_is_unchanged_by_working_tree_writer_or_journal(self):
        self.child('''
value = fixture.bundle(profile='released-l1')
before = prepare()
assert not state.exists()
with Publication(root) as writer:
    writer._save({'version': 1, 'state': 'prepared', 'entries': []})
    after = prepare()
    result = assess(expected_binding=before)['evaluation']
    assert before == after
    assert result['binding']['baseline']['id'] == 'l1-baseline-v1.1.3'
    assert result['summary']['pass'] == 16
    assert result['summary']['total_controls'] == 16
assert (state/'publication.json').exists()
''')
