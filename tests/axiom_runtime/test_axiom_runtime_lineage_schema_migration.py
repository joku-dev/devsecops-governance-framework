"""Synthetic marked schema2 lineage, real signatures and explicit migration.

The compatibility producer uses the genuine six-table implementation from the
checkout's C base plus the lineage code under test. It is not a delivered old
package, and no existing schema3 database is relabelled as schema2. All source,
authority, keys and state below belong to disposable test fixtures.
"""
from copy import deepcopy
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from source_lineage_fixture import NativeLineageFixture, ROOT, OPA

SCHEMA2_BASE = '6e7ab9603d8b7a11e7e02ec5286fee8ae4b0a662'


DRIVER = r'''
import base64,hashlib,json,sys
from pathlib import Path
root=Path(sys.argv[1]);sys.path[:0]=[str(root/'scripts'),str(root/'services/control-center-api')]
from lib.axiom_runtime.bootstrap import load_config,create_runtime
from lib.axiom_runtime import streaming_snapshots as streams,recovery
from lib.axiom_runtime.crypto import TrustKey,KeyRegistry,CryptographySigner,canonical_bytes
from lib.axiom_runtime.assurance_proofs import migrate_state,migrate_history_state,validate_migration_graph
config=load_config(sys.argv[2]);request=json.loads(sys.argv[3]);operation=request['operation']
try:
 if operation in ('capture','restore'):
  key=TrustKey('marked2-test',Path(request['public']),'2020-01-01T00:00:00Z','2100-01-01T00:00:00Z')
  signer=CryptographySigner(KeyRegistry({'marked2-test':key}))
  kwargs={'deployment_id':'SYNTHETIC-marked2','runtime_revision':'a'*40,'snapshot_id':'marked2-test'}
  if operation=='capture':
   builder=streams.checkpoint_context if request['queue'] else streams.snapshot_context
   context=builder(config,**kwargs,signing_key_id='marked2-test')
   from lib.axiom_runtime.snapshot_closure import validate_closure
   capture=streams.backup_checkpoint if request['queue'] else streams.backup_runtime
   capture(config,Path(request['bundle']),**kwargs,encryption_key=base64.b64decode(request['key']),
    signer=signer,key_id='marked2-test',private_key_path=Path(request['private']),validate_closure=validate_closure)
   result={'context':context}
  else:
   from lib.axiom_runtime.snapshot_closure import validate_closure
   restore=streams.restore_checkpoint if request['queue'] else streams.restore_runtime
   result=restore(config,Path(request['bundle']),expected_context=request['context'],
    encryption_key=base64.b64decode(request['key']),verifier=signer,validate_closure=validate_closure)
 elif operation=='migrate':result=migrate_history_state(config,subject='operator')
 elif operation=='legacy_migrate':result=migrate_state(config,subject='operator')
 elif operation in ('inspect','validate_controlled_graph'):
  with recovery._operator(config,'operator',schema_version='existing') as (app,lease):
   version=app.jobs.store.schema_version
   with app.jobs.store.transaction(write=False) as session:
    names=('axiom_runtime_repositories','axiom_runtime_jobs','axiom_runtime_events','axiom_runtime_sessions','axiom_runtime_approvals')
    rows={name:[list(row) for row in session.execute('SELECT * FROM '+name+' ORDER BY 1,2').fetchall()] for name in names}
    hashes={name:hashlib.sha512(canonical_bytes(value)).hexdigest() for name,value in rows.items()}
    if operation=='validate_controlled_graph':
     from lib.axiom_runtime.snapshots import TABLES_V2
     allrows={name:[tuple(row) for row in session.execute('SELECT '+','.join(columns)+' FROM '+name).fetchall()] for name,columns in TABLES_V2.items()}
   if operation=='validate_controlled_graph':
    validate_migration_graph(config,lease,app.jobs.store,allrows)
    result={'validated':True,'schema_version':version,'rows':hashes}
   else:
    job=app.jobs.get(request['job_id'])
    from lib.axiom_runtime.source_lineage import validate_job
    validate_job(app,job)
    _,receipt=app.evidence.get(job['repository_id'],job['payload']['binding']['lineage']['manifest_reference'])
    result={'schema_version':version,'job':job,'rows':hashes,'lineage':receipt['metadata']['lineage']}
 elif operation=='child':
  with recovery._operator(config,'operator',schema_version='existing') as (app,lease):
   _,result=app.evidence.get(request['repository_id'],request['id'])
 else:raise AssertionError(operation)
 print(json.dumps({'result':result}))
except Exception as error:
 chain=[];current=error
 while current is not None:
  chain.append({'type':type(current).__name__,'message':str(current)})
  current=current.__context__
 print(json.dumps({'error_type':type(error).__name__,'error':getattr(error,'code',str(error)),'chain':chain}))
'''


class MarkedSchema2LineageMigrationTests(NativeLineageFixture):
    def native(self, operation, **kwargs):
        if not getattr(self, '_producer_ready', False):
            # Genuine old2 creator bodies/version stay unchanged. Current capture
            # imports the authentic schema3 SQL definition as DATA only; this
            # transparent mixed fixture is not a historical installed package.
            from lib.axiom_runtime import store as current_store
            schema3_sql = current_store.SCHEMA_V3
            self.assertIs(type(schema3_sql), tuple)
            self.assertTrue(all(type(statement) is str for statement in schema3_sql))
            self._schema3_bridge_sha256 = hashlib.sha256(json.dumps(schema3_sql,separators=(',',':')).encode()).hexdigest()
            # Keep the schema-2 writer and its worker transaction API together.
            # The current worker requires heartbeat_transactions(), absent in
            # that store. Restore and migration below run against current ROOT.
            for name in ('store.py', 'jobs.py', 'recovery.py', 'package_updates.py'):
                path='scripts/lib/axiom_runtime/'+name
                raw=subprocess.check_output(['git','-C',str(ROOT),'show',SCHEMA2_BASE+':'+path])
                if name=='jobs.py':
                    self._old_worker_sha256 = hashlib.sha256(raw).hexdigest()
                if name=='store.py':
                    self._old_creator_sha256 = hashlib.sha256(raw).hexdigest()
                    raw += ('\nSCHEMA_V2 = SCHEMA\nSCHEMA_V3 = ' + repr(schema3_sql) + '\n').encode()
                (self.f.root/path).write_bytes(raw)
            # Current capture supports multiple explicitly versioned layouts.
            # This synthetic producer serializes its genuine old six-table
            # inventory; its version-dispatched reader stays unchanged.
            snapshot=self.f.root/'scripts/lib/axiom_runtime/snapshots.py'
            snapshot.write_bytes(snapshot.read_bytes()+b'\nTABLES = TABLES_V2\n')
            config=json.loads(self.config.read_text())
            config['originals']={'deployment_id':'SYNTHETIC-marked2','key_id':'SYNTHETIC-marked2',
                'quota_bytes':1024**3,'max_original_bytes':32*1024**2}
            config['streaming_snapshot']={'max_bytes':64*1024**2,'max_files':10000,
                'max_rows_per_table':10000,'max_row_bytes':16*1024**2}
            self.config.write_text(json.dumps(config));self.config.chmod(0o600)
            subprocess.run(['git','init','-q',str(self.f.root)],check=True,capture_output=True)
            self._producer_ready=True
        return super().native(operation, **kwargs)

    def child(self, root, config, operation, **request):
        done=subprocess.run([sys.executable,'-B','-c',DRIVER,str(root),str(config),
            json.dumps({'operation':operation,**request})],cwd=root,env=self.env,
            capture_output=True,text=True,timeout=90)
        self.assertEqual(done.returncode,0,done.stdout+done.stderr)
        return json.loads(done.stdout)

    def packet(self, *, queue=False):
        self.apply(self.formal.signed(self.formal.packet()))
        self.modern=self.assess('fail')
        self.assertEqual(self.modern['payload']['binding']['lineage']['completeness'],'complete')
        if queue:self.native('queue',evidence_id=self.evidence_id)
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        key=MLDSA65PrivateKey.generate();self.private=self.f.proofs/'snapshot.private';self.public=self.f.proofs/'snapshot.public'
        self.private.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));self.private.chmod(0o600)
        self.public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo));self.public.chmod(0o600)
        request={'bundle':str(self.f.proofs/'marked2.axs'),'queue':queue,'key':base64.b64encode(os.urandom(32)).decode(),
                 'private':str(self.private),'public':str(self.public)}
        captured=self.child(self.f.root,self.config,'capture',**request)
        self.assertNotIn('error',captured,captured);context=captured['result']['context']
        import sqlite3
        from contextlib import closing
        from lib.axiom_runtime.snapshots import TABLES_V2, _check_database_layout
        config = json.loads(self.config.read_text())
        with closing(sqlite3.connect(Path(config['state_root'])/'runtime.sqlite3')) as actual:
            self.assertEqual(actual.execute('SELECT singleton,version FROM axiom_runtime_schema').fetchall(),[(1,2)])
            self.assertEqual({row[0] for row in actual.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'axiom_runtime_%'")},set(TABLES_V2))
            _check_database_layout(actual,'sqlite',2)
        print(json.dumps({'actual_old2_six_table_layout': True, 'old_creator_revision': SCHEMA2_BASE,
            'old_worker_sha256': self._old_worker_sha256,
            'old_creator_sha256': self._old_creator_sha256, 'data_only_current_schema3_bridge_sha256': self._schema3_bridge_sha256,
            'scope': 'current capture over genuine old2 SQL with modern SYN lineage; not an old delivered package'}),flush=True)
        self.assertEqual(hashlib.sha256((self.f.root/'scripts/lib/axiom_runtime/jobs.py').read_bytes()).hexdigest(),
                         self._old_worker_sha256)
        self.assertEqual(context['schema_version'],2)
        # This producer retains the genuine old six-table schema, but uses the
        # current capture code and therefore declares its exact reader features.
        from lib.axiom_runtime.snapshots import DEFAULT_CLOSURE_PROFILES
        self.assertEqual(context['required_closure_profiles'],list(DEFAULT_CLOSURE_PROFILES))
        return {**request,'context':context}

    def restore(self, packet, suffix):
        config=json.loads(self.config.read_text());config['state_root']=str(self.f.proofs/suffix)
        path=self.f.proofs/(suffix+'.json');path.write_text(json.dumps(config));path.chmod(0o600)
        answer=self.child(ROOT,path,'restore',**packet)
        return path,config,answer

    def tree(self, config):
        root=Path(config['state_root'])
        return {str(p.relative_to(root)):(p.stat().st_size,hashlib.sha512(p.read_bytes()).hexdigest())
                for p in root.rglob('*') if p.is_file()}

    def test_signed_marked2_restore_explicit_migration_preserves_history(self):
        packet=self.packet();path,config,restored=self.restore(packet,'terminal-restored')
        self.assertTrue(restored['result']['restored'])
        before=self.child(ROOT,path,'inspect',job_id=self.modern['id'])['result']
        self.assertEqual(before['schema_version'],2)
        intact=self.tree(config)
        refused=self.child(ROOT,path,'legacy_migrate')
        self.assertEqual(refused.get('error'),'assurance_proof_migration_target_controller_mismatch',refused)
        self.assertEqual(self.tree(config),intact)
        migrated=self.child(ROOT,path,'migrate');self.assertNotIn('error',migrated,migrated)
        self.assertEqual(migrated['result']['to_schema'],4)
        after=self.child(ROOT,path,'inspect',job_id=self.modern['id'])['result']
        self.assertEqual(after['schema_version'],4)
        self.assertEqual(after['rows'],before['rows']);self.assertEqual(after['job'],before['job'])

    def test_same_signed_payload_without_lineage_marker_refuses_before_target(self):
        packet=self.packet()
        from lib.axiom_runtime import streaming_snapshots as streams
        from lib.axiom_runtime.crypto import TrustKey,KeyRegistry,CryptographySigner,canonical_bytes
        from cryptography.hazmat.primitives.ciphers import Cipher,algorithms,modes
        import struct
        signer=CryptographySigner(KeyRegistry({'marked2-test':TrustKey('marked2-test',self.public,
            '2020-01-01T00:00:00Z','2100-01-01T00:00:00Z')}))
        key=base64.b64decode(packet['key'])
        with Path(packet['bundle']).open('rb') as source,tempfile.TemporaryFile() as plain:
            header=streams._header(source,packet['context'],signer,64*1024**2)
            streams._decrypt_bundle(source,header,key,plain,lambda:None);body=plain.read()
        context=deepcopy(packet['context']);context.pop('required_closure_profiles')
        changed={'profile':streams.PROFILE,'context':context,'stream_id':os.urandom(16).hex(),
                 'encryption':'AES-256-GCM','nonce':os.urandom(12).hex()}
        cipher=Cipher(algorithms.AES(streams._cipher_key(key,changed)),modes.GCM(bytes.fromhex(changed['nonce']))).encryptor()
        cipher.authenticate_additional_data(streams._aad(changed));sealed=cipher.update(body)+cipher.finalize()
        changed.update(tag=cipher.tag.hex(),size=len(body),content_sha512=hashlib.sha512(body).hexdigest(),
                       cipher_sha512=hashlib.sha512(sealed).hexdigest())
        changed['signature']=signer.sign(canonical_bytes(changed),streams.SIGNING_CONTEXT,
            key_id='marked2-test',private_key_path=self.private)
        encoded=canonical_bytes(changed);bundle=self.f.proofs/'unmarked2.axs'
        bundle.write_bytes(streams.MAGIC+struct.pack('>I',len(encoded))+encoded+sealed);bundle.chmod(0o600)
        path,config,refused=self.restore({**packet,'bundle':str(bundle),'context':context},'unmarked-refused')
        self.assertIn('lineage_closure_feature_required',refused.get('error',''),refused)
        self.assertFalse(Path(config['state_root']).exists())

    def test_missing_and_corrupt_declared_children_refuse_before_migration_changes(self):
        packet=self.packet()
        for fault in ('missing-child','missing-modern-edge','corrupt-modern-edge'):
            with self.subTest(fault=fault):
                path,config,restored=self.restore(packet,fault);self.assertTrue(restored['result']['restored'])
                current=self.child(ROOT,path,'inspect',job_id=self.modern['id'])['result']
                docs=current['lineage']['documents']
                selected=next(d for d in docs if ('derivation-approvals/' in d['path'])==(fault!='missing-child'))
                child=self.child(ROOT,path,'child',repository_id=self.modern['repository_id'],id=selected['id'])['result']
                root=Path(config['state_root'])/'evidence'
                if fault.startswith('missing'):
                    matches=list((root/'receipts').rglob(selected['id']+'.receipt'));self.assertEqual(len(matches),1);matches[0].unlink()
                else:
                    blob=root/'blobs'/(child['content_digest']['value']+'.blob');raw=blob.read_bytes();blob.write_bytes(raw[:-1]+bytes([raw[-1]^1]));blob.chmod(0o600)
                before=self.tree(config);answer=self.child(ROOT,path,'migrate')
                self.assertIn('error',answer)
                self.assertNotEqual(answer['error'],'assurance_proof_migration_target_controller_mismatch',answer)
                self.assertNotEqual(answer['error'],'assurance_proof_migration_successor_required',answer)
                self.assertEqual(self.tree(config),before)

    def test_marked2_queue_keeps_generic_refusal_and_full_controlled_validation(self):
        packet=self.packet(queue=True);path,config,restored=self.restore(packet,'queue-restored')
        self.assertTrue(restored['result']['restored']);before=self.tree(config)
        refused=self.child(ROOT,path,'migrate');self.assertEqual(refused.get('error'),'assurance_proof_migration_successor_required',refused)
        self.assertEqual(self.tree(config),before)
        # This is the exact full-closure port used by controlled preview; it is
        # not a claim that this synthetic development source is an installed A.
        validated=self.child(ROOT,path,'validate_controlled_graph')
        self.assertTrue(validated['result']['validated'],validated)
        self.assertEqual(validated['result']['schema_version'],2);self.assertEqual(self.tree(config),before)
