"""Producer-side bridge for the measured GitHub workflow, outside Runtime jobs.

Only a protected producer may supply the authenticated upload receipt, outputs
and signer. Run membership does not prove which job uploaded an artifact.
No signing service, key loader, public request handler or trust configuration
is installed by this module.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
import base64
import json
import re
import tempfile
import zipfile

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from . import producer_context as producer
from .archive_streaming import CHUNK_BYTES, verify_archive
from .assurance_proofs import DEPENDENCY_MEMBERS, MAX_AUDIT, audit_result
from .ci_artifacts import CIJob
from .contracts import JobCancelled, RuntimeFault


@dataclass(frozen=True)
class GitHubUpload:
    """Independent producer observations, never values from an uploaded manifest."""
    repository_id: str
    repository_path: str
    ref: str
    source_revision: str
    tested_revision: str
    run_id: str
    attempt: int
    job_id: str
    artifact_id: str
    artifact_name: str
    archive_sha256: str


def _check(cancelled):
    if cancelled():
        raise JobCancelled(cleanup_confirmed=True)


def _members(name):
    if name == 'l1-source':
        return None, {member: 'sbom_document' for member in DEPENDENCY_MEMBERS}
    service = name.removeprefix('l1-image-')
    if service not in producer.SERVICES or name != 'l1-image-' + service:
        raise RuntimeFault('producer_upload_artifact_invalid')
    return service, {member: kind for kind, (_, member) in producer.ROLE_MEMBERS.items()}


def _archive(stream, expected, limits, cancelled, *, audit):
    # Hash and inspect one private snapshot, including non-subject members.
    limits.validate()
    with tempfile.TemporaryFile() as copy:
        while True:
            _check(cancelled)
            chunk = stream.read(CHUNK_BYTES)
            if type(chunk) is not bytes:
                raise RuntimeFault('producer_upload_stream_invalid')
            if not chunk:
                break
            if copy.tell() + len(chunk) > limits.max_archive_bytes:
                raise RuntimeFault('ci_archive_byte_limit', 413)
            copy.write(chunk)
        verified = verify_archive(copy, limits=limits, cancelled=cancelled)
        if verified['archive_sha256'] != 'sha256:' + expected:
            raise RuntimeFault('producer_upload_digest_mismatch')
        if audit:
            with zipfile.ZipFile(copy) as archive:
                results = []
                for kind, member in producer.AUDIT_MEMBERS.items():
                    _check(cancelled)
                    if member not in archive.namelist():
                        raise RuntimeFault('producer_upload_subject_mismatch')
                    if archive.getinfo(member).file_size > MAX_AUDIT:
                        raise RuntimeFault('producer_upload_audit_byte_limit', 413)
                    results.append(audit_result(kind, archive.read(member)))
                if results[0] != results[1]:
                    raise RuntimeFault('producer_upload_audit_result_mismatch')
        return verified


def _origin(upload):
    job_name = ('Source tests and SAST' if upload.artifact_name == 'l1-source'
                else 'Image evidence (' + upload.artifact_name.removeprefix('l1-image-') + ')')
    return CIJob(upload.job_id, job_name, 'completed')


def _observed(registry, verified, cancelled):
    uploads = [row[0] for row in verified]
    upload = uploads[0]
    repo = dict(provider='github', instance='https://github.com',
                native_id=upload.repository_id, path=upload.repository_path)
    selector = dict(run_id=upload.run_id, attempt=upload.attempt, revision=upload.source_revision)
    jobs = tuple(_origin(item) for item in uploads)
    required = dict(required_successful_job=jobs[0]) if len(jobs) == 1 else dict(required_successful_jobs=jobs)
    artifacts = {item.artifact_id: (item.artifact_name, 'sha256:' + item.archive_sha256, size)
                 for item, _, _, _, size in verified}
    facts = registry.profile_facts(repo, selector, cancelled=cancelled, required_artifacts=artifacts, **required)
    ci, run = facts.get('ci', {}), facts.get('run', {})
    head_repo = run.get('head_repository') or {}
    workflow = '.github/workflows/l1-measured-evidence.yml'
    if (facts['profile'] != 'github-actions-run-facts-v1' or ci['provider'] != 'github-actions'
            or ci['instance'] != repo['instance'] or ci['native_id'] != repo['native_id']
            or ci['path'] != repo['path'] or ci['state'] != 'running'
            or ci['attempt_semantics'] != 'specific_run_attempt'
            or run.get('path') != workflow or run.get('event') != 'push'
            or run.get('head_branch') != 'main' or run.get('status') != 'in_progress'
            or run.get('conclusion') is not None
            or str(head_repo.get('id')) != repo['native_id']
            or head_repo.get('full_name') != repo['path']):
        raise RuntimeFault('producer_upload_run_mismatch')
    return repo, facts


def _context(facts, upload, size):
    job_name = _origin(upload).name
    ci = facts['ci']
    workflow = facts['run']['path']
    if not any(j['id'] == upload.job_id and j['name'] == job_name and j['status'] == 'completed'
               for j in facts['jobs']):
        raise RuntimeFault('producer_upload_job_mismatch')
    matches = [a for a in facts['artifacts'] if str(a['id']) == upload.artifact_id]
    if (len(matches) != 1 or matches[0]['name'] != upload.artifact_name
            or matches[0].get('expired') is not False
            or matches[0].get('digest') != 'sha256:' + upload.archive_sha256
            or type(matches[0].get('size_in_bytes')) is not int or matches[0]['size_in_bytes'] != size):
        raise RuntimeFault('producer_upload_artifact_mismatch')
    return dict(provider=ci['provider'], instance=ci['instance'], workflow_id=workflow,
                      run_id=upload.run_id, job_id=upload.job_id, attempt=upload.attempt,
                      attempt_semantics=ci['attempt_semantics'])


def attest_upload(registry, upload, stream, *, produced_sha256, limits, issuer, key_id,
                  public_key, sign, cancelled=lambda: False):
    """Return filename -> complete JSON bytes for a separate context upload.

    The caller authenticates the link between job, attempt and upload, and
    supplies the digests of the exact outputs it witnessed before upload.
    The isolated signer independently authorizes each domain-separated request.
    A failure returns no files. The caller must handle partial signer activity.
    """
    _validate(upload, produced_sha256, public_key)
    return _issue(registry, [(upload, stream, produced_sha256)], limits, issuer, key_id,
                  public_key, sign, cancelled)


def attest_run(registry, uploads, *, limits, issuer, key_id, public_key, sign, cancelled=lambda: False):
    """Check every witnessed upload before signing the complete measured run.

    Supply six (GitHubUpload, ZIP stream, witnessed digest map) triples.
    No publication or signer rollback is performed. As with attest_upload,
    only the protected producer can establish the original upload binding.
    """
    expected = {'l1-source', *('l1-image-' + service for service in producer.SERVICES)}
    if (type(uploads) not in (list, tuple) or len(uploads) != len(expected)
            or any(type(row) is not tuple or len(row) != 3 for row in uploads)):
        raise RuntimeFault('producer_upload_set_invalid')
    batch = []
    jobs, artifacts = set(), set()
    first = uploads[0][0]
    for upload, stream, digests in uploads:
        _validate(upload, digests, public_key)
        if (upload.artifact_name not in expected or upload.job_id in jobs or upload.artifact_id in artifacts
                or upload.repository_id != first.repository_id or upload.repository_path != first.repository_path
                or upload.run_id != first.run_id or upload.attempt != first.attempt
                or upload.source_revision != first.source_revision):
            raise RuntimeFault('producer_upload_set_invalid')
        expected.remove(upload.artifact_name)
        jobs.add(upload.job_id)
        artifacts.add(upload.artifact_id)
        batch.append((upload, stream, digests.copy()))
    return _issue(registry, batch, limits, issuer, key_id, public_key, sign, cancelled)


def _validate(upload, produced_sha256, public_key):
    if (type(upload) is not GitHubUpload or upload.ref != 'refs/heads/main'
            or type(upload.attempt) is not int or upload.attempt < 1
            or type(upload.repository_path) is not str or type(upload.source_revision) is not str
            or upload.source_revision != upload.tested_revision
            or any(type(v) is not str or not re.fullmatch('[1-9][0-9]{0,19}', v)
                   for v in (upload.repository_id, upload.job_id, upload.run_id, upload.artifact_id))
            or type(upload.archive_sha256) is not str or not re.fullmatch('[a-f0-9]{64}', upload.archive_sha256)
            or type(upload.artifact_name) is not str or type(produced_sha256) is not dict
            or not isinstance(public_key, Ed25519PublicKey)):
        raise RuntimeFault('producer_upload_input_invalid')


def _verify(upload, stream, produced_sha256, limits, cancelled):
    service, members = _members(upload.artifact_name)
    expected = produced_sha256.copy()
    audit = service is None and any(member in expected for member in producer.AUDIT_MEMBERS.values())
    if audit:
        members.update({member: kind for kind, member in producer.AUDIT_MEMBERS.items()})
    if expected.keys() != members.keys():
        raise RuntimeFault('producer_upload_subject_set_invalid')
    verified = _archive(stream, upload.archive_sha256, limits, cancelled, audit=audit)
    actual = {m['name']: m['sha256'] for m in verified['members'] if m['name'] in members}
    if expected != actual or any(v['size_bytes'] == 0 for v in verified['members'] if v['name'] in members):
        raise RuntimeFault('producer_upload_subject_mismatch')
    return service, members, actual, verified['archive_size_bytes']


def _issue(registry, batch, limits, issuer, key_id, public_key, sign, cancelled):
    verified = []
    for upload, stream, digests in batch:
        _check(cancelled)
        verified.append((upload, *_verify(upload, stream, digests, limits, cancelled)))
    _check(cancelled)
    repo, facts = _observed(registry, verified, cancelled)
    issued = datetime.now(timezone.utc).isoformat()
    requests = {}
    for upload, service, members, actual, size in verified:
        ci = _context(facts, upload, size)
        for member, kind in members.items():
            subject_id = (service + '_' + member).replace('-', '_').replace('.', '_') if service else kind
            statement = dict(issuer=issuer, key_id=key_id, issued_at=issued, repository=repo, ci=ci,
                             source_revision=upload.source_revision,
                             tested_checkout=dict(commit=upload.tested_revision, kind='git_commit'),
                             artifact=dict(id=upload.artifact_id, name=upload.artifact_name, sha256=upload.archive_sha256),
                             subjects=[dict(role=kind, subject_id=subject_id, sha256=actual[member], service=service)],
                             assertion_role=producer.SUBJECTS[kind][0])
            envelope = dict(profile=producer.PROFILE, algorithm='ed25519', statement=statement)
            name = upload.artifact_name + '-' + member + '.proof.json'
            requests[name] = envelope, producer.signing_bytes(envelope)
    files = {}
    for name, (envelope, message) in requests.items():
        _check(cancelled)
        signature = sign(message)
        if type(signature) is not bytes or len(signature) != 64:
            raise RuntimeFault('producer_upload_signature_invalid')
        try:
            public_key.verify(signature, message)
        except InvalidSignature:
            raise RuntimeFault('producer_upload_signature_invalid') from None
        envelope['signature'] = base64.b64encode(signature).decode('ascii')
        files[name] = json.dumps(envelope, sort_keys=True, separators=(',', ':')).encode()
    _check(cancelled)
    return files
