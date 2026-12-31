"""Fixed ha-CPsWMS profile: verify all five Docker archives without executing them."""
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import tarfile
import zlib

from lib.evidence_trust import (
    build_typed_trust_capture, canonical_sha256, evaluate_scan_freshness,
    load_freshness_policy, scan_time_key, verify_trust_capture,
)
from lib.measured_security import ROOT, SERVICES, REPOSITORY, normalize

LEGACY_PROFILE = 'ha-cpswms-container-trust-v1'
PROFILE = 'ha-cpswms-container-evidence-v2'
VULNERABILITY_NAMES = ('subject.json', 'vulnerabilities.json', 'vulnerabilities.execution.json',
                       'archive.execution.json', 'trivy-version.log', 'trivy-version.execution.json', 'image.tar')
SBOM_NAMES = ('subject.json', 'sbom.cyclonedx.json', 'sbom.execution.json',
              'archive.execution.json', 'trivy-version.log', 'trivy-version.execution.json', 'image.tar')
NAMES = tuple(dict.fromkeys((*VULNERABILITY_NAMES, *SBOM_NAMES)))
MAX_IMAGE = 2 * 1024**3
MAX_TAR_METADATA_BYTES = 8 * 1024**2
MAX_TAR_HEADERS = 20000
MAX_UNCOMPRESSED_IMAGE = 2 * 1024**3
MAX_OCI_DEPTH = 8
MAX_OCI_DESCRIPTORS = 64
OCI_INDEX_TYPES = {'application/vnd.oci.image.index.v1+json',
                   'application/vnd.docker.distribution.manifest.list.v2+json'}
OCI_MANIFEST_TYPES = {'application/vnd.oci.image.manifest.v1+json',
                      'application/vnd.docker.distribution.manifest.v2+json'}
OCI_CONFIG_TYPES = {'application/vnd.oci.image.config.v1+json',
                    'application/vnd.docker.container.image.v1+json'}
OCI_LAYER_TYPES = {'application/vnd.oci.image.layer.v1.tar': False,
                   'application/vnd.oci.image.layer.nondistributable.v1.tar': False,
                   'application/vnd.oci.image.layer.v1.tar+gzip': True,
                   'application/vnd.oci.image.layer.nondistributable.v1.tar+gzip': True,
                   'application/vnd.docker.image.rootfs.diff.tar.gzip': True,
                   'application/vnd.docker.image.rootfs.foreign.diff.tar.gzip': True}


class ContainerVerificationCancelled(Exception):
    """The trusted caller cancelled verification; opened readers are closed."""


def _check(cancelled):
    if cancelled():
        raise ContainerVerificationCancelled('container_verification_cancelled')


def _stream_digest(stream, *, cancelled=lambda: False):
    result = hashlib.sha256()
    while True:
        _check(cancelled)
        chunk = stream.read(1024 * 1024)
        if not chunk:
            return result.hexdigest()
        result.update(chunk)


def digest_file(path, *, cancelled=lambda: False):
    with path.open('rb') as stream:
        return _stream_digest(stream, cancelled=cancelled)


class _TarReader:
    """Trusted seekable plaintext port; bound tarfile's metadata allocations."""
    def __init__(self, stream, cancelled):
        self.stream, self.cancelled = stream, cancelled
        if not stream.seekable() or not stream.readable():
            raise ValueError('Image archive requires a readable seekable verified original')
        stream.seek(0, 2)
        self.size = stream.tell()
        if not 0 < self.size <= MAX_IMAGE:
            raise ValueError('Image archive exceeds size limit')
        stream.seek(0)

    def read(self, size=-1):
        _check(self.cancelled)
        if type(size) is not int or not 0 <= size <= 8 * 1024**2:
            raise ValueError('Tar metadata read exceeds size limit')
        return self.stream.read(size)

    def seek(self, offset, whence=0):
        _check(self.cancelled)
        current = self.tell() if whence == 1 else self.size if whence == 2 else 0
        if whence not in (0, 1, 2) or not 0 <= current + offset <= self.size:
            raise ValueError('Image archive seek exceeds original boundary')
        return self.stream.seek(offset, whence)

    def tell(self):
        return self.stream.tell()


class _BoundedTarInfo(tarfile.TarInfo):
    """Reject extension allocations before tarfile._safe_read joins chunks."""
    def _proc_member(self, archive):
        archive._axiom_header_count = getattr(archive, '_axiom_header_count', 0) + 1
        if archive._axiom_header_count > MAX_TAR_HEADERS or self.size < 0:
            raise ValueError('Too many or invalid image archive headers')
        if self.type == tarfile.GNUTYPE_SPARSE:
            raise ValueError('Unsupported sparse image member')
        if self.type in (tarfile.XHDTYPE, tarfile.XGLTYPE, tarfile.SOLARIS_XHDTYPE,
                         tarfile.GNUTYPE_LONGNAME, tarfile.GNUTYPE_LONGLINK):
            total = getattr(archive, '_axiom_extension_bytes', 0) + self.size
            if total > MAX_TAR_METADATA_BYTES:
                raise ValueError('Tar extension metadata exceeds size limit')
            archive._axiom_extension_bytes = total
        return super()._proc_member(archive)


def verify_docker_archive(path, image_id, commit=None, *, reader=None,
                          expected_config_digest=None, cancelled=lambda: False):
    """Verify config and every layer from a bounded trusted seekable original.

    Path callers retain their existing contract. Native callers may provide an
    authenticated reader directly, or a trusted object implementing open('rb').
    No archive member is extracted and no image command is executed.
    """
    if reader is None:
        with (Path(path) if isinstance(path, str) else path).open('rb') as stream:
            return verify_docker_archive(None, image_id, commit, reader=stream,
                                         expected_config_digest=expected_config_digest, cancelled=cancelled)
    bounded = _TarReader(reader, cancelled)
    with tarfile.open(fileobj=bounded, mode='r:', tarinfo=_BoundedTarInfo) as archive:
        files = {}
        count = 0
        for member in archive:
            _check(cancelled)
            count += 1
            if count > 20000:
                raise ValueError('Too many image archive members')
            name = PurePosixPath(member.name)
            if name.is_absolute() or '..' in name.parts or member.issym() or member.islnk():
                raise ValueError('Unsafe image archive member')
            if member.isdir():
                continue
            if (not member.isfile() or member.name in files or member.size > MAX_IMAGE
                    or member.sparse is not None):
                raise ValueError('Duplicate, oversized or unsupported image member')
            files[member.name] = member
        metadata_bytes, metadata_cache = 0, {}

        def read(name, limit=8 * 1024**2):
            nonlocal metadata_bytes
            _check(cancelled)
            if not isinstance(name, str):
                raise ValueError('Invalid image metadata reference')
            if name in metadata_cache:
                return metadata_cache[name]
            member = files.get(name)
            if member is None or member.size > limit:
                raise ValueError('Missing or oversized image metadata')
            metadata_bytes += member.size
            if metadata_bytes > MAX_TAR_METADATA_BYTES:
                raise ValueError('Image metadata exceeds aggregate size limit')
            with archive.extractfile(member) as stream:
                metadata_cache[name] = stream.read(limit + 1)
            return metadata_cache[name]

        def unique_object(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError('Duplicate image metadata key')
                result[key] = value
            return result

        def document(raw):
            try:
                return json.loads(raw, object_pairs_hook=unique_object)
            except RecursionError as exc:
                raise ValueError('Image metadata nesting exceeds parser limit') from exc

        def sha256_identity(value):
            return isinstance(value, str) and re.fullmatch(r'sha256:[a-f0-9]{64}', value)

        manifest = document(read('manifest.json'))
        if not isinstance(manifest, list) or len(manifest) != 1 or not isinstance(manifest[0], dict):
            raise ValueError('Expected exactly one Docker image')
        config_bytes = read(manifest[0]['Config'])
        config_digest = 'sha256:' + hashlib.sha256(config_bytes).hexdigest()
        if expected_config_digest is not None and expected_config_digest != config_digest:
            raise ValueError('Declared archive config digest mismatch')
        config = document(config_bytes)
        if not isinstance(config, dict) or not isinstance(config.get('rootfs'), dict):
            raise ValueError('Invalid image config')
        if commit is not None:
            settings = config.get('config')
            labels = settings.get('Labels') if isinstance(settings, dict) else None
            if not isinstance(labels, dict) or labels.get('org.opencontainers.image.revision') != commit:
                raise ValueError('Archive revision label differs from source commit')
        layers, diff_ids = manifest[0]['Layers'], config['rootfs']['diff_ids']
        if (not isinstance(layers, list) or not layers or not all(isinstance(name, str) for name in layers)
                or not isinstance(diff_ids, list) or not all(sha256_identity(value) for value in diff_ids)
                or len(layers) != len(diff_ids) or len(set(layers)) != len(layers)):
            raise ValueError('Invalid image layer binding')
        identities = {config_digest}
        descriptor_count = 0

        def descriptor(value, allowed_types):
            if (not isinstance(value, dict) or not sha256_identity(value.get('digest'))
                    or type(value.get('size')) is not int or value['size'] < 0
                    or not isinstance(value.get('mediaType'), str)
                    or value.get('mediaType') not in allowed_types):
                raise ValueError('Invalid or unsupported OCI descriptor')
            return 'blobs/sha256/' + value['digest'][7:]

        def runtime_descriptor(index):
            children = index.get('manifests')
            if (type(index.get('schemaVersion')) is not int or index['schemaVersion'] != 2
                    or (index.get('mediaType') is not None and
                        (not isinstance(index['mediaType'], str) or index['mediaType'] not in OCI_INDEX_TYPES))
                    or not isinstance(children, list) or not 1 <= len(children) <= MAX_OCI_DESCRIPTORS
                    or not all(isinstance(child, dict) and isinstance(child.get('annotations', {}), dict)
                               for child in children)):
                raise ValueError('Invalid OCI image index')
            runtime = [child for child in children
                       if child.get('annotations', {}).get('vnd.docker.reference.type') != 'attestation-manifest']
            if len(runtime) != 1:
                raise ValueError('Expected exactly one OCI runtime image')
            for child in children:
                if child is runtime[0]:
                    continue
                # These are opaque ancillary records, never verified signatures.
                descriptor(child, OCI_MANIFEST_TYPES)
                if (child.get('platform') != {'architecture': 'unknown', 'os': 'unknown'}
                        or child['annotations'].get('vnd.docker.reference.digest') != runtime[0].get('digest')):
                    raise ValueError('Invalid ancillary OCI attestation reference')
                raw = read(descriptor(child, OCI_MANIFEST_TYPES))
                if len(raw) != child['size'] or 'sha256:' + hashlib.sha256(raw).hexdigest() != child['digest']:
                    raise ValueError('Ancillary OCI descriptor digest or size mismatch')
            return runtime[0]

        def image_descriptor(value, depth=0):
            nonlocal descriptor_count
            _check(cancelled)
            descriptor_count += 1
            if depth > MAX_OCI_DEPTH or descriptor_count > MAX_OCI_DESCRIPTORS:
                raise ValueError('OCI descriptor traversal exceeds limit')
            name = descriptor(value, OCI_INDEX_TYPES | OCI_MANIFEST_TYPES)
            raw = read(name)
            if len(raw) != value['size'] or 'sha256:' + hashlib.sha256(raw).hexdigest() != value['digest']:
                raise ValueError('OCI descriptor digest or size mismatch')
            record = document(raw)
            if (not isinstance(record, dict) or type(record.get('schemaVersion')) is not int
                    or record['schemaVersion'] != 2 or record.get('mediaType', value['mediaType']) != value['mediaType']):
                raise ValueError('OCI descriptor document type mismatch')
            platform = value.get('platform', {})
            if (not isinstance(platform, dict) or any(platform[key] != config.get(key)
                    for key in ('architecture', 'os', 'variant') if key in platform)):
                raise ValueError('OCI descriptor platform differs from config')
            identities.add(value['digest'])
            if value['mediaType'] in OCI_INDEX_TYPES:
                return image_descriptor(runtime_descriptor(record), depth + 1)
            config_descriptor = record.get('config')
            config_name = descriptor(config_descriptor, OCI_CONFIG_TYPES)
            if (config_descriptor['digest'] != config_digest or config_descriptor['size'] != len(config_bytes)
                    or read(config_name) != config_bytes):
                raise ValueError('OCI manifest refers to another image config')
            descriptors = record.get('layers')
            if (not isinstance(descriptors, list) or len(descriptors) != len(layers)
                    or [descriptor(item, OCI_LAYER_TYPES) for item in descriptors] != layers):
                raise ValueError('OCI manifest layer binding differs from Docker archive')
            return descriptors

        layer_descriptors = None
        if 'index.json' in files:
            index = document(read('index.json'))
            if not isinstance(index, dict):
                raise ValueError('Invalid OCI archive root')
            layer_descriptors = image_descriptor(runtime_descriptor(index))
        if image_id not in identities:
            raise ValueError('Archive config/OCI chain does not match scanned image ID')
        expanded_bytes = 0

        def unpacked_digest(stream):
            nonlocal expanded_bytes
            digest = hashlib.sha256()
            while True:
                _check(cancelled)
                chunk = stream.read(min(1024**2, MAX_UNCOMPRESSED_IMAGE - expanded_bytes + 1))
                if not chunk:
                    return 'sha256:' + digest.hexdigest()
                expanded_bytes += len(chunk)
                if expanded_bytes > MAX_UNCOMPRESSED_IMAGE:
                    raise ValueError('Uncompressed image exceeds aggregate size limit')
                digest.update(chunk)

        for position, (name, expected) in enumerate(zip(layers, diff_ids)):
            if name not in files:
                raise ValueError('Missing image layer')
            compressed = False
            if layer_descriptors is not None:
                binding = layer_descriptors[position]
                if files[name].size != binding['size']:
                    raise ValueError('OCI layer size mismatch')
                with archive.extractfile(files[name]) as stream:
                    if 'sha256:' + _stream_digest(stream, cancelled=cancelled) != binding['digest']:
                        raise ValueError('OCI layer blob digest mismatch')
                compressed = OCI_LAYER_TYPES[binding['mediaType']]
            with archive.extractfile(files[name]) as stream:
                if compressed:
                    try:
                        with gzip.GzipFile(fileobj=stream, mode='rb') as unpacked:
                            actual = unpacked_digest(unpacked)
                    except (OSError, EOFError, zlib.error) as exc:
                        raise ValueError('Invalid gzip image layer') from exc
                else:
                    actual = unpacked_digest(stream)
            if actual != expected:
                raise ValueError('Archive layer does not match image config')
        return len(layers)


def _baseline_workflow_matches(run):
    """Distinguish no L1 candidate (pairing allowed) from malformed metadata."""
    rows = run.get('referenced_workflows', [])
    if not isinstance(rows, list):
        return None
    matches = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('path'), str):
            return None
        if 'devsecops-baseline-l1-' in row['path']:
            matches.append(row)
    return matches


def baseline_reference_supplied(run, baseline_run):
    # A contradictory or malformed declaration is different from no observation.
    return baseline_run is not None or _baseline_workflow_matches(run) != []


def _tagged_l1_workflow(row, expected):
    if not isinstance(expected, str) or not re.fullmatch(r'l1-baseline-v[0-9]+[.][0-9]+[.][0-9]+', expected):
        return False
    version = expected.removeprefix('l1-baseline-')
    path = ('joku-dev/devsecops-governance-framework/.github/workflows/'
            f'devsecops-baseline-l1-{version}.yml')
    ref = 'refs/tags/' + expected
    sha = row.get('sha')
    return (row.get('ref') == ref and row['path'] in (path + '@' + expected, path + '@' + ref)
            and isinstance(sha, str) and re.fullmatch('[a-fA-F0-9]{40}', sha) is not None
            and sha != '0' * 40)


def _paired_baseline_context_matches(run, baseline_run):
    """Require a successful protected-main baseline run for the exact producer commit."""
    producer = run.get('repository')
    if (not isinstance(producer, dict) or type(producer.get('id')) is not int or producer['id'] <= 0
            or not isinstance(producer.get('full_name'), str) or not producer['full_name']
            or type(run.get('id')) is not int or run['id'] <= 0):
        return False
    for field in ('repository', 'head_repository'):
        repository = baseline_run.get(field)
        if (not isinstance(repository, dict) or type(repository.get('id')) is not int
                or repository['id'] != producer['id']
                or repository.get('full_name') != producer['full_name']):
            return False
    return (
        run.get('event') == 'push' and run.get('head_branch') == 'main'
        and isinstance(run.get('head_sha'), str) and re.fullmatch('[a-fA-F0-9]{40}', run['head_sha']) is not None
        and run['head_sha'] != '0' * 40
        and baseline_run.get('path') == '.github/workflows/devsecops-baseline.yml'
        and baseline_run.get('event') == 'push'
        and baseline_run.get('head_branch') == 'main'
        and baseline_run.get('head_sha') == run.get('head_sha')
        and baseline_run.get('status') == 'completed'
        and baseline_run.get('conclusion') == 'success'
        and type(baseline_run.get('id')) is int and baseline_run['id'] > 0
        and baseline_run['id'] != run.get('id')
        and type(baseline_run.get('run_attempt')) is int and baseline_run['run_attempt'] > 0
    )


def resolve_baseline(run, report, baseline_run=None):
    """Bind the report baseline to a same-run or exact-commit paired workflow reference."""
    expected = report.get('reference_baseline')
    matches = _baseline_workflow_matches(run)
    baseline_context = None
    if matches == [] and isinstance(baseline_run, dict) and _paired_baseline_context_matches(run, baseline_run):
        matches = _baseline_workflow_matches(baseline_run)
        if matches and len(matches) == 1:
            baseline_context = {
                'run_id': str(baseline_run.get('id', '')),
                'run_attempt': str(baseline_run.get('run_attempt', '')),
                'workflow_path': baseline_run.get('path', ''),
                'event': baseline_run.get('event', ''),
                'branch': baseline_run.get('head_branch', ''),
                'commit_id': baseline_run.get('head_sha', ''),
                'status': baseline_run.get('status', ''),
                'conclusion': baseline_run.get('conclusion', ''),
                'url': baseline_run.get('html_url', ''),
            }
    if not matches or len(matches) != 1 or not _tagged_l1_workflow(matches[0], expected):
        return {'baseline_ref': expected, 'workflow_ref': '', 'workflow_path': '', 'workflow_sha': '',
                'baseline_run': None, 'evidence_refs': []}
    row = matches[0]
    match = {'workflow_ref': row['ref'], 'workflow_path': row['path'], 'workflow_sha': row['sha']}
    evidence_refs = (
        ['baseline_run.id', 'baseline_run.head_sha',
         'baseline_run.referenced_workflows[].ref', 'baseline_run.referenced_workflows[].sha']
        if baseline_context else
        ['run.referenced_workflows[].ref', 'run.referenced_workflows[].sha']
    )
    return {'baseline_ref': expected, **match, 'baseline_run': baseline_context,
            'evidence_refs': evidence_refs}


def build_custody_record(run, coverage_artifact, bundles, subjects, observations, verified_at):
    artifacts = {'l1-control-coverage': coverage_artifact}
    artifacts.update({artifact['name']: artifact for _, artifact in bundles.values()})
    raw_artifacts = {
        name: {'artifact_id': str(item['id']), 'sha256': item.get('verified_zip_sha256', '')}
        for name, item in sorted(artifacts.items())
    }
    raw_digest = canonical_sha256(raw_artifacts)
    normalized_digest = canonical_sha256({
        'profile': observations['profile'],
        'repository_id': run['repository']['full_name'],
        'commit_id': run['head_sha'],
        'run_id': str(run['id']),
        'subjects': subjects,
        'observations': observations,
    })
    return {
        'collector': 'central-ha-container-trust-intake',
        'collected_at': verified_at,
        'raw_digest': raw_digest,
        'raw_artifacts': raw_artifacts,
        'normalized_digest': normalized_digest,
        'transformations': [
            'download_github_actions_artifacts',
            'verify_zip_metadata_and_sha256',
            'extract_selected_members',
            'verify_subject_hashes',
            'normalize_typed_evidence',
        ],
    }


def _verify_bundle(run, report, declaration, bundles, paths, verified_at, coverage_artifact=None,
                   baseline_run=None, *, domain_only=False, cancelled=lambda: False):
    """Return separately verified vulnerability and SBOM Trust records."""
    measured = normalize(run, report, bundles)
    expected_context = {'repository': REPOSITORY, 'commit': run['head_sha'],
                        'run_id': str(run['id']), 'attempt': str(run['run_attempt']), 'event': 'push'}
    profile = declaration.get('profile')
    if (profile not in {LEGACY_PROFILE, PROFILE} or declaration.get('enforcement') != 'report-only'
            or declaration.get('context') != expected_context
            or set(declaration.get('images', {})) != set(SERVICES)):
        raise ValueError('Incomplete typed container declaration')
    names = NAMES if profile == PROFILE else VULNERABILITY_NAMES
    subjects_by_type = {'vulnerability_scan': [], 'sbom': []}
    paths_by_type = {'vulnerability_scan': {}, 'sbom': {}}
    vulnerability_images, sbom_images, produced_times, versions, spec_versions = [], [], [], set(), set()
    for service in SERVICES:
        _check(cancelled)
        raw, artifact = bundles[service]
        manifest = json.loads(raw['manifest.json'])
        subject = json.loads(raw['subject.json'])
        for name in names:
            path = paths[service] / name
            record = manifest['files'][name]
            if path.stat().st_size != record['bytes'] or digest_file(path, cancelled=cancelled) != record['sha256']:
                raise ValueError('Image evidence digest mismatch: ' + service + '/' + name)
            sid = service.replace('-', '_') + '_' + name.replace('.', '_').replace('-', '_')
            entry = {'id': sid, 'evidence_ref': f'artifact:{artifact["id"]}/{name}',
                     'algorithm': 'sha256', 'digest': record['sha256'], 'size_bytes': record['bytes']}
            if name in VULNERABILITY_NAMES:
                subjects_by_type['vulnerability_scan'].append(entry)
                paths_by_type['vulnerability_scan'][sid] = path
            if name in SBOM_NAMES:
                subjects_by_type['sbom'].append(entry)
                paths_by_type['sbom'][sid] = path
        if manifest['files']['image.tar']['sha256'] != subject['archive_sha256']:
            raise ValueError('Image archive subject digest mismatch')
        for name in ('archive', 'vulnerabilities', 'trivy-version'):
            execution = json.loads((paths[service] / (name + '.execution.json')).read_text())
            if execution['exit_code'] != 0 or execution.get('execution_ok') is not True:
                raise ValueError('Failed image evidence command')
        scan_command = json.loads(raw['vulnerabilities.execution.json'])['command']
        if (scan_command[:2] != ['trivy', 'image'] or scan_command[-1] != subject['image_id']
                or '--image-src' not in scan_command or scan_command[scan_command.index('--image-src') + 1] != 'docker'):
            raise ValueError('Scan command is not bound to the archived image')
        version_lines = (paths[service] / 'trivy-version.log').read_text().splitlines()
        version = next((line.split(':', 1)[1].strip() for line in version_lines if line.startswith('Version:')), '')
        if not version:
            raise ValueError('Missing Trivy version')
        versions.add(version)
        if ('archive_config_digest' in subject and (not isinstance(subject['archive_config_digest'], str)
                or not re.fullmatch(r'sha256:[a-f0-9]{64}', subject['archive_config_digest']))):
            raise ValueError('Invalid declared archive config digest')
        layers = verify_docker_archive(paths[service] / 'image.tar', subject['image_id'], run['head_sha'],
                                       expected_config_digest=subject.get('archive_config_digest'), cancelled=cancelled)
        observed_at = manifest['context'].get('observed_at')
        if scan_time_key(observed_at) is None:
            raise ValueError('Invalid image observation time: ' + service)
        produced_times.append(observed_at)
        common_image = {'service': service, 'image_id': subject['image_id'],
                        'artifact_id': str(artifact['id']), 'artifact_name': artifact['name'],
                        'artifact_archive_sha256': artifact.get('verified_zip_sha256'),
                        'archive_sha256': subject['archive_sha256'], 'archive_digest_verified': True,
                        'image_layers_verified': layers}
        vulnerability_images.append({**common_image, 'counts': measured['images'][service]['counts']})
        expected_declaration = {'artifact_name': 'l1-image-' + service, 'image_id': subject['image_id'],
                                'archive_sha256': subject['archive_sha256']}
        if profile == PROFILE:
            sbom_execution = json.loads((paths[service] / 'sbom.execution.json').read_text())
            if sbom_execution['exit_code'] != 0 or sbom_execution.get('execution_ok') is not True:
                raise ValueError('Failed SBOM evidence command')
            command = sbom_execution['command']
            if (command[:2] != ['trivy', 'image'] or command[-1] != subject['image_id']
                    or '--image-src' not in command or command[command.index('--image-src') + 1] != 'docker'
                    or '--format' not in command or command[command.index('--format') + 1] != 'cyclonedx'):
                raise ValueError('SBOM command is not bound to the archived image')
            sbom = json.loads((paths[service] / 'sbom.cyclonedx.json').read_text())
            component = sbom.get('metadata', {}).get('component', {})
            properties = {item.get('name'): item.get('value') for item in component.get('properties', [])}
            components = sbom.get('components', [])
            if (sbom.get('bomFormat') != 'CycloneDX' or not sbom.get('specVersion') or not components
                    or component.get('type') != 'container'
                    or properties.get('aquasecurity:trivy:ImageID') != subject['image_id']):
                raise ValueError('SBOM format, contents or image binding is invalid')
            spec_versions.add(sbom['specVersion'])
            sbom_sha256 = manifest['files']['sbom.cyclonedx.json']['sha256']
            expected_declaration.update({'sbom_sha256': sbom_sha256, 'sbom_component_count': len(components)})
            sbom_images.append({**common_image, 'sbom_sha256': sbom_sha256,
                                'sbom_digest_verified': True, 'component_count': len(components)})
        if declaration['images'][service] != expected_declaration:
            raise ValueError('Container declaration differs from image evidence')
    if len(versions) != 1:
        raise ValueError('Mixed scanner versions')
    counts = measured['counts']
    severity = next((s.lower() for s in ('CRITICAL','HIGH','MEDIUM','LOW','INFO','UNKNOWN') if counts[s]), 'none')
    observations = {'profile': profile, 'scanner': {'name': 'trivy', 'version': next(iter(versions))},
                    'finding_count': sum(counts.values()), 'observed_max_severity': severity,
                    'declared_max_severity': severity, 'severity_consistent': True,
                    'subject_binding': {'mode': 'co_collected', 'scanner_attested': False},
                    'container_images': vulnerability_images, 'independent_attestation': False}
    produced_at = min(produced_times, key=scan_time_key)
    if domain_only:
        sbom_observations = None
        if profile == PROFILE:
            if len(spec_versions) != 1:
                raise ValueError('Mixed CycloneDX versions')
            sbom_observations = {'profile': PROFILE, 'generator': {'name': 'trivy', 'version': next(iter(versions))},
                'format': {'name': 'CycloneDX', 'version': next(iter(spec_versions))},
                'component_count': sum(image['component_count'] for image in sbom_images),
                'subject_binding': {'mode': 'co_collected', 'producer_attested': False},
                'container_images': sbom_images, 'independent_attestation': False}
        return {'observations': {'vulnerability_scan': observations, 'sbom': sbom_observations},
            'subjects': subjects_by_type, 'produced_at': produced_at,
            'baseline_resolution': resolve_baseline(run, report, baseline_run=baseline_run)}
    # A future scan can fail even when the oldest scan passes. Bind the
    # limiting manifest time to both the capture and its reproducible check.
    scan_policy = load_freshness_policy(
        ROOT/'model/evidence/evidence-freshness-policies.yaml', 'freshness-vulnerability-scan-24h')
    scan_time = evaluate_scan_freshness(scan_policy, produced_times, verified_at)['produced_at']
    trust = build_typed_trust_capture(evidence_type='vulnerability_scan', governance_domain='devsecops',
        collector_id='central-ha-container-collector', collector_version='0.2.0', source_provider='ci_artifact',
        repository_id=REPOSITORY, commit_id=run['head_sha'], workflow_name=run['name'], run_id=str(run['id']),
        run_attempt=run['run_attempt'], artifact_name='l1-control-coverage', source_uri=run['html_url'],
        produced_at=scan_time, captured_at=verified_at, subjects=subjects_by_type['vulnerability_scan'], observations=observations)
    baseline_resolution = resolve_baseline(run, report, baseline_run=baseline_run)
    observations['baseline_resolution'] = baseline_resolution
    observations['governance_baseline'] = {'ref': baseline_resolution.get('workflow_ref'),
                                           'sha': baseline_resolution.get('workflow_sha')}
    if coverage_artifact is None:
        coverage_artifact = {'id': 'missing', 'name': 'l1-control-coverage'}
    vulnerability_custody = build_custody_record(
        run, coverage_artifact, bundles, subjects_by_type['vulnerability_scan'], observations, verified_at)
    trusts = {'vulnerability_scan': verify_trust_capture(
        trust, repository_id=REPOSITORY, commit_id=run['head_sha'], run_id=str(run['id']),
        artifact_name='l1-control-coverage', subject_paths=paths_by_type['vulnerability_scan'], verified_at=verified_at,
        freshness_policy=scan_policy,
        produced_at=scan_time,
        baseline={'ref': baseline_resolution.get('workflow_ref'), 'sha': baseline_resolution.get('workflow_sha'),
                  'evidence_refs': baseline_resolution.get('evidence_refs', [])},
        baseline_ref=baseline_resolution.get('baseline_ref'), custody_record=vulnerability_custody,
        verifier_id='central-ha-container-trust-intake/v3')}
    if profile == PROFILE:
        if len(spec_versions) != 1:
            raise ValueError('Mixed CycloneDX versions')
        sbom_observations = {'profile': PROFILE, 'generator': {'name': 'trivy', 'version': next(iter(versions))},
            'format': {'name': 'CycloneDX', 'version': next(iter(spec_versions))},
            'component_count': sum(image['component_count'] for image in sbom_images),
            'subject_binding': {'mode': 'co_collected', 'producer_attested': False},
            'container_images': sbom_images, 'independent_attestation': False}
        sbom_observations['baseline_resolution'] = baseline_resolution
        sbom_trust = build_typed_trust_capture(evidence_type='sbom', governance_domain='devsecops',
            collector_id='central-ha-container-sbom-collector', collector_version='0.1.0', source_provider='ci_artifact',
            repository_id=REPOSITORY, commit_id=run['head_sha'], workflow_name=run['name'], run_id=str(run['id']),
            run_attempt=run['run_attempt'], artifact_name='l1-control-coverage', source_uri=run['html_url'],
            produced_at=produced_at, captured_at=verified_at, subjects=subjects_by_type['sbom'], observations=sbom_observations)
        sbom_custody = build_custody_record(
            run, coverage_artifact, bundles, subjects_by_type['sbom'], sbom_observations, verified_at)
        trusts['sbom'] = verify_trust_capture(
            sbom_trust, repository_id=REPOSITORY, commit_id=run['head_sha'], run_id=str(run['id']),
            artifact_name='l1-control-coverage', subject_paths=paths_by_type['sbom'], verified_at=verified_at,
            freshness_policy=load_freshness_policy(ROOT/'model/evidence/evidence-freshness-policies.yaml', 'freshness-sbom-subject-bound'),
            produced_at=produced_at, freshness_subject_bound=True,
            baseline={'ref': baseline_resolution.get('workflow_ref'), 'sha': baseline_resolution.get('workflow_sha'),
                      'evidence_refs': baseline_resolution.get('evidence_refs', [])},
            baseline_ref=baseline_resolution.get('baseline_ref'),
            custody_record=sbom_custody, verifier_id='central-ha-container-sbom-intake/v2')
    return trusts


def verify_domain_bundle(run, report, declaration, bundles, paths, verified_at, coverage_artifact=None,
                         baseline_run=None, *, cancelled=lambda: False):
    """Actual shared image/SBOM/scan proofs, without legacy Trust/custody claims."""
    return _verify_bundle(run, report, declaration, bundles, paths, verified_at, coverage_artifact,
                          baseline_run, domain_only=True, cancelled=cancelled)


def verify_bundle(run, report, declaration, bundles, paths, verified_at, coverage_artifact=None,
                  baseline_run=None):
    """Legacy collector projection; retain its existing report-only contract."""
    return _verify_bundle(run, report, declaration, bundles, paths, verified_at, coverage_artifact, baseline_run)
