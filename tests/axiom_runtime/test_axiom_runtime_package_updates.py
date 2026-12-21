"""Actual signed old-code A and installed B; no fake package root or gate bypass."""
from __future__ import annotations

import base64
from contextlib import closing
from copy import deepcopy
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
from lib.axiom_runtime import packaging, recovery
from lib.axiom_runtime.contracts import principal_key, repository_identity
from lib.axiom_runtime.crypto import CryptographySigner, KeyRegistry, TrustKey

ROOT=Path(__file__).resolve().parents[2]
A_REVISION='59c51c8baad0baf3416e5e0a275ee7e415970cc2'


class PackageUpdateFixture:
    """Two real signed artifacts, with B code imported from its actual root."""
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.package_temp=tempfile.TemporaryDirectory(prefix='axiom-update-pair-')
        cls.addClassCleanup(cls.package_temp.cleanup)
        cls.pair_folder=Path(cls.package_temp.name);cls.pair_folder.chmod(0o700)
        cls.private=cls.pair_folder/'signer.pem';cls.public=cls.pair_folder/'signer-public.pem'
        private=MLDSA65PrivateKey.generate()
        cls.private.write_bytes(private.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));cls.private.chmod(0o600)
        cls.public.write_bytes(private.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo));cls.public.chmod(0o600)
        trust=TrustKey('update-test',cls.public,'2020-01-01T00:00:00Z','2100-01-01T00:00:00Z',public_key_sha512=hashlib.sha512(cls.public.read_bytes()).hexdigest())
        cls.registry=KeyRegistry({'update-test':trust});cls.signer=CryptographySigner(cls.registry)
        cls.trust=cls.pair_folder/'public-trust.json'
        cls.trust.write_text(json.dumps({'schema_version':1,'keys':[{'key_id':'update-test','public_key_path':str(cls.public),
            'not_before':'2020-01-01T00:00:00Z','not_after':'2100-01-01T00:00:00Z','public_key_sha512':hashlib.sha512(cls.public.read_bytes()).hexdigest()}]}))
        # Match the actual TrustKey field names, without serializing private data.
        from dataclasses import asdict
        row=asdict(trust);row['public_key_path']=str(row['public_key_path'])
        cls.trust.write_text(json.dumps({'schema_version':1,'keys':[row]}));cls.trust.chmod(0o600)
        a_source=cls.pair_folder/'a-source';a_source.mkdir(mode=0o700)
        archive=subprocess.check_output(['git','-C',str(ROOT),'archive','--format=tar',A_REVISION])
        with tarfile.open(fileobj=io.BytesIO(archive)) as source:
            for entry in source:
                path=Path(entry.name)
                if path.is_absolute() or '..' in path.parts or not (entry.isfile() or entry.isdir()):raise AssertionError('unsafe actual A tree')
                target=a_source/path
                if entry.isdir():target.mkdir(parents=True,exist_ok=True)
                else:
                    target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.extractfile(entry).read());target.chmod(0o755 if entry.mode&0o111 else 0o644)
        for args in (['init','-q'],['add','.'],['-c','user.name=AXIOM update fixture','-c','user.email=fixture@example.invalid','commit','-qm','actual retained A tree']):
            subprocess.run(['git','-C',str(a_source),*args],check=True,capture_output=True)
        cls.a_root=cls.pair_folder/'installed-a';cls.b_root=cls.pair_folder/'installed-b'
        cls.a_archive=cls.pair_folder/'a.tar.gz';cls.b_archive=cls.pair_folder/'b.tar.gz'
        packaging.build_package(a_source,cls.a_archive,signer=cls.signer,key_id='update-test',private_key_path=cls.private)
        names=subprocess.check_output(['git','-C',str(ROOT),'ls-files','-z','--others','--exclude-standard']).decode().split('\0')
        includes=sorted({n for n in names if n and packaging._default_selected(n)})
        packaging.build_package(ROOT,cls.b_archive,signer=cls.signer,key_id='update-test',private_key_path=cls.private,includes=includes)
        cls.a=packaging.extract_package(cls.a_archive,cls.a_root,cls.registry)
        cls.b=packaging.extract_package(cls.b_archive,cls.b_root,cls.registry)
        if cls.a['release_id']==cls.b['release_id']:raise AssertionError('A and B must be distinct actual signed contents')

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='axiom-update-state-');self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name);self.folder.chmod(0o700)
        self.repository={'provider':'github','instance':'https://github.com','native_id':'update-fixture','path':'isolated/package-update'}
        self.repo=repository_identity(self.repository)[0];self.actor=principal_key('https://identity.example','operator')
        self.config={'state_root':str(self.folder/'source'),'database':{'driver':'sqlite'},'evidence_key_base64':base64.b64encode(os.urandom(32)).decode(),
            'repositories':[self.repository],'oidc':{'issuer':'https://identity.example','audience':'test','jwks_url':'https://identity.example/jwks',
                'grants':{'operator':{self.repo:['operator']},'reviewer':{self.repo:['reviewer']}}},
            'originals':{'deployment_id':'update-test','key_id':'original-1','quota_bytes':64*1024**2,'max_original_bytes':32*1024**2},
            'streaming_snapshot':{'max_bytes':128*1024**2}}
        self.config_path=self.folder/'runtime.json';self.write_config()
        self.backup_key=base64.b64encode(os.urandom(32)).decode();self.bundle=self.folder/'update.checkpoint'
        self.target={**deepcopy(self.config),'state_root':str(self.folder/'verification')}
        self.target_path=self.folder/'verification.json';self.target_path.write_text(json.dumps(self.target));self.target_path.chmod(0o600)
        self.jobs=self.child('a',"""
app=create_runtime(config)
try:
    payload={'content_base64':base64.b64encode(b'actual retained input').decode(),'metadata':{'origin':'declared-test'}}
    queued=app.jobs.submit('intake_evidence',repo,app.prepare_submission('intake_evidence',repo,payload,actor=actor,idempotency_key='old-input'),actor=actor,idempotency_key='old-input')
    events=app.jobs.events(queued['id'])
    answer={'queued':queued,'events':events}
finally:app.close()
""")

    def write_config(self):
        self.config_path.write_text(json.dumps(self.config));self.config_path.chmod(0o600)

    def child(self,which,code,*,expected=0,**extra):
        if which=='c':self.prepare_c()
        root=getattr(self,which+'_root')
        input_path=self.folder/('input-'+os.urandom(8).hex()+'.json')
        values={'config_path':str(self.config_path),'actor':self.actor,'repo':self.repo,**extra}
        input_path.write_text(json.dumps(values));input_path.chmod(0o600)
        script="""import sys,json,base64,os
from pathlib import Path
root=Path(sys.argv[1]).resolve(strict=True);sys.path[:0]=[str(root/'scripts'),str(root/'services/control-center-api')]
from lib.axiom_runtime.bootstrap import load_config,create_runtime
from lib.axiom_runtime.contracts import RuntimeFault
from lib.axiom_runtime import recovery
assert Path(recovery.__file__).resolve().is_relative_to(root)
data=json.loads(Path(sys.argv[2]).read_text());config=load_config(data['config_path']);actor=data['actor'];repo=data['repo'];answer=None
"""+code+"\nprint(json.dumps(answer,sort_keys=True))\n"
        env={'PATH':str(Path(sys.executable).parent)+os.pathsep+os.defpath,'PYTHONDONTWRITEBYTECODE':'1','PYTHONNOUSERSITE':'1','TMPDIR':str(self.folder)}
        result=subprocess.run([sys.executable,'-B','-c',script,str(root),str(input_path)],cwd=self.folder,env=env,capture_output=True,text=True,timeout=180)
        # Private raw failure is retained for the duration of this real fixture.
        self.last_child=result
        self.assertEqual(result.returncode,expected,result.stderr[-12000:])
        return json.loads(result.stdout) if result.stdout.strip() else None

    def operation(self,action,**fields):
        return self.child('b',"from lib.axiom_runtime.package_updates import operate\nanswer=operate(config,data['action'],actor=actor,**data['fields'])",action=action,fields=fields)

    def plan_update(self):
        fields={'source_root':str(self.a_root),'target_root':str(self.b_root),'trust_registry':str(self.trust),'operation_key':'controlled-update-1'}
        migration_fields={**fields,'target_schema':4}
        version=self.child('b',"""
from lib.axiom_runtime.snapshots import RuntimeLease
from lib.axiom_runtime.recovery import existing_schema_version
with RuntimeLease(config['state_root'],exclusive=True,database=config['database']) as lease:
    answer=existing_schema_version(config,lease)
""")
        if version in (2,3) or hasattr(self,'schema_preview_digest'):
            if not hasattr(self,'schema_preview_digest'):
                self.schema_preview_digest=self.operation('schema_preview',**migration_fields)['preview_digest']
            result=self.operation('migrate_schema',preview_digest=self.schema_preview_digest,**migration_fields)
        else:result=self.operation('plan',**fields)
        self.update_id=result['update_id'];self.assertEqual(result['phase'],'blocked');return result

    def capture_update(self):
        return self.operation('capture',update_id=self.update_id,destination=str(self.bundle),encryption_key_base64=self.backup_key,
            key_id='update-test',private_key_path=str(self.private),trust_registry=str(self.trust))

    def verify_update(self):
        return self.operation('verify_restore',update_id=self.update_id,bundle_path=str(self.bundle),verification_config=str(self.target_path),
            encryption_key_base64=self.backup_key,trust_registry=str(self.trust))

    def admit_update(self):
        self.plan_update();self.capture_update();self.verify_update();self.operation('activate',update_id=self.update_id)
        return self.operation('admit',update_id=self.update_id)


    def prepare_c(self):
        """Real byte-distinct signed C, with no change to the shared checkout."""
        cls=type(self)
        if 'c_root' in cls.__dict__:return
        source=cls.pair_folder/'c-source';source.mkdir(mode=0o700)
        manifest=packaging._json((cls.b_root/packaging.MANIFEST_NAME).read_bytes())
        for name,facts in packaging._validate_manifest(manifest).items():
            target=source/name;target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes((cls.b_root/name).read_bytes());target.chmod(facts['mode'])
        extra=source/'model/update-fixture-epoch.json';extra.parent.mkdir(parents=True,exist_ok=True)
        extra.write_text('{"fixture_epoch":"C","normative_source":false}\n');extra.chmod(0o644)
        for args in (['init','-q'],['add','.'],['-c','user.name=AXIOM update fixture','-c','user.email=fixture@example.invalid','commit','-qm','actual byte-distinct C fixture']):
            subprocess.run(['git','-C',str(source),*args],check=True,capture_output=True)
        cls.c_archive=cls.pair_folder/'c.tar.gz';cls.c_root=cls.pair_folder/'installed-c'
        packaging.build_package(source,cls.c_archive,signer=cls.signer,key_id='update-test',private_key_path=cls.private)
        cls.c=packaging.extract_package(cls.c_archive,cls.c_root,cls.registry)
        if cls.c['release_id']==cls.b['release_id'] or (cls.b_root/'model/update-fixture-epoch.json').exists():raise AssertionError('C must differ in actual payload bytes')

    def operation_on(self,which,action,**fields):
        return self.child(which,"from lib.axiom_runtime.package_updates import operate\nanswer=operate(config,data['action'],actor=actor,**data['fields'])",action=action,fields=fields)

    def repeat_to_c(self):
        self.prepare_c()
        plan=self.operation_on('c','plan',source_root=str(self.b_root),target_root=str(self.c_root),trust_registry=str(self.trust),operation_key='controlled-update-2')
        previous_id=self.update_id;self.update_id=plan['update_id'];self.assertNotEqual(self.update_id,previous_id)
        self.bundle=self.folder/'update-c.checkpoint'
        self.operation_on('c','capture',update_id=self.update_id,destination=str(self.bundle),encryption_key_base64=self.backup_key,
            key_id='update-test',private_key_path=str(self.private),trust_registry=str(self.trust))
        if self.config['database']['driver']=='postgresql':self.reset_verification_database()
        self.target={**deepcopy(self.config),'state_root':str(self.folder/'verification-c'),'database':deepcopy(self.target['database'])}
        self.target_path=self.folder/'verification-c.json';self.target_path.write_text(json.dumps(self.target));self.target_path.chmod(0o600)
        self.operation_on('c','verify_restore',update_id=self.update_id,bundle_path=str(self.bundle),verification_config=str(self.target_path),
            encryption_key_base64=self.backup_key,trust_registry=str(self.trust))
        self.operation_on('c','activate',update_id=self.update_id)
        return self.operation_on('c','admit',update_id=self.update_id)


    def actual_profile_case(self):
        # Composition only: no inherited Domain test methods are discovered.
        # Reuse actual signed fixture roots, never rewrite a runtime origin.
        import test_axiom_runtime_package_update_requests as actual_profile
        case=actual_profile.ActualPackageUpdateDomainProfileTests('runTest')
        for name in ('pair_folder','private','public','trust','registry','signer','a_root','b_root','a_archive','b_archive','a','b'):
            setattr(case,name,getattr(self,name))
        self.addCleanup(case.doCleanups);case.setUp()
        return case


class PackageUpdateTests(PackageUpdateFixture,unittest.TestCase):
    def test_actual_signed_pair_fresh_restore_admit_reprepare_and_real_handler(self):
        result=self.admit_update();self.assertTrue(result['admitted']);self.assertFalse(result['rollback_allowed'])
        linked=self.operation('reprepare',update_id=self.update_id,old_job_id=self.jobs['queued']['id'],idempotency_key='fresh-b-input')
        answer=self.child('b',"""
app=create_runtime(config)
try:
    old=app.jobs.get(data['old_id']);fresh=app.jobs.run_one(app.handlers)
    content,receipt=app.evidence.get(repo,fresh['result']['id'])
    answer={'old':old,'fresh':fresh,'content':base64.b64encode(content).decode(),'events':app.jobs.events(old['id'])}
finally:app.close()
""",old_id=self.jobs['queued']['id'])
        self.assertEqual(answer['old']['state'],'cancelled');self.assertEqual(answer['old']['payload'],self.jobs['queued']['payload'])
        self.assertEqual(answer['fresh']['id'],linked['new_job_id']);self.assertEqual(answer['fresh']['state'],'succeeded')
        self.assertEqual(base64.b64decode(answer['content']),b'actual retained input')
        self.assertEqual(answer['events'][:len(self.jobs['events'])],self.jobs['events'])
        retry=self.operation('reprepare',update_id=self.update_id,old_job_id=self.jobs['queued']['id'],idempotency_key='fresh-b-input')
        self.assertEqual(retry['new_job_id'],linked['new_job_id'])

    def test_actual_old_installed_writer_rejects_unfamiliar_gate_before_claim(self):
        self.plan_update()
        answer=self.child('a',"""
from lib.axiom_runtime.backups import BackupError
try:create_runtime(config)
except BackupError as error:answer={'code':str(error)}
else:raise AssertionError('old A opened unfamiliar state')
""")
        self.assertEqual('snapshot_database_layout_mismatch',answer['code'])

    def test_current_grant_revocation_blocks_admission_and_no_old_work_runs(self):
        self.plan_update();self.capture_update();self.verify_update();self.operation('activate',update_id=self.update_id)
        self.config['oidc']['grants']['operator'][self.repo]=['viewer'];self.write_config()
        answer=self.child('b',"""
from lib.axiom_runtime.package_updates import operate
try:operate(config,'admit',actor=actor,update_id=data['update_id'])
except RuntimeFault as error:answer={'code':error.code}
else:raise AssertionError('revoked operator admitted')
""",update_id=self.update_id)
        self.assertEqual(answer['code'],'package_update_operator_authority_required')

    def test_old_jobs_held_new_fresh_jobs_execute_without_new_human_gate(self):
        self.admit_update()
        answer=self.child('b',"""
app=create_runtime(config)
try:
    assert app.jobs.run_one(app.handlers) is None
    payload={'content_base64':base64.b64encode(b'fresh independent request').decode(),'metadata':{}}
    job=app.jobs.submit('intake_evidence',repo,app.prepare_submission('intake_evidence',repo,payload,actor=actor,idempotency_key='new'),actor=actor,idempotency_key='new')
    answer=app.jobs.run_one(app.handlers)
finally:app.close()
""")
        self.assertEqual(answer['state'],'succeeded');self.assertNotIn('recovery',answer)

    def test_abort_retains_blocked_unknown_profile_and_never_promises_a_rollback(self):
        self.plan_update();answer=self.operation('abort',update_id=self.update_id)
        self.assertEqual(answer['phase'],'aborted');self.assertFalse(answer['rollback_allowed'])

    def test_status_uses_existing_application_lease_and_public_projection_only(self):
        self.admit_update()
        answer=self.child('b',"""
from lib.axiom_runtime.package_updates import application_status
app=create_runtime(config)
try:answer=application_status(app,data['update_id'],actor=actor,limit=1)
finally:app.close()
""",update_id=self.update_id)
        self.assertEqual(len(answer['work']),1);raw=json.dumps(answer)
        for forbidden in ('content_base64','evidence_key_base64','source_root','trust_registry','idempotency_key'):
            self.assertNotIn(forbidden,raw)

    def test_public_profile_metadata_is_ordinary_not_managed_slot_authority(self):
        self.admit_update()
        result=self.child('b',"""
from lib.axiom_runtime import package_updates as updates
app=create_runtime(config)
try:
    body=b'ordinary bytes, deliberately not an update JSON record'
    payload={'content_base64':base64.b64encode(body).decode(),'metadata':{'profile':updates.PROFILE,'update_id':data['update_id'],'slot':'intent'}}
    app.jobs.submit('intake_evidence',repo,app.prepare_submission('intake_evidence',repo,payload,actor=actor,idempotency_key='ordinary-profile'),actor=actor,idempotency_key='ordinary-profile')
    fresh=app.jobs.run_one(app.handlers);content,receipt=app.evidence.get(repo,fresh['result']['id'])
    answer={'phase':updates.application_status(app,data['update_id'],actor=actor)['phase'],'body_ok':content==body,'managed':updates._managed_slot(repo,receipt)}
finally:app.close()
""",update_id=self.update_id)
        self.assertEqual(result['phase'],'admitted');self.assertTrue(result['body_ok']);self.assertFalse(result['managed'])

    def test_critical_identity_change_rejected_before_registration_and_db_writes(self):
        import sqlite3
        self.admit_update();dbpath=Path(self.config['state_root'])/'runtime.sqlite3'

        def repository_rows():
            with closing(sqlite3.connect(dbpath)) as db:
                return db.execute('SELECT id,identity,document FROM axiom_runtime_repositories ORDER BY id').fetchall()

        before=repository_rows()
        original=deepcopy(self.config);extra={**self.repository,'native_id':'different-native-identity','path':'isolated/new-repo'}
        self.config['repositories'].append(extra);self.config['oidc']['grants']['operator'][repository_identity(extra)[0]]=['operator'];self.write_config()
        result=self.child('b',"""
try:app=create_runtime(config)
except RuntimeFault as error:answer={'code':error.code}
else:
    app.close();raise AssertionError('changed identity silently initialized')
""")
        self.assertEqual(result['code'],'package_update_configuration_changed')
        self.assertEqual(repository_rows(),before)
        self.config=original;self.write_config()

    def test_admitted_same_native_identity_rename_uses_current_b_preparation(self):
        self.admit_update();self.config['repositories'][0]['path']='isolated/renamed';self.write_config()
        linked=self.operation('reprepare',update_id=self.update_id,old_job_id=self.jobs['queued']['id'],idempotency_key='after-rename')
        result=self.child('b',"""
app=create_runtime(config)
try:answer={'repository':app.jobs.repository(repo),'job':app.jobs.run_one(app.handlers)}
finally:app.close()
""")
        self.assertEqual(result['repository']['path'],'isolated/renamed');self.assertEqual(result['job']['id'],linked['new_job_id']);self.assertEqual(result['job']['state'],'succeeded')

    def test_initial_d1_fence_has_no_foreign_large_payload_or_result_reads(self):
        self.child('a',"""
app=create_runtime(config)
try:
    app.jobs.run_one(app.handlers)
    payload={'content_base64':base64.b64encode(b'x'*(4*1024**2)).decode(),'metadata':{'origin':'declared-resource-probe'}}
    app.jobs.submit('intake_evidence',repo,app.prepare_submission('intake_evidence',repo,payload,actor=actor,idempotency_key='large'),actor=actor,idempotency_key='large')
    ordinary=app.handlers['intake_evidence']
    def resource_handler(job,cancelled):
        result=ordinary(job,cancelled);result['resource_probe_padding']='r'*(4*1024**2);return result
    actual=app.jobs.run_one({'intake_evidence':resource_handler})
    answer={'state':actual['state'],'padding_bytes':len(actual['result']['resource_probe_padding'])}
finally:app.close()
""")
        result=self.child('b',"""
from lib.axiom_runtime import package_updates as updates
import re
trace={'inside_body_decodes':0,'outside_body_decodes':0,'inside_body_selects':[]}
def observe(frame,event,arg):
    if event!='call':return
    current=frame;inside=False
    while current is not None:
        if current.f_code.co_name=='_write_anchor' and current.f_code.co_filename.endswith('/package_updates.py'):inside=True;break
        current=current.f_back
    if frame.f_code.co_name=='decode_document' and frame.f_locals.get('table')=='jobs' and frame.f_locals.get('column') in ('payload','result'):
        trace['inside_body_decodes' if inside else 'outside_body_decodes']+=1
    if inside and frame.f_code.co_name=='execute':
        query=frame.f_locals.get('query','')
        if re.search(r'\\b(?:j\\.)?(?:payload|result)\\b',query,re.I) or re.search(r'SELECT\\s+\\*\\s+FROM\\s+axiom_runtime_jobs',query,re.I):trace['inside_body_selects'].append(query)
sys.setprofile(observe)
try:
    fields={'source_root':data['a'],'target_root':data['b'],'trust_registry':data['trust'],'operation_key':'large-metadata','target_schema':4}
    preview=updates.schema_preview(config,actor=actor,**fields)
    planned=updates.migrate_schema(config,actor=actor,preview_digest=preview['preview_digest'],**fields)
finally:sys.setprofile(None)
answer={'trace':trace,'phase':planned['phase']}
""",a=str(self.a_root),b=str(self.b_root),trust=str(self.trust))
        self.assertEqual(result['phase'],'blocked');self.assertGreater(result['trace']['outside_body_decodes'],0)
        self.assertEqual(result['trace']['inside_body_decodes'],0);self.assertEqual(result['trace']['inside_body_selects'],[])

    def test_initial_late_file_change_refuses_before_d1_anchor_publication(self):
        result=self.child('b',"""
from lib.axiom_runtime import package_updates as updates
injected=[False]
def observe(frame,event,arg):
    if event=='call' and frame.f_code.co_name=='_write_anchor' and frame.f_code.co_filename.endswith('/package_updates.py') and frame.f_locals.get('initial') and not injected[0]:
        injected[0]=True;frame.f_locals['app'].evidence.put(repo,b'late authentic ordinary delta',{'origin':'injected-test'})
sys.setprofile(observe)
try:
    try:
        fields={'source_root':data['a'],'target_root':data['b'],'trust_registry':data['trust'],'operation_key':'late-file','target_schema':4}
        preview=updates.schema_preview(config,actor=actor,**fields)
        updates.migrate_schema(config,actor=actor,preview_digest=preview['preview_digest'],**fields)
    except RuntimeFault as error:code=error.code
    else:raise AssertionError('late file delta accepted')
finally:sys.setprofile(None)
with updates.recovery._operator(config,'operator',schema_version=2) as (app,lease):
    with app.jobs.store.transaction(write=False) as session:document=updates.recovery._repository_document(app.jobs,session,repo)
answer={'code':code,'injected':injected[0],'anchor':document.get(updates.recovery.ANCHOR)}
""",a=str(self.a_root),b=str(self.b_root),trust=str(self.trust))
        self.assertTrue(result['injected']);self.assertEqual(result['code'],'package_update_retained_file_changed');self.assertIsNone(result['anchor'])

    def test_fresh_cold_start_accepts_only_known_empty_store_directories_and_zero_locks(self):
        answer=self.child('b',"""
cold=Path(config['state_root']).parent/'cold-known-empty';cold.mkdir(mode=0o700)
for name in ('evidence/blobs','evidence/receipts/'+('a'*128),'originals/objects','originals/receipts/'+('b'*128),'originals/staging'):
    (cold/name).mkdir(mode=0o700,parents=True,exist_ok=True)
for directory in cold.rglob('*'):
    if directory.is_dir():directory.chmod(0o700)
for name in ('.runtime-operations.lock','originals/.quota.lock','evidence/blobs/.write.lock','evidence/receipts/'+('a'*128)+'/.write.lock'):
    (cold/name).write_bytes(b'');(cold/name).chmod(0o600)
selected={**config,'state_root':str(cold)}
app=create_runtime(selected)
try:
    with app.jobs.store.transaction(write=False) as session:
        identifiers=[row['id'] for row in session.execute('SELECT id FROM axiom_runtime_repositories').fetchall()]
    answer={'database_exists':(cold/'runtime.sqlite3').is_file(),'repositories':identifiers}
finally:app.close()
""")
        self.assertTrue(answer['database_exists']);self.assertEqual(answer['repositories'],[self.repo])

    def test_deleted_database_with_retained_local_update_bytes_refuses_without_initializing(self):
        self.admit_update()
        answer=self.child('b',"""
import hashlib
root=Path(config['state_root']);database=root/'runtime.sqlite3'
assert database.is_file()
assert not (root/'runtime.sqlite3-wal').exists() and not (root/'runtime.sqlite3-shm').exists()
database.unlink()
def footprint():
    return {str(path.relative_to(root)):{'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'mode':path.stat().st_mode & 0o777}
        for path in sorted(root.rglob('*')) if path.is_file()}
before=footprint()
try:create_runtime(config)
except RuntimeFault as exc:code=exc.code
else:raise AssertionError('missing database silently initialized')
after=footprint()
answer={'code':code,'database_exists':database.exists(),'unchanged':before==after,'retained_files':len(before)}
""")
        self.assertEqual(answer['code'],'recovery_existing_state_database_missing')
        self.assertFalse(answer['database_exists']);self.assertTrue(answer['unchanged']);self.assertGreater(answer['retained_files'],2)

    def test_authentic_revoke_after_admission_preserves_status_and_fresh_independent_apply_preparation(self):
        case=self.actual_profile_case()
        seeded=case.profile_child('a',r"""
parent,report=make_report('revoke-old-approved')
old=current_review(enqueue('apply_proposal',{'proposal_job_id':report['id']},'old-apply'))
assert old['state']=='queued' and old['approval'] is not None
answer={'old':old,'parent':parent,'report':report,'events':app.jobs.events(old['id']),'origin':inspect_origin()}
""")
        case.admit_update()
        observed=case.profile_child('b',r"""
from lib.axiom_runtime.package_updates import application_status,application_reprepare
from lib.axiom_runtime.bootstrap import configured_policy
new_report=run('prepare_proposal',{'evaluation_job_id':data['assessment_id'],'export_profile':'governance-domain-native-report-v1'},'B-revoke-report')
old=app.jobs.get(data['old_id'])
reviewer=configured_policy(config).principal({'sub':'reviewer'},config['oidc']['issuer'])
assert reviewer.permits(repo,'reviewer') and reviewer.actor!=old['actor']
revoked=app.jobs.revoke(old['id'],actor=reviewer.actor)
assert revoked['state']=='awaiting_approval' and revoked['approval']['revoked_by']==reviewer.actor
assert revoked['payload']==old['payload'] and revoked['plan_digest']==old['plan_digest']
status=application_status(app,data['update_id'],actor=actor)
row=next(item for item in status['work'] if item['job_id']==old['id'])
assert row['state']=='awaiting_approval' and row['disposition']=='reprepare'
assert app.jobs.run_one(app.handlers) is None
try:app.jobs.approve(old['id'],actor=reviewer.actor,plan_digest=old['plan_digest'])
except RuntimeFault as error:old_denied=error.code
else:raise AssertionError('Old approval restored execution authority')
linked=application_reprepare(app,data['update_id'],old['id'],'revoke-fresh-B',actor=actor,selection=[{'source_kind':'job','source_id':data['old_report_id'],'target_id':new_report['id']}])
fresh=app.jobs.get(linked['new_job_id']);assert fresh['state']=='awaiting_approval' and fresh['approval'] is None
assert fresh['payload']['proposal_job_id']==new_report['id'] and app.jobs.run_one(app.handlers) is None
try:app.jobs.approve(fresh['id'],actor=actor,plan_digest=fresh['plan_digest'])
except RuntimeFault as error:assert error.code=='self_approval_forbidden'
else:raise AssertionError('Self-review accepted')
reviewed=current_review(fresh);assert reviewed['state']=='queued' and reviewed['approval']['actor']==reviewer.actor
retired=app.jobs.get(old['id']);events=app.jobs.events(old['id'])
assert retired['state']=='cancelled' and retired['approval']['revoked'] and retired['payload']==old['payload'] and retired['plan_digest']==old['plan_digest']
answer={'status_row':row,'old_denied':old_denied,'fresh':fresh,'reviewed':reviewed,'old':retired,'events':events,'origin':inspect_origin()}
""",old_id=seeded['old']['id'],assessment_id=seeded['parent']['id'],old_report_id=seeded['report']['id'],update_id=case.update_id)
        self.assertEqual(observed['events'][:len(seeded['events'])],seeded['events'])
        self.assertEqual(observed['old_denied'],'package_update_reprepare_required')
        self.assertEqual(observed['origin']['provider_writes'],0)

    def test_authentic_cancel_of_retained_running_job_displays_current_state_and_never_replays(self):
        case=self.actual_profile_case()
        seeded=case.profile_child('a',r"""
queued=enqueue('intake_evidence',{'content_base64':'ZGF0YQ==','metadata':{}},'retained-running-cancel')
claimed,token=app.jobs._claim('real-retained-running',300)
assert claimed['id']==queued['id']
old=app.jobs.get(queued['id']);assert old['state']=='running'
answer={'old':old,'events':app.jobs.events(old['id']),'origin':inspect_origin()}
""")
        case.admit_update()
        observed=case.profile_child('b',r"""
from lib.axiom_runtime.package_updates import application_status,application_reprepare
old=app.jobs.get(data['old_id']);cancelled=app.jobs.cancel(old['id'],actor=actor)
assert cancelled['state']=='cancellation_requested' and cancelled['payload']==old['payload']
status=application_status(app,data['update_id'],actor=actor)
row=next(item for item in status['work'] if item['job_id']==old['id'])
assert row['state']=='cancellation_requested' and row['disposition']=='refused' and row['reason_code']=='active_claim'
try:application_reprepare(app,data['update_id'],old['id'],'never-replay-retained-active',actor=actor)
except RuntimeFault as error:denied=error.code
else:raise AssertionError('Actual retained running work replayed')
assert app.jobs.run_one(app.handlers) is None
app.jobs.recover();current=app.jobs.get(old['id']);assert current['state']=='cancellation_requested'
answer={'row':row,'denied':denied,'current':current,'events':app.jobs.events(old['id']),'origin':inspect_origin()}
""",old_id=seeded['old']['id'],update_id=case.update_id)
        self.assertEqual(observed['denied'],'package_update_source_disposition_not_replayable')
        self.assertEqual(observed['events'][:len(seeded['events'])],seeded['events'])
        self.assertEqual(observed['current']['payload'],seeded['old']['payload'])
        self.assertEqual(observed['origin']['provider_writes'],0)
