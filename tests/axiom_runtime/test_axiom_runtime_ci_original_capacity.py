"""Single-image CI/custody/recovery capacity, not whole 105/control acceptance.

Default is a small real image. AXIOM_CI_ORIGINAL_CAPACITY_BYTES=2147483648
explicitly selects the genuine 2 GiB Docker-save image. Provider API responses
and binary transport are isolated fixtures; builtin adapter/registry, ZIP/TAR
verification, durable PostgreSQL worker, original storage and recovery are real.
Only explicitly supplied dedicated snapshot_source/snapshot_target are reset.
"""
from copy import deepcopy
import base64
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import resource
import shutil
import sys
import tarfile
import tempfile
import unittest
import zipfile

import test_axiom_runtime_ci_artifacts as ci_fixture
from test_axiom_runtime_ci import REPOSITORY,REVISION,SELECTOR
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.ci import CIRegistry
from lib.axiom_runtime.ci_providers import GitLabCIAdapter
from lib.axiom_runtime.contracts import principal_key,repository_identity
from lib.axiom_runtime.crypto import CryptographySigner,KeyRegistry,TrustKey
from lib.axiom_runtime import streaming_snapshots,snapshot_closure,ci_original_jobs
from lib.axiom_runtime.snapshots import TABLES
from lib.container_typed_evidence import verify_docker_archive

CHUNK_BYTES=1024**2


def file_digest(path,algorithm):
    with path.open('rb') as stream:return hashlib.file_digest(stream,algorithm).hexdigest()


class FileDownload:
    def __init__(self,path):self.path=path;self.calls=0
    def download_to(self,url,sink,*,maximum_bytes,headers,redirect_origins,cancelled):
        self.calls+=1;size=0
        with self.path.open('rb') as source:
            while chunk:=source.read(CHUNK_BYTES):
                if cancelled():raise RuntimeError('capacity_fixture_cancelled')
                size+=len(chunk)
                if size>maximum_bytes:raise RuntimeError('capacity_fixture_archive_limit')
                sink.write(chunk)
        return size


class CIOriginalCapacityTests(unittest.TestCase):
    def setUp(self):
        self.capacity=int(os.environ.get('AXIOM_CI_ORIGINAL_CAPACITY_BYTES',str(32*1024**2)))
        if not 64*1024<=self.capacity<=2*1024**3:raise RuntimeError('ci_capacity_size_invalid')
        # Worst case includes layer/TAR/ZIP, live original ciphertexts, private
        # plaintext verification, sealed snapshot, full validation and target.
        self.disk_required=(max(30*1024**3,12*self.capacity)+8*1024**3 if self.capacity>=1024**3
                            else 12*self.capacity+512*1024**2)
        self.disk_free=shutil.disk_usage(tempfile.gettempdir()).free
        if self.disk_free<self.disk_required:raise RuntimeError('ci_capacity_scratch_budget_unavailable')
        configured=os.environ.get('AXIOM_STREAM_SNAPSHOT_TEST_CONFIG')
        if not configured:self.skipTest('Explicit dedicated PostgreSQL config not supplied')
        path=Path(configured)
        if not path.is_file():raise RuntimeError('dedicated_postgres_test_config_not_found')
        settings=json.loads(path.read_text());self.source_dsn=settings['source_dsn'];self.target_dsn=settings['target_dsn']
        import psycopg
        from psycopg.conninfo import conninfo_to_dict
        if (conninfo_to_dict(self.source_dsn).get('dbname')!='snapshot_source'
                or conninfo_to_dict(self.target_dsn).get('dbname')!='snapshot_target'):
            raise RuntimeError('dedicated_snapshot_database_names_required')
        temp=tempfile.TemporaryDirectory(prefix='axiom-ci-original-capacity-');self.addCleanup(temp.cleanup);self.folder=Path(temp.name)
        lock=os.open(path.parent/'snapshot-tests.lock',os.O_RDWR|os.O_CREAT,0o600);fcntl.flock(lock,fcntl.LOCK_EX);self.addCleanup(os.close,lock)
        def reset_databases():
            for dsn,expected in ((self.source_dsn,'snapshot_source'),(self.target_dsn,'snapshot_target')):
                with psycopg.connect(dsn,autocommit=True) as connection:
                    if connection.execute('SELECT current_database()').fetchone()[0]!=expected:raise RuntimeError('dedicated_snapshot_database_required')
                    connection.execute('DROP TABLE IF EXISTS '+','.join(reversed(TABLES)))
        try:reset_databases()
        except Exception:raise RuntimeError('isolated_capacity_database_setup_unavailable') from None
        self.addCleanup(reset_databases)
        self.source_bindings=self.bindings()
        self.key=os.urandom(32);self.backup_key=os.urandom(32)
        self.token=self.folder/'ci-token';self.token.write_text('SYNTHETIC-CI-TOKEN');self.token.chmod(0o600)
        self.repo_id=repository_identity(REPOSITORY)[0];self.actor=principal_key('https://identity.example','operator')
        quota=6*self.capacity+64*1024**2
        self.config={'state_root':str(self.folder/'runtime'),'database':{'driver':'postgresql','dsn':self.source_dsn},
            'evidence_key_base64':base64.b64encode(self.key).decode(),'repositories':[REPOSITORY],
            'oidc':{'issuer':'https://identity.example','audience':'axiom','jwks_url':'https://identity.example/jwks',
                'grants':{'operator':{self.repo_id:['operator']}}},
            'originals':{'deployment_id':'ci-capacity','key_id':'runtime-key-1','quota_bytes':quota,'max_original_bytes':2*1024**3+128*1024**2},
            'ci_streaming':{'max_archive_bytes':2*1024**3+128*1024**2,'max_expanded_bytes':2*1024**3+64*1024**2,'max_member_bytes':2*1024**3,'max_members':256},
            'streaming_snapshot':{'max_bytes':max(128*1024**2,4*self.capacity+64*1024**2)}}
        self.app=create_runtime(self.config);self.addCleanup(self.app.close)

    def bindings(self):
        root=Path(__file__).resolve().parents[2]
        names=['originals.py','original_custody.py','streaming_snapshots.py','ci_original_jobs.py','snapshot_closure.py',
            'jobs.py','store.py','contracts.py','bootstrap.py','application.py','ci.py','ci_providers.py','ci_artifacts.py',
            'archive_streaming.py','crypto.py','evidence.py']
        paths=[root/'scripts/lib/axiom_runtime'/name for name in names]
        paths.extend([root/'scripts/lib/container_typed_evidence.py',root/'scripts/lib/evidence_trust.py',Path(__file__),
            root/'tests/axiom_runtime/test_axiom_runtime_ci_artifacts.py',root/'tests/axiom_runtime/test_axiom_runtime_ci.py'])
        return {str(path.relative_to(root)):hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}

    def build_archive(self):
        layer_size=self.capacity-32768;layer_digest=hashlib.sha256();chunk=os.urandom(CHUNK_BYTES)
        target=self.folder/'image.tar'
        with tempfile.TemporaryFile() as layer:
            left=layer_size
            while left:
                piece=chunk[:min(left,len(chunk))];layer.write(piece);layer_digest.update(piece);left-=len(piece)
            layer.flush();layer.seek(0)
            config=json.dumps({'config':{'Labels':{'org.opencontainers.image.revision':REVISION}},
                'rootfs':{'diff_ids':['sha256:'+layer_digest.hexdigest()]}}).encode()
            self.image_id='sha256:'+hashlib.sha256(config).hexdigest()
            manifest=json.dumps([{'Config':'config.json','Layers':['layer.tar']}]).encode()
            with tarfile.open(target,'w',format=tarfile.USTAR_FORMAT) as archive:
                info=tarfile.TarInfo('layer.tar');info.size=layer_size;archive.addfile(info,layer)
                for name,raw in (('config.json',config),('manifest.json',manifest)):
                    info=tarfile.TarInfo(name);info.size=len(raw);archive.addfile(info,io.BytesIO(raw))
        padding=self.capacity-target.stat().st_size
        if padding<0:raise RuntimeError('capacity_tar_padding_invalid')
        with target.open('ab') as stream:stream.write(b'\x00'*padding)
        self.assertEqual(target.stat().st_size,self.capacity)
        self.tar_sha256=file_digest(target,'sha256');self.tar_sha512=file_digest(target,'sha512')
        subject=json.dumps({'image_id':self.image_id,'archive_sha256':self.tar_sha256,'commit':REVISION}).encode()
        zipped=self.folder/'artifact.zip'
        with zipfile.ZipFile(zipped,'w',compression=zipfile.ZIP_STORED,allowZip64=True) as archive:
            archive.write(target,'image.tar');archive.writestr('subject.json',subject)
        self.assertGreater(zipped.stat().st_size,self.capacity);self.archive_sha256=file_digest(zipped,'sha256')
        wire=ci_fixture.CatalogWire('gitlab-ci',b'wire-metadata-placeholder')
        wire.jobs[0]['artifacts_file']['size']=zipped.stat().st_size
        profile={'provider':'gitlab-ci','instance':'https://gitlab.example','native_id':'42','path':'group/nested/builds','token_file':str(self.token)}
        self.download=FileDownload(zipped);adapter=GitLabCIAdapter(wire,self.download)
        self.app.ci=CIRegistry({self.repo_id:profile},adapters={'gitlab-ci':adapter})
        return zipped

    def signer(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        key=MLDSA65PrivateKey.generate();private=self.folder/'backup-private';public=self.folder/'backup-public'
        private.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));private.chmod(0o600)
        public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
        return CryptographySigner(KeyRegistry({'capacity-backup':TrustKey('capacity-backup',public,'2020-01-01T00:00:00Z','2100-01-01T00:00:00Z')})),private

    def verify_image(self,app,result):
        members={item['name']:item for item in result['members']};image=members['image.tar']
        self.assertEqual(image['size_bytes'],self.capacity);self.assertEqual(image['content_digest']['value'],self.tar_sha512)
        with app.originals.open_verified(self.repo_id,image['reference']['id']) as retained:
            self.assertEqual(retained.sha256,self.tar_sha256)
            self.assertEqual(verify_docker_archive(None,self.image_id,REVISION,reader=retained.stream),1)
        with app.originals.open_verified(self.repo_id,result['archive_reference']['id']) as archive:
            self.assertEqual(archive.sha256,self.archive_sha256)
        ci_original_jobs.validate_snapshot(app,app.jobs.get(result['acquisition']['capture_job_id']))

    def test_single_image_builtin_ci_postpublication_retry_and_complete_postgres_restore(self):
        baseline=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss;archive=self.build_archive()
        self.assertEqual(self.app.evidence.max_bytes,16*1024**2)
        payload={**SELECTOR,'job_id':'7','artifact_id':'7'};self.app.jobs.clock=lambda:100.0
        prepared=self.app.prepare_submission('collect_ci_originals',self.repo_id,payload,actor=self.actor,idempotency_key='capacity-capture')
        submitted=self.app.jobs.submit('collect_ci_originals',self.repo_id,prepared,actor=self.actor,idempotency_key='capacity-capture')
        def crash(job,cancelled):
            ci_original_jobs.execute(self.app,job,cancelled);raise SystemExit('isolated postpublication crash')
        try:first=self.app.jobs.run_one({'collect_ci_originals':crash})
        except SystemExit:pass
        else:self.fail('capture_stopped_before_crash_injection:'+str(first.get('error')))
        before=set(self.app.originals.receipt_ids(self.repo_id));self.assertEqual(len(before),3)
        self.app.jobs.clock=lambda:401.0;self.app.jobs.recover();done=self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(done['state'],'succeeded',done.get('error'));self.assertEqual(done['id'],submitted['id'])
        self.assertEqual(set(self.app.originals.receipt_ids(self.repo_id)),before);self.assertEqual(self.download.calls,2)
        self.assertEqual(done['result']['acquisition']['binding']['artifact_job'],'provider_observed')
        self.assertFalse(done['result']['governance_assessment']);self.assertFalse(done['result']['blocking_authorized'])
        self.verify_image(self.app,done['result']);events=self.app.jobs.events(done['id']);self.app.originals.assert_quiescent();self.app.close()
        signer,private=self.signer();bundle=self.folder/'state.axs'
        options={'deployment_id':'ci-capacity','runtime_revision':'a'*40,'snapshot_id':'single-image-ci','signing_key_id':'capacity-backup'}
        context=streaming_snapshots.snapshot_context(self.config,**options)
        streaming_snapshots.backup_runtime(self.config,bundle,deployment_id=options['deployment_id'],runtime_revision=options['runtime_revision'],
            snapshot_id=options['snapshot_id'],encryption_key=self.backup_key,signer=signer,key_id='capacity-backup',private_key_path=private,
            validate_closure=snapshot_closure.validate_closure)
        target={**self.config,'state_root':str(self.folder/'restored'),'database':{'driver':'postgresql','dsn':self.target_dsn}}
        restored=streaming_snapshots.restore_runtime(target,bundle,expected_context=context,encryption_key=self.backup_key,verifier=signer,
            validate_closure=snapshot_closure.validate_closure)
        app=create_runtime(target);self.addCleanup(app.close)
        self.assertEqual(app.jobs.get(done['id']),done);self.assertEqual(app.jobs.events(done['id']),events);self.verify_image(app,done['result'])
        peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss;unit=1024**2 if sys.platform=='darwin' else 1024
        self.assertLess((peak-baseline)/unit,256)
        final=self.bindings();self.assertEqual(self.source_bindings,final,'Source changed during capacity qualification')
        print(json.dumps({'scope':'single-image-CI-custody-fresh-PG-recovery-only','image_bytes':self.capacity,'archive_bytes':archive.stat().st_size,
            'snapshot_bytes':bundle.stat().st_size,'receipt_count_after_retry':len(before),'job_events':len(events),'restored_jobs':restored['jobs'],
            'rss_delta_mib':(peak-baseline)/unit,'peak_rss_mib':peak/unit,'scratch_free_before':self.disk_free,'scratch_required_before':self.disk_required,
            'source_sha256':final,'provider_transport':'isolated-catalog-and-file-fixture-builtin-gitlab-adapter'}),flush=True)


if __name__=='__main__':unittest.main()
