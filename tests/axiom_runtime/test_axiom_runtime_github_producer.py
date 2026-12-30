"""Synthetic producer and GitHub transport. No credentials or operational keys."""
import base64
from dataclasses import replace
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from lib.axiom_runtime import github_producer as bridge, producer_context as producer
from lib.axiom_runtime.archive_streaming import ArchiveLimits
from lib.axiom_runtime.ci import CIRegistry
from lib.axiom_runtime.ci_providers import GitHubActionsAdapter
from lib.axiom_runtime.contracts import JobCancelled, RuntimeFault, repository_identity


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class GitHubProducerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        token = Path(folder.name) / 'token'
        token.write_text('SYNTHETIC-token')
        token.chmod(0o600)
        repo = dict(provider='github', instance='https://github.com', native_id='9', path='team/app')
        self.repo = repo
        self.repo_id = repository_identity(repo)[0]
        self.registry = CIRegistry({self.repo_id: {**repo, 'provider': 'github-actions', 'token_file': str(token)}},
                                   adapters={'github-actions': GitHubActionsAdapter(self)})
        self.run = dict(id=45, run_attempt=2, head_sha='a'*40, status='in_progress', conclusion=None,
                        event='push', head_branch='main', path='.github/workflows/l1-measured-evidence.yml',
                        repository=dict(id=9, full_name='team/app'), head_repository=dict(id=9, full_name='team/app'))
        self.job = dict(id=112, run_id=45, run_attempt=2, head_sha='a'*40,
                        name='Source tests and SAST', status='completed', conclusion='success')
        self.jobs = [self.job]
        self.key = Ed25519PrivateKey.generate()
        self.sign = Mock(side_effect=self.key.sign)
        self.files = {'dependency-sbom-application.cyclonedx.json': b'application',
                      'dependency-sbom-ci.cyclonedx.json': b'tools'}
        self.prepare('l1-source')

    def prepare(self, name):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as archive:
            for path, raw in self.files.items():
                archive.writestr(path, raw)
            archive.writestr('metadata.txt', b'other output')
        self.data = buf.getvalue()
        self.artifact = dict(id=87, name=name, digest='sha256:' + sha(self.data), expired=False,
                             size_in_bytes=len(self.data), workflow_run=dict(id=45, repository_id=9, head_sha='a'*40))
        self.upload = bridge.GitHubUpload('9', 'team/app', 'refs/heads/main', 'a'*40, 'a'*40,
                                          '45', 2, '112', '87', name, sha(self.data))
        self.args = dict(issuer='SYNTHETIC-issuer', key_id='SYNTHETIC-key', public_key=self.key.public_key(),
                         limits=ArchiveLimits(8192, 8192, 4096), sign=self.sign,
                         produced_sha256={k: sha(v) for k, v in self.files.items()})

    def request(self, method, url, *, headers, payload=None):
        self.assertEqual((method, payload), ('GET', None))
        root = 'https://api.github.com/repos/team/app'
        self.assertTrue(url.startswith(root))
        return {'': self.run['repository'], '/actions/runs/45/attempts/2': self.run,
                '/actions/runs/45/attempts/2/jobs?per_page=100&page=1': {'jobs': self.jobs},
                '/actions/runs/45/artifacts?per_page=100&page=1': {'artifacts': getattr(self, 'artifacts', [self.artifact])}}[url[len(root):]]

    def issue(self, upload=None, **options):
        return bridge.attest_upload(self.registry, upload or self.upload, io.BytesIO(self.data),
                                    **{**self.args, **options})

    def check_files(self, service):
        output = self.issue()
        self.assertEqual(len(output), len(self.files))
        for member, raw in self.files.items():
            body = json.loads(output[self.upload.artifact_name + '-' + member + '.proof.json'])
            signature = base64.b64decode(body['signature'], validate=True)
            self.key.public_key().verify(signature, producer.signing_bytes(body))
            statement = body['statement']
            self.assertEqual(statement['ci']['job_id'], '112')
            self.assertEqual(statement['ci']['attempt'], 2)
            self.assertEqual(statement['artifact']['sha256'], sha(self.data))
            self.assertEqual(statement['tested_checkout']['commit'], self.run['head_sha'])
            kind = {'image.tar': 'evaluated_artifact', 'vulnerabilities.json': 'vulnerability_scan_report'}.get(
                member, 'sbom_document')
            sid = (service + '_' + member).replace('-', '_').replace('.', '_') if service else kind
            self.assertEqual(statement['subjects'], [dict(role=kind, service=service, subject_id=sid, sha256=sha(raw))])
            self.assertEqual(statement['assertion_role'], producer.ROLE_MEMBERS[kind][0])

    def test_separate_statements_for_both_dependency_documents_and_five_images(self):
        self.check_files(None)
        self.files = {'image.tar': b'tar', 'vulnerabilities.json': b'scan', 'sbom.cyclonedx.json': b'sbom'}
        for service in ('ha-sync', 'query-api', 'semantic-enrichment', 'world-model-chat', 'neo4j'):
            self.job['name'] = 'Image evidence (' + service + ')'
            self.prepare('l1-image-' + service)
            self.check_files(service)
        self.assertEqual(self.sign.call_count, 17)

    def audit_execution(self, code=1):
        command = ['python', '-m', 'pip_audit', '--require-hashes', '--disable-pip', '--progress-spinner', 'off',
                   '--format', 'json', '--output', '/output/dependency-audit.json', '-r', '/quality/application-requirements.lock']
        return json.dumps(dict(execution_ok=True, exit_code=code, command=command)).encode()

    def test_optional_audit_signs_both_outputs_and_never_just_one(self):
        pair = {'dependency-audit.json': 'dependency_audit_report',
                'dependency-audit.execution.json': 'dependency_audit_execution'}
        self.files.update({'dependency-audit.json': b'{"dependencies":[{"name":"demo","version":"1","vulns":[{"id":"SYNTHETIC"}]}]}',
                           'dependency-audit.execution.json': self.audit_execution()})
        self.prepare('l1-source')
        for member in pair:
            changed = dict(self.args['produced_sha256'])
            changed.pop(member)
            with self.assertRaisesRegex(RuntimeFault, 'subject_set_invalid'):
                self.issue(produced_sha256=changed)
            changed[member] = '0'*64
            with self.assertRaisesRegex(RuntimeFault, 'subject_mismatch'):
                self.issue(produced_sha256=changed)
        self.sign.assert_not_called()
        files = self.issue()
        self.assertEqual(len(files), 4)
        for member, kind in pair.items():
            body = json.loads(files['l1-source-' + member + '.proof.json'])
            self.key.public_key().verify(base64.b64decode(body['signature']), producer.signing_bytes(body))
            claim = body['statement']
            self.assertEqual(claim['subjects'], [dict(role=kind, service=None, subject_id=kind, sha256=sha(self.files[member]))])
            self.assertEqual(claim['assertion_role'], 'scan_execution')
            self.assertEqual(claim['artifact']['sha256'], sha(self.data))
            self.assertEqual(claim['ci']['job_id'], '112')
        legacy = self.issue(produced_sha256={k: sha(v) for k, v in self.files.items() if k not in pair})
        self.assertEqual(len(legacy), 2)

    def test_reject_inconsistent_audit_and_failed_execution_before_any_signature(self):
        self.files['dependency-audit.json'] = b'{"dependencies":[{"name":"demo","version":"1","vulns":[]}]}'
        for body in (self.audit_execution(True), self.audit_execution(2), self.audit_execution(1),
                     self.audit_execution(0).replace(b'true', b'false'),
                     self.audit_execution(0).replace(b'python', b'other'),
                     self.audit_execution(0).replace(b'pip_audit', b'other'),
                     self.audit_execution(0).replace(b'application-requirements.lock', b'ci.lock'),
                     self.audit_execution(0).replace(b'dependency-audit.json', b'other.json')):
            self.files['dependency-audit.execution.json'] = body
            self.prepare('l1-source')
            with self.assertRaisesRegex(RuntimeFault, 'audit_'):
                self.issue()
        self.files['dependency-audit.execution.json'] = self.audit_execution(0)
        self.files['dependency-audit.json'] = b'{"dependencies":[{"name":"skipped","skip_reason":"no version"}]}'
        self.prepare('l1-source')
        with self.assertRaisesRegex(RuntimeFault, 'audit_report_invalid'):
            self.issue()
        self.sign.assert_not_called()

    def test_only_selected_successful_job_can_request_signatures(self):
        self.jobs.append(dict(self.job, id=113))
        for conclusion in ('failure', 'timed_out', 'cancelled', 'skipped', 'neutral', 'unknown',
                           'SUCCESS', None, True, ['success']):
            with self.subTest(conclusion=conclusion):
                self.job['conclusion'] = conclusion
                with self.assertRaisesRegex(RuntimeFault, 'ci_job_success_unconfirmed'):
                    self.issue()
        del self.job['conclusion']
        with self.assertRaisesRegex(RuntimeFault, 'ci_job_success_unconfirmed'):
            self.issue()
        self.sign.assert_not_called()
        self.jobs[1]['conclusion'] = 'failure'
        self.job['conclusion'] = 'success'
        self.check_files(None)

    def test_duplicate_origin_and_unsupported_adapter_stop_before_signing(self):
        self.jobs.append(dict(self.job))
        with self.assertRaisesRegex(RuntimeFault, 'ci_job_success_unconfirmed'):
            self.issue()
        self.jobs.pop()
        self.registry.adapters['github-actions'] = object()
        with self.assertRaisesRegex(RuntimeFault, 'ci_job_success_unsupported'):
            self.issue()
        self.sign.assert_not_called()

    def test_success_must_hold_at_each_catalog_read_and_is_scoped_to_issuance(self):
        request = self.request
        for position in range(3):
            reads = []
            def changed(method, url, **kwargs):
                response = request(method, url, **kwargs)
                if 'jobs' in response:
                    if len(reads) == position:
                        response = {'jobs': [dict(self.job, conclusion='failure')]}
                    reads.append(url)
                return response
            with self.subTest(position=position):
                self.request = changed
                with self.assertRaisesRegex(RuntimeFault, 'ci_job_success_unconfirmed'):
                    self.issue()
                self.assertEqual(len(reads), position + 1)
        self.sign.assert_not_called()
        self.request = request
        self.job['conclusion'] = 'failure'
        facts = self.registry.profile_facts(self.repo, dict(run_id='45', attempt=2, revision='a'*40))
        self.assertEqual(facts['jobs'], [dict(id='112', name=self.job['name'], status='completed')])
        self.assertFalse(facts['blocking_authorized'])

    def changing_artifacts(self, position, change):
        request = self.request
        reads = []

        def changed(method, url, **kwargs):
            result = request(method, url, **kwargs)
            if 'artifacts' in result:
                reads.append(url)
                if len(reads) == position:
                    return {'artifacts': change(result['artifacts'])}
            return result
        return patch.object(self, 'request', changed), reads

    def test_selected_archive_must_still_match_at_final_read(self):
        batch = self.run_inputs(audit=True)
        changes = {
            'removed': lambda rows: rows[:-1],
            'duplicate': lambda rows: rows + [rows[-1]],
            'expired': lambda rows: rows[:-1] + [dict(rows[-1], expired=True)],
            'renamed': lambda rows: rows[:-1] + [dict(rows[-1], name='other')],
            'digest': lambda rows: rows[:-1] + [dict(rows[-1], digest='sha256:' + '0' * 64)],
            'size': lambda rows: rows[:-1] + [dict(rows[-1], size_in_bytes=1)],
            'missing size': lambda rows: rows[:-1] + [
                {k: v for k, v in rows[-1].items() if k != 'size_in_bytes'}],
        }
        for case, change in changes.items():
            mutation, reads = self.changing_artifacts(4, change)
            with self.subTest(case=case), mutation:
                for _, stream, _ in batch:
                    stream.seek(0)
                with self.assertRaisesRegex(RuntimeFault, 'producer_upload_artifact_mismatch'):
                    self.attest(batch)
                self.assertEqual(len(reads), 4)
                self.sign.assert_not_called()

    def test_single_archive_size_is_checked_on_every_read_and_only_for_issuance(self):
        for position in range(1, 5):
            mutation, _ = self.changing_artifacts(position, lambda rows: [dict(rows[0], size_in_bytes=1)])
            with self.subTest(position=position), mutation:
                with self.assertRaisesRegex(RuntimeFault, 'producer_upload_artifact_mismatch'):
                    self.issue()
                self.sign.assert_not_called()
        self.artifact['expired'] = True
        facts = self.registry.profile_facts(self.repo, dict(run_id='45', attempt=2, revision='a'*40))
        self.assertTrue(facts['artifacts'][0]['expired'])

    def test_new_unrelated_artifact_at_final_read_does_not_change_selected_receipts(self):
        mutation, reads = self.changing_artifacts(4, lambda rows: [dict(rows[0], id=88, name='other')] + rows)
        with mutation:
            self.check_files(None)
        self.assertEqual(len(reads), 4)

    def test_adapter_without_artifact_confirmation_cannot_issue(self):
        with patch.object(GitHubActionsAdapter, 'for_required_artifacts', None, create=True):
            with self.assertRaisesRegex(RuntimeFault, 'ci_artifact_confirmation_unsupported'):
                self.issue()
        self.sign.assert_not_called()

    def test_run_and_upload_contradictions_stop_before_signing(self):
        for row, key, wrong in ((self.run, 'event', 'pull_request'), (self.run, 'head_branch', 'other'),
                                (self.run, 'path', 'other.yml'), (self.run, 'status', 'completed'),
                                (self.run, 'head_repository', dict(id=7, full_name='fork/app')),
                                (self.job, 'name', 'another job'), (self.job, 'status', 'in_progress'),
                                (self.job, 'run_attempt', 1), (self.artifact, 'expired', True),
                                (self.artifact, 'digest', None), (self.artifact, 'size_in_bytes', 1),
                                (self.artifact, 'name', 'l1-image-neo4j'), (self.artifact, 'id', 88)):
            with self.subTest(field=key, wrong=wrong):
                original = row[key]
                row[key] = wrong
                with self.assertRaises(RuntimeFault):
                    self.issue()
                row[key] = original
        self.sign.assert_not_called()

    def test_mismatched_receipt_outputs_and_limits_stop_before_signing(self):
        for diff in (dict(tested_revision='b'*40), dict(job_id='999'), dict(ref='refs/tags/main'),
                     dict(attempt=True), dict(archive_sha256='0'*64), dict(artifact_name='l1-image-other')):
            with self.subTest(diff=diff), self.assertRaises(RuntimeFault):
                self.issue(replace(self.upload, **diff))
        with self.assertRaisesRegex(RuntimeFault, 'subject_set_invalid'):
            self.issue(produced_sha256={})
        changed = dict(self.args['produced_sha256'])
        changed['dependency-sbom-ci.cyclonedx.json'] = '0'*64
        with self.assertRaisesRegex(RuntimeFault, 'subject_mismatch'):
            self.issue(produced_sha256=changed)
        with self.assertRaisesRegex(RuntimeFault, 'byte_limit'):
            self.issue(limits=ArchiveLimits(32, 8192, 4096))
        with self.assertRaises(JobCancelled):
            self.issue(cancelled=lambda: True)
        self.sign.assert_not_called()

    def test_wrong_signer_and_partial_signing_failure_return_no_batch(self):
        with self.assertRaisesRegex(RuntimeFault, 'signature_invalid'):
            self.issue(public_key=Ed25519PrivateKey.generate().public_key())
        with self.assertRaisesRegex(RuntimeFault, 'signature_invalid'):
            self.issue(sign=lambda message: b'short')
        calls = []
        def unavailable(message):
            calls.append(message)
            if len(calls) == 2:
                raise TimeoutError
            return self.key.sign(message)
        with self.assertRaises(TimeoutError):
            self.issue(sign=unavailable)
        self.assertEqual(len(calls), 2)

    def run_inputs(self, *, audit=False):
        if audit:
            self.files.update({'dependency-audit.json': b'{"dependencies":[{"name":"demo","version":"1","vulns":[]}]}',
                               'dependency-audit.execution.json': self.audit_execution(0)})
            self.prepare('l1-source')
        self.artifacts = [self.artifact]
        inputs = [(self.upload, io.BytesIO(self.data), self.args['produced_sha256'])]
        for index, service in enumerate(producer.SERVICES, 1):
            self.files = {'image.tar': service.encode(), 'vulnerabilities.json': b'scan', 'sbom.cyclonedx.json': b'sbom'}
            self.prepare('l1-image-' + service)
            self.jobs.append(dict(self.job, id=112 + index, name='Image evidence (' + service + ')'))
            self.artifacts.append(dict(self.artifact, id=87 + index))
            receipt = replace(self.upload, job_id=str(112 + index), artifact_id=str(87 + index))
            inputs.append((receipt, io.BytesIO(self.data), self.args['produced_sha256']))
        return inputs

    def attest(self, inputs, **changes):
        args = self.args.copy()
        del args['produced_sha256']
        return bridge.attest_run(self.registry, inputs, **{**args, **changes})

    def test_complete_run_issues_seventeen_individually_verifiable_proofs(self):
        inputs = self.run_inputs()
        result = self.attest(inputs[::-1])
        self.assertEqual(len(result), 17)
        self.assertEqual(self.sign.call_count, 17)
        for receipt, _, digests in inputs:
            for member, digest in digests.items():
                body = json.loads(result[receipt.artifact_name + '-' + member + '.proof.json'])
                self.key.public_key().verify(base64.b64decode(body['signature']), producer.signing_bytes(body))
                self.assertEqual(body['statement']['ci']['job_id'], receipt.job_id)
                self.assertEqual(body['statement']['artifact']['id'], receipt.artifact_id)
                self.assertEqual(body['statement']['subjects'][0]['sha256'], digest)

    def test_invalid_last_subject_prevents_any_signature(self):
        inputs = self.run_inputs()
        inputs[-1][2]['image.tar'] = '0'*64
        with self.assertRaisesRegex(RuntimeFault, 'subject_mismatch'):
            self.attest(inputs)
        self.sign.assert_not_called()

    def test_complete_run_with_audit_uses_one_consistent_provider_observation(self):
        inputs = self.run_inputs(audit=True)
        request = Mock(wraps=self.request)
        self.registry.adapters['github-actions'].transport = Mock(request=request)
        result = self.attest(inputs)
        self.assertEqual(len(result), 19)
        self.assertEqual(self.sign.call_count, 19)
        self.assertEqual(sum('/jobs?' in call.args[1] for call in request.call_args_list), 3)
        self.assertEqual(len({json.loads(raw)['statement']['issued_at'] for raw in result.values()}), 1)
        for member in producer.AUDIT_MEMBERS.values():
            self.assertIn('l1-source-' + member + '.proof.json', result)

    def test_mixed_incomplete_or_duplicate_uploads_fail_before_streams_or_signer(self):
        inputs = self.run_inputs()
        last, stream, hashes = inputs[-1]
        cases = [inputs[:-1], inputs + inputs[:1], inputs[:-1] + [inputs[0]], [], None, [()] * 6]
        for diff in (dict(repository_id='19'), dict(repository_path='other/app'), dict(run_id='91'),
                     dict(attempt=3), dict(attempt=2.0), dict(job_id='112'), dict(artifact_id='87'),
                     dict(artifact_name='l1-source'), dict(artifact_name='other'), dict(tested_revision='b'*40),
                     dict(tested_revision='b'*40, source_revision='b'*40), dict(ref='refs/tags/main')):
            cases.append(inputs[:-1] + [(replace(last, **diff), stream, hashes)])
        for index, batch in enumerate(cases):
            with self.subTest(case=index), self.assertRaises(RuntimeFault):
                self.attest(batch)
        self.assertTrue(all(stream.tell() == 0 for _, stream, _ in inputs))
        self.sign.assert_not_called()

    def test_each_catalog_must_confirm_every_origin_and_does_not_mutate_shared_adapter(self):
        inputs = self.run_inputs()
        request = self.request
        for position in range(3):
            reads = []
            def changed(method, url, **kwargs):
                response = request(method, url, **kwargs)
                if 'jobs' in response:
                    if len(reads) == position:
                        response = {'jobs': self.jobs[:-1] + [dict(self.jobs[-1], conclusion='failure')]}
                    reads.append(url)
                return response
            self.request = changed
            for _, stream, _ in inputs:
                stream.seek(0)
            with self.subTest(read=position), self.assertRaisesRegex(RuntimeFault, 'ci_job_success_unconfirmed'):
                self.attest(inputs)
        self.sign.assert_not_called()
        self.request = request
        self.jobs[-1]['conclusion'] = 'failure'
        receipt, stream, hashes = inputs[0]
        stream.seek(0)
        self.assertEqual(len(bridge.attest_upload(self.registry, receipt, stream,
                                                 **{**self.args, 'produced_sha256': hashes})), 2)

    def test_finished_run_missing_job_and_wrong_last_artifact_prevent_all_signatures(self):
        inputs = self.run_inputs()
        for row, key, wrong in ((self.run, 'status', 'completed'), (self.run, 'event', 'pull_request'),
                                (self.jobs[-1], 'id', 333), (self.jobs[-1], 'name', 'another'),
                                (self.artifacts[-1], 'expired', True), (self.artifacts[-1], 'size_in_bytes', 1)):
            for _, stream, _ in inputs:
                stream.seek(0)
            old, row[key] = row[key], wrong
            with self.subTest(key=key), self.assertRaises(RuntimeFault):
                self.attest(inputs)
            row[key] = old
        self.sign.assert_not_called()

    def test_timeout_and_cancellation_stop_batch_without_returning_a_partial_result(self):
        inputs = self.run_inputs()
        def sign(message):
            if self.sign.call_count == 16:
                raise TimeoutError
            return self.sign(message)
        with self.assertRaises(TimeoutError):
            self.attest(inputs, sign=sign)
        self.assertEqual(self.sign.call_count, 16)
        self.sign.reset_mock()
        for _, stream, _ in inputs:
            stream.seek(0)
        with self.assertRaises(JobCancelled):
            self.attest(inputs, cancelled=lambda: self.sign.call_count >= 4)
        self.assertEqual(self.sign.call_count, 4)
