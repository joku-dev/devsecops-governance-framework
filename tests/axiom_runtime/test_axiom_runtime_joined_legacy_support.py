"""Actual legacy signature + hash-transitive producer support receiving.

Only an isolated copied source receives the transparently generated test root.
The operational source, registry, protected models and original raw V1 groups
remain unchanged. The real family/SQL/manual/signed-restore chain is executed.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import stat
import math
import io
from contextlib import redirect_stdout
from copy import deepcopy
from unittest.mock import patch

from test_axiom_runtime_assurance_proofs import fixture_source

ROOT = Path(__file__).resolve().parents[2]


class DiagnosticRecorder:
    """Opt-in own SYN test evidence, never runtime/authority configuration."""
    PROFILE = 'private-joined-test-diagnostics-v1'
    MAX_LOG = 128 * 1024
    MAX_PROCESS_OUTPUT = 1024 * 1024

    def __init__(self, path):
        self.path = Path(path)
        parent = self.path.parent.lstat()
        if (not self.path.is_absolute() or not stat.S_ISDIR(parent.st_mode)
                or parent.st_uid != os.geteuid() or stat.S_IMODE(parent.st_mode) != 0o700
                or self.path.exists() or self.path.is_symlink()):
            raise RuntimeError('private_fresh_test_diagnostic_directory_required')
        self.path.mkdir(mode=0o700)
        self.save('PROFILE.json', json.dumps({'profile': self.PROFILE, 'synthetic': True}).encode())
        self.started = time.monotonic()

    @classmethod
    def from_environment(cls):
        selected = os.environ.get('AXIOM_JOINED_DIAGNOSTIC_OUTPUT')
        return cls(selected) if selected else None

    def save(self, name, raw):
        if (type(name) is not str or Path(name).name != name or name in ('.', '..')
                or type(raw) is not bytes):
            raise RuntimeError('test_diagnostic_filename_or_bytes_invalid')
        with (self.path / name).open('xb') as handle:
            handle.write(raw)
        (self.path / name).chmod(0o600)

    def phase(self, stage, **facts):
        if (type(stage) is not str or len(stage) > 128
                or set(facts) - {'id', 'kind', 'count', 'seconds', 'files', 'jobs'}):
            raise RuntimeError('test_diagnostic_phase_invalid')
        for value in facts.values():
            if not (type(value) is str and len(value) <= 256 or type(value) is int
                    or type(value) is float and math.isfinite(value)):
                raise RuntimeError('test_diagnostic_phase_invalid')
        row = {'stage': stage, 'elapsed_seconds': time.monotonic() - self.started, **facts}
        raw = (json.dumps(row, allow_nan=False, separators=(',', ':')) + '\n').encode()
        if len(raw) > 4096:
            raise RuntimeError('test_diagnostic_phase_invalid')
        path = self.path / 'phases.jsonl'
        if not path.exists() or path.stat().st_size + len(raw) <= self.MAX_LOG:
            with path.open('ab') as handle:
                handle.write(raw)
            path.chmod(0o600)
        print('ACTUAL_JOINED_PHASE ' + raw.decode().strip(), flush=True)


def retained_timeout_output(error):
    """Called after subprocess.run has killed/waited its own timed-out child."""
    rows = {}
    for name in ('stdout', 'stderr'):
        raw = getattr(error, name, None) or b''
        if type(raw) is str:
            raw = raw.encode()
        if type(raw) is not bytes:
            raise RuntimeError('test_timeout_output_type_invalid')
        rows[name] = raw[-DiagnosticRecorder.MAX_PROCESS_OUTPUT:]
        if raw:
            print('ACTUAL_JOINED_TIMEOUT_' + name.upper() + '\n'
                  + rows[name].decode('utf-8', errors='replace'), flush=True)
    selected = os.environ.get('AXIOM_JOINED_DIAGNOSTIC_OUTPUT')
    if selected:
        directory = Path(selected)
        info = directory.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) != 0o700
                or json.loads((directory / 'PROFILE.json').read_bytes()) != {
                    'profile': DiagnosticRecorder.PROFILE, 'synthetic': True}):
            raise RuntimeError('private_test_diagnostic_directory_required')
        for name, raw in rows.items():
            path = directory / ('timeout-' + name + '.log')
            with path.open('xb') as handle:
                handle.write(raw)
            path.chmod(0o600)
    return rows


class JoinedLegacySupportReceivingTests(unittest.TestCase):
    def test_actual_legacy_semantic_subject_and_finite_raw_member_join_restore(self):
        import yaml
        with tempfile.TemporaryDirectory(prefix='axiom-joined-legacy-support-') as name:
            folder = Path(name); source, private = fixture_source(folder)
            shutil.copytree(ROOT/'releases/l1/v1.1.3', source/'releases/l1/v1.1.3')
            if os.environ.get('AXIOM_JOINED_INCLUDE_SOURCE2_LINEAGE') or os.environ.get('AXIOM_JOINED_BROWSER_ARTIFACT_OUTPUT'):
                for relative in ('policies','architecture','docs/governance'):
                    shutil.copytree(ROOT/relative,source/relative)
            registry = source/'model/evidence/evidence-trust-roots.yaml'
            value = yaml.safe_load(registry.read_bytes())
            value['roots'][0]['permitted_repositories'] = ['joku-dev/ha-CPsWMS']
            registry.write_text(yaml.safe_dump(value))
            script = """import sys,unittest
sys.path[:0]=[sys.argv[1]+'/scripts',sys.argv[1]+'/services/control-center-api',sys.argv[2]]
from pathlib import Path
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime import assurance_proofs as proof
assert proof.ROOT.resolve()==Path(sys.argv[1]).resolve()
from test_axiom_runtime_joined_group_families import SignedArchiveFamilies
assert proof.ROOT.resolve()==Path(sys.argv[1]).resolve()
suite=unittest.TestSuite([SignedArchiveFamilies('test_actual15_primary_proofs45_members105_then119_preserve_group_truth')])
result=unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(0 if result.wasSuccessful() and not result.skipped else 1)
"""
            env = {**os.environ,'PYTHONDONTWRITEBYTECODE':'1','AXIOM_JOINED_LEGACY_NAMESPACE_KEY':str(private)}
            # Inherit the opt-in private backup export only when deliberately
            # configured by the outer qualifier; default suites retain none.
            try:
                result = subprocess.run([sys.executable,'-B','-c',script,str(source),str(ROOT/'tests/axiom_runtime')],
                    env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=2400)
            except subprocess.TimeoutExpired as error:
                retained_timeout_output(error)
                raise
            print(result.stdout,flush=True)
            self.assertEqual(result.returncode,0,result.stdout)


class JoinedPostRestoreInstrumentationTests(unittest.TestCase):
    def test_real_timeout_output_and_private_phases_are_bounded(self):
        with tempfile.TemporaryDirectory() as folder:
            recorder = DiagnosticRecorder(Path(folder) / 'diagnostic')
            recorder.save('SYNTHETIC-runtime-evidence-master.bin', b'x' * 32)
            with redirect_stdout(io.StringIO()):
                recorder.phase('actual_small_fixture', count=1)
            with self.assertRaises(RuntimeError):
                recorder.phase('invalid', dsn='must-not-be-recorded')
            with self.assertRaises(RuntimeError):
                recorder.save('../escape', b'refused')
            script = ("import sys,time;sys.stdout.write('o'*1100000+'STDOUT-END');sys.stdout.flush();"
                "sys.stderr.write('e'*1100000+'STDERR-END');sys.stderr.flush();time.sleep(3)")
            with self.assertRaises(subprocess.TimeoutExpired) as captured:
                subprocess.run([sys.executable, '-B', '-c', script],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=0.5)
            with patch.dict(os.environ, {'AXIOM_JOINED_DIAGNOSTIC_OUTPUT': str(recorder.path)}):
                with redirect_stdout(io.StringIO()):
                    rows = retained_timeout_output(captured.exception)
            for name in ('stdout', 'stderr'):
                self.assertEqual(len(rows[name]), DiagnosticRecorder.MAX_PROCESS_OUTPUT)
                self.assertTrue(rows[name].endswith((name.upper() + '-END').encode()))
            self.assertNotIn(b'x' * 32, (recorder.path / 'phases.jsonl').read_bytes())
            self.assertEqual(stat.S_IMODE(recorder.path.stat().st_mode), 0o700)
            self.assertTrue(all(stat.S_IMODE(p.stat().st_mode) == 0o600 for p in recorder.path.iterdir()))

    def test_small_signed_target_jobs_source2_and_lineage_are_actually_read(self):
        """Real three-job SQLite state; not a full119/PG qualification."""
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        from lib.axiom_runtime import source_jobs, streaming_snapshots as streams
        from lib.axiom_runtime.bootstrap import create_runtime
        from lib.axiom_runtime.crypto import CryptographySigner, KeyRegistry, TrustKey
        from lib.axiom_runtime.snapshot_closure import validate_closure
        from test_axiom_runtime_joined_group_families import (
            _actual_source2_lineage_jobs, _assert_target_jobs, _assert_target_source2)
        import test_axiom_runtime_measured_jobs as fixture
        case = fixture.MeasuredJobsTests(methodName='runTest'); case.setUp()
        try:
            configured = os.environ.get('AXIOM_RUNTIME_TEST_OPA') or shutil.which('opa')
            self.assertTrue(configured and Path(configured).is_file(), 'actual pinned OPA required')
            case.app.close();case.config['opa']=configured
            case.app=create_runtime(case.config);case.addCleanup(case.app.close)
            jobs=_actual_source2_lineage_jobs(case)
            before={job['id']:case.app.jobs.get(job['id']) for job in jobs}
            events={job['id']:case.app.jobs.events(job['id']) for job in jobs}
            _,version,_=source_jobs.original(case.app,case.repo,jobs[0]['id'])
            source_original=(version.original_bytes,version.as_dict())
            evidence_original=case.app.evidence.get(case.repo,jobs[1]['result']['id'])[0]
            case.app.close()
            key=MLDSA65PrivateKey.generate();private=case.folder/'SYNTHETIC-small-private';public=case.folder/'SYNTHETIC-small-public'
            private.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));private.chmod(0o600)
            public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
            signer=CryptographySigner(KeyRegistry({'small':TrustKey('small',public,'2020-01-01T00:00:00Z','2100-01-01T00:00:00Z')}))
            case.config['streaming_snapshot']={'max_bytes':32*1024**2}
            options={'deployment_id':'SYNTHETIC-small-phases','runtime_revision':'a'*40,'snapshot_id':'small-target-read',
                'encryption_key':os.urandom(32),'signer':signer,'key_id':'small','private_key_path':private,'validate_closure':validate_closure}
            context=streams.snapshot_context(case.config,**{name:options[name] for name in ('deployment_id','runtime_revision','snapshot_id')},signing_key_id='small')
            bundle=case.folder/'small.axs';streams.backup_runtime(case.config,bundle,**options)
            target={**deepcopy(case.config),'state_root':str(case.folder/'fresh-small')};target['oidc']['grants']={}
            answer=streams.restore_runtime(target,bundle,expected_context=context,encryption_key=options['encryption_key'],verifier=signer,validate_closure=validate_closure)
            self.assertEqual(answer['jobs'],3);self.assertEqual(target['oidc']['grants'],{})
            recorder=DiagnosticRecorder(case.folder/'private-small-phases')
            with create_runtime(target) as recovered:
                _assert_target_jobs(self,recovered,before,events,recorder.phase)
                _assert_target_source2(self,recovered,case.repo,jobs,source_original,evidence_original,recorder.phase)
                original=deepcopy(before);original[jobs[0]['id']]['state']='failed'
                with self.assertRaises(AssertionError):
                    _assert_target_jobs(self,recovered,original,events,recorder.phase)
                with self.assertRaises(AssertionError):
                    _assert_target_source2(self,recovered,case.repo,jobs,(b'wrong-original',source_original[1]),evidence_original,recorder.phase)
        finally:
            case.doCleanups()


if __name__ == '__main__': unittest.main()
