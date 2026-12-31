"""Negative admission and content-binding tests for the complete five-image profile."""
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
from lib.container_typed_evidence import LEGACY_PROFILE, PROFILE, SERVICES, NAMES, SBOM_NAMES, verify_bundle, verify_docker_archive
from lib.evidence_trust import load_freshness_policy, promote_effective_level, verify_trust_capture
from intake_ha_container_trust import bind_artifact, extract_selected, prior_for_evidence_type
from generate_typed_evidence_results_index import project_result
from jsonschema import Draft202012Validator
from test_oci_image_archive import oci_image, packed


def image_tar(path, corrupt_layer=False):
    layer = b'layer bytes'
    config = json.dumps({'config': {'Labels': {'org.opencontainers.image.revision': 'a'*40}}, 'rootfs': {'diff_ids': ['sha256:'+hashlib.sha256(layer).hexdigest()]}}).encode()
    digest = hashlib.sha256(config).hexdigest()
    files = {'config.json': config, 'layer.tar': layer if not corrupt_layer else b'wrong',
             'manifest.json': json.dumps([{'Config':'config.json', 'Layers':['layer.tar']}]).encode()}
    with tarfile.open(path, 'w') as tar:
        for name, content in files.items():
            info=tarfile.TarInfo(name);info.size=len(content);tar.addfile(info,io.BytesIO(content))
    return 'sha256:'+digest


class ContainerTypedTests(unittest.TestCase):
    def bundle(self, root, *, oci=False):
        run={'id':123,'repository':{'id':9,'full_name':'joku-dev/ha-CPsWMS'},'head_sha':'a'*40,
             'head_branch':'main','event':'push','status':'completed','conclusion':'success',
             'path':'.github/workflows/l1-measured-evidence.yml','name':'L1 Measured Evidence',
             'run_attempt':1,'html_url':'https://github.com/joku-dev/ha-CPsWMS/actions/runs/123',
             'created_at':'2026-09-17T10:00:00Z','updated_at':'2026-09-17T10:05:00Z',
             'referenced_workflows':[{'path':'joku-dev/devsecops-governance-framework/.github/workflows/devsecops-baseline-l1-v1.1.3.yml@l1-baseline-v1.1.3',
                                      'ref':'refs/tags/l1-baseline-v1.1.3','sha':'b'*40}]}
        context={'repository':run['repository']['full_name'],'commit':run['head_sha'],'run_id':'123','attempt':'1','event':'push'}
        report={'context':context,'report_type':'l1-measured-evidence-coverage','evidence_errors':{},
                'reference_baseline':'l1-baseline-v1.1.3',
                'official_compliance_result':False,'enforcement':'report-only','production_approval':False,
                'images':{},'vulnerability_severities':{},'test_summary':{'pass':57}}
        declaration={'profile':PROFILE,'enforcement':'report-only','context':context,'images':{}}
        bundles,paths={},{}
        for n,service in enumerate(SERVICES):
            path=root/service;path.mkdir();paths[service]=path
            if oci:
                original=oci_image(layers=(('synthetic image '+service).encode(),))
                (path/'image.tar').write_bytes(packed(original['files']));image_id=original['image_id']
            else:
                image_id=image_tar(path/'image.tar')
            archive_hash=hashlib.sha256((path/'image.tar').read_bytes()).hexdigest()
            values={'subject.json':{'service':service,'commit':run['head_sha'],'image_id':image_id,'archive_sha256':archive_hash},
                    'sbom.cyclonedx.json':{'bomFormat':'CycloneDX','specVersion':'1.6',
                        'metadata':{'component':{'type':'container','properties':[{'name':'aquasecurity:trivy:ImageID','value':image_id}]}},
                        'components':[{'type':'library','name':'package-a','version':'1.0'}]},
                    'sbom.execution.json':{'exit_code':0,'execution_ok':True,'command':['trivy','image','--image-src','docker','--format','cyclonedx','--output','sbom.cyclonedx.json',image_id]},
                    'vulnerabilities.json':{'Metadata':{'ImageID':image_id},'Results':[{'Target':'os','Vulnerabilities':[]}]},
                    'vulnerabilities.execution.json':{'exit_code':0,'execution_ok':True,'command':['trivy','image','--image-src','docker',image_id]},
                    'archive.execution.json':{'exit_code':0,'execution_ok':True},
                    'trivy-version.execution.json':{'exit_code':0,'execution_ok':True}}
            if oci:values['subject.json']['archive_config_digest']=original['config_digest']
            for name,value in values.items():(path/name).write_text(json.dumps(value))
            (path/'trivy-version.log').write_text('Version: 0.70.0\n')
            manifest={'context':{**context,'observed_at':'2026-09-17T10:02:00Z'},'files':{
                name:{'sha256':hashlib.sha256((path/name).read_bytes()).hexdigest(),'bytes':(path/name).stat().st_size} for name in NAMES}}
            (path/'manifest.json').write_text(json.dumps(manifest))
            artifact={'id':n+1,'name':'l1-image-'+service,'expired':False,'size_in_bytes':100,
                      'verified_zip_sha256':'f'*64,'workflow_run':{'id':123,'head_sha':run['head_sha'],'head_branch':'main','repository_id':9}}
            bundles[service]=({name:(path/name).read_bytes() for name in ('manifest.json','subject.json','vulnerabilities.json','vulnerabilities.execution.json')},artifact)
            report['images'][service]={'image_id':image_id}
            declaration['images'][service]={'artifact_name':artifact['name'],'image_id':image_id,
                'archive_sha256':archive_hash,
                'sbom_sha256':manifest['files']['sbom.cyclonedx.json']['sha256'],'sbom_component_count':1}
        coverage_artifact={'id':99,'name':'l1-control-coverage','verified_zip_sha256':'c'*64}
        return run,report,declaration,bundles,paths,coverage_artifact

    def verify(self, args, baseline_run=None):
        return verify_bundle(*args[:5], verified_at='2026-09-17T10:06:00Z',
                             coverage_artifact=args[5], baseline_run=baseline_run)

    def test_all_five_images_verified_and_projected(self):
        with tempfile.TemporaryDirectory() as temp:
            args=self.bundle(Path(temp)); trusts=self.verify(args)
        self.assertEqual({'vulnerability_scan','sbom'},set(trusts))
        for trust in trusts.values():
            self.assertEqual('integrity_verified',trust['effective_level'])
            self.assertEqual(5,len(trust['capture']['observations']['container_images']))
            self.assertEqual(35,len(trust['capture']['subjects']))
            self.assertFalse(trust['capture']['observations']['independent_attestation'])
            Draft202012Validator(json.loads((ROOT/'schemas/evidence-trust-record.schema.json').read_text())).validate(trust)
            checks={check['id']:check['result'] for check in trust['checks']}
            self.assertEqual('pass',checks['baseline_ref_resolved'])
            self.assertEqual('pass',checks['custody_recorded'])
            self.assertEqual(6,len(trust['capture']['custody_record']['raw_artifacts']))
        vulnerability=project_result({'evidence_type':'vulnerability_scan','trust':trusts['vulnerability_scan']},ROOT/'status/fake.json')
        sbom=project_result({'evidence_type':'sbom','trust':trusts['sbom']},ROOT/'status/fake.json')
        self.assertEqual(5,len(vulnerability['container_images']))
        self.assertEqual(5,len(sbom['container_images']))
        self.assertEqual(5,sbom['component_count'])
        self.assertEqual('CycloneDX',sbom['format']['name'])
        freshness=next(c for c in trusts['sbom']['checks'] if c['id']=='freshness_evaluated')
        self.assertEqual('pass',freshness['result'])

    def test_complete_checks_advance_only_after_replay_evaluation(self):
        from lib.result_ledger import apply_replay_assessment
        with tempfile.TemporaryDirectory() as temp:
            trusts=self.verify(self.bundle(Path(temp)))
        for trust in trusts.values():
            self.assertEqual('integrity_verified',trust['effective_level'])
            assessed=apply_replay_assessment(trust,[])
            assessed['effective_level']=promote_effective_level(assessed['effective_level'],assessed['checks'])
            self.assertEqual('provenance_verified',assessed['effective_level'])

    def test_all_five_oci_images_keep_separate_sbom_scan_and_conservative_trust(self):
        with tempfile.TemporaryDirectory() as temp:
            args=self.bundle(Path(temp),oci=True);trusts=self.verify(args)
            for service,path in args[4].items():
                subject=json.loads((path/'subject.json').read_text())
                self.assertNotEqual(subject['image_id'],subject['archive_config_digest'])
        for trust in trusts.values():
            self.assertEqual('integrity_verified',trust['effective_level'])
            self.assertEqual(5,len(trust['capture']['observations']['container_images']))
            self.assertFalse(trust['capture']['observations']['independent_attestation'])
            Draft202012Validator(json.loads((ROOT/'schemas/evidence-trust-record.schema.json').read_text())).validate(trust)

    def test_new_config_claim_cannot_be_inconsistent_or_null(self):
        for claim in (None,'sha256:'+'f'*64):
            with tempfile.TemporaryDirectory() as temp:
                args=self.bundle(Path(temp),oci=True);path=args[4][SERVICES[0]]
                subject=json.loads((path/'subject.json').read_text());subject['archive_config_digest']=claim
                (path/'subject.json').write_text(json.dumps(subject))
                manifest=json.loads((path/'manifest.json').read_text())
                manifest['files']['subject.json']={'sha256':hashlib.sha256((path/'subject.json').read_bytes()).hexdigest(),'bytes':(path/'subject.json').stat().st_size}
                args[3][SERVICES[0]][0]['subject.json']=json.dumps(subject).encode()
                args[3][SERVICES[0]][0]['manifest.json']=json.dumps(manifest).encode()
                with self.subTest(claim=claim),self.assertRaisesRegex(ValueError,'[Cc]onfig'):
                    self.verify(args)

    def test_baseline_and_custody_tampering_do_not_advance_level(self):
        from lib.result_ledger import apply_replay_assessment
        with tempfile.TemporaryDirectory() as temp:
            args=self.bundle(Path(temp))
            args[0]['referenced_workflows']=[]
            trusts=self.verify(args)
        for trust in trusts.values():
            checks={check['id']:check['result'] for check in trust['checks']}
            self.assertEqual('fail',checks['baseline_ref_resolved'])
            assessed=apply_replay_assessment(trust,[])
            self.assertEqual('integrity_verified',assessed['effective_level'])

    def paired_run(self, producer):
        return {
            'id':456,'run_attempt':1,'path':'.github/workflows/devsecops-baseline.yml',
            'event':'push','head_branch':'main','head_sha':producer['head_sha'],
            'status':'completed','conclusion':'success','head_repository':dict(producer['repository']),
            'repository':dict(producer['repository']),
            'html_url':'https://github.com/joku-dev/ha-CPsWMS/actions/runs/456',
            'referenced_workflows':producer.pop('referenced_workflows'),
        }

    def test_same_commit_successful_mainline_baseline_run_can_bind_evidence(self):
        from lib.result_ledger import apply_replay_assessment
        with tempfile.TemporaryDirectory() as temp:
            args=self.bundle(Path(temp))
            baseline_run=self.paired_run(args[0])
            args[0]['referenced_workflows']=[]
            trusts=self.verify(args,baseline_run=baseline_run)
        for trust in trusts.values():
            baseline=trust['capture']['observations']['baseline_resolution']
            checks={check['id']:check['result'] for check in trust['checks']}
            self.assertEqual('456',baseline['baseline_run']['run_id'])
            self.assertEqual('pass',checks['baseline_ref_resolved'])
            baseline_check=next(check for check in trust['checks'] if check['id']=='baseline_ref_resolved')
            self.assertIn('baseline_run.head_sha',baseline_check['evidence_refs'])
            assessed=apply_replay_assessment(trust,[])
            assessed['effective_level']=promote_effective_level(assessed['effective_level'],assessed['checks'])
            self.assertEqual('provenance_verified',assessed['effective_level'])

    def test_l1_workflow_identity_and_ambiguity_cannot_be_substituted(self):
        from lib.result_ledger import apply_replay_assessment
        with tempfile.TemporaryDirectory() as temp:
            args=self.bundle(Path(temp))
            run=args[0]
            pair=self.paired_run(run)
            ref,=pair['referenced_workflows']
            path=ref['path']
            nested=dict(ref,path=path.replace('l1-v1.1.3','reusable'))
            pair['referenced_workflows']=[nested,ref]
            for refs in (
                [ref,ref], [dict(ref,path=path.replace('joku-dev/','other/'))],
                [dict(ref,path=path.replace('v1.1.3.yml','v1.1.2.yml'))],
                [dict(ref,path=path.replace('@l1-baseline-v1.1.3','@main'))],
                [dict(ref,ref='refs/tags/l1-baseline-v1.1.2')],
                [dict(ref,sha='0'*40)], [dict(ref,sha='x'*40)],
                [None], [dict(ref,path=None)],
            ):
                for direct in (True,False):
                    with self.subTest(direct=direct,refs=refs):
                        run['referenced_workflows']=refs if direct else []
                        candidate=pair if direct else dict(pair,referenced_workflows=refs)
                        for trust in self.verify(args,baseline_run=candidate).values():
                            checks={row['id']:row['result'] for row in trust['checks']}
                            self.assertEqual('fail',checks['baseline_ref_resolved'])
                            self.assertEqual('integrity_verified',apply_replay_assessment(trust,[])['effective_level'])
            # GitHub reports the nested generic workflow as well as the versioned entry.
            for direct in (True,False):
                run['referenced_workflows']=[nested,ref] if direct else []
                for trust in self.verify(args,baseline_run=pair).values():
                    result=trust['capture']['observations']['baseline_resolution']
                    self.assertEqual(path,result['workflow_path'])
                    self.assertEqual(None if direct else '456',
                                     result['baseline_run'] and result['baseline_run']['run_id'])

    def test_joined_baseline_distinguishes_absence_from_conflicting_provider_data(self):
        from lib.axiom_runtime.assurance_join_jobs import _baseline
        with tempfile.TemporaryDirectory() as temp:
            run=self.bundle(Path(temp))[0]
            pair=self.paired_run(run)
            ref,=pair['referenced_workflows']
            for row,other,expected in (
                (run,None,'not_evaluated'), (run,pair,'pass'),
                (dict(run,event='pull_request'),pair,'fail'),
                (dict(run,id=None),pair,'fail'),
                (dict(run,referenced_workflows=[dict(ref,path=ref['path'].replace(
                    '@l1-baseline-', '@refs/tags/l1-baseline-'))]),None,'pass'),
                (dict(run,referenced_workflows=None),pair,'fail'),
                (dict(run,referenced_workflows=[ref,ref]),pair,'fail'),
                (dict(run,referenced_workflows=[dict(ref,sha='0'*40)]),None,'fail'),
                (run,dict(pair,repository=None),'fail'),
            ):
                with self.subTest(row=row,other=other):
                    result,detail=_baseline({'run':row},other)
                    self.assertEqual(expected,result)
                    self.assertEqual(expected,detail['result'])

    def test_paired_baseline_requires_same_commit_successful_mainline_run(self):
        with tempfile.TemporaryDirectory() as temp:
            args=self.bundle(Path(temp))
            producer=args[0]
            valid=self.paired_run(producer)
            producer['referenced_workflows']=[]
            invalid_runs=[
                dict(valid,head_sha='f'*40), dict(valid,event='workflow_dispatch'),
                dict(valid,conclusion='failure'), dict(valid,head_branch='feature'),
                dict(valid,head_repository=dict(valid['head_repository'],id=10)),
                dict(valid,repository=dict(valid['repository'],id=10)),
                dict(valid,repository=dict(valid['repository'],full_name='another/repository')),
                dict(valid,repository=None), dict(valid,head_repository={}),
                dict(valid,id=producer['id']), dict(valid,run_attempt=False),
            ]
            for baseline_run in invalid_runs:
                trusts=self.verify(args,baseline_run=baseline_run)
                for trust in trusts.values():
                    checks={check['id']:check['result'] for check in trust['checks']}
                    self.assertEqual('fail',checks['baseline_ref_resolved'])

    def test_normalized_custody_digest_is_recomputed(self):
        from lib.result_ledger import apply_replay_assessment
        with tempfile.TemporaryDirectory() as temp:
            args=self.bundle(Path(temp));trust=self.verify(args)['sbom']
            tampered=deepcopy(trust['capture']['custody_record'])
            tampered['normalized_digest']='0'*64
            subject_paths={service.replace('-', '_')+'_'+name.replace('.', '_').replace('-', '_'):
                           args[4][service]/name for service in SERVICES for name in SBOM_NAMES}
            checked=verify_trust_capture(trust,repository_id='joku-dev/ha-CPsWMS',commit_id='a'*40,
                run_id='123',artifact_name='l1-control-coverage',subject_paths=subject_paths,
                verified_at='2026-09-17T10:06:00Z',
                freshness_policy=load_freshness_policy(ROOT/'model/evidence/evidence-freshness-policies.yaml','freshness-sbom-subject-bound'),
                produced_at='2026-09-17T10:02:00Z',freshness_subject_bound=True,
                baseline={'ref':'refs/tags/l1-baseline-v1.1.3','sha':'b'*40},baseline_ref='l1-baseline-v1.1.3',
                custody_record=tampered)
        checks={check['id']:check['result'] for check in checked['checks']}
        self.assertEqual('fail',checks['custody_recorded'])
        self.assertEqual('integrity_verified',apply_replay_assessment(checked,[])['effective_level'])

    def test_tampered_archive_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            args=self.bundle(Path(temp)); (args[4][SERVICES[0]]/'image.tar').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'digest mismatch'): self.verify(args)

    def test_tampered_or_wrongly_bound_sbom_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            args=self.bundle(Path(temp)); path=args[4][SERVICES[0]]/'sbom.cyclonedx.json'
            sbom=json.loads(path.read_text());sbom['metadata']['component']['properties'][0]['value']='sha256:'+'0'*64
            path.write_text(json.dumps(sbom))
            manifest=json.loads((args[4][SERVICES[0]]/'manifest.json').read_text())
            manifest['files']['sbom.cyclonedx.json']={'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'bytes':path.stat().st_size}
            (args[4][SERVICES[0]]/'manifest.json').write_text(json.dumps(manifest))
            args[3][SERVICES[0]][0]['manifest.json']=json.dumps(manifest).encode()
            args[2]['images'][SERVICES[0]]['sbom_sha256']=manifest['files']['sbom.cyclonedx.json']['sha256']
            with self.assertRaisesRegex(ValueError,'SBOM format, contents or image binding'): self.verify(args)

    def test_archive_config_and_layer_must_match(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'image.tar'; identity=image_tar(path)
            with self.assertRaisesRegex(ValueError,'config'):verify_docker_archive(path,'sha256:'+'0'*64)
            image_tar(path,corrupt_layer=True)
            with self.assertRaisesRegex(ValueError,'layer'):verify_docker_archive(path,identity)

    def test_missing_image_or_wrong_declaration_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            args=self.bundle(Path(temp));args[2]['images'].pop(SERVICES[0])
            with self.assertRaisesRegex(ValueError,'Incomplete'):self.verify(args)

    def test_wrong_attempt_in_manifest_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            args=self.bundle(Path(temp));raw=args[3][SERVICES[0]][0]
            manifest=json.loads(raw['manifest.json']);manifest['context']['attempt']='2';raw['manifest.json']=json.dumps(manifest).encode()
            with self.assertRaisesRegex(ValueError,'context'):self.verify(args)

    def test_manual_and_pr_runs_not_official(self):
        with tempfile.TemporaryDirectory() as temp:
            args=self.bundle(Path(temp))
            for event in ('pull_request','workflow_dispatch'):
                args[0]['event']=event
                with self.assertRaisesRegex(ValueError,'main push'):self.verify(args)

    def test_artifact_authoritative_binding_and_duplicates(self):
        with tempfile.TemporaryDirectory() as temp:
            args=self.bundle(Path(temp));a=args[3][SERVICES[0]][1]
            with self.assertRaisesRegex(ValueError,'exactly one'):bind_artifact([a,a],a['name'],args[0])
            a=deepcopy(a);a['workflow_run']['head_sha']='wrong'
            with self.assertRaisesRegex(ValueError,'binding'):bind_artifact([a],a['name'],args[0])

    def _time_bundle(self, times, profile=PROFILE):
        with tempfile.TemporaryDirectory() as temp:
            args = self.bundle(Path(temp))
            args[2]['profile'] = profile
            for service, value in zip(SERVICES, times, strict=True):
                if profile == LEGACY_PROFILE:
                    for key in ('sbom_sha256', 'sbom_component_count'):
                        del args[2]['images'][service][key]
                raw = args[3][service][0]
                manifest = json.loads(raw['manifest.json'])
                if value is None:
                    del manifest['context']['observed_at']
                else:
                    manifest['context']['observed_at'] = value
                raw['manifest.json'] = json.dumps(manifest).encode()
                (args[4][service] / 'manifest.json').write_bytes(raw['manifest.json'])
            return verify_bundle(*args[:5], verified_at='2026-09-18T10:02:00.0000002Z',
                                 coverage_artifact=args[5])

    def test_every_image_time_counts_at_full_precision_in_both_profiles(self):
        edge = '2026-09-17T12:02:00.00000020+02:00'
        old = '2026-09-17T10:02:00.0000001Z'
        recent = '2026-09-17T10:02:00.0000003Z'
        future = '2026-09-18T10:02:00.0000003Z'
        for profile in (LEGACY_PROFILE, PROFILE):
            for times, expected, limiting, earliest in (
                ([recent] * 4 + [edge], 'pass', edge, edge),
                ([recent] * 4 + [old], 'fail', old, old),
                ([old] + [recent] * 4, 'fail', old, old),
                ([recent] * 4 + [future], 'fail', future, recent),
                ([future, recent, old, edge, recent], 'fail', old, old),
            ):
                with self.subTest(profile=profile, times=times):
                    result = self._time_bundle(times, profile)
                    scan = result['vulnerability_scan']
                    check = next(c for c in scan['checks'] if c['id'] == 'freshness_evaluated')
                    self.assertEqual(expected, check['result'])
                    self.assertEqual(limiting, check['produced_at'])
                    self.assertEqual(limiting, scan['capture']['produced_at'])
                    self.assertEqual('integrity_verified', scan['effective_level'])
                    if profile == PROFILE:
                        sbom = result['sbom']
                        self.assertEqual(earliest, sbom['capture']['produced_at'])
                        bound = next(c for c in sbom['checks'] if c['id'] == 'freshness_evaluated')
                        self.assertEqual('pass', bound['result'])
                    else:
                        self.assertNotIn('sbom', result)

    def test_invalid_or_missing_image_time_cannot_hide_behind_a_current_scan(self):
        for invalid in (None, '2026-09-17T10:02Z',
                        '2026-09-17T10:02:01+00:60', '2026-09-17T10:02:01', False):
            with self.subTest(time=invalid), self.assertRaisesRegex(ValueError, 'image observation time'):
                self._time_bundle(['2026-09-17T10:02:01Z'] * 4 + [invalid])

    def test_expired_freshness_does_not_become_new_when_rehashed(self):
        with tempfile.TemporaryDirectory() as temp:
            args=self.bundle(Path(temp));trust=verify_bundle(*args[:5],verified_at='2026-09-19T10:06:00Z',
                coverage_artifact=args[5])['vulnerability_scan']
        check=next(c for c in trust['checks'] if c['id']=='freshness_evaluated')
        self.assertEqual('fail',check['result'])

    def test_zip_selection_does_not_extract_untrusted_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);archive=root/'x.zip'
            with zipfile.ZipFile(archive,'w') as z:z.writestr('../escape','bad');z.writestr('subject.json','{}')
            extract_selected(archive,root/'out',['subject.json'])
            self.assertFalse((root/'escape').exists())
            self.assertEqual('{}',(root/'out/subject.json').read_text())

    def test_replay_history_is_scoped_by_evidence_type(self):
        snapshots=[{'trust':{'capture':{'evidence_type':'vulnerability_scan'}}},
                   {'trust':{'capture':{'evidence_type':'sbom'}}}]
        self.assertEqual([snapshots[1]],prior_for_evidence_type(snapshots,'sbom'))

if __name__=='__main__':unittest.main()
