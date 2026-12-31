"""Signed release tests use actual ML-DSA-65 and real Git selection."""
from __future__ import annotations

from dataclasses import replace
import gzip
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

from scripts.lib.axiom_runtime.crypto import CryptographySigner, KeyRegistry, TrustKey, hash_bytes
from scripts.lib.axiom_runtime.packaging import (
    MANIFEST_NAME, PackageError, build_package, extract_package, load_trust_registry,
    verify_installed, verify_package,
)


class RuntimePackagingTests(unittest.TestCase):
    def setUp(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / "checkout"
        self.source.mkdir()
        self.files = {"scripts/axiom_runtime.py": b"print('candidate')\n",
                      "services/control-center-api/requirements-runtime.lock": b"# pinned dependencies\n",
                      "model/example.json": b'{"report_only":true}\n'}
        for name, content in self.files.items():
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        (self.source / "scripts/axiom_runtime.py").chmod(0o755)
        self.git("init", "-q")
        self.git("add", ".")
        self.git("-c", "user.name=AXIOM test", "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture")
        key = MLDSA65PrivateKey.generate()
        self.private, self.public = self.root / "publisher.private.pem", self.root / "publisher.public.pem"
        self.private.write_bytes(key.private_bytes(serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8, serialization.NoEncryption())); self.private.chmod(0o600)
        self.public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo))
        self.key = TrustKey("publisher-1", self.public, "2020-01-01T00:00:00Z", "2100-01-01T00:00:00Z",
                            public_key_sha512=hash_bytes(self.public.read_bytes()).value)
        self.registry = KeyRegistry({self.key.key_id: self.key})
        self.signer = CryptographySigner(self.registry)
        self.archive = self.root / "runtime.tar.gz"

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.source), *args], check=True, capture_output=True).stdout

    def build(self, **kwargs):
        return build_package(self.source, self.archive, signer=self.signer,
            key_id=self.key.key_id, private_key_path=self.private, **kwargs)

    def rewrite(self, operation):
        with tarfile.open(self.archive, "r:gz") as archive:
            entries = [(member, archive.extractfile(member).read()) for member in archive.getmembers()]
        entries = operation(entries)
        output = self.root / "changed.tar.gz"
        with tarfile.open(output, "w:gz") as archive:
            for member, content in entries:
                archive.addfile(member, io.BytesIO(content))
        return output

    def test_signed_build_verify_extract_modes_and_idempotence(self):
        built = self.build()
        verified = verify_package(self.archive, self.registry)
        self.assertEqual(verified["release_id"], built["release_id"])
        self.assertEqual(verified["signature"]["algorithm"], "ML-DSA-65")
        destination = self.root / "releases" / built["release_id"]
        extract_package(self.archive, destination, self.registry)
        self.assertEqual((destination / "scripts/axiom_runtime.py").stat().st_mode & 0o777, 0o755)
        self.assertEqual((destination / "model/example.json").read_bytes(), self.files["model/example.json"])
        self.assertEqual(verify_installed(destination, self.registry)["release_id"], built["release_id"])
        self.assertEqual(extract_package(self.archive, destination, self.registry)["release_id"], built["release_id"])

    def _document_review_source(self):
        root = Path(__file__).resolve().parents[2]
        for name in ("schemas", "model/governance/document-consistency"):
            shutil.copytree(root / name, self.source / name)
        for group in ("operations", "semantic", "semantic-v2"):
            folder = Path("tests/fixtures/document-consistency-review-" + group)
            shutil.copytree(root / folder, self.source / folder)
        paths = {
            "scripts/prepare_document_consistency_semantic_catalog_run.py",
            "scripts/validate_document_consistency_review_operations.py",
            "docs/examples/document-consistency-review-phase4-candidate-package.json",
        }
        for file, key in (
            ("model/governance/document-consistency/rollout-decision-v2.json", "evidence"),
            ("docs/examples/document-consistency-review-phase4-candidate-package.json", "artifacts"),
        ):
            paths.update(item["path"] for item in json.loads((root / file).read_bytes())[key])
        for name in paths:
            (self.source / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / name, self.source / name)
        (self.source / "tests/fixtures/document-consistency-review-semantic/helper.py").write_text("raise SystemExit")
        self.git("add", ".")

    def test_installed_document_review_uses_only_required_synthetic_inputs(self):
        self._document_review_source()
        self.build()
        install = self.root / "installed"
        extract_package(self.archive, install, self.registry)
        before = verify_installed(install, self.registry)
        expected = {
            "document-consistency-review-semantic/manifest.json",
            "document-consistency-review-semantic/source-a.md",
            "document-consistency-review-semantic/source-b.md",
            "document-consistency-review-semantic/source-document-register.yaml",
            "document-consistency-review-semantic-v2/manifest.json",
            "document-consistency-review-operations/synthetic-ledger.json",
        }
        self.assertEqual({p.relative_to(install / "tests/fixtures").as_posix()
                          for p in (install / "tests").rglob("*") if p.is_file()}, expected)

        def invoke(script, *args):
            result = subprocess.run([sys.executable, "-IB", install / "scripts" / script, *args],
                                    cwd=self.root, capture_output=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

        status = invoke("validate_document_consistency_review_operations.py")
        self.assertEqual(status["status"], "pass")
        self.assertEqual(status["rollout"], "pending")
        self.assertEqual(status["provider"], "not_configured")
        out = self.root / "private-review"
        summary = invoke("prepare_document_consistency_semantic_catalog_run.py", "--output-dir", out)
        self.assertEqual(summary, {"provider_input_files": 6, "status": "prepared_not_run"})
        package = json.loads((out / "run-package.json").read_bytes())
        self.assertEqual(package["provider_binding"], "runtime_authorization_required")
        self.assertEqual(verify_installed(install, self.registry), before)

    def test_document_review_selects_inputs_only_for_present_commands(self):
        self._document_review_source()
        semantic = Path("tests/fixtures/document-consistency-review-semantic")
        shared = semantic / "manifest.json"
        catalog = {shared, semantic / "source-a.md", semantic / "source-b.md",
                   semantic / "source-document-register.yaml"}
        operations = {shared, Path("tests/fixtures/document-consistency-review-semantic-v2/manifest.json"),
                      Path("tests/fixtures/document-consistency-review-operations/synthetic-ledger.json")}
        commands = ("prepare_document_consistency_semantic_catalog_run.py",
                    "validate_document_consistency_review_operations.py")
        for command, expected in ((commands[0], catalog), (commands[1], operations), (None, set())):
            with self.subTest(command=command):
                for name in commands:
                    path = Path("scripts") / name
                    if name == command:
                        self.git("checkout", "--", str(path))
                    else:
                        (self.source / path).unlink(missing_ok=True)
                self.build()
                install = self.root / (command or "neither")
                extract_package(self.archive, install, self.registry)
                actual = {p.relative_to(install) for p in (install / "tests").rglob("*") if p.is_file()}
                self.assertEqual(actual, expected)
                self.archive.unlink()

    def test_document_review_rejects_missing_untracked_or_executable_inputs_before_signing(self):
        self._document_review_source()
        folder = Path("tests/fixtures/document-consistency-review-semantic")
        for fault, name in (("deleted", folder / "source-b.md"), ("untracked", folder / "manifest.json"),
                            ("executable", Path("tests/fixtures/document-consistency-review-operations/synthetic-ledger.json"))):
            with self.subTest(fault=fault):
                if fault == "deleted":
                    (self.source / name).unlink()
                elif fault == "untracked":
                    self.git("rm", "--cached", "-f", str(name))
                else:
                    self.git("update-index", "--chmod=+x", str(name))
                with self.assertRaisesRegex(PackageError, "package_document_review_input_invalid"):
                    self.build(includes=(str(folder),) if fault == "untracked" else ())
                self.assertFalse(self.archive.exists())
                if fault == "deleted":
                    self.git("checkout", "--", str(name))
                elif fault == "untracked":
                    self.git("add", str(name))
                else:
                    self.git("update-index", "--chmod=-x", str(name))

    def _lifecycle_source(self):
        root = Path(__file__).resolve().parents[2]
        resources = "tests/fixtures/governance-lifecycle"
        for name in (resources, "scripts/lib/governance_lifecycle", "schemas",
                     "docs/examples/governance-lifecycle", "model/governance/lifecycle"):
            shutil.copytree(root / name, self.source / name, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("lib/__init__.py", "lib/result_ledger.py", "validate_governance_lifecycle_contracts.py",
                     "generate_governance_lifecycle_index.py", "generate_governance_lifecycle_pilot.py",
                     "generate_governance_lifecycle_exceptions.py",
                     *(f"run_governance_lifecycle_{case}_demo.py" for case in
                       ("synthetic", "action", "closure", "exception"))):
            shutil.copyfile(root / "scripts" / name, self.source / "scripts" / name)
        for name in ("resources/extra.json", "resources/helper.py", "extra-index.json"):
            (self.source / resources / name).write_text("{}")
        self.git("add", ".")
        return Path(resources)

    def test_installed_lifecycle_contract_and_demos_use_only_named_synthetic_data(self):
        resources = self._lifecycle_source()
        self.build()
        install = self.root / "installed"
        extract_package(self.archive, install, self.registry)
        before = verify_installed(install, self.registry)
        expected = {resources / "clg02-index.json"} | {
            resources / "resources" / p.name for p in
            (Path(__file__).resolve().parents[2] / resources / "resources").glob("*.json")}
        self.assertEqual(len(expected), 8)
        self.assertEqual({p.relative_to(install) for p in (install / "tests").rglob("*") if p.is_file()}, expected)

        def invoke(script, *args):
            return subprocess.run([sys.executable, "-I", install / "scripts" / script, *args],
                                  cwd=self.root, capture_output=True, timeout=60)

        validation = invoke("validate_governance_lifecycle_contracts.py")
        self.assertEqual(validation.returncode, 0, validation.stderr)
        self.assertIn(b"no live acceptance", validation.stdout)
        for case in ("synthetic", "action", "closure", "exception"):
            with self.subTest(case=case):
                ledger = self.root / case
                output = self.root / (case + ".json")
                script = f"run_governance_lifecycle_{case}_demo.py"
                args = ["--output", output]
                if case in ("closure", "exception"):
                    args.extend(["--report", self.root / (case + ".md")])
                refused = invoke(script, "--ledger", install / "ledger", *args)
                self.assertNotEqual(refused.returncode, 0)
                self.assertIn(b"outside the signed installation", refused.stderr)
                self.assertFalse(output.exists())
                result = invoke(script, "--ledger", ledger, *args)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(json.loads(output.read_bytes())["findings"])
        self.assertEqual(verify_installed(install, self.registry), before)

    def test_incomplete_synthetic_lifecycle_resources_cannot_be_signed(self):
        resources = self._lifecycle_source()
        (self.source / resources / "clg02-index.json").unlink()
        with self.assertRaisesRegex(PackageError, "package_lifecycle_examples_incomplete"):
            self.build()
        self.assertFalse(self.archive.exists())

    def test_test_identity_servers_are_excluded_even_when_their_parent_is_selected(self):
        names = ["services/control-center-api/tests/oidc_test_provider.py",
                 "services/control-center-api/tests/shared_runtime_test_server.py"]
        for name in names:
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("TEST_IDENTITY_MUST_NOT_BE_DEPLOYED = True\n")
        self.git("add", ".")
        self.build(includes=["services/control-center-api"])
        destination = self.root / "installed"
        extract_package(self.archive, destination, self.registry)
        for name in names:
            self.assertFalse((destination / name).exists())
        self.archive.unlink()
        with self.assertRaisesRegex(PackageError, "test_service_excluded"):
            self.build(includes=[names[0]])

    def test_untracked_candidate_is_explicit_and_head_is_not_content_proof(self):
        candidate = self.source / "scripts/new_runtime.py"
        candidate.write_text("candidate = True\n")
        candidate.chmod(0o644)
        (self.source / "private-untracked.json").write_text('{"secret":"not selected"}')
        result = self.build(includes=["scripts/new_runtime.py"])
        destination = self.root / "installed"
        extract_package(self.archive, destination, self.registry)
        self.assertTrue((destination / "scripts/new_runtime.py").is_file())
        self.assertFalse((destination / "private-untracked.json").exists())
        self.assertFalse(result["source"]["revision_is_content_proof"])
        self.assertFalse((destination / ".git").exists())

    def test_only_explicit_built_web_dist_is_used_with_relative_mount(self):
        dist = self.root / "built-web"
        dist.mkdir(); (dist / "index.html").write_text("<html>real build</html>")
        (dist / "assets").mkdir(); (dist / "assets/app.js").write_text("export {};")
        (dist / "index.html").chmod(0o644)
        (dist / "assets/app.js").chmod(0o644)
        result = self.build(web_dist=dist)
        self.assertEqual(result["web_root"], "web")
        destination = self.root / result["release_id"]
        extract_package(self.archive, destination, self.registry)
        self.assertEqual((destination / "web/index.html").read_text(), "<html>real build</html>")
        manifest = (destination / MANIFEST_NAME).read_text()
        self.assertNotIn(str(dist), manifest)
        self.assertNotIn(str(destination), manifest)

    def test_links_in_source_and_built_web_are_rejected(self):
        link = self.source / "scripts/link.py"
        link.symlink_to(self.source / "scripts/axiom_runtime.py")
        with self.assertRaises(PackageError):
            self.build(includes=["scripts/link.py"])
        link.unlink()
        dist = self.root / "web"
        dist.mkdir(); (dist / "index.html").write_text("<html/>")
        (dist / "linked.js").symlink_to(self.source / "scripts/axiom_runtime.py")
        (dist / "index.html").chmod(0o644)
        with self.assertRaisesRegex(PackageError, "web_symlink"):
            self.build(web_dist=dist)

    def test_private_keys_and_os_artifacts_cannot_be_admitted(self):
        key = self.source / "scripts/private.pem"
        key.write_bytes(self.private.read_bytes())
        with self.assertRaises(PackageError):
            self.build(includes=["scripts/private.pem"])
        key.unlink()
        disguised = self.source / "scripts/disguised.txt"
        disguised.write_bytes(self.private.read_bytes())
        disguised.chmod(0o644)
        with self.assertRaisesRegex(PackageError, "private_key_material"):
            self.build(includes=["scripts/disguised.txt"])

    def test_file_tamper_missing_extra_duplicate_mode_and_link_rejected(self):
        self.build()
        def altered(entries):
            return [(member, b"x" * len(raw) if member.name.endswith("model/example.json") else raw)
                    for member, raw in entries]
        mutations = [altered,
                     lambda entries: entries[:-1],
                     lambda entries: entries + [entries[-1]],
                     lambda entries: entries + [(tarfile.TarInfo("payload/extra"), b"")]]
        def mode(entries):
            entries[-1][0].mode = 0o777
            return entries
        mutations.append(mode)
        def symlink(entries):
            member = entries[-1][0]
            member.type = tarfile.SYMTYPE; member.linkname = "/etc/passwd"; member.size = 0
            return entries[:-1] + [(member, b"")]
        mutations.append(symlink)
        for operation in mutations:
            with self.subTest(operation=operation):
                changed = self.rewrite(operation)
                with self.assertRaises(ValueError):
                    verify_package(changed, self.registry)

    def test_traversal_is_rejected_before_destination_is_created(self):
        self.build()
        def traversal(entries):
            entries[-1][0].name = "../../outside"
            return entries
        changed = self.rewrite(traversal)
        destination = self.root / "should-not-exist"
        with self.assertRaises(ValueError):
            extract_package(changed, destination, self.registry)
        self.assertFalse(destination.exists())
        self.assertFalse((self.root.parent / "outside").exists())

    def test_manifest_signature_and_external_trust_are_required(self):
        self.build()
        def tamper(entries):
            result = []
            for member, raw in entries:
                if member.name == "MANIFEST.json":
                    raw = raw.replace(b"indexed-worktree", b"changed-worktree")
                    member.size = len(raw)
                result.append((member, raw))
            return result
        with self.assertRaises(ValueError):
            verify_package(self.rewrite(tamper), self.registry)
        with self.assertRaises(ValueError):
            verify_package(self.archive, KeyRegistry({"publisher-1": replace(self.key, revoked=True)}))
        with self.assertRaises(ValueError):
            verify_package(self.archive, KeyRegistry({}))

    def test_installed_extra_missing_modified_and_mode_changes_rejected(self):
        self.build()
        destination = self.root / "installed"
        extract_package(self.archive, destination, self.registry)
        extra = destination / "extra.txt"; extra.write_text("foreign")
        with self.assertRaises(PackageError):
            verify_installed(destination, self.registry)
        extra.unlink()
        code = destination / "scripts/axiom_runtime.py"
        code.chmod(0o644)
        with self.assertRaises(PackageError):
            verify_installed(destination, self.registry)
        code.chmod(0o755)
        code.write_text("print('tampered')\n")
        with self.assertRaises(PackageError):
            extract_package(self.archive, destination, self.registry)

    def test_operator_registry_pins_unique_keys_and_is_not_in_archive(self):
        registry_path = self.root / "trust.json"
        row = {"key_id": self.key.key_id, "public_key_path": str(self.public),
               "public_key_sha512": self.key.public_key_sha512,
               "not_before": self.key.not_before, "not_after": self.key.not_after, "revoked": False}
        registry_path.write_text(json.dumps({"schema_version": 1, "keys": [row]}))
        registry = load_trust_registry(registry_path)
        self.build()
        self.assertEqual(verify_package(self.archive, registry)["signature"]["key_id"], self.key.key_id)
        row["public_key_sha512"] = "0" * 128
        registry_path.write_text(json.dumps({"schema_version": 1, "keys": [row]}))
        with self.assertRaises(ValueError):
            load_trust_registry(registry_path)

    def test_changed_source_during_signing_is_not_published(self):
        original = self.signer.sign
        def sign(*args, **kwargs):
            signed = original(*args, **kwargs)
            (self.source / "model/example.json").write_text("changed during signing")
            return signed
        self.signer.sign = sign
        with self.assertRaisesRegex(PackageError, "changed_during_build"):
            self.build()
        self.assertFalse(self.archive.exists())

    def test_trailing_non_tar_content_is_rejected(self):
        self.build()
        changed = self.root / "trailing.tar.gz"
        changed.write_bytes(gzip.compress(gzip.decompress(self.archive.read_bytes()) + b"hidden trailing content"))
        with self.assertRaisesRegex(PackageError, "trailing_data"):
            verify_package(changed, self.registry)

    def baseline_fixture(self):
        import hashlib
        active = "releases/l1/v-active"
        legacy = "releases/l1/v-legacy"
        for root, release_id in ((active, "active-baseline"), (legacy, "legacy-baseline")):
            contents = {root + "/source/policy.rego": b"package example\n",
                        root + "/release-metadata.json": json.dumps({"release_id": release_id}).encode()}
            lines = []
            for name, content in sorted(contents.items()):
                path = self.source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
                lines.append(hashlib.sha256(content).hexdigest() + "  " + name)
            (self.source / root / "checksums.sha256").write_text("\n".join(lines) + "\n")
        manifest_pin = hashlib.sha256((self.source / active / "checksums.sha256").read_bytes()).hexdigest()
        registry = {"schema_version": "1.0.0", "runtime_version": "1.0.0", "default_baseline": "active-baseline",
                    "baselines": [{"id": "active-baseline", "package": active, "manifest_sha256": manifest_pin,
                                   "domain": "devsecops", "scope": "pipeline-l1"}]}
        config = self.source / "config/portable-runtime-compatibility.json"
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text(json.dumps(registry))
        self.git("add", "config", "releases")
        return active, legacy, config

    def assessment_fixture(self):
        # Actual release pins and source bytes, synthetic runtime and signer.
        root = Path(__file__).resolve().parents[2]
        paths = ("config/portable-runtime-compatibility.json", "scripts/lib/axiom_runtime/assessments.py",
                 "releases/l1/v1.1.3", "releases/architecture/l1/v0.1.0")
        for path in paths:
            target = self.source / path
            target.parent.mkdir(parents=True, exist_ok=True)
            if (root / path).is_dir():
                shutil.copytree(root / path, target)
            else:
                shutil.copyfile(root / path, target)
        from scripts.lib.axiom_runtime import packaging
        for name in (packaging.SIGNING_POLICY, packaging.SIGNING_PAIR):
            target = self.source / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / name, target)
        self.git("add", *paths, packaging.SIGNING_POLICY, packaging.SIGNING_PAIR)
        return [self.source / path for path in paths]

    def signing_fixture(self):
        from scripts.lib.axiom_runtime import packaging
        _, reader, _, _ = self.assessment_fixture()
        return reader, self.source / packaging.SIGNING_POLICY, self.source / packaging.SIGNING_PAIR

    def test_signing_pair_survives_roundtrip_and_ignores_review_candidates(self):
        reader, policy, pair = self.signing_fixture()
        draft = self.source / "docs/governance/review-packets/OPA-SYNTHETIC/candidates/artifact_signing.rego"
        draft.parent.mkdir(parents=True)
        draft.write_text("package synthetic.review_only\n")
        self.git("add", "docs")
        built = self.build()
        destination = self.root / "installed"
        self.assertEqual(verify_package(self.archive, self.registry)["release_id"], built["release_id"])
        extract_package(self.archive, destination, self.registry)
        self.assertEqual(verify_installed(destination, self.registry)["release_id"], built["release_id"])
        for path in (reader, policy, pair, draft):
            self.assertEqual((destination / path.relative_to(self.source)).read_bytes(), path.read_bytes())

    def test_signing_pair_is_checked_before_signing_and_never_derived_on_build(self):
        from unittest.mock import patch
        reader, policy, pair = self.signing_fixture()
        with patch.object(self.signer, "sign") as sign:
            for path in (reader, policy, pair):
                original = path.read_bytes()
                with self.subTest(missing=path.name):
                    path.unlink()
                    with self.assertRaisesRegex(PackageError, "package_required_"):
                        self.build()
                    path.write_bytes(original)
            for raw in (b"[]", b"{}", b"{", b'{"profile":1,"profile":2}', b" " * 4097,
                        json.dumps(dict(json.loads(original), extra=True)).encode()):
                with self.subTest(contract=raw[:24]):
                    pair.write_bytes(raw)
                    with self.assertRaises(PackageError):
                        self.build()
            pair.write_bytes(original)
            sign.assert_not_called()
        self.assertFalse(self.archive.exists())

    def test_signed_mixed_assessment_generations_refused_at_all_read_boundaries(self):
        from unittest.mock import patch
        from scripts.lib.axiom_runtime import packaging
        reader, policy, pair = self.signing_fixture()
        for index, changed in enumerate((reader, policy)):
            with self.subTest(changed=changed.name):
                original = changed.read_bytes()
                changed.write_bytes(original + b"\n# SYNTHETIC other generation\n")
                with patch.object(self.signer, "sign") as sign:
                    with self.assertRaisesRegex(PackageError, "package_signing_pair_mismatch"):
                        self.build()
                    sign.assert_not_called()
                installed = self.root / f"installed-{index}"
                # Only simulate a pre-check producer and installer. Signatures and
                # all manifest digests are real. Use the actual verifier below.
                with patch.object(packaging, "_require_signing_pair", return_value=None):
                    built = self.build()
                    extract_package(self.archive, installed, self.registry)
                second = self.root / "second"
                for operation in (lambda: verify_package(self.archive, self.registry),
                                  lambda: extract_package(self.archive, second, self.registry),
                                  lambda: verify_installed(installed, self.registry),
                                  lambda: packaging.verified_installed_members(
                                      installed, self.registry, expected_release_id=built["release_id"],
                                      select=lambda name: False)):
                    with self.assertRaisesRegex(PackageError, "package_signing_pair_mismatch"):
                        operation()
                self.assertFalse(second.exists())
                self.archive.unlink()
                changed.write_bytes(original)

    def test_legacy_pair_exception_requires_known_bytes_and_complete_application(self):
        reader, policy, pair = self.signing_fixture()
        pair.unlink()
        # Use the actual pre-contract update fixture, independently of today's reader.
        old = "59c51c8baad0baf3416e5e0a275ee7e415970cc2"
        for path in (reader, policy):
            member = path.relative_to(self.source).as_posix()
            path.write_bytes(subprocess.check_output(
                ["git", "show", f"{old}:{member}"], cwd=Path(__file__).resolve().parents[2]))
        self.git("add", "-u")
        self.add_runtime_module("application.py")
        self.build()
        verify_package(self.archive, self.registry)
        self.archive.unlink()
        for path in (reader, policy):
            with self.subTest(legacy_change=path.name):
                original = path.read_bytes()
                path.write_bytes(original + b"\n")
                with self.assertRaisesRegex(PackageError, "package_required_signing_pair_missing"):
                    self.build()
                path.write_bytes(original)
        policy.unlink()
        with self.assertRaisesRegex(PackageError, "package_required_signing_pair_missing"):
            self.build()

    def test_new_reviewed_pair_uses_exact_bytes_without_loading_programs(self):
        import hashlib
        reader, policy, pair = self.signing_fixture()
        reader.write_text("raise AssertionError('package code must never execute')\n")
        policy.write_text("package synthetic.only\n")
        contract = json.loads(pair.read_bytes())
        for path in (reader, policy):
            contract["sha256"][path.relative_to(self.source).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
        pair.write_text(json.dumps(contract))
        self.build()
        verify_package(self.archive, self.registry)
        destination = self.root / "installed"
        extract_package(self.archive, destination, self.registry)
        verify_installed(destination, self.registry)

    def test_domain_runtime_requires_both_releases_and_registry_before_signing(self):
        from unittest.mock import patch
        config, reader, devsecops, architecture = self.assessment_fixture()
        for missing in (config, reader, devsecops, architecture):
            with self.subTest(missing=missing.name), patch.object(self.signer, "sign") as sign:
                displaced = self.root / "displaced"
                missing.rename(displaced)
                try:
                    with self.assertRaisesRegex(PackageError, "package_required_"):
                        self.build()
                    sign.assert_not_called()
                    self.assertFalse(self.archive.exists())
                finally:
                    displaced.rename(missing)
        built = self.build()
        admitted = built["source"]["release_admission"]["included"]
        self.assertEqual({row["package"] for row in admitted},
                         {str(p.relative_to(self.source)) for p in (devsecops, architecture)})
        target = self.root / "installed"
        extract_package(self.archive, target, self.registry)
        self.assertEqual(verify_installed(target, self.registry)["release_id"], built["release_id"])

    def test_domain_consumers_require_reader_even_if_removed_from_index(self):
        _, reader, _, _ = self.assessment_fixture()
        reader.rename(self.root / "displaced")
        self.git("add", "-u")
        for module in ("measured_assurance.py", "domain_reports.py"):
            with self.subTest(module=module):
                consumer = reader.with_name(module)
                consumer.write_text("from .assessments import _source_profile\n")
                self.git("add", str(consumer.relative_to(self.source)))
                with self.assertRaisesRegex(PackageError, "package_required_assessment_module_missing"):
                    self.build()
                self.assertFalse(self.archive.exists())
                consumer.rename(self.root / module)
                self.git("add", "-u")

    def test_domain_runtime_refuses_deviating_registry_even_with_matching_member_bytes(self):
        config, _, _, _ = self.assessment_fixture()
        original = json.loads(config.read_bytes())
        for key, value in (("id", "other"), ("package", "releases/l1/v-other"), ("manifest_sha256", "0" * 64)):
            with self.subTest(key=key):
                row = dict(original["baselines"][0], **{key: value})
                config.write_text(json.dumps(dict(original, default_baseline=row["id"], baselines=[row])))
                with self.assertRaisesRegex(PackageError, "package_required_baseline"):
                    self.build()
                self.assertFalse(self.archive.exists())

    def test_legacy_signed_runtime_missing_required_baseline_refused_at_read_boundaries(self):
        _, _, devsecops, _ = self.assessment_fixture()
        devsecops.rename(self.root / "displaced")
        self.assert_incomplete_runtime_rejected()

    def test_application_without_assessment_modules_still_requires_baselines(self):
        self.add_runtime_module("application.py")
        self.assert_incomplete_runtime_rejected()

    def test_bootstrap_without_assessment_modules_still_requires_baselines(self):
        self.add_runtime_module("bootstrap.py")
        self.assert_incomplete_runtime_rejected()

    def add_runtime_module(self, name):
        path = Path("scripts/lib/axiom_runtime") / name
        (self.source / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(__file__).resolve().parents[2] / path, self.source / path)
        self.git("add", str(path))

    def assert_incomplete_runtime_rejected(self):
        from unittest.mock import patch
        from scripts.lib.axiom_runtime import packaging
        with self.assertRaisesRegex(PackageError, "package_required_baseline"):
            self.build()
        self.assertFalse(self.archive.exists())
        target = self.root / "installed"
        # Simulate the former builder and extractor only. The package and installed
        # files have valid ML-DSA signatures and matching manifests.
        with patch.object(packaging, "_require_assessment_baselines", return_value=None):
            self.build()
            extract_package(self.archive, target, self.registry)
        second = self.root / "second"
        for operation in (lambda: verify_package(self.archive, self.registry),
                          lambda: extract_package(self.archive, second, self.registry),
                          lambda: verify_installed(target, self.registry)):
            with self.assertRaisesRegex(PackageError, "package_required_baseline"):
                operation()
        self.assertFalse(second.exists())

    def test_only_admitted_checksum_verified_baseline_is_packaged(self):
        active, legacy, _ = self.baseline_fixture()
        # A preexisting historical mismatch is preserved; it is not admitted.
        historical = self.source / legacy / "source/policy.rego"
        historical.write_text("preexisting historical mismatch\n")
        before = historical.read_bytes()
        result = self.build()
        admission = result["source"]["release_admission"]
        self.assertEqual(admission["included"][0]["package"], active)
        self.assertEqual(admission["included"][0]["verified_checksum_members"], 2)
        self.assertEqual(admission["excluded"], [{"package": legacy,
            "reason": "unsupported_historical_package", "integrity": "not_assessed"}])
        self.assertEqual(verify_package(self.archive, self.registry)["source"]["release_admission"], admission)
        destination = self.root / "installed"
        extract_package(self.archive, destination, self.registry)
        self.assertTrue((destination / active / "source/policy.rego").is_file())
        self.assertFalse((destination / legacy).exists())
        self.assertEqual(historical.read_bytes(), before)

    def test_explicit_include_cannot_override_baseline_admission(self):
        _, legacy, _ = self.baseline_fixture()
        with self.assertRaisesRegex(PackageError, "explicit_unadmitted_release"):
            self.build(includes=[legacy])
        self.assertFalse(self.archive.exists())

    def test_tampered_active_baseline_and_manifest_are_refused_before_signing(self):
        active, _, _ = self.baseline_fixture()
        policy = self.source / active / "source/policy.rego"
        original = policy.read_bytes()
        policy.write_bytes(b"corrupt active policy")
        with self.assertRaisesRegex(PackageError, "^package_baseline_checksum_mismatch$"):
            self.build()
        self.assertFalse(self.archive.exists())
        policy.write_bytes(original)
        checksum = self.source / active / "checksums.sha256"
        checksum.write_bytes(checksum.read_bytes() + b"\n")
        with self.assertRaisesRegex(PackageError, "manifest_pin_mismatch"):
            self.build()

    def test_unchecksummed_extra_active_baseline_member_is_refused(self):
        active, _, _ = self.baseline_fixture()
        extra = self.source / active / "unexpected.txt"
        extra.write_text("not in released checksums")
        self.git("add", str(extra.relative_to(self.source)))
        with self.assertRaisesRegex(PackageError, "unverified_or_missing_members"):
            self.build()

    def test_public_registry_mode_normalisation_does_not_change_original_or_weaken_installed_check(self):
        _, _, config = self.baseline_fixture()
        config.chmod(0o600)
        before = config.read_bytes()
        self.build()
        self.assertEqual(config.stat().st_mode & 0o777, 0o600)
        self.assertEqual(config.read_bytes(), before)
        destination = self.root / "installed"
        extract_package(self.archive, destination, self.registry)
        installed = destination / "config/portable-runtime-compatibility.json"
        self.assertEqual(installed.stat().st_mode & 0o777, 0o644)
        installed.chmod(0o600)
        with self.assertRaisesRegex(PackageError, "content_mismatch"):
            verify_installed(destination, self.registry)

    def test_tracked_private_physical_modes_project_to_explicit_git_modes(self):
        python = self.source / "scripts/tracked.py"
        shell = self.source / "scripts/tracked.sh"
        python.write_bytes(b"public_source = True\n"); python.chmod(0o644)
        shell.write_bytes(b"#!/bin/sh\nexit 0\n"); shell.chmod(0o755)
        self.git("add", "scripts/tracked.py", "scripts/tracked.sh")
        python.chmod(0o600); shell.chmod(0o700)
        before = {path: (path.read_bytes(), path.stat().st_mode) for path in (python, shell)}
        self.build()
        destination = self.root / "installed"
        extract_package(self.archive, destination, self.registry)
        self.assertEqual((destination / "scripts/tracked.py").stat().st_mode & 0o777, 0o644)
        self.assertEqual((destination / "scripts/tracked.sh").stat().st_mode & 0o777, 0o755)
        for path, state in before.items():
            self.assertEqual((path.read_bytes(), path.stat().st_mode), state)

    def test_untracked_private_input_is_not_projected_to_public(self):
        for name, mode in (("private-candidate.json", 0o600), ("private-script.sh", 0o700)):
            with self.subTest(name=name):
                path = self.source / "scripts" / name
                path.write_bytes(b"private candidate bytes"); path.chmod(mode)
                with self.assertRaises(PackageError):
                    self.build(includes=[str(path.relative_to(self.source))])
                self.assertFalse(self.archive.exists())
                path.unlink()

    def test_tracked_group_writable_and_hardlinked_inputs_remain_rejected(self):
        code = self.source / "scripts/axiom_runtime.py"
        for mode in (0o664, 0o775):
            code.chmod(mode)
            with self.assertRaises(PackageError):
                self.build()
        code.chmod(0o755)
        import os
        os.link(code, self.root / "foreign-hardlink")
        with self.assertRaises(PackageError):
            self.build()

    def test_projection_does_not_hide_physical_mode_change_during_signing(self):
        code = self.source / "model/example.json"
        code.chmod(0o600)
        original = self.signer.sign
        def sign(*args, **kwargs):
            result = original(*args, **kwargs)
            code.chmod(0o644)
            return result
        self.signer.sign = sign
        with self.assertRaisesRegex(PackageError, "changed_during_build"):
            self.build()
        self.assertFalse(self.archive.exists())


if __name__ == "__main__":
    unittest.main()
