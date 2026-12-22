"""Actual signed old2 checkpoints→explicit gated4 successor→fresh B work.

Historical method names remain stable coverage identifiers; actual target assertions
and requests bind the current verified schema4 controller, never a schema3 label."""
from copy import deepcopy
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import stat
import tempfile
import unittest

import test_axiom_runtime_package_updates as fixture
from lib.axiom_runtime import packaging


class SuccessorCases:
    def retain_old_checkpoint(self, context, restored):
        selected = os.environ.get('AXIOM_PROOF_QUALIFICATION_DIR')
        self.retained_checkpoint = None
        if not selected: return
        destination = Path(selected)
        self.assertTrue(destination.is_absolute()); self.assertFalse(destination.is_symlink())
        destination.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = destination.stat()
        self.assertEqual(info.st_uid, os.geteuid()); self.assertEqual(stat.S_IMODE(info.st_mode), 0o700)
        artifact = Path(tempfile.mkdtemp(prefix=self.config['database']['driver'] + '-old2-', dir=destination))
        def write(name, raw):
            with (artifact / name).open('xb') as output: output.write(raw)
            (artifact / name).chmod(0o600)
        raw = (self.folder / 'old2.axs').read_bytes()
        self.assertEqual(context['schema_version'], 2)
        self.assertEqual(hashlib.sha512(raw).hexdigest(), self.old_snapshot_hash)
        write('original-old2.axs', raw)
        write('exact-context.json', (json.dumps(context, indent=2) + '\n').encode())
        write('public-snapshot-signer.pem', self.public.read_bytes())
        write('synthetic-backup-key.bin', base64.b64decode(self.backup_key, validate=True))
        evidence = {'test_id': self.id(), 'old_schema_version': 2, 'old_snapshot_sha512': self.old_snapshot_hash,
            'actual_restore': restored, 'test_module_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'synthetic_test_signer_only': True, 'operational_authority': False, 'whole_goal_complete': False}
        write('old-restore.json', (json.dumps(evidence, indent=2) + '\n').encode())
        self.retained_checkpoint = artifact

    def configure_old_restore(self, *, update=False):
        if update:
            selection = self.folder / 'old2-controller-source'
            subprocess.run(['git', 'clone', '--quiet', '--shared', '--no-checkout', str(fixture.ROOT), str(selection)], capture_output=True, check=True)
            subprocess.run(['git', '-C', str(selection), 'checkout', '--quiet', '--detach', '96927fb019b09fceff4031b8b1e53c89f70a4a1d'], capture_output=True, check=True)
            archive = self.folder / 'old2-controller.tar.gz'; self.legacy_root = self.folder / 'old2-controller'
            packaging.build_package(selection, archive, signer=self.signer, key_id='update-test', private_key_path=self.private)
            packaging.extract_package(archive, self.legacy_root, self.registry)
            generated = self.child('legacy', """
from lib.axiom_runtime.package_updates import operate
planned=operate(config,'plan',actor=actor,source_root=data['source'],target_root=str(root),trust_registry=data['trust'],operation_key='actual-old2-update')
answer=operate(config,'capture',actor=actor,update_id=planned['update_id'],destination=data['bundle'],encryption_key_base64=data['key'],key_id='update-test',private_key_path=data['private'],trust_registry=data['trust'])
""", source=str(self.a_root), trust=str(self.trust), bundle=str(self.folder / 'old2.axs'), key=self.backup_key, private=str(self.private))
            context = generated['context']; self.a_root = self.legacy_root
        else:
            generated = self.child('a', """
from lib.axiom_runtime import streaming_snapshots as streams
from lib.axiom_runtime.crypto import CryptographySigner
from lib.axiom_runtime.packaging import load_trust_registry
from lib.axiom_runtime.snapshot_closure import validate_closure
context=streams.checkpoint_context(config,deployment_id='old2-fixture',runtime_revision='a'*40,snapshot_id='old2-queue',signing_key_id='update-test')
streams.backup_checkpoint(config,Path(data['bundle']),deployment_id='old2-fixture',runtime_revision='a'*40,snapshot_id='old2-queue',encryption_key=base64.b64decode(data['key']),signer=CryptographySigner(load_trust_registry(data['trust'])),key_id='update-test',private_key_path=data['private'],validate_closure=validate_closure)
answer={'context':context}
""", trust=str(self.trust), bundle=str(self.folder / 'old2.axs'), key=self.backup_key, private=str(self.private))
            context = generated['context']
        old_bytes = (self.folder / 'old2.axs').read_bytes(); self.old_snapshot_hash = hashlib.sha512(old_bytes).hexdigest()
        selected = deepcopy(self.config); selected['state_root'] = str(self.folder / 'old2-restored')
        if hasattr(self, 'old_restore_database'): selected['database'] = self.old_restore_database
        self.config = selected; self.write_config()
        restored = self.child('b', """
from lib.axiom_runtime import streaming_snapshots as streams
from lib.axiom_runtime.crypto import CryptographySigner
from lib.axiom_runtime.packaging import load_trust_registry
from lib.axiom_runtime.snapshot_closure import validate_closure
restore=streams.restore_update_checkpoint if data['update'] else streams.restore_checkpoint
answer=restore(config,Path(data['bundle']),expected_context=data['context'],encryption_key=base64.b64decode(data['key']),verifier=CryptographySigner(load_trust_registry(data['trust'])),validate_closure=validate_closure)
""", update=update, bundle=str(self.folder / 'old2.axs'), context=context, trust=str(self.trust), key=self.backup_key)
        self.assertTrue(restored['restored'])
        self.retain_old_checkpoint(context, restored)
        self.target = deepcopy(self.config); self.target['state_root'] = str(self.folder / 'verification')
        if hasattr(self, 'verification_database'): self.target['database'] = self.verification_database
        self.target_path.write_text(json.dumps(self.target)); self.target_path.chmod(0o600)

    def prove_operable(self):
        admitted = self.admit_update(); self.assertTrue(admitted['admitted'])
        linked = self.operation('reprepare', update_id=self.update_id, old_job_id=self.jobs['queued']['id'], idempotency_key='fresh-schema3-work')
        result = self.child('b', """
app=create_runtime(config)
try:
    old=app.jobs.get(data['old']);fresh=app.jobs.run_one(app.handlers)
    body,receipt=app.evidence.get(repo,fresh['result']['id'])
    from lib.axiom_runtime import package_updates as updates
    with app.jobs.store.transaction(write=False) as session:selected=updates._selected(app,session=session)
    _,intent,private=updates._intent(app,selected)
    answer={'old':old,'fresh':fresh,'body':base64.b64encode(body).decode(),'migration':private['schema_migration'],'backend':app.jobs.store.dialect}
finally:app.close()
""", old=self.jobs['queued']['id'])
        self.assertEqual(result['fresh']['id'], linked['new_job_id']); self.assertEqual(result['fresh']['state'], 'succeeded')
        self.assertEqual(result['old']['payload'], self.jobs['queued']['payload']); self.assertEqual(result['old']['state'], 'cancelled')
        self.assertEqual(base64.b64decode(result['body']), b'actual retained input')
        self.assertEqual(result['migration']['from_schema'], 2); self.assertEqual(result['migration']['to_schema'], 4)
        self.assertNotEqual(result['migration']['previous_anchor_digest'], fixture.digest(None) if hasattr(fixture, 'digest') else '')
        self.assertEqual(hashlib.sha512((self.folder / 'old2.axs').read_bytes()).hexdigest(), self.old_snapshot_hash)
        self.assertEqual(result['backend'], self.config['database']['driver'])
        if self.retained_checkpoint is not None:
            summary = {'old_snapshot_sha512': self.old_snapshot_hash, 'backend': result['backend'],
                'old_job': {'id': result['old']['id'], 'state': result['old']['state']},
                'new_job': {'id': result['fresh']['id'], 'kind': result['fresh']['kind'], 'state': result['fresh']['state']},
                'migration': {key: result['migration'][key] for key in ('profile', 'from_schema', 'to_schema', 'previous_anchor_digest', 'preview_digest', 'old_rows_digest')},
                'synthetic_test_signer_only': True, 'operational_authority': False, 'whole_goal_complete': False}
            path = self.retained_checkpoint / 'qualified-successor.json'
            with path.open('x') as output: output.write(json.dumps(summary, indent=2) + '\n')
            path.chmod(0o600)

    def test_signed_old2_queue_restoration_requalifies_and_executes_new3_work(self):
        self.configure_old_restore(); self.prove_operable()

    def test_signed_old2_update_restoration_requalifies_and_executes_new3_work(self):
        self.configure_old_restore(update=True); self.prove_operable()

    def test_stale_preview_and_wrong_package_refuse_without_state_changes(self):
        fields = {'source_root': str(self.a_root), 'target_root': str(self.b_root), 'trust_registry': str(self.trust), 'operation_key': 'stale-preview', 'target_schema':4}
        preview = self.operation('schema_preview', **fields)
        self.child('a', """app=create_runtime(config)
try:
 payload={'content_base64':'ZGVsdGE=','metadata':{'fixture':'late'}}
 app.jobs.submit('intake_evidence',repo,app.prepare_submission('intake_evidence',repo,payload,actor=actor),actor=actor,idempotency_key='after-preview')
 answer={'changed':True}
finally:app.close()
""")
        result = self.child('b', """
from lib.axiom_runtime import package_updates as updates
from lib.axiom_runtime.snapshots import RuntimeLease
from lib.axiom_runtime.recovery import ExistingStore
with RuntimeLease(config['state_root'],exclusive=True,database=config['database']) as lease:
 store=ExistingStore(config,lease,schema_version=2)
 with store.transaction(write=False) as session:
  before=[dict(row) for row in session.execute('SELECT * FROM axiom_runtime_jobs ORDER BY id').fetchall()]
 store.close()
try:updates.operate(config,'migrate_schema',actor=actor,**data['fields'])
except RuntimeFault as error:code=error.code
else:raise AssertionError('stale preview accepted')
with RuntimeLease(config['state_root'],exclusive=True,database=config['database']) as lease:
 store=ExistingStore(config,lease,schema_version=2)
 with store.transaction(write=False) as session:
  after=[dict(row) for row in session.execute('SELECT * FROM axiom_runtime_jobs ORDER BY id').fetchall()]
 store.close()
answer={'code':code,'unchanged':before==after}
""", fields={**fields, 'preview_digest': preview['preview_digest']})
        self.assertEqual(result['code'], 'package_update_schema_migration_preview_stale'); self.assertTrue(result['unchanged'])


    def crash_schema_transaction(self, phase):
        fields={'source_root':str(self.a_root),'target_root':str(self.b_root),'trust_registry':str(self.trust),'operation_key':'sql-crash-'+phase,'target_schema':4}
        self.schema_preview_digest=self.operation('schema_preview',**fields)['preview_digest']
        self.child('b',"""
from lib.axiom_runtime import package_updates as updates
def observe(frame,event,arg):
 if event!='return' or not frame.f_code.co_filename.endswith('/package_updates.py'):return
 if (data['phase']=='before_commit' and frame.f_code.co_name=='_write_anchor') or (data['phase']=='after_commit' and frame.f_code.co_name=='migrate_schema'):
  os._exit(23)
sys.setprofile(observe)
updates.migrate_schema(config,actor=actor,**data['fields'])
raise AssertionError('actual SQL crash seam not reached')
""",expected=23,phase=phase,fields={**fields,'preview_digest':self.schema_preview_digest})
        state=self.child('b',"""
from lib.axiom_runtime.snapshots import RuntimeLease
from lib.axiom_runtime.recovery import existing_schema_version,ExistingStore
with RuntimeLease(config['state_root'],exclusive=True,database=config['database']) as lease:
 version=existing_schema_version(config,lease);store=ExistingStore(config,lease,schema_version=version,writable=False)
 with store.transaction(write=False) as session:
  events=session.execute("SELECT COUNT(*) AS count FROM axiom_runtime_events WHERE kind='package_update_required'").fetchone()['count']
 store.close()
answer={'version':version,'markers':events}
""")
        self.assertEqual(state,{'version':2 if phase=='before_commit' else 4,'markers':0 if phase=='before_commit' else 1})
        result=self.operation('migrate_schema',preview_digest=self.schema_preview_digest,**fields)
        self.assertEqual(result['schema_version'],4);self.assertEqual(result['phase'],'blocked');self.assertFalse(result['work_admitted'])
        self.assertEqual(result['migration_reconciled'],phase=='after_commit')

    def test_actual_process_death_before_schema_sql_commit_retains2_then_retries(self):
        self.crash_schema_transaction('before_commit')

    def test_actual_process_death_after_schema_sql_commit_retains_blocked3(self):
        self.crash_schema_transaction('after_commit')

    def preview_reads_crash_retained_wal_without_source_filesystem_writes(self):
        self.child('a',"""app=create_runtime(config)
import sqlite3
keeper=sqlite3.connect(Path(config['state_root'])/'runtime.sqlite3')
keeper.execute('BEGIN');keeper.execute('SELECT COUNT(*) FROM axiom_runtime_jobs').fetchone()
payload={'content_base64':'d2Fs','metadata':{'fixture':'residual-WAL'}}
app.jobs.submit('intake_evidence',repo,app.prepare_submission('intake_evidence',repo,payload,actor=actor),actor=actor,idempotency_key='residual-WAL')
os._exit(23)
""",expected=23)
        result=self.child('b',"""
from lib.axiom_runtime import package_updates as updates
import stat,hashlib
state=Path(config['state_root'])
def tree():
 return {path.relative_to(state).as_posix():(path.lstat().st_ino,path.lstat().st_size,path.lstat().st_mtime_ns,hashlib.sha512(path.read_bytes()).hexdigest() if path.is_file() else None) for path in state.rglob('*')}
assert (state/'runtime.sqlite3-wal').stat().st_size>0
before=tree();preview=updates.schema_preview(config,actor=actor,**data['fields']);after=tree()
assert before==after,'preview recovered/mutated residual source WAL/SHM'
from lib.axiom_runtime.snapshots import RuntimeLease
from lib.axiom_runtime.recovery import ExistingStore
with RuntimeLease(config['state_root'],exclusive=True,database=config['database']) as lease:
 store=ExistingStore(config,lease,schema_version=2,writable=False)
 with store.transaction(write=False) as session:count=session.execute('SELECT COUNT(*) AS count FROM axiom_runtime_jobs').fetchone()['count']
 store.close()
assert tree()==before
answer={'jobs':count,'preview':preview['preview_digest']}
""",fields={'source_root':str(self.a_root),'target_root':str(self.b_root),'trust_registry':str(self.trust),'operation_key':'WAL-preview','target_schema':4})
        self.assertEqual(result['jobs'],2)

    def test_preview_missing_or_unsafe_evidence_directories_never_creates_state(self):
        fields = {'source_root': str(self.a_root), 'target_root': str(self.b_root), 'trust_registry': str(self.trust), 'operation_key': 'observational-preview','target_schema':4}
        result = self.child('b', """
from lib.axiom_runtime import package_updates as updates
import stat,hashlib
state=Path(config['state_root'])
def tree():
 result={}
 for path in sorted(state.rglob('*')):
  info=path.lstat();relative=path.relative_to(state).as_posix()
  result[relative]={'mode':stat.S_IMODE(info.st_mode),'inode':info.st_ino,'size':info.st_size,'mtime':info.st_mtime_ns,
   'body':os.readlink(path) if path.is_symlink() else hashlib.sha512(path.read_bytes()).hexdigest() if path.is_file() else None}
 return result
outcomes=[]
for which in ('lease','evidence','evidence/blobs','evidence/receipts','symlink','permissions'):
 target=state/('.runtime-operations.lock' if which=='lease' else 'evidence/blobs' if which in ('symlink','permissions') else which)
 saved=state.parent/('retained-'+which.replace('/','-'))
 if which=='permissions':target.chmod(0o755)
 else:
  target.rename(saved)
  if which=='symlink':target.symlink_to(saved,target_is_directory=True)
 before=tree()
 try:updates.operate(config,'schema_preview',actor=actor,**data['fields'])
 except ValueError:refused=True
 else:raise AssertionError('unsafe/missing preview state repaired')
 after=tree();assert before==after,(which,before,after)
 outcomes.append(which)
 if which=='permissions':target.chmod(0o700)
 else:
  if target.is_symlink():target.unlink()
  assert not target.exists();saved.rename(target)
answer={'observational_refusals':outcomes}
""", fields=fields)
        self.assertEqual(len(result['observational_refusals']), 6)


class SQLiteSchemaSuccessorTests(SuccessorCases, fixture.PackageUpdateFixture, unittest.TestCase):
    def test_actual_signed_admitted3_controller_then_explicit4_operable_successor(self):
        # The actual immutable old3 controller performs its original qualified
        # 2→3 route. The current4 controller never emulates that controller.
        selection=self.folder/'actual-schema3-source'
        subprocess.run(['git','clone','--quiet','--shared','--no-checkout',str(fixture.ROOT),str(selection)],capture_output=True,check=True)
        subprocess.run(['git','-C',str(selection),'checkout','--quiet','--detach','cc76ea8f4ccab7805b8dd457446d69b9046a9984'],capture_output=True,check=True)
        archive=self.folder/'schema3.tar.gz';self.old3_root=self.folder/'installed-schema3'
        packaging.build_package(selection,archive,signer=self.signer,key_id='update-test',private_key_path=self.private)
        packaging.extract_package(archive,self.old3_root,self.registry)
        old3=self.child('old3',"""
from lib.axiom_runtime import package_updates as updates
from lib.axiom_runtime.store import SCHEMA_VERSION
assert SCHEMA_VERSION==3
fields={'source_root':data['a'],'target_root':str(root),'trust_registry':data['trust'],'operation_key':'genuine-old3-controller'}
preview=updates.operate(config,'schema_preview',actor=actor,**fields)
assert preview['from_schema']==2 and preview['to_schema']==3
migrated=updates.operate(config,'migrate_schema',actor=actor,preview_digest=preview['preview_digest'],**fields)
id=migrated['update_id']
updates.operate(config,'capture',actor=actor,update_id=id,destination=data['bundle'],encryption_key_base64=data['key'],key_id='update-test',private_key_path=data['private'],trust_registry=data['trust'])
updates.operate(config,'verify_restore',actor=actor,update_id=id,bundle_path=data['bundle'],verification_config=data['verify'],encryption_key_base64=data['key'],trust_registry=data['trust'])
updates.operate(config,'activate',actor=actor,update_id=id)
admitted=updates.operate(config,'admit',actor=actor,update_id=id)
assert admitted['admitted']
app=create_runtime(config)
try:
 payload={'content_base64':base64.b64encode(b'actual retained input').decode(),'metadata':{'origin':'genuine-admitted-schema3'}}
 prepared=app.prepare_submission('intake_evidence',repo,payload,actor=actor)
 queued=app.jobs.submit('intake_evidence',repo,prepared,actor=actor,idempotency_key='actual3-input')
 answer={'queued':queued,'events':app.jobs.events(queued['id']),'old3_schema':SCHEMA_VERSION,'old3_migration':preview}
finally:app.close()
""",a=str(self.a_root),trust=str(self.trust),bundle=str(self.folder/'old3-controller.axs'),key=self.backup_key,private=str(self.private),verify=str(self.target_path))
        self.assertEqual(old3['old3_schema'],3)
        self.a_root=self.old3_root;self.jobs={key:old3[key] for key in ('queued','events')}
        self.target={**deepcopy(self.config),'state_root':str(self.folder/'verification4')}
        self.target_path.write_text(json.dumps(self.target));self.target_path.chmod(0o600)
        admitted=self.admit_update();self.assertTrue(admitted['admitted'])
        linked=self.operation('reprepare',update_id=self.update_id,old_job_id=self.jobs['queued']['id'],idempotency_key='fresh4-after-admitted3')
        current=self.child('b',"""
app=create_runtime(config)
try:
 fresh=app.jobs.run_one(app.handlers)
 from lib.axiom_runtime import package_updates as updates
 selected=updates._selected(app);_,_,private=updates._intent(app,selected)
 body,_=app.evidence.get(repo,fresh['result']['id'])
 answer={'fresh':fresh,'version':app.jobs.store.schema_version,'migration':private['schema_migration'],'body':base64.b64encode(body).decode()}
finally:app.close()
""")
        self.assertEqual(current['version'],4);self.assertEqual(current['fresh']['id'],linked['new_job_id']);self.assertEqual(current['fresh']['state'],'succeeded')
        self.assertEqual(base64.b64decode(current['body']),b'actual retained input')
        self.assertEqual(current['migration']['from_schema'],3);self.assertEqual(current['migration']['to_schema'],4)
        self.assertEqual(current['migration']['preview']['source_controller_schema'],3)
        self.assertEqual(current['migration']['preview']['target_controller_schema'],4)

    def test_current4_controller_refuses_target3_before_any_state_mutation(self):
        answer=self.child('b', """
from lib.axiom_runtime import package_updates as updates
from lib.axiom_runtime.assurance_proofs import migrate_state
import hashlib,stat
state=Path(config['state_root'])
def tree():
 return {path.relative_to(state).as_posix():(stat.S_IMODE(path.lstat().st_mode),path.lstat().st_ino,path.lstat().st_size,path.lstat().st_mtime_ns,hashlib.sha512(path.read_bytes()).hexdigest() if path.is_file() else None) for path in state.rglob('*')}
before=tree();codes=[]
for action in ('schema_preview','migrate_schema'):
 fields={'source_root':data['a'],'target_root':data['b'],'trust_registry':data['trust'],'operation_key':'unsupported-target3','target_schema':3}
 if action=='migrate_schema':fields['preview_digest']='0'*128
 try:updates.operate(config,action,actor=actor,**fields)
 except RuntimeFault as error:codes.append(error.code)
 else:raise AssertionError('current4 controller accepted target3')
 assert tree()==before,action
try:migrate_state(config,subject='operator')
except RuntimeFault as error:codes.append(error.code)
else:raise AssertionError('current4 generic operator silently migrated to3')
assert tree()==before
answer={'codes':codes,'unchanged':True}
""",a=str(self.a_root),b=str(self.b_root),trust=str(self.trust))
        self.assertEqual(answer['codes'],['package_update_schema_target_controller_mismatch']*2+['assurance_proof_migration_target_controller_mismatch'])
        self.assertTrue(answer['unchanged'])

    def test_preview_reads_crash_retained_wal_without_source_filesystem_writes(self):
        self.preview_reads_crash_retained_wal_without_source_filesystem_writes()


@unittest.skipUnless(os.environ.get('AXIOM_PROOF_TEST_POSTGRES_DSN') or os.environ.get('AXIOM_SCHEMA4_TEST_POSTGRES_CONFIG'), 'own disposable PostgreSQL DSN not configured')
class PostgreSQLSchemaSuccessorTests(SuccessorCases, fixture.PackageUpdateFixture, unittest.TestCase):
    def setUp(self):
        self.explicit_mapping = None
        if os.environ.get('AXIOM_SCHEMA4_TEST_POSTGRES_CONFIG'):
            from schema4_postgres_fixture import load
            self.explicit_mapping = load(empty=True)
        super().setUp()
        import psycopg
        from psycopg.conninfo import make_conninfo
        if self.explicit_mapping is not None:
            self.own_dsn = self.explicit_mapping.dsn('main')
            selected = [self.explicit_mapping.dsn(kind) for kind in ('main','restore','package')]
        else:
            self.own_dsn = os.environ['AXIOM_PROOF_TEST_POSTGRES_DSN']; prefix = 'proofmig_' + os.urandom(8).hex()
            self.owned_databases = [prefix + '_' + tag for tag in ('source', 'oldrestore', 'verify')]
            with psycopg.connect(self.own_dsn, autocommit=True) as db:
                for name in self.owned_databases:
                    db.execute('CREATE DATABASE ' + name)
                    db.execute("COMMENT ON DATABASE " + name + " IS 'AXIOM-native-proof-task-owned-disposable'")
            selected = [make_conninfo(self.own_dsn, dbname=name) for name in self.owned_databases]
        self.addCleanup(self.cleanup_owned_databases)
        root = Path(self.config['state_root'])
        for suffix in ('', '-wal', '-shm'):
            candidate = root / ('runtime.sqlite3' + suffix)
            if candidate.exists(): candidate.unlink()
        self.config['database'] = {'driver': 'postgresql', 'dsn': selected[0]}
        self.old_restore_database = {'driver': 'postgresql', 'dsn': selected[1]}
        self.verification_database = {'driver': 'postgresql', 'dsn': selected[2]}
        self.write_config(); self.target['database'] = self.verification_database
        self.target_path.write_text(json.dumps(self.target)); self.target_path.chmod(0o600)
        self.jobs = self.child('a', """app=create_runtime(config)
try:
 payload={'content_base64':base64.b64encode(b'actual retained input').decode(),'metadata':{'origin':'declared-test'}}
 item=app.jobs.submit('intake_evidence',repo,app.prepare_submission('intake_evidence',repo,payload,actor=actor),actor=actor,idempotency_key='old-input')
 answer={'queued':item,'events':app.jobs.events(item['id'])}
finally:app.close()
""")

    def cleanup_owned_databases(self):
        if self.explicit_mapping is not None:
            self.explicit_mapping.clean(('main','restore','package')); return
        import psycopg
        with psycopg.connect(self.own_dsn, autocommit=True) as db:
            for name in reversed(self.owned_databases):
                identity = db.execute("SELECT shobj_description(oid,'pg_database'),pg_get_userbyid(datdba) FROM pg_database WHERE datname=%s", (name,)).fetchone()
                if identity is None: continue
                if identity != ('AXIOM-native-proof-task-owned-disposable', 'proof_owner'):
                    raise RuntimeError('own_disposable_database_identity_mismatch')
                if db.execute('SELECT 1 FROM pg_stat_activity WHERE datname=%s LIMIT 1', (name,)).fetchone():
                    raise RuntimeError('own_disposable_database_still_active')
                db.execute('DROP DATABASE ' + name)
