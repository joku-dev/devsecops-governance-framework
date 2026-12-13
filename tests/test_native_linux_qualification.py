"""SYNTHETIC Ansible diagnostics; actual systemd runs only on disposable guests."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('native_linux_qualification', ROOT/'tests/native_linux/qualify.py')
qualification = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qualification)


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
                with self.subTest(details=details, indent=indent), tempfile.TemporaryDirectory() as temporary:
                    path = Path(temporary)/'SYNTHETIC.log'
                    path.write_text('TASK [selected TLS boundary]\nfatal: [localhost]: FAILED! => '+json.dumps(details,indent=indent)+'\n\nPLAY RECAP\n')
                    qualification.require_task_refusal(path, 'selected TLS boundary')

    def test_other_boundary_or_source_text_cannot_claim_tls_refusal(self):
        for text in ('TASK [another boundary]\nfatal: [localhost]: FAILED! => {"evaluated_to": false}\n',
                     'TASK [selected TLS boundary]\nok: [localhost] => {"stdout": "FAILED!"}\n',
                     'TASK [selected TLS boundary]\nok: [localhost] => {"stdout": "FAILED!", "rc": 2}\n',
                     'TASK [selected TLS boundary]\nfatal: [localhost]: FAILED! => {"rc": 0, "evaluated_to": true}\n',
                     'TASK [selected TLS boundary]\nfatal: [localhost]: FAILED! => [false]\n',
                     'TASK [selected TLS boundary]\nfatal: [localhost]: FAILED! => {\n malformed\n',
                     'TASK [selected TLS boundary]\nfatal: [localhost]: FAILED! => {\nTASK [another boundary]\n"evaluated_to": false}\n'):
            with tempfile.TemporaryDirectory() as temporary:
                path = Path(temporary)/'SYNTHETIC.log';path.write_text(text)
                with self.assertRaisesRegex(AssertionError, '^expected_tls_boundary_refusal_missing$'):
                    qualification.require_task_refusal(path, 'selected TLS boundary')
