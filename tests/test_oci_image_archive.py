"""Synthetic OCI fixtures; identity/decoding guards never imply real CI evidence."""
from copy import deepcopy
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from lib import container_typed_evidence as verifier


def encoded(value):
    return json.dumps(value, separators=(',', ':')).encode()


def packed(files):
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode='w') as archive:
        for name, raw in files.items():
            member = tarfile.TarInfo(name)
            member.size = len(raw)
            archive.addfile(member, io.BytesIO(raw))
    return output.getvalue()


def oci_image(*, layers=(b'synthetic layer',), compressed=True, nesting=1,
              manifest_change=None, index_change=None, layer_change=None):
    """Return a synthetic Docker/OCI export with independently hashed descriptors."""
    files = {}

    def blob(raw, media_type):
        identity = 'sha256:' + hashlib.sha256(raw).hexdigest()
        files['blobs/sha256/' + identity[7:]] = raw
        return {'digest': identity, 'size': len(raw), 'mediaType': media_type}

    config = {'architecture': 'amd64', 'os': 'linux',
              'config': {'Labels': {'org.opencontainers.image.revision': 'a' * 40, 'test_data': 'synthetic'}},
              'rootfs': {'type': 'layers', 'diff_ids': ['sha256:' + hashlib.sha256(raw).hexdigest() for raw in layers]}}
    config_descriptor = blob(encoded(config), 'application/vnd.oci.image.config.v1+json')
    layer_descriptors = []
    for raw in layers:
        data = gzip.compress(raw, mtime=0) if compressed else raw
        if layer_change:
            data = layer_change(data)
        layer_descriptors.append(blob(data, 'application/vnd.oci.image.layer.v1.tar' + ('+gzip' if compressed else '')))
    manifest = {'schemaVersion': 2, 'mediaType': 'application/vnd.oci.image.manifest.v1+json',
                'config': deepcopy(config_descriptor), 'layers': deepcopy(layer_descriptors)}
    if manifest_change:
        manifest_change(manifest)
    manifest_descriptor = blob(encoded(manifest), manifest['mediaType'])
    descriptor = deepcopy(manifest_descriptor)
    descriptor['platform'] = {'architecture': 'amd64', 'os': 'linux'}
    for level in range(nesting):
        attestation = blob(b'{"synthetic_opaque_attestation":true}', 'application/vnd.oci.image.manifest.v1+json')
        attestation.update(platform={'architecture': 'unknown', 'os': 'unknown'},
                           annotations={'vnd.docker.reference.type': 'attestation-manifest',
                                        'vnd.docker.reference.digest': descriptor['digest']})
        index = {'schemaVersion': 2, 'mediaType': 'application/vnd.oci.image.index.v1+json',
                 'manifests': [descriptor, attestation]}
        if index_change and level == 0:
            index_change(index)
        descriptor = blob(encoded(index), index['mediaType'])
    files['index.json'] = encoded({'schemaVersion': 2, 'manifests': [descriptor]})
    files['manifest.json'] = encoded([{'Config': 'blobs/sha256/' + config_descriptor['digest'][7:],
        'RepoTags': ['synthetic:only'], 'Layers': ['blobs/sha256/' + row['digest'][7:] for row in layer_descriptors]}])
    return {'files': files, 'image_id': descriptor['digest'], 'config_digest': config_descriptor['digest'],
            'manifest_digest': manifest_descriptor['digest'], 'layer_count': len(layers)}


class OCIArchiveTests(unittest.TestCase):
    def verify(self, fixture, identity=None, **options):
        return verifier.verify_docker_archive(None, fixture['image_id'] if identity is None else identity,
            'a' * 40, reader=io.BytesIO(packed(fixture['files'])),
            expected_config_digest=fixture['config_digest'], **options)

    def test_index_manifest_and_config_ids_bind_the_same_compressed_contents(self):
        fixture = oci_image(layers=(b'synthetic one', b'synthetic two'))
        for identity in ('image_id', 'manifest_digest', 'config_digest'):
            with self.subTest(identity=identity):
                self.assertEqual(2, self.verify(fixture, fixture[identity]))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'image.tar'
            path.write_bytes(packed(fixture['files']))
            self.assertEqual(2, verifier.verify_docker_archive(path, fixture['image_id'], 'a' * 40,
                              expected_config_digest=fixture['config_digest']))

    def test_plain_oci_and_direct_manifest_root(self):
        self.assertEqual(1, self.verify(oci_image(compressed=False, nesting=0)))

    def test_nested_index(self):
        self.assertEqual(1, self.verify(oci_image(nesting=3)))

    def test_unrelated_engine_id_does_not_bypass_config_verification(self):
        with self.assertRaisesRegex(ValueError, 'does not match scanned image ID'):
            self.verify(oci_image(), 'sha256:' + 'f' * 64)

    def test_wrong_claimed_config_digest_is_rejected(self):
        fixture = oci_image(); fixture['config_digest'] = 'sha256:' + 'f' * 64
        with self.assertRaisesRegex(ValueError, 'Declared archive config'):
            self.verify(fixture)

    def test_descriptor_digest_size_and_blob_corruption(self):
        for corruption in ('digest', 'size', 'blob', 'ancillary'):
            fixture = oci_image()
            if corruption == 'blob':
                name = 'blobs/sha256/' + fixture['image_id'][7:]
                fixture['files'][name] += b' '
            elif corruption == 'ancillary':
                index = json.loads(fixture['files']['blobs/sha256/' + fixture['image_id'][7:]])
                fixture['files']['blobs/sha256/' + index['manifests'][1]['digest'][7:]] += b' '
            else:
                index = json.loads(fixture['files']['index.json'])
                index['manifests'][0][corruption] = 'sha256:' + 'f' * 64 if corruption == 'digest' else 1
                fixture['files']['index.json'] = encoded(index)
            with self.subTest(corruption=corruption), self.assertRaises(ValueError):
                self.verify(fixture)

    def test_hash_consistent_wrong_config_layers_platform_or_codec_are_rejected(self):
        mutations = {
            'config': lambda manifest: manifest['config'].update(digest='sha256:' + 'f' * 64),
            'layer-order': lambda manifest: manifest['layers'].reverse(),
            'size': lambda manifest: manifest['layers'][0].update(size=1),
            'codec': lambda manifest: manifest['layers'][0].update(mediaType='application/vnd.oci.image.layer.v1.tar+zstd'),
            'malformed-codec': lambda manifest: manifest['layers'][0].update(mediaType=[]),
        }
        for name, change in mutations.items():
            fixture = oci_image(layers=(b'one', b'two'), manifest_change=change)
            with self.subTest(mutation=name), self.assertRaises(ValueError):
                self.verify(fixture)
        fixture = oci_image(index_change=lambda index: index['manifests'][0]['platform'].update(architecture='arm64'))
        with self.assertRaisesRegex(ValueError, 'platform'):
            self.verify(fixture)

    def test_ambiguous_runtime_or_fake_attestation_reference_is_rejected(self):
        changes = [lambda index: index['manifests'].append(deepcopy(index['manifests'][0])),
                   lambda index: index['manifests'][1]['annotations'].update({'vnd.docker.reference.digest': 'sha256:' + 'f' * 64})]
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.verify(oci_image(index_change=change))

    def test_corrupted_compressed_bytes_rejected_even_with_rehashed_descriptor(self):
        for change in (lambda data: b'not gzip', lambda data: data[:-1], lambda data: data[:-8] + b'\0' * 8):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'gzip'):
                self.verify(oci_image(layer_change=change))

    def test_compressed_content_must_match_config_diff_id(self):
        fixture = oci_image(layer_change=lambda data: gzip.compress(b'different synthetic contents', mtime=0))
        with self.assertRaisesRegex(ValueError, 'layer does not match image config'):
            self.verify(fixture)

    def test_expansion_budget_is_aggregate_and_stops_before_large_allocation(self):
        for layers in ((b'X' * 1024**2,), (b'X' * 10, b'Y' * 10)):
            with self.subTest(layers=tuple(map(len, layers))), patch.object(verifier, 'MAX_UNCOMPRESSED_IMAGE', 16):
                with self.assertRaisesRegex(ValueError, 'Uncompressed image exceeds'):
                    self.verify(oci_image(layers=layers))

    def test_depth_metadata_budget_and_cancellation_remain_enforced(self):
        with self.assertRaisesRegex(ValueError, 'traversal exceeds'):
            self.verify(oci_image(nesting=verifier.MAX_OCI_DEPTH + 2))
        with patch.object(verifier, 'MAX_TAR_METADATA_BYTES', 32), self.assertRaisesRegex(ValueError, 'metadata exceeds'):
            self.verify(oci_image())
        calls = 0
        def cancelled():
            nonlocal calls
            calls += 1
            return calls > 30
        with self.assertRaises(verifier.ContainerVerificationCancelled):
            self.verify(oci_image(layers=(b'X' * 1024**2,)), cancelled=cancelled)
        self.assertGreater(calls, 30)

    def test_cancellation_inside_gzip_closes_decoder_without_expanding_remainder(self):
        decoder_type = gzip.GzipFile
        decoders = []
        expanded = []
        class ObservedDecoder(decoder_type):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                decoders.append(self)
            def read(self, size=-1):
                data = super().read(size)
                expanded.append(len(data))
                return data
        fixture = oci_image(layers=(b'X' * (3 * 1024**2),))
        with patch.object(verifier.gzip, 'GzipFile', ObservedDecoder):
            with self.assertRaises(verifier.ContainerVerificationCancelled):
                self.verify(fixture, cancelled=lambda: bool(expanded))
        self.assertEqual([1024**2], expanded)
        self.assertTrue(all(decoder.closed for decoder in decoders))

    def test_duplicate_metadata_keys_do_not_get_silently_normalized(self):
        fixture = oci_image()
        fixture['files']['index.json'] = b'{"schemaVersion":2,"schemaVersion":2,"manifests":[]}'
        with self.assertRaisesRegex(ValueError, 'Duplicate image metadata key'):
            self.verify(fixture)


if __name__ == '__main__':
    unittest.main()
