"""Synthetic provider wire -> real custody/jobs/consolidation/restore, not live ha."""
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime,timezone
import base64
import hashlib
import io
import zipfile
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

import test_axiom_runtime_measured_jobs as base
import test_axiom_runtime_consolidated_assurance as fixture
from lib.axiom_runtime import consolidated_jobs,consolidated_assurance
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import RuntimeFault,repository_identity
from lib.axiom_runtime.ci import CIRegistry
from lib.axiom_runtime.ci_providers import GitHubActionsAdapter
from lib.axiom_runtime.providers import ProviderRegistry
from lib.axiom_runtime.originals import OriginalStore


class SourceWire:
    """Explicit fake GitHub server content; all Git blob/tree hashes are real."""
    def __init__(self,wire,raw):
        self.wire=wire;self.blobs={};self.trees={};self.prefix='deployment/staging/evidence/synthetic-run-42-attempt-1/'
        deployed={'quality/traceability.json':wire.trace,'deployment/staging/compose.yml':raw['compose']}
        evidence={self.prefix+name:value for name,value in raw.items() if name!='compose'}
        evidence['deployment/staging/compose.yml']=raw['compose']
        self.commits={'a'*40:self.make_tree(deployed),'b'*40:self.make_tree(evidence),'c'*40:self.make_tree(evidence)}

    def __getattr__(self,name): return getattr(self.wire,name)

    def make_tree(self,files):
        nested={}
        for path,raw in files.items():
            target=nested;parts=path.split('/')
            for name in parts[:-1]:target=target.setdefault(name,{})
            target[parts[-1]]=raw
        def visit(value):
            entries=[]
            for name,data in value.items():
                if type(data) is dict:
                    sha=visit(data);entry={'path':name,'mode':'040000','type':'tree','sha':sha}
                else:
                    sha=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest();self.blobs[sha]=data
                    entry={'path':name,'mode':'100644','type':'blob','sha':sha,'size':len(data)}
                entries.append(entry)
            entries.sort(key=lambda row:row['path'].encode()+(b'/' if row['type']=='tree' else b''))
            raw=b''.join((row['mode'].lstrip('0')+' '+row['path']).encode()+b'\0'+bytes.fromhex(row['sha']) for row in entries)
            sha=hashlib.sha1(b'tree '+str(len(raw)).encode()+b'\0'+raw).hexdigest();self.trees[sha]={'sha':sha,'truncated':False,'tree':entries};return sha
        return visit(nested)

    def request(self,method,url,*,headers,payload=None):
        if headers.get('Authorization')!='Bearer '+self.wire.token:raise AssertionError('missing synthetic configured credential')
        suffix=urlsplit(url).path.removeprefix('/repos/'+base.fixture.REPO['path'])
        if suffix.startswith('/git/commits/'):
            commit=suffix.rsplit('/',1)[1];return {'sha':commit,'tree':{'sha':self.commits[commit]}}
        if suffix.startswith('/git/trees/'):return deepcopy(self.trees[suffix.rsplit('/',1)[1]])
        if suffix.startswith('/git/blobs/'):
            sha=suffix.rsplit('/',1)[1];raw=self.blobs[sha];return {'sha':sha,'encoding':'base64','size':len(raw),'content':base64.b64encode(raw).decode()}
        return self.wire.request(method,url,headers=headers,payload=payload)


class StagingArchiveWire:
    """Independent synthetic CI producer captures the measured subject's raws."""
    def __init__(self,wire,raw):
        self.wire=wire
        target=io.BytesIO()
        with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED) as archive:
            for name,value in raw.items():
                if name!='compose':archive.writestr('stage/'+name,value)
        content=target.getvalue();wire.archives['900']=content
        self.run=deepcopy(wire.legacy.run);self.run.update(id=77,run_attempt=2,head_sha='b'*40)
        self.artifact=deepcopy(wire.artifacts[0]);self.artifact.update(id=900,name='synthetic-staging-evidence',
            digest='sha256:'+hashlib.sha256(content).hexdigest(),size_in_bytes=len(content),
            workflow_run={'id':77,'repository_id':9,'head_sha':'b'*40})

    def __getattr__(self,name):return getattr(self.wire,name)

    def request(self,method,url,*,headers,payload=None):
        if headers.get('Authorization')!='Bearer '+self.token:raise AssertionError('missing synthetic configured credential')
        suffix=urlsplit(url).path.removeprefix('/repos/'+base.fixture.REPO['path'])
        if suffix=='/actions/runs/77/attempts/2':return deepcopy(self.run)
        if suffix=='/actions/runs/77/attempts/2/jobs':return {'jobs':[{'id':8,'run_id':77,'head_sha':'b'*40,'name':'Synthetic staging producer','status':'completed'}]}
        if suffix=='/actions/runs/77/artifacts':return {'artifacts':[deepcopy(self.artifact)]}
        return self.wire.request(method,url,headers=headers,payload=payload)


class ConsolidatedJobsTests(unittest.TestCase):
    def setUp(self):
        self.base=base.MeasuredJobsTests();self.base.setUp();self.addCleanup(self.base.doCleanups)
        self.app,self.repo,self.actor,self.folder,self.config=self.base.app,self.base.repo,self.base.actor,self.base.folder,self.base.config

    def run_job(self,*args,**kwargs):return self.base.run_job(*args,**kwargs)

    def captured(self,*,full=False,stale=False):
        measured_payload=self.base.captured(full=full);measured=self.run_job('assess_measured',measured_payload)
        parent=measured['result']['assessment']['measured_result']
        at='2026-09-16T10:06:00Z' if stale else datetime.now(timezone.utc).isoformat()
        raw=fixture.original_bytes(parent,verified_at=at)
        self.wire=SourceWire(self.base.wire,raw);token=self.folder/'provider.token'
        self.app.providers=ProviderRegistry({self.repo:{'token_file':str(token)}},self.wire)
        refs={}
        for name in sorted(consolidated_assurance.STAGING_ROLES):
            job=self.run_job('capture_scm_source',{'commit':'b'*40,'path':self.wire.prefix+name})
            refs[name]=job['result']['original_reference']
        compose=self.run_job('capture_scm_source',{'commit':'a'*40,'path':'deployment/staging/compose.yml'})
        return {'profile':consolidated_assurance.PROFILE,'measured_job_id':measured['id'],
                'staging_originals':refs,'compose_original':compose['result']['original_reference']},measured

    def test_native_full105_parent_actual14_original_capture_and16_plus16_preserve_parent(self):
        payload,parent=self.captured(full=True);saved=deepcopy(parent)
        job=self.run_job('assess_consolidated',payload);result=job['result']['assessment']['consolidated_result']
        self.assertEqual(saved,self.app.jobs.get(parent['id']))
        self.assertEqual(saved['result']['assessment']['measured_result'],result['measured_result'])
        self.assertEqual(16,result['coverage']['technical_controls']);self.assertEqual(16,result['coverage']['assurance_rows'])
        self.assertEqual(105,result['measured_result']['coverage']['original_count'])
        self.assertFalse(result['governance_acceptance']);self.assertEqual('technical_candidate',result['confidence']['qualification'])
        rows={row['control_id']:row for row in result['technical_consolidation']['controls']}
        self.assertEqual('measured',rows['DSCB-L1-REQ-013']['assessment']);self.assertEqual('partial',rows['DSCB-L1-REQ-016']['assessment'])
        self.app.originals.assert_quiescent()

    def captured_archive(self, *, extra_members=None):
        measured_payload=self.base.captured();parent=self.run_job('assess_measured',measured_payload)
        raw=fixture.original_bytes(parent['result']['assessment']['measured_result'],verified_at=datetime.now(timezone.utc).isoformat())
        extra = extra_members(raw) if extra_members else {}
        self.wire=StagingArchiveWire(SourceWire(self.base.wire,raw),{**raw, **extra});token=self.folder/'provider.token'
        self.app.providers=ProviderRegistry({self.repo:{'token_file':str(token)}},self.wire)
        profile={'provider':'github-actions','instance':'https://github.com','native_id':'9','path':self.base.repository['path'],'token_file':str(token)}
        self.app.ci=CIRegistry({self.repo:profile},adapters={'github-actions':GitHubActionsAdapter(self.wire,self.wire)})
        acquisition=self.run_job('collect_ci_originals',{'run_id':'77','attempt':2,'revision':'b'*40,'job_id':'8','artifact_id':'900'})
        compose=self.run_job('capture_scm_source',{'commit':'a'*40,'path':'deployment/staging/compose.yml'})
        payload={'profile':consolidated_assurance.PROFILE,'measured_job_id':parent['id'],
            'staging_originals':{member['name'].removeprefix('stage/'):member['reference'] for member in acquisition['result']['members']
                if member['name'].removeprefix('stage/') not in extra},
            'compose_original':compose['result']['original_reference']}
        return payload,parent,acquisition

    def test_native_ci_archive_producer_is_distinct_from_the_measured_subject_run(self):
        payload,parent,acquisition=self.captured_archive()
        job=self.run_job('assess_consolidated',payload);result=job['result']['assessment']['consolidated_result']
        self.assertEqual('42',result['measured_result']['measured_assessment']['run']['id'])
        self.assertEqual(1,result['staging_result']['deployed_subject']['source_attempt'])
        source=result['staging_result']['evidence_source'];self.assertEqual('ci_archive',source['kind'])
        self.assertEqual('77',source['binding']['ci']['run_id']);self.assertEqual(2,source['binding']['ci']['attempt'])
        self.assertEqual('b'*40,source['commit']);self.assertNotIn('evidence_repository',result['staging_result'])
        self.assertEqual(16,result['coverage']['technical_controls']);self.assertEqual(16,result['coverage']['assurance_rows'])
        self.assertEqual('not_evaluated',next(row for row in result['confidence']['checks'] if row['id']=='producer_provenance')['result'])
        consolidated_jobs.validate_snapshot(self.app,job)

    def test_ci_stage_archive_physical_closure_and_chunk_abort_precede_child_publication(self):
        payload,parent,acquisition=self.captured_archive();reference=acquisition['result']['archive_reference']
        receipt=self.app.originals.get_receipt(self.repo,reference['id'])
        blob=self.app.originals.root/'objects'/(receipt['object_id']+'.blob');saved=blob.read_bytes()
        self.app.originals.verify_closure(self.repo,reference['id'])
        before=len(self.app.evidence.list(self.repo))
        for mode,error in (('tamper','original_authentication_failed'),('missing','original_object_missing')):
            if mode=='tamper':blob.write_bytes(bytes([saved[0]^1])+saved[1:])
            else:blob.unlink()
            # Authentic metadata preparation remains independent of large-body
            # work, including when a stored archive is no longer complete.
            prepared=consolidated_jobs.prepare(self.app,self.repo,payload,actor=self.actor)
            self.app.jobs.submit('assess_consolidated',self.repo,prepared,idempotency_key='stage-archive-'+mode,actor=self.actor)
            job=self.app.jobs.run_one(self.app.handlers)
            self.assertEqual('failed',job['state']);self.assertEqual(error,job['error'])
            self.assertIsNone(job['result']);self.assertEqual(before,len(self.app.evidence.list(self.repo)))
            blob.write_bytes(saved);blob.chmod(0o600)
        prepared=consolidated_jobs.prepare(self.app,self.repo,payload,actor=self.actor)
        submitted=self.app.jobs.submit('assess_consolidated',self.repo,prepared,idempotency_key='stage-archive-cancel',actor=self.actor)
        actual=self.app.originals.verify_closure;stage_calls=[];stage_chunks=[]
        def physical(repo,identifier,*,check=lambda:None):
            if identifier!=reference['id']:return actual(repo,identifier,check=check)
            stage_calls.append(identifier)
            def during_body():
                stage_chunks.append(identifier)
                if len(stage_chunks)==2:self.app.jobs.cancel(submitted['id'],actor=self.actor)
                check()
            return actual(repo,identifier,check=during_body)
        with patch.object(self.app.originals,'verify_closure',side_effect=physical):
            job=self.app.jobs.run_one(self.app.handlers)
        self.assertEqual('cancelled',job['state']);self.assertEqual(1,len(stage_calls));self.assertEqual(2,len(stage_chunks))
        self.assertIsNone(job['result']);self.assertEqual(before,len(self.app.evidence.list(self.repo)))

    def test_old_bundle_fails_current_worker_without_historical_clock_payload(self):
        payload,_=self.captured(stale=True);job=self.run_job('assess_consolidated',payload,expected='failed')
        self.assertEqual('consolidated_staging_stale',job['error'])
        self.assertNotIn('assessment',job['result'] or {})
        for field in ('verified_at','history_mode','context','authority','path','budget','target_id'):
            with self.subTest(field=field),self.assertRaises(RuntimeFault):
                self.app.prepare_submission('assess_consolidated',self.repo,{**payload,field:'untrusted'},actor=self.actor)

    def test_declared_equal_bytes_cross_repo_and_imported_measured_lookalike_fail(self):
        payload,parent=self.captured();ref=payload['staging_originals']['query-api.log']
        with self.app.originals.open_verified(self.repo,ref['id']) as value:raw=value.stream.read()
        with self.app.originals.begin(self.repo,maximum_bytes=len(raw),actor=self.actor,idempotency_key='declared-stage',
                attempt_id='declared-stage',check=self.app.assert_operating_lease) as upload:
            upload.write(raw);facts=upload.finish()
        declared=self.run_job('import_original',{'staged_facts':facts},idempotency_key='declared-stage')
        changed=deepcopy(payload);changed['staging_originals']['query-api.log']=declared['result']['original_reference']
        with self.assertRaisesRegex(RuntimeFault,'provider_original_required'):consolidated_jobs.prepare(self.app,self.repo,changed,actor=self.actor)
        other=self.app.jobs.register_repository({**self.base.repository,'native_id':'101','path':'other/service'})['id']
        with self.assertRaises(RuntimeFault):consolidated_jobs.prepare(self.app,other,payload,actor=self.actor)
        lookalike=self.run_job('intake_evidence',{'content_base64':base64.b64encode(json.dumps(parent['result']['assessment']).encode()).decode(),'metadata':{'claim':'synthetic normalized lookalike'}})
        changed=deepcopy(payload);changed['measured_job_id']=lookalike['id']
        with self.assertRaisesRegex(RuntimeFault,'parent_invalid'):consolidated_jobs.prepare(self.app,self.repo,changed,actor=self.actor)

    def test_mixed_capture_source_and_wrong_compose_role_are_rejected(self):
        payload,_=self.captured()
        different=self.run_job('capture_scm_source',{'commit':'c'*40,'path':self.wire.prefix+'checks.txt'})
        changed=deepcopy(payload);changed['staging_originals']['checks.txt']=different['result']['original_reference']
        with self.assertRaisesRegex(RuntimeFault,'bundle_source_mismatch'):consolidated_jobs.prepare(self.app,self.repo,changed,actor=self.actor)
        changed=deepcopy(payload);changed['compose_original']=payload['staging_originals']['checks.txt']
        with self.assertRaisesRegex(RuntimeFault,'compose_subject_binding_invalid'):consolidated_jobs.prepare(self.app,self.repo,changed,actor=self.actor)
        # Same compose blob at the later evidence commit is not a new identity
        # violation. Its deployed-source membership is separately unknown.
        later=self.run_job('capture_scm_source',{'commit':'b'*40,'path':'deployment/staging/compose.yml'})
        changed=deepcopy(payload);changed['compose_original']=later['result']['original_reference']
        result=self.run_job('assess_consolidated',changed)['result']['assessment']['consolidated_result']
        self.assertEqual('not_evaluated',result['staging_result']['compose']['deployed_commit_membership'])

    def test_budget_drift_and_revoked_current_grant_prevent_publication(self):
        payload,_=self.captured();prepared=consolidated_jobs.prepare(self.app,self.repo,payload,actor=self.actor)
        before=len(self.app.evidence.list(self.repo))
        self.app.jobs.submit('assess_consolidated',self.repo,prepared,idempotency_key='consolidated-budget',actor=self.actor)
        self.app.measured_small_byte_budget=128*1024**2
        job=self.app.jobs.run_one(self.app.handlers);self.assertEqual('failed',job['state']);self.assertEqual('consolidated_binding_changed',job['error'])
        self.assertEqual(before,len(self.app.evidence.list(self.repo)));self.app.measured_small_byte_budget=64*1024**2
        prepared=consolidated_jobs.prepare(self.app,self.repo,payload,actor=self.actor)
        self.app.jobs.submit('assess_consolidated',self.repo,prepared,idempotency_key='consolidated-revoke',actor=self.actor)
        actual=consolidated_assurance.assess_consolidation
        def revoke(*args,**kwargs):
            value=actual(*args,**kwargs);self.config['oidc']['grants']['operator'].clear();return value
        with patch.object(consolidated_assurance,'assess_consolidation',side_effect=revoke):job=self.app.jobs.run_one(self.app.handlers)
        self.assertEqual('failed',job['state']);self.assertEqual('operator_authority_revoked',job['error']);self.assertEqual(before,len(self.app.evidence.list(self.repo)))

    def test_prepare_metadata_only_and_worker_parent_chunk_cancellation_or_lease_loss(self):
        payload,parent=self.captured()
        with patch.object(self.app.originals,'verify_closure',side_effect=AssertionError('prepare must not scan parent bodies')):
            prepared=consolidated_jobs.prepare(self.app,self.repo,payload,actor=self.actor)
        before=len(self.app.evidence.list(self.repo));actual=self.app.originals.verify_closure
        live=self.app.assert_operating_lease
        for mode in ('cancel','lease'):
            submitted=self.app.jobs.submit('assess_consolidated',self.repo,prepared,idempotency_key='parent-body-'+mode,actor=self.actor)
            started=[];chunks=[];lease_lost=False
            def operating():
                if lease_lost:raise RuntimeFault('synthetic_operating_lease_lost',409)
                live()
            def physical(repo,identifier,*,check=lambda:None):
                started.append(identifier)
                def during_body():
                    nonlocal lease_lost
                    chunks.append(identifier)
                    if len(chunks)==2:
                        if mode=='cancel':self.app.jobs.cancel(submitted['id'],actor=self.actor)
                        else:lease_lost=True
                    check()
                return actual(repo,identifier,check=during_body)
            with patch.object(self.app.originals,'verify_closure',side_effect=physical),patch.object(self.app,'assert_operating_lease',side_effect=operating):
                job=self.app.jobs.run_one(self.app.handlers)
            self.assertEqual('cancelled' if mode=='cancel' else 'failed',job['state'],job.get('error'))
            if mode=='lease':self.assertEqual('synthetic_operating_lease_lost',job['error'])
            self.assertEqual(1,len(started),'no further parent bodies may start after abort')
            self.assertEqual(2,len(chunks),'the real OriginalStore reached its second chunk checkpoint')
            self.assertIsNone(job['result']);self.assertEqual(before,len(self.app.evidence.list(self.repo)))
        # Default historical validation retains complete authenticated physical
        # closure. It has no current operating lease or grant requalification.
        from lib.axiom_runtime import measured_jobs
        verified=[]
        def historical(repo,identifier,*,check=lambda:None):
            verified.append(identifier);return actual(repo,identifier,check=check)
        self.config['oidc']['grants']['operator'].clear()
        with patch.object(self.app.originals,'verify_closure',side_effect=historical),patch.object(self.app,'assert_operating_lease',side_effect=AssertionError('no live historical rule')):
            measured_jobs.validate_snapshot(self.app,parent)
        self.assertGreaterEqual(len(verified),94)

    def test_publication_guard_contains_no_large_authentication_and_historical_closure_is_readonly(self):
        payload,_=self.captured();prepared=consolidated_jobs.prepare(self.app,self.repo,payload,actor=self.actor)
        self.app.jobs.submit('assess_consolidated',self.repo,prepared,idempotency_key='consolidated-guard',actor=self.actor)
        active=False;actual=self.app.originals._decrypt
        def checked(*args,**kwargs):self.assertFalse(active);return actual(*args,**kwargs)
        def handler(job,cancelled):
            original=cancelled.publication_guard
            @contextmanager
            def guard():
                nonlocal active
                with original():
                    active=True
                    try:yield
                    finally:active=False
            cancelled.publication_guard=guard
            return consolidated_jobs.execute(self.app,job,cancelled)
        with patch.object(self.app.originals,'_decrypt',side_effect=checked):job=self.app.jobs.run_one({'assess_consolidated':handler})
        self.assertEqual('succeeded',job['state'],job.get('error'))
        self.config['oidc']['grants']['operator'].clear();old=self.app.originals
        readonly=OriginalStore(old.root,old.key,deployment_id=old.deployment_id,key_id=old.key_id,
            max_original_bytes=old.max_original_bytes,quota_bytes=old.quota_bytes,create=False);self.addCleanup(readonly.close)
        view=SimpleNamespace(jobs=self.app.jobs,evidence=self.app.evidence,originals=readonly)
        from lib.axiom_runtime.snapshot_closure import validate_closure
        with patch.object(readonly,'open_verified',side_effect=AssertionError('historical scratch forbidden')),\
             patch.object(consolidated_assurance,'prepare_consolidation',side_effect=AssertionError('historical rerule forbidden')):
            validate_closure(view,job)


    def test_signed_snapshot_fresh_restore_retains_the_complete27_job_join(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        from lib.axiom_runtime.crypto import CryptographySigner,KeyRegistry,TrustKey
        from lib.axiom_runtime import streaming_snapshots
        from lib.axiom_runtime.snapshot_closure import validate_closure
        payload,parent=self.captured(full=True);job=self.run_job('assess_consolidated',payload)
        events=self.app.jobs.events(job['id']);self.app.close()
        key=MLDSA65PrivateKey.generate();private=self.folder/'consolidated-backup-private';public=self.folder/'consolidated-backup-public'
        private.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));private.chmod(0o600)
        public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
        signer=CryptographySigner(KeyRegistry({'consolidated-test':TrustKey('consolidated-test',public,'2020-01-01T00:00:00Z','2100-01-01T00:00:00Z')}))
        self.config['streaming_snapshot']={'max_bytes':128*1024**2}
        options={'deployment_id':'measured-jobs-test','runtime_revision':'a'*40,'snapshot_id':'consolidated-chain',
            'encryption_key':__import__('os').urandom(32),'signer':signer,'key_id':'consolidated-test','private_key_path':private,'validate_closure':validate_closure}
        context=streaming_snapshots.snapshot_context(self.config,**{name:options[name] for name in ('deployment_id','runtime_revision','snapshot_id')},signing_key_id=options['key_id'])
        bundle=self.folder/'consolidated-chain.axs';streaming_snapshots.backup_runtime(self.config,bundle,**options)
        target={**self.config,'state_root':str(self.folder/'restored-consolidated')}
        restored=streaming_snapshots.restore_runtime(target,bundle,expected_context=context,encryption_key=options['encryption_key'],verifier=signer,validate_closure=validate_closure)
        self.assertEqual(27,restored['jobs']);app=create_runtime(target);self.addCleanup(app.close)
        self.assertEqual(job,app.jobs.get(job['id']));self.assertEqual(parent,app.jobs.get(parent['id']));self.assertEqual(events,app.jobs.events(job['id']))
        validate_closure(app,job)


    def test_metadata_snapshot_option_avoids_bodies_and_historical_default_preserves_cancel(self):
        payload, _ = self.captured(); job = self.run_job('assess_consolidated', payload)
        with patch.object(self.app.originals, 'verify_closure', side_effect=AssertionError('metadata-only body read')):
            consolidated_jobs.validate_snapshot(self.app, job, verify_originals=False)
        from lib.axiom_runtime.contracts import JobCancelled
        calls = []
        real = self.app.originals.verify_closure
        def physical(repo, identifier, *, check=lambda: None):
            calls.append(identifier)
            check()
            return real(repo, identifier, check=check)
        def stop():
            if calls: raise JobCancelled(cleanup_confirmed=True)
            return False
        with patch.object(self.app.originals, 'verify_closure', side_effect=physical), self.assertRaises(JobCancelled):
            consolidated_jobs.validate_snapshot(self.app, job, check=stop)
        self.assertEqual(1, len(calls))
        with patch.object(self.app, 'assert_operating_lease', side_effect=AssertionError('historical live authority')):
            consolidated_jobs.validate_snapshot(self.app, job)


if __name__=='__main__':unittest.main()
