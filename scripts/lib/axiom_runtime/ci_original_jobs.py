"""Large CI archives and members join the same encrypted original service.

The complete bounded ZIP is verified before immutable receipts are published.
A private temporary stream is only a bounded acquisition buffer, never a request
path. Failed/cancelled capture does not become an accepted measured input.
"""
import hashlib
import tempfile
import zipfile
from .archive_streaming import ArchiveLimits, CHUNK_BYTES
from .ci import validate_selector
from .contracts import JobCancelled, RuntimeFault, label
from .provider_fact_jobs import receipt_projection
from .originals import PROFILE

KIND = 'collect_ci_originals'


def limits_for(application):
    value = application.ci_streaming
    if (type(value) is not dict or set(value) - {'max_archive_bytes', 'max_expanded_bytes', 'max_member_bytes', 'max_members'}
            or not {'max_archive_bytes', 'max_expanded_bytes', 'max_member_bytes'} <= value.keys()):
        raise RuntimeFault('ci_streaming_configuration_required', 503)
    return ArchiveLimits(**value).validate()


def prepare(application, repository_id, payload):
    if type(payload) is not dict or set(payload) != {'run_id', 'attempt', 'revision', 'job_id', 'artifact_id'}:
        raise RuntimeFault('ci_streaming_request_invalid')
    application.jobs.repository(repository_id)
    if application.originals is None: raise RuntimeFault('original_store_not_configured', 503)
    limits_for(application)
    selector = validate_selector({key: payload[key] for key in ('run_id', 'attempt', 'revision')})
    return {**selector, 'job_id': label(payload['job_id'], maximum=128, code='ci_job_id_invalid'),
            'artifact_id': label(payload['artifact_id'], maximum=128, code='ci_artifact_id_invalid')}


def archive_metadata(acquisition):
    return {**acquisition, 'role': 'original_archive'}


def member_metadata(acquisition, name, archive_reference):
    return {**acquisition, 'role': 'archive_member', 'member': name, 'archive_reference': archive_reference}


def execute(application, job, cancelled):
    from .original_custody import retain_stream
    payload = prepare(application, job['repository_id'], job['payload'])
    selector = {key: payload[key] for key in ('run_id', 'attempt', 'revision')}
    limits = limits_for(application)
    def checkpoint():
        application.assert_operating_lease()
        if cancelled(): raise JobCancelled(cleanup_confirmed=True)
    checkpoint()
    with tempfile.TemporaryFile() as raw:
        verified, observed = application.ci_registry().collect_streaming(
            application.jobs.repository(job['repository_id']), selector, raw,
            job_id=payload['job_id'], artifact_id=payload['artifact_id'], limits=limits, cancelled=cancelled)
        acquisition = {**observed, 'origin': 'ci_artifact_acquisition_stream', 'capture_job_id': job['id']}
        sha512 = hashlib.sha512(); sha256 = hashlib.sha256(); size = 0
        raw.seek(0)
        while chunk := raw.read(CHUNK_BYTES):
            checkpoint(); sha512.update(chunk); sha256.update(chunk); size += len(chunk)
        if size != verified['archive_size_bytes'] or 'sha256:' + sha256.hexdigest() != verified['archive_sha256']:
            raise RuntimeFault('ci_streaming_archive_changed', 409)
        raw.seek(0)
        archive = retain_stream(application, job, raw, size_bytes=size,
            content_digest={'algorithm': 'sha512', 'value': sha512.hexdigest()}, sha256=sha256.hexdigest(),
            metadata=archive_metadata(acquisition), slot='archive', cancelled=cancelled)
        archive_reference = {'profile': PROFILE, 'id': archive['id']}
        members = []
        raw.seek(0)
        with zipfile.ZipFile(raw) as contents:
            for member in verified['members']:
                checkpoint()
                with contents.open(member['name']) as reader:
                    receipt = retain_stream(application, job, reader, size_bytes=member['size_bytes'],
                        content_digest=member['content_digest'], sha256=member['sha256'],
                        metadata=member_metadata(acquisition, member['name'], archive_reference),
                        slot='member:' + member['name'], cancelled=cancelled)
                projected = receipt_projection(receipt)
                reference = projected.pop('original_reference')
                members.append({'name': member['name'], 'reference': reference, **projected})
        return {'schema_version': 1, 'profile': 'ci-original-archive-stream-v1',
            'repository_id': job['repository_id'], 'archive_reference': archive_reference,
            'archive_content_digest': archive['content_digest'], 'archive_size_bytes': archive['size_bytes'],
            'archive_receipt_digest': receipt_projection(archive)['receipt_digest'],
            'members': members, 'acquisition': acquisition,
            'governance_assessment': False, 'blocking_authorized': False}


def _reference(value):
    if type(value) is not dict or set(value) != {'profile', 'id'} or value.get('profile') != PROFILE:
        raise RuntimeFault('ci_streaming_historical_reference_invalid', 409)
    return value['id']


def validate_snapshot(application, job):
    if job['kind'] != KIND or job['state'] != 'succeeded': return
    result, repository_id = job['result'], job['repository_id']
    request = job['payload']; selector = validate_selector({key: request[key] for key in ('run_id', 'attempt', 'revision')})
    acquisition = result['acquisition']; ci, artifact = acquisition['ci'], acquisition['artifact']
    if (result.get('repository_id') != repository_id or acquisition.get('capture_job_id') != job['id']
            or acquisition.get('origin') != 'ci_artifact_acquisition_stream'
            or any(ci.get(key) != value for key, value in selector.items())
            or artifact.get('id') != request['artifact_id'] or acquisition['requested_job']['id'] != request['job_id']
            or acquisition['binding'].get('run_revision') != 'provider_observed'):
        raise RuntimeFault('ci_streaming_historical_context_mismatch', 409)
    archive = application.originals.get_receipt(repository_id, _reference(result['archive_reference']))
    if (archive['metadata'] != archive_metadata(acquisition)
            or archive['content_digest'] != result['archive_content_digest']
            or archive['size_bytes'] != result['archive_size_bytes']
            or 'sha256:' + archive['sha256'] != acquisition['archive_sha256']
            or receipt_projection(archive)['receipt_digest'] != result['archive_receipt_digest']):
        raise RuntimeFault('ci_streaming_historical_archive_mismatch', 409)
    names = set()
    for member in result['members']:
        receipt = application.originals.get_receipt(repository_id, _reference(member['reference']))
        projection = receipt_projection(receipt); projection.pop('original_reference')
        if (member['name'] in names or any(member.get(key) != value for key, value in projection.items())
                or receipt['metadata'] != member_metadata(acquisition, member['name'], result['archive_reference'])):
            raise RuntimeFault('ci_streaming_historical_member_mismatch', 409)
        names.add(member['name'])
    if not names: raise RuntimeFault('ci_streaming_historical_empty', 409)
