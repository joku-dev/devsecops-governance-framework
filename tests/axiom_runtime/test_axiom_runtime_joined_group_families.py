"""Genuine common workers with finite signed whole-archive member support.

Provider resources/roots and current-time archive observations are SYNTHETIC;
Ed25519, actual ZIP originals, SCM/facts jobs, proof rows/witnesses, V1 engines,
all45 aggregate contributors and shared SQL/history publication are real.
This proves bounded typed groups, never whole105/119 execution acceptance.
"""
import base64
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import io
import json
import os
import time
from pathlib import Path
import unittest
from unittest.mock import patch
import zipfile
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import test_axiom_runtime_measured_jobs as fixture
import test_axiom_runtime_consolidated_jobs as staging
from test_axiom_runtime_joined_measured_jobs import actual_job, history_source
from lib.axiom_runtime import assurance_links as links, assurance_proofs as proof, assurance_join_jobs as joins
from lib.axiom_runtime import producer_context as producer
from test_axiom_runtime_joined_legacy_support import DiagnosticRecorder


def _diagnostic_source(recorder, case):
    """Early explicit SYN whitelist: no DSN, provider or private signer."""
    if recorder is None:
        return
    import stat, tarfile
    recorder.save('SYNTHETIC-runtime-evidence-master.bin',
        base64.b64decode(case.config['evidence_key_base64'], validate=True))
    facts = {key: deepcopy(case.config[key]) for key in ('repositories', 'originals', 'ci_streaming')}
    facts['oidc'] = {key: case.config['oidc'][key] for key in ('issuer', 'audience', 'jwks_url')}
    facts['oidc']['grants'] = {}
    facts['database'] = {'driver': case.config['database']['driver']}
    facts['state_roots'] = {'source': case.config['state_root'],
        'restore': str(case.folder / 'fresh-119-restored')}
    recorder.save('SYNTHETIC-reopen-facts.json', (json.dumps(facts, indent=2) + '\n').encode())
    files = {}; archive = recorder.path / 'exact-backend-source.tar.gz'
    with tarfile.open(archive, 'w:gz') as output:
        for path in sorted(proof.ROOT.rglob('*')):
            relative = path.relative_to(proof.ROOT)
            if any(part in ('.git', '__pycache__', '.venv', 'node_modules', '.DS_Store') for part in relative.parts):
                continue
            case.assertFalse(path.is_symlink())
            if not path.is_file():
                continue
            raw = path.read_bytes()
            files[relative.as_posix()] = {'size_bytes': len(raw),
                'sha256': hashlib.sha256(raw).hexdigest(), 'mode': stat.S_IMODE(path.stat().st_mode)}
            output.add(path, arcname=relative.as_posix(), recursive=False)
    archive.chmod(0o600)
    recorder.save('exact-backend-source-manifest.json', (json.dumps(files, indent=2) + '\n').encode())


def _diagnostic_history_source(recorder, case):
    if recorder is None:
        return
    import subprocess
    sources = case.config['assurance_history']['sources']; case.assertEqual(len(sources), 1)
    source = sources[0]
    recorder.save('public-history-allowed-signers', Path(source['allowed_signers_file']).read_bytes())
    subprocess.run(['git', '-C', source['root'], 'bundle', 'create',
        str(recorder.path / 'signed-history-source.bundle'), '--all'], check=True, capture_output=True)
    (recorder.path / 'signed-history-source.bundle').chmod(0o600)
    public = {key: value for key, value in source.items() if key not in ('root', 'allowed_signers_file')}
    recorder.save('history-source-public-identity.json', (json.dumps(public, indent=2) + '\n').encode())


def _assert_target_jobs(case, recovered, before_jobs, events, phase):
    case.assertEqual(recovered.jobs.store.schema_version, 4)
    for identifier, original in before_jobs.items():
        started = time.monotonic()
        phase('target_job_read_started', id=identifier, kind=original['kind'])
        case.assertEqual(recovered.jobs.get(identifier), original)
        case.assertEqual(recovered.jobs.events(identifier), events[identifier])
        phase('target_job_read_returned', id=identifier, kind=original['kind'],
            seconds=time.monotonic() - started)


def _assert_target_source2(case, recovered, repo, extra_jobs, source_original, evidence_original, phase):
    from lib.axiom_runtime import source_jobs, source_lineage
    started = time.monotonic(); phase('target_source2_lineage_reads_started')
    source_jobs.validate_snapshot(recovered, extra_jobs[0])
    _, version, _ = source_jobs.original(recovered, repo, extra_jobs[0]['id'])
    case.assertEqual((version.original_bytes, version.as_dict()), source_original)
    case.assertEqual(recovered.evidence.get(repo, extra_jobs[1]['result']['id'])[0], evidence_original)
    source_lineage.validate_job(recovered, extra_jobs[2])
    phase('target_source2_lineage_reads_returned', seconds=time.monotonic() - started)



def _actual_source2_lineage_jobs(case):
    """New-format physical closure in the SAME state, no candidate adoption."""
    from lib.axiom_runtime import source_jobs,source_lineage
    raw=b'[SYN-L1-REQ-001] Retain these items:\n- alpha custody\n- beta receipt\n'
    imported=actual_job(case,'intake_source',{'source_id':'SYNTHETIC-parser2-closure','format':'markdown','source_path':'SYNTHETIC-source2.md',
        'content_base64':base64.b64encode(raw).decode()})
    case.assertEqual(imported['payload']['source_adapter_id'],'documents-v2')
    case.assertEqual(imported['result']['source']['adapter_id'],'documents-v2')
    statement=imported['result']['source']['parsed']['requirements'][0]['statement']
    case.assertIn('alpha custody',statement);case.assertIn('beta receipt',statement)
    source_jobs.validate_snapshot(case.app,imported)
    original,version,_=source_jobs.original(case.app,case.repo,imported['id'])
    case.assertEqual(original['id'],imported['id']);case.assertEqual(version.original_bytes,raw)
    case.assertEqual(version.as_dict(),imported['result']['source'])
    payload=json.loads((proof.ROOT/'policies/example-input.release-candidate.json').read_bytes())
    payload.update(contract_version='1.0',required_platform_level='PRA-Level 3',target_repository={'path':case.repository['path'],'commit':'a'*40})
    payload['repository']['repository_id']=case.repository['path'];payload['pipeline']['commit_id']='a'*40
    payload.update(traceability={'requirements_linked':True,'testcases_linked':True,'reports_linked':True},
        source_control={'approved_vcs':True,'identifiable_authors':True,'review_records_present':True},static_analysis={'performed':True,'findings_reviewed':True},
        operations={'deployed_versions_recorded':True,'security_events_recorded':True},
        release_approval={'approved':True,'approver':'SYNTHETIC-DECLARATION-NOT-AUTHORITY','approved_artifact_only':True})
    bundle={'schema_version':1,'domain':'devsecops','profile':'repository-model','repository':case.repository,'revision':'a'*40,'payload':payload}
    evidence=actual_job(case,'intake_evidence',{'content_base64':base64.b64encode(json.dumps(bundle).encode()).decode(),'metadata':{'origin':'SYNTHETIC-source2-lineage-closure-fixture'}})
    evaluated=actual_job(case,'assess_evidence',{'evidence_id':evidence['result']['id']})
    case.assertEqual(evaluated['payload']['binding']['version'],2)
    case.assertEqual(evaluated['result']['evaluation']['execution'],'complete')
    case.assertFalse(evaluated['result']['evaluation']['governance_acceptance'])
    source_lineage.validate_job(case.app,evaluated)
    print('ACTUAL_JOINED_BARRIER documents_v2_original_canonical_and_native_lineage_same_state',flush=True)
    return [imported,evidence,evaluated]

def _browser_apply(case, report, publication):
    """Opt-in SYN fixture only; genuine gate, distinct reviewer, real adapter."""
    from lib.axiom_runtime.contracts import principal_key
    case.config['oidc']['grants']['SYNTHETIC-reviewer']={case.repo:['reviewer','viewer']}
    prepared=case.app.prepare_submission('apply_proposal',case.repo,{'proposal_job_id':report['id']},actor=case.actor)
    submitted=case.app.jobs.submit('apply_proposal',case.repo,prepared,actor=case.actor,idempotency_key='SYNTHETIC-actual119-large-apply')
    case.assertIsNone(case.app.jobs.run_one(case.app.handlers))
    case.assertEqual(case.app.jobs.get(submitted['id'])['state'],'awaiting_approval')
    case.assertFalse(publication.writes)
    reviewer=principal_key(case.config['oidc']['issuer'],'SYNTHETIC-reviewer')
    case.assertNotEqual(reviewer,case.actor)
    case.app.jobs.approve(submitted['id'],actor=reviewer,plan_digest=submitted['plan_digest'])
    result=case.app.jobs.run_one(case.app.handlers)
    case.assertEqual(result['id'],submitted['id']);case.assertEqual(result['state'],'succeeded',result.get('error'))
    case.assertTrue(result['result']['verified']);case.assertTrue(result['result']['draft']);case.assertFalse(result['result']['merged'])
    case.assertTrue(publication.writes);case.assertEqual(publication.branches['main'],publication.base)
    return result


def _browser_public_expectations(case, joined, report, applied, received, page):
    """Actual authenticated HTTP readbacks; never mocked response fixtures."""
    import sys
    from fastapi import FastAPI
    from lib.axiom_runtime.contracts import principal_key,repository_identity
    from axiom_control_center.runtime_api import RuntimeRequestBoundary,create_runtime_api
    from axiom_control_center.runtime_auth import AccessPolicy,JwtAccessVerifier
    sys.path.insert(0,str(proof.ROOT/'services/control-center-api/tests'))
    from test_runtime_api import SigningFixture,request
    # Only after all replay/assessment decisions: a real foreign object tests ACLs.
    foreign={**case.repository,'native_id':'1009','path':'SYNTHETIC/foreign-browser-canary'}
    foreign_id=repository_identity(foreign)[0]
    case.config['repositories'].append(foreign)
    case.config['oidc']['grants']['SYNTHETIC-foreign-operator']={foreign_id:['operator','viewer']}
    case.config['oidc']['grants']['SYNTHETIC-browser-reader']={case.repo:['viewer']}
    case.app.jobs.register_repository(foreign)
    actor=principal_key(case.config['oidc']['issuer'],'SYNTHETIC-foreign-operator')
    canary='SYNTHETIC-FOREIGN-ONLY-119-BROWSER-CANARY'
    payload={'content_base64':base64.b64encode(canary.encode()).decode(),'metadata':{'origin':'SYNTHETIC-foreign-canary','canary':canary}}
    prepared=case.app.prepare_submission('intake_evidence',foreign_id,payload,actor=actor)
    queued=case.app.jobs.submit('intake_evidence',foreign_id,prepared,actor=actor,idempotency_key='SYNTHETIC-foreign-canary')
    foreign_job=case.app.jobs.run_one(case.app.handlers)
    case.assertEqual(foreign_job['id'],queued['id']);case.assertEqual(foreign_job['state'],'succeeded')
    signing=SigningFixture();verifier=JwtAccessVerifier(issuer=case.config['oidc']['issuer'],audience=case.config['oidc']['audience'],jwks_url=case.config['oidc']['jwks_url'],policy=AccessPolicy(case.config['oidc']['grants']),jwks_loader=signing.jwks)
    http=FastAPI();http.include_router(create_runtime_api(case.app.jobs,verifier,application=case.app));http.add_middleware(RuntimeRequestBoundary)
    token=signing.token(subject='SYNTHETIC-browser-reader',issuer=case.config['oidc']['issuer'],audience=case.config['oidc']['audience'])
    def get(path):return request(http,path,token=token)
    review=get('/jobs/'+applied['id']+'/proposal-review');case.assertEqual(review.status_code,200,review.text)
    review=review.json();case.assertEqual(review['version'],2);case.assertFalse(review['approval_allowed'])
    case.assertEqual(review['job_id'],applied['id']);case.assertEqual(review['proposal_job_id'],report['id'])
    history_response=get('/repositories/'+case.repo+'/native-manual-results?profile='+links.MANUAL)
    case.assertEqual(history_response.status_code,200,history_response.text)
    actual_history=history_response.json();case.assertEqual(actual_history,page)
    artifacts={};bodies={}
    for name in ('assessment.json','report.md'):
        response=get('/jobs/'+report['id']+'/artifacts/'+name);case.assertEqual(response.status_code,200,response.text[:500])
        raw=response.content;facts=report['result']['native_export']['artifacts'][name]
        case.assertEqual(len(raw),facts['size_bytes']);case.assertEqual(hashlib.sha512(raw).hexdigest(),facts['content_digest']['value'])
        artifacts[name]={'size_bytes':len(raw),'sha512':hashlib.sha512(raw).hexdigest()};bodies[name]=raw
    forbidden=[]
    for path in ('/jobs/'+foreign_job['id'],'/jobs/'+foreign_job['id']+'/events','/repositories/'+foreign_id+'/evidence/'+foreign_job['result']['id']):
        response=get(path);case.assertIn(response.status_code,(403,404));case.assertNotIn(canary,response.text)
        forbidden.append({'path':'/api/runtime/v1'+path,'status':response.status_code})
    own=[joined['id'],report['id'],applied['id'],received['id']]
    return {'profile':'private-joined-browser-expectations-v1','synthetic':True,'repository_id':case.repo,'consolidated_job_id':joined['id'],'report_job_id':report['id'],'apply_job_id':applied['id'],
        'immutable_job_ids':own,'history_entry':actual_history['entries'][0],'proposal_review':review,'report_artifacts':artifacts,
        'forbidden_requests':forbidden,'forbidden_public_values':[foreign_id,foreign_job['id'],foreign_job['result']['id'],canary]},bodies,foreign_job


def _retain_browser_input(case,bundle,context,backup_key,public,resource,restored,expectations,artifacts):
    """Private opt-in whitelist. No provider/PG/browser/signing secrets retained."""
    import stat,subprocess,tarfile
    destination=Path(os.environ['AXIOM_JOINED_BROWSER_ARTIFACT_OUTPUT'])
    case.assertEqual(case.config['database']['driver'],'sqlite')
    case.assertTrue(destination.is_absolute());case.assertFalse(destination.exists());case.assertFalse(destination.is_symlink())
    info=destination.parent.stat();case.assertEqual(info.st_uid,os.geteuid());case.assertEqual(stat.S_IMODE(info.st_mode),0o700)
    destination.mkdir(mode=0o700)
    def put(name,body):
        path=destination/name
        case.assertEqual(path.parent,destination)
        with path.open('xb') as handle:handle.write(body)
        path.chmod(0o600)
    def put_json(name,value):put(name,(json.dumps(value,indent=2)+'\n').encode())
    put('original.axs',bundle.read_bytes());put_json('exact-context.json',context)
    put('public-snapshot-signer.pem',public.read_bytes());put('SYNTHETIC-backup-key.bin',backup_key)
    put('producer-authority-final.json',resource.read_bytes())
    for name,body in artifacts.items():put('report-'+name,body)
    put_json('public-expectations.json',expectations)
    legacy=case.config['assurance_history']['sources'];case.assertEqual(len(legacy),1)
    source=legacy[0];put('public-history-allowed-signers',Path(source['allowed_signers_file']).read_bytes())
    subprocess.run(['git','-C',source['root'],'bundle','create',str(destination/'signed-history-source.bundle'),'--all'],check=True,capture_output=True)
    (destination/'signed-history-source.bundle').chmod(0o600)
    # Backend source/model/registry closure only; UI12 has its separate N manifest.
    files={};archive=destination/'exact-backend-source.tar.gz'
    with tarfile.open(archive,'w:gz') as output:
        for path in sorted(proof.ROOT.rglob('*')):
            relative=path.relative_to(proof.ROOT)
            if any(part in ('.git','__pycache__','.venv','node_modules','.DS_Store') for part in relative.parts):continue
            case.assertFalse(path.is_symlink())
            if not path.is_file():continue
            raw=path.read_bytes();files[relative.as_posix()]={'size_bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'sha512':hashlib.sha512(raw).hexdigest(),'mode':stat.S_IMODE(path.stat().st_mode)}
            output.add(path,arcname=relative.as_posix(),recursive=False)
    archive.chmod(0o600);put_json('exact-backend-source-manifest.json',files)
    facts={key:deepcopy(case.config[key]) for key in ('evidence_key_base64','repositories','originals','ci_streaming','streaming_snapshot')}
    facts['database']={'driver':'sqlite'}
    facts['oidc']={key:case.config['oidc'][key] for key in ('issuer','audience','jwks_url')};facts['oidc']['grants']={}
    facts['producer_context_authority']={'resource':str(destination/'producer-authority-final.json')}
    facts['assurance_history']={'sources':[{**source,'root':str(destination/'history-source'),'allowed_signers_file':str(destination/'public-history-allowed-signers')}]}
    case.assertEqual(len(base64.b64decode(facts['evidence_key_base64'],validate=True)),32)
    put_json('SYNTHETIC-runtime-config-facts.json',facts)
    put_json('RESTORE-METHOD.json',{'profile':'private-synthetic-sqlite119-restore-method-v1','database_driver':'sqlite','source_root':'extract exact-backend-source.tar.gz into fresh private source root; verify every exact manifest byte/mode; git init if needed for development source inventory',
        'history_resource':'git clone signed-history-source.bundle history-source; verify configured revision and public-history-allowed-signers',
        'configuration':'Trusted operator adds fresh state_root to exact SYN runtime facts; restore expected repositories/key/original deployment/context unchanged; no provider credentials needed for read. Browser OIDC/session/client resources are independently created and configured by N.',
        'operation':'lib.axiom_runtime.streaming_snapshots.restore_runtime(config, original.axs, expected_context=exact-context.json, encryption_key=SYNTHETIC-backup-key.bin, verifier=CryptographySigner(exact public joined-backup trust key), validate_closure=snapshot_closure.validate_closure)',
        'terminal_snapshot':True,'resume_required':False,'old_actor_grants_required':False,'backup_private_signer_retained':False,'operational_authority':False,'whole_goal_complete':False,'actual_prior_restore':restored,
        'runtime_revision_note':'a*40 is explicitly SYN declared snapshot metadata, not a delivered package/source identity; exact backend source manifest is retained independently.'})
    manifest={path.name:{'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'size_bytes':path.stat().st_size,'mode':stat.S_IMODE(path.stat().st_mode)} for path in destination.iterdir()}
    case.assertTrue(all(value['mode']==0o600 for value in manifest.values()))
    put_json('READY.json',{'profile':'private-synthetic-sqlite119-browser-artifact-ready-v1','synthetic':True,'actual_terminal_same_driver_restore':True,'files':manifest,'backend_source_files':len(files),
        'ui_dependency':'Unchanged UI12 five-file manifest edd3d70b1af0e9dda78f7726843c2a0caf69e3b1238bea81a989e7d2050a73fc; UI artifact supplied separately by N',
        'provider_apply':'actual distinct configured SYN reviewer; verified draft/unmerged; no real provider','browser_executed':False,'whole_goal_complete':False})

class SignedArchiveFamilies(unittest.TestCase):
    def test_actual15_primary_proofs45_members105_then119_preserve_group_truth(self):
        enriched=bool(os.environ.get('AXIOM_JOINED_INCLUDE_SOURCE2_LINEAGE') or os.environ.get('AXIOM_JOINED_BROWSER_ARTIFACT_OUTPUT'))
        pg_mapping=None
        if os.environ.get('AXIOM_JOINED_FAMILY_USE_POSTGRES'):
            from schema4_postgres_fixture import load
            pg_mapping=load(empty=True)
        case=fixture.MeasuredJobsTests(methodName='runTest');case.setUp()
        if pg_mapping is not None:
            # Discard only the unused fresh SQLite setup, never old state.
            self.assertEqual(case.app.jobs.list_jobs(case.repo),[])
            case.app.close()
            for suffix in ('','-wal','-shm'):(Path(case.config['state_root'])/('runtime.sqlite3'+suffix)).unlink(missing_ok=True)
            case.config['database']={'driver':'postgresql','dsn':pg_mapping.dsn('main')}
            from lib.axiom_runtime.bootstrap import create_runtime
            from lib.axiom_runtime.store import PostgresStore
            case.app=create_runtime(case.config);case.addCleanup(case.app.close)
            self.assertIs(type(case.app.jobs.store),PostgresStore);self.assertEqual(case.app.jobs.store.schema_version,4)
        if enriched:
            from lib.axiom_runtime.bootstrap import create_runtime
            configured_opa=Path(os.environ['AXIOM_RUNTIME_TEST_OPA']);self.assertTrue(configured_opa.is_file())
            case.app.close();case.config['opa']=str(configured_opa)
            case.app=create_runtime(case.config);case.addCleanup(case.app.close)
        try:
            recorder = DiagnosticRecorder.from_environment()
            phase = (recorder.phase if recorder else lambda stage, **facts:
                print('ACTUAL_JOINED_PHASE ' + json.dumps({'stage': stage, **facts}), flush=True))
            _diagnostic_source(recorder, case)
            phase('graph_creation_started')
            key=Ed25519PrivateKey.generate();workflow=fixture.measured_assurance.measured_security.WORKFLOW
            now=datetime.now(timezone.utc).isoformat()
            authority={'profile':producer.AUTHORITY_PROFILE,'roots':[{'issuer':'SYNTHETIC-finite-archive-producer','key_id':'SYNTHETIC-key','algorithm':'ed25519','status':'active',
                'valid_from':'2020-01-01T00:00:00Z','valid_until':'2100-01-01T00:00:00Z',
                'public_key_pem':key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo).decode(),
                'scopes':[{'scm_provider':case.repository['provider'],'scm_instance':case.repository['instance'],'native_repository_id':case.repository['native_id'],'repository_path':case.repository['path'],
                    'ci_provider':'github-actions','ci_instance':'https://github.com','workflow_ids':[workflow],
                    'assertion_roles':['scan_execution','sbom_execution','build_execution'],'subject_roles':['vulnerability_scan_report','sbom_document','evaluated_artifact']}]}]}
            resource=case.folder/'SYNTHETIC-authority.json';resource.write_text(json.dumps(authority));resource.chmod(0o600)
            case.config['producer_context_authority']={'resource':str(resource)}
            cutoff=history_source(case)
            if recorder:
                recorder.save('producer-authority-initial.json', resource.read_bytes())
            _diagnostic_history_source(recorder, case)
            phase('declared_history_capture_returned')
            original_wire=fixture.Wire
            class SignedWire(original_wire):
                def __init__(self,legacy,inputs):
                    # Update only explicit SYN fixture observation before the
                    # actual ZIP hash/signature is computed. Production clocks
                    # and the retained provider capture time remain unchanged.
                    for group,(raw,_) in legacy.bundles.items():
                        if group.startswith('image-'):
                            manifest=json.loads(raw['manifest.json']);manifest['context']['observed_at']=now
                            sbom=json.loads(raw['sbom.cyclonedx.json']);sbom['version']=1;sbom['components']=[{'type':'library','name':'SYNTHETIC-known-package','version':'1'}]
                            raw['sbom.cyclonedx.json']=json.dumps(sbom,sort_keys=True).encode()
                            manifest['files']['sbom.cyclonedx.json']['sha256']=hashlib.sha256(raw['sbom.cyclonedx.json']).hexdigest()
                            manifest['files']['sbom.cyclonedx.json']['bytes']=len(raw['sbom.cyclonedx.json'])
                            scan=json.loads(raw['vulnerabilities.json']);scan['SchemaVersion']=2
                            raw['vulnerabilities.json']=json.dumps(scan,sort_keys=True).encode()
                            manifest['files']['vulnerabilities.json']['sha256']=hashlib.sha256(raw['vulnerabilities.json']).hexdigest()
                            manifest['files']['vulnerabilities.json']['bytes']=len(raw['vulnerabilities.json'])
                            # Explicit optional isolated legacy fixture: its semantic
                            # evaluated_artifact ID is NOT the raw V1 member ID.
                            if group == 'image-ha-sync' and os.environ.get('AXIOM_JOINED_LEGACY_NAMESPACE_KEY'):
                                legacy_key=serialization.load_pem_private_key(Path(os.environ['AXIOM_JOINED_LEGACY_NAMESPACE_KEY']).read_bytes(),password=None)
                                statement={'repository_id':case.repository['path'],'commit_id':'a'*40,'run_id':'42','run_attempt':1,
                                    'artifact_name':'l1-image-ha-sync','subject':{'id':'evaluated_artifact','algorithm':'sha256','digest':hashlib.sha256(raw['subject.json']).hexdigest()}}
                                from lib.evidence_attestation import canonical_statement
                                packet={'schema_version':'0.1.0','format':'governance-evidence-attestation-json-v0.1','issuer':'isolated-proof-test','key_id':'fixture-ed25519',
                                    'signed_at':now,'statement':statement,'signature':base64.b64encode(legacy_key.sign(canonical_statement(statement))).decode()}
                                raw['legacy-support-attestation.json']=json.dumps(packet,sort_keys=True).encode()
                                manifest['files']['legacy-support-attestation.json']={'sha256':hashlib.sha256(raw['legacy-support-attestation.json']).hexdigest(),'bytes':len(raw['legacy-support-attestation.json'])}
                            raw['manifest.json']=json.dumps(manifest,sort_keys=True).encode()
                    declaration=json.loads(inputs['report/typed-evidence-manifest.json'].content)
                    for service,value in declaration['images'].items():
                        value['sbom_sha256']=hashlib.sha256(legacy.bundles['image-'+service][0]['sbom.cyclonedx.json']).hexdigest()
                    from types import SimpleNamespace
                    inputs={**inputs,'report/typed-evidence-manifest.json':SimpleNamespace(content=json.dumps(declaration,sort_keys=True).encode())}
                    legacy.run['path']=workflow
                    legacy.run['referenced_workflows']=[{'path':'joku-dev/devsecops-governance-framework/.github/workflows/devsecops-baseline-l1-v1.1.3.yml@l1-baseline-v1.1.3','ref':'refs/tags/l1-baseline-v1.1.3','sha':'e'*40}]
                    super().__init__(legacy,inputs)
                    contexts={};self.primary_contexts={}
                    for artifact in self.artifacts:
                        if not artifact['name'].startswith('l1-image-'):continue
                        service=artifact['name'].removeprefix('l1-image-');archive=self.archives[str(artifact['id'])]
                        with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
                            for member,kind,assertion in (('vulnerabilities.json','vulnerability_scan_report','scan_execution'),('sbom.cyclonedx.json','sbom_document','sbom_execution'),('image.tar','evaluated_artifact','build_execution')):
                                body=zipped.read(member);role='image-'+service+'/'+member;name=service+'-'+member.replace('.','_')+'-context.json'
                                signed={'profile':producer.PROFILE,'algorithm':'ed25519','statement':{'issuer':'SYNTHETIC-finite-archive-producer','key_id':'SYNTHETIC-key','issued_at':now,
                                    'repository':case.repository,'ci':{'provider':'github-actions','instance':'https://github.com','workflow_id':workflow,'run_id':'42','job_id':'7','attempt':1,'attempt_semantics':'specific_run_attempt'},
                                    'source_revision':'a'*40,'tested_checkout':{'commit':'a'*40,'kind':'git_commit'},
                                    'artifact':{'id':str(artifact['id']),'name':artifact['name'],'sha256':hashlib.sha256(archive).hexdigest()},
                                    'subjects':[{'role':kind,'subject_id':service.replace('-','_')+'_'+member.replace('.','_'),'sha256':hashlib.sha256(body).hexdigest(),'service':service}],
                                    'assertion_role':assertion}}
                                signed['signature']=base64.b64encode(key.sign(producer.signing_bytes(signed))).decode()
                                contexts[name]=json.dumps(signed).encode();self.primary_contexts[role]=(kind,service,name)
                    sink=io.BytesIO()
                    with zipfile.ZipFile(sink,'w',compression=zipfile.ZIP_DEFLATED) as zipped:
                        for name,raw in sorted(contexts.items()):zipped.writestr(name,raw)
                    raw=sink.getvalue();self.archives['901']=raw
                    self.artifacts.append({'id':901,'name':'SYNTHETIC-separate-producer-contexts','expired':False,'workflow_run':{'id':42,'head_sha':'a'*40,'head_branch':'main','repository_id':9},'digest':'sha256:'+hashlib.sha256(raw).hexdigest(),'size_in_bytes':len(raw)})
            # This patches a test wire factory only, never production helpers,
            # protected source guards, clocks, roots or trust calculations.
            with patch.object(fixture,'Wire',SignedWire):original=case.captured(full=True)
            captured=actual_job(case,'collect_ci_originals',{'run_id':'42','attempt':1,'revision':'a'*40,'job_id':'7','artifact_id':'901'})
            contexts={member['name']:member['reference'] for member in captured['result']['members']}
            proofs={}
            for role,(kind,service,name) in sorted(case.wire.primary_contexts.items()):
                job=actual_job(case,proof.KIND,{'profile':proof.PRODUCER,'subject_kind':kind,'service':service,'run_facts_job_id':original['run_facts_job_id'],'source_job_id':original['source_job_id'],
                    'subject':original['originals'][role],'attestation':contexts[name]})
                self.assertTrue(all(c['result']=='pass' for c in job['result']['checks']),job['result'])
                proofs[role]=job['id']
            self.assertEqual(len(proofs),15)
            parent=actual_job(case,'assess_measured',{**original,'profile':links.MEASURED,'history_capture_job_id':cutoff['id'],'proof_jobs':{},'producer_context_jobs':proofs})
            inner=parent['result']['assessment']['measured_result'];linked=inner['linked_assurance']
            ci=[g for g in linked['replay_groups'] if g['category']=='ci_v1_aggregate']
            contributing=[r for r in linked['roles'] if r['replay']['ci_group_references']]
            self.assertEqual(len(ci),2);self.assertEqual(len(contributing),45)
            failures={r['role']:[c for c in r['model_checks'] if c['result']!='pass'] for r in contributing if r['effective_level']!='attested'}
            self.assertEqual(failures,{})
            self.assertTrue(all(g['decision']['reservation_eligible'] for g in ci),ci)
            self.assertEqual(sum(any(d['scope']=='hash_transitive_archive_member' for d in r['proof_diagnostics']) for r in contributing),30)
            self.assertFalse(linked['coverage']['ci_execution_complete']);self.assertTrue(linked['coverage']['native_input_inventory_complete'])
            self.assertEqual(linked['evidence_trust'],'integrity_verified')
            joins.validate_snapshot(case.app,parent)
            saved=deepcopy(parent)
            print('ACTUAL_JOINED_BARRIER measured105_primary15_support30',flush=True)
            mixed=None
            if os.environ.get('AXIOM_JOINED_LEGACY_NAMESPACE_KEY'):
                own='image-ha-sync/subject.json'; selected=[]
                for prior in case.app.jobs.list_jobs(case.repo):
                    if prior['kind']=='collect_ci_originals' and prior['state']=='succeeded':
                        selected.extend(member['reference'] for member in prior['result'].get('members',()) if member['name']=='legacy-support-attestation.json')
                self.assertEqual(len(selected),1)
                legacy=actual_job(case,proof.KIND,{'profile':proof.LEGACY,'subject_kind':'evaluated_artifact','run_facts_job_id':original['run_facts_job_id'],
                    'source_job_id':original['source_job_id'],'subject':original['originals'][own],'attestation':selected[0]})
                self.assertTrue(all(c['result']=='pass' for c in legacy['result']['checks']),legacy['result'])
                mixed_request={**original,'profile':links.MEASURED,'history_capture_job_id':cutoff['id'],'proof_jobs':{own:legacy['id']},'producer_context_jobs':proofs}
                mixed=actual_job(case,'assess_measured',mixed_request)
                ml=mixed['result']['assessment']['measured_result']['linked_assurance'];mr=next(r for r in ml['roles'] if r['role']==own)
                self.assertEqual(len(mr['proof_diagnostics']),4)
                ld=[d for d in mr['proof_diagnostics'] if d['scope']=='legacy_statement_only'];self.assertEqual(len(ld),1)
                self.assertEqual(len(ld[0]['recorded_checks']),6);self.assertEqual({c['result'] for c in ld[0]['recorded_checks']},{'pass'})
                self.assertEqual(next(c['result'] for c in mr['model_checks'] if c['id']=='attestation_issuer_trusted'),'not_evaluated')
                self.assertNotEqual(mr['effective_level'],'attested')
                self.assertTrue(all(not g['decision']['reservation_eligible'] for g in ml['replay_groups'] if g['reference'] in mr['replay']['ci_group_references']))
                joins.validate_snapshot(case.app,mixed)
                from lib.axiom_runtime.contracts import RuntimeFault
                invalid={**mixed_request,'proof_jobs':{'image-ha-sync/manifest.json':legacy['id']}}
                before=case.app.jobs.list_jobs(case.repo)
                with self.assertRaises(RuntimeFault):case.app.prepare_submission('assess_measured',case.repo,invalid,actor=case.actor)
                self.assertEqual(case.app.jobs.list_jobs(case.repo),before)
                self.assertEqual(case.app.jobs.get(parent['id']),saved)
                print('ACTUAL_JOINED_BARRIER legacy6_semantic_and_raw_group_subjects_preserved_AND_unknown',flush=True)
            raw=staging.fixture.original_bytes(inner['base_result'],verified_at=datetime.now(timezone.utc).isoformat())
            wire=staging.StagingArchiveWire(staging.SourceWire(case.wire,raw),raw);token=case.folder/'provider.token'
            case.app.providers=staging.ProviderRegistry({case.repo:{'token_file':str(token)}},wire)
            profile={'provider':'github-actions','instance':'https://github.com','native_id':'9','path':case.repository['path'],'token_file':str(token)}
            case.app.ci=staging.CIRegistry({case.repo:profile},adapters={'github-actions':staging.GitHubActionsAdapter(wire,wire)})
            acquired=actual_job(case,'collect_ci_originals',{'run_id':'77','attempt':2,'revision':'b'*40,'job_id':'8','artifact_id':'900'})
            compose=actual_job(case,'capture_scm_source',{'commit':'a'*40,'path':'deployment/staging/compose.yml'})
            joined=actual_job(case,'assess_consolidated',{'profile':links.CONSOLIDATED,'measured_job_id':parent['id'],'staging_originals':{m['name'].removeprefix('stage/'):m['reference'] for m in acquired['result']['members']},
                'compose_original':compose['result']['original_reference'],'history_capture_job_id':cutoff['id'],'proof_jobs':{},'producer_context_jobs':{}})
            output=joined['result']['assessment']['consolidated_result'];out=output['linked_assurance']
            self.assertEqual(len(out['roles']),119);self.assertEqual(len(out['replay_groups']),4)
            self.assertEqual(case.app.jobs.get(parent['id']),saved);self.assertEqual(output['measured_result'],inner)
            self.assertEqual(sum(r['effective_level']=='attested' for r in out['roles']),45)
            ci=[g for g in out['replay_groups'] if g['category']=='ci_v1_aggregate']
            self.assertTrue(all(g['decision']['reservation_eligible'] and g['decision']['outcome']=='duplicate' for g in ci),ci)
            self.assertTrue(all(not g['decision']['reservation_eligible'] for g in out['replay_groups'] if g['category']=='native_composite_inputs'))
            self.assertFalse(out['coverage']['ci_execution_complete']);self.assertEqual(out['evidence_trust'],'integrity_verified')
            joins.validate_snapshot(case.app,joined)
            print('ACTUAL_JOINED_BARRIER consolidated119_complete',flush=True)
            # Actual large public report (>old128KiB) and deterministic manual
            # receiving use the genuine119-role result without capacity padding.
            from test_axiom_runtime_providers import WireProvider
            publication=WireProvider(case.repository, 'SYNTHETIC-token')
            case.app.providers=staging.ProviderRegistry({case.repo:{'token_file':str(token)}},publication)
            token.write_text('SYNTHETIC-token')
            report=actual_job(case,'prepare_proposal',{'evaluation_job_id':joined['id'],'export_profile':links.REPORT})
            plan=report['result']['plan']
            self.assertEqual(plan['version'],2)
            self.assertGreater(max(item['size'] for item in plan['files']),128*1024)
            self.assertLessEqual(max(item['size'] for item in plan['files']),512*1024)
            applied=_browser_apply(case,report,publication) if enriched else None
            received=actual_job(case,'intake_native_result',{'profile':links.MANUAL,'report_job_id':report['id']})
            duplicate=actual_job(case,'intake_native_result',{'profile':links.MANUAL,'report_job_id':report['id']})
            self.assertEqual(received['result']['outcome'],'recorded');self.assertEqual(duplicate['result']['outcome'],'duplicate')
            self.assertEqual(received['result']['record'],duplicate['result']['record'])
            from lib.axiom_runtime import native_result_intake as intake
            page=intake.history(case.app,case.repo,profile=links.MANUAL)
            self.assertEqual(len(page['entries']),1)
            self.assertEqual(page['entries'][0]['recorded_projection']['linked_assurance'],out)
            intake.validate_snapshot(case.app,received);intake.validate_snapshot(case.app,duplicate)
            print('ACTUAL_JOINED_BARRIER large_report_recorded_duplicate_history119',flush=True)
            # Real FS-lock boundary exercises inherited-only authority drift:
            # the request's own producer_context_jobs is empty, while fifteen
            # immutable producer parents enter through the measured parent.
            import fcntl,threading,time
            request={k:deepcopy(v) for k,v in joined['payload'].items() if k not in joins.PREPARED}
            prepared=case.app.prepare_submission('assess_consolidated',case.repo,request,actor=case.actor)
            queued=case.app.jobs.submit('assess_consolidated',case.repo,prepared,actor=case.actor,idempotency_key='actual-inherited-authority-drift')
            directory=case.app.evidence._receipts(case.repo,create=False)
            lock=os.open('.write.lock',os.O_RDWR|getattr(os,'O_NOFOLLOW',0),dir_fd=directory)
            before=set((case.app.evidence.root/'blobs').iterdir());answers=[]
            from lib.axiom_runtime import assurance_history as history
            sequence=history.read_view(case.app).sequence
            fcntl.flock(lock,fcntl.LOCK_EX)
            from test_axiom_runtime_native_domain_restore import observe_original_call
            entered=threading.Event();done=threading.Event();worker_errors=[]
            def actual_worker():
                try:
                    # Observe the real original call after material/prefix work;
                    # no method/body/global/default is replaced or trusted flag set.
                    with observe_original_call(case.app.evidence.put,entered.set):
                        answers.append(case.app.jobs.run_one({'assess_consolidated':case.app.execute}))
                except BaseException as error:worker_errors.append(error)
                finally:done.set()
            thread=threading.Thread(target=actual_worker)
            try:
                thread.start();prelude_deadline=time.monotonic()+600
                while not entered.wait(.01):
                    if done.is_set():self.fail('worker completed before real publication boundary: '+repr(worker_errors or answers))
                    self.assertLess(time.monotonic(),prelude_deadline,'bounded fixture prelude did not enter original EvidenceStore.put')
                # The original90s publication-window budget starts at the actual
                # put stage, not before arbitrarily large historical preparation.
                deadline=time.monotonic()+90
                while time.monotonic()<deadline and set((case.app.evidence.root/'blobs').iterdir())==before:time.sleep(.01)
                self.assertNotEqual(set((case.app.evidence.root/'blobs').iterdir()),before,'did not reach genuine body publication boundary')
                self.assertTrue(thread.is_alive())
                with case.app.jobs.store.transaction(write=False) as session:
                    self.assertEqual(session.execute('SELECT COUNT(*) AS n FROM axiom_runtime_assurance_history_entries').fetchone()['n'],sequence)
                authority['roots'][0]['status']='revoked';resource.write_text(json.dumps(authority))
            finally:
                fcntl.flock(lock,fcntl.LOCK_UN);os.close(lock);os.close(directory)
                # Always let this exact worker terminate before fixture cleanup
                # closes its application/lease. Outer isolated-case budget applies.
                thread.join()
            self.assertFalse(worker_errors,repr(worker_errors));self.assertTrue(done.is_set());self.assertEqual(len(answers),1)
            self.assertEqual(answers[0]['id'],queued['id']);self.assertEqual(answers[0]['state'],'failed')
            self.assertEqual(answers[0]['error'],'assurance_join_current_authority_changed_before_publication')
            self.assertEqual(history.read_view(case.app).sequence,sequence)
            # Recorded eligibility/root checks survive current revocation; no
            # current action may inherit that admission for a new assessment.
            authority['roots'][0]['status']='revoked';resource.write_text(json.dumps(authority));joins.validate_snapshot(case.app,parent);joins.validate_snapshot(case.app,joined)
            phase('source2_lineage_started')
            extra_jobs=_actual_source2_lineage_jobs(case) if enriched else []
            phase('source2_lineage_returned', count=len(extra_jobs))
            expectations=artifact_bodies=foreign_job=None
            if os.environ.get('AXIOM_JOINED_BROWSER_ARTIFACT_OUTPUT'):
                expectations,artifact_bodies,foreign_job=_browser_public_expectations(case,joined,report,applied,received,page)
            if os.environ.get('AXIOM_JOINED_TEST_EXPORT'):
                destination=Path(os.environ['AXIOM_JOINED_TEST_EXPORT']);destination.parent.mkdir(parents=True,exist_ok=True)
                destination.write_text(json.dumps({'classification':'ACTUAL_COMMON_15_PRIMARY_PROOFS45_SUPPORT_CONTRIBUTORS105_TO119_SYNTHETIC_ROOT_PROVIDER_NO_WHOLE_CI_ACCEPTANCE','repository_id':case.repo,'contracts':links.contracts(case.app,case.repo),'capture_result':cutoff['result'],'measured_job':parent,'legacy_mixed_job':mixed,'report_job':report,'intake_job':received,'intake_history':page,
                    'applied_job':applied,'source2_lineage_jobs':extra_jobs,'joined_job':{'id':joined['id'],'repository_id':case.repo,'kind':joined['kind'],'state':joined['state'],'result':joined['result']}},indent=2)+'\n')
            from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
            from lib.axiom_runtime.crypto import CryptographySigner, KeyRegistry, TrustKey
            from lib.axiom_runtime import streaming_snapshots as streams
            from lib.axiom_runtime.snapshot_closure import validate_closure
            from lib.axiom_runtime.bootstrap import create_runtime
            # Every own fixture job, not just selected parents. Workers are now
            # terminal; source/result/header/event seals are read authentically.
            with case.app.jobs.store.transaction(write=False) as session:
                identifiers=[row['id'] for row in session.execute(
                    'SELECT id FROM axiom_runtime_jobs ORDER BY id').fetchmany(257)]
            self.assertLessEqual(len(identifiers),256)
            before_jobs={};events={}
            for identifier in identifiers:
                started=time.monotonic();phase('source_job_capture_started', id=identifier)
                before_jobs[identifier]=case.app.jobs.get(identifier)
                events[identifier]=case.app.jobs.events(identifier)
                phase('source_job_capture_returned', id=identifier,
                    kind=before_jobs[identifier]['kind'], seconds=time.monotonic()-started)
            source_original=evidence_original=None
            if extra_jobs:
                from lib.axiom_runtime import source_jobs,source_lineage
                _,source_version,_=source_jobs.original(case.app,case.repo,extra_jobs[0]['id'])
                source_original=(source_version.original_bytes,source_version.as_dict())
                evidence_original=case.app.evidence.get(case.repo,extra_jobs[1]['result']['id'])[0]
            case.app.close()
            backup=MLDSA65PrivateKey.generate();private=case.folder/'SYNTHETIC-backup-private';public=case.folder/'SYNTHETIC-backup-public'
            private.write_bytes(backup.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));private.chmod(0o600)
            public.write_bytes(backup.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
            signer=CryptographySigner(KeyRegistry({'joined-backup':TrustKey('joined-backup',public,'2020-01-01T00:00:00Z','2100-01-01T00:00:00Z')}))
            case.config['streaming_snapshot']={'max_bytes':256*1024**2}
            options={'deployment_id':'joined-family-test','runtime_revision':'a'*40,'snapshot_id':'actual119-receiving',
                'encryption_key':os.urandom(32),'signer':signer,'key_id':'joined-backup','private_key_path':private,'validate_closure':validate_closure}
            context=streams.snapshot_context(case.config,**{name:options[name] for name in ('deployment_id','runtime_revision','snapshot_id')},signing_key_id='joined-backup')
            self.assertEqual(context['schema_version'],4)
            if recorder:
                # Only encryption keys and public context/resources. Never the
                # private signer, provider token, DSN or full operator config.
                recorder.save('SYNTHETIC-backup-encryption-key.bin', options['encryption_key'])
                recorder.save('exact-context.json', (json.dumps(context,indent=2)+'\n').encode())
                recorder.save('public-snapshot-signer.pem', public.read_bytes())
                recorder.save('producer-authority-final.json', resource.read_bytes())
            bundle=case.folder/'actual119-joined.axs'
            started=time.monotonic();phase('signed_backup_started')
            streams.backup_runtime(case.config,bundle,**options)
            phase('signed_backup_returned', seconds=time.monotonic()-started)
            if recorder:
                recorder.save('original.axs', bundle.read_bytes())
            target={**case.config,'state_root':str(case.folder/'fresh-119-restored')}
            if pg_mapping is not None:target['database']={'driver':'postgresql','dsn':pg_mapping.dsn('restore')}
            # Historical restore needs neither old actor grants nor live source/root files.
            target=deepcopy(target);target['oidc']['grants']={}
            self.assertEqual(target['oidc']['grants'],{})
            started=time.monotonic();phase('signed_fresh_restore_started')
            restored=streams.restore_runtime(target,bundle,expected_context=context,encryption_key=options['encryption_key'],verifier=signer,validate_closure=validate_closure)
            self.assertTrue(restored['restored'])
            self.assertEqual(restored['jobs'],len(before_jobs))
            phase('signed_fresh_restore_returned', jobs=restored['jobs'],
                files=restored['files'], seconds=time.monotonic()-started)
            started=time.monotonic();phase('target_runtime_started')
            with create_runtime(target) as recovered:
                phase('target_runtime_returned', seconds=time.monotonic()-started)
                _assert_target_jobs(self,recovered,before_jobs,events,phase)
                # Mandatory restore _parse_payload already validated ALL jobs on
                # staging. Keep ONE complete real target Joined119 reader too:
                # this tests actual PostgreSQL custody/proof/history semantics,
                # while avoiding recursively revalidating the same graph for
                # each parent/report/manual job in the equality loop above.
                started=time.monotonic();phase('target_joined119_closure_started', id=joined['id'])
                validate_closure(recovered,joined)
                phase('target_joined119_closure_returned', seconds=time.monotonic()-started)
                if extra_jobs:
                    _assert_target_source2(self,recovered,case.repo,extra_jobs,source_original,evidence_original,phase)
                started=time.monotonic();phase('target_complete_manual_history_started')
                self.assertEqual(intake.history(recovered,case.repo,profile=links.MANUAL),page)
                phase('target_complete_manual_history_returned', seconds=time.monotonic()-started)
            print('ACTUAL_JOINED_BARRIER signed_fresh_schema4_restore_exact_history_no_old_grants',flush=True)
            if os.environ.get('AXIOM_JOINED_BROWSER_ARTIFACT_OUTPUT'):
                _retain_browser_input(case,bundle,context,options['encryption_key'],public,resource,restored,expectations,artifact_bodies)
            if os.environ.get('AXIOM_JOINED_BACKUP_EXPORT'):
                output=Path(os.environ['AXIOM_JOINED_BACKUP_EXPORT'])
                self.assertTrue(output.is_absolute());self.assertFalse(output.is_symlink());output.mkdir(mode=0o700,parents=True,exist_ok=True)
                import stat
                info=output.stat();self.assertEqual(info.st_uid,os.geteuid());self.assertEqual(stat.S_IMODE(info.st_mode),0o700)
                retained={'original.axs':bundle.read_bytes(),'exact-context.json':(json.dumps(context,indent=2)+'\n').encode(),
                    'public-snapshot-signer.pem':public.read_bytes(),'synthetic-backup-key.bin':options['encryption_key'],
                    'actual-restore-summary.json':(json.dumps({'classification':'ACTUAL_'+case.config['database']['driver'].upper()+'4_SYNTHETIC_PRODUCER_AND_BACKUP_ROOTS','restored':restored,
                        'packet_sha512':hashlib.sha512(bundle.read_bytes()).hexdigest(),'retained_job_ids':sorted(before_jobs),'schema_version':4,
                        'old_actor_grants_required':False,'current_root_revoked':True,'operational_authority':False,'whole_goal_complete':False},indent=2)+'\n').encode()}
                for name,body in retained.items():
                    with (output/name).open('xb') as handle:handle.write(body)
                    (output/name).chmod(0o600)
        finally:
            case.doCleanups()
            if pg_mapping is not None:pg_mapping.clean(('main','restore'))
