"""Bounded private native/preledger inventory; never an acceptance ledger.

Every source seal is authenticated before classification. Historical child
closure is a REQUIRED private adapter over the explicit captured inventory;
current database rows, old-actor grants, roots or model replay are not a substitute.
The scanner performs no storage mutation, repair, provider call or authorization.
"""
from dataclasses import dataclass, field, replace
import base64
import hashlib
import json
import math
import os
import re
import stat
from functools import wraps

from .contracts import JOB_KINDS, JobCancelled, RuntimeFault, canonical_json, repository_identity
from .jobs import RuntimeJobs
from lib import native_manual_result, native_manual_domain_result, native_manual_measured_result, native_manual_joined_result

PROFILE = 'axiom-native-history-inventory-v1'
RAW_PROFILE = 'axiom-native-history-captured-record-v1'
MAX_JOBS, MAX_EVENTS, MAX_NAMES = 10000, 512, 9000
MAX_RECORD_BYTES = MAX_TOTAL_BYTES = 64 * 1024 * 1024
MAX_METADATA_BYTES = 16 * 1024 * 1024
MAX_CLAIMS = 256
JOB_COLUMNS = ('id','kind','repository_id','payload','actor','idempotency_key','request_digest','plan_digest',
               'header','state_document','state','created_at','updated_at','attempt','result','error',
               'worker_id','lease_until','claim_token','cancellation_requested')
REPOSITORY_COLUMNS = ('id','identity','document')
EVENT_COLUMNS = ('job_id','sequence','timestamp','kind','actor','data')
APPROVAL_COLUMNS = ('job_id','actor','plan_digest','approved_at','revoked_at','revoked_by','document')
CORES = {c.PROFILE:c for c in (native_manual_result,native_manual_domain_result,native_manual_measured_result,native_manual_joined_result)}
PURPOSES = {'native-manual-joined-record-v1':'record','native-manual-joined-attempt-v1':'attempt','native-manual-joined-conflict-v1':'conflict','native-manual-record-v1':'record','native-manual-attempt-v1':'attempt','native-manual-conflict-v1':'conflict'}
AUX_COLUMNS = {'assurance_proofs':('id','repository_id','request_digest','document'),
 'assurance_replay':('repository_id','execution_key','first_proof_id','claim_digest','document'),
 'assurance_history_heads':('scope_id','sequence','head_digest','document'),
 'assurance_history_entries':('id','scope_id','sequence','repository_id','document')}
CANDIDATES = frozenset(('verify_evidence','assess_measured','assess_consolidated','evaluate','assess_evidence'))
REPLAY_FIELDS = ('repository_id','commit_id','workflow_name','run_id','run_attempt','artifact_name')


@dataclass(frozen=True)
class CapturedNativeRecord:
    identity: str
    repository_id: str | None
    kind: str
    source_job_id: str | None
    reference: str
    raw: bytes
    classification: str
    claims: tuple[bytes,...]
    gaps: tuple[bytes,...]
    child_references: tuple[str,...] = ()


@dataclass(frozen=True)
class NativeInventory:
    profile: str
    records: tuple[CapturedNativeRecord,...]
    inventory_digest: str
    inventory_complete: bool
    replay_context_complete: bool
    source_versions: tuple[int,...]
    tracked_job_ids: tuple[str,...] = ()
    acquisition_renewal: bytes | None = None
    _source_digest: str = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        if type(self.records) is not tuple or any(type(r) is not CapturedNativeRecord or type(r.raw) is not bytes for r in self.records):
            _fail('inventory_invalid')
        value = _sha(_encoded({'profile':PROFILE,'source_versions':self.source_versions,
                              'records':[[r.identity,_sha(r.raw)] for r in self.records]}))
        object.__setattr__(self, '_source_digest', value)


@dataclass(frozen=True)
class ChildClosure:
    record_identity: str
    raw_sha512: str
    inventory_source_digest: str
    child_references: tuple[str,...]


_ACQUISITION = object()


@dataclass(frozen=True)
class AcquisitionLease:
    job_id: str
    repository_id: str
    actor: str
    worker_id: str
    claim_token: str
    attempt: int
    _factory: object = field(default=None, init=False, repr=False, compare=False)


def acquisition_lease(application, job, cancelled):
    """Mint only from the actual live fenced worker capability, never JSON."""
    capability = getattr(cancelled, 'publication_session', None)
    if not callable(capability): _fail('acquisition_fence_required', 503)
    with capability() as session:
        row = application.jobs._row(session, job['id'])
        if (getattr(session, 'publication_job_id', None) != job['id']
                or getattr(session, 'publication_actor', None) != job['actor']
                or row['actor'] != job['actor'] or row['repository_id'] != job['repository_id']
                or row['kind'] != job['kind'] or row['attempt'] != job['attempt']
                or row['state'] != 'running' or row['cancellation_requested']): _fail('acquisition_fence_invalid', 503)
        answer = AcquisitionLease(row['id'], row['repository_id'], row['actor'], row['worker_id'], row['claim_token'], row['attempt'])
        object.__setattr__(answer, '_factory', _ACQUISITION)
        return answer


def _renewal_pair(store, before, after, lease):
    """Authenticate and compare the precise nonsemantic renewal exception."""
    mutable = {'updated_at', 'lease_until', 'state_document'}
    if (type(before) is not dict or type(after) is not dict or set(before) != set(JOB_COLUMNS)
            or set(after) != set(JOB_COLUMNS) or any(before[k] != after[k] for k in set(JOB_COLUMNS) - mutable)
            or before['state'] not in ('running', 'cancellation_requested') or before['cancellation_requested']
            or any(before[key] != getattr(lease, key if key != 'id' else 'job_id') for key in
                ('id', 'repository_id', 'actor', 'worker_id', 'claim_token', 'attempt'))): _fail('sql_snapshot_changed')
    for row in (before, after):
        if any(type(row[k]) not in (int, float) or not math.isfinite(row[k]) for k in ('updated_at', 'lease_until')):
            _fail('sql_snapshot_changed')
        if row['lease_until'] < row['updated_at']: _fail('sql_snapshot_changed')
    if any(after[k] < before[k] for k in ('updated_at', 'lease_until')): _fail('sql_snapshot_changed')
    decoded = [_Codec(store).decode_document(row['state_document'], table='jobs', column='state_document', record_id=row['id']) for row in (before, after)]
    if any(decoded[n].get(k) != row[k] for n, row in enumerate((before, after)) for k in ('updated_at', 'lease_until')):
        _fail('sql_snapshot_changed')
    if [{k: v for k, v in body.items() if k not in ('updated_at', 'lease_until')} for body in decoded][0] != {
            k: v for k, v in decoded[1].items() if k not in ('updated_at', 'lease_until')}:
        _fail('sql_snapshot_changed')


def _sql_observation(application, before, after, lease):
    if _encoded(before) == _encoded(after): return None
    if type(lease) is not AcquisitionLease or lease._factory is not _ACQUISITION: _fail('sql_snapshot_changed')
    if set(before) != set(after) or any(before[k] != after[k] for k in before if k != 'jobs'): _fail('sql_snapshot_changed')
    first = {row['id']: row for row in before['jobs']}; last = {row['id']: row for row in after['jobs']}
    if set(first) != set(last) or any(first[k] != last[k] for k in first if k != lease.job_id): _fail('sql_snapshot_changed')
    if lease.job_id not in first: _fail('sql_snapshot_changed')
    _renewal_pair(application.jobs.store, first[lease.job_id], last[lease.job_id], lease)
    return _encoded({'profile': 'axiom-native-history-acquisition-renewal-v1', 'job_id': lease.job_id,
        'before_row_sha512': _sha(_encoded(first[lease.job_id])), 'after_row': last[lease.job_id]})


def _validate_renewal(application, inventory):
    if inventory.acquisition_renewal is None: return
    value = _canonical(inventory.acquisition_renewal)
    if (type(value) is not dict or set(value) != {'profile', 'job_id', 'before_row_sha512', 'after_row'}
            or value['profile'] != 'axiom-native-history-acquisition-renewal-v1'): _fail('acquisition_renewal_invalid')
    matches = [_canonical(row.raw) for row in inventory.records if row.kind == 'sql_job' and row.source_job_id == value['job_id']]
    if len(matches) != 1: _fail('acquisition_renewal_invalid')
    before = matches[0]; row = before['row']
    if value['before_row_sha512'] != _sha(_encoded(row)): _fail('acquisition_renewal_invalid')
    # Full original state/event/approval validation precedes the comparison.
    _job(application.jobs.store, before)
    _job(application.jobs.store, {**before, 'row': value['after_row']})
    retained = AcquisitionLease(row['id'], row['repository_id'], row['actor'], row['worker_id'], row['claim_token'], row['attempt'])
    _renewal_pair(application.jobs.store, row, value['after_row'], retained)


def _boundary(function):
    @wraps(function)
    def checked(*args,**kwargs):
        try:return function(*args,**kwargs)
        except (RuntimeFault,JobCancelled):raise
        except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,RecursionError):
            _fail('captured_source_invalid')
    return checked


def _fail(code, status=409):raise RuntimeFault('native_history_'+code,status)
def _check(check):
    if check is not None and check():raise JobCancelled(cleanup_confirmed=True)
def _encoded(v):
    def walk(x,depth=0):
        if depth>64:_fail('json_depth')
        if type(x) is dict:
            if any(type(k) is not str for k in x):_fail('json_key_invalid')
            for y in x.values():walk(y,depth+1)
        elif type(x) in (list,tuple):
            for y in x:walk(y,depth+1)
        elif type(x) not in (str,int,float,bool,type(None)):_fail('json_type_invalid')
    walk(v)
    try:raw=json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
    except (ValueError,TypeError,UnicodeError,RecursionError):_fail('json_invalid')
    if len(raw)>MAX_RECORD_BYTES:_fail('record_limit',413)
    return raw
def _sha(v):return hashlib.sha512(v).hexdigest()
def _json(raw):
    if type(raw) is not bytes or len(raw)>MAX_RECORD_BYTES:_fail('record_limit',413)
    def pairs(values):
        result={}
        for k,v in values:
            if k in result:_fail('duplicate_json_key')
            result[k]=v
        return result
    try:
        value=json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _:_fail('nonfinite_json'))
        _encoded(value)
        return value
    except (ValueError,TypeError,UnicodeError,RecursionError):_fail('json_invalid')
def _canonical(raw):
    value=_json(raw)
    if _encoded(value)!=raw:_fail('noncanonical_record')
    return value
def _text(v,maximum=1024):
    if type(v) is not str or not v or len(v)>maximum or any(ord(c)<32 or ord(c)==127 for c in v):_fail('text_invalid')
    return v
def _hex(v,n):
    if type(v) is not str or re.fullmatch('[a-f0-9]{'+str(n)+'}',v) is None:_fail('digest_invalid')
def _reference(v):
    if type(v) is not str or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,255}',v) is None:_fail('child_reference_invalid')
    return v
def _b64(raw):return base64.b64encode(raw).decode('ascii')
def _unb64(text):
    try:
        value=base64.b64decode(text,validate=True)
        if _b64(value)!=text:raise ValueError()
        return value
    except (ValueError,TypeError):_fail('encoding_invalid')
def _gap(code,**facts):return _encoded({'code':code,**facts})


class _Codec:
    """Use original deployment AEAD, with strict original plaintext readback."""
    def __init__(self,store):self.original=store
    def decode_document(self,value,*,table,column,record_id):
        if type(value) is not str:_fail('sql_document_invalid')
        envelope=_json(value.encode())
        if (type(envelope) is not dict or set(envelope)!={'encryption','version','nonce','ciphertext'}
                or envelope['encryption']!='A256GCM' or type(envelope['version']) is not int or envelope['version']!=1):_fail('sql_document_invalid')
        # The existing codec authenticates its exact version/location contract.
        expected=self.original.decode_document(value,table=table,column=column,record_id=record_id)
        nonce=_unb64(envelope['nonce']);cipher=_unb64(envelope['ciphertext'])
        try:raw=self.original._cipher.decrypt(nonce,cipher,_encoded(['axiom-runtime-db-v1',table,column,record_id]))
        except Exception:_fail('sql_authentication_failed')
        actual=_canonical(raw)
        if actual!=expected:_fail('sql_document_invalid')
        return actual


def _repository(store,row):
    if type(row) is not dict or set(row)!=set(REPOSITORY_COLUMNS):_fail('repository_shape_invalid')
    codec=_Codec(store)
    identity=codec.decode_document(row['identity'],table='repositories',column='identity',record_id=row['id'])
    document=codec.decode_document(row['document'],table='repositories',column='document',record_id=row['id'])
    identifier,expected=repository_identity(document)
    if identifier!=row['id'] or document.get('id')!=identifier or identity!=expected:_fail('repository_binding_invalid')
    return document


def _job(store,value):
    row=value['row'];events=value['events'];approval=value['approval']
    if (type(row) is not dict or set(row)!=set(JOB_COLUMNS) or type(events) is not list or len(events)>MAX_EVENTS
            or any(type(e) is not dict or set(e)!=set(EVENT_COLUMNS) or e['job_id']!=row['id'] for e in events)
            or approval is not None and (type(approval) is not dict or set(approval)!=set(APPROVAL_COLUMNS) or approval['job_id']!=row['id'])):
        _fail('job_shape_invalid')
    _encoded(row);_encoded(events);_encoded(approval)
    codec=_Codec(store);jobs=RuntimeJobs(codec)
    view={**row,'_snapshot_events':events,'_snapshot_approval':approval}
    jobs._validate_header(view);jobs._validate_state(None,view);jobs._event_headers(None,view);jobs._approval(None,view)
    return {**row,'payload':codec.decode_document(row['payload'],table='jobs',column='payload',record_id=row['id']),
            'result':codec.decode_document(row['result'],table='jobs',column='result',record_id=row['id']) if row['result'] is not None else None,
            '_captured_events':jobs._event_headers(None,view)}


def _sql(application,check):
    store=application.jobs.store
    if not store.encrypted:_fail('encrypted_store_required')
    with store.transaction(write=False) as session:
        versions=session.execute('SELECT singleton,version FROM axiom_runtime_schema').fetchall()
        if len(versions)!=1 or versions[0]['singleton']!=1 or type(versions[0]['version']) is not int or versions[0]['version'] not in (2,3,4):_fail('schema_invalid')
        version=versions[0]['version'];allrows={}
        allowed_aux=tuple(AUX_COLUMNS)[:0 if version==2 else 2 if version==3 else 4]
        tables=session.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE ?" if session.dialect=='sqlite' else "SELECT tablename AS name FROM pg_tables WHERE schemaname=current_schema() AND tablename LIKE ?", ('axiom_runtime_%',)).fetchall()
        if {r['name'] for r in tables}!={'axiom_runtime_'+k for k in ('schema','repositories','jobs','events','approvals','sessions',*allowed_aux)}:_fail('sql_layout_invalid')
        if session.execute('SELECT job_id FROM axiom_runtime_events GROUP BY job_id HAVING COUNT(*)>? LIMIT 1',(MAX_EVENTS,)).fetchone() is not None:_fail('event_limit',413)
        definitions= [('repositories',REPOSITORY_COLUMNS,'id',MAX_JOBS),('jobs',JOB_COLUMNS,'id',MAX_JOBS),
                ('events',EVENT_COLUMNS,'job_id,sequence',MAX_JOBS*MAX_EVENTS),('approvals',APPROVAL_COLUMNS,'job_id',MAX_JOBS)]
        definitions += [(table,AUX_COLUMNS[table],','.join(c for c in AUX_COLUMNS[table] if c!='document'),MAX_JOBS) for table in allowed_aux]
        size_total=0
        for table,columns,order,maximum in definitions:
            _check(check);prefix='axiom_runtime_'+table
            count=session.execute('SELECT COUNT(*) AS n FROM '+prefix).fetchone()['n']
            if count>maximum:_fail('sql_inventory_limit',413)
            # Bound ciphertext before the driver materializes any result rows.
            length='OCTET_LENGTH(CAST({} AS TEXT))' if session.dialect=='postgresql' else 'LENGTH(CAST({} AS BLOB))'
            expression='+'.join('COALESCE('+length.format(c)+',0)' for c in columns)
            size=session.execute('SELECT COALESCE(SUM('+expression+'),0) AS n FROM '+prefix).fetchone()['n']
            size_total+=size
            if size_total>MAX_TOTAL_BYTES:_fail('sql_byte_limit',413)
            rows=[dict(r) for r in session.execute('SELECT '+','.join(columns)+' FROM '+prefix+' ORDER BY '+order).fetchall()]
            if len(rows)!=count:_fail('sql_snapshot_changed')
            allrows[table]=rows
        if len(_encoded(allrows))>MAX_TOTAL_BYTES:_fail('sql_byte_limit',413)
    repositories={r['id']:_repository(store,r) for r in allrows['repositories']}
    if len(repositories)!=len(allrows['repositories']):_fail('repository_duplicate')
    jobs={r['id']:r for r in allrows['jobs']}
    if len(jobs)!=len(allrows['jobs']) or any(r['repository_id'] not in repositories for r in jobs.values()):_fail('job_repository_missing')
    events={k:[] for k in jobs};approvals={}
    for e in allrows['events']:
        if e['job_id'] not in jobs:_fail('orphan_event')
        events[e['job_id']].append(e)
        if len(events[e['job_id']])>MAX_EVENTS:_fail('event_limit',413)
    for a in allrows['approvals']:
        if a['job_id'] not in jobs or a['job_id'] in approvals:_fail('orphan_approval')
        approvals[a['job_id']]=a
    originals=[];decoded={}
    for r in allrows['repositories']:
        originals.append({'profile':RAW_PROFILE,'version':1,'kind':'repository','schema_version':version,'row':r})
    # Full authenticated sweep precedes ALL kind/state/tracked-job classification.
    for identifier,row in jobs.items():
        _check(check)
        value={'profile':RAW_PROFILE,'version':1,'kind':'sql_job','schema_version':version,'row':row,
               'events':events[identifier],'approval':approvals.get(identifier),'provider_original':None}
        decoded[identifier]=_job(store,value);originals.append(value)
    for table in allowed_aux:
        for row in allrows[table]:
            value={'profile':RAW_PROFILE,'version':1,'kind':'sql_aux','schema_version':version,'table':table,'row':row}
            _aux(store,value);originals.append(value)
    return version,allrows,repositories,originals,decoded


def _file_stat(info):return (info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_nlink,info.st_size,info.st_mtime_ns,info.st_ctime_ns)
def _names(store,descriptor,maximum=MAX_NAMES):
    names=sorted(os.listdir(descriptor))
    if len(names)>maximum:_fail('evidence_name_limit',413)
    return tuple((n,_file_stat(os.stat(n,dir_fd=descriptor,follow_symlinks=False))) for n in names)
def _read_file(store,directory,name,limit):
    raw,alias=store._deterministic_read(directory,name,limit)
    if raw is None:_fail('evidence_missing')
    info=os.stat(name,dir_fd=directory,follow_symlinks=False)
    return raw,{'name':name,'mode':stat.S_IMODE(info.st_mode),'size':len(raw),'sha512':_sha(raw),'raw_base64':_b64(raw),'aliases':[alias[1]] if alias else []},alias


def _evidence(application,repositories,version,check):
    store=application.evidence
    if store is None or store._root_fd is None:_fail('evidence_store_required')
    receipts=store._storage('receipts');blobs=store._storage('blobs');opened=[]
    try:
        before_receipts=_names(store,receipts,MAX_JOBS);before_blobs=_names(store,blobs,MAX_JOBS*MAX_NAMES)
        namespaces={store._repo(repo):repo for repo in repositories};values=[];decoded={};needed={};aliases=set();snapshots=[]
        for namespace,facts in before_receipts:
            _check(check)
            if namespace not in namespaces:_fail('unregistered_evidence_namespace')
            repo=namespaces[namespace]
            descriptor=os.open(namespace,store._directory_flags(),dir_fd=receipts);opened.append(descriptor)
            store._assert_private(os.fstat(descriptor),directory=True);before=_names(store,descriptor)
            snapshots.append((descriptor,before))
            metadata_bytes=0
            for name,info in before:
                _check(check)
                if name=='.write.lock':
                    store._assert_private(os.stat(name,dir_fd=descriptor,follow_symlinks=False))
                    if info[5]!=0:_fail('lock_invalid')
                    continue
                if re.fullmatch(r'\.[a-f0-9]{32}\.tmp',name):continue
                if re.fullmatch(r'[a-f0-9]{32}\.receipt',name) is None:_fail('unknown_evidence_name')
                raw,file,alias=_read_file(store,descriptor,name,2*1024*1024);metadata_bytes+=len(raw)
                if metadata_bytes>MAX_METADATA_BYTES:_fail('evidence_metadata_limit',413)
                if alias:aliases.add((descriptor,alias[1]))
                identifier=name[:-8];body=_canonical(store._decrypt(raw,('AXIOM-RECEIPT-v1:'+repo+':'+identifier).encode()))
                if (type(body) is not dict or set(body)!={'schema_version','id','repository_id','content_digest','size_bytes','metadata','signature','verification'}
                        or body['schema_version']!=1 or body['id']!=identifier or body['repository_id']!=repo
                        or type(body['metadata']) is not dict or type(body['size_bytes']) is not int or not 0<=body['size_bytes']<=store.max_bytes
                        or type(body['content_digest']) is not dict or set(body['content_digest'])!={'algorithm','value'}
                        or body['content_digest']['algorithm']!='sha512'):_fail('evidence_receipt_invalid')
                _hex(body['content_digest']['value'],128);blob=body['content_digest']['value']+'.blob'
                needed.setdefault(blob,[]).append((repo,identifier));decoded[(repo,identifier)]=body
                values.append({'profile':RAW_PROFILE,'version':1,'kind':'evidence_receipt','schema_version':version,
                               'repository_id':repo,'file':file,'blob_name':blob})
            for name,info in before:
                if re.fullmatch(r'\.[a-f0-9]{32}\.tmp',name) and (descriptor,name) not in aliases:_fail('orphan_receipt_alias')
        manual_blobs={r['content_digest']['value']+'.blob' for r in decoded.values()
                      if r['metadata'].get('_deterministic_receipt',{}).get('purpose') in PURPOSES}
        actual_blobs=set();plain_manual={};blob_descriptors={}
        for name,facts in before_blobs:
            _check(check)
            if name=='.write.lock':
                store._assert_private(os.stat(name,dir_fd=blobs,follow_symlinks=False))
                if facts[5]!=0:_fail('lock_invalid')
                continue
            if re.fullmatch(r'\.[a-f0-9]{32}\.tmp',name):continue
            if re.fullmatch(r'[a-f0-9]{128}\.blob',name) is None:_fail('unknown_blob_name')
            # Read once, validate AEAD+digest/size, but retain general large bodies by reference only.
            raw,file,alias=_read_file(store,blobs,name,store.max_bytes+32)
            if alias:aliases.add((blobs,alias[1]))
            plain=store._decrypt(raw,('AXIOM-BLOB-v1:sha512:'+name[:-5]).encode())
            if _sha(plain)!=name[:-5]:_fail('evidence_digest_invalid')
            if name not in manual_blobs:file.pop('raw_base64')
            else:plain_manual[name]=plain
            for repo,identifier in needed.get(name,[]):
                if decoded[(repo,identifier)]['size_bytes']!=len(plain):_fail('evidence_size_invalid')
            actual_blobs.add(name);blob_descriptors[name]=file
            values.append({'profile':RAW_PROFILE,'version':1,'kind':'evidence_blob','schema_version':version,'file':file,
                           'referenced_by':[{'repository_id':repo,'receipt_id':identifier} for repo,identifier in sorted(needed.get(name,[]))]})
        if set(needed)-actual_blobs:_fail('evidence_blob_missing')
        for name,facts in before_blobs:
            if re.fullmatch(r'\.[a-f0-9]{32}\.tmp',name) and (blobs,name) not in aliases:_fail('orphan_blob_alias')
        for descriptor,before in snapshots:
            if _names(store,descriptor)!=before:_fail('evidence_snapshot_changed')
        if _names(store,receipts,MAX_JOBS)!=before_receipts or _names(store,blobs,MAX_JOBS*MAX_NAMES)!=before_blobs:_fail('evidence_snapshot_changed')
        token=_sha(_encoded({'namespaces':before_receipts,'blobs':before_blobs,'receipts':[before for _,before in snapshots]}))
        return values,decoded,plain_manual,token
    finally:
        for fd in opened:os.close(fd)
        os.close(receipts);os.close(blobs)


def _provider_original(application,job,check):
    if job['kind']!='capture_ci_facts' or job['state']!='succeeded':return None
    _check(check);result=job['result'];reference=result.get('original_reference') if type(result) is dict else None
    if type(reference) is not dict or set(reference)!={'profile','id'} or reference['profile']!='axiom-original-stream-v1':_fail('provider_original_reference_invalid')
    if application.originals is None:_fail('provider_original_store_required')
    from .originals import OriginalStore
    source=application.originals
    with OriginalStore(source.root,source.key,quota_bytes=source.quota_bytes,
            deployment_id=source.deployment_id,key_id=source.key_id,max_original_bytes=source.max_original_bytes,
            signer=None,create=False,writable=False) as reader:
        receipt=reader.get_receipt(job['repository_id'],reference['id'])
        if type(receipt.get('size_bytes')) is not int or not 0<=receipt['size_bytes']<=4*1024*1024:_fail('provider_original_limit',413)
        raw,verified=reader.read_verified(job['repository_id'],reference['id'],maximum_bytes=4*1024*1024,check=lambda:_check(check))
        if {k:v for k,v in verified.items() if k!='verification'}!={k:v for k,v in receipt.items() if k!='verification'}:_fail('provider_original_changed')
        receipt={k:v for k,v in receipt.items() if k!='verification'}
    if len(raw)>4*1024*1024 or len(raw)!=receipt['size_bytes'] or receipt['content_digest']!={'algorithm':'sha512','value':_sha(raw)}:_fail('provider_original_binding_invalid')
    _canonical(raw)
    for key in ('content_digest','size_bytes','sha256'):
        if result.get(key)!=receipt.get(key):_fail('provider_original_binding_invalid')
    return {'reference':reference,'receipt':receipt,'raw_base64':_b64(raw)}


def _manual(application,receipt,raw,jobs):
    from . import native_result_intake as intake
    meta=receipt['metadata'];binding=meta.get('_deterministic_receipt')
    if type(binding) is not dict or binding.get('purpose') not in PURPOSES:return None
    purpose=binding['purpose'];definition=PURPOSES[purpose];profile=meta.get('profile')
    if profile not in CORES:_fail('manual_profile_invalid')
    core=CORES[profile];value=_canonical(raw);getattr(core,'validate_'+definition)(value)
    if value.get('profile')!=profile or value.get('repository_id')!=receipt['repository_id']:_fail('manual_context_invalid')
    processing=value['processing_key'];phase=value.get('phase');owned=meta.get('owned_core')
    expected=intake._metadata(value['classification'],processing,phase,owned,profile=profile)
    intake._verify_receipt_binding(receipt,receipt['repository_id'],purpose,binding.get('key'),expected)
    if definition=='record':
        if core.identity(value['repository_id'],value['source']['report_job_id'])['processing_key']!=processing:_fail('manual_processing_invalid')
    elif definition=='attempt':
        job=jobs.get(value['job_id'])
        if job is None or job['kind']!='intake_native_result' or job['repository_id']!=value['repository_id'] or job['actor']!=value['actor']:_fail('manual_job_missing')
        if value['runtime_attempt']>job['attempt']:_fail('manual_attempt_invalid')
    return definition,value


def _claim(trust,origin,domain='generic',extra_gaps=()):
    gaps=list(extra_gaps)
    if type(trust) is not dict or trust.get('model_id')!='evidence-trust-model-v1':_fail('claim_trust_invalid')
    capture=trust.get('capture',{});source=capture.get('source',{});subjects=capture.get('subjects',[])
    if type(source) is not dict or type(subjects) is not list:_fail('claim_shape_invalid')
    selected={k:source[k] for k in REPLAY_FIELDS if k in source}
    if source.get('artifact_digest') is not None:selected['artifact_digest']=source['artifact_digest']
    for k in REPLAY_FIELDS:
        value=selected.get(k)
        if value is None or value=='':gaps.append('missing_'+k)
        elif k=='run_attempt' and (type(value) is not int or value<1):_fail('claim_attempt_invalid')
        elif k!='run_attempt':_text(value,2048)
    chosen=[];seen=set()
    for row in subjects:
        if type(row) is not dict or not {'id','algorithm','digest'}<=row.keys() or row['algorithm']!='sha256':_fail('claim_subject_invalid')
        _text(row['id']);_hex(row['digest'],64)
        if row['id'] in seen:_fail('claim_subject_duplicate')
        seen.add(row['id']);chosen.append({k:row[k] for k in ('id','algorithm','digest')})
    if not capture.get('evidence_type'):gaps.append('missing_evidence_type')
    if not chosen:gaps.append('missing_subjects')
    if len(chosen)>MAX_CLAIMS:_fail('claim_limit',413)
    return _encoded({'domain':domain,'trust':{'model_id':trust['model_id'],'capture':{'evidence_type':capture.get('evidence_type'),
                     'source':selected,'subjects':chosen}},'origin_reference':origin,'context_status':'incomplete' if gaps else 'recorded',
                     'reserve_eligible':False,'gaps':sorted(set(gaps))})


def _ci_key(repo,ci):return (repo,*(ci.get(k) for k in ('provider','instance','native_id','run_id','attempt','revision')))

def _measured_claims(value,origin,providers,repo):
    result=value.get('measured_result',value);typed=result.get('container_evidence',{}).get('typed',{})
    if type(typed) is not dict:_fail('typed_result_invalid')
    claims=[]
    for kind,row in sorted(typed.items()):
        if type(row) is not dict or type(row.get('trust')) is not dict:_fail('typed_result_invalid')
        trust=row['trust']
        if 'capture' in trust:claims.append(_claim(trust,origin+':'+kind,'container_typed'));continue
        run=result.get('measured_assessment',{}).get('run',{})
        originals=result.get('originals',{});facts=originals.get('report/l1-coverage.json',{});custody=facts.get('custody',{})
        ci=custody.get('ci',{});artifact=custody.get('artifact',{});source={}
        for target,key in [('repository_id','repository_id'),('commit_id','commit')]:
            source[target]=row.get(target) if target=='repository_id' else row.get('repository',{}).get('commit_id')
        source.update({'run_id':row.get('pipeline',{}).get('pipeline_run_id'),'run_attempt':row.get('pipeline',{}).get('run_attempt'),
                       'artifact_name':artifact.get('name')})
        provider=providers.get(_ci_key(repo,ci))
        if provider is not None:source['workflow_name']=provider.get('run',{}).get('name')
        if custody.get('archive_sha256'):source['artifact_digest']=custody['archive_sha256']
        # Preserve the actual aggregate coverage identity and35/40subjects; do not guess per-image contexts.
        actual={'model_id':'evidence-trust-model-v1','capture':{'evidence_type':row.get('evidence_type'),
                  'source':source,'subjects':row.get('subjects',[])}}
        gaps=[]
        if any(source.get(k)!=v for k,v in [('run_id',ci.get('run_id')),('run_attempt',ci.get('attempt')),('commit_id',run.get('commit'))]):gaps.append('aggregate_context_mismatch')
        claims.append(_claim(actual,origin+':'+kind,'container_typed',gaps))
    return claims


def _claims(job,origin,providers):
    if job['state']!='succeeded' or job['kind'] not in CANDIDATES:return (),()
    result=job['result'];claims=[];gaps=[]
    if type(result) is not dict:_fail('result_shape_invalid')
    kind=job['kind']
    if kind=='assess_measured':claims=_measured_claims(result['assessment'],origin,providers,job['repository_id'])
    elif kind=='assess_consolidated':
        value=result['assessment']['consolidated_result'];claims=_measured_claims(value['measured_result'],origin,providers,job['repository_id'])
    elif kind=='verify_evidence':
        value=result['verification']['typed_result'];context=value.get('receipt_context',{});acquired=context.get('acquisitions',{}).get('scan')
        source={};extra=[]
        if type(acquired) is dict:
            ci=acquired.get('ci',{});artifact=acquired.get('artifact',{})
            source={'repository_id':ci.get('path'),'commit_id':value.get('revision'),'run_id':ci.get('run_id'),
                    'run_attempt':ci.get('attempt'),'artifact_name':artifact.get('name'),'artifact_digest':acquired.get('archive_sha256')}
            observed=providers.get(_ci_key(job['repository_id'],ci))
            if observed and all(observed.get('ci',{}).get(k)==ci.get(k) for k in ('run_id','attempt','revision')):source['workflow_name']=observed.get('run',{}).get('name')
        else:extra.append('no_independent_acquisition')
        subjects=[{'id':name,'algorithm':'sha256','digest':row['sha256']} for name,row in value.get('originals',{}).items()]
        trust={'model_id':'evidence-trust-model-v1','capture':{'evidence_type':'vulnerability_scan','source':source,'subjects':subjects}}
        claims=[_claim(trust,origin,extra_gaps=extra)]
    # Existing evaluate/general-domain contracts contain no captured CI Trust.
    # Extra payload-shaped Trust is retained in raw custody, never normalized here.
    if not claims:gaps.append(_gap('native_evaluator_without_complete_ci_context',kind=kind))
    for raw in claims:
        value=_canonical(raw)
        if value['gaps']:gaps.append(_gap('incomplete_recorded_claim',origin_reference=value['origin_reference'],reasons=value['gaps']))
    return tuple(claims),tuple(gaps)


def _make(value,repository_id,source_job_id,classification,claims=(),gaps=()):
    raw=_encoded(value)
    if len(raw)>MAX_RECORD_BYTES:_fail('record_limit',413)
    kind=value['kind']
    if kind in ('repository','sql_job'):identity=kind+':'+value['row']['id']
    elif kind=='sql_aux':identity='sql_aux:'+value['table']+':'+':'.join(str(value['row'][k]) for k in AUX_COLUMNS[value['table']] if k!='document')
    elif kind=='evidence_receipt':identity='evidence_receipt:'+repository_id+':'+value['file']['name']
    else:identity='evidence_blob:'+value['file']['name']
    return CapturedNativeRecord(identity,repository_id,kind,source_job_id,'axiom-native-history-record-v1:'+hashlib.sha256(raw).hexdigest(),
                                raw,classification,tuple(claims),tuple(gaps))


def inventory_source_digest(inventory):
    if type(inventory) is not NativeInventory or inventory.profile!=PROFILE:_fail('inventory_invalid')
    return inventory._source_digest
def _inventory(records,versions,tracked=(),acquisition_renewal=None):
    records=tuple(sorted(records,key=lambda r:r.identity))
    if not records or len({r.identity for r in records})!=len(records):_fail('empty_or_duplicate_inventory')
    if sum(len(r.raw)+sum(map(len,r.claims))+sum(map(len,r.gaps)) for r in records)>MAX_TOTAL_BYTES:_fail('total_byte_limit',413)
    digest=_sha(_encoded({'profile':PROFILE,'source_versions':versions,'tracked_job_ids':tracked,
                   'acquisition_renewal':None if acquisition_renewal is None else acquisition_renewal.decode(),
                   'records':[[r.identity,_sha(r.raw),r.classification,
                   [c.decode() for c in r.claims],[g.decode() for g in r.gaps],r.child_references] for r in records]}))
    return NativeInventory(PROFILE,records,digest,True,not any(r.gaps for r in records),versions,tuple(tracked),acquisition_renewal)


def _children(application,record,inventory,historical_children,check):
    if not callable(historical_children):_fail('historical_child_validator_required',503)
    _check(check);answer=historical_children(application,record,inventory=inventory,check=check)
    if (type(answer) is not ChildClosure or answer.record_identity!=record.identity or answer.raw_sha512!=_sha(record.raw)
            or answer.inventory_source_digest!=inventory_source_digest(inventory) or type(answer.child_references) is not tuple
            or len(answer.child_references)>10000):_fail('historical_child_closure_invalid')
    for ref in answer.child_references:_reference(ref)
    if len(set(answer.child_references))!=len(answer.child_references):_fail('historical_child_closure_invalid')
    _check(check);return answer


@_boundary
def scan_native_history(application,*,tracked_job_ids=frozenset(),historical_children,check=None,acquiring=None):
    if type(tracked_job_ids) is not frozenset or any(type(j) is not str or re.fullmatch('job_[a-f0-9]{32}',j) is None for j in tracked_job_ids):_fail('tracked_jobs_invalid')
    if not callable(historical_children):_fail('historical_child_validator_required',503)
    application.assert_operating_lease();_check(check)
    version,sql,repositories,raws,jobs=_sql(application,check)
    evidence,receipts,manual_bodies,physical=_evidence(application,repositories,version,check)
    for raw in raws:
        if raw['kind']=='sql_job':raw['provider_original']=_provider_original(application,jobs[raw['row']['id']],check)
    records=_records(application,raws,evidence,jobs,repositories,receipts,manual_bodies,tracked_job_ids)
    provisional=_inventory(records,(version,),tuple(sorted(tracked_job_ids)));completed=[]
    for record in provisional.records:
        closure=_children(application,record,provisional,historical_children,check)
        completed.append(replace(record,child_references=closure.child_references))
    final=_inventory(completed,(version,),tuple(sorted(tracked_job_ids)))
    if inventory_source_digest(final)!=inventory_source_digest(provisional):_fail('inventory_changed')
    # A second full read is an explicit refusal check, never a writer reconciliation.
    _,again,_,_,_=_sql(application,check)
    renewal = _sql_observation(application, sql, again, acquiring)
    if renewal is not None:
        final = _inventory(final.records, final.source_versions, final.tracked_job_ids, renewal)
    _,_,_,after=_evidence(application,repositories,version,check)
    if physical!=after:_fail('evidence_snapshot_changed')
    return final


@_boundary
def validate_captured_inventory(application,inventory,*,historical_children,check=None):
    """Authenticate/regenerate the complete corpus once, then validate every child graph."""
    if type(inventory) is not NativeInventory:_fail('inventory_invalid')
    if not callable(historical_children):_fail('historical_child_validator_required',503)
    rebuilt=_inventory(inventory.records,inventory.source_versions,inventory.tracked_job_ids,inventory.acquisition_renewal)
    if rebuilt!=inventory:_fail('inventory_binding_invalid')
    _validate_renewal(application, inventory)
    expected=_regenerate(application,inventory,check)
    actual={r.identity:r for r in expected}
    if len(actual)!=len(inventory.records):_fail('captured_semantics_changed')
    for record in inventory.records:
        _check(check)
        if record.identity not in actual or replace(record,child_references=())!=actual[record.identity]:_fail('captured_semantics_changed')
    closures=[]
    for record in inventory.records:
        closure=_children(application,record,inventory,historical_children,check)
        if closure.child_references!=record.child_references:_fail('captured_children_changed')
        closures.append(closure)
    return tuple(closures)


@_boundary
def validate_captured_record(application,record,*,inventory,historical_children,check=None):
    """Explicit single lookup after full-corpus validation; bulk callers use the bulk port."""
    if type(record) is not CapturedNativeRecord or type(inventory) is not NativeInventory or record not in inventory.records:_fail('record_invalid')
    closures=validate_captured_inventory(application,inventory,historical_children=historical_children,check=check)
    return next(value for value in closures if value.record_identity==record.identity)


def _aux(store,value):
    table=value['table'];row=value['row']
    if table not in AUX_COLUMNS or type(row) is not dict or set(row)!=set(AUX_COLUMNS[table]):_fail('auxiliary_shape_invalid')
    identifier=(row['repository_id']+':'+row['execution_key'] if table=='assurance_replay' else
                row['scope_id'] if table=='assurance_history_heads' else row['id'])
    document=_Codec(store).decode_document(row['document'],table=table,column='document',record_id=identifier)
    if type(document) is not dict or any(document.get(k)!=v for k,v in row.items() if k!='document'):_fail('auxiliary_index_mismatch')
    return document


def _receipt_value(application,value):
    file=value['file'];repo=value['repository_id']
    if (type(file) is not dict or set(file)!={'name','mode','size','sha512','raw_base64','aliases'}
            or type(file['name']) is not str or re.fullmatch('[a-f0-9]{32}\\.receipt',file['name']) is None):_fail('captured_file_invalid')
    raw=_unb64(file['raw_base64'])
    if file['mode']!=0o600 or file['size']!=len(raw) or file['sha512']!=_sha(raw) or type(file['aliases']) is not list or len(file['aliases'])>1 or any(type(a) is not str or re.fullmatch(r'\.[a-f0-9]{32}\.tmp',a) is None for a in file['aliases']):_fail('captured_file_binding_invalid')
    identifier=file['name'][:-8]
    receipt=_canonical(application.evidence._decrypt(raw,('AXIOM-RECEIPT-v1:'+repo+':'+identifier).encode()))
    if (type(receipt) is not dict or set(receipt)!={'schema_version','id','repository_id','content_digest','size_bytes','metadata','signature','verification'}
            or receipt['schema_version']!=1 or receipt['id']!=identifier or receipt['repository_id']!=repo
            or type(receipt['metadata']) is not dict or type(receipt['size_bytes']) is not int or receipt['size_bytes']<0
            or type(receipt['content_digest']) is not dict or set(receipt['content_digest'])!={'algorithm','value'}
            or receipt['content_digest']['algorithm']!='sha512'):_fail('captured_receipt_invalid')
    _hex(receipt['content_digest']['value'],128)
    if value['blob_name']!=receipt['content_digest']['value']+'.blob':_fail('captured_blob_binding_invalid')
    return receipt


def _provider_value(job,value):
    provider=value.get('provider_original')
    if job['kind']!='capture_ci_facts' or job['state']!='succeeded':
        if provider is not None:_fail('unexpected_provider_original')
        return None
    if type(provider) is not dict or set(provider)!={'reference','receipt','raw_base64'}:_fail('captured_provider_invalid')
    reference,receipt=provider['reference'],provider['receipt'];result=job['result'];raw=_unb64(provider['raw_base64'])
    if (len(raw)>4*1024*1024 or reference!=result.get('original_reference') or type(receipt) is not dict
            or receipt.get('id')!=reference.get('id') or receipt.get('repository_id')!=job['repository_id']
            or len(raw)!=receipt.get('size_bytes') or receipt.get('content_digest')!={'algorithm':'sha512','value':_sha(raw)}
            or receipt.get('sha256')!=hashlib.sha256(raw).hexdigest()):_fail('captured_provider_binding_invalid')
    from .provider_fact_jobs import receipt_projection
    if any(result.get(k)!=v for k,v in receipt_projection(receipt).items()):_fail('captured_provider_binding_invalid')
    observed=_canonical(raw)
    if (type(observed) is not dict or observed.get('ci')!=result.get('ci')
            or observed.get('profile')!=result.get('observed_profile')
            or type(observed.get('repository')) is not dict
            or repository_identity(observed['repository'])[0]!=job['repository_id']):_fail('captured_provider_context_invalid')
    return observed


def _owned_manual(receipts,bodies,jobs):
    """Fixed ownership links, before the integrator's complete historical graph."""
    from . import native_result_intake as intake
    for (repo,identifier),receipt in receipts.items():
        binding=receipt['metadata'].get('_deterministic_receipt')
        if type(binding) is not dict or binding.get('purpose') not in PURPOSES:continue
        definition,value=_manual(None,receipt,bodies[receipt['content_digest']['value']+'.blob'],jobs)
        if definition=='attempt':
            job=jobs[value['job_id']];starts=[e for e in job['_captured_events'] if e['kind']=='started']
            number=value['runtime_attempt']
            if number>len(starts):_fail('manual_start_event_missing')
            expected=CORES[value['profile']].build_attempt(job={**job,'attempt':number},processing_key=value['processing_key'],
                claim_time=starts[number-1]['timestamp'],phase=value['phase'],outcome=value['outcome'])
            if expected!=value:_fail('manual_attempt_binding_invalid')
            if value['phase']=='finished':
                reference=receipt['metadata'].get('owned_core');target=receipts.get((repo,reference['id']))
                if target is None or intake._ref(target)!=reference:_fail('manual_owned_core_missing')
                record=_canonical(bodies[target['content_digest']['value']+'.blob'])
                if record['processing_key']!=value['processing_key']:_fail('manual_owned_core_invalid')
        elif definition=='conflict':
            target_id=intake._slot_id(repo,'native-manual-record-v1',value['processing_key'],profile=value['profile']);target=receipts.get((repo,target_id))
            if target is None:_fail('manual_conflict_core_missing')
            record=_canonical(bodies[target['content_digest']['value']+'.blob'])
            from .contracts import digest
            if digest(record)!=value['existing_record_digest'] or record['source']['semantic_digest']!=value['existing_semantic_digest']:_fail('manual_conflict_core_invalid')


def _records(application,raws,evidence,jobs,repositories,receipts,manual_bodies,tracked):
    providers={}
    for raw in raws:
        if raw['kind']=='sql_job':
            observed=_provider_value(jobs[raw['row']['id']],raw)
            if observed is not None:
                key=_ci_key(raw['row']['repository_id'],observed.get('ci',{}));old=providers.get(key)
                providers[key]=observed if old is None else old if old==observed else {}
    _owned_manual(receipts,manual_bodies,jobs)
    finished={(repo,value['job_id'],value['runtime_attempt']) for (repo,_),receipt in receipts.items()
              if receipt['metadata'].get('_deterministic_receipt',{}).get('purpose') in ('native-manual-attempt-v1','native-manual-joined-attempt-v1')
              for value in [_canonical(manual_bodies[receipt['content_digest']['value']+'.blob'])] if value['phase']=='finished'}
    records=[]
    for raw in raws:
        if raw['kind']=='repository':records.append(_make(raw,raw['row']['id'],None,'registered_repository'));continue
        if raw['kind']=='sql_aux':records.append(_make(raw,raw['row'].get('repository_id'),None,'authenticated_auxiliary'));continue
        job=jobs[raw['row']['id']]
        claims,gaps=_claims(job,'native-job:'+job['id'],providers) if job['id'] not in tracked else ((),())
        if job['kind'] not in JOB_KINDS:gaps+=(_gap('unknown_native_job_kind',kind=job['kind']),)
        records.append(_make(raw,job['repository_id'],job['id'],'native_'+job['state'],claims,gaps))
    for raw in evidence:
        repo=raw.get('repository_id');classification='physical_blob';gaps=();claims=();source=None
        if raw['kind']=='evidence_receipt':
            identifier=raw['file']['name'][:-8];receipt=receipts[(repo,identifier)];binding=receipt['metadata'].get('_deterministic_receipt')
            classification='retained_evidence_receipt'
            if binding is not None:
                if type(binding) is not dict:_fail('deterministic_binding_invalid')
                if binding.get('purpose') in PURPOSES:
                    definition,value=_manual(application,receipt,manual_bodies[raw['blob_name']],jobs)
                    classification='native_manual_'+definition;source=value.get('job_id')
                    if definition=='record':
                        source=value['source'].get('parent_job_id');parent=jobs.get(source)
                        if parent is None:_fail('manual_parent_missing')
                        if source not in tracked:claims,gaps=_claims(parent,'native-manual:'+repo+':'+identifier,providers)
                    elif definition=='attempt' and value['phase']=='started' and (repo,value['job_id'],value['runtime_attempt']) not in finished:gaps=(_gap('manual_started_attempt_retained'),)
                elif binding.get('purpose') not in ('native-source-lineage-body-v1','native-source-lineage-manifest-v1'):gaps=(_gap('other_native_deterministic_purpose',purpose=str(binding.get('purpose'))),)
        elif not raw['referenced_by']:gaps=(_gap('orphan_blob_retained'),)
        records.append(_make(raw,repo,source,classification,claims,gaps))
    return records


def _regenerate(application,inventory,check):
    if (type(inventory.records) is not tuple or type(inventory.source_versions) is not tuple or len(inventory.source_versions)!=1
            or inventory.source_versions[0] not in (2,3,4) or type(inventory.tracked_job_ids) is not tuple
            or tuple(sorted(set(inventory.tracked_job_ids)))!=inventory.tracked_job_ids):_fail('inventory_shape_invalid')
    for identifier in inventory.tracked_job_ids:
        if type(identifier) is not str or re.fullmatch('job_[a-f0-9]{32}',identifier) is None:_fail('tracked_jobs_invalid')
    version=inventory.source_versions[0];raws=[];evidence=[];repositories={};jobs={};receipts={};bodies={};blob_values={}
    for record in inventory.records:
        _check(check)
        if type(record) is not CapturedNativeRecord or type(record.raw) is not bytes:_fail('record_invalid')
        value=_canonical(record.raw);kind=value.get('kind')
        base={'profile','version','kind','schema_version'}
        extra={'repository':{'row'},'sql_job':{'row','events','approval','provider_original'},
               'sql_aux':{'table','row'},'evidence_receipt':{'repository_id','file','blob_name'},'evidence_blob':{'file','referenced_by'}}
        if kind not in extra or set(value)!=base|extra[kind] or value['profile']!=RAW_PROFILE or type(value['version']) is not int or value['version']!=1 or type(value['schema_version']) is not int or value['schema_version']!=version:_fail('raw_shape_invalid')
        if kind=='repository':
            row=value['row'];repositories[row['id']]=_repository(application.jobs.store,row);raws.append(value)
        elif kind=='sql_job':
            job=_job(application.jobs.store,value)
            if job['id'] in jobs:_fail('job_duplicate')
            jobs[job['id']]=job;raws.append(value)
        elif kind=='sql_aux':
            if version==2 or version==3 and value['table'] not in tuple(AUX_COLUMNS)[:2]:_fail('auxiliary_version_invalid')
            _aux(application.jobs.store,value);raws.append(value)
        elif kind=='evidence_receipt':
            receipt=_receipt_value(application,value);key=(receipt['repository_id'],receipt['id'])
            if key in receipts:_fail('receipt_duplicate')
            receipts[key]=receipt;evidence.append(value)
        else:
            file=value['file']
            if (type(file) is not dict or set(file) not in ({'name','mode','size','sha512','aliases'},{'name','mode','size','sha512','raw_base64','aliases'})
                    or type(file['name']) is not str or re.fullmatch('[a-f0-9]{128}\\.blob',file['name']) is None
                    or file['mode']!=0o600 or type(file['size']) is not int or file['size']<32
                    or type(file['aliases']) is not list or len(file['aliases'])>1
                    or any(type(a) is not str or re.fullmatch(r'\.[a-f0-9]{32}\.tmp',a) is None for a in file['aliases'])):_fail('captured_blob_invalid')
            _hex(file['sha512'],128)
            if file['name'] in blob_values:_fail('blob_duplicate')
            blob_values[file['name']]=value;evidence.append(value)
            if 'raw_base64' in file:
                raw=_unb64(file['raw_base64'])
                if len(raw)!=file['size'] or _sha(raw)!=file['sha512']:_fail('captured_blob_binding_invalid')
                plain=application.evidence._decrypt(raw,('AXIOM-BLOB-v1:sha512:'+file['name'][:-5]).encode())
                if _sha(plain)!=file['name'][:-5]:_fail('captured_blob_binding_invalid')
                bodies[file['name']]=plain
    if any(j['repository_id'] not in repositories for j in jobs.values()) or any(repo not in repositories for repo,_ in receipts):_fail('captured_repository_missing')
    expected_refs={name:[] for name in blob_values}
    for (repo,identifier),receipt in receipts.items():
        name=receipt['content_digest']['value']+'.blob'
        if name not in blob_values:_fail('captured_blob_missing')
        expected_refs[name].append({'repository_id':repo,'receipt_id':identifier})
        binding=receipt['metadata'].get('_deterministic_receipt')
        if type(binding) is dict and binding.get('purpose') in PURPOSES:
            if name not in bodies or len(bodies[name])!=receipt['size_bytes']:_fail('captured_manual_body_missing')
    for name,value in blob_values.items():
        expected=sorted(expected_refs[name],key=lambda x:(x['repository_id'],x['receipt_id']))
        if value['referenced_by']!=expected:_fail('captured_blob_references_invalid')
    return _records(application,raws,evidence,jobs,repositories,receipts,bodies,frozenset(inventory.tracked_job_ids))


@_boundary
def claims_for_result(job,*,provider_original=None):
    """Normalize a trusted proposed result, without asserting SQL finish/admission.

    This is the identical rule set used for captured succeeded jobs. The private
    publisher owns execution, custody and event/head atomicity; callers cannot
    supply this through HTTP. Missing captured provider facts stay explicit gaps.
    """
    if type(job) is not dict or not {'id','kind','repository_id','result'}<=job.keys():_fail('result_job_invalid')
    _text(job['id']);_text(job['kind']);_text(job['repository_id'])
    providers={}
    if provider_original is not None:
        if type(provider_original) is not dict or type(provider_original.get('ci')) is not dict:_fail('provider_facts_invalid')
        if len(_encoded(provider_original))>4*1024*1024:_fail('provider_original_limit',413)
        providers[_ci_key(job['repository_id'],provider_original['ci'])]=provider_original
    return _claims({**job,'state':'succeeded'},'native-job:'+job['id'],providers)
