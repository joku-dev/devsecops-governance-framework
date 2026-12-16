"""SYNTHETIC POSIX filesystem and real child-process publication failures."""
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import tempfile
import unittest

from scripts.lib.requirement_publication import Publication

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'


class RequirementPublicationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='axiom-SYNTHETIC-publication-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.names = ['model/requirements/a.json', 'model/requirements/b.yaml',
                      'docs/governance/requirements/GRQ-000001/v0001.md',
                      'docs/publishing/governance-requirement-catalog/stale.md']
        for n in self.names[:2] + self.names[3:]:
            path = self.root / n
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'old:' + n.encode())
        (self.root / self.names[0]).chmod(0o640)

    def test_snapshot_rechecks_inputs_with_and_without_existing_lock(self):
        for existing in (False, True):
            with self.subTest(existing=existing):
                if existing:
                    with Publication(self.root):
                        pass
                reader = Publication(self.root, read_only=True)
                path = self.root / self.names[0]
                with self.assertRaisesRegex(ValueError, 'input changed'):
                    with reader.read_snapshot():
                        reader.observe(path)
                        path.write_bytes(path.read_bytes() + b'changed')
                self.assertIsNone(reader.lock)
                self.assertEqual(reader.state.exists(), existing)

    def test_snapshot_refuses_unsafe_state_and_staged_writes(self):
        reader = Publication(self.root, read_only=True)
        with self.assertRaisesRegex(ValueError, 'cannot stage'):
            with reader.read_snapshot():
                reader.put(self.names[0], b'unexpected')
        (self.root / '.local').symlink_to(self.root / 'missing')
        with self.assertRaisesRegex(ValueError, 'symlinks'):
            with reader.read_snapshot():
                self.fail('unexpected read')

    def images(self):
        return {n: (p.read_bytes(), stat.S_IMODE(p.stat().st_mode)) if p.exists() else None
                for n in self.names for p in [self.root / n]}

    def crash(self, checkpoint):
        # Patch the actual I/O boundary in a new interpreter, not a fake store.
        code = '''
import os,signal,sys
sys.path.insert(0,sys.argv[1])
from lib.requirement_publication import Publication
root,checkpoint=sys.argv[2],sys.argv[3]
replace,save=Publication._replace,Publication._save
count=0
def killed(): os.kill(os.getpid(),signal.SIGKILL)
def changed(self,path,image):
 global count
 replace(self,path,image);count+=1
 if checkpoint==str(count):killed()
def saved(self,record):
 save(self,record)
 if checkpoint==record['state']:killed()
Publication._replace=changed;Publication._save=saved
with Publication(root) as p:
 for n in sys.argv[4:]:p.put(p.root/n,None if n.endswith('stale.md') else b'new:'+n.encode())
 p.commit()
'''
        result = subprocess.run([sys.executable, '-B', '-c', code, str(SCRIPTS), str(self.root),
                                 checkpoint, *self.names], capture_output=True, timeout=15)
        self.assertEqual(result.returncode, -signal.SIGKILL, result.stderr)

    def test_sigkill_before_and_after_each_replace_rolls_back_all_bytes_and_modes(self):
        original = self.images()
        for checkpoint in ('prepared', '1', '2', '3', '4'):
            with self.subTest(checkpoint=checkpoint):
                self.crash(checkpoint)
                with Publication(self.root) as p:
                    with self.assertRaisesRegex(ValueError, 'incomplete'):
                        p.require_clean()
                    self.assertEqual(p.recover(), 'rolled_back')
                    self.assertEqual(p.recover(), 'clean')
                self.assertEqual(self.images(), original)

    def test_sigkill_after_durable_commit_preserves_new_generation(self):
        self.crash('committed')
        after = self.images()
        self.assertIsNone(after[self.names[3]])
        self.assertEqual(after[self.names[0]][1], 0o640)
        with Publication(self.root) as p:
            self.assertEqual(p.recover(), 'committed')
            self.assertEqual(p.recover(), 'clean')
        self.assertEqual(self.images(), after)

    def test_interrupted_rollback_is_itself_recoverable(self):
        original = self.images()
        self.crash('4')
        code = '''
import os,signal,sys
sys.path.insert(0,sys.argv[1])
from lib.requirement_publication import Publication
replace=Publication._replace
def interrupted(self,path,image):
 replace(self,path,image)
 os.kill(os.getpid(),signal.SIGKILL)
Publication._replace=interrupted
with Publication(sys.argv[2]) as p:p.recover()
'''
        child = subprocess.run([sys.executable,'-B','-c',code,str(SCRIPTS),str(self.root)],
                               capture_output=True,timeout=15)
        self.assertEqual(child.returncode,-signal.SIGKILL,child.stderr)
        with Publication(self.root) as p:
            self.assertEqual(p.recover(), 'rolled_back')
        self.assertEqual(self.images(), original)

    def test_recovery_conflict_refuses_before_changing_any_file_or_journal(self):
        self.crash('2')
        (self.root / self.names[0]).write_bytes(b'SYNTHETIC independent human edit')
        before = self.images()
        with Publication(self.root) as p:
            journal = p.journal.read_bytes()
            with self.assertRaisesRegex(ValueError, 'conflicts'):
                p.recover()
            self.assertEqual(p.journal.read_bytes(), journal)
        self.assertEqual(self.images(), before)

    def test_input_drift_and_late_stage_error_leave_all_outputs_unchanged(self):
        before = self.images()
        source = self.root / 'source.md'
        source.write_bytes(b'SYNTHETIC approved source')
        with Publication(self.root) as p:
            p.observe(source)
            p.put(self.root / self.names[0], b'new')
            source.write_bytes(b'drift')
            with self.assertRaisesRegex(ValueError, 'input changed'):
                p.commit()
            self.assertFalse(p.journal.exists())
        self.assertEqual(self.images(), before)
        with self.assertRaisesRegex(ValueError, 'late validation'):
            with Publication(self.root) as p:
                p.put(self.root / self.names[0], b'not published')
                raise ValueError('late validation')
        self.assertEqual(self.images(), before)

    def test_symlink_traversal_out_of_scope_and_corrupt_journal_refuse(self):
        before = self.images()
        with Publication(self.root) as p:
            for name in ('../outside', '/etc/hosts', 'model/controls/policy.yaml'):
                with self.assertRaises(ValueError):
                    p.put(name, b'bad')
            link = self.root / 'model/requirements/link'
            link.symlink_to(self.root / self.names[0])
            with self.assertRaisesRegex(ValueError, 'symlink'):
                p.put(link, b'bad')
            p.journal.write_text(json.dumps({'version': 1, 'state': 'prepared', 'entries': [
                {'path': '../outside', 'before': None, 'after': None}]}))
            with self.assertRaises(ValueError):
                p.recover()
        self.assertEqual(self.images(), before)

    def test_lock_excludes_a_second_real_process(self):
        code = '''
import sys
sys.path.insert(0,sys.argv[1])
from lib.requirement_publication import Publication
with Publication(sys.argv[2]):
 print('locked',flush=True)
 sys.stdin.readline()
'''
        child = subprocess.Popen([sys.executable, '-B', '-c', code, str(SCRIPTS), str(self.root)],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            self.assertEqual(child.stdout.readline().strip(), 'locked')
            with self.assertRaises(BlockingIOError):
                with Publication(self.root):
                    self.fail('second writer acquired lock')
            child.communicate('\n', timeout=10)
            self.assertEqual(child.returncode, 0)
        finally:
            if child.poll() is None:
                child.kill()
                child.communicate(timeout=10)

    def test_shared_read_guards_exclude_writers_and_cannot_publish(self):
        with Publication(self.root):
            pass
        before = self.images()
        with Publication(self.root, read_only=True) as reader:
            reader.require_clean()
            with Publication(self.root, read_only=True) as second:
                second.require_clean()
                with self.assertRaises(BlockingIOError):
                    with Publication(self.root):
                        self.fail('writer acquired a shared read lease')
            for operation in (lambda: reader.put(self.root/self.names[0], b'bad'), reader.commit, reader.recover):
                with self.assertRaises(ValueError):
                    operation()
        self.assertEqual(self.images(), before)
