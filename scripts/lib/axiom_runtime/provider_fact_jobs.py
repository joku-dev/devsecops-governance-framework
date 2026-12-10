"""Durable acquisition of actual bounded CI run facts and exact SCM originals.

Only adapter observations populate these receipts. Provider acquisition does not
attest a tested checkout, scanner execution, producer identity or approval.
"""
from copy import deepcopy
import hashlib
import io
from .contracts import JobCancelled, RuntimeFault, canonical_json, digest, repository_identity
from .ci import validate_selector as ci_selector
from .scm_sources import validate_selector as scm_selector
from .originals import PROFILE

CI_KIND = 'capture_ci_facts'
SCM_KIND = 'capture_scm_source'
KINDS = frozenset((CI_KIND, SCM_KIND))


def prepare(application, kind, repository_id, payload):
    application.jobs.repository(repository_id)
    if kind == CI_KIND: return ci_selector(payload)
    if kind == SCM_KIND: return scm_selector(payload)
    raise RuntimeFault('provider_facts_kind_invalid')


def receipt_projection(receipt):
    return {'original_reference': {'profile': PROFILE, 'id': receipt['id']},
        'content_digest': receipt['content_digest'], 'sha256': receipt['sha256'],
        'size_bytes': receipt['size_bytes'],
        'receipt_digest': digest({key: value for key, value in receipt.items() if key != 'verification'})}


def metadata(job, *, source_facts=None):
    if job['kind'] == CI_KIND:
        return {'origin': 'ci_run_facts', 'capture_job_id': job['id'], 'actor': job['actor'],
                'selector': ci_selector(job['payload'])}
    if job['kind'] == SCM_KIND and type(source_facts) is dict:
        return {'origin': 'scm_source_acquisition', 'capture_job_id': job['id'],
                'actor': job['actor'], 'source_facts': deepcopy(source_facts)}
    raise RuntimeFault('provider_facts_metadata_invalid', 409)


def _retained_ci_bytes(application, job, cancelled):
    # A capture retry preserves a previously published observation. Fetching
    # again would fabricate a new captured_at for the same durable operation.
    from .original_custody import custody_key
    from .ci_profile_facts import MAX_FACT_BYTES
    from .application import strict_json
    wanted = custody_key(job['id'], 'provider-original')
    found = []
    for identifier in application.originals.receipt_ids(job['repository_id']):
        if cancelled(): raise JobCancelled(cleanup_confirmed=True)
        receipt = application.originals.get_receipt(job['repository_id'], identifier)
        stage = receipt.get('stage_facts', {})
        if stage.get('idempotency_key') != wanted: continue
        if stage.get('actor') != job['actor'] or receipt['metadata'] != metadata(job):
            raise RuntimeFault('provider_facts_retained_context_mismatch', 409)
        found.append(receipt)
    if len(found) > 1: raise RuntimeFault('provider_facts_retained_ambiguous', 409)
    if not found: return None
    if found[0]['size_bytes'] > MAX_FACT_BYTES:
        raise RuntimeFault('provider_facts_retained_size_invalid', 409)
    with application.originals.open_verified(job['repository_id'], found[0]['id']) as retained:
        raw = retained.stream.read(MAX_FACT_BYTES + 1)
    facts = strict_json(raw)
    selector = ci_selector(job['payload'])
    if (type(facts) is not dict or facts.get('repository_id') != job['repository_id']
            or type(facts.get('ci')) is not dict or any(facts['ci'].get(key) != value for key, value in selector.items())
            or facts.get('governance_assessment') is not False or facts.get('blocking_authorized') is not False):
        raise RuntimeFault('provider_facts_retained_context_mismatch', 409)
    return raw, facts


def execute(application, job, cancelled):
    from .original_custody import retain_stream
    repository = application.jobs.repository(job['repository_id'])
    selector = prepare(application, job['kind'], job['repository_id'], job['payload'])
    if cancelled(): raise JobCancelled(cleanup_confirmed=True)
    source_facts = None
    if job['kind'] == CI_KIND:
        retained = _retained_ci_bytes(application, job, cancelled)
        if retained is None:
            facts = application.ci_registry().profile_facts(repository, selector, cancelled=cancelled)
            facts = {**facts, 'repository': {**repository_identity(repository)[1], 'id': job['repository_id'], 'path': repository['path']}}
            from .ci_profile_facts import _bounded
            raw = canonical_json(_bounded(facts)).encode('utf-8')
        else:
            raw, facts = retained
        profile = 'ci-provider-facts-capture-v1'
        extra = {'ci': facts['ci'], 'observed_profile': facts['profile']}
    else:
        raw, source_facts = application.provider_registry().source_content(repository, selector, cancelled=cancelled)
        profile = 'scm-source-capture-v1'
        extra = {'source_facts': source_facts}
    if cancelled(): raise JobCancelled(cleanup_confirmed=True)
    with io.BytesIO(raw) as reader:
        receipt = retain_stream(application, job, reader, size_bytes=len(raw),
            content_digest={'algorithm': 'sha512', 'value': hashlib.sha512(raw).hexdigest()},
            sha256=hashlib.sha256(raw).hexdigest(), metadata=metadata(job, source_facts=source_facts),
            slot='provider-original', cancelled=cancelled)
    return {'schema_version': 1, 'profile': profile, 'repository_id': job['repository_id'],
        **receipt_projection(receipt), **extra, 'authority': 'provider_observed',
        'producer_attestation': 'not_verified', 'governance_assessment': False, 'blocking_authorized': False}


def validate_snapshot(application, job):
    if job['kind'] not in KINDS or job['state'] != 'succeeded': return
    result = job['result']; repo = job['repository_id']
    selector = prepare(application, job['kind'], repo, job['payload'])
    reference = result.get('original_reference')
    if type(reference) is not dict or set(reference) != {'profile', 'id'} or reference['profile'] != PROFILE:
        raise RuntimeFault('provider_facts_historical_reference_invalid', 409)
    receipt = application.originals.get_receipt(repo, reference['id'])
    if any(result.get(key) != value for key, value in receipt_projection(receipt).items()):
        raise RuntimeFault('provider_facts_historical_receipt_mismatch', 409)
    expected_metadata = metadata(job, source_facts=result.get('source_facts'))
    if receipt['metadata'] != expected_metadata or result.get('repository_id') != repo:
        raise RuntimeFault('provider_facts_historical_context_mismatch', 409)
    if job['kind'] == SCM_KIND:
        facts = result['source_facts']
        if (facts.get('commit') != selector['commit'] or facts.get('path') != selector['path']
                or facts.get('repository_id') != repo
                or facts.get('content_sha512') != 'sha512:' + receipt['content_digest']['value']
                or facts.get('sha256') != 'sha256:' + receipt['sha256'] or facts.get('size_bytes') != receipt['size_bytes']):
            raise RuntimeFault('provider_facts_historical_source_mismatch', 409)
    else:
        ci = result.get('ci', {})
        if any(ci.get(key) != value for key, value in selector.items()):
            raise RuntimeFault('provider_facts_historical_run_mismatch', 409)
