"""SYNTHETIC Ansible diagnostics; actual systemd runs only on disposable guests."""
import importlib.util
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('native_linux_qualification', ROOT/'tests/native_linux/qualify.py')
qualification = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qualification)
spec = importlib.util.spec_from_file_location('installed_acl', ROOT/'tests/native_linux/installed_acl.py')
installed_acl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installed_acl)


class RestartAuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.signing = Mock()
        self.signing.token.side_effect = ['first', 'fresh']
        self.signing.token(issuer='issuer')
        self.client = Mock()
        self.job = Mock(status_code=200)
        self.job.json.return_value = {'job': {'id': 'one', 'state': 'succeeded'}}
        self.repeated = self.client.post.return_value
        self.repeated.status_code = 202
        self.repeated.json.return_value = {'job': {'id': 'one'}}
        self.evidence = Mock(status_code=200)
        self.evidence.json.return_value = {'digest': 'original'}
        self.client.get.side_effect = [self.job, self.evidence]

    def verify(self):
        qualification.check_restarted_job(self.client, self.signing, 'issuer', '/api', 'one', 'same',
                                          {'kind': 'synthetic'}, '/evidence', {'digest': 'original'})

    def test_fresh_token_for_same_principal_and_operation_after_restart(self):
        self.verify()
        headers = {'Authorization': 'Bearer fresh'}
        self.assertEqual(self.signing.token.call_args_list, [call(issuer='issuer')]*2)
        self.assertEqual(self.client.get.call_args_list, [
            call('/api/jobs/one', headers=headers), call('/evidence', headers=headers)])
        self.client.post.assert_called_once_with('/api/jobs', headers={**headers, 'Idempotency-Key': 'same'},
                                                 json={'kind': 'synthetic'})

    @patch.object(qualification.time, 'sleep')
    def test_restart_requires_health_before_authorized_requests(self, sleep):
        client = Mock()
        client.get.side_effect = [OSError(), Mock(status_code=503), Mock(status_code=200)]
        qualification.wait_for_restart(client, '/api', OSError)
        self.assertEqual(client.get.call_args_list, [call('/api/health')]*3)
        self.assertEqual(sleep.call_count, 2)
        client.get.side_effect = None
        client.get.return_value.status_code = 503
        with self.assertRaisesRegex(AssertionError, 'native_restart_health_timeout'):
            qualification.wait_for_restart(client, '/api', OSError)
        self.assertEqual(client.get.call_count, 63)

    def test_denial_is_terminal_without_reading_or_disclosing_body(self):
        self.job.status_code = 401
        self.job.json.side_effect = AssertionError('private body')
        with self.assertRaisesRegex(AssertionError, '^native_job_expected_200_got_401$'):
            self.verify()
        self.job.json.assert_not_called()
        self.client.post.assert_not_called()
        self.assertEqual(self.client.get.call_count, 1)
        self.assertEqual(self.signing.token.call_count, 2)

    def test_malformed_success_cannot_replace_the_job(self):
        for body in (None, [], {}, {'job': None}, {'job': {}}, {'job': {'id': ''}}, {'job': {'id': True}}):
            with self.subTest(body=body), self.assertRaisesRegex(AssertionError, '^native_job_invalid_response$'):
                self.job.json.return_value = body
                qualification.checked_job(self.job, 200)
        self.job.json.side_effect = ValueError('private body')
        with self.assertRaisesRegex(AssertionError, '^native_job_invalid_json$'):
            self.verify()
        self.client.post.assert_not_called()

    def test_changed_job_state_is_rejected_before_resubmission(self):
        self.job.json.return_value['job']['state'] = 'failed'
        with self.assertRaisesRegex(AssertionError, 'native_job_not_restored'):
            self.verify()
        self.client.post.assert_not_called()

    def test_changed_identity_is_rejected_on_replay(self):
        self.repeated.json.return_value['job']['id'] = 'other'
        with self.assertRaisesRegex(AssertionError, 'native_job_identity_changed'):
            self.verify()

    def test_changed_evidence_is_rejected(self):
        self.evidence.json.return_value = {'digest': 'altered'}
        with self.assertRaisesRegex(AssertionError, 'native_evidence_changed'):
            self.verify()


class InstalledCredentialTests(unittest.TestCase):
    def test_synthetic_acl_bytes_distinguish_masked_and_effective_access(self):
        from lib.axiom_runtime.permissions import _private_access_acl
        outcomes = {name: _private_access_acl(raw, mode=0o440, owner=0, reader=1234)
                    for name, raw in qualification.credential_acls(1234, 2345).items()}
        self.assertEqual(outcomes, {'reader': True, 'masked-user': True, 'extra-user': False,
                                    'owning-group': False, 'named-group': False})

    def test_only_exact_reader_refusal_counts(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/'credential'
            path.write_bytes(b'SYNTHETIC private configuration')
            def refuse(_):
                raise ValueError('runtime_configuration_requires_private_regular_file')
            installed_acl.check_read(refuse, path, False)
            installed_acl.check_read(Path.read_bytes, path, True)
            with self.assertRaises(ValueError):
                installed_acl.check_read(refuse, path, True)
            with self.assertRaises(ValueError):
                installed_acl.check_read(Path.read_bytes, path, False)
            for error in (PermissionError(), ValueError('unrelated')):
                def fail(_):
                    raise error
                with self.assertRaises(type(error)):
                    installed_acl.check_read(fail, path, False)
            path.unlink()
            with self.assertRaises(FileNotFoundError):
                installed_acl.check_read(refuse, path, False)

    def test_probe_binds_real_and_effective_identity_and_reader_bytes(self):
        digest = hashlib.sha256((ROOT/'scripts/lib/axiom_runtime/permissions.py').read_bytes()).hexdigest()
        for real, effective in [(0, 0), (0, 1234), (1234, 0), (1234, 2345)]:
            with patch.object(installed_acl.os, 'getuid', return_value=real), \
                    patch.object(installed_acl.os, 'geteuid', return_value=effective), \
                    self.assertRaisesRegex(ValueError, 'service_identity'):
                installed_acl.probe(ROOT, ROOT, real, digest)
        with patch.object(installed_acl.os, 'getuid', return_value=1234), \
                patch.object(installed_acl.os, 'geteuid', return_value=1234), \
                self.assertRaisesRegex(ValueError, 'source_mismatch'):
            installed_acl.probe(ROOT, ROOT, 1234, '0'*64)

    def test_kernel_acl_error_cannot_be_a_successful_probe(self):
        import pwd
        from types import SimpleNamespace
        with patch.object(pwd, 'getpwnam', return_value=SimpleNamespace(pw_uid=1234, pw_gid=2345)), \
                patch.object(qualification.os, 'chown'), \
                patch.object(qualification.os, 'setxattr', create=True, side_effect=OSError('unsupported')), \
                patch.object(qualification.subprocess, 'run') as child, self.assertRaises(OSError):
            qualification.require_installed_acl(ROOT, 'SYNTHETIC')
        child.assert_not_called()


class NativeSecurityRefusalTests(unittest.TestCase):
    def check(self, task, details):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/'SYNTHETIC-ansible.log'
            path.write_text('TASK ['+task+']\nfatal: [localhost]: FAILED! => '+json.dumps(details)+'\n')
            qualification.require_security_probe_refusal(path, 'private_tmp_not_enforced')

    def test_actual_probe_stderr_and_nonzero_exit_are_required(self):
        self.check('Execute required security controls in a real transient service',
                   {'rc': 1, 'stderr': 'Traceback\nAssertionError: private_tmp_not_enforced'})

    def test_assertion_in_command_or_stdout_cannot_claim_refusal(self):
        for field in ('cmd', 'stdout'):
            with self.subTest(field=field), self.assertRaises(AssertionError):
                self.check('Execute required security controls in a real transient service',
                           {'rc': 1, field: 'AssertionError: private_tmp_not_enforced', 'stderr': 'unrelated failure'})

    def test_unrelated_task_or_success_cannot_claim_security_refusal(self):
        for task, rc in (('Install native Python and optional database prerequisites', 1),
                         ('Execute required security controls in a real transient service', 0)):
            with self.subTest(task=task, rc=rc), self.assertRaises(AssertionError):
                self.check(task, {'rc': rc, 'stderr': 'AssertionError: private_tmp_not_enforced'})


class NativeTlsRefusalTests(unittest.TestCase):
    def test_exact_failed_boundary_accepts_hidden_or_assertion_diagnostics(self):
        for details in ({'censored': 'SYNTHETIC hidden output'}, {'evaluated_to': False}, {'rc': 2}):
            for indent in (None, 4):
                for loop in (False, True):
                    with self.subTest(details=details, indent=indent, loop=loop), tempfile.TemporaryDirectory() as temporary:
                        path = Path(temporary)/'SYNTHETIC.log'
                        prefix = 'failed: [localhost] (item=SYNTHETIC-unit) => ' if loop else 'fatal: [localhost]: FAILED! => '
                        data = {**details, 'ansible_loop_var': 'item', 'item': 'SYNTHETIC-unit'} if loop else details
                        path.write_text('TASK [selected TLS boundary]\n'+prefix+json.dumps(data,indent=indent)+'\n\nPLAY RECAP\n')
                        qualification.require_task_refusal(path, 'selected TLS boundary')

    def test_other_boundary_or_source_text_cannot_claim_tls_refusal(self):
        for text in ('TASK [another boundary]\nfatal: [localhost]: FAILED! => {"evaluated_to": false}\n',
                     'TASK [selected TLS boundary]\nok: [localhost] => {"stdout": "FAILED!"}\n',
                     'TASK [selected TLS boundary]\nok: [localhost] => {"stdout": "FAILED!", "rc": 2}\n',
                     'TASK [selected TLS boundary]\nfatal: [localhost]: FAILED! => {"rc": 0, "evaluated_to": true}\n',
                     'TASK [selected TLS boundary]\nfatal: [localhost]: FAILED! => [false]\n',
                     'TASK [selected TLS boundary]\nfailed: [localhost] (item=SYNTHETIC-unit) => {"evaluated_to": false}\n',
                     'TASK [selected TLS boundary]\nfailed: [localhost] (item=SYNTHETIC-unit) => {"ansible_loop_var": "other", "item": "SYNTHETIC-unit", "evaluated_to": false}\n',
                     'TASK [selected TLS boundary]\nfailed: [localhost] (item=SYNTHETIC-unit) => {"ansible_loop_var": "item", "item": "SYNTHETIC-unit", "evaluated_to": true, "rc": 0}\n',
                     'TASK [another boundary]\nfailed: [localhost] (item=SYNTHETIC-unit) => {"ansible_loop_var": "item", "item": "SYNTHETIC-unit", "evaluated_to": false}\n',
                     'TASK [selected TLS boundary]\nfatal: [localhost]: FAILED! => {\n malformed\n',
                     'TASK [selected TLS boundary]\nfatal: [localhost]: FAILED! => {\nTASK [another boundary]\n"evaluated_to": false}\n'):
            with tempfile.TemporaryDirectory() as temporary:
                path = Path(temporary)/'SYNTHETIC.log';path.write_text(text)
                with self.assertRaisesRegex(AssertionError, '^expected_tls_boundary_refusal_missing$'):
                    qualification.require_task_refusal(path, 'selected TLS boundary')


class NativeCredentialBindingTests(unittest.TestCase):
    """SYNTHETIC D-Bus responses; actual manager reads qualify separately."""
    expected = {'runtime.json': '/etc/SYNTHETIC/runtime.json',
        'server-certificate.pem': '/etc/SYNTHETIC/transport/bundle/server-certificate.pem',
        'server-private-key.pem': '/etc/SYNTHETIC/transport/bundle/server-private-key.pem'}

    def observe(self, rows=None, *, extra=False, override=None, declared=None, expected=None):
        signatures = {'LoadCredential': 'a(ss)', 'LoadCredentialEncrypted': 'a(ss)',
            'SetCredential': 'a(say)', 'SetCredentialEncrypted': 'a(say)', 'ImportCredential': 'as'}
        if extra:signatures['ImportCredentialEx'] = 'a(ss)'
        schema = ('<node><interface name="org.freedesktop.systemd1.Service">'+''.join(
            '<property name="'+name+'" type="'+kind+'" access="read"/>'
            for name, kind in (declared if declared is not None else signatures).items())+'</interface></node>')
        responses = {'GetUnit': {'type': 'o', 'data': ['/org/freedesktop/systemd1/unit/SYNTHETIC_2dapi_2eservice']},
            'Introspect': {'type': 's', 'data': [schema]}}
        responses.update({name: {'type': kind, 'data': []} for name, kind in signatures.items()})
        responses['LoadCredential']['data'] = list(self.expected.items()) if rows is None else rows
        responses.update(override or {})
        calls = []
        def execute(argv, **kwargs):
            self.assertEqual(argv[:3], ['busctl', '--system', '--json=short'])
            self.assertEqual(kwargs, {'stderr': qualification.subprocess.DEVNULL, 'timeout': 10})
            calls.append(argv)
            name = 'GetUnit' if 'GetUnit' in argv else 'Introspect' if 'Introspect' in argv else argv[-1]
            value = responses[name]
            if isinstance(value, BaseException):raise value
            return value if isinstance(value, bytes) else json.dumps(value).encode()
        with patch.object(qualification.subprocess, 'check_output', side_effect=execute):
            result = qualification.require_loaded_credentials('SYNTHETIC-api.service',
                self.expected if expected is None else expected)
        return result, calls

    def test_exact_api_and_worker_maps_on_both_introspected_versions(self):
        for extra in (False, True):
            with self.subTest(import_ex=extra):
                ids, calls = self.observe(extra=extra)
                self.assertEqual(ids, sorted(self.expected));self.assertFalse(any('LoadUnit' in c for c in calls))
                self.assertEqual(len(calls), 8 if extra else 7)
                worker = {'runtime.json': self.expected['runtime.json']}
                ids, _ = self.observe(rows=list(worker.items()), extra=extra, expected=worker)
                self.assertEqual(ids, ['runtime.json'])

    def test_missing_extra_wrong_or_duplicate_bindings_refuse(self):
        rows = list(self.expected.items())
        for data in (rows[:-1], rows+[('unselected', '/etc/SYNTHETIC/other')],
                rows+[rows[0]], [('runtime.json', '/etc/SYNTHETIC/incorrect')]+rows[1:]):
            with self.subTest(rows=data), self.assertRaisesRegex(AssertionError, '^systemd_credential_bindings_invalid$'):
                self.observe(rows=data)

    def test_worker_cannot_receive_api_private_key(self):
        worker = {'runtime.json': self.expected['runtime.json']}
        with self.assertRaisesRegex(AssertionError, '^systemd_credential_bindings_invalid$'):
            self.observe(expected=worker)

    def test_all_alternate_sources_refuse_without_disclosing_secret_values(self):
        secret = 'SYNTHETIC-PRIVATE-DO-NOT-PROJECT'
        for name, kind, value in (('LoadCredentialEncrypted', 'a(ss)', [['extra', '/private/SYNTHETIC']]),
                ('SetCredential', 'a(say)', [['extra', list(secret.encode())]]),
                ('SetCredentialEncrypted', 'a(say)', [['extra', list(secret.encode())]]),
                ('ImportCredential', 'as', ['*']), ('ImportCredentialEx', 'a(ss)', [['*', 'renamed']])):
            with self.subTest(property=name), self.assertRaisesRegex(AssertionError, '^systemd_credential_bindings_invalid$'):
                self.observe(extra=True, override={name: {'type': kind, 'data': value}})

    def test_invalid_shapes_types_and_relative_sources_refuse(self):
        bad = [b'LoadCredential=[unprintable]', b'not-json', {'type': 's', 'data': []},
            {'type': 'a(ss)', 'data': {}}, {'type': 'a(ss)', 'data': [None]},
            {'type': 'a(ss)', 'data': [['runtime.json', 12]]},
            {'type': 'a(ss)', 'data': [['runtime.json', 'relative']]},
            {'type': 'a(ss)', 'data': [['runtime.json', '/etc/path\0suffix']]}]
        for value in bad:
            with self.subTest(value=value), self.assertRaisesRegex(AssertionError, '^systemd_credential_bindings_invalid$'):
                self.observe(override={'LoadCredential': value})

    def test_missing_or_wrong_schema_and_invalid_unit_resolution_refuse(self):
        for override in ({'GetUnit': {'type': 'o', 'data': []}},
                {'GetUnit': {'type': 's', 'data': ['/org/freedesktop/systemd1/unit/wrong']}},
                {'GetUnit': {'type': 'o', 'data': ['/unrelated/path']}},
                {'Introspect': {'type': 's', 'data': ['<invalid']}},
                {'Introspect': {'type': 's', 'data': ['<node/>']}}):
            with self.subTest(value=override), self.assertRaisesRegex(AssertionError, '^systemd_credential_bindings_invalid$'):
                self.observe(override=override)
        for declared in ({'LoadCredential': 'a(ss)'}, {'LoadCredential': 's'}):
            with self.subTest(schema=declared), self.assertRaisesRegex(AssertionError, '^systemd_credential_bindings_invalid$'):
                self.observe(declared=declared)

    def test_failed_queries_cannot_establish_absence(self):
        for name in ('GetUnit', 'Introspect', 'LoadCredential', 'ImportCredentialEx'):
            failure = qualification.subprocess.CalledProcessError(1, ['busctl'], output=b'SYNTHETIC PRIVATE')
            with self.subTest(property=name), self.assertRaisesRegex(AssertionError, '^systemd_credential_bindings_invalid$'):
                self.observe(extra=True, override={name: failure})
