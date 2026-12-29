"""SYNTHETIC signed formal generations through actual native queued execution."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from source_lineage_fixture import NativeLineageFixture, OPA


class NativeSourceLineageTests(NativeLineageFixture):
    def test_repository_model_missing_before_queue_and_before_worker_cannot_hide_a_finding(self):
        from source_lineage_fixture import input_fixture

        value = input_fixture.bundle()
        value['payload']['traceability']['testcases_linked'] = False
        intake = self.native('intake', bundle=value)['job']
        evidence_id = intake['result']['id']

        def check_traceability():
            job = self.native('assess', evidence_id=evidence_id)['job']
            self.assertEqual(job['state'], 'succeeded')
            evaluation = job['result']['evaluation']
            self.assertEqual(evaluation['summary']['total_controls'], 46)
            trace, = [r for r in evaluation['controls'] if r['control_id'] == 'DSCB-L1-REQ-001']
            self.assertEqual(trace['status'], 'fail')
            self.assertFalse(job['result']['governance_acceptance'])
            self.assertFalse(job['result']['blocking_authorized'])
            return job

        original = check_traceability()
        queued = self.native('queue', evidence_id=evidence_id)['job']
        for level in ('l1', 'l3', 'l2', 'gov'):
            with self.subTest(level=level):
                path = self.f.root / 'model/controls' / f'dscb-{level}.yaml'
                hidden = path.rename(self.f.proofs / path.name)
                try:
                    self.assertEqual(self.native('queue', evidence_id=evidence_id),
                                     {'fault': 'assessment_model_invalid'})
                    if level == 'l1':
                        failed = self.native('run')['job']
                        self.assertEqual(failed['id'], queued['id'])
                        self.assertEqual(failed['state'], 'failed')
                        self.assertEqual(failed['error'], 'assessment_model_invalid')
                        self.assertIsNone(failed['result'])
                finally:
                    hidden.rename(path)
        self.assertEqual(check_traceability()['payload']['binding'], original['payload']['binding'])
        self.native('snapshot_closure', job_id=original['id'])

    def test_structural_source_import_signed_owner_policy_and_native_effect_are_one_causal_chain(self):
        import base64
        import hashlib
        from lib.axiom_runtime.crypto import canonical_bytes

        initial = self.assess('pass')
        raw = (b'[DSCB-L1-REQ-003] Branch protection MUST retain:\n'
               b'- two reviewers\n- an immutable receipt\n')
        source_id = 'SYNTHETIC-STRUCTURAL-001'
        path = 'docs/governance/source-documents/SYNTHETIC-structural.md'
        imported = self.native('source_import', payload={'source_id': source_id, 'format': 'markdown',
            'source_path': path, 'version': '1', 'content_base64': base64.b64encode(raw).decode()})['job']
        self.assertEqual(imported['state'], 'succeeded', imported)
        self.assertEqual(imported['result']['authority'], 'candidate')
        self.assertFalse(imported['result']['derivation_authorized'])
        self.history.append(imported)
        # A separate, explicitly synthetic reviewed register input. Candidate
        # runtime import itself has no source-promotion or policy authority.
        self.f.write(path, raw.decode())
        register = self.f.load(self.f.register)
        register['documents'].append({'id': source_id, 'status': 'approved', 'source_path': path,
            'owner': 'SYNTHETIC-owner', 'version': '1', 'governance_domains': ['devsecops']})
        self.f.save(self.f.register, register)
        identity = 'RLC-SYNTHETIC-STRUCTURAL'
        self.f.call('import-source', '--case-id', identity, '--source-id', source_id,
                    '--source-adapter', 'documents-v2')
        case_name = 'model/requirements/lifecycle-cases/' + identity + '.json'
        case = self.f.load(case_name)
        parsed = imported['result']['source']['parsed']
        self.assertEqual(case['source']['source_sha256'], imported['result']['source']['source_sha256'])
        self.assertEqual(case['source']['extraction']['parsed_sha256'], hashlib.sha256(canonical_bytes(parsed)).hexdigest())
        self.assertEqual(case['proposals'][0]['statement'], parsed['requirements'][0]['statement'])
        decision = ['decide', '--case-id', identity, '--proposal-id', identity + '-P0001',
            '--disposition', 'approve', '--classification', 'change', '--target', 'GRQ-000001',
            '--decided-by', 'SYNTHETIC-owner', '--decision-role', 'governance-owner',
            '--rationale', 'SYNTHETIC owner reviews every structural clause', '--authorized-derivation', 'policies']
        self.f.call(*decision)
        self.f.call(*self.activation(identity))
        self.assertEqual(self.f.load(self.f.catalog)['requirements'][0]['revisions'][-1]['statement'],
                         parsed['requirements'][0]['statement'])
        self.apply(self.formal.signed(self.formal.packet('OPA-SYNTHETIC-STRUCTURAL', ref='GRQ-000001@rev3')))
        changed = self.assess('fail')
        manifest = self.native('manifest', evidence_id=changed['payload']['binding']['lineage']['manifest_reference'])['job']
        origin = manifest['metadata']['lineage']['edges'][0]['origins'][0]
        self.assertEqual(origin['case_id'], identity)
        self.assertEqual(origin['source_id'], source_id)
        self.assertEqual(origin['source_sha256'], case['source']['source_sha256'])
        self.assertEqual(origin['version_basis'], 'signed_admission')
        # The lifecycle validator reopens marked v2 cases, rather than accepting
        # a shortened projection merely because its original-file digest matches.
        valid = (self.f.root / case_name).read_bytes()
        case = self.f.load(case_name)
        case['proposals'][0]['statement'] = 'Branch protection MUST retain:'
        self.f.write(case_name, json.dumps(case))
        self.formal.validate(expected=1)
        (self.f.root / case_name).write_bytes(valid)
        self.formal.validate()
        for job in (initial, changed): self.native('snapshot_closure', job_id=job['id'])
        self.preserved_jobs()

    def test_signed_derivation_of_legacy_canonical_basis_remains_explicitly_incomplete(self):
        # Reconstruct the fixture's historical adopted revision before any new
        # owner action. The derivation below is then genuinely signed/executed.
        catalog=self.f.load(self.f.catalog)
        requirement=catalog['requirements'][0]
        requirement['active_revision']=1
        requirement['revisions']=requirement['revisions'][:1]
        requirement['revisions'][0].update(status='effective',effective_until=None)
        self.f.save(self.f.catalog,catalog)
        case_path=self.f.root/self.f.case
        case=json.loads(case_path.read_text())
        case['status']='decision_required'
        for proposal in case['proposals']:proposal.update(decision=None,activation=None)
        case_path.write_text(json.dumps(case))
        for path in (self.f.root/'model/requirements/owner-approvals').glob('*.json'):path.unlink()
        original=self.assess('pass')
        self.apply(self.formal.signed(self.formal.packet('OPA-SYNTHETIC-LEGACY',ref='GRQ-000001@rev1')))
        changed=self.assess('fail')
        binding=changed['payload']['binding']
        self.assertEqual(binding['lineage']['completeness'],'incomplete')
        manifest=self.native('manifest',evidence_id=binding['lineage']['manifest_reference'])['job']['metadata']['lineage']
        self.assertEqual(manifest['edges'][0]['status'],'signed_derivation_legacy_requirement')
        origin=manifest['edges'][0]['origins'][0]
        self.assertEqual(origin['version_basis'],'unrecorded')
        self.assertIsNone(origin['source_version'])
        register=self.f.load(self.f.register);register['documents'][0]['version']='3'
        self.f.save(self.f.register,register)
        fresh=self.native('stable_prepare',evidence_id=self.evidence_id)['job']['binding']
        current=self.native('manifest',evidence_id=fresh['lineage']['manifest_reference'])['job']['metadata']['lineage']
        self.assertEqual(current['edges'][0]['origins'][0],origin)
        self.assertEqual(manifest['complete_items'],[])
        self.native('snapshot_closure',job_id=changed['id'])
        raw=case_path.read_bytes();case=json.loads(raw);case['proposals'][0]['statement']+=' unsigned mutation'
        case_path.write_text(json.dumps(case))
        self.assertIn('fault',self.native('stable_prepare',evidence_id=self.evidence_id))
        case_path.write_bytes(raw)
        self.native('snapshot_closure',job_id=changed['id'])
        self.assertNotEqual(original['payload']['binding']['lineage'],binding['lineage'])
        self.preserved_jobs()

    def test_signed_generation_return_to_same_policy_refuses_old_job_and_retains_history(self):
        initial=self.assess('pass')
        first=initial['payload']['binding']
        self.assertEqual(first['version'],2)
        self.assertEqual(first['lineage']['completeness'],'incomplete')
        stable=self.native('stable_prepare',evidence_id=self.evidence_id)['job']
        self.assertTrue(stable['store_bytes_unchanged'])
        self.assertEqual(stable['binding'],first)
        stale=self.native('queue',evidence_id=self.evidence_id)['job']
        self.apply(self.formal.signed(self.formal.packet()))
        # Preserve the prepared stale job until after the corrective generation;
        # another actual assessment is run through its own queue after stale.
        changed=self.native('stable_prepare',evidence_id=self.evidence_id)['job']['binding']
        self.assertNotEqual(first['source_digest'],changed['source_digest'])
        self.assert_signed_control(changed)
        self.f.call(*self.new_case('ROLLBACK'))
        self.f.call(*self.activation('RLC-ROLLBACK'))
        self.apply(self.formal.signed(self.formal.packet('OPA-SYNTHETIC-ROLLBACK',
                   policy=self.formal.original_policy,ref='GRQ-000001@rev3')))
        refused=self.native('run')['job']
        self.assertEqual(refused['id'],stale['id']);self.assertEqual(refused['state'],'failed')
        self.assertEqual(refused['error'],'assessment_binding_changed');self.assertIsNone(refused['result'])
        corrected=self.assess('pass');last=corrected['payload']['binding']
        self.assertEqual(first['source_digest'],last['source_digest'])
        self.assertNotEqual(first['lineage']['lineage_digest'],last['lineage']['lineage_digest'])
        self.assert_signed_control(last)
        manifest=self.native('manifest',evidence_id=last['lineage']['manifest_reference'])['job']
        self.assertEqual(manifest['metadata']['lineage']['edges'][0]['requirement_ref'],'GRQ-000001@rev3')
        # Historical custody survives actual removal of the old owner's current
        # authority; it must not read today's authority/catalog/source files.
        config=self.f.root/'config/requirement-owner-authority.json'
        config.write_text(json.dumps({'schema_version':1,'authority_ref':'model/requirements/owner-authorities/00000002.json'}))
        authority=self.f.root/'model/requirements/owner-authorities/00000001.json'
        successor=json.loads(authority.read_text());successor['principals'][0]['groups']=['SYNTHETIC-unrelated']
        (authority.parent/'00000002.json').write_text(json.dumps(successor))
        (self.f.root/self.formal.policy).write_text('# unrelated later current source\n')
        for job in [initial,corrected]:
            recorded=self.native('lineage',job_id=job['id'])['job']
            self.assertEqual(recorded,job['payload']['binding']['lineage'])
            self.native('snapshot_closure',job_id=job['id'])
        self.preserved_jobs()

    def test_actual_signed_pass_fail_pass_and_invalid_declared_receipts_refuse_before_capture(self):
        initial=self.assess('pass')
        self.apply(self.formal.signed(self.formal.packet()))
        changed=self.assess('fail')
        binding=changed['payload']['binding']
        self.assert_signed_control(binding)
        manifest=self.native('manifest',evidence_id=binding['lineage']['manifest_reference'])['job']['metadata']['lineage']
        self.assertEqual(manifest['edges'][0]['origins'][0]['source_version'],'2')
        self.assertEqual(manifest['edges'][0]['origins'][0]['version_basis'],'signed_admission')
        register_path=self.f.root/self.f.register;ledger_path=self.f.root/self.f.ledger
        register_raw=register_path.read_bytes();ledger_raw=ledger_path.read_bytes()
        original=self.f.root/self.f.source;original_raw=original.read_bytes()
        new_path='docs/governance/source-documents/SYNTHETIC-policy-v3.md'
        self.f.write(new_path,'[DSCB-L1-REQ-003] SYNTHETIC later candidate; not effective policy.\n')
        register=self.f.load(self.f.register);register['documents'][0].update(
            version='3',status='candidate',source_path=new_path)
        self.f.save(self.f.register,register)
        ledger=self.f.load(self.f.ledger)
        import hashlib
        ledger['sources'][0].update(source_version='3',source_path=new_path,
            document_sha256=hashlib.sha256((self.f.root/new_path).read_bytes()).hexdigest())
        self.f.save(self.f.ledger,ledger)
        self.assertEqual(self.native('stable_prepare',evidence_id=self.evidence_id)['job']['binding'],binding,
                         'Later registered candidate must not replace effective signed source version2')
        original.unlink()
        unavailable=self.native('stable_prepare',evidence_id=self.evidence_id)
        self.assertIn('fault',unavailable,'Missing old original must not fall back to registered candidate3')
        original.write_bytes(original_raw);register_path.write_bytes(register_raw);ledger_path.write_bytes(ledger_raw)
        case_path=self.f.root/self.f.case;case_raw=case_path.read_bytes()
        case=json.loads(case_raw);case['proposals'][0]['statement']='SYNTHETIC unsigned changed proposal'
        case_path.write_text(json.dumps(case))
        self.assertIn('fault',self.native('stable_prepare',evidence_id=self.evidence_id))
        case_path.write_bytes(case_raw)
        owner_receipt=next((self.f.root/'model/requirements/owner-approvals').glob('*.json'))
        owner_raw=owner_receipt.read_bytes();owner_receipt.unlink()
        self.assertIn('fault',self.native('stable_prepare',evidence_id=self.evidence_id))
        owner_receipt.write_bytes(owner_raw)
        case=json.loads(case_raw);case['proposals'][0]['activation']=None
        case_path.write_text(json.dumps(case))
        self.assertIn('fault',self.native('stable_prepare',evidence_id=self.evidence_id))
        case_path.write_bytes(case_raw)
        mapping=self.f.root/self.formal.artifacts;mapping_raw=mapping.read_bytes()
        entries=self.f.load(self.formal.artifacts)
        fork=deepcopy(entries['entries'][-1]);fork['id']='RTA-000999';entries['entries'].append(fork)
        self.f.save(self.formal.artifacts,entries)
        self.assertEqual(self.native('stable_prepare',evidence_id=self.evidence_id)['fault'],
                         'assessment_lineage_successor_invalid')
        mapping.write_bytes(mapping_raw)
        receipt=next((self.f.root/'model/requirements/derivation-approvals').glob('*.json'))
        raw=receipt.read_bytes()
        for fault in ('missing','signature','group'):
            with self.subTest(fault=fault):
                if fault=='missing':receipt.unlink()
                else:
                    value=json.loads(raw)
                    if fault=='signature':value['signature']='AAAA'
                    else:value['payload']['owner_group']='SYNTHETIC-wrong-group'
                    receipt.write_text(json.dumps(value))
                result=self.native('stable_prepare',evidence_id=self.evidence_id)
                self.assertIn('fault',result);self.assertTrue(result['fault'].startswith('assessment_lineage_'))
                receipt.write_bytes(raw)
        self.f.call(*self.new_case('CORRECTIVE'));self.f.call(*self.activation('RLC-CORRECTIVE'))
        self.apply(self.formal.signed(self.formal.packet('OPA-SYNTHETIC-CORRECTIVE',
                   policy=self.formal.original_policy,ref='GRQ-000001@rev3')))
        corrected=self.assess('pass')
        self.assertEqual(initial['payload']['binding']['source_digest'],corrected['payload']['binding']['source_digest'])
        self.assertNotEqual(initial['payload']['binding']['lineage'],corrected['payload']['binding']['lineage'])
        self.preserved_jobs()


@unittest.skipUnless(OPA.is_file(), 'Pinned OPA required')
class NativeLineageFullScopeTests(unittest.TestCase):
    def setUp(self):
        import test_axiom_runtime_native_domain_intake as fixture
        self.f=fixture.NativeDomainIntakeFixture(methodName='runTest');self.f.setUp();self.addCleanup(self.f.doCleanups)

    def test_complete46_and_arch11_report_intake_history_keep_bounded_resolvable_lineage(self):
        from lib.axiom_runtime import source_lineage as lineage,native_result_intake as intake
        from lib import native_manual_domain_result as core
        from lib.axiom_runtime.contracts import canonical_json
        for domain,count in [('devsecops',46),('architecture',11)]:
            with self.subTest(domain=domain):
                report=self.f.create_report(domain=domain,profile='repository-model')
                parent=self.f.parent;binding=parent['payload']['binding']
                self.assertEqual(binding['version'],2);self.assertEqual(binding['lineage']['selected_items'],count)
                self.assertEqual(binding['lineage']['completeness'],'incomplete')
                receipt=self.f.app.get_evidence(self.f.repo,binding['lineage']['manifest_reference'])
                self.assertLessEqual(len(canonical_json({'evidence':receipt}).encode()),lineage.HTTP_CAP)
                self.assertEqual(len(receipt['metadata']['lineage']['selected_ids']),count)
                completed=self.f.run_intake(report)
                self.assertEqual(completed['state'],'succeeded')
                intake.validate_snapshot(self.f.app,completed)
                record=intake.read(self.f.app,completed)
                self.assertEqual(record['profile'],'repository-model')
                lineage.validate_job(self.f.app,parent)
        page=intake.history(self.f.app,self.f.repo,profile=core.PROFILE)
        self.assertEqual(len(page['entries']),2);self.assertFalse(page['official_latest'])
        self.assertEqual(self.f.wire.writes,[])

    def test_metadata_prepare_checks_manifest_and_children_without_claiming_body_closure(self):
        from unittest.mock import patch
        from lib.axiom_runtime import source_lineage as lineage,domain_reports as reports
        from lib.axiom_runtime.contracts import RuntimeFault
        parent=self.f.create_parent();binding=parent['payload']['binding']
        receipt=self.f.app.get_evidence(self.f.repo,binding['lineage']['manifest_reference'])
        request={'evaluation_job_id':parent['id'],'export_profile':reports.PROFILE}
        with patch.object(self.f.app.evidence,'get',side_effect=AssertionError('metadata prepare read body')):
            self.f.app.prepare_submission('prepare_proposal',self.f.repo,request,actor=self.f.actor)
            ids=[receipt['id'],receipt['metadata']['lineage']['documents'][0]['id']]
            for identifier in ids:
                path=next(self.f.app.evidence.root.rglob(identifier+'.receipt'));raw=path.read_bytes()
                try:
                    path.unlink()
                    with self.assertRaises(RuntimeFault):
                        self.f.app.prepare_submission('prepare_proposal',self.f.repo,request,actor=self.f.actor)
                finally:path.write_bytes(raw);path.chmod(0o600)
        # Bodies deliberately remain outside the metadata preparation phase.
        # Explicit manifest navigation still verifies every physical child.
        doc=receipt['metadata']['lineage']['documents'][0]
        _,body=self.f.app.evidence.get(self.f.repo,doc['id'])
        path=self.f.app.evidence.root/'blobs'/(body['content_digest']['value']+'.blob');raw=path.read_bytes()
        try:
            path.unlink()
            self.f.app.prepare_submission('prepare_proposal',self.f.repo,request,actor=self.f.actor)
            with self.assertRaises(RuntimeFault):self.f.app.get_evidence(self.f.repo,receipt['id'])
            with self.assertRaises(RuntimeFault):lineage.validate_job(self.f.app,parent)
        finally:path.write_bytes(raw);path.chmod(0o600)

    def test_missing_corrupt_foreign_lineage_refuses_actual_manifest_read_and_snapshot(self):
        from lib.axiom_runtime import source_lineage as lineage
        from lib.axiom_runtime.contracts import RuntimeFault,repository_identity
        parent=self.f.create_parent();binding=parent['payload']['binding']
        receipt=self.f.app.get_evidence(self.f.repo,binding['lineage']['manifest_reference'])
        doc=receipt['metadata']['lineage']['documents'][0]
        _,body=self.f.app.evidence.get(self.f.repo,doc['id'])
        path=self.f.app.evidence.root/'blobs'/(body['content_digest']['value']+'.blob')
        raw=path.read_bytes()
        try:
            for fault in ('missing','corrupt'):
                with self.subTest(fault=fault):
                    if fault=='missing':path.unlink()
                    else:path.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
                    with self.assertRaises(RuntimeFault):self.f.app.get_evidence(self.f.repo,receipt['id'])
                    with self.assertRaises(RuntimeFault):lineage.validate_job(self.f.app,parent)
                    path.write_bytes(raw);path.chmod(0o600)
        finally:path.write_bytes(raw);path.chmod(0o600);path.chmod(0o600)
        other=repository_identity({**self.f.repository,'native_id':'foreign'})[0]
        with self.assertRaises(RuntimeFault):lineage.validate_binding_retained(self.f.app.evidence,other,binding)
        self.assertEqual(lineage.validate_binding_retained(self.f.app.evidence,self.f.repo,binding),binding['lineage'])

    def test_unauthorized_prepare_and_revoked_publication_checkpoint_do_not_publish_lineage(self):
        import base64,hashlib
        from lib.axiom_runtime.contracts import RuntimeFault,canonical_json,principal_key
        from test_axiom_runtime_assessments import bundle
        raw=canonical_json(bundle()).encode()
        original=self.f.general.run_job('intake_evidence',{'content_base64':base64.b64encode(raw).decode(),
                         'metadata':{'origin':'SYNTHETIC denied preparation'}})
        def state():
            return {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in self.f.app.evidence.root.rglob('*') if p.is_file()}
        before=state();actor=principal_key(self.f.config['oidc']['issuer'],'foreign')
        with self.assertRaises(RuntimeFault):
            self.f.app.prepare_submission('assess_evidence',self.f.repo,{'evidence_id':original['result']['id']},actor=actor)
        self.assertEqual(state(),before)
        # Actual configured operator grant removal; no fake clock/authorization result.
        self.f.config['oidc']['grants']['operator'][self.f.repo]=['viewer']
        with self.assertRaises(RuntimeFault):
            self.f.app.prepare_submission('assess_evidence',self.f.repo,{'evidence_id':original['result']['id']},actor=self.f.actor)
        self.assertEqual(state(),before)
        self.f.config['oidc']['grants']['operator'][self.f.repo]=['operator','viewer']
        from unittest.mock import patch
        original_put=self.f.app.evidence.put_deterministic
        def revoke_before_original_put(*args,**kwargs):
            self.f.config['oidc']['grants']['operator'][self.f.repo]=['viewer']
            return original_put(*args,**kwargs)
        # Declared negative scheduling seam only: actual original publication and
        # configured authorization still execute and must reject revocation.
        with patch.object(self.f.app.evidence,'put_deterministic',side_effect=revoke_before_original_put):
            with self.assertRaises(RuntimeFault):
                self.f.app.prepare_submission('assess_evidence',self.f.repo,{'evidence_id':original['result']['id']},actor=self.f.actor)
        self.assertEqual(state(),before)

    def test_loaded_lineage_helper_drift_refuses_actual_report_worker(self):
        from unittest.mock import patch
        from lib.axiom_runtime import source_lineage,domain_reports
        parent=self.f.create_parent()
        queued=self.f.general.enqueue('prepare_proposal',{'evaluation_job_id':parent['id'],'export_profile':domain_reports.PROFILE})
        before=list(self.f.app.originals.receipt_ids(self.f.repo))
        # Negative mutation only; never substitute positive assessment outputs.
        with patch.object(source_lineage,'MANIFEST_CAP',source_lineage.MANIFEST_CAP+1):
            job=self.f.app.jobs.run_one(self.f.app.handlers)
        self.assertEqual(job['id'],queued['id']);self.assertEqual(job['state'],'failed')
        self.assertEqual(job['error'],'native_report_helper_reload_required');self.assertIsNone(job['result'])
        self.assertEqual(before,list(self.f.app.originals.receipt_ids(self.f.repo)))

    def test_signed_fresh_snapshot_keeps_lineage_through_actual_report_intake_graph(self):
        from lib.axiom_runtime import streaming_snapshots as streams,native_result_intake as intake
        from lib.axiom_runtime.bootstrap import create_runtime
        from lib.axiom_runtime.snapshot_closure import validate_closure
        from lib import native_manual_domain_result as core
        from test_axiom_runtime_domain_report_snapshots import snapshot_options
        report=self.f.create_report();completed=self.f.run_intake(report)
        old=intake.history(self.f.app,self.f.repo,profile=core.PROFILE)
        options=snapshot_options(self.f.folder,self.f.config,name='SYNTHETIC-lineage-snapshot')
        self.f.app.close()
        context=streams.snapshot_context(self.f.config,
            **{k:options[k] for k in ('deployment_id','runtime_revision','snapshot_id')},signing_key_id=options['key_id'])
        archive=self.f.folder/'SYNTHETIC-lineage.axs'
        streams.backup_runtime(self.f.config,archive,**options,validate_closure=validate_closure)
        retain_old_reader_inputs('stream',archive,self.f.config,context,options)
        target={**deepcopy(self.f.config),'state_root':str(self.f.folder/'fresh-lineage')}
        streams.restore_runtime(target,archive,expected_context=context,encryption_key=options['encryption_key'],
                                verifier=options['signer'],validate_closure=validate_closure)
        restored=create_runtime(target);self.addCleanup(restored.close)
        self.assertEqual(intake.history(restored,self.f.repo,profile=core.PROFILE),old)
        intake.validate_snapshot(restored,restored.jobs.get(completed['id']))
        from lib.axiom_runtime.backups import BackupError
        old_context={k:v for k,v in context.items() if k!='required_closure_profiles'}
        downgraded=self.f.folder/'SYNTHETIC-signed-downgrade.axs'
        reseal_stream_context(archive,downgraded,context,old_context,options)
        target_bad={**deepcopy(self.f.config),'state_root':str(self.f.folder/'stream-downgrade-refused')}
        with self.assertRaisesRegex(BackupError,'lineage_closure_feature_required'):
            streams.restore_runtime(target_bad,downgraded,expected_context=old_context,
                encryption_key=options['encryption_key'],verifier=options['signer'],validate_closure=lambda *args:None)
        self.assertFalse(Path(target_bad['state_root']).exists())

    def test_authenticated_manifest_navigation_requires_current_reader_and_physical_children(self):
        import sys
        root=Path(__file__).resolve().parents[2]
        sys.path.insert(0,str(root/'services/control-center-api'))
        sys.path.insert(0,str(root/'services/control-center-api/tests'))
        from fastapi import FastAPI
        from axiom_control_center.runtime_api import RuntimeRequestBoundary,create_runtime_api
        from axiom_control_center.runtime_auth import AccessPolicy,JwtAccessVerifier
        from test_runtime_api import SigningFixture,request
        signing=SigningFixture();oidc=self.f.config['oidc']
        policy=AccessPolicy({'reader':{self.f.repo:['viewer']},'foreign':{}})
        verifier=JwtAccessVerifier(issuer=oidc['issuer'],audience=oidc['audience'],
            jwks_url=oidc['jwks_url'],policy=policy,jwks_loader=signing.jwks)
        api=FastAPI();api.include_router(create_runtime_api(self.f.app.jobs,verifier,application=self.f.app))
        api.add_middleware(RuntimeRequestBoundary)
        parent=self.f.create_parent();reference=parent['payload']['binding']['lineage']['manifest_reference']
        url='/repositories/'+self.f.repo+'/evidence/'+reference
        for actor,expected in [('reader',200),('foreign',404),(None,401)]:
            token=signing.token(subject=actor,issuer=oidc['issuer'],audience=oidc['audience']) if actor else None
            response=request(api,url,token=token);self.assertEqual(response.status_code,expected,response.text)
            if expected==200:self.assertLessEqual(len(response.content),128*1024)
        # Revocation concerns this current reader, not the original formal owner.
        policy.grants['reader']={}
        token=signing.token(subject='reader',issuer=oidc['issuer'],audience=oidc['audience'])
        self.assertEqual(request(api,url,token=token).status_code,404)

    def test_custom_stream_callback_cannot_skip_a_missing_lineage_child(self):
        from lib.axiom_runtime import streaming_snapshots as streams
        from lib.axiom_runtime.backups import BackupError
        from test_axiom_runtime_domain_report_snapshots import snapshot_options
        parent=self.f.create_parent();reference=parent['payload']['binding']['lineage']['manifest_reference']
        manifest=self.f.app.get_evidence(self.f.repo,reference)['metadata']['lineage']
        doc=manifest['documents'][0]
        receipt=self.f.app.evidence._record(self.f.repo,doc['id'])
        root=self.f.app.evidence.root
        (root/'receipts'/self.f.app.evidence._repo(self.f.repo)/(doc['id']+'.receipt')).unlink()
        # Preserve its orphan content: generic evidence graph alone no longer
        # has a receipt naming it; the manifest's mandatory child edge must fail.
        options=snapshot_options(self.f.folder,self.f.config,name='SYNTHETIC-missing-child')
        self.f.app.close();target=self.f.folder/'must-not-publish.axs'
        with self.assertRaises(BackupError):
            streams.backup_runtime(self.f.config,target,**options,validate_closure=lambda *args:None)
        self.assertFalse(target.exists())


def retain_old_reader_inputs(kind,archive,config,context,options):
    """Optional private synthetic material for actual baseline-reader execution."""
    import os,base64,shutil,hashlib
    destination=os.environ.get('AXIOM_LINEAGE_OLD_READER_DIR')
    if not destination:return
    root=Path(__file__).resolve().parents[2];out=Path(destination).resolve()/kind
    if out.is_relative_to(root):raise AssertionError('Private qualification must stay outside checkout')
    out.mkdir(parents=True,exist_ok=True,mode=0o700)
    data=archive.read_bytes() if isinstance(archive,Path) else archive
    (out/'snapshot.bin').write_bytes(data);(out/'snapshot.bin').chmod(0o600)
    public=Path(options['private_key_path']).with_suffix('.public')
    # snapshot_options creates <name>.private and <name>.public.
    if not public.exists():public=Path(options['public_key_path'])
    shutil.copyfile(public,out/'signer.public');(out/'signer.public').chmod(0o600)
    retained={'synthetic':True,'kind':kind,'config':{**deepcopy(config),'state_root':str(out/'old-reader-fresh-target')},
              'expected_context':context,'key_id':options['key_id'],
              'backup_key_base64':base64.b64encode(options['encryption_key']).decode(),
              'public_key_path':str(out/'signer.public'),'snapshot_sha256':hashlib.sha256(data).hexdigest()}
    (out/'PRIVATE-INPUT.json').write_text(json.dumps(retained,indent=2)+'\n');(out/'PRIVATE-INPUT.json').chmod(0o600)


@unittest.skipUnless(OPA.is_file(), 'Pinned OPA required')
class NativeLineageSnapshotCompatibilityTests(unittest.TestCase):
    def setUp(self):
        import test_axiom_runtime_snapshots as fixture
        self.f=fixture.NativeSnapshotTests(methodName='runTest');self.f.setUp();self.addCleanup(self.f.doCleanups)

    def test_signed_legacy_context_cannot_hide_new_lineage_and_old_v1_archive_still_restores(self):
        import base64
        from lib.axiom_runtime import snapshots
        from lib.axiom_runtime.backups import open_snapshot,seal_snapshot,BackupError
        from lib.axiom_runtime.bootstrap import create_runtime
        from lib.axiom_runtime.contracts import principal_key,canonical_json
        from test_axiom_runtime_assessments import bundle
        f=self.f
        # Authentic old-format capture without lineage; no false new closure flag.
        marked=f.seal();raw=open_snapshot(marked,f.context,encryption_key=f.backup_key,verifier=f.signer)
        old_context={k:v for k,v in f.context.items() if k!='required_closure_profiles'}
        old=seal_snapshot(raw,old_context,encryption_key=f.backup_key,signer=f.signer,key_id='backup-test',private_key_path=f.private)
        self.assertTrue(snapshots.restore_runtime(f.target('old-v1-good'),old,expected_context=old_context,
                         encryption_key=f.backup_key,verifier=f.signer)['restored'])
        f.config['opa']=str(OPA)
        f.config['oidc']={'issuer':'https://identity.example','audience':'axiom','jwks_url':'https://identity.example/jwks',
                         'grants':{'operator':{f.repo_id:['operator','viewer']}}}
        with create_runtime(f.config) as app:
            actor=principal_key(f.config['oidc']['issuer'],'operator')
            value=bundle();value['repository']=deepcopy(f.repository)
            value['payload']['target_repository']['path']=f.repository['path']
            value['payload']['repository']['repository_id']=f.repository['path']
            receipt=app.evidence.put(f.repo_id,canonical_json(value).encode(),{'origin':'SYNTHETIC-lineage-compatibility'})
            payload=app.prepare_submission('assess_evidence',f.repo_id,{'evidence_id':receipt['id']},actor=actor)
            queued=app.jobs.submit('assess_evidence',f.repo_id,payload,actor=actor,idempotency_key='SYNTHETIC-compatibility')
            result=app.jobs.run_one(app.handlers)
            self.assertEqual(result['id'],queued['id']);self.assertEqual(result['state'],'succeeded',result['error'])
            self.assertEqual(result['payload']['binding']['version'],2)
        marked=f.seal();options={'encryption_key':f.backup_key,'key_id':'backup-test','private_key_path':f.private,'public_key_path':f.public}
        retain_old_reader_inputs('legacy',marked,f.config,f.context,options)
        raw=open_snapshot(marked,f.context,encryption_key=f.backup_key,verifier=f.signer)
        downgraded=seal_snapshot(raw,old_context,encryption_key=f.backup_key,signer=f.signer,key_id='backup-test',private_key_path=f.private)
        with self.assertRaisesRegex(BackupError,'lineage_closure_feature_required'):
            snapshots.restore_runtime(f.target('downgraded-refused'),downgraded,expected_context=old_context,
                                      encryption_key=f.backup_key,verifier=f.signer)
        self.assertFalse((Path(f.target('downgraded-refused')['state_root'])/'runtime.sqlite3').exists())


def reseal_stream_context(source,destination,original_context,replacement_context,options):
    """Genuinely signed hostile context, built with real AES-GCM/ML-DSA primitives.

    No positive validator, reader or source binding is mocked or bypassed.
    """
    import hashlib,os,struct,tempfile,uuid
    from cryptography.hazmat.primitives.ciphers import Cipher,algorithms,modes
    from lib.axiom_runtime import streaming_snapshots as streams
    from lib.axiom_runtime.crypto import canonical_bytes
    with source.open('rb') as original,tempfile.TemporaryFile() as plain:
        header=streams._header(original,original_context,options['signer'],512*1024**2)
        streams._decrypt_bundle(original,header,options['encryption_key'],plain,lambda:None)
        plain.seek(0);content=plain.read()
    header={k:v for k,v in header.items() if k!='signature'}
    header.update(context=replacement_context,stream_id=uuid.uuid4().hex,nonce=os.urandom(12).hex())
    encryptor=Cipher(algorithms.AES(streams._cipher_key(options['encryption_key'],header)),modes.GCM(bytes.fromhex(header['nonce']))).encryptor()
    encryptor.authenticate_additional_data(streams._aad(header))
    ciphertext=encryptor.update(content)+encryptor.finalize()
    header.update(tag=encryptor.tag.hex(),size=len(ciphertext),content_sha512=hashlib.sha512(content).hexdigest(),
                  cipher_sha512=hashlib.sha512(ciphertext).hexdigest())
    header['signature']=options['signer'].sign(canonical_bytes(header),streams.SIGNING_CONTEXT,
        key_id=options['key_id'],private_key_path=options['private_key_path'])
    raw=canonical_bytes(header);destination.write_bytes(streams.MAGIC+struct.pack('>I',len(raw))+raw+ciphertext)
    destination.chmod(0o600)
