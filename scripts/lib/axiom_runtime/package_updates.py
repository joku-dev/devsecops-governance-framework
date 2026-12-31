"""Versioned same-store package cutover, with retained A work and explicit B work.

No rollback/remote-effect oracle is implied. Old A writers must reject this
unfamiliar authenticated recovery profile. A missing transition never admits.
"""
from __future__ import annotations

import base64
from contextlib import contextmanager, nullcontext
from copy import deepcopy
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import stat

from . import recovery
from .contracts import RuntimeFault, digest, repository_identity, principal_key
from .crypto import canonical_bytes

PROFILE = 'axiom-runtime-package-update-v1'
CHECKPOINT_PROFILE = 'axiom-runtime-package-update-checkpoint-v1'
PREDECESSOR_PROFILE = 'axiom-runtime-update-predecessor-v1'
MAX_RECORD_BYTES = 8 * 1024**2
MAX_JOBS = 10000
MAX_RECORDS = 1000
PHASES = ('blocked', 'captured', 'restore_verified', 'activated', 'admitted', 'held', 'aborted')
ANCHOR_FIELDS = {'profile', 'update_id', 'phase', 'record', 'intent_reference',
    'transition_reference', 'previous_anchor', 'target_binding', 'source_job_ids', 'marker_prefixes', 'binding_digest'}


def fail(code, status=409):
    raise RuntimeFault('package_update_' + code, status)


def _hex(value, size=128):
    return type(value) is str and re.fullmatch('[a-f0-9]{'+str(size)+'}', value) is not None


def _encoded(value):
    raw = canonical_bytes(value)
    if len(raw) > MAX_RECORD_BYTES: fail('record_limit', 413)
    return raw


def _reference(receipt):
    return {'profile':'axiom-evidence-v1', 'id':receipt['id'],
        'content_digest':receipt['content_digest'],
        'receipt_digest':digest({k:v for k,v in receipt.items() if k != 'verification'})}


def parse_anchor(value):
    from lib.package_update_work import validate_update_record
    if type(value) is not dict or set(value) != ANCHOR_FIELDS: fail('anchor_invalid',503)
    if value['profile'] != PROFILE or not _hex(value['update_id'],32) or value['phase'] not in PHASES:
        fail('anchor_invalid',503)
    record = validate_update_record(value['record'])
    if (record['update_id'] != value['update_id'] or record['phase'] != value['phase']
            or record['intent_reference'] != value['intent_reference']
            or not _hex(value['binding_digest'])
            or value['binding_digest'] != digest({k:v for k,v in value.items() if k!='binding_digest'})):
        fail('anchor_invalid',503)
    identifiers=value['source_job_ids']
    if type(identifiers) is not list or len(identifiers)>MAX_JOBS or identifiers!=sorted(set(identifiers)) or any(not re.fullmatch('job_[a-f0-9]{32}',x) for x in identifiers):fail('anchor_inventory_invalid',503)
    prefixes=value['marker_prefixes']
    if type(prefixes) is not dict or set(prefixes)!=set(identifiers) or any(not _hex(v) for v in prefixes.values()):fail('anchor_prefix_invalid',503)
    previous=value['previous_anchor']
    if previous is not None:
        if (type(previous) is not dict or set(previous)!={'profile','anchor_profile','anchor_digest'}
                or previous['profile']!=PREDECESSOR_PROFILE or previous['anchor_profile'] not in (recovery.PROFILE,PROFILE)
                or not _hex(previous['anchor_digest'])):fail('previous_anchor_invalid',503)
    binding=value['target_binding']
    if (type(binding) is not dict or set(binding)!={'profile','kind','digest'}
            or binding['profile']!='axiom-runtime-content-binding-v1'
            or binding['kind']!='installed-manifest-content' or not _hex(binding['digest'])):
        fail('target_binding_invalid',503)
    for ref in (value['intent_reference'],value['transition_reference']):
        if (type(ref) is not dict or set(ref)!={'profile','id','content_digest','receipt_digest'}
                or ref['profile']!='axiom-evidence-v1' or not _hex(ref['id'],32)
                or ref['content_digest'].get('algorithm')!='sha512'
                or not _hex(ref['content_digest'].get('value')) or not _hex(ref['receipt_digest'])):
            fail('anchor_reference_invalid',503)
    return value


def _marker_events(events):
    return [event for event in events if event['kind'] in ('recovery_required','package_update_required')]


def marker_valid(selected, events, job_id=None):
    """Full authenticated marker prefix, plus this epoch's exact D1 suffix."""
    markers=_marker_events(events)
    if selected is None:return not markers
    if job_id not in selected['marker_prefixes']:return not markers
    if not markers or markers[-1]['kind']!='package_update_required':return False
    return (digest(markers[:-1])==selected['marker_prefixes'][job_id]
        and markers[-1]['data']=={'update_id':selected['update_id'],
            'intent_digest':selected['intent_reference']['content_digest']['value']})


def job_recovery(jobs, session, row, selected, *, executing=False):
    events=jobs._event_headers(session,row)
    if not marker_valid(selected,events,row['id']): fail('anchor_history_mismatch',503)
    if executing: recovery.assert_package(selected['target_binding'])
    if selected['phase']!='admitted':
        return {'state':'blocked','reason':'package_update_admission_required','checkpoint_id':selected['update_id']}
    if any(e['kind']=='package_update_required' for e in events):
        return {'state':'held','reason':'package_update_reprepare_required','checkpoint_id':selected['update_id']}
    return None


def _authority(config, actor):
    from .bootstrap import configured_policy
    config=recovery._current(config)
    policy=configured_policy(config);issuer=config['oidc']['issuer']
    subjects=[subject for subject in config['oidc'].get('grants',{}) if principal_key(issuer,subject)==actor]
    if len(subjects)!=1: fail('operator_authority_required',403)
    principal=policy.principal({'sub':subjects[0]},issuer)
    if not all(principal.permits(repository_identity(r)[0],'operator') for r in config['repositories']):
        fail('operator_authority_required',403)
    return principal


@contextmanager
def _operator(config, actor, *, writable=False):
    principal=_authority(config,actor)
    with recovery._operator(config,principal.subject,writable=writable) as (app,lease):
        app.operator_configuration=lambda:recovery._current(config)
        yield app,lease
        _authority(config,actor)


def _config(app, actor):
    app.assert_operating_lease()
    getter=getattr(app,'operator_configuration',None)
    if not callable(getter):fail('application_configuration_unavailable',503)
    config=getter()
    principal=_authority(config,actor)
    actual={r['id'] for r in app.jobs.repositories()}
    if actual!={repository_identity(r)[0] for r in config['repositories']}:
        fail('configuration_repository_mismatch',403)
    return config,principal


def _installed(root, trust, *, expected=None):
    from . import packaging
    path=Path(root)
    if not path.is_absolute(): fail('absolute_package_root_required')
    return packaging.verify_installed(path,packaging.load_trust_registry(trust),expected_release_id=expected)


def _content_binding(root):
    """Same content algorithm as recovery.package_binding, without loaded-code claims."""
    from . import packaging
    root=Path(root)
    manifest=packaging._json((root/packaging.MANIFEST_NAME).read_bytes())
    files=packaging._validate_manifest(manifest)
    records={name:recovery._file_hash(root/name) for name in sorted(files)}
    for name in (packaging.MANIFEST_NAME,packaging.SIGNATURE_NAME): records[name]=recovery._file_hash(root/name)
    return {'profile':'axiom-runtime-content-binding-v1','kind':'installed-manifest-content','digest':digest(records)}


def _controller(private,config):
    _assert_intent_configuration(config,private)
    actual=_installed(recovery.ROOT,private['trust_registry'],expected=private['pair']['target']['release_id'])
    recovery.assert_package(private['target_binding'])
    return actual


def _selected(app, update_id=None, *, session=None):
    if session is None:
        with app.jobs.store.transaction(write=False) as selected:
            recovery.assert_anchor_closure(app.jobs,selected)
            return _selected(app,update_id,session=selected)
    values=[]
    for row in session.execute('SELECT id,document FROM axiom_runtime_repositories ORDER BY id').fetchall():
        document=app.jobs.store.decode_document(row['document'],table='repositories',column='document',record_id=row['id'])
        values.append(recovery.anchor(document))
    if not values or any(v is None or v.get('profile')!=PROFILE for v in values): fail('gate_required')
    if any(v!=values[0] for v in values): fail('global_anchor_mismatch',503)
    value=parse_anchor(values[0])
    if update_id is not None and value['update_id']!=update_id: fail('update_not_found',404)
    return value


def _receipt(app, repo, ref):
    raw,receipt=app.evidence.get(repo,ref['id'])
    if _reference(receipt)!=ref: fail('record_reference_changed',503)
    if len(raw)>MAX_RECORD_BYTES:fail('record_limit',413)
    if not _managed_slot(repo,receipt):fail('record_namespace_invalid',503)
    value=json.loads(raw)
    if canonical_bytes(value)!=raw:fail('record_noncanonical',503)
    return value


def _resume_link_receipt(evidence, directory, name, aad, expected, *, body_verified):
    """Recover only a complete pre-link write under both deterministic locks.

    An interrupted replacement already has an authenticated intent, a submitted
    job and its exact encrypted link body. The temporary filename proves nothing.
    Never sweep partials, open a FIFO for blocking reads, or replace a final file.
    """
    from .evidence import EvidenceError
    candidates = [n for n in os.listdir(directory) if n.endswith('.tmp')]
    if not candidates:
        return False
    if (not body_verified or len(candidates) != 1
            or not re.fullmatch(r'\.[a-f0-9]{32}\.tmp', candidates[0])):
        fail('replacement_temporary_invalid', 503)
    temporary = candidates[0]
    try:
        # Keep the authenticated inode open across the no-clobber publication.
        info = os.stat(temporary, dir_fd=directory, follow_symlinks=False)
        evidence._assert_private(info)
        if stat.S_IMODE(info.st_mode) != 0o600 or info.st_size != len(expected) + 32:
            fail('replacement_temporary_invalid', 503)
        flags = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
        with os.fdopen(os.open(temporary, flags, dir_fd=directory), 'rb') as stream:
            def identity():
                current = os.fstat(stream.fileno())
                named = os.stat(temporary, dir_fd=directory, follow_symlinks=False)
                if evidence._deterministic_stat(current) != evidence._deterministic_stat(named):
                    fail('replacement_temporary_invalid', 503)
                return evidence._deterministic_stat(current)
            original = evidence._deterministic_stat(info)
            if identity() != original:
                fail('replacement_temporary_invalid', 503)
            raw = stream.read(info.st_size + 1)
            if len(raw) != info.st_size or evidence._decrypt(raw, aad) != expected or identity() != original:
                fail('replacement_temporary_invalid', 503)
            os.link(temporary, name, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
            os.fsync(directory)
            stream.seek(0)
            if stream.read(info.st_size + 1) != raw:
                fail('replacement_temporary_invalid', 503)
            evidence._deterministic_unlink_alias(directory, (name, temporary, identity()))
            return True
    except (EvidenceError, OSError):
        fail('replacement_temporary_invalid', 503)


def _put(app, repo, update_id, slot, value):
    """Own deterministic AEAD slot, existing v1 AAD; no native namespace spoofing.

    Reconcile fully authenticated aliases. Replacement links also resume their
    single exact pre-link receipt. Unknown/torn temporaries remain visible.
    Managed writers are excluded by EX or the caller's short DB gate fence.
    """
    evidence=app.evidence;raw=_encoded(value);identifier=digest([PROFILE,repo,update_id,slot])[:32]
    metadata={'profile':PROFILE,'update_id':update_id,'slot':slot}
    receipt={'schema_version':1,'id':identifier,'repository_id':repo,
        'content_digest':{'algorithm':'sha512','value':hashlib.sha512(raw).hexdigest()},'size_bytes':len(raw),
        'metadata':metadata,'signature':None,
        'verification':{'content':'sha512_verified','signature':'unsigned','provenance':'unverified'}}
    receipts=evidence._receipts(repo,create=True);blobs=evidence._storage('blobs')
    try:
        with evidence._deterministic_lock(receipts),evidence._deterministic_lock(blobs):
            if len(os.listdir(receipts))+4>9000 or len(os.listdir(blobs))+4>10000:fail('receipt_capacity',413)
            name=identifier+'.receipt';aad=('AXIOM-RECEIPT-v1:'+repo+':'+identifier).encode()
            old,alias=evidence._deterministic_read(receipts,name,MAX_RECORD_BYTES+1024*1024)
            if old is not None:
                retained=json.loads(evidence._decrypt(old,aad))
                if retained!=receipt:fail('record_slot_conflict',503)
                body,bodyalias=evidence._deterministic_blob(blobs,retained['content_digest'],len(raw),MAX_RECORD_BYTES)
                if body!=raw:fail('record_slot_conflict',503)
                if alias:evidence._deterministic_unlink_alias(receipts,alias)
                if bodyalias:evidence._deterministic_unlink_alias(blobs,bodyalias)
                return _reference(retained)
            blobname=receipt['content_digest']['value']+'.blob'
            oldblob,blob_alias=evidence._deterministic_read(blobs,blobname,MAX_RECORD_BYTES+32)
            if oldblob is not None:
                content=evidence._decrypt(oldblob,('AXIOM-BLOB-v1:sha512:'+receipt['content_digest']['value']).encode())
                if content!=raw:fail('record_blob_conflict',503)
            encoded = canonical_bytes(receipt)
            if (re.fullmatch(r'replacement:job_[a-f0-9]{32}:link', slot)
                    and _resume_link_receipt(evidence, receipts, name, aad, encoded,
                                             body_verified=oldblob is not None and not blob_alias)):
                return _reference(receipt)
            if blob_alias:evidence._deterministic_unlink_alias(blobs,blob_alias)
            if oldblob is None:
                evidence._atomic_write(blobs,blobname,evidence._encrypt(raw,('AXIOM-BLOB-v1:sha512:'+receipt['content_digest']['value']).encode()))
            evidence._atomic_write(receipts,name,evidence._encrypt(encoded,aad))
            return _reference(receipt)
    finally:os.close(blobs);os.close(receipts)


def _intent(app, selected):
    repo=sorted(r['id'] for r in app.jobs.repositories())[0]
    value=_receipt(app,repo,selected['intent_reference'])
    from lib.package_update_work import validate_update_record
    validate_update_record(value['record'])
    private=value['private']
    if (value['record']['record_type']!='intent' or value['record']['update_id']!=selected['update_id']
            or value['record']['pair']!=selected['record']['pair'] or private['target_binding']!=selected['target_binding']):
        fail('intent_binding_invalid',503)
    if value['record']['s0_digest']!=digest(private['s0']) or sorted(private['s0']['jobs'])!=selected['source_job_ids']:
        fail('intent_inventory_invalid',503)
    if {identifier:row['marker_prefix_digest'] for identifier,row in private['s0']['jobs'].items()}!=selected['marker_prefixes']:
        fail('intent_prefix_invalid',503)
    _schema_receipt(private, value['record'])
    previous=private.get('previous_anchor')
    if _predecessor_descriptor(previous)!=selected['previous_anchor']:fail('predecessor_binding_invalid',503)
    return repo,value['record'],private


def validate_snapshot(application, *, check=lambda:None):
    """Historical update records/marker closure, never today's package/grants."""
    with application.jobs.store.transaction(write=False) as session:
        recovery.assert_anchor_closure(application.jobs,session)
        rows=session.execute('SELECT id,document FROM axiom_runtime_repositories').fetchall()
        values=[recovery.anchor(application.jobs.store.decode_document(r['document'],table='repositories',column='document',record_id=r['id'])) for r in rows]
    updates=[v for v in values if v is not None and v.get('profile')==PROFILE]
    if not updates:return
    if len(updates)!=len(values) or any(v!=updates[0] for v in updates):fail('global_anchor_mismatch',503)
    _validate_anchor_history(application,updates[0],check=check,seen=set())


def _validate_anchor_history(application,selected,*,check,seen):
    from lib.package_update_work import validate_update_record,TRANSITIONS
    parse_anchor(selected);repo,intent,private=_intent(application,selected)
    identity='epoch:'+selected['update_id']
    if identity in seen or len(seen)>=MAX_RECORDS:fail('predecessor_cycle',503)
    seen.add(identity)
    ref=selected['transition_reference'];latest=selected['record']
    while ref!=selected['intent_reference']:
        check();identity='receipt:'+ref['id']
        if identity in seen or len(seen)>=MAX_RECORDS:fail('transition_chain_invalid',503)
        seen.add(identity);record=_receipt(application,repo,ref);validate_update_record(record)
        if record!=latest or record['pair']!=intent['pair'] or record['s0_digest']!=intent['s0_digest'] or record['intent_reference']!=selected['intent_reference']:
            fail('transition_chain_invalid',503)
        prior=record['previous_reference']
        if prior==selected['intent_reference']:
            if record['phase']!='blocked':fail('transition_chain_invalid',503)
            break
        previous=_receipt(application,repo,prior)
        if record['phase'] not in TRANSITIONS.get(previous['phase'],()):fail('transition_chain_invalid',503)
        latest=previous;ref=prior
    # Every old full event prefix, including terminal work, remains historical
    # custody. Later normal cancellation/fresh epoch suffixes are not rewritten.
    with application.jobs.store.transaction(write=False) as session:
        for identifier,old in private['s0']['jobs'].items():
            check();row=application.jobs._row(session,identifier)
            events=application.jobs._events(session,row);count=old['event_count']
            if digest(events[:count])!=old['events_digest'] or len(events)<=count:fail('historical_event_prefix_changed',503)
            marker=events[count]
            if marker['kind']!='package_update_required' or marker['data']!={'update_id':selected['update_id'],'intent_digest':selected['intent_reference']['content_digest']['value']}:
                fail('historical_marker_changed',503)
            body=digest({k:row[k] for k in ('id','kind','repository_id','actor','payload','result','idempotency_key','request_digest','plan_digest','header','created_at')})
            if body!=old['body_identity']:fail('historical_body_changed',503)
    previous=private['previous_anchor']
    migration = _schema_receipt(private, intent)
    if previous is not None:
        if previous['profile']==PROFILE:
            if (previous['phase']!='admitted' and not migration) or intent['pair']['source']['release_id']!=previous['record']['pair']['target']['release_id']:
                fail('predecessor_package_mismatch',503)
            _validate_anchor_history(application,previous,check=check,seen=seen)
        else:
            recovery.anchor({recovery.ANCHOR:previous})
            if previous['state']!='admitted' and not migration:fail('predecessor_not_admitted',503)


def _inventory(app,config,lease):
    """Authenticate bodies before EX capture; never used in a worker DB fence."""
    from . import snapshots as legacy,streaming_snapshots as streams
    jobs={};tables={}
    with app.jobs.store.transaction(write=False) as session:
        recovery.assert_anchor_closure(app.jobs,session)
        rows=session.execute('SELECT * FROM axiom_runtime_jobs ORDER BY id').fetchmany(MAX_JOBS+1)
        if len(rows)>MAX_JOBS:fail('job_inventory_limit',413)
        for row in rows:
            app.jobs._validate_header(row);app.jobs._validate_state(session,row);app.jobs._approval(session,row)
            events=app.jobs._events(session,row)
            jobs[row['id']]={'state':row['state'],'kind':row['kind'],'repository_id':row['repository_id'],
                'actor':row['actor'],'attempt':row['attempt'],'request_digest':row['request_digest'],
                'plan_digest':row['plan_digest'],'result_digest':digest(row['result']),
                'events_digest':digest(events),'event_count':len(events),'marker_prefix_digest':digest(_marker_events(events)),
                'immutable_digest':digest({k:row[k] for k in row.keys() if k!='state_document'}),
                'body_identity':digest({k:row[k] for k in ('id','kind','repository_id','actor','payload','result','idempotency_key','request_digest','plan_digest','header','created_at')})}
    version=app.jobs.store.schema_version
    with legacy._source_database(config,lease,version) as (db,_):
        for table in legacy.schema_for(version)[1]:
            if table=='axiom_runtime_sessions':continue
            h=hashlib.sha512();count=0
            for raw in streams._rows(db,table,streams._limits(config),config['database']['driver'],True,schema_version=version):
                h.update(len(raw).to_bytes(8,'big'));h.update(raw);count+=1
            tables[table]={'rows':count,'digest':h.hexdigest()}
    files={}
    for name,stream,info in streams._files(lease.root_fd,streams._limits(config),True):
        h=hashlib.sha512()
        while raw:=stream.read(1024**2):h.update(raw)
        files[name]={'size':info.st_size,'sha512':h.hexdigest()}
    result={'tables':tables,'files':files,'jobs':jobs,'repositories':app.jobs.repositories()}
    _encoded(result)
    return result


def _stamp(value):return digest(value)


def _predecessor_descriptor(prior):
    if prior is None:return None
    if type(prior) is not dict or prior.get('profile') not in (PROFILE,recovery.PROFILE):fail('previous_anchor_invalid',503)
    return {'profile':PREDECESSOR_PROFILE,'anchor_profile':prior['profile'],'anchor_digest':digest(prior)}


def _anchor(record,intent_ref,transition_ref,prior,binding,source_job_ids,marker_prefixes):
    # Transition callers already have the compact descriptor; initial callers
    # supply the full exact predecessor before it is retained in intent content.
    previous=deepcopy(prior) if prior is not None and prior.get('profile')==PREDECESSOR_PROFILE else _predecessor_descriptor(prior)
    value={'profile':PROFILE,'update_id':record['update_id'],'phase':record['phase'],
        'record':record,'intent_reference':intent_ref,'transition_reference':transition_ref,
        'previous_anchor':previous,'target_binding':binding,'source_job_ids':sorted(source_job_ids),
        'marker_prefixes':deepcopy(marker_prefixes)}
    value['binding_digest']=digest(value)
    return parse_anchor(value)


def _write_anchor(app,expected,selected,*,actor,initial=False,frontier=None,files=None,_session=None):
    """DB-first fence; bounded file metadata and event headers, no foreign bodies."""
    with (app.jobs.store.transaction() if _session is None else nullcontext(_session)) as session:
        recovery.assert_anchor_closure(app.jobs,session)
        rows=session.execute('SELECT id,document FROM axiom_runtime_repositories ORDER BY id'+session.lock_row).fetchall()
        _authority(app.operator_configuration(),actor);app.assert_operating_lease()
        if frontier is not None and _frontier(app,session=session)!=frontier:fail('inventory_changed')
        if files is not None and _file_token(app,app.operator_configuration())!=files:fail('retained_file_changed')
        for row in rows:
            document=app.jobs.store.decode_document(row['document'],table='repositories',column='document',record_id=row['id'])
            if recovery.anchor(document)!=expected:fail('phase_changed')
        for row in rows:
            document=app.jobs.store.decode_document(row['document'],table='repositories',column='document',record_id=row['id'])
            document[recovery.ANCHOR]=selected
            encoded=app.jobs.store.encode_document(document,table='repositories',column='document',record_id=row['id'])
            session.execute('UPDATE axiom_runtime_repositories SET document=? WHERE id=?',(encoded,row['id']))
        if initial:
            identifiers=session.execute('SELECT id FROM axiom_runtime_jobs ORDER BY id').fetchmany(MAX_JOBS+1)
            if len(identifiers)>MAX_JOBS or [row['id'] for row in identifiers]!=selected['source_job_ids']:fail('job_inventory_changed',409)
            for row in identifiers:
                app.jobs._append_package_update_marker(session,row['id'],update_id=selected['update_id'],
                    intent_digest=selected['intent_reference']['content_digest']['value'],actor=actor)
        session._recovery_closure_checked=False
        recovery.assert_anchor_closure(app.jobs,session)
        _authority(app.operator_configuration(),actor);app.assert_operating_lease()
        if files is not None and _file_token(app,app.operator_configuration())!=files:fail('retained_file_changed')


def _transition(app, selected, phase, actor, *, s1=None,checkpoint=None,restore=None):
    from lib.package_update_work import TRANSITIONS,validate_update_record
    if phase not in TRANSITIONS.get(selected['phase'],()):fail('phase_transition_invalid')
    repo,intent,private=_intent(app,selected)
    principal=_authority(app.operator_configuration(),actor)
    record={**deepcopy(selected['record']),'phase':phase,'actor':{'issuer':principal.issuer,'subject':principal.subject},
        'previous_reference':selected['transition_reference']}
    if s1 is not None:record['s1_digest']=s1
    if checkpoint is not None:record['checkpoint']=checkpoint
    if restore is not None:record['restore']=restore
    validate_update_record(record)
    frontier=_frontier(app)
    ref=_put(app,repo,selected['update_id'],'transition:'+phase+':'+selected['transition_reference']['id'],record)
    if selected['phase']!='admitted':_verify_retained(app,app.operator_configuration(),app.runtime_lease,selected,private,extra_refs=[ref])
    files=_file_token(app,app.operator_configuration())
    target=_anchor(record,selected['intent_reference'],ref,selected['previous_anchor'],selected['target_binding'],selected['source_job_ids'],selected['marker_prefixes'])
    _write_anchor(app,selected,target,actor=actor,frontier=frontier,files=files)
    return target


def plan(config, *, actor,source_root,target_root,trust_registry,operation_key):
    from lib.package_update_work import validate_update_record
    if type(operation_key) is not str or not 1<=len(operation_key)<=128:fail('operation_key_invalid')
    source=_installed(source_root,trust_registry);target=_installed(target_root,trust_registry)
    if source['release_id']==target['release_id']:fail('distinct_packages_required')
    if Path(target_root).resolve()!=recovery.ROOT.resolve():fail('installed_target_controller_required')
    binding=_content_binding(target_root);recovery.assert_package(binding)
    with _operator(config,actor,writable=True) as (app,lease):
        principal=_authority(config,actor)
        with app.jobs.store.transaction(write=False) as session:
            prior=[]
            for row in session.execute('SELECT id,document FROM axiom_runtime_repositories ORDER BY id').fetchall():
                prior.append(recovery.anchor(app.jobs.store.decode_document(row['document'],table='repositories',column='document',record_id=row['id'])))
        if not prior or any(p!=prior[0] for p in prior):fail('global_anchor_mismatch')
        if prior[0] is not None:
            if prior[0]['profile']==PROFILE:
                if prior[0]['phase']!='admitted':fail('source_not_admitted')
                if prior[0]['record']['pair']['target']['release_id']!=source['release_id']:fail('source_release_mismatch')
                validate_snapshot(app,check=lease.assert_current)
            elif prior[0]['state']!='admitted':fail('source_not_admitted')
        repo=sorted(r['id'] for r in app.jobs.repositories())[0]
        resumed=_preanchor_intent(app,config,lease,repo,actor,digest(operation_key),{'source':{'release_id':source['release_id']},'target':{'release_id':target['release_id']}})
        if resumed is not None:
            record,private,ref=resumed
            blocked={**record,'record_type':'transition','phase':'blocked','intent_reference':ref,'previous_reference':ref}
            transition=_put(app,repo,record['update_id'],'transition:blocked',blocked)
            selected=_anchor(blocked,ref,transition,prior[0],binding,private['s0']['jobs'],{i:v['marker_prefix_digest'] for i,v in private['s0']['jobs'].items()})
            frontier,files=_verify_pre_gate(app,config,lease,private['s0'],[ref,transition])
            _write_anchor(app,prior[0],selected,actor=actor,initial=True,frontier=frontier,files=files)
            return _public(app,selected)
        s0=_inventory(app,config,lease);s0digest=_stamp(s0)
        deployment=recovery.source_binding(config,lease)
        pair={'source':{'release_id':source['release_id']},'target':{'release_id':target['release_id']}}
        update_id=digest([PROFILE,pair,s0digest,actor,digest(operation_key),deployment])[:32]
        record={'schema_version':1,'profile':PROFILE,'record_type':'intent','update_id':update_id,'phase':None,
            'actor':{'issuer':principal.issuer,'subject':principal.subject},'operation_key_digest':digest(operation_key),
            'deployment_identity':deployment,'pair':pair,'s0_digest':s0digest,'s1_digest':None,
            'intent_reference':None,'previous_reference':None,'checkpoint':None,'restore':None}
        validate_update_record(record)
        private={'pair':pair,'source_root':str(Path(source_root).resolve()),'target_root':str(Path(target_root).resolve()),
            'trust_registry':str(Path(trust_registry).resolve()),'target_binding':binding,'s0':s0,'issuer':principal.issuer,'critical_config_digest':_critical_config(config),'previous_anchor':deepcopy(prior[0])}
        repo=sorted(r['id'] for r in app.jobs.repositories())[0]
        # Exact prepublication recheck, then only these authenticated own slots
        # and D1 marker suffixes may change; EX excludes all managed writers.
        if _inventory(app,config,lease)!=s0:fail('source_changed')
        ref=_put(app,repo,update_id,'intent',{'record':record,'private':private})
        blocked={**record,'record_type':'transition','phase':'blocked','intent_reference':ref,'previous_reference':ref}
        validate_update_record(blocked)
        transition=_put(app,repo,update_id,'transition:blocked',blocked)
        selected=_anchor(blocked,ref,transition,prior[0],binding,s0['jobs'],{i:v['marker_prefix_digest'] for i,v in s0['jobs'].items()})
        frontier,files=_verify_pre_gate(app,config,lease,s0,[ref,transition])
        _write_anchor(app,prior[0],selected,actor=actor,initial=True,frontier=frontier,files=files)
        return _public(app,selected)


def _public(app, selected):
    record=selected['record']
    return {'profile':PROFILE,'update_id':selected['update_id'],'phase':selected['phase'],
        'pair':record['pair'],'s0_digest':record['s0_digest'],'s1_digest':record['s1_digest'],
        'checkpoint':record['checkpoint'],'restore':record['restore'],
        'rollback_allowed':False,'admitted':selected['phase']=='admitted'}


def _file_digest(path):
    path=Path(path);info=path.lstat()
    if not path.is_absolute() or path.is_symlink() or info.st_nlink!=1:fail('checkpoint_file_invalid')
    h=hashlib.sha512()
    with path.open('rb') as stream:
        while raw:=stream.read(1024**2):h.update(raw)
    after=path.stat()
    if (info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)!=(after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns):fail('checkpoint_changed')
    return {'content_digest':h.hexdigest(),'size_bytes':info.st_size}


def capture(config, *,actor,update_id,destination,encryption_key_base64,key_id,private_key_path,trust_registry):
    from . import streaming_snapshots as streams
    from .crypto import CryptographySigner
    from .packaging import load_trust_registry
    from .snapshot_closure import validate_closure
    with _operator(config,actor,writable=True) as (app,lease):
        selected=_selected(app,update_id)
        if selected['phase']!='blocked':fail('capture_phase_invalid')
        repo,intent,private=_intent(app,selected);_controller(private,config)
        _verify_retained(app,config,lease,selected,private)
        key=base64.b64decode(encryption_key_base64,validate=True);signer=CryptographySigner(load_trust_registry(trust_registry))
        if Path(destination).exists():
            streams.reconcile_update_publication(config,destination,encryption_key=key,verifier=signer,update_id=update_id,intent_reference=selected['intent_reference'],key_id=key_id,validate_closure=validate_closure)
            result=streams.inspect_update_checkpoint(config,destination,encryption_key=key,verifier=signer,validate_closure=validate_closure)
            context=result['context'];s1=context['source_state_digest']
            if (context['signing_key_id']!=key_id or context['update_id']!=update_id or context['intent_reference']!=selected['intent_reference']
                    or context['pair']!=selected['record']['pair'] or context['s0_digest']!=selected['record']['s0_digest']):fail('checkpoint_binding_invalid')
        else:
            s1=streams.source_state_digest(config,lease,update=True)
            context=streams.update_checkpoint_context(config,update_anchor=selected,state_digest=s1,signing_key_id=key_id)
            result=streams.backup_update_checkpoint(config,destination,update_context=context,
                encryption_key=key,signer=signer,key_id=key_id,private_key_path=private_key_path,validate_closure=validate_closure,_lease=lease)
        facts={**_file_digest(destination),'context_digest':digest(context)}
        selected=_transition(app,selected,'captured',actor,s1=s1,checkpoint=facts)
        return {**_public(app,selected),'context':context,'capture':result}


def verify_restore(config, *,actor,update_id,bundle_path,verification_config,encryption_key_base64,trust_registry):
    from . import streaming_snapshots as streams
    from .bootstrap import load_config
    from .crypto import CryptographySigner
    from .packaging import load_trust_registry
    from .snapshot_closure import validate_closure
    target=load_config(verification_config)
    if target['state_root']==config['state_root'] or target['database'].get('dsn') is not None and target['database'].get('dsn')==config['database'].get('dsn'):
        fail('fresh_verification_destination_required')
    with _operator(config,actor,writable=True) as (app,lease):
        selected=_selected(app,update_id)
        if selected['phase']!='captured':fail('verify_phase_invalid')
        repo,intent,private=_intent(app,selected);_controller(private,config)
        _verify_retained(app,config,lease,selected,private)
        facts=_file_digest(bundle_path)
        if any(facts[k]!=selected['record']['checkpoint'][k] for k in facts):fail('checkpoint_binding_invalid')
        verifier=CryptographySigner(load_trust_registry(trust_registry))
        with streams._open_bundle(bundle_path) as source:
            magic=streams._read_exact(source,len(streams.UPDATE_MAGIC))
            if magic!=streams.UPDATE_MAGIC:fail('checkpoint_profile_invalid')
            import struct
            length=struct.unpack('>I',streams._read_exact(source,4))[0]
            if not 1<=length<=streams.MAX_HEADER_BYTES:fail('checkpoint_header_invalid')
            header=streams._json(streams._read_exact(source,length));context=header['context']
        if digest(context)!=selected['record']['checkpoint']['context_digest'] or context['update_id']!=update_id:
            fail('checkpoint_context_invalid')
        inspected=streams.inspect_update_checkpoint(target,bundle_path,encryption_key=base64.b64decode(encryption_key_base64,validate=True),verifier=verifier,validate_closure=validate_closure)
        if Path(target['state_root']).is_dir() and set(Path(target['state_root']).iterdir()):
            result=inspected
        else:
            result=streams.restore_update_checkpoint(target,bundle_path,expected_context=context,
            encryption_key=base64.b64decode(encryption_key_base64,validate=True),verifier=verifier,validate_closure=validate_closure)
        # Restored S1 is checked without stage_gate or a writable startup repair.
        with _operator(target,actor) as (restored,restored_lease):
            actual=streams.source_state_digest(target,restored_lease,update=True)
            validate_snapshot(restored)
            if actual!=context['source_state_digest']:fail('restored_state_mismatch')
        proof={'checkpoint_digest':facts['content_digest'],'s1_digest':actual,'closure_digest':digest([context,result['jobs'],result['files']])}
        selected=_transition(app,selected,'restore_verified',actor,restore=proof)
        return _public(app,selected)


def _live(app,update_id,actor,check):
    check();config,principal=_config(app,actor);selected=_selected(app,update_id)
    repo,intent,private=_intent(app,selected);_controller(private,config)
    lease=app.runtime_lease
    if recovery.source_binding(config,lease)!=intent['deployment_identity']:fail('deployment_changed')
    _assert_intent_configuration(config,private)
    validate_snapshot(app,check=check)
    if selected['phase']!='admitted':_verify_retained(app,config,lease,selected,private)
    return config,selected,repo,intent,private


def _validated_source_work(application,private,job_id):
    """One authenticated row/events/approval snapshot; no old execution grant.

    Current cancel/revoke suffixes may change display state, never S0 work
    identity, public inputs or disposition. Active/unknown S0 is not replayable.
    """
    from lib.package_update_work import project_request,validate_disposition
    from .contracts import MUTATING_KINDS
    old=private['s0']['jobs'].get(job_id)
    if old is None:fail('source_job_not_in_inventory',404)
    with application.jobs.store.transaction(write=False) as session:
        row=application.jobs._row(session,job_id)
        payload=application.jobs._validate_header(row);application.jobs._validate_state(session,row)
        if any(row[key]!=old[key] for key in ('kind','repository_id','actor','attempt','request_digest','plan_digest')):
            fail('source_job_changed')
        events=application.jobs._events(session,row)
        approval=application.jobs._approval(session,row)
        count=old['event_count']
        if digest(events[:count])!=old['events_digest']:fail('source_job_changed')
        job=dict(row);job['payload']=payload
        source=old['state'];actual=row['state']
        if actual!=source:
            suffix=events[count:];last=suffix[-1] if suffix else None
            revoked=(row['kind'] in MUTATING_KINDS and approval is not None
                and approval['revoked_at'] is not None and last is not None
                and last['kind']=='approval_revoked'
                and last['data'].get('approval_digest')==digest(application.jobs._approval_values(row,approval)))
            if source in ('queued','awaiting_approval') and actual=='cancelled' and row['cancellation_requested'] and last is not None and last['kind']=='cancelled':
                pass  # Existing cancelled projection keeps authenticated S0 state.
            elif source=='queued' and actual=='awaiting_approval' and revoked:
                source=actual  # Same S0 disposition; do not invent a new DTO state pair.
            elif source=='running' and actual=='cancellation_requested' and row['cancellation_requested'] and last is not None and (last['kind']=='cancellation_requested' or revoked):
                source=actual  # Display only; active S0 remains ineligible below.
            else:fail('source_state_changed')
        original=project_request({**job,'state':old['state']})
        projection=project_request({**job,'state':source})
        if any(projection[key]!=original[key] for key in ('disposition','reason_code','public_request','dependencies','source_payload_digest')):
            fail('source_disposition_changed')
        if actual!=source:projection.update(source_state=source,state=actual)
        validate_disposition(projection)
        return job,projection


def application_status(application, update_id=None, *,actor,limit=20,cursor=None,check=lambda:None):
    config,principal=_config(application,actor)
    selected=_selected(application,update_id)
    repo,intent,private=_intent(application,selected);_controller(private,config)
    validate_snapshot(application,check=check)
    result=_public(application,selected)
    # Bounded, body-free public projections; private payloads are never returned.
    from lib.package_update_work import project_request,public_work
    if type(limit) is not int or not 1<=limit<=100:fail('page_limit_invalid',400)
    after=''
    aad=canonical_bytes([PROFILE,'public-work-cursor',actor,selected['update_id'],selected['binding_digest']])
    if cursor is not None:
        if type(cursor) is not str or len(cursor)>2048:fail('cursor_invalid',400)
        try:
            after=json.loads(application.evidence._decrypt(base64.urlsafe_b64decode(cursor+'='*(-len(cursor)%4)),aad))['after']
        except Exception:fail('cursor_invalid',400)
        if after not in private['s0']['jobs']:fail('cursor_invalid',400)
    work=[]
    links=_replacement_links(application,selected,private,actor)
    identifiers=[identifier for identifier in sorted(private['s0']['jobs']) if identifier>after]
    consumed=0
    for identifier in identifiers[:limit]:
        old=private['s0']['jobs'][identifier]
        check();job,projection=_validated_source_work(application,private,identifier)
        row=public_work(projection)
        if identifier in links:row['new_job_id']=links[identifier]['new_job_id']
        candidate={**result,'work':[*work,row],'next_cursor':'x'*2048,'total_work_count':len(private['s0']['jobs'])}
        if len(canonical_bytes(candidate))>256*1024:
            if not work:fail('public_row_limit',413)
            break
        work.append(row);consumed+=1
    next_cursor=None
    if len(identifiers)>consumed:
        next_cursor=base64.urlsafe_b64encode(application.evidence._encrypt(canonical_bytes({'after':identifiers[consumed-1]}),aad)).decode().rstrip('=')
    result.update(work=work,next_cursor=next_cursor,total_work_count=len(private['s0']['jobs']))
    if len(canonical_bytes(result))>256*1024:fail('public_page_limit',413)
    return result


def application_admit(application, update_id, *,actor,check=lambda:None):
    config,selected,repo,intent,private=_live(application,update_id,actor,check)
    if selected['phase']=='admitted':return _public(application,selected)
    if selected['phase']!='activated' or selected['record']['restore'] is None:fail('admission_phase_invalid')
    _authority(config,actor);check()
    selected=_transition(application,selected,'admitted',actor)
    return _public(application,selected)


def verified_update_context(application, update_id, *,actor,selection=None,check=lambda:None):
    from .package_update_requests import VerifiedUpdateContext
    config,selected,repo,intent,private=_live(application,update_id,actor,check)
    if selected['phase']!='admitted':fail('admission_required')
    class Context(VerifiedUpdateContext):
        @property
        def dependency_map(self):return _dependency_map(application,selected,private,actor,selection)
        def target_identity(self):
            _live(application,update_id,actor,check)
            return {'update_id':update_id,'release_id':intent['pair']['target']['release_id']}
        def authorize_old_job(self,job_id,actualactor):
            if actualactor!=actor:fail('actor_context_mismatch',403)
            _live(application,update_id,actor,check)
            old=private['s0']['jobs'].get(job_id)
            if old is None:fail('source_job_not_in_inventory',404)
            job,projection=_validated_source_work(application,private,job_id)
            if job['actor']!=actor:fail('source_actor_required',403)
            if old['state'] not in ('queued','awaiting_approval'):fail('source_disposition_not_replayable')
            job['_update_source_state']=projection.get('source_state',projection['state'])
            job['_update_disposition']=projection['disposition']
            return job
        def submit_replacement(self,old_job_id,public_request,new_key,dependency_map):
            job=self.authorize_old_job(old_job_id,actor)
            with application.jobs.store.transaction(write=False) as session:
                row=application.jobs._row(session,old_job_id)
                if new_key==row['idempotency_key']:fail('new_operation_key_required')
            # Retire A only through its existing authenticated cancellation port.
            # The S0 state remains separately bound; old Actor/payload never change.
            if job['state']!='cancelled':application.jobs.cancel(old_job_id,actor=actor)
            from lib.package_update_work import PUBLIC_FIELDS,SERVER_FIELDS
            if type(public_request) is not dict or set(public_request)!={'kind','payload'} or public_request['kind']!=job['kind']:
                fail('replacement_request_invalid')
            if set(public_request['payload']) & SERVER_FIELDS.get(job['kind'],set()):fail('prepared_payload_forbidden')
            selected_dependencies=_validate_dependency_selection(application,job,dependency_map)
            request={'old_job_id':old_job_id,'actor':actor,'new_key_digest':digest(new_key),
                'public_request_digest':digest(public_request),'dependency_map_digest':digest(selected_dependencies),
                'update_id':update_id,'target_release_id':intent['pair']['target']['release_id']}
            slot='replacement:'+old_job_id
            identifier=digest([PROFILE,repo,update_id,slot])[:32]
            existing_intent=None
            from .evidence import EvidenceError
            try:
                raw,stored=application.evidence.get(repo,identifier);existing_intent=json.loads(raw)
            except EvidenceError as error:
                if str(error)!='evidence_not_found':raise
            if existing_intent is not None and {k:v for k,v in existing_intent.items() if k!='prepared_digest'}!=request:
                fail('replacement_intent_conflict')
            with application.jobs.store.transaction(write=False) as session:
                recovery.assert_anchor_closure(application.jobs,session)
                found=session.execute('SELECT id FROM axiom_runtime_jobs WHERE actor=? AND repository_id=? AND idempotency_key=?',
                    (actor,job['repository_id'],new_key)).fetchone()
                fresh=application.jobs._job(session,application.jobs._row(session,found['id'])) if found is not None else None
            if fresh is not None:
                if (existing_intent is None or fresh.get('recovery') is not None or fresh['kind']!=job['kind']
                        or digest(fresh['payload'])!=existing_intent['prepared_digest']):fail('replacement_job_conflict')
                request=existing_intent
            else:
                prepared=application.prepare_submission(job['kind'],job['repository_id'],public_request['payload'],actor=actor,idempotency_key=new_key)
                request['prepared_digest']=digest(prepared)
                _put(application,repo,update_id,slot,request)
                fresh=application.jobs.submit(job['kind'],job['repository_id'],prepared,actor=actor,idempotency_key=new_key)
            _put(application,repo,update_id,slot+':link',{'update_id':update_id,'old_job_id':old_job_id,'new_job_id':fresh['id'],
                'new_plan_digest':fresh['plan_digest'],'intent_digest':digest(request)})
            return {'update_id':update_id,'old_job_id':old_job_id,'new_job_id':fresh['id'],'state':fresh['state']}
    return Context()


def application_reprepare(application,update_id,old_job_id,idempotency_key,*,actor,selection=None,check=lambda:None):
    from .package_update_requests import prepare_replacement
    context=verified_update_context(application,update_id,actor=actor,selection=selection,check=check)
    return prepare_replacement(application,old_job_id,actor,idempotency_key,update_context=context)


def operate(config,action,*,actor,**fields):
    allowed={'schema_preview':{'source_root','target_root','trust_registry','operation_key'},
        'migrate_schema':{'source_root','target_root','trust_registry','operation_key','preview_digest'},
        'plan':{'source_root','target_root','trust_registry','operation_key'},
        'capture':{'update_id','destination','encryption_key_base64','key_id','private_key_path','trust_registry'},
        'verify_restore':{'update_id','bundle_path','verification_config','encryption_key_base64','trust_registry'},
        'activate':{'update_id'},'admit':{'update_id'},'status':{'update_id'},'abort':{'update_id'},
        'reprepare':{'update_id','old_job_id','idempotency_key'}}
    optional={'status':{'limit','cursor'},'reprepare':{'selection'},
        'schema_preview':{'target_schema'},'migrate_schema':{'target_schema'}}.get(action,set())
    required=set() if action=='status' else allowed.get(action,set())
    if action not in allowed or not required<=set(fields) or set(fields)-allowed[action]-optional:fail('operation_fields_invalid',400)
    if action in ('schema_preview','migrate_schema','plan','capture','verify_restore'):return globals()[action](config,actor=actor,**fields)
    if action in ('status','admit','reprepare'):
        from .bootstrap import create_runtime
        app=create_runtime(config)
        try:
            if action=='status':return application_status(app,actor=actor,**fields)
            if action=='admit':return application_admit(app,actor=actor,**fields)
            return application_reprepare(app,actor=actor,**fields)
        finally:app.close()
    with _operator(config,actor,writable=True) as (app,lease):
        if action=='status':return application_status(app,actor=actor,**fields)
        if action=='admit':return application_admit(app,actor=actor,**fields)
        if action=='reprepare':return application_reprepare(app,actor=actor,**fields)
        config,selected,repo,intent,private=_live(app,fields['update_id'],actor,lease.assert_current)
        if action=='activate':
            if selected['phase']=='activated':return _public(app,selected)
            if selected['phase']!='restore_verified':fail('activation_phase_invalid')
            return _public(app,_transition(app,selected,'activated',actor))
        # Aborted means blocked retained history under B, never A-readability.
        if selected['phase']=='admitted':fail('rollback_not_supported')
        return _public(app,_transition(app,selected,'aborted',actor))



def _own_files(application,selected):
    """Return only actual authenticated chain objects, never an origin wildcard."""
    repo=sorted(r['id'] for r in application.jobs.repositories())[0]
    prefix='evidence/receipts/'+hashlib.sha512(repo.encode()).hexdigest()+'/'
    refs=[selected['intent_reference'],selected['transition_reference']];seen=set();names=set()
    while refs:
        ref=refs.pop()
        if ref['id'] in seen:continue
        if len(seen)>=MAX_RECORDS:fail('transition_chain_invalid',503)
        seen.add(ref['id']);value=_receipt(application,repo,ref)
        names.add(prefix+ref['id']+'.receipt')
        names.add('evidence/blobs/'+ref['content_digest']['value']+'.blob')
        if value.get('record_type')=='transition':
            refs.extend([value['intent_reference'],value['previous_reference']])
    return names


def _verify_retained(application,config,lease,selected,private,*,extra_refs=()):
    """Exact S0 plus authenticated declared D0/D1/D2, outside short DB fences."""
    pending_refs=_pending_transitions(application,selected)
    extra_refs=(*extra_refs,*pending_refs)
    current=_inventory(application,config,lease);before=private['s0']
    if current['repositories']!=before['repositories'] or set(current['jobs'])!=set(before['jobs']):fail('inventory_changed')
    for table in ('axiom_runtime_schema','axiom_runtime_approvals'):
        if current['tables'][table]!=before['tables'][table]:fail('inventory_changed')
    with application.jobs.store.transaction(write=False) as session:
        for identifier,old in before['jobs'].items():
            now=current['jobs'][identifier]
            if now['immutable_digest']!=old['immutable_digest']:fail('source_job_changed')
            row=application.jobs._row(session,identifier)
            events=application.jobs._events(session,row);count=old['event_count']
            if digest(events[:count])!=old['events_digest'] or len(events)!=count+1:
                fail('event_prefix_changed')
            if events[-1]['kind']!='package_update_required' or events[-1]['data']!={'update_id':selected['update_id'],'intent_digest':selected['intent_reference']['content_digest']['value']}:
                fail('event_prefix_changed')
    own=_own_files(application,selected)
    repo=sorted(r['id'] for r in application.jobs.repositories())[0]
    for ref in extra_refs:
        _receipt(application,repo,ref)
        own.update(('evidence/receipts/'+hashlib.sha512(repo.encode()).hexdigest()+'/'+ref['id']+'.receipt','evidence/blobs/'+ref['content_digest']['value']+'.blob'))
    files=current['files'];original=before['files']
    for name,value in original.items():
        if files.get(name)!=value:fail('retained_file_changed')
    extra=set(files)-set(original)-own
    # Lock creation is non-authoritative and its exact empty bytes are required.
    if any(not name.endswith('/.write.lock') or files[name]!={'size':0,'sha512':hashlib.sha512(b'').hexdigest()} for name in extra):fail('undeclared_file_change')
    if not own<=set(files):fail('owned_record_missing')



def _preanchor_intent(app,config,lease,repo,actor,operation_digest,pair,*,schema_preview_digest=None,target_binding=None):
    candidates=[]
    for receipt,value in _slot_candidates(app,repo):
        if receipt['metadata'].get('profile')!=PROFILE or receipt['metadata'].get('slot')!='intent':continue
        record=value['record']
        if record['operation_key_digest']==operation_digest and principal_key(record['actor']['issuer'],record['actor']['subject'])==actor:
            if record['pair']!=pair:fail('operation_pair_conflict')
            candidates.append((record,value['private'],_reference(receipt)))
    if len(candidates)>1:fail('ambiguous_intent',503)
    if not candidates:return None
    record,private,ref=candidates[0]
    _assert_intent_configuration(config,private)
    if recovery.source_binding(config,lease)!=record['deployment_identity']:fail('deployment_changed')
    if schema_preview_digest is not None:
        if (not _schema_receipt(private,record) or private['schema_migration']['preview_digest'] != schema_preview_digest
                or private['target_binding'] != target_binding): fail('schema_migration_reconcile_mismatch')
        if digest(_schema_rows(app)) != private['schema_migration']['old_rows_digest']:
            fail('schema_migration_preview_stale')
        _schema_preflight_files(app,lease,private['schema_migration']['old_s0']['files'],record,ref)
    # Reconcile only the two exact, fully authenticated own atomic aliases.
    for receipt,value in _slot_candidates(app,repo):
        meta=receipt['metadata']
        if meta=={'profile':PROFILE,'update_id':record['update_id'],'slot':'intent'}:
            _put(app,repo,record['update_id'],'intent',value)
        elif meta=={'profile':PROFILE,'update_id':record['update_id'],'slot':'transition:blocked'}:
            expected={**record,'record_type':'transition','phase':'blocked','intent_reference':ref,'previous_reference':ref}
            if value!=expected:fail('intent_scope_invalid',503)
            _put(app,repo,record['update_id'],'transition:blocked',value)
    migration=_schema_receipt(private,record)
    before=private['schema_migration']['old_s0'] if migration and app.jobs.store.schema_version == private['schema_migration']['from_schema'] else private['s0'];current=_inventory(app,config,lease)
    if any(current[k]!=before[k] for k in ('tables','jobs','repositories')):fail('preanchor_inventory_changed')
    own=set()
    # Only these two exact deterministic slots are permitted before D1. A torn
    # unlinked record stays blocked; no guessing a scope from temporary names.
    for slot in ('intent','transition:blocked'):
        identifier=digest([PROFILE,repo,record['update_id'],slot])[:32]
        try:raw,receipt=app.evidence.get(repo,identifier)
        except Exception as error:
            from .evidence import EvidenceError
            if isinstance(error,EvidenceError) and str(error)=='evidence_not_found':continue
            raise
        if receipt['metadata']!={'profile':PROFILE,'update_id':record['update_id'],'slot':slot}:fail('intent_scope_invalid',503)
        own.add('evidence/receipts/'+hashlib.sha512(repo.encode()).hexdigest()+'/'+identifier+'.receipt')
        own.add('evidence/blobs/'+receipt['content_digest']['value']+'.blob')
    if any(current['files'].get(name)!=value for name,value in before['files'].items()) or set(current['files'])-set(before['files'])-own:
        fail('preanchor_inventory_changed')
    return record,private,ref



def _frontier(app,*,session=None):
    if session is None:
        with app.jobs.store.transaction(write=False) as read:
            recovery.assert_anchor_closure(app.jobs,read)
            return _frontier(app,session=read)
    rows=session.execute('SELECT id,header,state_document FROM axiom_runtime_jobs ORDER BY id').fetchmany(MAX_JOBS+1)
    if len(rows)>MAX_JOBS:fail('job_inventory_limit',413)
    h=hashlib.sha512()
    for row in rows:h.update(canonical_bytes(dict(row)))
    return h.hexdigest()


def _file_token(app,config):
    from . import streaming_snapshots as streams
    h=hashlib.sha512()
    for name,stream,info in streams._files(app.runtime_lease.root_fd,streams._limits(config),True):
        h.update(canonical_bytes([name,info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns,info.st_mode,info.st_uid,info.st_nlink]))
    return h.hexdigest()



def _slot_candidates(application,repo):
    """Authenticate receipts without deleting unrelated temporary aliases."""
    evidence=application.evidence
    try:directory=evidence._receipts(repo,create=False)
    except FileNotFoundError:return
    try:
        names=sorted(os.listdir(directory))
        if len(names)>9000:fail('receipt_capacity',413)
        for name in names:
            if not re.fullmatch(r'[a-f0-9]{32}\.receipt',name):continue
            raw,alias=evidence._deterministic_read(directory,name,2*1024**2)
            receipt=json.loads(evidence._decrypt(raw,('AXIOM-RECEIPT-v1:'+repo+':'+name[:-8]).encode()))
            if not _managed_slot(repo,receipt):continue
            if receipt.get('id')!=name[:-8] or receipt.get('repository_id')!=repo:fail('record_scope_invalid',503)
            blobs=evidence._storage('blobs')
            try:body,body_alias=evidence._deterministic_blob(blobs,receipt['content_digest'],receipt['size_bytes'],MAX_RECORD_BYTES)
            finally:os.close(blobs)
            value=json.loads(body)
            if canonical_bytes(value)!=body:fail('record_noncanonical',503)
            yield receipt,value
    finally:os.close(directory)


def _pending_transitions(application,selected):
    """Only a legal immediate own suffix is a recoverable unpointed record."""
    from lib.package_update_work import validate_update_record,TRANSITIONS
    repo=sorted(r['id'] for r in application.jobs.repositories())[0];refs=[]
    for receipt,value in _slot_candidates(application,repo):
        meta=receipt['metadata']
        if meta.get('update_id')!=selected['update_id'] or value.get('record_type')!='transition':continue
        if value.get('previous_reference')!=selected['transition_reference']:continue
        validate_update_record(value)
        if (value['intent_reference']!=selected['intent_reference'] or value['pair']!=selected['record']['pair']
                or value['s0_digest']!=selected['record']['s0_digest'] or value['phase'] not in TRANSITIONS[selected['phase']]):
            fail('transition_suffix_invalid',503)
        expected='transition:'+value['phase']+':'+selected['transition_reference']['id']
        if meta!={'profile':PROFILE,'update_id':selected['update_id'],'slot':expected}:fail('transition_suffix_invalid',503)
        refs.append(_put(application,repo,selected['update_id'],expected,value))
    if len(refs)>1:fail('ambiguous_transition_suffix',503)
    return refs



def _replacement_links(application,selected,private,actor):
    repo=sorted(r['id'] for r in application.jobs.repositories())[0];links={}
    for receipt,value in _slot_candidates(application,repo):
        meta=receipt['metadata'];slot=meta.get('slot','')
        if meta.get('update_id')!=selected['update_id'] or not slot.startswith('replacement:') or not slot.endswith(':link'):continue
        old=value.get('old_job_id')
        if old not in private['s0']['jobs'] or slot!='replacement:'+old+':link' or value.get('update_id')!=selected['update_id']:fail('replacement_link_invalid',503)
        fresh=application.jobs.get(value['new_job_id'])
        if fresh['id'] in selected['source_job_ids'] or fresh.get('recovery') is not None or fresh['plan_digest']!=value['new_plan_digest']:
            fail('replacement_link_invalid',503)
        identifier=digest([PROFILE,repo,selected['update_id'],'replacement:'+old])[:32]
        raw,saved=application.evidence.get(repo,identifier);intent=json.loads(raw)
        if digest(intent)!=value['intent_digest'] or intent['old_job_id']!=old or intent['update_id']!=selected['update_id'] or digest(fresh['payload'])!=intent['prepared_digest']:
            fail('replacement_link_invalid',503)
        if fresh['actor']!=intent['actor'] or fresh['repository_id']!=private['s0']['jobs'][old]['repository_id']:fail('replacement_link_invalid',503)
        with application.jobs.store.transaction(write=False) as session:
            actual=application.jobs._row(session,fresh['id'])
            if digest(actual['idempotency_key'])!=intent['new_key_digest']:fail('replacement_link_invalid',503)
        links[old]=value
    return links


def _dependency_map(application,selected,private,actor,selection):
    links=_replacement_links(application,selected,private,actor);mapping={}
    for old,link in links.items():
        target=application.jobs.get(link['new_job_id'])
        if target['state']=='succeeded':mapping['job:'+old]={'kind':'job','id':target['id']}
    if selection is None:return mapping
    if type(selection) is not list or len(selection)>128:fail('selection_invalid',400)
    seen=set()
    for row in selection:
        if type(row) is not dict or not {'source_kind','source_id','target_id'}<=set(row) or set(row)-{'source_kind','source_id','target_id','profile'}:fail('selection_invalid',400)
        kind=row['source_kind'];source=row['source_id'];target=row['target_id']
        if kind not in ('job','evidence','original'):fail('selection_invalid',400)
        key=kind+':'+(row.get('profile','')+':' if kind=='original' else '')+source
        if key in seen:fail('selection_invalid',400)
        seen.add(key)
        if kind=='job':
            if source not in private['s0']['jobs']:fail('selection_source_invalid')
            job=application.jobs.get(target)
            if job['state']!='succeeded' or target in selected['source_job_ids'] or job.get('recovery') is not None:fail('selection_parent_not_succeeded_b')
            if job['repository_id']!=private['s0']['jobs'][source]['repository_id']:fail('selection_repository_mismatch',403)
            mapping[key]={'kind':'job','id':target}
        else:
            if not _hex(source,32) or not _hex(target,32):fail('selection_invalid',400)
            # Exact source membership is checked against the selected old job's
            # authenticated dependency list at capability submission below.
            mapping[key]={'kind':kind,'id':target}
            if kind=='original':
                if row.get('profile') not in ('axiom-evidence-v1','axiom-original-stream-v1'):fail('selection_invalid',400)
                mapping[key]['profile']=row['profile']
    return mapping



def _validate_dependency_selection(application,job,mapping):
    from lib.package_update_work import project_request
    projected=project_request({**job,'state':job['_update_source_state']})
    allowed={('original:'+row['profile']+':'+row['id'] if row['kind']=='original' else row['kind']+':'+row['id']):row for row in projected['dependencies']}
    for key,value in mapping.items():
        if key not in allowed:continue  # Other validated replacement links are not selected inputs.
        kind=allowed[key]['kind'];repo=job['repository_id']
        if kind=='evidence':application.evidence.get(repo,value['id'])
        elif kind=='original':
            if value['profile']=='axiom-evidence-v1':application.evidence.get(repo,value['id'])
            else:application.originals.verify_closure(repo,value['id'],check=application.assert_operating_lease)
        elif kind=='stage':
            facts=value['staged_facts'];link=value['linkage']
            with application.originals.open_verified_stage(repo,facts['staged_id'],expectedfacts=facts,check=application.assert_operating_lease):pass
            if (link['source_stage_id']!=job['payload']['staged_facts']['staged_id'] or link['source_stage_digest']!=job['payload']['staged_facts']['stage_digest']):fail('stage_mapping_invalid')
    return {key:value for key,value in mapping.items() if key in allowed}



def assert_bootstrap(config,lease):
    """Existing raw schema was checked first; no initialization/repair here."""
    from types import SimpleNamespace
    from .jobs import RuntimeJobs
    from .evidence import EvidenceStore
    store=recovery.ExistingStore(config,lease);records=None
    try:
        jobs=RuntimeJobs(store)
        with store.transaction(write=False) as session:
            recovery.assert_anchor_closure(jobs,session)
            rows=session.execute('SELECT id,document FROM axiom_runtime_repositories').fetchall()
            updates=[]
            for row in rows:
                document=store.decode_document(row['document'],table='repositories',column='document',record_id=row['id'])
                selected=recovery.anchor(document)
                if selected is not None and selected.get('profile')==PROFILE:updates.append(selected)
        if not updates:return
        if len(updates)!=len(rows) or any(v!=updates[0] for v in updates):fail('global_anchor_mismatch',503)
        from .snapshots import _private
        for name in ('evidence','evidence/blobs','evidence/receipts'):
            path=Path(config['state_root'])/name
            _private(path.lstat(),directory=True)
        records=EvidenceStore(Path(config['state_root'])/'evidence',base64.b64decode(config['evidence_key_base64'],validate=True),create=False)
        app=SimpleNamespace(jobs=jobs,evidence=records)
        repo,intent,private=_intent(app,updates[0]);_controller(private,config)
    finally:
        if records is not None:records.close()
        store.close()


def _managed_slot(repo,receipt):
    meta=receipt.get('metadata')
    if type(meta) is not dict or set(meta)!={'profile','update_id','slot'} or meta['profile']!=PROFILE or not _hex(meta['update_id'],32):return False
    slot=meta['slot']
    if type(slot) is not str or len(slot)>128:return False
    patterns=(r'intent',r'transition:blocked',r'transition:(?:blocked|captured|restore_verified|activated|admitted|held|aborted):[a-f0-9]{32}',r'replacement:job_[a-f0-9]{32}(?::link)?')
    if not any(re.fullmatch(pattern,slot) for pattern in patterns):return False
    return receipt.get('repository_id')==repo and receipt.get('id')==digest([PROFILE,repo,meta['update_id'],slot])[:32]


def _critical_config(config):
    from .streaming_snapshots import _original_options
    value={'state_root':str(Path(config['state_root']).resolve(strict=True)),'database':config['database'],
        'originals':_original_options(config),'repository_identities':sorted(repository_identity(repo)[0] for repo in config['repositories']),'issuer':config['oidc']['issuer']}
    key=base64.b64decode(config['evidence_key_base64'],validate=True)
    return hmac.new(key,canonical_bytes([PROFILE,'critical-configuration-v1',value]),hashlib.sha512).hexdigest()


def _assert_intent_configuration(config,private):
    expected=private.get('critical_config_digest')
    if not _hex(expected):fail('configuration_binding_invalid',503)
    if not hmac.compare_digest(_critical_config(config),expected):fail('configuration_changed',403)



def _verify_pre_gate(application,config,lease,before,refs):
    """Full S0 authentication outside the D1 transaction, exact own D0 only."""
    start_frontier=_frontier(application);start_files=_file_token(application,config)
    current=_inventory(application,config,lease)
    if any(current[key]!=before[key] for key in ('tables','jobs','repositories')):fail('preanchor_inventory_changed')
    repo=sorted(r['id'] for r in application.jobs.repositories())[0];own=set()
    for ref in refs:
        _receipt(application,repo,ref)
        own.update(('evidence/receipts/'+hashlib.sha512(repo.encode()).hexdigest()+'/'+ref['id']+'.receipt',
            'evidence/blobs/'+ref['content_digest']['value']+'.blob'))
    if any(current['files'].get(name)!=value for name,value in before['files'].items()) or set(current['files'])-set(before['files'])-own:
        fail('preanchor_inventory_changed')
    if _frontier(application)!=start_frontier or _file_token(application,config)!=start_files:fail('preanchor_inventory_changed')
    return start_frontier,start_files


SCHEMA_MIGRATION_PROFILE = 'axiom-native-state-schema-transition-v1'
HISTORY_SCHEMA_MIGRATION_PROFILE = 'axiom-native-history-schema-transition-v1'


def _schema3_inventory(before):
    """Deterministic post-DDL/pre-anchor S0; no original row is relabelled."""
    selected = deepcopy(before)
    raw = canonical_bytes([1, 3])
    selected['tables']['axiom_runtime_schema'] = {'rows': 1, 'digest': hashlib.sha512(len(raw).to_bytes(8, 'big') + raw).hexdigest()}
    for table in ('axiom_runtime_assurance_proofs', 'axiom_runtime_assurance_replay'):
        selected['tables'][table] = {'rows': 0, 'digest': hashlib.sha512(b'').hexdigest()}
    return selected


def _schema4_inventory(before):
    """Preserve actual old6/8 tables and add only genuine missing4 tables."""
    selected = deepcopy(before)
    raw = canonical_bytes([1, 4])
    selected['tables']['axiom_runtime_schema'] = {'rows': 1, 'digest': hashlib.sha512(len(raw).to_bytes(8, 'big') + raw).hexdigest()}
    for table in ('axiom_runtime_assurance_proofs', 'axiom_runtime_assurance_replay',
                  'axiom_runtime_assurance_history_heads', 'axiom_runtime_assurance_history_entries'):
        if table not in selected['tables']: selected['tables'][table] = {'rows': 0, 'digest': hashlib.sha512(b'').hexdigest()}
    return selected


def _schema_transition(receipt):
    if type(receipt) is not dict: fail('schema_migration_receipt_invalid', 503)
    source = receipt.get('from_schema'); target = receipt.get('to_schema')
    if type(source) is not int or type(target) is not int: fail('schema_migration_receipt_invalid', 503)
    if receipt.get('profile') == SCHEMA_MIGRATION_PROFILE and (source, target) == (2, 3): return source, target
    if receipt.get('profile') == HISTORY_SCHEMA_MIGRATION_PROFILE and source in (2, 3) and target == 4: return source, target
    fail('schema_migration_receipt_invalid', 503)


def _schema_receipt(private, intent):
    receipt = private.get('schema_migration')
    if receipt is None: return False
    source_schema, target_schema = _schema_transition(receipt)
    if (type(receipt) is not dict or set(receipt) != {'profile', 'from_schema', 'to_schema', 'preview', 'preview_digest', 'old_s0', 'old_rows_digest', 'previous_anchor_digest'}
            or digest(receipt['preview']) != receipt['preview_digest'] or not _hex(receipt['old_rows_digest'])
            or receipt['preview']['old_rows_digest'] != receipt['old_rows_digest']
            or receipt['preview']['old_state_digest'] != digest(receipt['old_s0'])
            or receipt['preview']['pair'] != intent['pair'] or receipt['preview']['actor'] != intent['actor']
            or receipt['preview']['operation_key_digest'] != intent['operation_key_digest']
            or receipt['preview']['deployment_identity'] != intent['deployment_identity']
            or receipt['preview']['critical_config_digest'] != private['critical_config_digest']
            or receipt['preview']['target_binding'] != private['target_binding']
            or receipt['previous_anchor_digest'] != digest(private['previous_anchor'])
            or (_schema3_inventory(receipt['old_s0']) if target_schema == 3 else _schema4_inventory(receipt['old_s0'])) != private['s0']):
        fail('schema_migration_receipt_invalid', 503)
    if target_schema == 4 and (receipt['preview'].get('source_controller_schema') != source_schema
            or receipt['preview'].get('target_controller_schema') != 4
            or receipt['preview'].get('from_schema') != source_schema or receipt['preview'].get('to_schema') != 4):
        fail('schema_migration_receipt_invalid', 503)
    raw = canonical_bytes([1, source_schema])
    if receipt['old_s0']['tables']['axiom_runtime_schema'] != {'rows': 1, 'digest': hashlib.sha512(len(raw).to_bytes(8, 'big') + raw).hexdigest()}:
        fail('schema_migration_receipt_invalid', 503)
    return True


def _schema_rows(app):
    from .snapshots import schema_for
    tables = schema_for(app.jobs.store.schema_version)[1]
    with app.jobs.store.transaction(write=False) as session:
        rows = {name: [list(row.values()) if hasattr(row, 'values') else list(row) for row in
            session.execute('SELECT ' + ','.join(columns) + ' FROM ' + name + ' ORDER BY ' + ','.join(columns)).fetchmany(MAX_JOBS + 1)]
            for name, columns in tables.items()}
    if any(len(value) > MAX_JOBS for value in rows.values()): fail('schema_migration_row_limit', 413)
    return rows


def _package_schema(root):
    """Read only an already signature/content-verified package declaration."""
    import ast
    path = Path(root) / 'scripts/lib/axiom_runtime/store.py'
    try:
        if path.is_symlink() or path.stat().st_size > 1024**2: raise ValueError()
        rows = [node for node in ast.parse(path.read_bytes()).body if isinstance(node, ast.Assign)
                and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id == 'SCHEMA_VERSION']
        value = ast.literal_eval(rows[0].value) if len(rows) == 1 else None
        if type(value) is not int or value not in (2, 3, 4): raise ValueError()
        return value
    except (OSError, ValueError, SyntaxError, TypeError): fail('schema_package_declaration_invalid', 503)


def _schema_packages(config, actor, source_root, target_root, trust_registry, *, target_schema=3):
    if type(target_schema) is not int or target_schema not in (3, 4): fail('schema_target_invalid', 400)
    principal = _authority(config, actor)
    source = _installed(source_root, trust_registry); target = _installed(target_root, trust_registry)
    if source['release_id'] == target['release_id']: fail('distinct_packages_required')
    if Path(target_root).resolve() != recovery.ROOT.resolve(): fail('installed_target_controller_required')
    binding = _content_binding(target_root); recovery.assert_package(binding)
    from .store import SCHEMA_VERSION
    source_schema = _package_schema(source_root); declared_target = _package_schema(target_root)
    if declared_target != target_schema or SCHEMA_VERSION != target_schema:
        fail('schema_target_controller_mismatch', 409)
    if (source_schema, target_schema) not in ((2, 3), (2, 4), (3, 4)): fail('schema_transition_unsupported', 409)
    return principal, source, target, binding, source_schema


def _schema_preview(app, config, lease, principal, source, target, binding, source_root, operation_key, *, source_schema=2, target_schema=3):
    from .assurance_proofs import validate_migration_graph
    if app.jobs.store.schema_version != source_schema: fail('schema_migration_source_version', 409)
    previous = recovery._checkpoint(app.jobs)
    if previous is not None:
        if previous['profile'] == PROFILE:
            if previous['record']['pair']['target']['release_id'] != source['release_id'] or previous['target_binding'] != _content_binding(source_root):
                fail('schema_migration_source_package_mismatch')
        elif previous['state'] == 'retired' or previous['context']['package_binding'] != _content_binding(source_root):
            fail('schema_migration_source_package_mismatch')
    rows = _schema_rows(app)
    validate_migration_graph(config, lease, app.jobs.store, rows)
    before = _inventory(app, config, lease)
    profile = SCHEMA_MIGRATION_PROFILE if target_schema == 3 else HISTORY_SCHEMA_MIGRATION_PROFILE
    preview = {'profile': profile, 'from_schema': source_schema, 'to_schema': target_schema,
        'actor': {'issuer': principal.issuer, 'subject': principal.subject},
        'operation_key_digest': digest(operation_key), 'old_rows_digest': digest(rows), 'old_state_digest': digest(before),
        'previous_anchor_digest': digest(previous), 'deployment_identity': recovery.source_binding(config, lease),
        'critical_config_digest': _critical_config(config), 'target_binding': binding,
        'pair': {'source': {'release_id': source['release_id']}, 'target': {'release_id': target['release_id']}}}
    if target_schema == 4: preview.update(source_controller_schema=source_schema, target_controller_schema=4)
    return preview, before, previous


def schema_preview(config, *, actor, source_root, target_root, trust_registry, operation_key, target_schema=3):
    if type(operation_key) is not str or not 1 <= len(operation_key) <= 128: fail('operation_key_invalid')
    principal, source, target, binding, source_schema = _schema_packages(config, actor, source_root, target_root, trust_registry, target_schema=target_schema)
    with recovery._operator(config, principal.subject, writable=False, schema_version=source_schema) as (app, lease):
        app.operator_configuration = lambda: recovery._current(config)
        preview, _, _ = _schema_preview(app, config, lease, principal, source, target, binding, source_root, operation_key, source_schema=source_schema, target_schema=target_schema)
        _authority(config, actor); lease.assert_current()
        return {**preview, 'preview_digest': digest(preview), 'state_mutated': False, 'work_admitted': False}


def migrate_schema(config, *, actor, source_root, target_root, trust_registry, operation_key, preview_digest, target_schema=3):
    """Existing operator authority; schema3 and a fresh blocked epoch are atomic."""
    from .store import PROOF_SCHEMA, HISTORY_SCHEMA
    if type(operation_key) is not str or not 1 <= len(operation_key) <= 128 or not _hex(preview_digest): fail('schema_migration_request_invalid', 400)
    principal, source, target, binding, source_schema = _schema_packages(config, actor, source_root, target_root, trust_registry, target_schema=target_schema)
    with recovery._operator(config, principal.subject, writable=True, schema_version='existing') as (app, lease):
        app.operator_configuration = lambda: recovery._current(config)
        pair = {'source': {'release_id': source['release_id']}, 'target': {'release_id': target['release_id']}}
        if app.jobs.store.schema_version == target_schema:
            selected = _selected(app); _, intent, private = _intent(app, selected)
            if (not _schema_receipt(private, intent) or private['schema_migration']['preview_digest'] != preview_digest
                    or intent['pair'] != pair or intent['operation_key_digest'] != digest(operation_key)
                    or intent['actor'] != {'issuer': principal.issuer, 'subject': principal.subject}):
                fail('schema_migration_reconcile_mismatch')
            _controller(private, config); validate_snapshot(app, check=lease.assert_current)
            return {**_public(app, selected), 'schema_version': target_schema, 'migration_reconciled': True, 'work_admitted': selected['phase'] == 'admitted'}
        repo = sorted(r['id'] for r in app.jobs.repositories())[0]
        # Reuse only the existing exact managed intent namespace. In schema2,
        # its versioned receipt selects genuine OLD2 S0 for crash reconciliation.
        resumed = _preanchor_intent(app, config, lease, repo, actor, digest(operation_key), pair,
            schema_preview_digest=preview_digest,target_binding=binding)
        if resumed is None:
            preview, before, previous = _schema_preview(app, config, lease, principal, source, target, binding, source_root, operation_key, source_schema=source_schema, target_schema=target_schema)
            if digest(preview) != preview_digest: fail('schema_migration_preview_stale')
            update_id = digest([preview['profile'], preview_digest])[:32]
            s0 = _schema3_inventory(before) if target_schema == 3 else _schema4_inventory(before)
            record = {'schema_version': 1, 'profile': PROFILE, 'record_type': 'intent', 'update_id': update_id, 'phase': None,
                'actor': {'issuer': principal.issuer, 'subject': principal.subject}, 'operation_key_digest': digest(operation_key),
                'deployment_identity': preview['deployment_identity'], 'pair': pair, 's0_digest': digest(s0), 's1_digest': None,
                'intent_reference': None, 'previous_reference': None, 'checkpoint': None, 'restore': None}
            private = {'pair': pair, 'source_root': str(Path(source_root).resolve()), 'target_root': str(Path(target_root).resolve()),
                'trust_registry': str(Path(trust_registry).resolve()), 'target_binding': binding, 's0': s0, 'issuer': principal.issuer,
                'critical_config_digest': preview['critical_config_digest'], 'previous_anchor': deepcopy(previous),
                'schema_migration': {'profile': preview['profile'], 'from_schema': source_schema, 'to_schema': target_schema,
                    'preview': preview, 'preview_digest': preview_digest, 'old_s0': before,
                    'old_rows_digest': preview['old_rows_digest'], 'previous_anchor_digest': digest(previous)}}
            _schema_receipt(private, record)
            # Recheck before any immutable source publication.
            if _inventory(app, config, lease) != before or digest(_schema_rows(app)) != preview['old_rows_digest']:
                fail('schema_migration_preview_stale')
            ref = _put(app, repo, update_id, 'intent', {'record': record, 'private': private})
        else:
            record, private, ref = resumed
            if (not _schema_receipt(private, record) or private['schema_migration']['preview_digest'] != preview_digest
                    or private['target_binding'] != binding): fail('schema_migration_reconcile_mismatch')
            before = private['schema_migration']['old_s0']; previous = private['previous_anchor']; update_id = record['update_id']
            if digest(_schema_rows(app)) != private['schema_migration']['old_rows_digest']: fail('schema_migration_preview_stale')
        blocked = {**record, 'record_type': 'transition', 'phase': 'blocked', 'intent_reference': ref, 'previous_reference': ref}
        transition = _put(app, repo, update_id, 'transition:blocked', blocked)
        selected = _anchor(blocked, ref, transition, previous, binding, private['s0']['jobs'],
            {identifier: row['marker_prefix_digest'] for identifier, row in private['s0']['jobs'].items()})
        frontier, files = _verify_pre_gate(app, config, lease, before, [ref, transition])
        _authority(config, actor); recovery.assert_package(binding)
        if recovery.source_binding(config, lease) != record['deployment_identity']: fail('deployment_changed')
        with app.jobs.store.transaction() as session:
            if session.dialect == 'postgresql': session.execute('SELECT pg_advisory_xact_lock(19800817,1)')
            version = session.execute('SELECT version FROM axiom_runtime_schema WHERE singleton=1').fetchone()
            if version is None or version['version'] != source_schema: fail('schema_migration_source_version')
            if _frontier(app, session=session) != frontier: fail('schema_migration_preview_stale')
            if source_schema == 2:
                for statement in PROOF_SCHEMA: session.execute(statement)
            if target_schema == 4:
                for statement in HISTORY_SCHEMA: session.execute(statement)
            if session.execute('UPDATE axiom_runtime_schema SET version=? WHERE singleton=1 AND version=?', (target_schema, source_schema)).rowcount != 1:
                fail('schema_migration_source_version')
            app.jobs.store.schema_version = target_schema
            _write_anchor(app, previous, selected, actor=actor, initial=True, frontier=frontier, files=files, _session=session)
        return {**_public(app, selected), 'schema_version': target_schema, 'migration_reconciled': False, 'work_admitted': False}


def _schema_preflight_files(app,lease,before,record,intent_ref):
    """Check OLD2 files before reconciling any exact owned immutable alias."""
    import stat
    evidence=app.evidence;repo=sorted(r['id'] for r in app.jobs.repositories())[0]
    own={};seen=set()
    prefix='evidence/receipts/'+hashlib.sha512(repo.encode()).hexdigest()+'/'
    expected_blocked={**record,'record_type':'transition','phase':'blocked','intent_reference':intent_ref,'previous_reference':intent_ref}
    for receipt,value in _slot_candidates(app,repo):
        meta=receipt['metadata']
        if meta['update_id']!=record['update_id'] or meta['slot'] not in ('intent','transition:blocked'):continue
        if meta['slot']=='intent':
            if value.get('record')!=record:fail('intent_scope_invalid',503)
        elif value!=expected_blocked:fail('intent_scope_invalid',503)
        directory=evidence._receipts(repo,create=False);blobs=evidence._storage('blobs')
        try:
            pairs=((directory,prefix,receipt['id']+'.receipt',2*1024**2),
                (blobs,'evidence/blobs/',receipt['content_digest']['value']+'.blob',MAX_RECORD_BYTES+32))
            for fd,folder,name,limit in pairs:
                _,alias=evidence._deterministic_read(fd,name,limit)
                info=os.stat(name,dir_fd=fd,follow_symlinks=False);identity=(info.st_dev,info.st_ino)
                own[folder+name]=identity
                if alias is not None:own[folder+alias[1]]=identity
        finally:os.close(directory);os.close(blobs)
    for top in ('evidence','originals'):
        for path,dirs,files,fd in os.fwalk(top,topdown=True,follow_symlinks=False,dir_fd=lease.root_fd):
            from .snapshots import _private
            _private(os.fstat(fd),directory=True)
            if (path not in ('evidence','originals','evidence/blobs','evidence/receipts','originals/objects','originals/receipts','originals/staging')
                    and not re.fullmatch(r'(?:evidence|originals)/receipts/[a-f0-9]{128}',path)):
                fail('schema_migration_preview_stale')
            for name in dirs:_private(os.stat(name,dir_fd=fd,follow_symlinks=False),directory=True)
            for name in files:
                relative=path+'/'+name;info=os.stat(name,dir_fd=fd,follow_symlinks=False)
                if name in ('.write.lock','.quota.lock'):
                    _private(info)
                    if info.st_size!=0:fail('schema_migration_preview_stale')
                    continue
                if relative in before:
                    _private(info);h=hashlib.sha512()
                    rawfd=os.open(name,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0),dir_fd=fd)
                    with os.fdopen(rawfd,'rb') as stream:
                        if (os.fstat(stream.fileno()).st_dev,os.fstat(stream.fileno()).st_ino)!=(info.st_dev,info.st_ino):fail('schema_migration_preview_stale')
                        while raw:=stream.read(1024**2):h.update(raw)
                    if before[relative]!={'size':info.st_size,'sha512':h.hexdigest()}:fail('schema_migration_preview_stale')
                    seen.add(relative)
                elif relative in own:
                    if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)&0o077
                            or info.st_nlink not in (1,2) or (info.st_dev,info.st_ino)!=own[relative]):fail('schema_migration_preview_stale')
                else:fail('schema_migration_preview_stale')
    if seen!=set(before):fail('schema_migration_preview_stale')
    lease.assert_current()
