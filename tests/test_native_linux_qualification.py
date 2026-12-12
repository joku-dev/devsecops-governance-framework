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
