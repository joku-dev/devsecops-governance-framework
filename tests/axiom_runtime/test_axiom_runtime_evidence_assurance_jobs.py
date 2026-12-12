"""Real receipt/job joins for typed verification; synthetic provider wire only."""
from copy import deepcopy
from dataclasses import replace
import base64
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import test_axiom_runtime_ci_artifacts as ci_fixtures
from test_axiom_runtime_ci import REPOSITORY, REVISION, SELECTOR
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.ci import CIRegistry
from lib.axiom_runtime.ci_providers import GitHubActionsAdapter, GitLabCIAdapter
from lib.axiom_runtime.contracts import JobCancelled, RuntimeFault, digest, principal_key
from lib.axiom_runtime.crypto import CryptographySigner, KeyRegistry, TrustKey, canonical_bytes
from lib.axiom_runtime import evidence_assurance_jobs as adapter


class EvidenceAssuranceJobsTests(unittest.TestCase):
    setUp = ci_fixtures.RuntimeCIArtifactTests.setUp
    runtime_config = ci_fixtures.RuntimeCIArtifactTests.runtime_config
    system = ci_fixtures.RuntimeCIArtifactTests.system

    def scan(self, **changes):
        value = {'scanner': {'name':'trivy','version':'1.2.3'}, 'max_severity':'high',
            'produced_at':'2026-12-10T09:00:00Z','artifact':'selected-tested-subject',
            'findings':[{'id':'SYNTHETIC-CVE-1','severity':'HIGH'}]}
        return json.dumps({**value,**changes}).encode()

    def application(self):
        _,_,_,profile = self.system()
        return self.new_app(profile)

    def new_app(self,profile):
        self.app_sequence=getattr(self,'app_sequence',0)+1
        config=self.runtime_config(profile);config['state_root']=str(self.root/('state-'+str(self.app_sequence)))
        app=create_runtime(config);self.addCleanup(app.close)
        return app

    def declared(self, *, scan=None, metadata=None):
        app = self.application()
        scan = app.evidence.put(self.repository_id,self.scan() if scan is None else scan,metadata or {'origin':'declared-test'})
        subject = app.evidence.put(self.repository_id,b'ACTUAL-SELECTED-SUBJECT',{})
        return app, {'profile':adapter.PROFILE,'scan_evidence_id':scan['id'],
                     'subject_evidence_id':subject['id'],'revision':REVISION}

    def capture(self, provider='gitlab-ci', *, scan=None):
        raw = ci_fixtures.archive_bytes([('security/scan.json',self.scan() if scan is None else scan),
                                        ('dist/subject.bin',b'ACTUAL-SELECTED-SUBJECT')])
        registry,wire,_,profile = self.system(provider,raw=raw)
        if provider == 'github-actions':wire.run['event']='pull_request'
        app = self.new_app(profile);app.ci=registry
        prepared=app.prepare_submission('collect_ci',self.repository_id,
            {**SELECTOR,'job_id':'7','artifact_id':'7' if provider=='gitlab-ci' else '9'})
        app.jobs.submit('collect_ci',self.repository_id,prepared,idempotency_key='capture',actor=principal_key('https://identity.example','operator'))
        job=app.jobs.run_one(app.handlers);self.assertEqual(job['state'],'succeeded',job.get('error'))
        members={item['name']:item for item in job['result']['members']}
        payload={'profile':adapter.PROFILE,'scan_evidence_id':members['security/scan.json']['evidence_id'],
                 'subject_evidence_id':members['dist/subject.bin']['evidence_id'],'revision':REVISION}
        return app,payload,job

    def run_verification(self,app,payload,key='verify'):
        prepared=app.prepare_submission('verify_evidence',self.repository_id,payload)
        job=app.jobs.submit('verify_evidence',self.repository_id,prepared,idempotency_key=key,
            actor=principal_key('https://identity.example','operator'))
        finished=app.jobs.run_one(app.handlers)
        self.assertEqual(finished['id'],job['id']);self.assertEqual(finished['state'],'succeeded',finished.get('error'))
        return finished

    @staticmethod
    def checks(job):
        return {row['id']:row for row in job['result']['verification']['typed_result']['trust']['checks']}

    def test_declared_raw_receipts_reach_actual_typed_service_and_immutable_result(self):
        app,payload=self.declared(metadata={'origin':'provider_observed_acquisition','producer_provenance':'verified','checks':[{'result':'pass'}]})
        job=self.run_verification(app,payload)
        result=job['result'];wrapper=result['verification'];typed=wrapper['typed_result']
        raw,receipt=app.evidence.get(self.repository_id,result['verification_evidence_id'])
        self.assertEqual(raw,canonical_bytes(wrapper))
        self.assertEqual(receipt['metadata']['origin'],'evidence_assurance')
        self.assertEqual(typed['observations']['subject_binding']['mode'],'selected_receipt_pair')
        self.assertFalse(typed['observations']['subject_binding']['scanner_attested'])
        self.assertEqual(self.checks(job)['producer_run_resolved']['result'],'not_evaluated')
        self.assertFalse(wrapper['blocking_authorized'])
        self.assertNotIn('evaluation',result)
        adapter.validate_snapshot(SimpleNamespace(jobs=app.jobs,evidence=app.evidence),job)

    def test_both_builtin_provider_collectors_join_original_archive_members(self):
        for provider in ('gitlab-ci','github-actions'):
            with self.subTest(provider=provider):
                app,payload,capture=self.capture(provider)
                if provider=='github-actions':payload['revision']='b'*40
                job=self.run_verification(app,payload)
                typed=job['result']['verification']['typed_result']
                self.assertEqual(typed['observations']['subject_binding']['mode'],'shared_acquisition')
                self.assertFalse(typed['observations']['subject_binding']['scanner_attested'])
                checks=self.checks(job)
                self.assertEqual(checks['commit_matches_run']['result'],'not_evaluated' if provider=='github-actions' else 'pass')
                self.assertEqual(checks['artifact_belongs_to_run']['result'],'not_evaluated' if provider=='github-actions' else 'pass')
                adapter.validate_snapshot(SimpleNamespace(jobs=app.jobs,evidence=app.evidence),job)

    def test_same_bytes_and_copied_acquisition_metadata_do_not_transfer_custody(self):
        app,payload,_=self.capture()
        raw,original=app.evidence.get(self.repository_id,payload['scan_evidence_id'])
        forged=app.evidence.put(self.repository_id,raw,original['metadata'])
        with self.assertRaisesRegex(RuntimeFault,'custody_mismatch'):
            adapter.prepare(app,self.repository_id,{**payload,'scan_evidence_id':forged['id']})
        declared=app.evidence.put(self.repository_id,raw,{})
        prepared=adapter.prepare(app,self.repository_id,{**payload,'scan_evidence_id':declared['id']})
        _,context,_=adapter._load(app,self.repository_id,prepared,lambda:False)
        self.assertIsNone(context['acquisitions']['scan'])
        self.assertIsNotNone(context['acquisitions']['subject'])

    def test_missing_original_archive_and_wrong_tested_revision_are_rejected(self):
        app,payload,capture=self.capture()
        with self.assertRaisesRegex(RuntimeFault,'tested_revision_mismatch'):
            adapter.prepare(app,self.repository_id,{**payload,'revision':'b'*40})
        archive=capture['result']['archive_evidence_id']
        for file in app.evidence.root.rglob(archive+'.receipt'):file.unlink()
        with self.assertRaises(ValueError):adapter.prepare(app,self.repository_id,payload)

    def test_known_raw_context_and_pipeline_claim_conflicts_fail_before_typed_receipt(self):
        for change in ({'context':{'ci':{'run_id':'999'}}},
                       {'pipeline':{'pipeline_run_id':'999'}},
                       {'source':{'run_attempt':7}},
                       {'source':{'repository_id':'other/repository'}},
                       {'context':{'revision':{'tested':'b'*40}}}):
            with self.subTest(change=change):
                app,payload,_=self.capture(scan=self.scan(**change))
                before=len(app.evidence.list(self.repository_id))
                with self.assertRaisesRegex(RuntimeFault,'ci_claim_mismatch'):adapter.prepare(app,self.repository_id,payload)
                self.assertEqual(len(app.evidence.list(self.repository_id)),before)

    def test_subject_from_another_capture_run_or_bound_job_is_not_joined(self):
        for field,value,reason in [('run_id','999','pair_context'),('job_id','88','pair_job')]:
            with self.subTest(field=field):
                app,payload,capture=self.capture()
                original_get=app.jobs.get
                # Model a separately authenticated completed capture and its exact
                # receipts, while retaining actual archive/member bytes.
                changed=deepcopy(capture)
                changed['id']='job_'+'e'*32
                changed['payload'][field]=value
                acquisition=changed['result']['acquisition'];acquisition['capture_job_id']=changed['id']
                if field=='run_id':
                    acquisition['ci']['run_id']=value;acquisition['artifact']['run_id']=value
                else:
                    acquisition['requested_job']['id']=value;acquisition['artifact']['job_id']=value
                archive_raw,_=app.evidence.get(self.repository_id,capture['result']['archive_evidence_id'])
                archive=app.evidence.put(self.repository_id,archive_raw,{**acquisition,'role':'original_archive'})
                changed['result']['archive_evidence_id']=archive['id']
                subject_raw,_=app.evidence.get(self.repository_id,payload['subject_evidence_id'])
                subject=app.evidence.put(self.repository_id,subject_raw,{**acquisition,'role':'archive_member','member':'dist/subject.bin','archive_evidence_id':archive['id']})
                changed['result']['members']=[{'name':'dist/subject.bin','evidence_id':subject['id'],'content_digest':subject['content_digest'],'verification':subject['verification']}]
                with patch.object(app.jobs,'get',side_effect=lambda key: changed if key==changed['id'] else original_get(key)):
                    with self.assertRaisesRegex(RuntimeFault,reason):
                        adapter.prepare(app,self.repository_id,{**payload,'subject_evidence_id':subject['id']})

    def test_missing_and_foreign_receipts_are_neutral_not_found(self):
        app,payload=self.declared()
        foreign=app.evidence.put('unrelated-private-repository',self.scan(),{})
        for identifier in ('0'*32,foreign['id']):
            with self.subTest(identifier=identifier):
                with self.assertRaises(RuntimeFault) as caught:
                    adapter.prepare(app,self.repository_id,{**payload,'scan_evidence_id':identifier})
                self.assertEqual(caught.exception.code,'assurance_evidence_not_found')
                self.assertEqual(caught.exception.status,404)

    def test_broken_stored_blob_is_integrity_failure_not_missing_input(self):
        app,payload=self.declared()
        _,receipt=app.evidence.get(self.repository_id,payload['scan_evidence_id'])
        blob=app.evidence.root/'blobs'/(receipt['content_digest']['value']+'.blob')
        blob.unlink()
        with self.assertRaises(RuntimeFault) as caught:
            adapter.prepare(app,self.repository_id,payload)
        self.assertEqual(caught.exception.code,'assurance_evidence_integrity_invalid')
        self.assertEqual(caught.exception.status,409)

    def test_prepare_execution_rechecks_receipt_ids_and_parent_graph(self):
        app,payload=self.declared();prepared=adapter.prepare(app,self.repository_id,payload)
        raw,original=app.evidence.get(self.repository_id,payload['subject_evidence_id'])
        other=app.evidence.put(self.repository_id,raw,original['metadata'])
        with self.assertRaisesRegex(RuntimeFault,'input_changed'):
            adapter.execute(app,{'id':'job_'+'f'*32,'repository_id':self.repository_id,
                'payload':{**prepared,'subject_evidence_id':other['id']}},lambda:False)

    def test_cancellation_and_lost_operating_lease_prevent_result_write(self):
        app,payload=self.declared();prepared=adapter.prepare(app,self.repository_id,payload)
        job={'id':'job_'+'f'*32,'repository_id':self.repository_id,'payload':prepared}
        count=len(app.evidence.list(self.repository_id))
        with self.assertRaises(JobCancelled):adapter.execute(app,job,lambda:True)
        original=app.assert_operating_lease;visits=[]
        def guard():
            visits.append(True)
            if len(visits)>1:raise RuntimeFault('runtime_operating_lease_lost',503)
            return original()
        with patch.object(app,'assert_operating_lease',side_effect=guard):
            with self.assertRaisesRegex(RuntimeFault,'lease_lost'):adapter.execute(app,job,lambda:False)
        self.assertEqual(len(app.evidence.list(self.repository_id)),count)

    def test_prepared_source_binding_changes_fail_before_store(self):
        app,payload=self.declared();prepared=adapter.prepare(app,self.repository_id,payload)
        prepared['domain_binding']={**prepared['domain_binding'],'context_digest':'0'*128}
        count=len(app.evidence.list(self.repository_id))
        with self.assertRaisesRegex(RuntimeFault,'binding_changed'):
            adapter.execute(app,{'id':'job_'+'f'*32,'repository_id':self.repository_id,'payload':prepared},lambda:False)
        self.assertEqual(len(app.evidence.list(self.repository_id)),count)

    def test_signature_revocation_affects_new_execution_not_historic_snapshot_closure(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        app=self.application();private=MLDSA65PrivateKey.generate()
        private_path=self.root/'signer-private.pem';public_path=self.root/'signer-public.pem'
        private_path.write_bytes(private.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));private_path.chmod(0o600)
        public_path.write_bytes(private.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
        key=TrustKey('test-signer',public_path,'2020-01-01T00:00:00Z','2100-01-01T00:00:00Z')
        signer=CryptographySigner(KeyRegistry({key.key_id:key}));app.evidence.signer=signer
        raw=self.scan();signature=signer.sign(raw,{'repository_id':self.repository_id,'metadata':{}},key_id=key.key_id,private_key_path=private_path)
        scan=app.evidence.put(self.repository_id,raw,{},signature=signature)
        subject=app.evidence.put(self.repository_id,b'SUBJECT',{})
        payload={'profile':adapter.PROFILE,'scan_evidence_id':scan['id'],'subject_evidence_id':subject['id'],'revision':REVISION}
        historic=self.run_verification(app,payload)
        prepared=adapter.prepare(app,self.repository_id,payload)
        app.evidence.signer=CryptographySigner(KeyRegistry({key.key_id:replace(key,revoked=True)}))
        with self.assertRaisesRegex(RuntimeFault,'binding_changed'):
            adapter.execute(app,{'id':'job_'+'f'*32,'repository_id':self.repository_id,'payload':prepared},lambda:False)
        adapter.validate_snapshot(SimpleNamespace(jobs=app.jobs,evidence=app.evidence),historic)

    def test_snapshot_rejects_missing_or_substituted_derived_result_receipt(self):
        app,payload=self.declared();job=self.run_verification(app,payload)
        changed=deepcopy(job);changed['result']['verification']['blocking_authorized']=True
        with self.assertRaisesRegex(RuntimeFault,'result_binding_mismatch'):
            adapter.validate_snapshot(SimpleNamespace(jobs=app.jobs,evidence=app.evidence),changed)
        identifier=job['result']['verification_evidence_id']
        for file in app.evidence.root.rglob(identifier+'.receipt'):file.unlink()
        with self.assertRaises(ValueError):adapter.validate_snapshot(SimpleNamespace(jobs=app.jobs,evidence=app.evidence),job)

    def test_extra_authority_fields_and_prior_typed_outputs_are_not_raw_scan_inputs(self):
        app,payload=self.declared()
        with self.assertRaisesRegex(RuntimeFault,'request_invalid'):adapter.prepare(app,self.repository_id,{**payload,'produced_at':'2026-01-01T00:00:00Z'})
        job=self.run_verification(app,payload)
        with self.assertRaises(RuntimeFault):adapter.prepare(app,self.repository_id,{**payload,'scan_evidence_id':job['result']['verification_evidence_id']})


if __name__=='__main__':unittest.main()
