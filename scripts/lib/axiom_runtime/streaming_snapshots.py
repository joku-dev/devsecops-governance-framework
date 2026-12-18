"""Complete bounded streaming runtime snapshots; fresh-destination recovery only.

A small ML-DSA-signed manifest binds an entire AES-256-GCM stream. DB rows and
original ciphertext files are framed, not collected as Base64/whole-state JSON.
Signature, expected authority/context, complete tag and reference closure are
validated privately before creating the destination. Historical results are
retained without re-running current policy. Sessions are excluded.
"""
from __future__ import annotations

from contextlib import ExitStack, closing, contextmanager, nullcontext
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import struct
import tempfile
import threading
from types import SimpleNamespace
import uuid

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from . import recovery
from .backups import BackupError
from .crypto import canonical_bytes
from .contracts import repository_identity
from .originals import OriginalStore, CHUNK_BYTES, _names
from . import snapshots as legacy
from .store import SCHEMA, SCHEMA_VERSION, BaseStore, Session
from .jobs import RuntimeJobs
from .evidence import EvidenceStore

PROFILE='axiom-runtime-snapshot-stream-v1'
MAGIC=b'AXSS1\x00\r\n'
SIGNING_CONTEXT={'purpose':'axiom-streaming-snapshot-manifest','profile':PROFILE}
QUEUE_MAGIC=b'AXQC1\x00\r\n'
QUEUE_SIGNING_CONTEXT={'purpose':'axiom-queue-checkpoint-manifest','profile':recovery.PROFILE}
UPDATE_PROFILE='axiom-runtime-package-update-checkpoint-v1'
UPDATE_MAGIC=b'AXUP1\x00\r\n'
UPDATE_SIGNING_CONTEXT={'purpose':'axiom-package-update-checkpoint-manifest','profile':UPDATE_PROFILE}
_PENDING=re.compile(r'originals/staging/(?:[a-f0-9]{32}\.(?:data|reserve|stage|publication)|\.[a-f0-9]{32}\.(?:stage|publication|reserve)\.[a-f0-9]{32}\.tmp)')
MAX_HEADER_BYTES=256*1024
MAX_PAYLOAD_BYTES=64*1024**3-32
_EVIDENCE=re.compile(r'evidence/(?:blobs/[a-f0-9]{128}\.blob|receipts/[a-f0-9]{128}/[a-f0-9]{32}\.receipt)')
_ORIGINAL=re.compile(r'originals/(?:objects/[a-f0-9]{32}\.blob|receipts/[a-f0-9]{128}/[a-f0-9]{32}\.receipt)')


def _error(code):raise BackupError('stream_snapshot_'+code)


def _encoded(value):
    try:return json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
    except (ValueError,TypeError,UnicodeError,RecursionError):_error('json_invalid')


def _json(raw):
    def pairs(items):
        value={}
        for key,child in items:
            if key in value:_error('duplicate_key')
            value[key]=child
        return value
    try:
        value=json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _:_error('nonfinite_json'))
        if _encoded(value)!=raw:_error('noncanonical_record')
        return value
    except (ValueError,TypeError,UnicodeError,RecursionError):_error('json_invalid')


def _limits(config):
    limits={'max_files':100000,'max_rows_per_table':1000000,'max_row_bytes':64*1024*1024,
            **config.get('streaming_snapshot',{})}
    if (set(limits)!={'max_bytes','max_files','max_rows_per_table','max_row_bytes'}
            or any(type(value) is not int or value<1 for value in limits.values())
            or limits['max_bytes']>MAX_PAYLOAD_BYTES or limits['max_files']>1000000
            or limits['max_rows_per_table']>10000000 or limits['max_row_bytes']>128*1024*1024):
        _error('budget_invalid')
    return limits


def _original_options(config):
    value=config.get('originals')
    if (type(value) is not dict or set(value)-{'quota_bytes','max_original_bytes','deployment_id','key_id'}
            or not {'quota_bytes','max_original_bytes','deployment_id','key_id'}<=value.keys()):_error('original_configuration_required')
    return value


def snapshot_context(config,*,deployment_id,runtime_revision,snapshot_id,signing_key_id,schema_version=SCHEMA_VERSION,
                     closure_profiles=legacy.DEFAULT_CLOSURE_PROFILES):
    original=_original_options(config)
    return {**legacy.snapshot_context(config,deployment_id=deployment_id,runtime_revision=runtime_revision,
                snapshot_id=snapshot_id,signing_key_id=signing_key_id,schema_version=schema_version,closure_profiles=closure_profiles),
            'profile':PROFILE,'schema_digest':legacy.schema_for(schema_version)[2],
            'original_profile':'axiom-original-stream-v1',
            'original_deployment_id':original['deployment_id'],'original_key_id':original['key_id']}


def _checkpoint_target_context(config, *, deployment_id, runtime_revision, snapshot_id, signing_key_id, source_identity, state_digest,schema_version=SCHEMA_VERSION,package_binding=None,
                               closure_profiles=legacy.DEFAULT_CLOSURE_PROFILES):
    value=snapshot_context(config,deployment_id=deployment_id,runtime_revision=runtime_revision,
        snapshot_id=snapshot_id,signing_key_id=signing_key_id,schema_version=schema_version,closure_profiles=closure_profiles)
    value.update(profile=recovery.PROFILE,job_policy='preserve_pending_gated',
        package_binding=recovery.package_binding() if package_binding is None else package_binding,source_binding=source_identity,source_state_digest=state_digest,original_options=_original_options(config))
    return value


def checkpoint_context(config, *, deployment_id, runtime_revision, snapshot_id, signing_key_id):
    root=Path(config['state_root'])
    if not root.is_dir() or root.is_symlink():_error('source_root_required')
    with legacy.RuntimeLease(root,exclusive=True,database=config['database']) as lease:
        identity=recovery.source_binding(config,lease)
        state_digest=source_state_digest(config,lease)
        return _checkpoint_target_context(config,deployment_id=deployment_id,runtime_revision=runtime_revision,
            snapshot_id=snapshot_id,signing_key_id=signing_key_id,source_identity=identity,state_digest=state_digest)


def source_state_digest(config, lease, *, update=False):
    class DigestWriter:
        def __init__(self):self.hash=hashlib.sha512();self.size=0
        def write(self,raw):
            self.size+=len(raw)
            if self.size>_limits(config)['max_bytes']:_error('byte_limit')
            self.hash.update(raw)
        def frame(self,header):
            raw=_encoded(header);self.write(struct.pack('>I',len(raw)));self.write(raw)
    writer=DigestWriter()
    _capture_payload(config,lease,writer,_limits(config),None,lease.assert_current,True,update=update)
    return writer.hash.hexdigest()



def _cipher_key(key,header):
    if type(key) is not bytes or len(key)!=32:_error('aes256_key_required')
    return HKDF(algorithm=hashes.SHA512(),length=32,salt=bytes.fromhex(header['stream_id']),
        info=canonical_bytes([header['profile'],'snapshot.payload',header['context']])).derive(key)


def _aad(header):
    return canonical_bytes({key:header[key] for key in ('profile','context','stream_id','encryption','nonce')})


def _rows(connection,table,limits,driver,queue=False,*,schema_version=SCHEMA_VERSION):
    columns=legacy.schema_for(schema_version)[1][table]
    query='SELECT '+','.join(columns)+' FROM '+table+' ORDER BY '+','.join(columns[:2] if table=='axiom_runtime_events' else columns[:1])
    cursor=connection.cursor(name='snapshot_'+uuid.uuid4().hex) if driver=='postgresql' else connection.cursor()
    try:
        cursor.execute(query);count=0
        while True:
            row=cursor.fetchone()
            if row is None:break
            count+=1
            if count>limits['max_rows_per_table']:_error('row_limit')
            if not queue and table=='axiom_runtime_jobs' and row[columns.index('state')] not in legacy.TERMINAL:_error('active_jobs_present')
            raw=_encoded(list(row))
            if len(raw)>limits['max_row_bytes']:_error('row_byte_limit')
            yield raw
    finally:cursor.close()


def _files(root_fd,limits,queue=False):
    count=0
    def walk(fd,prefix):
        nonlocal count
        for name in sorted(_names(fd,limits['max_files'])):
            info=os.stat(name,dir_fd=fd,follow_symlinks=False)
            if name in ('.quota.lock','.write.lock'):
                legacy._private(info)
                if info.st_size!=0:_error('lock_invalid')
                continue
            relative=prefix+'/'+name
            if __import__('stat').S_ISDIR(info.st_mode):
                legacy._private(info,directory=True)
                allowed=(relative in ('evidence/blobs','evidence/receipts','originals/objects','originals/receipts','originals/staging')
                    or re.fullmatch(r'(?:evidence|originals)/receipts/[a-f0-9]{128}',relative))
                if not allowed:_error('directory_invalid')
                child=os.open(name,OriginalStore._dirflags(),dir_fd=fd)
                try:
                    if not queue and relative=='originals/staging' and os.listdir(child):_error('unfinished_imports_present')
                    yield from walk(child,relative)
                finally:os.close(child)
            else:
                legacy._private(info)
                if not (_EVIDENCE.fullmatch(relative) or _ORIGINAL.fullmatch(relative) or queue and _PENDING.fullmatch(relative)):_error('file_path_invalid')
                count+=1
                if count>limits['max_files']:_error('file_count_limit')
                rawfd=os.open(name,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0),dir_fd=fd)
                with os.fdopen(rawfd,'rb') as stream:
                    opened=os.fstat(stream.fileno());legacy._private(opened)
                    if (opened.st_dev,opened.st_ino)!=(info.st_dev,info.st_ino):_error('file_replaced')
                    yield relative,stream,opened
                    after=os.fstat(stream.fileno())
                    actual=os.stat(name,dir_fd=fd,follow_symlinks=False)
                    if ((after.st_size,after.st_mtime_ns,after.st_ctime_ns)!=(opened.st_size,opened.st_mtime_ns,opened.st_ctime_ns)
                            or (actual.st_dev,actual.st_ino)!=(opened.st_dev,opened.st_ino)):_error('file_changed')
    for folder in ('evidence','originals'):
        fd=os.open(folder,OriginalStore._dirflags(),dir_fd=root_fd)
        try:legacy._private(os.fstat(fd),directory=True);yield from walk(fd,folder)
        finally:os.close(fd)


class _Writer:
    def __init__(self,stream,encryptor,limit,check):
        self.stream,self.encryptor,self.limit,self.check=stream,encryptor,limit,check
        self.size=0;self.plainhash=hashlib.sha512();self.cipherhash=hashlib.sha512()
    def write(self,raw):
        self.check();self.size+=len(raw)
        if self.size>self.limit:_error('byte_limit')
        self.plainhash.update(raw);sealed=self.encryptor.update(raw);self.cipherhash.update(sealed);self.stream.write(sealed)
    def frame(self,header):
        raw=_encoded(header)
        if len(raw)>MAX_HEADER_BYTES:_error('frame_header_limit')
        self.write(struct.pack('>I',len(raw)));self.write(raw)


def _read_exact(stream,size):
    raw=stream.read(size)
    if len(raw)!=size:_error('truncated')
    return raw


def _copy(source,target,check,*,maximum=None):
    total=0;digest=hashlib.sha512()
    while True:
        check();raw=source.read(CHUNK_BYTES)
        if not raw:break
        total+=len(raw)
        if maximum is not None and total>maximum:_error('byte_limit')
        target.write(raw);digest.update(raw)
    return total,digest.hexdigest()


class _ReadOnlyValidationStore(BaseStore):
    dialect='sqlite'

    def __init__(self,path,key,version=SCHEMA_VERSION):
        self.path=path.as_uri()+'?mode=ro&immutable=1'
        self.schema_version=version
        self._configure_codec(key)

    @contextmanager
    def transaction(self,*,write=True):
        if write:_error('validation_readonly')
        connection=sqlite3.connect(self.path,uri=True,isolation_level=None)
        connection.row_factory=sqlite3.Row
        try:
            connection.execute('PRAGMA query_only=ON');connection.execute('BEGIN')
            yield Session(connection,'sqlite')
        finally:connection.close()

    def close(self):pass


_stage = threading.local()


def _stage_fingerprint(folder, limits, check):
    """Detect local replacement or edits. The closure checks authenticate content."""
    stamp = hashlib.sha512()
    root = os.open(folder, OriginalStore._dirflags())
    try:
        def add(name, info):
            check()
            legacy._private(info)
            stamp.update(_encoded([name, info.st_dev, info.st_ino, info.st_size,
                                   info.st_mtime_ns, info.st_ctime_ns]))

        legacy._private(os.fstat(root), directory=True)
        add('runtime.sqlite3', os.stat('runtime.sqlite3', dir_fd=root, follow_symlinks=False))
        for name, _, info in _files(root, limits):
            add(name, info)
        return stamp.digest()
    finally:
        os.close(root)


@contextmanager
def _checked_history(application, folder, limits, check):
    """Share one completed history walk only inside this private schema-4 stage."""
    from .assurance_history import validate_store_snapshot
    from .assurance_history_jobs import validate_entry_children
    before = _stage_fingerprint(folder, limits, check)
    memo = {}
    view = validate_store_snapshot(application, check=check, closure_memo=memo,
        validate_children=lambda entry, memo, callback: validate_entry_children(application, entry, memo, callback))
    previous = getattr(_stage, 'history', None)
    _stage.history = (application, application.jobs.store, view, memo)
    try:
        yield
    finally:
        _stage.history = previous
    if before != _stage_fingerprint(folder, limits, check):
        _error('validation_stage_changed')


def _staged_history(application):
    binding = getattr(_stage, 'history', None)
    if (binding is not None and binding[0] is application and binding[1] is application.jobs.store
            and type(binding[1]) is _ReadOnlyValidationStore):
        return binding[2:]
    return None


def _validate_graph(config,folder,validate_closure=None,check=lambda:None,queue=False,context=None,*,_migration=False):
    version=context.get('schema_version',SCHEMA_VERSION) if context else SCHEMA_VERSION
    _,tables,_=legacy.schema_for(version)
    key=base64.b64decode(config['evidence_key_base64'],validate=True)
    dbkey=HKDF(algorithm=hashes.SHA512(),length=32,salt=None,info=b'axiom-runtime/database/v1').derive(key)
    # Admission is read-only and precedes any runtime codec composition. Never
    # let startup migration repair a missing serialized schema row or table.
    raw=sqlite3.connect((folder/'runtime.sqlite3').as_uri()+'?mode=ro&immutable=1',uri=True)
    try:
        legacy._check_database_layout(raw,'sqlite',version)
        if raw.execute('SELECT singleton,version FROM axiom_runtime_schema').fetchall()!=[(1,version)]:_error('schema_mismatch')
        if raw.execute('SELECT 1 FROM axiom_runtime_sessions LIMIT 1').fetchone():_error('sessions_present')
        if raw.execute('PRAGMA quick_check').fetchall()!=[('ok',)] or raw.execute('PRAGMA foreign_key_check').fetchone():_error('database_integrity_failed')
    finally:raw.close()
    store=_ReadOnlyValidationStore(folder/'runtime.sqlite3',dbkey,version)
    records=EvidenceStore(folder/'evidence',key,create=False)
    originals=OriginalStore(folder/'originals',key,create=False,**_original_options(config))
    application=SimpleNamespace(jobs=RuntimeJobs(store),evidence=records,originals=originals)
    try:
        from .package_updates import validate_snapshot as validate_update_snapshot
        validate_update_snapshot(application,check=check)
        expected=sorted(repository_identity(repo)[0] for repo in config['repositories'])
        if sorted(repo['id'] for repo in application.jobs.repositories())!=expected:_error('repository_mismatch')
        raw=sqlite3.connect((folder/'runtime.sqlite3').as_uri()+'?mode=ro&immutable=1',uri=True)
        with closing(raw), ExitStack() as history_scope:
            legacy._check_database_layout(raw,'sqlite',version)
            if raw.execute('SELECT singleton,version FROM axiom_runtime_schema').fetchall()!=[(1,version)]:_error('schema_mismatch')
            if raw.execute('SELECT 1 FROM axiom_runtime_sessions LIMIT 1').fetchone():_error('sessions_present')
            for row in raw.execute('SELECT id,identity,document FROM axiom_runtime_repositories'):
                identity=store.decode_document(row[1],table='repositories',column='identity',record_id=row[0])
                document=store.decode_document(row[2],table='repositories',column='document',record_id=row[0])
                if repository_identity(document)[1]!=identity:_error('repository_mismatch')
                selected=recovery.anchor(document)
                if context and context.get('profile')==UPDATE_PROFILE and (selected is None or selected.get('profile')!='axiom-runtime-package-update-v1'):_error('update_anchor_required')
                if not queue and selected is not None:_error('queue_checkpoint_profile_required')
                if selected is not None and selected.get('profile')=='axiom-runtime-package-update-v1':
                    if _migration: continue
                    if not context or context.get('profile')!=UPDATE_PROFILE:_error('package_update_checkpoint_profile_required')
                    if (selected['phase']!='blocked' or selected['update_id']!=context['update_id'] or selected['intent_reference']!=context['intent_reference']
                            or selected['record']['s0_digest']!=context['s0_digest'] or selected['record']['pair']!=context['pair']
                            or selected['target_binding']!=context['package_binding'] or selected['record']['deployment_identity']!=context['source_binding']):_error('update_anchor_context_mismatch')
            objects=set()
            for repo in expected:
                check()
                for receipt in records.list(repo):
                    legacy.require_closure_features(context,metadata=receipt['metadata'])
                    records.get(repo,receipt['id'])
                for identifier in originals.receipt_ids(repo):
                    check();receipt=originals.verify_closure(repo,identifier,check=check);objects.add(receipt['object_id']+'.blob')
            if queue:
                pending=originals.checkpoint_inventory(expected,check=check)
                objects.update(pending['pending_objects'])
            actual=set(os.listdir(folder/'originals'/'objects'))
            if actual!=objects:_error('orphan_original_object')
            # Even a v1 content blob without a current receipt must retain its
            # filename digest and full AEAD validity; do not silently omit it.
            blobs=records._storage('blobs')
            try:
                for name in _names(blobs):
                    if name=='.write.lock':continue
                    if not re.fullmatch(r'[a-f0-9]{128}\.blob',name):_error('evidence_blob_invalid')
                    raw_blob=records._read(blobs,name,records.max_bytes+32)
                    content=records._decrypt(raw_blob,('AXIOM-BLOB-v1:sha512:'+name[:-5]).encode())
                    if hashlib.sha512(content).hexdigest()!=name[:-5]:_error('evidence_blob_digest_mismatch')
            finally:os.close(blobs)
            for storage in ('evidence','originals'):
                allowed={hashlib.sha512(repo.encode()).hexdigest() for repo in expected}
                if set(os.listdir(folder/storage/'receipts'))-allowed:_error('repository_mismatch')
            from .snapshot_closure import validate_closure as default_closure
            # This existence query only selects the optimization. With no
            # matching row, every reader and the final sweep still run.
            if (version == 4 and not queue and not _migration and validate_closure is default_closure
                    and raw.execute('SELECT 1 FROM axiom_runtime_assurance_history_entries LIMIT 1').fetchone()):
                history_scope.enter_context(_checked_history(application, folder, _limits(config), check))
            for row in raw.execute('SELECT id FROM axiom_runtime_jobs ORDER BY id'):
                check();job=application.jobs.get(row[0]);application.jobs.events(row[0])
                legacy.require_closure_features(context, job=job)
                if job['kind'] == 'capture_assurance_history' and version != 4:_error('assurance_history_schema_version')
                if not queue and job['state'] not in legacy.TERMINAL:_error('active_jobs_present')
                repo=job['repository_id'];kind=job['kind'];request=job['payload'];result=job['result'];native_checked=False
                if queue and kind=='import_original' and job['state'] not in legacy.TERMINAL:
                    from .original_jobs import prepare
                    stored=raw.execute('SELECT idempotency_key FROM axiom_runtime_jobs WHERE id=?',(job['id'],)).fetchone()
                    prepare(application,repo,request,actor=job['actor'],idempotency_key=stored[0])
                if kind in ('intake_source','compare_sources','record_source_review'):
                    legacy.require_closure_features(context, job=job)
                    from .source_jobs import validate_snapshot
                    validate_snapshot(application,job)
                elif kind=='verify_evidence':
                    from .evidence_assurance_jobs import validate_snapshot
                    validate_snapshot(application,job)
                elif kind in ('evaluate','assess_evidence'):
                    records.get(repo,request['evidence_id'])
                    if kind == 'assess_evidence':
                        from .source_lineage import validate_job
                        legacy.require_closure_features(context,job=job)
                        validate_job(application,job,check=check)
                        native_checked=True
                elif kind in ('prepare_proposal','apply_proposal'):
                    parent=application.jobs.get(request['evaluation_job_id' if kind=='prepare_proposal' else 'proposal_job_id'])
                    if parent['repository_id']!=repo:_error('parent_job_mismatch')
                    from .snapshot_closure import validate_native_report
                    native_checked=validate_native_report(application,job)
                elif kind=='intake_native_result':
                    from .native_result_intake import validate_snapshot
                    validate_snapshot(application,job,check=check);native_checked=True
                elif kind=='verify_assurance_proof':
                    if version not in (3, 4):_error('assurance_proof_schema_version')
                    from .assurance_proofs import validate_snapshot
                    validate_snapshot(application,job,check=check);native_checked=True
                elif kind=='intake_evidence' and job['state']=='succeeded':records.get(repo,result['id'])
                elif kind=='collect_ci' and job['state']=='succeeded':
                    records.get(repo,result['archive_evidence_id'])
                    for member in result['members']:
                        _,receipt=records.get(repo,member['evidence_id'])
                        if receipt['metadata'].get('archive_evidence_id')!=result['archive_evidence_id'] or receipt['metadata'].get('member')!=member['name']:_error('member_reference_mismatch')
                elif kind not in ('intake_evidence','collect_ci','inspect_ci','catalog_ci') and validate_closure is None:_error('job_closure_adapter_required')
                if validate_closure is not None:
                    # The built-in native path is mandatory even without a
                    # callback. Do not reread large parents twice for the same
                    # default adapter; custom operator callbacks still run.
                    if not native_checked or validate_closure is not default_closure:
                        validate_closure(application,job)
            history_scope.close()
            if version in (3, 4):
                from .assurance_proofs import validate_store_snapshot
                validate_store_snapshot(application,check=check)
            # Always sweep the complete graph again independently, including
            # interrupted publications, before admitting the staged state.
            if version == 4:
                from .assurance_history import validate_store_snapshot as validate_history
                from .assurance_history_jobs import validate_entry_children
                validate_history(application, check=check,
                    validate_children=lambda entry, memo, callback: validate_entry_children(application, entry, memo, callback))
    finally:originals.close();records.close();store.close()


def _parse_payload(source,config,folder,limits,validate_closure,check,queue=False,context=None):
    version=context.get('schema_version',SCHEMA_VERSION) if context else SCHEMA_VERSION
    schema,tables,_=legacy.schema_for(version)
    db=folder/'runtime.sqlite3';connection=sqlite3.connect(db)
    total=0;seen=set();rows={table:0 for table in tables};files=0
    for folder_name in ('evidence','evidence/blobs','evidence/receipts','originals','originals/objects','originals/receipts','originals/staging'):(folder/folder_name).mkdir(mode=0o700,parents=True,exist_ok=True)
    try:
        connection.execute('PRAGMA foreign_keys=ON')
        for statement in schema:connection.execute(statement)
        while True:
            check();length=struct.unpack('>I',_read_exact(source,4))[0]
            if not 1<=length<=MAX_HEADER_BYTES:_error('frame_header_limit')
            header=_json(_read_exact(source,length));kind=header.get('kind')
            if kind=='end':
                if set(header)!={'kind','rows','files'} or header['rows']!=rows or header['files']!=files or source.read(1):_error('end_manifest_invalid')
                break
            if kind=='row':
                if set(header)!={'kind','table','size'} or header['table'] not in tables or header['table']=='axiom_runtime_sessions':_error('table_invalid')
                size=header['size'];table=header['table']
                if type(size) is not int or not 1<=size<=limits['max_row_bytes']:_error('row_byte_limit')
                total+=size;rows[table]+=1
                if rows[table]>limits['max_rows_per_table'] or total>limits['max_bytes']:_error('row_limit')
                row=_json(_read_exact(source,size));columns=tables[table]
                if type(row) is not list or len(row)!=len(columns) or any(type(v) not in (str,int,float,type(None)) for v in row):_error('row_invalid')
                connection.execute('INSERT INTO '+table+'('+','.join(columns)+') VALUES ('+','.join('?' for _ in columns)+')',row)
            elif kind=='file':
                if set(header)!={'kind','path','size'} or type(header['path']) is not str or not (_EVIDENCE.fullmatch(header['path']) or _ORIGINAL.fullmatch(header['path']) or queue and _PENDING.fullmatch(header['path'])) or header['path'] in seen:_error('file_manifest_invalid')
                name=header['path'];seen.add(name);size=header['size'];files+=1
                if type(size) is not int or size<0 or files>limits['max_files'] or total+size>limits['max_bytes']:_error('file_byte_limit')
                total+=size;parts=name.split('/');rootfd=os.open(folder,OriginalStore._dirflags())
                try:
                    with legacy._child_directory(rootfd,parts[:-1]) as directory:
                        fd=os.open(parts[-1],os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600,dir_fd=directory)
                        with os.fdopen(fd,'wb') as output:
                            remaining=size;digest=hashlib.sha512()
                            while remaining:
                                check();chunk=_read_exact(source,min(CHUNK_BYTES,remaining));remaining-=len(chunk);digest.update(chunk);output.write(chunk)
                            output.flush();os.fsync(output.fileno())
                            if _read_exact(source,64)!=digest.digest():_error('file_digest_mismatch')
                finally:os.close(rootfd)
            else:_error('frame_kind_invalid')
        connection.commit()
        if connection.execute('PRAGMA quick_check').fetchall()!=[('ok',)] or connection.execute('PRAGMA foreign_key_check').fetchone():_error('database_integrity_failed')
    finally:connection.close()
    db.chmod(0o600);_validate_graph(config,folder,validate_closure,check,queue,context)
    return {'files':files,'jobs':rows['axiom_runtime_jobs']}


def _capture_payload(config,lease,output,limits,validate_closure,check,queue=False,*,update=False):
    counts={table:0 for table in legacy.TABLES};count=0
    with legacy._source_database(config,lease) as (connection,_):
        if queue and connection.execute('SELECT COUNT(*) FROM axiom_runtime_jobs').fetchone()[0]>recovery.MAX_JOBS:_error('queue_job_inventory_limit')
        if queue and not update and connection.execute("SELECT COUNT(*) FROM axiom_runtime_jobs WHERE kind='intake_native_result' AND state NOT IN ('succeeded','failed','cancelled','outcome_unknown')").fetchone()[0]:
            _error('native_manual_pending_checkpoint_unsupported')
        for table in legacy.TABLES:
            if table=='axiom_runtime_sessions':continue
            for raw in _rows(connection,table,limits,config['database']['driver'],queue):
                check();output.frame({'kind':'row','table':table,'size':len(raw)});output.write(raw);counts[table]+=1
        for name,stream,info in _files(lease.root_fd,limits,queue):
            check();output.frame({'kind':'file','path':name,'size':info.st_size});remaining=info.st_size;digest=hashlib.sha512()
            while remaining:
                check();chunk=stream.read(min(CHUNK_BYTES,remaining))
                if not chunk:_error('file_truncated')
                remaining-=len(chunk);digest.update(chunk);output.write(chunk)
            if stream.read(1):_error('file_changed')
            output.write(digest.digest());count+=1
        output.frame({'kind':'end','rows':counts,'files':count});check()
    return counts,count


def _open_bundle(bundle):
    path=Path(bundle)
    if not path.is_absolute():_error('absolute_bundle_path_required')
    fd=os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0))
    stream=os.fdopen(fd,'rb');legacy._private(os.fstat(fd));return stream


def _header(source,expected,verifier,limit,queue=False,*,update=False):
    magic=UPDATE_MAGIC if update else QUEUE_MAGIC if queue else MAGIC
    if _read_exact(source,len(magic))!=magic:_error('format_invalid')
    length=struct.unpack('>I',_read_exact(source,4))[0]
    if not 1<=length<=MAX_HEADER_BYTES:_error('header_limit')
    header=_json(_read_exact(source,length))
    fields={'profile','context','stream_id','encryption','nonce','tag','size','content_sha512','cipher_sha512','signature'}
    if type(header) is not dict or set(header)!=fields or header['profile']!=(UPDATE_PROFILE if update else recovery.PROFILE if queue else PROFILE) or header['encryption']!='AES-256-GCM':_error('manifest_invalid')
    if (type(header['size']) is not int or not 0<=header['size']<=limit
            or any(type(header[k]) is not str or not re.fullmatch('[a-f0-9]{'+str(n)+'}',header[k]) for k,n in [('stream_id',32),('nonce',24),('tag',32),('content_sha512',128),('cipher_sha512',128)])):_error('manifest_invalid')
    unsigned={key:value for key,value in header.items() if key!='signature'}
    verified=verifier.verify(canonical_bytes(unsigned),UPDATE_SIGNING_CONTEXT if update else QUEUE_SIGNING_CONTEXT if queue else SIGNING_CONTEXT,header['signature'])
    signer=expected['signing_key_id']
    if (canonical_bytes(header['context'])!=canonical_bytes(expected) or type(header['signature']) is not dict or header['signature'].get('key_id')!=signer
            or type(verified) is not dict or verified.get('signature')!='verified' or verified.get('key_id')!=signer):_error('signer_or_context_mismatch')
    if os.fstat(source.fileno()).st_size-source.tell()!=header['size']:_error('cipher_size_mismatch')
    if queue and header['content_sha512']!=expected['source_state_digest']:_error('source_state_binding_mismatch')
    return header


def _decrypt_bundle(source,header,key,output,check):
    cipher=Cipher(algorithms.AES(_cipher_key(key,header)),modes.GCM(bytes.fromhex(header['nonce']),bytes.fromhex(header['tag']))).decryptor()
    cipher.authenticate_additional_data(_aad(header));remaining=header['size'];plainhash=hashlib.sha512();cipherhash=hashlib.sha512()
    try:
        while remaining:
            check();raw=_read_exact(source,min(CHUNK_BYTES,remaining));remaining-=len(raw);cipherhash.update(raw)
            plain=cipher.update(raw);plainhash.update(plain);output.write(plain)
        tail=cipher.finalize();plainhash.update(tail);output.write(tail)
    except InvalidTag:_error('authentication_failed')
    if source.read(1) or cipherhash.hexdigest()!=header['cipher_sha512'] or plainhash.hexdigest()!=header['content_sha512']:_error('payload_digest_mismatch')
    output.flush();output.seek(0)


def backup_runtime(config,destination,*,deployment_id,runtime_revision,snapshot_id,encryption_key,signer,key_id,private_key_path,validate_closure=None,_queue=False,_update_context=None,_lease=None):
    update=_update_context is not None
    queue=_queue or update
    limits=_limits(config);context=_update_context if update else (checkpoint_context if queue else snapshot_context)(config,deployment_id=deployment_id,runtime_revision=runtime_revision,snapshot_id=snapshot_id,signing_key_id=key_id)
    if update:validate_update_context(config,context)
    if _lease is not None and not update:_error('existing_lease_update_only')
    if encryption_key==base64.b64decode(config['evidence_key_base64'],validate=True):_error('separate_backup_key_required')
    destination=Path(destination)
    if not destination.is_absolute() or destination.parent.is_symlink():_error('private_destination_required')
    parent=os.open(destination.parent,OriginalStore._dirflags());legacy._private(os.fstat(parent),directory=True)
    temporary='.'+uuid.uuid4().hex+'.snapshot';published=False
    try:
        with (nullcontext(_lease) if _lease is not None else legacy.RuntimeLease(config['state_root'],exclusive=True,database=config['database'])) as lease:
            if update:
                configured_root=Path(config['state_root'])
                if (not isinstance(lease,legacy.RuntimeLease) or lease.exclusive is not True or not configured_root.is_absolute()
                        or configured_root.is_symlink() or Path(lease.root)!=configured_root.resolve(strict=True)):_error('exclusive_update_lease_required')
                lease.assert_current()
            allowed={legacy.LEASE_NAME,'evidence','originals'}|({'runtime.sqlite3','runtime.sqlite3-wal','runtime.sqlite3-shm'} if config['database']['driver']=='sqlite' else set())
            if set(os.listdir(lease.root_fd))-allowed:_error('unexpected_state_entry')
            header={'profile':UPDATE_PROFILE if update else recovery.PROFILE if queue else PROFILE,'context':context,'stream_id':uuid.uuid4().hex,'encryption':'AES-256-GCM','nonce':os.urandom(12).hex()}
            encryptor=Cipher(algorithms.AES(_cipher_key(encryption_key,header)),modes.GCM(bytes.fromhex(header['nonce']))).encryptor();encryptor.authenticate_additional_data(_aad(header))
            with tempfile.TemporaryFile() as sealed:
                writer=_Writer(sealed,encryptor,limits['max_bytes'],lease.assert_current)
                rows,files=_capture_payload(config,lease,writer,limits,validate_closure,lease.assert_current,queue,update=update)
                tail=encryptor.finalize();sealed.write(tail);writer.cipherhash.update(tail)
                header.update(tag=encryptor.tag.hex(),size=writer.size,content_sha512=writer.plainhash.hexdigest(),cipher_sha512=writer.cipherhash.hexdigest())
                # Independently validate the exact serialized capture before signing.
                sealed.seek(0)
                with tempfile.TemporaryDirectory(prefix='axiom-stream-capture-') as scratch, tempfile.TemporaryFile() as plain:
                    _decrypt_bundle(sealed,header,encryption_key,plain,lease.assert_current)
                    _parse_payload(plain,config,Path(scratch),limits,validate_closure,lease.assert_current,queue,context)
                if queue:
                    recovery.assert_package(context['package_binding'])
                    if recovery.source_binding(config,lease)!=context['source_binding']:_error('source_identity_changed')
                    if header['content_sha512']!=context['source_state_digest']:_error('source_changed_since_checkpoint')
                header['signature']=signer.sign(canonical_bytes(header),UPDATE_SIGNING_CONTEXT if update else QUEUE_SIGNING_CONTEXT if queue else SIGNING_CONTEXT,key_id=key_id,private_key_path=private_key_path)
                if header['signature'].get('key_id')!=key_id:_error('signer_mismatch')
                verified=signer.verify(canonical_bytes({k:v for k,v in header.items() if k!='signature'}),UPDATE_SIGNING_CONTEXT if update else QUEUE_SIGNING_CONTEXT if queue else SIGNING_CONTEXT,header['signature'])
                if verified.get('signature')!='verified' or verified.get('key_id')!=key_id:_error('signature_invalid')
                encoded=canonical_bytes(header)
                if len(encoded)>MAX_HEADER_BYTES:_error('header_limit')
                fd=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600,dir_fd=parent)
                with os.fdopen(fd,'wb') as output:
                    output.write((UPDATE_MAGIC if update else QUEUE_MAGIC if queue else MAGIC)+struct.pack('>I',len(encoded))+encoded);sealed.seek(0);_copy(sealed,output,lease.assert_current,maximum=limits['max_bytes']);output.flush();os.fsync(output.fileno())
                lease.assert_current();os.link(temporary,destination.name,src_dir_fd=parent,dst_dir_fd=parent,follow_symlinks=False);published=True;os.unlink(temporary,dir_fd=parent);os.fsync(parent)
        return {'created':True,'profile':UPDATE_PROFILE if update else recovery.PROFILE if queue else PROFILE,'payload_bytes':header['size'],'files':files,'jobs':rows['axiom_runtime_jobs'],'context':context}
    except (BackupError,KeyboardInterrupt,SystemExit):raise
    except Exception:_error('capture_failed')
    finally:
        try:os.unlink(temporary,dir_fd=parent)
        except FileNotFoundError:pass
        os.close(parent)


def _publish_staged(config,folder,stats,context,queue=False):
    schema,tables,_=legacy.schema_for(context.get('schema_version',SCHEMA_VERSION))
    with legacy.RuntimeLease(config['state_root'],exclusive=True,database=config['database']) as lease:
        if set(os.listdir(lease.root_fd))!={legacy.LEASE_NAME}:_error('fresh_destination_required')
        connection=None;published=[]
        try:
            if config['database']['driver']=='postgresql':
                import psycopg
                connection=psycopg.connect(config['database']['dsn'],autocommit=False,connect_timeout=10)
                connection.execute('SET LOCAL lock_timeout=1000');connection.execute('SELECT pg_advisory_xact_lock(19800817,1)')
                if connection.execute("SELECT 1 FROM pg_tables WHERE schemaname=current_schema() AND tablename LIKE 'axiom_runtime_%' LIMIT 1").fetchone():_error('fresh_database_required')
            fd=os.open(legacy.RESTORE_MARKER,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600,dir_fd=lease.root_fd)
            with os.fdopen(fd,'wb') as marker:marker.write(b'AXIOM streaming restore incomplete; do not activate\n');marker.flush();os.fsync(marker.fileno())
            os.fsync(lease.root_fd)
            if connection is not None:
                for statement in schema:connection.execute(statement)
                source=sqlite3.connect(folder/'runtime.sqlite3')
                try:
                    for table,columns in tables.items():
                        for row in source.execute('SELECT '+','.join(columns)+' FROM '+table):
                            lease.assert_current();connection.execute('INSERT INTO '+table+'('+','.join(columns)+') VALUES ('+','.join('%s' for _ in columns)+')',row)
                finally:source.close()
            else:
                fd=os.open('runtime.sqlite3',os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600,dir_fd=lease.root_fd);published.append('runtime.sqlite3')
                with os.fdopen(fd,'wb') as output,open(folder/'runtime.sqlite3','rb') as source:_copy(source,output,lease.assert_current);output.flush();os.fsync(output.fileno())
            for storage in ('evidence','originals'):
                os.mkdir(storage,0o700,dir_fd=lease.root_fd);published.append(storage)
            stagefd=os.open(folder,OriginalStore._dirflags())
            try:
                for path,stream,info in _files(stagefd,{'max_files':1000000},queue):
                    parts=path.split('/')
                    with legacy._child_directory(lease.root_fd,parts[:-1]) as directory:
                        fd=os.open(parts[-1],os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600,dir_fd=directory)
                        with os.fdopen(fd,'wb') as output:_copy(stream,output,lease.assert_current,maximum=info.st_size);output.flush();os.fsync(output.fileno())
            finally:os.close(stagefd)
            for path in ('evidence/blobs','evidence/receipts','originals/objects','originals/receipts','originals/staging'):
                with legacy._child_directory(lease.root_fd,path.split('/')):pass
            with legacy._child_directory(lease.root_fd,['originals']) as directory:
                fd=os.open('.quota.lock',os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600,dir_fd=directory)
                os.fsync(fd);os.close(fd);os.fsync(directory)
            lease.assert_current();os.fsync(lease.root_fd)
            if connection is not None:connection.commit()
            os.unlink(legacy.RESTORE_MARKER,dir_fd=lease.root_fd);os.fsync(lease.root_fd)
        except BaseException:
            if connection is not None:connection.rollback()
            for name in reversed(published):
                if name=='runtime.sqlite3':os.unlink(name,dir_fd=lease.root_fd)
                else:shutil.rmtree(name,dir_fd=lease.root_fd)
            raise
        finally:
            if connection is not None:connection.close()
    return {'restored':True,'destination':'fresh','profile':PROFILE,**stats,'sessions_restored':False,'reauthentication_required':True,'runtime_revision':context['runtime_revision']}


def restore_runtime(config,bundle_path,*,expected_context,encryption_key,verifier,validate_closure=None,_queue=False,_update=False):
    update=_update
    queue=_queue or update
    try:
        limits=_limits(config)
        context_builder=_checkpoint_target_context if queue else snapshot_context
        extra={'source_identity':expected_context['source_binding'],'state_digest':expected_context['source_state_digest']} if queue else {}
        extra['schema_version']=expected_context['schema_version']
        if queue and not update and expected_context['schema_version'] == 2:
            extra['package_binding'] = _historical_package_binding(expected_context['package_binding'])
        extra['closure_profiles']=legacy.declared_closure_profiles(expected_context)
        actual=validate_update_context(config,expected_context) if update else context_builder(config,**extra,**{key:expected_context[key] for key in ('deployment_id','runtime_revision','snapshot_id','signing_key_id')})
        if canonical_bytes(actual)!=canonical_bytes(expected_context):_error('restore_context_mismatch')
        if encryption_key==base64.b64decode(config['evidence_key_base64'],validate=True):_error('separate_backup_key_required')
        with _open_bundle(bundle_path) as source:
            header=_header(source,expected_context,verifier,limits['max_bytes'],queue,update=update)
            with tempfile.TemporaryDirectory(prefix='axiom-stream-restore-') as scratch, tempfile.TemporaryFile() as plain:
                _decrypt_bundle(source,header,encryption_key,plain,lambda:None)
                stats=_parse_payload(plain,config,Path(scratch),limits,validate_closure,lambda:None,queue,expected_context)
                if queue and not update:recovery.stage_gate(config,Path(scratch),expected_context)
                result=_publish_staged(config,Path(scratch),stats,expected_context,queue)
                if queue:result.update(profile=UPDATE_PROFILE if update else recovery.PROFILE,recovery_required=True,checkpoint_id=expected_context['snapshot_id'])
                return result
    except (BackupError,KeyboardInterrupt,SystemExit):raise
    except Exception:_error('restore_failed')


def backup_checkpoint(config, destination, **kwargs):
    return backup_runtime(config, destination, _queue=True, **kwargs)


def restore_checkpoint(config, bundle_path, **kwargs):
    return restore_runtime(config, bundle_path, _queue=True, **kwargs)



def update_checkpoint_context(config, *, update_anchor, state_digest, signing_key_id):
    from .package_updates import parse_anchor
    from . import packaging
    selected=parse_anchor(update_anchor)
    manifest=packaging._json((recovery.ROOT/packaging.MANIFEST_NAME).read_bytes())
    context=snapshot_context(config,deployment_id='package-update',runtime_revision=manifest['source']['revision'],
        snapshot_id=selected['update_id'],signing_key_id=signing_key_id)
    context.update(profile=UPDATE_PROFILE,job_policy='preserve_all_work_gated',
        update_id=selected['update_id'],pair=selected['record']['pair'],
        s0_digest=selected['record']['s0_digest'],intent_reference=selected['intent_reference'],
        package_binding=selected['target_binding'],source_binding=selected['record']['deployment_identity'],
        source_state_digest=state_digest,original_options=_original_options(config),
        state_source=selected['record']['pair']['source']['release_id'],
        capture_reader=selected['record']['pair']['target']['release_id'],
        target=selected['record']['pair']['target']['release_id'])
    return validate_update_context(config,context)


def _historical_package_binding(value):
    # Authenticated schema-2 restore preserves its old content gate. It cannot
    # admit work under the current package or invent a successor binding.
    if (type(value) is not dict or set(value) != {'profile', 'kind', 'digest'}
            or value.get('profile') != 'axiom-runtime-content-binding-v1'
            or value.get('kind') not in ('installed-manifest-content', 'development-content')
            or type(value.get('digest')) is not str or not re.fullmatch('[a-f0-9]{128}', value['digest'])):
        _error('historical_package_binding_invalid')
    return value


def validate_update_context(config,context):
    from .package_updates import CHECKPOINT_PROFILE,_hex
    if type(context) is not dict or context.get('profile')!=CHECKPOINT_PROFILE:_error('update_context_invalid')
    extras={'update_id','pair','s0_digest','intent_reference','package_binding','source_binding',
        'source_state_digest','original_options','state_source','capture_reader','target'}
    base=snapshot_context(config,schema_version=context['schema_version'],closure_profiles=legacy.declared_closure_profiles(context),**{key:context[key] for key in ('deployment_id','runtime_revision','snapshot_id','signing_key_id')})
    expected={**base,'profile':UPDATE_PROFILE,'job_policy':'preserve_all_work_gated',**{k:context[k] for k in extras}}
    if (canonical_bytes(expected)!=canonical_bytes(context) or context['update_id']!=context['snapshot_id']
            or not _hex(context['update_id'],32) or not _hex(context['source_state_digest'])
            or not _hex(context['s0_digest']) or not _hex(context['source_binding'])
            or context['original_options']!=_original_options(config)
            or context['state_source']!=context['pair']['source']['release_id']
            or context['capture_reader']!=context['pair']['target']['release_id']
            or context['target']!=context['capture_reader'] or context['state_source']==context['target']):
        _error('update_context_invalid')
    if context['schema_version'] == 2:
        _historical_package_binding(context['package_binding'])
    else:
        recovery.assert_package(context['package_binding'])
    return context


def backup_update_checkpoint(config,destination,*,update_context,**kwargs):
    return backup_runtime(config,destination,_update_context=update_context,
        **{key:update_context[key] for key in ('deployment_id','runtime_revision','snapshot_id')},**kwargs)


def restore_update_checkpoint(config,bundle_path,**kwargs):
    return restore_runtime(config,bundle_path,_update=True,**kwargs)



def inspect_update_checkpoint(config,bundle_path,*,encryption_key,verifier,validate_closure=None):
    """Full private verification for exact post-publication capture retries."""
    with _open_bundle(bundle_path) as source:
        if _read_exact(source,len(UPDATE_MAGIC))!=UPDATE_MAGIC:_error('format_invalid')
        length=struct.unpack('>I',_read_exact(source,4))[0]
        if not 1<=length<=MAX_HEADER_BYTES:_error('header_limit')
        envelope=_json(_read_exact(source,length));context=validate_update_context(config,envelope['context'])
        source.seek(0);header=_header(source,context,verifier,_limits(config)['max_bytes'],True,update=True)
        with tempfile.TemporaryDirectory(prefix='axiom-update-verify-') as scratch,tempfile.TemporaryFile() as plain:
            _decrypt_bundle(source,header,encryption_key,plain,lambda:None)
            stats=_parse_payload(plain,config,Path(scratch),_limits(config),validate_closure,lambda:None,True,context)
    return {'context':context,'profile':UPDATE_PROFILE,**stats}



def reconcile_update_publication(config,bundle_path,*,encryption_key,verifier,update_id,intent_reference,key_id,validate_closure=None):
    """Recover only one final+temporary hardlink of this authenticated bundle.

    No unlinked/torn temporary is inferred as a finished checkpoint. Unrelated
    names are retained; all authentication and graph checks precede unlink.
    """
    import stat
    path=Path(bundle_path);parent=path.parent
    if not path.is_absolute() or parent.is_symlink():_error('private_destination_required')
    directory=os.open(parent,OriginalStore._dirflags())
    try:
        legacy._private(os.fstat(directory),directory=True)
        fd=os.open(path.name,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0),dir_fd=directory)
        with os.fdopen(fd,'rb') as source:
            info=os.fstat(source.fileno())
            if info.st_nlink==1:return
            if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)!=0o600 or info.st_nlink!=2):_error('unsafe_publication_alias')
            names=_names(directory,10000)
            matches=[name for name in names if name!=path.name and (lambda current:(current.st_dev,current.st_ino)==(info.st_dev,info.st_ino))(os.stat(name,dir_fd=directory,follow_symlinks=False))]
            if len(matches)!=1 or not re.fullmatch(r'\.[a-f0-9]{32}\.snapshot',matches[0]):_error('unsafe_publication_alias')
            if _read_exact(source,len(UPDATE_MAGIC))!=UPDATE_MAGIC:_error('format_invalid')
            length=struct.unpack('>I',_read_exact(source,4))[0]
            if not 1<=length<=MAX_HEADER_BYTES:_error('header_limit')
            context=validate_update_context(config,_json(_read_exact(source,length))['context'])
            if context['update_id']!=update_id or context['intent_reference']!=intent_reference or context['signing_key_id']!=key_id:_error('publication_alias_context_mismatch')
            source.seek(0);header=_header(source,context,verifier,_limits(config)['max_bytes'],True,update=True)
            with tempfile.TemporaryDirectory(prefix='axiom-update-alias-') as scratch,tempfile.TemporaryFile() as plain:
                _decrypt_bundle(source,header,encryption_key,plain,lambda:None)
                _parse_payload(plain,config,Path(scratch),_limits(config),validate_closure,lambda:None,True,context)
            mark=lambda x:(x.st_dev,x.st_ino,x.st_size,x.st_mtime_ns,x.st_ctime_ns,x.st_nlink,x.st_mode,x.st_uid)
            if (mark(os.fstat(source.fileno()))!=mark(info) or mark(os.stat(path.name,dir_fd=directory,follow_symlinks=False))!=mark(info)
                    or mark(os.stat(matches[0],dir_fd=directory,follow_symlinks=False))!=mark(info)):_error('publication_alias_changed')
            os.unlink(matches[0],dir_fd=directory);os.fsync(directory)
            current=os.stat(path.name,dir_fd=directory,follow_symlinks=False)
            legacy._private(current)
            if (current.st_dev,current.st_ino)!=(info.st_dev,info.st_ino):_error('publication_alias_changed')
    finally:os.close(directory)
