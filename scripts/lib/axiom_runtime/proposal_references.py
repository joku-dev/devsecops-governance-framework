"""V2.1 retained proposal metadata projection and purpose-bound opaque cursor.

No payload/result/receipt read, report classification, execution admission or
complete-history claim. Crypto stays in the configured store codec.
"""
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
from jsonschema import Draft202012Validator, FormatChecker, ValidationError
from .contracts import RuntimeFault, canonical_json

ROOT=Path(__file__).resolve().parents[3]
PROFILE='axiom-proposal-reference-page-v1'
SCHEMA='schemas/axiom-proposal-reference-page.schema.json'
CURSOR_PROFILE='axiom-proposal-reference-cursor-v1'
CURSOR_TABLE='proposal-reference-cursors-v1'
CURSOR_COLUMN='position'
FILTER={'kind':'prepare_proposal','state':'succeeded','order':'created_at_desc_id_desc'}
MAX_BYTES=128*1024
MAX_CURSOR_BYTES=4096

def fail(code,status=400):raise RuntimeFault('proposal_reference_'+code,status)

def _position(created,identifier):
    if type(created) not in (int,float) or not math.isfinite(created) or type(identifier) is not str or not re.fullmatch('job_[a-f0-9]{32}',identifier):fail('cursor_invalid')
    return created,identifier

def _pairs(pairs):
    result={}
    for key,value in pairs:
        if key in result:fail('cursor_invalid')
        result[key]=value
    return result

def request(store,repository_id,limit,cursor):
    if type(limit) is not int or not 1<=limit<=20:fail('limit_invalid')
    if type(repository_id) is not str or not re.fullmatch('repo_[a-f0-9]{128}',repository_id):fail('repository_invalid')
    if store.encrypted is not True:fail('encrypted_store_required',503)
    if cursor is None:return None
    if type(cursor) is not str or not cursor or len(cursor)>MAX_CURSOR_BYTES:fail('cursor_invalid')
    try:
        if len(cursor.encode('utf-8'))>MAX_CURSOR_BYTES:fail('cursor_invalid')
        envelope=json.loads(cursor,object_pairs_hook=_pairs)
        if (type(envelope) is not dict or set(envelope)!={'encryption','version','nonce','ciphertext'}
                or envelope['encryption']!='A256GCM' or type(envelope['version']) is not int or envelope['version']!=1
                or type(envelope['nonce']) is not str or type(envelope['ciphertext']) is not str):fail('cursor_invalid')
        value=store.decode_document(cursor,table=CURSOR_TABLE,column=CURSOR_COLUMN,record_id=repository_id)
        if (type(value) is not dict or set(value)!={'schema_version','profile','repository_id','filter','created_at','job_id'}
                or type(value['schema_version']) is not int or value['schema_version']!=1
                or value['profile']!=CURSOR_PROFILE or value['repository_id']!=repository_id or value['filter']!=FILTER):fail('cursor_invalid')
        return _position(value['created_at'],value['job_id'])
    except (RuntimeFault,ValueError,TypeError,UnicodeError,RecursionError):fail('cursor_invalid')

def cursor_for(store,repository_id,created,identifier):
    _position(created,identifier)
    if store.encrypted is not True:fail('encrypted_store_required',503)
    raw=store.encode_document({'schema_version':1,'profile':CURSOR_PROFILE,'repository_id':repository_id,
        'filter':dict(FILTER),'created_at':created,'job_id':identifier},table=CURSOR_TABLE,column=CURSOR_COLUMN,record_id=repository_id)
    if len(raw.encode('utf-8'))>MAX_CURSOR_BYTES:fail('cursor_invalid')
    return raw

def reference(row,ciphertext_digest):
    if ciphertext_digest is not None and (type(ciphertext_digest) is not str or not re.fullmatch('[a-f0-9]{128}',ciphertext_digest)):fail('metadata_invalid',503)
    try:
        return {'job_id':row['id'],'repository_id':row['repository_id'],'kind':'prepare_proposal','state':'succeeded',
            'recorded_created_at':datetime.fromtimestamp(row['created_at'],timezone.utc).isoformat(),
            'recorded_updated_at':datetime.fromtimestamp(row['updated_at'],timezone.utc).isoformat(),
            'job_metadata_binding':'authenticated_header_state_events','native_classification':'not_classified',
            'report_body_verification':'not_performed','recorded_result_ciphertext_digest':ciphertext_digest}
    except (ValueError,TypeError,OverflowError,OSError):fail('metadata_invalid',503)

def validate(value):
    try:
        Draft202012Validator(json.loads((ROOT/SCHEMA).read_text()),format_checker=FormatChecker()).validate(value)
        if any(row['repository_id']!=value['repository_id'] for row in value['references']):fail('page_invalid',503)
        raw=canonical_json(value).encode('utf-8')
    except (ValidationError,ValueError,TypeError,UnicodeError,RecursionError,OSError):fail('page_invalid',503)
    if len(raw)>MAX_BYTES:fail('page_too_large',413)
    return value

def project(repository_id,references,next_cursor):
    return validate({'schema_version':1,'profile':PROFILE,'classification':'retained_proposal_references',
        'repository_id':repository_id,'references':references,'next_cursor':next_cursor,
        'scope':'retained_live_browse','history_completeness':'not_established',
        **{key:False for key in ('official_latest','governance_acceptance','blocking_authorized','freshness_renewed')}})
