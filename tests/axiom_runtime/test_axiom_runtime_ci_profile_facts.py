"""Actual built-in provider projections; no fabricated branch/attempt/checkout proof."""
from copy import deepcopy
from dataclasses import asdict
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
import test_axiom_runtime_ci_artifacts as fixture
from lib.axiom_runtime.contracts import RuntimeFault,JobCancelled


class CIProfileFactsTests(unittest.TestCase):
    setUp=fixture.RuntimeCIArtifactTests.setUp
    system=fixture.RuntimeCIArtifactTests.system

    def test_optional_github_workflow_identity_is_not_inferred_or_coerced(self):
        registry, wire, _, _ = self.system('github-actions')
        def observed():
            return registry.profile_facts(fixture.REPOSITORY, fixture.SELECTOR)['run']
        self.assertNotIn('workflow_id', observed())
        wire.run['workflow_id'] = 359811014
        self.assertEqual(359811014, observed()['workflow_id'])
        for invalid in (False, True, 0, -1, '359811014', None, {}):
            wire.run['workflow_id'] = invalid
            with self.subTest(value=invalid), self.assertRaises(RuntimeFault):
                observed()

    def test_both_providers_preserve_actual_native_facts_and_distinct_semantics(self):
        for provider in ('github-actions','gitlab-ci'):
            with self.subTest(provider=provider):
                registry,wire,_,_=self.system(provider)
                if provider=='github-actions':
                    wire.run.update(event='push',head_branch='main',path='.github/workflows/measured.yml',name='Measured',
                        created_at='2026-12-01T10:00:00Z',updated_at='2026-12-01T10:05:00Z',
                        referenced_workflows=[{'path':'owner/repo/.github/workflows/base.yml@refs/tags/example','ref':'refs/tags/example','sha':'c'*40}])
                else:wire.run.update(ref='main',source='push',created_at='2026-12-01T10:00:00Z')
                result=registry.profile_facts(fixture.REPOSITORY,fixture.SELECTOR)
                self.assertEqual(result['run']['id'],123)
                self.assertEqual(result['repository_id'],self.repository_id)
                self.assertEqual(result['ci']['provider'],provider)
                self.assertFalse(result['governance_assessment']);self.assertFalse(result['blocking_authorized'])
                self.assertNotIn('SYNTHETIC-CI-TOKEN',json.dumps(result))
                if provider=='github-actions':
                    self.assertEqual(result['run']['head_branch'],'main')
                    self.assertEqual(result['run']['event'],'push')
                    self.assertEqual(result['tested_checkout'],'not_verified')
                    self.assertEqual(result['artifact_attempt'],'unavailable')
                else:
                    self.assertNotIn('head_branch',result['run'])
                    self.assertNotIn('run_attempt',result['run'])
                    self.assertEqual(result['source_ref_kind'],'not_verified')
                    self.assertEqual(result['ci']['attempt_semantics'],'current_pipeline_snapshot')

    def test_missing_native_fields_are_not_filled_from_configuration(self):
        registry,_,_,_=self.system()
        result=registry.profile_facts(fixture.REPOSITORY,fixture.SELECTOR)
        for field in ('head_branch','event','path','referenced_workflows','created_at'):
            self.assertNotIn(field,result['run'])

    def test_url_credentials_and_unneeded_api_fields_are_not_persisted(self):
        registry,wire,_,_=self.system()
        wire.run.update(artifacts_url='https://storage.example/file?sig=SECRET',access_token='SECRET',
            referenced_workflows=[{'path':'public/path','ref':'refs/tags/x','sha':'d'*40,'url':'https://example/?token=SECRET'}])
        wire.artifacts[0]['archive_download_url']='https://example/?token=SECRET'
        result=registry.profile_facts(fixture.REPOSITORY,fixture.SELECTOR)
        self.assertNotIn('SECRET',json.dumps(result))
        self.assertNotIn('archive_download_url',result['artifacts'][0])

    def test_artifact_mutation_between_catalog_and_native_read_is_rejected(self):
        registry,wire,_,_=self.system();request=wire.request;reads=[0]
        def changed(method,url,**kwargs):
            if '/artifacts?' in url:
                reads[0]+=1
                if reads[0]==2:wire.artifacts[0]['name']='changed'
            return request(method,url,**kwargs)
        wire.request=changed
        with self.assertRaises(RuntimeFault) as raised:registry.profile_facts(fixture.REPOSITORY,fixture.SELECTOR)
        self.assertEqual(raised.exception.code,'ci_profile_facts_context_mismatch')

    def test_capture_is_readonly_cancellable_and_has_explicit_capability(self):
        registry,wire,_,_=self.system()
        self.assertTrue(registry.inspect(fixture.REPOSITORY,fixture.SELECTOR)['capabilities']['profile_facts'])
        registry.profile_facts(fixture.REPOSITORY,fixture.SELECTOR)
        self.assertTrue(all(method=='GET' for method,_ in wire.requests))
        with self.assertRaises(JobCancelled):registry.profile_facts(fixture.REPOSITORY,fixture.SELECTOR,cancelled=lambda:True)
