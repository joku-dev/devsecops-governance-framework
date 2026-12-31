"""Actual child exits at immutable publication seams; never mocked successful IO."""
import os
import unittest
import test_axiom_runtime_package_updates as fixture


class PackageUpdateCrashTests(fixture.PackageUpdateFixture,unittest.TestCase):
    def crash_plan(self,seam):
        fields={'source_root':str(self.a_root),'target_root':str(self.b_root),'trust_registry':str(self.trust),'operation_key':'controlled-update-1','target_schema':4}
        self.schema_preview_digest=self.operation('schema_preview',**fields)['preview_digest']
        self.child('b',"""
from lib.axiom_runtime import package_updates as updates
original=os.link;counter=[0]
def link(source,destination,*args,**kwargs):
    result=original(source,destination,*args,**kwargs)
    if str(destination).endswith('.receipt'):
        counter[0]+=1
        if counter[0]==(1 if data['seam']=='intent' else 2):os._exit(23)
    return result
os.link=link
updates.migrate_schema(config,actor=actor,source_root=data['a'],target_root=data['b'],trust_registry=data['trust'],operation_key='controlled-update-1',target_schema=4,preview_digest=data['preview'])
""",expected=23,seam=seam,a=str(self.a_root),b=str(self.b_root),trust=str(self.trust),preview=self.schema_preview_digest)

    def test_process_exit_after_intent_reuses_exact_s0_and_original_receipt(self):
        self.crash_plan('intent');self.plan_update();self.capture_update()
        status=self.operation('status',update_id=self.update_id)
        self.assertEqual(status['phase'],'captured')

    def test_process_exit_after_blocked_receipt_before_db_gate_resumes_once(self):
        self.crash_plan('transition:blocked');self.plan_update();self.capture_update()
        answer=self.child('b',"""
app=create_runtime(config)
try:answer={'count':sum(e['kind']=='package_update_required' for e in app.jobs.events(data['old']))}
finally:app.close()
""",old=self.jobs['queued']['id'])
        self.assertEqual(answer['count'],1)

    def test_wrong_preview_and_stale_file_refuse_before_owned_alias_reconciliation(self):
        self.crash_plan('intent')
        result=self.child('b',"""
from lib.axiom_runtime import package_updates as updates
import stat,hashlib
state=Path(config['state_root'])
def tree():
 result={}
 for path in sorted(state.rglob('*')):
  info=path.lstat();result[path.relative_to(state).as_posix()]=(info.st_ino,info.st_nlink,info.st_size,info.st_mtime_ns,stat.S_IMODE(info.st_mode),hashlib.sha512(path.read_bytes()).hexdigest() if path.is_file() else None)
 return result
fields={'source_root':data['a'],'target_root':data['b'],'trust_registry':data['trust'],'operation_key':'controlled-update-1','target_schema':4}
before=tree()
try:updates.migrate_schema(config,actor=actor,preview_digest='0'*128,**fields)
except RuntimeFault as error:wrong=error.code
else:raise AssertionError('wrong preview accepted')
assert before==tree(),'wrong preview reconciled own alias or changed state'
# A distinct late file must also remain untouched, including the original
# already-published two-link intent; exact retry never cleans before validation.
late=state/'originals'/'staging'/'unexpected.tmp';late.write_bytes(b'late file');late.chmod(0o600)
before=tree()
try:updates.migrate_schema(config,actor=actor,preview_digest=data['preview'],**fields)
except (RuntimeFault,ValueError) as error:stale=str(error)
else:raise AssertionError('stale preview file accepted')
assert before==tree(),'stale retry reconciled aliases before refusal'
answer={'wrong':wrong,'stale':stale}
""",a=str(self.a_root),b=str(self.b_root),trust=str(self.trust),preview=self.schema_preview_digest)
        self.assertEqual(result['wrong'],'package_update_schema_migration_reconcile_mismatch')
        self.assertIn('schema_migration_preview_stale',result['stale'])

    def test_process_exit_after_signed_checkpoint_before_c_pointer_recovers_exact_file(self):
        self.plan_update()
        self.child('b',"""
from lib.axiom_runtime import package_updates as updates
original=os.link
def link(source,destination,*args,**kwargs):
    result=original(source,destination,*args,**kwargs)
    if str(destination)==Path(data['fields']['destination']).name:os._exit(23)
    return result
os.link=link
updates.operate(config,'capture',actor=actor,**data['fields'])
""",expected=23,fields={'update_id':self.update_id,'destination':str(self.bundle),'encryption_key_base64':self.backup_key,
    'key_id':'update-test','private_key_path':str(self.private),'trust_registry':str(self.trust)})
        before=self.bundle.read_bytes();result=self.capture_update()
        self.assertEqual(result['phase'],'captured');self.assertEqual(self.bundle.read_bytes(),before)

    def test_process_exit_after_fresh_restore_before_r_transition_adopts_actual_s1(self):
        self.plan_update();self.capture_update()
        self.child('b',"""
from lib.axiom_runtime import package_updates as updates
from lib.axiom_runtime.snapshots import RESTORE_MARKER
original=os.unlink
def unlink(path,*args,**kwargs):
    result=original(path,*args,**kwargs)
    if str(path)==RESTORE_MARKER:os._exit(23)
    return result
os.unlink=unlink
updates.operate(config,'verify_restore',actor=actor,**data['fields'])
""",expected=23,fields={'update_id':self.update_id,'bundle_path':str(self.bundle),'verification_config':str(self.target_path),
    'encryption_key_base64':self.backup_key,'trust_registry':str(self.trust)})
        result=self.verify_update();self.assertEqual(result['phase'],'restore_verified');self.assertFalse(result['admitted'])

    def interrupted_replacement(self):
        self.admit_update()
        self.child('b',"""
from lib.axiom_runtime import package_updates as updates
from lib.axiom_runtime.contracts import digest
expected=digest([updates.PROFILE,repo,data['update_id'],'replacement:'+data['old']+':link'])[:32]+'.receipt'
original=os.link
def link(source,destination,*args,**kwargs):
    if str(destination)==expected:os._exit(23)
    return original(source,destination,*args,**kwargs)
os.link=link
updates.operate(config,'reprepare',actor=actor,update_id=data['update_id'],old_job_id=data['old'],idempotency_key='fresh-b-input')
""",expected=23,update_id=self.update_id,old=self.jobs['queued']['id'])
        files = list((self.folder / 'source' / 'evidence' / 'receipts').glob('*/.*.tmp'))
        self.assertEqual(len(files), 1)
        return files[0]

    def test_process_exit_after_replacement_submit_before_link_adopts_one_job(self):
        temporary = self.interrupted_replacement()
        previous = temporary.stat()
        encrypted = temporary.read_bytes()
        answer=self.operation('reprepare',update_id=self.update_id,old_job_id=self.jobs['queued']['id'],idempotency_key='fresh-b-input')
        status=self.operation('status',update_id=self.update_id)
        self.assertEqual(status['work'][0]['new_job_id'],answer['new_job_id'])

        self.assertFalse(temporary.exists())
        linked = [f for f in temporary.parent.glob('*.receipt') if f.stat().st_ino == previous.st_ino]
        self.assertEqual(len(linked), 1)
        self.assertEqual(linked[0].read_bytes(), encrypted)
        self.assertEqual(linked[0].stat().st_nlink, 1)
        completed = self.child('b', """
app = create_runtime(config)
try:
    claimed = app.jobs.run_one(app.handlers)
    stored = app.jobs.get(data['replacement'])
    content, _ = app.evidence.get(repo, stored['result']['id'])
    answer = [claimed['id'], stored['state'], content == b'actual retained input',
              app.jobs.run_one(app.handlers) is None]
finally:
    app.close()
""", replacement=answer['new_job_id'])
        self.assertEqual(completed, [answer['new_job_id'], 'succeeded', True, True])
        again = self.operation('reprepare', update_id=self.update_id, old_job_id=self.jobs['queued']['id'],
                               idempotency_key='fresh-b-input')
        self.assertEqual(again['new_job_id'], answer['new_job_id'])

    def test_unpublished_link_refuses_unsafe_ambiguous_or_unrelated_temporary(self):
        temporary = self.interrupted_replacement()
        raw = temporary.read_bytes()
        other = temporary.with_name('.' + '1' * 32 + '.tmp')
        def refuse():
            before = {f.name: f.read_bytes() for f in temporary.parent.glob('*.receipt')}
            outcome = self.child('b', """
from lib.axiom_runtime import package_updates as updates
try:
    updates.operate(config,'reprepare',actor=actor,update_id=data['update_id'],old_job_id=data['old'],idempotency_key='fresh-b-input')
except RuntimeFault as e:
    answer=e.code
else:
    raise AssertionError('unsafe publication')
""", update_id=self.update_id, old=self.jobs['queued']['id'])
            self.assertEqual(outcome, 'package_update_replacement_temporary_invalid')
            self.assertEqual(before, {f.name: f.read_bytes() for f in temporary.parent.glob('*.receipt')})
        unrelated = next(temporary.parent.glob('*.receipt')).read_bytes()
        for bad in (raw[:-1], raw[:-1] + bytes([raw[-1] ^ 1]), unrelated):
            temporary.write_bytes(bad)
            refuse()
            self.assertEqual(temporary.read_bytes(), bad)
        temporary.write_bytes(raw)
        temporary.chmod(0o644)
        refuse()
        temporary.chmod(0o600)
        other.write_bytes(raw)
        other.chmod(0o600)
        refuse()
        self.assertEqual(temporary.read_bytes(), other.read_bytes())
        other.unlink()
        extra = self.folder / 'foreign-alias'
        extra.hardlink_to(temporary)
        refuse()
        self.assertTrue(extra.samefile(temporary))
        extra.unlink()
        temporary.rename(extra)
        temporary.symlink_to(extra)
        refuse()
        self.assertTrue(temporary.is_symlink())
        self.assertEqual(extra.read_bytes(), raw)
        temporary.unlink()
        os.mkfifo(temporary, 0o600)
        refuse()
        self.assertTrue(temporary.is_fifo())
