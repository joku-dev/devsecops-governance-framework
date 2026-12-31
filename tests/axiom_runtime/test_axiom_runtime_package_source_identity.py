"""Real ML-DSA installation joined to actual Git data, without executing donor code."""
from dataclasses import asdict
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
from lib.axiom_runtime.crypto import CryptographySigner, KeyRegistry, TrustKey, hash_bytes
from lib.axiom_runtime.packaging import DOCUMENT_REVIEW_INPUTS, LIFECYCLE_EXAMPLES, build_package, extract_package
from lib.axiom_runtime.package_source_identity import VerifiedInstalledSourceContext
from lib.consumer_github import AccessFailure


class InstalledSourceIdentityTests(unittest.TestCase):
    def test_arbitrary_checkout_and_relative_trust_cannot_establish_installed_context(self):
        with self.assertRaises(AccessFailure): VerifiedInstalledSourceContext.from_installed(ROOT,Path('trust.json'))
        with tempfile.TemporaryDirectory() as folder:
            trust=Path(folder)/'trust.json'; trust.write_text('{}')
            with self.assertRaises(AccessFailure): VerifiedInstalledSourceContext.from_installed(Path(folder),trust)

    @unittest.skipUnless(hasattr(os,'fork'), 'POSIX process groups required')
    def test_exited_git_launcher_does_not_leave_its_pipe_holding_child_alive(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder); pidfile=base/'own-child.pid'; launcher=base/'git-child-fixture'
            # A shebang cannot quote an interpreter under e.g. Application Support.
            # Exercise that path on every POSIX host. exec preserves the launcher PID.
            python=base/'Python with spaces'
            python.symlink_to(sys.executable)
            program=('import os,time\n'
                'if os.fork(): os._exit(0)\n'
                + 'open('+repr(str(pidfile))+',"w").write(str(os.getpid()))\n'
                + 'time.sleep(120)\n')
            launcher.write_text('#!/bin/sh\nexec '+shlex.join([str(python),'-I','-c',program])+'\n')
            launcher.chmod(0o700)
            # Trusted internal mechanics fixture only; this deliberately bypasses
            # package construction and claims no installed-source verification.
            context=object.__new__(VerifiedInstalledSourceContext)
            context._deadline=time.monotonic()+10
            armed=False
            def arm_after_child_exists():
                nonlocal armed
                if pidfile.exists() and not armed:
                    armed=True;context._deadline=time.monotonic()+.2
            context._callback=arm_after_child_exists
            context._git_binary=str(launcher)
            with self.assertRaises(AccessFailure): context._git(base,'ignored')
            child=int(pidfile.read_text())
            def alive():
                try: os.kill(child,0)
                except ProcessLookupError: return False
                proc=Path('/proc')/str(child)/'stat'
                if proc.is_file() and proc.read_text().split(') ',1)[1].startswith('Z '): return False
                return True
            for _ in range(100):
                if not alive(): break
                time.sleep(.02)
            self.assertFalse(alive(),'own pipe-holding child survived Git failure cleanup')

    def test_signed_no_git_installation_full_git_join_and_real_tamper_negatives(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        with tempfile.TemporaryDirectory() as directory:
            base=Path(directory); source=base/'reference'; source.mkdir()
            for name in ('scripts','schemas','model','policies','architecture','releases','pipeline-baseline','.agents','config','infra','.github','docs/governance/source-documents','docs/foundation'):
                if (ROOT/name).is_dir():
                    shutil.copytree(ROOT/name,source/name,ignore=shutil.ignore_patterns('__pycache__','*.pyc','.DS_Store'))
            # The copied lifecycle and document review commands require indexed synthetic inputs.
            for name in sorted(LIFECYCLE_EXAMPLES.union(*DOCUMENT_REVIEW_INPUTS.values())):
                target = source / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / name, target)
            for name in ('.gitattributes','.gitmodules','pyproject.toml','setup.cfg','.python-version'):
                if (ROOT/name).is_file(): shutil.copy2(ROOT/name,source/name)
            for path in ROOT.glob('requirements*'):
                if path.is_file(): shutil.copy2(path,source/path.name)
            lock=source/'services/control-center-api/requirements-runtime.lock'
            lock.parent.mkdir(parents=True); shutil.copy2(ROOT/lock.relative_to(source),lock)
            # This real committed checkout-only dependency is intentionally not
            # shipped by the unchanged package selector.
            donor=source/'pipeline-baseline/reference-only.txt'; donor.write_text('data only, never executed\n')
            env={key:value for key,value in os.environ.items() if not key.startswith('GIT_')}
            env.update(GIT_CONFIG_GLOBAL='/dev/null',GIT_CONFIG_NOSYSTEM='1',PYTHONDONTWRITEBYTECODE='1')
            def git(*args):
                return subprocess.run(['git','-C',str(source),'-c','core.hooksPath=/dev/null','-c','commit.gpgsign=false',*args],env=env,capture_output=True,check=True,timeout=30).stdout
            git('init','--template=','-q'); git('add','--all'); git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','-qm','actual source fixture')
            key=MLDSA65PrivateKey.generate(); private=base/'private.pem'; public=base/'public.pem'
            private.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())); private.chmod(0o600)
            public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
            trustkey=TrustKey('test-publisher',public,'2020-01-01T00:00:00Z','2100-01-01T00:00:00Z',public_key_sha512=hash_bytes(public.read_bytes()).value)
            registry=KeyRegistry({trustkey.key_id:trustkey}); signer=CryptographySigner(registry)
            archive=base/'runtime.tar.gz'; build_package(source,archive,signer=signer,key_id=trustkey.key_id,private_key_path=private)
            installed=base/'installed'; extract_package(archive,installed,registry)
            row=asdict(trustkey); row['public_key_path']=str(public)
            trust=base/'trust.json'; trust.write_text(json.dumps({'schema_version':1,'keys':[row]}))
            self.assertFalse((installed/'.git').exists()); self.assertFalse((installed/donor.relative_to(source)).exists())
            candidate=base/'central'; shutil.copytree(source,candidate)
            program = r"""
import json,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1]+'/scripts')
from lib.axiom_runtime.package_source_identity import VerifiedInstalledSourceContext
from lib.axiom_runtime import packaging
from lib.consumer_github import AccessFailure
root,trust,reference,central=map(Path,sys.argv[1:5])
ctx=VerifiedInstalledSourceContext.from_installed(root,trust)
assert ctx.describe()['dependency_closure_bound'] is False
ctx.bind_source_checkout(reference); ctx.require_compatible(central)
assert ctx.describe()['dependency_closure_bound'] is True
import portable_consumer_intake as collector
from lib.portable_intake.store import Store
from lib.portable_intake.controller import Queue
store=Store(root.parent/'collector-state')
try:
    view=collector.projection(Queue(store),{'mode':'paused'},at=1796976000,installed_context=ctx)
    assert view['installed_source']['release_id']==ctx.describe()['release_id']
    assert view['installed_source']['revision_is_content_proof'] is False
    assert view['installed_revision_is_content_proof'] is False
finally: store.close()
path=reference/'pipeline-baseline/reference-only.txt'; saved=path.read_bytes(); path.unlink()
try:
    try: ctx.bind_source_checkout(reference)
    except AccessFailure as exc: assert exc.code=='installed_source_git_dependency_set_mismatch',exc.code
    else: raise AssertionError('missing checkout-only dependency accepted')
finally: path.write_bytes(saved)
original=packaging.MAX_METADATA_BYTES; packaging.MAX_METADATA_BYTES=original+1
try:
    try: ctx.describe()
    except AccessFailure as exc: assert exc.code=='installed_source_loaded_helper_changed',exc.code
    else: raise AssertionError('cached helper literal accepted')
finally: packaging.MAX_METADATA_BYTES=original
path=central/'pipeline-baseline/reference-only.txt'; saved=path.read_bytes(); path.write_bytes(b'changed actual dependency')
try:
    try: ctx.require_compatible(central)
    except AccessFailure: pass
    else: raise AssertionError('dirty central dependency accepted')
finally: path.write_bytes(saved)
ctx.require_compatible(central)
print(json.dumps({'actual_signed_install':True,'git_join':True,'negative_cases':3,'donor_execution':False}))
"""
            result=subprocess.run([sys.executable,'-P','-c',program,str(installed),str(trust),str(source),str(candidate)],env=env,cwd=base,capture_output=True,text=True,timeout=180)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout)['negative_cases'],3)
