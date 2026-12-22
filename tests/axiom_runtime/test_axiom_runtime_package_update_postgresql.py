"""One actual PostgreSQL A→B/update-checkpoint/fresh-restore chain, isolated DBs."""
from copy import deepcopy
import fcntl
import json
import os
from pathlib import Path
import stat
import unittest

import test_axiom_runtime_package_updates as fixture

TABLES=('axiom_runtime_schema','axiom_runtime_repositories','axiom_runtime_jobs',
    'axiom_runtime_events','axiom_runtime_approvals','axiom_runtime_sessions',
    'axiom_runtime_assurance_proofs','axiom_runtime_assurance_replay',
    'axiom_runtime_assurance_history_heads','axiom_runtime_assurance_history_entries')


class PackageUpdatePostgreSQLTests(fixture.PackageUpdateFixture,unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (os.environ.get('AXIOM_STREAM_SNAPSHOT_TEST_CONFIG') or os.environ.get('AXIOM_SCHEMA4_TEST_POSTGRES_CONFIG')):
            raise unittest.SkipTest('Explicit disposable source/target PostgreSQL config required')
        super().setUpClass()

    def setUp(self):
        import psycopg
        from psycopg.conninfo import conninfo_to_dict
        self._mapping=None
        if os.environ.get('AXIOM_SCHEMA4_TEST_POSTGRES_CONFIG'):
            from schema4_postgres_fixture import load
            self._mapping=load();path=self._mapping.path
            self._kind={'source':'main','target':'restore'}
            self._dsn={name:self._mapping.dsn(kind) for name,kind in self._kind.items()}
            self._expected={name:'axiom_schema4_test_'+kind+'_'+self._mapping.nonce for name,kind in self._kind.items()}
        else:
            path=Path(os.environ['AXIOM_STREAM_SNAPSHOT_TEST_CONFIG']);info=path.lstat()
            if (path.is_symlink() or not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid()
                    or info.st_nlink!=1 or stat.S_IMODE(info.st_mode)!=0o600):
                raise RuntimeError('private_explicit_postgres_config_required')
            settings=json.loads(path.read_bytes());self._dsn={name:settings[name+'_dsn'] for name in ('source','target')}
            if any(conninfo_to_dict(self._dsn[name]).get('dbname')!='snapshot_'+name for name in self._dsn):
                raise RuntimeError('fixed_disposable_database_names_required')
            self._expected={name:'snapshot_'+name for name in self._dsn}
        self._psycopg=psycopg;self._owned=False
        self.lock_fd=os.open(path.parent/'snapshot-tests.lock',os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
        self.addCleanup(os.close,self.lock_fd)
        lock=os.fstat(self.lock_fd)
        if not stat.S_ISREG(lock.st_mode) or lock.st_uid!=os.geteuid() or lock.st_nlink!=1 or stat.S_IMODE(lock.st_mode)!=0o600:
            raise RuntimeError('private_postgres_lock_required')
        fcntl.flock(self.lock_fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for name in self._dsn:
            with self.connection(name) as db:
                if self.tables(db):raise RuntimeError('fresh_disposable_schema_required')
        super().setUp()
        self.addCleanup(self.cleanup_databases)
        source_root=Path(self.config['state_root'])
        for suffix in ('','-wal','-shm'):
            candidate=source_root/('runtime.sqlite3'+suffix)
            if candidate.exists():candidate.unlink()
        self.config['database']={'driver':'postgresql','dsn':self._dsn['source']};self.write_config()
        self.target={**deepcopy(self.config),'state_root':str(self.folder/'verification'),
            'database':{'driver':'postgresql','dsn':self._dsn['target']}}
        self.target_path.write_text(json.dumps(self.target));self.target_path.chmod(0o600)
        self._owned=True
        self.jobs=self.child('a',"""
app=create_runtime(config)
try:
    payload={'content_base64':'cGcgcmV0YWluZWQ=','metadata':{'origin':'declared-test'}}
    queued=app.jobs.submit('intake_evidence',repo,app.prepare_submission('intake_evidence',repo,payload,actor=actor,idempotency_key='old-input'),actor=actor,idempotency_key='old-input')
    answer={'queued':queued,'events':app.jobs.events(queued['id'])}
finally:app.close()
""")

    def connection(self,name):
        try:
            db=self._psycopg.connect(self._dsn[name],autocommit=True,connect_timeout=5,
                options='-c lock_timeout=1500 -c statement_timeout=5000')
            if db.execute('SELECT current_database()').fetchone()[0]!=self._expected[name]:raise ValueError()
            if not 170000<=db.info.server_version<180000:raise ValueError()
            if self._mapping is not None:
                row=db.execute("SELECT current_user,pg_get_userbyid(datdba),shobj_description(oid,'pg_database') FROM pg_database WHERE datname=current_database()").fetchone()
                if row!=('axiom_schema4_test_owner','axiom_schema4_test_owner',self._mapping.claim):raise ValueError()
            if db.execute('SELECT COUNT(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid()').fetchone()[0]:raise ValueError()
            return db
        except Exception:
            if 'db' in locals():db.close()
            raise RuntimeError('exclusive_disposable_postgres_connection_required') from None

    @staticmethod
    def tables(db):
        return {r[0] for r in db.execute("SELECT tablename FROM pg_catalog.pg_tables WHERE schemaname='public'").fetchall()}

    def cleanup_databases(self):
        if not self._owned:return
        if self._mapping is not None:
            self._mapping.clean(('main','restore'))
            return
        for name in self._dsn:
            with self.connection(name) as db:
                if not self.tables(db)<=set(TABLES):raise RuntimeError('foreign_table_cleanup_refused')
                db.execute('DROP TABLE IF EXISTS '+','.join(reversed(TABLES)))
                if self.tables(db):raise RuntimeError('disposable_postgres_cleanup_incomplete')

    def reset_verification_database(self):
        # Only the disposable verification copy is cleared; canonical source stays.
        if self._mapping is not None:
            self._mapping.clean(('restore',))
            return
        with self.connection('target') as db:
            if not self.tables(db)<=set(TABLES):raise RuntimeError('foreign_table_cleanup_refused')
            db.execute('DROP TABLE IF EXISTS '+','.join(reversed(TABLES)))
            if self.tables(db):raise RuntimeError('verification_database_cleanup_incomplete')

    def test_real_postgres_signed_update_restore_admission_replacement_and_actual_execution(self):
        self.admit_update();self.repeat_to_c()
        link=self.operation_on('c','reprepare',update_id=self.update_id,old_job_id=self.jobs['queued']['id'],idempotency_key='fresh-pg')
        result=self.child('c',"""
app=create_runtime(config)
try:
    old=app.jobs.get(data['old']);fresh=app.jobs.run_one(app.handlers)
    content,receipt=app.evidence.get(repo,fresh['result']['id'])
    answer={'old':old,'fresh':fresh,'content':base64.b64encode(content).decode()}
finally:app.close()
""",old=self.jobs['queued']['id'])
        self.assertEqual(result['fresh']['id'],link['new_job_id']);self.assertEqual(result['fresh']['state'],'succeeded')
        self.assertEqual(result['old']['payload'],self.jobs['queued']['payload']);self.assertEqual(result['old']['state'],'cancelled')
        self.assertEqual(result['content'],'cGcgcmV0YWluZWQ=')

        # A fresh empty PG switch with the retained canonical local footprint
        # must fail before schema initialization; never reset canonical source.
        self.reset_verification_database()
        original_database=deepcopy(self.config['database'])
        self.config['database']=deepcopy(self.target['database']);self.write_config()
        try:
            rejected=self.child('c',"""
import hashlib
root=Path(config['state_root'])
def footprint():
    return {str(path.relative_to(root)):hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(root.rglob('*')) if path.is_file()}
before=footprint()
try:create_runtime(config)
except RuntimeFault as exc:code=exc.code
else:raise AssertionError('empty PG switch silently initialized')
answer={'code':code,'unchanged':before==footprint()}
""")
            self.assertEqual(rejected['code'],'recovery_existing_state_database_missing');self.assertTrue(rejected['unchanged'])
            with self.connection('target') as database:self.assertEqual(self.tables(database),set())
            with self.connection('source') as database:self.assertEqual(self.tables(database),set(TABLES))
        finally:self.config['database']=original_database;self.write_config()
