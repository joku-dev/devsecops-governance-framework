"""Execute the actual Ansible wrapper against SYNTHETIC validation output.

Only temporary virtual environments and fixture scripts run; no deployment,
network, sudo or service operation is performed.
"""
import fcntl
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest
import venv

import yaml

ROOT = Path(__file__).resolve().parents[1]


class PrivateValidationDiagnostics(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='axiom-validation-SYNTHETIC-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.environment = self.root/'environment'
        venv.EnvBuilder(with_pip=False, symlinks=True).create(self.environment)
        self.python = self.environment/'bin/python'
        self.work = self.root/'candidate';(self.work/'scripts').mkdir(parents=True)
        tasks = yaml.safe_load((ROOT/'infra/ansible/prepare.yml').read_text())
        task = next(t for t in tasks if t['name']=='Validate the prepared candidate using its exact toolchain')
        self.code = task['ansible.builtin.command']['argv'][-1]
        self.log = self.environment/'validation.log'

    def execute(self, payload, exit_code=7, *, before=''):
        source = self.root/'SYNTHETIC-output.bin';source.write_bytes(payload)
        validator = self.work/'scripts/validate_all.sh'
        validator.write_text('#!/bin/sh\n/usr/bin/touch ran\n'+before+
                             '/bin/cat "$AXIOM_TEST_VALIDATION_OUTPUT"\nexit '+str(exit_code)+'\n')
        validator.chmod(0o700)
        return subprocess.run([str(self.python),'-I','-c',self.code],cwd=self.work,
            env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1',
                 'AXIOM_TEST_VALIDATION_OUTPUT':str(source),'AXIOM_TEST_VALIDATION_ENV':str(self.environment)},
            capture_output=True,timeout=10)

    def test_failed_validation_retains_private_bytes_and_exit_without_disclosing_them(self):
        raw=(b'SYNTHETIC PRIVATE TOKEN /private/operator/config.json\nValidation failed:\n'
             b'- Blocking mode alignment requires review before repository validation can pass\n'
             b'- Blocking mode alignment contains unsafe blocking registrations\n'
             b'Ran 1369 tests in 243.406s\n\nFAILED (failures=4)\n')
        result=self.execute(raw);self.assertEqual(result.returncode,7)
        self.assertEqual(self.log.read_bytes(),raw)
        self.assertEqual(stat.S_IMODE(self.log.stat().st_mode),0o600)
        report=json.loads(result.stdout)
        self.assertEqual(report['validation_exit'],7)
        self.assertEqual(report['private_log_status'],'retained')
        self.assertEqual(report['observed_categories'],['blocking_mode_review_required','unsafe_blocking_registration'])
        self.assertEqual(report['observed_unittest'],{'tests':1369,'status':'FAILED','failures':4,
            'errors':0,'skipped':0,'expected_failures':0,'unexpected_successes':0})
        for secret in (b'SYNTHETIC PRIVATE TOKEN',b'/private/operator',str(self.root).encode()):
            self.assertNotIn(secret,result.stdout+result.stderr)

    def test_success_stays_quiet_and_does_not_change_validation(self):
        raw=b'SYNTHETIC private success\nRan 2 tests in 0.1s\n\nOK\n'
        result=self.execute(raw,0)
        self.assertEqual(result.returncode,0);self.assertEqual(result.stdout+result.stderr,b'')
        self.assertEqual(self.log.read_bytes(),raw)

    def test_tail_and_metadata_are_bounded_and_unknown_text_is_never_returned(self):
        raw=b'SYNTHETIC SECRET '+b'X'*100000+b'\xff\xfe\nRan 10 tests in 1.0s\n\nFAILED (errors=1, skipped=2)\n'
        result=self.execute(raw);report=json.loads(result.stdout)
        self.assertEqual(result.returncode,7);self.assertTrue(report['tail_truncated'])
        self.assertEqual(report['log_bytes'],len(raw));self.assertEqual(self.log.read_bytes(),raw)
        self.assertEqual(report['observed_unittest']['errors'],1)
        self.assertEqual(report['observed_unittest']['skipped'],2)
        self.assertLess(len(result.stdout),1024);self.assertNotIn(b'SYNTHETIC SECRET',result.stdout)

    def test_missing_or_invalid_unit_counts_remain_unknown(self):
        for payload in (b'SYNTHETIC no unit summary\n',
                        b'Ran 2 tests in 1.0s\n\nFAILED (secret=1234)\n',
                        b'Ran 999999 tests in 1.0s\n\nFAILED (errors=1)\n',
                        b'Ran 2 tests in 1.0s\n\nFAILED (errors=1, errors=2)\n'):
            with self.subTest(payload=payload):
                result=self.execute(payload);self.assertEqual(result.returncode,7)
                self.assertIsNone(json.loads(result.stdout)['observed_unittest'])

    def test_unsafe_log_paths_refuse_before_validation_and_preserve_existing_bytes(self):
        sentinel=self.root/'user-sentinel';sentinel.write_bytes(b'SYNTHETIC preserved user bytes');sentinel.chmod(0o600)
        for kind in ('symlink','hardlink','fifo','public'):
            with self.subTest(kind=kind):
                (self.work/'ran').unlink(missing_ok=True)
                if kind=='symlink':self.log.symlink_to(sentinel)
                elif kind=='hardlink':os.link(sentinel,self.log)
                elif kind=='fifo':os.mkfifo(self.log,0o600)
                else:self.log.write_bytes(b'SYNTHETIC unsafe public log');self.log.chmod(0o644)
                try:
                    result=self.execute(b'must not execute')
                    self.assertEqual(result.returncode,2)
                    self.assertEqual(json.loads(result.stdout)['observed_categories'],['private_validation_log_invalid'])
                    self.assertFalse((self.work/'ran').exists())
                    self.assertEqual(sentinel.read_bytes(),b'SYNTHETIC preserved user bytes')
                    if kind=='public':self.assertEqual(self.log.read_bytes(),b'SYNTHETIC unsafe public log')
                finally:self.log.unlink()

    def test_changed_log_name_does_not_redirect_diagnostic_reads(self):
        raw=b'Ran 3 tests in 0.1s\n\nFAILED (errors=1)\n'
        before=('mv "$AXIOM_TEST_VALIDATION_ENV/validation.log" "$AXIOM_TEST_VALIDATION_ENV/original.log"\n'
                'printf "SYNTHETIC WRONG FILE\\nRan 99 tests in 0.1s\\n\\nOK\\n" > "$AXIOM_TEST_VALIDATION_ENV/validation.log"\n')
        result=self.execute(raw,before=before);report=json.loads(result.stdout)
        self.assertEqual(result.returncode,7);self.assertEqual(report['private_log_status'],'path_changed')
        self.assertEqual(report['observed_unittest']['tests'],3)
        self.assertEqual((self.environment/'original.log').read_bytes(),raw)
        self.assertNotIn(b'SYNTHETIC WRONG FILE',result.stdout)

    def test_concurrent_log_owner_refuses_before_validation_without_truncating(self):
        raw=b'SYNTHETIC earlier validator owns these bytes\n'
        self.log.write_bytes(raw);self.log.chmod(0o600)
        with self.log.open('rb+') as owner:
            fcntl.flock(owner.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            result=self.execute(b'must not execute')
            self.assertEqual(result.returncode,2)
            self.assertEqual(json.loads(result.stdout)['observed_categories'],['private_validation_log_busy'])
            self.assertFalse((self.work/'ran').exists())
            self.assertEqual(self.log.read_bytes(),raw)
        result=self.execute(b'SYNTHETIC after owner release\n',0)
        self.assertEqual(result.returncode,0)
