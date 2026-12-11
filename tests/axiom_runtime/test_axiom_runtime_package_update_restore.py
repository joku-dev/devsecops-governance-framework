"""Signed update streams preserve pending custody; ordinary queue stays separate."""
import base64
from copy import deepcopy
import json
from pathlib import Path
import unittest

import test_axiom_runtime_package_updates as fixture


class PackageUpdateRestoreTests(fixture.PackageUpdateFixture,unittest.TestCase):
    def test_signed_pending_complete_and_opaque_partial_originals_restore_exactly(self):
        staged=self.child('a',"""
app=create_runtime(config)
try:
    with app.originals.begin(repo,maximum_bytes=9,attempt_id='finished',actor=actor,idempotency_key='old-stage',check=app.assert_operating_lease) as upload:
        upload.write(b'old bytes');facts=upload.finish()
    prepared=app.prepare_submission('import_original',repo,{'staged_facts':facts},actor=actor,idempotency_key='old-stage')
    job=app.jobs.submit('import_original',repo,prepared,actor=actor,idempotency_key='old-stage')
    answer={'facts':facts,'job':job}
finally:app.close()
""")
        self.child('a',"""
app=create_runtime(config)
upload=app.originals.begin(repo,maximum_bytes=23,attempt_id='opaque-partial',actor=actor,idempotency_key='partial-stage',check=app.assert_operating_lease)
upload.write(b'not a complete object');os._exit(23)
""",expected=23)
        self.admit_update()
        linked=self.operation('reprepare',update_id=self.update_id,old_job_id=staged['job']['id'],idempotency_key='fresh-stage')
        result=self.child('b',"""
app=create_runtime(config)
try:
    assert app.jobs.run_one(app.handlers)['id']==data['new_id']
    new=app.jobs.get(data['new_id']);old=app.jobs.get(data['old_id'])
    with app.originals.open_verified(repo,new['result']['original_reference']['id']) as verified:body=verified.stream.read()
    partial=app.originals.incomplete_inputs(repo,actor=actor,idempotency_key='partial-stage')
    answer={'body':base64.b64encode(body).decode(),'old':old,'partial':partial,'new':new}
finally:app.close()
""",new_id=linked['new_job_id'],old_id=staged['job']['id'])
        self.assertEqual(base64.b64decode(result['body']),b'old bytes')
        self.assertEqual(result['old']['payload'],staged['job']['payload']);self.assertTrue(result['partial'])
        self.assertFalse(result['partial'][0]['finished'])

    def test_corrupt_signed_checkpoint_never_creates_verification_target(self):
        self.plan_update();self.capture_update()
        raw=self.bundle.read_bytes();self.bundle.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        answer=self.child('b',"""
from lib.axiom_runtime.package_updates import operate
try:operate(config,'verify_restore',actor=actor,**data['fields'])
except (RuntimeFault,ValueError) as error:answer={'refused':True}
else:raise AssertionError('tampered checkpoint restored')
""",fields={'update_id':self.update_id,'bundle_path':str(self.bundle),'verification_config':str(self.target_path),
    'encryption_key_base64':self.backup_key,'trust_registry':str(self.trust)})
        self.assertTrue(answer['refused']);self.assertFalse(Path(self.target['state_root']).exists())

    def test_ordinary_queue_v1_cannot_relabel_or_replace_update_gate(self):
        self.plan_update()
        answer=self.child('b',"""
from lib.axiom_runtime import streaming_snapshots as streams
from lib.axiom_runtime.crypto import CryptographySigner
from lib.axiom_runtime.packaging import load_trust_registry
from lib.axiom_runtime.snapshot_closure import validate_closure
try:
    streams.backup_checkpoint(config,data['destination'],deployment_id='test',runtime_revision='a'*40,snapshot_id='ordinary',
        encryption_key=base64.b64decode(data['key']),signer=CryptographySigner(load_trust_registry(data['trust'])),
        key_id='update-test',private_key_path=data['private'],validate_closure=validate_closure)
except (RuntimeFault,ValueError) as error:answer={'refused':True}
else:raise AssertionError('ordinary queue rebound package update')
""",destination=str(self.folder/'ordinary.queue'),key=self.backup_key,trust=str(self.trust),private=str(self.private))
        self.assertTrue(answer['refused']);self.assertFalse((self.folder/'ordinary.queue').exists())

    def test_unrelated_authenticated_evidence_addition_is_not_an_allowed_d2_suffix(self):
        self.plan_update()
        self.child('b',"""
from lib.axiom_runtime import package_updates as updates
with updates._operator(config,actor,writable=True) as (app,lease):
    app.evidence.put(repo,b'foreign delta',{'origin':'not this update'})
answer={'added':True}
""")
        answer=self.child('b',"""
from lib.axiom_runtime.package_updates import operate
try:operate(config,'capture',actor=actor,**data['fields'])
except RuntimeFault as error:answer={'code':error.code}
else:raise AssertionError('unrelated state drift captured')
""",fields={'update_id':self.update_id,'destination':str(self.bundle),'encryption_key_base64':self.backup_key,
    'key_id':'update-test','private_key_path':str(self.private),'trust_registry':str(self.trust)})
        self.assertEqual(answer['code'],'package_update_undeclared_file_change')

    def test_missing_update_anchor_with_terminal_marked_old_job_blocks_new_submission(self):
        self.admit_update()
        answer=self.child('b',"""
app=create_runtime(config)
try:
    app.jobs.cancel(data['old'],actor=actor)
    with app.jobs.store.transaction() as session:
        row=session.execute('SELECT document FROM axiom_runtime_repositories WHERE id=?',(repo,)).fetchone()
        document=app.jobs.store.decode_document(row['document'],table='repositories',column='document',record_id=repo)
        del document[recovery.ANCHOR]
        encoded=app.jobs.store.encode_document(document,table='repositories',column='document',record_id=repo)
        session.execute('UPDATE axiom_runtime_repositories SET document=? WHERE id=?',(encoded,repo))
    try:app.jobs.submit('intake_evidence',repo,{'content_base64':'eA==','metadata':{}},actor=actor,idempotency_key='bypass')
    except RuntimeFault as error:answer={'code':error.code}
    else:raise AssertionError('terminal marker did not prevent anchor absence')
finally:app.close()
""",old=self.jobs['queued']['id'])
        self.assertIn('anchor_history_mismatch',answer['code'])

    def test_fresh_restore_retains_exact_ciphertext_files_and_original_event_prefixes(self):
        self.plan_update();captured=self.capture_update();verified=self.verify_update()
        self.assertEqual(verified['restore']['s1_digest'],captured['s1_digest'])
        self.assertEqual(verified['restore']['checkpoint_digest'],captured['checkpoint']['content_digest'])
        self.assertFalse(verified['admitted']);self.assertEqual(verified['phase'],'restore_verified')

    def test_actual_signed_a_b_c_repeat_real_c_execution_and_old_b_refusal(self):
        first=self.admit_update();second=self.repeat_to_c()
        self.assertEqual(second['pair']['source']['release_id'],first['pair']['target']['release_id']);self.assertNotEqual(second['pair']['source']['release_id'],second['pair']['target']['release_id'])
        self.assertTrue((self.c_root/'model/update-fixture-epoch.json').is_file());self.assertFalse((self.b_root/'model/update-fixture-epoch.json').exists())
        refused=self.child('b',"""
try:app=create_runtime(config)
except ValueError:answer={'refused':True}
else:
    app.close();raise AssertionError('old B initialized C state')
""")
        self.assertTrue(refused['refused'])
        linked=self.operation_on('c','reprepare',update_id=self.update_id,old_job_id=self.jobs['queued']['id'],idempotency_key='fresh-c')
        result=self.child('c',"""
app=create_runtime(config)
try:
    fresh=app.jobs.run_one(app.handlers);old=app.jobs.get(data['old']);events=app.jobs.events(old['id']);body,receipt=app.evidence.get(repo,fresh['result']['id'])
    answer={'fresh':fresh,'old':old,'events':events,'body':base64.b64encode(body).decode()}
finally:app.close()
""",old=self.jobs['queued']['id'])
        self.assertEqual(result['fresh']['id'],linked['new_job_id']);self.assertEqual(result['fresh']['state'],'succeeded')
        self.assertEqual(result['old']['payload'],self.jobs['queued']['payload']);self.assertEqual(result['events'][:len(self.jobs['events'])],self.jobs['events'])
        self.assertEqual(sum(e['kind']=='package_update_required' for e in result['events']),2);self.assertEqual(base64.b64decode(result['body']),b'actual retained input')

    def test_repeat_wrong_source_release_refused_without_new_gate(self):
        self.admit_update();self.prepare_c()
        result=self.child('c',"""
from lib.axiom_runtime import package_updates as updates
try:updates.plan(config,actor=actor,source_root=data['wrong'],target_root=data['c'],trust_registry=data['trust'],operation_key='wrong-source')
except RuntimeFault as error:answer={'code':error.code}
else:raise AssertionError('wrong source release accepted')
""",wrong=str(self.a_root),c=str(self.c_root),trust=str(self.trust))
        self.assertEqual(result['code'],'package_update_source_release_mismatch')

    def test_repeat_nonadmitted_predecessor_cannot_open_another_update(self):
        self.plan_update();self.prepare_c()
        result=self.child('c',"""
from lib.axiom_runtime import package_updates as updates
try:updates.plan(config,actor=actor,source_root=data['b'],target_root=data['c'],trust_registry=data['trust'],operation_key='too-early')
except RuntimeFault as error:answer={'code':error.code}
else:raise AssertionError('nonadmitted predecessor accepted')
""",b=str(self.b_root),c=str(self.c_root),trust=str(self.trust))
        self.assertEqual(result['code'],'package_update_source_not_admitted')

    def test_repeat_missing_ancestor_receipt_blocks_historical_capture_no_recreation(self):
        self.admit_update();self.prepare_c()
        plan=self.operation_on('c','plan',source_root=str(self.b_root),target_root=str(self.c_root),trust_registry=str(self.trust),operation_key='controlled-update-2');self.update_id=plan['update_id']
        result=self.child('c',"""
from lib.axiom_runtime import package_updates as updates
import hashlib
with updates._operator(config,actor,writable=True) as (app,lease):
    selected=updates._selected(app,data['update_id']);repo_id,intent,private=updates._intent(app,selected)
    missing=private['previous_anchor']['intent_reference']['id']
    directory=Path(config['state_root'])/'evidence'/'receipts'/hashlib.sha512(repo.encode()).hexdigest()
    (directory/(missing+'.receipt')).unlink()
try:updates.operate(config,'capture',actor=actor,**data['fields'])
except ValueError:answer={'refused':True,'missing_stays_missing':not (directory/(missing+'.receipt')).exists()}
else:raise AssertionError('missing ancestor silently recreated')
""",update_id=self.update_id,fields={'update_id':self.update_id,'destination':str(self.folder/'bad-c.checkpoint'),'encryption_key_base64':self.backup_key,
    'key_id':'update-test','private_key_path':str(self.private),'trust_registry':str(self.trust)})
        self.assertTrue(result['refused']);self.assertTrue(result['missing_stays_missing']);self.assertFalse((self.folder/'bad-c.checkpoint').exists())
