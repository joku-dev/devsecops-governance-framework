"""Genuine immutable public schema2/3 producers → explicit current schema4.

No numeric decrement/table deletion manufactures a predecessor. All keys/state
are disposable synthetic data, with exact source revisions in the child report.
"""
import base64
from contextlib import closing
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import unittest
from lib.axiom_runtime import assurance_proofs as proof
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import RuntimeFault, repository_identity, principal_key
from lib.axiom_runtime.snapshots import schema_for

ROOT = Path(__file__).resolve().parents[2]
SOURCES = {2: '6e7ab9603d8b7a11e7e02ec5286fee8ae4b0a662', 3: 'cc76ea8f4ccab7805b8dd457446d69b9046a9984'}


class ExplicitHistorySchemaMigrationTests(unittest.TestCase):
    def predecessor(self, folder, version, *, queued=False):
        source = folder / 'old-source'; source.mkdir()
        archive = subprocess.check_output(['git', 'archive', SOURCES[version]], cwd=ROOT)
        with tarfile.open(fileobj=io.BytesIO(archive)) as bundle: bundle.extractall(source, filter='data')
        subprocess.run(['git', 'init', '-q', str(source)], check=True, capture_output=True)
        repository = {'provider': 'github', 'instance': 'https://github.com', 'native_id': '9', 'path': 'team/app'}
        repo = repository_identity(repository)[0]
        config = {'state_root': str(folder / 'runtime'), 'database': {'driver': 'sqlite'}, 'repositories': [repository],
            'evidence_key_base64': base64.b64encode(os.urandom(32)).decode(),
            'oidc': {'issuer': 'https://identity.example', 'audience': 'axiom', 'jwks_url': 'https://identity.example/jwks',
                'grants': {'operator': {repo: ['operator', 'viewer']}}}}
        private = folder / 'old-config.json'; private.write_text(json.dumps(config)); private.chmod(0o600)
        program = """
import json,sys,base64
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import principal_key
from lib.axiom_runtime.store import SCHEMA_VERSION
c=json.load(open(sys.argv[1]));app=create_runtime(c)
try:
 repo=app.jobs.repositories()[0]['id'];actor=principal_key('https://identity.example','operator')
 p={'content_base64':base64.b64encode(b'SYNTHETIC genuine predecessor evidence').decode(),'metadata':{'fixture':'genuine old source'}}
 p=app.prepare_submission('intake_evidence',repo,p,actor=actor)
 item=app.jobs.submit('intake_evidence',repo,p,actor=actor,idempotency_key='genuine-old')
 if sys.argv[2]=='queued':result=None
 else:
  done=app.jobs.run_one(app.handlers);assert done['state']=='succeeded',done
  result=done['result']
 print(json.dumps({'actual_source_schema':SCHEMA_VERSION,'result':result,'job_id':item['id'],'repository_id':repo}))
finally:app.close()
"""
        answer = subprocess.run([sys.executable, '-B', '-c', program, str(private), 'queued' if queued else 'terminal'],
            cwd=source, env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONPATH': str(source / 'scripts') + ':' + str(source / 'services/control-center-api')},
            text=True, capture_output=True, timeout=60)
        self.assertEqual(answer.returncode, 0, answer.stdout + answer.stderr)
        data = json.loads(answer.stdout); self.assertEqual(data['actual_source_schema'], version)
        return config, data

    def rows(self, config, version):
        _, tables, _ = schema_for(version)
        with closing(sqlite3.connect(Path(config['state_root']) / 'runtime.sqlite3')) as database:
            return {name: database.execute('SELECT ' + ','.join(columns) + ' FROM ' + name + ' ORDER BY ' + ','.join(columns)).fetchall() for name, columns in tables.items()}

    def files(self, root):
        return {p.relative_to(root).as_posix(): (p.stat().st_mode, hashlib.sha256(p.read_bytes()).hexdigest()) for p in root.rglob('*') if p.is_file()}

    def test_genuine2_and3_terminal_data_preserved_and_current4_work_operates(self):
        for version in (2, 3):
            with self.subTest(version=version), tempfile.TemporaryDirectory(prefix='axiom-explicit-history-upgrade-') as name:
                folder = Path(name); config, original = self.predecessor(folder, version)
                before = self.rows(config, version)
                result = proof.migrate_history_state(config, subject='operator')
                self.assertEqual((result['from_schema'], result['to_schema']), (version, 4))
                after = self.rows(config, version)
                for table in before:
                    self.assertEqual(after[table], [(1, 4)] if table == 'axiom_runtime_schema' else before[table])
                app = create_runtime(config)
                try:
                    self.assertEqual(app.jobs.store.schema_version, 4)
                    self.assertEqual(app.evidence.get(original['repository_id'], original['result']['id'])[0], b'SYNTHETIC genuine predecessor evidence')
                    with app.jobs.store.transaction(write=False) as session:
                        self.assertEqual(session.execute('SELECT COUNT(*) AS n FROM axiom_runtime_assurance_history_entries').fetchone()['n'], 0)
                        self.assertEqual(session.execute('SELECT COUNT(*) AS n FROM axiom_runtime_assurance_history_heads').fetchone()['n'], 0)
                finally: app.close()
                print(json.dumps({'actual_predecessor': SOURCES[version], 'from': version, 'to': 4, 'old_rows_retained': True}), flush=True)

    def test_genuine_pending_source_refuses_without_sql_or_filesystem_mutation(self):
        with tempfile.TemporaryDirectory(prefix='axiom-explicit-history-refusal-') as name:
            config, original = self.predecessor(Path(name), 3, queued=True)
            root = Path(config['state_root']); before = self.files(root)
            with self.assertRaisesRegex(RuntimeFault, 'migration_successor_required'): proof.migrate_history_state(config, subject='operator')
            self.assertEqual(self.files(root), before)
            self.assertEqual(self.rows(config, 3)['axiom_runtime_schema'], [(1, 3)])
