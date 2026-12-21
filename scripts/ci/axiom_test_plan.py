#!/usr/bin/env python3
"""Conservative CI selection and fail-closed result checking; no product policy."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile

SHA = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"[0-9a-f]{64}")
# Only explanatory documentation is cheap. Governance documents are runtime inputs.
EXPLANATORY = ("docs/operations/guides/", "docs/operations/agents/", "docs/demos/")
OPERATING = ("scripts/lib/axiom_runtime/", "services/control-center-api/", "tests/axiom_runtime/",
             "schemas/axiom-", "config/axiom-", "model/", "architecture/", "policies/",
             "docs/governance/", "requirements/native-sources/")
DEPLOYMENT = ("infra/", "scripts/deploy_vm.", "scripts/lib/vm_deployment.py",
              "scripts/lib/consumer", "scripts/lib/portable", "scripts/consumer_intake.py",
              "scripts/portable_consumer_intake.py", "scripts/intake_portable_evidence.py",
              "scripts/lib/private_credentials.py", "config/portable-", "tests/integration/",
              "tests/test_vm_", "tests/test_consumer", "tests/test_portable", "tests/test_private_credentials")
SHARED = ("requirements", ".github/", ".node-version", "scripts/ci/", "tests/test_axiom_ci_")
# Finite genuine suites, with current minimum case counts. Additions are allowed;
# deletion, failed imports, empty discovery and skipped mandatory cases fail CI.
SMOKE_CLASSES = (("test_axiom_runtime_crypto.RuntimeCryptoTests", 12),
                 ("test_axiom_runtime_bootstrap.NativeRuntimeTests", 9))


def selection(changes: list[tuple[str, str]], *, full: bool = False) -> dict:
    # Platform breadth is an explicit qualification axis, never a side effect of
    # a cumulative PR diff. Long-lived PRs retain every unresolved operating gate.
    runtime = True
    postgres = update = long_vm = full
    full_matrix = full
    reasons = ["explicit_full_qualification"] if full else []
    for status, path in changes:
        if status not in ("A", "M"):
            postgres = update = long_vm = True
            reasons.append("deleted_renamed_or_unknown_change")
        elif (path.startswith(SHARED) or Path(path).name.startswith("requirements")
              or Path(path).name in ("package-lock.json", "pyproject.toml")):
            postgres = update = long_vm = True
            reasons.append("shared_dependency_or_workflow")
        elif path.startswith(DEPLOYMENT):
            runtime = postgres = update = long_vm = True
            reasons.append("deployment_or_credentials")
        elif path.startswith(OPERATING) or path in ("scripts/axiom_runtime.py", "scripts/package_axiom_runtime.py"):
            runtime = postgres = update = True
            reasons.append("runtime_state_or_shared_runtime_input")
        elif path.startswith("apps/control-center/"):
            runtime = update = True
            reasons.append("packaged_control_center")
        elif path.startswith(EXPLANATORY) and path.endswith(".md"):
            reasons.append("explanatory_documentation")
        else:
            postgres = update = long_vm = True
            reasons.append("unclassified_path")
    if not changes and not full:
        # A missing or empty diff must never silently remove the expensive gates.
        postgres = update = long_vm = True
        reasons.append("empty_or_unavailable_diff")
    matrix = [{"os": system, "runner": "ubuntu-24.04" if system == "ubuntu-latest" else system,
               "python": version, "full": full_matrix or (system == "ubuntu-latest" and version == "3.13")}
              for system in ("macos-latest", "ubuntu-latest") for version in ("3.12", "3.13")]
    return {"runtime": runtime, "postgres": postgres, "update": update, "long_vm": long_vm,
            "full_matrix": full_matrix, "platform_scope": "full" if full else "reference_and_smokes",
            "safety_scope": "cumulative_pr_diff" if not full else "all",
            "matrix": {"include": matrix}, "reasons": sorted(set(reasons))}


def checked_source(requested: str = "", root=None) -> dict:
    git = ['git'] + (['-C', str(root)] if root is not None else [])
    source = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    if not SHA.fullmatch(source) or (requested and (not SHA.fullmatch(requested) or requested != source)):
        raise ValueError("exact_checked_out_source_required")
    return {"source_sha": source,
            "source_tree": subprocess.check_output([*git, "rev-parse", "HEAD^{tree}"], text=True).strip(),
            "workflow_sha": os.environ.get("WORKFLOW_SHA")}


def smoke_cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from smoke_cases(item)
        else:
            yield item


def load_smoke_suite(root: Path) -> unittest.TestSuite:
    for path in (root, root / "scripts", root / "services/control-center-api", root / "tests/axiom_runtime"):
        sys.path.insert(0, str(path))
    suite = unittest.TestSuite()
    seen = set()
    for name, minimum in SMOKE_CLASSES:
        selected = unittest.defaultTestLoader.loadTestsFromName(name)
        ids = [case.id() for case in smoke_cases(selected)]
        if (len(ids) < minimum or any(not item.startswith(name + ".") for item in ids)
                or len(set(ids)) != len(ids) or seen.intersection(ids)):
            raise ValueError("mandatory_smoke_cases_missing:" + name)
        seen.update(ids)
        suite.addTests(selected)
    return suite


MEASURED_MODULE = "test_axiom_runtime_native_measured_result_intake"


def measured_postgres_ids(ids: list[str], *, routine: bool) -> set[str]:
    """Narrow only the known SQLite/diagnostic overlap with the full reference job."""
    required = {
        MEASURED_MODULE + ".NativeMeasuredPostgreSQLTests." + name for name in (
            "test_concurrent_postgresql_delivery_and_explicit_redelivery_keep_one_business_record",
            "test_signed_fresh_postgresql_restore_keeps_measured_and_consolidated_history",
        )
    }
    found = set(ids)
    if (len(found) != len(ids) or not required <= found
            or any(not name.startswith(MEASURED_MODULE + ".") for name in found)):
        raise ValueError("measured_postgres_inventory_invalid")
    reference = Counter(name.rsplit(".", 1)[0] for name in found - required)
    if routine and reference == {
        MEASURED_MODULE + ".IntakeDiagnosticTests": 6,
        MEASURED_MODULE + ".NativeMeasuredCurrentParentTests": 5,
        MEASURED_MODULE + ".NativeMeasuredIntakeTests": 13,
    }:
        return required
    return found


def check_measured_postgres_result(result: unittest.TestResult, expected: int) -> None:
    if (expected < 2 or result.testsRun != expected or not result.wasSuccessful()
            or result.skipped or result.expectedFailures):
        raise ValueError("measured_postgres_execution_incomplete")


def run_measured_postgres(root: Path) -> None:
    loader = unittest.TestLoader()
    suite = loader.discover(str(root / "tests/axiom_runtime"), pattern=MEASURED_MODULE + ".py")
    cases = list(smoke_cases(suite))
    selected = measured_postgres_ids([case.id() for case in cases],
                                     routine=os.environ.get("AXIOM_MEASURED_PR") == "true")
    if loader.errors:
        raise ValueError("measured_postgres_inventory_invalid")
    tests = unittest.TestSuite(case for case in cases if case.id() in selected)
    result = unittest.TextTestRunner(verbosity=2).run(tests)
    check_measured_postgres_result(result, len(selected))
    print(json.dumps({"measured_intake_discovered": len(cases), "executed": result.testsRun,
                      "assigned_to_reference_job": len(cases) - len(selected)}))


def check_smoke_result(result: unittest.TestResult, expected: int) -> None:
    if (expected <= 0 or result.testsRun != expected or not result.wasSuccessful()
            or result.skipped or result.expectedFailures):
        raise ValueError("mandatory_smoke_execution_incomplete")


def run_smoke(root: Path) -> None:
    suite = load_smoke_suite(root)
    expected = suite.countTestCases()
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    check_smoke_result(result, expected)
    print(json.dumps({"smoke_tests_run": result.testsRun, "skipped": 0, "classes": SMOKE_CLASSES}))


def check_results(plan: dict, needs: dict, family: str) -> None:
    if family not in ('runtime', 'vm'): raise ValueError('test_family_required')
    required = {"native": plan["runtime"], "postgres": plan["postgres"],
                "native-installation": True, "github-artifact-qualification": True} if family == "runtime" else {
                    "consumer-service-smoke": True, "disposable-ubuntu": plan["long_vm"],
                    "native-package-update": plan["update"]}
    if set(needs) != {"test-plan", *required} or needs["test-plan"]["result"] != "success":
        raise ValueError("test_plan_missing_or_unsuccessful")
    for name, needed in required.items():
        result = needs[name]["result"]
        if (needed and result != "success") or (not needed and result not in ("success", "skipped")):
            raise ValueError("required_test_incomplete:" + name)
    if plan.get('qualification_mode') == 'release':
        outputs = (needs['native-installation']['outputs'] if family == 'runtime'
                   else needs['native-package-update']['outputs'])
        binding = json.loads(outputs['candidate_binding'])
        require_candidate_result(binding, plan['source_sha'], plan['candidate_artifact_sha256'],
                                 'installation_qualified' if family == 'runtime' else 'update_qualified')


def require_candidate_result(binding, source, digest, qualification):
    if (not SHA.fullmatch(source) or not DIGEST.fullmatch(digest)
            or binding.get('source_sha') != source or binding.get('archive_sha256') != digest
            or binding.get('release_authorized') is not False
            or binding.get('signature_verified') is not True or binding.get(qualification) is not True
            or not DIGEST.fullmatch(binding.get('archive_sha256', ''))
            or not DIGEST.fullmatch(binding.get('trust_profile_sha256', ''))
            or not re.fullmatch('[1-9][0-9]*', binding.get('workflow_run_id', ''))
            or not re.fullmatch('[0-9a-f]{128}', binding.get('archive_sha512', ''))):
        raise ValueError('same_candidate_qualification_required')


def qualification_results(needs):
    if set(needs) != {'resolve', 'runtime', 'vm', 'vm-release'}:
        raise ValueError('qualification_job_set_invalid')
    if any(needs[n]['result'] != 'success' for n in ('resolve', 'runtime')):
        raise ValueError('required_qualification_incomplete')
    info = needs['resolve']['outputs']
    if info['mode'] not in ('full', 'release'): raise ValueError('qualification_mode_invalid')
    if not SHA.fullmatch(info['source_sha']): raise ValueError('qualification_source_required')
    release = info['mode'] == 'release'
    selected, optional = ('vm-release', 'vm') if release else ('vm', 'vm-release')
    if needs[selected]['result'] != 'success' or needs[optional]['result'] != 'skipped':
        raise ValueError('required_qualification_incomplete')
    if release:
        left = json.loads(needs['runtime']['outputs']['candidate_binding'])
        right = json.loads(needs['vm-release']['outputs']['candidate_binding'])
        require_candidate_result(left, info['source_sha'], info['digest'], 'installation_qualified')
        require_candidate_result(right, info['source_sha'], info['digest'], 'update_qualified')
        joined = ('archive_sha512', 'release_id', 'trust_profile_sha256', 'workflow_run_id')
        if tuple(left[k] for k in joined) != tuple(right[k] for k in joined):
            raise ValueError('candidate_qualification_join_mismatch')
        if not str(left['artifact_id']) == str(info['artifact_id']) == str(right['artifact_id']):
            raise ValueError('candidate_qualification_artifact_mismatch')


def strict_json(raw):
    def unique(pairs):
        value = {}
        for key, entry in pairs:
            if key in value: raise ValueError('duplicate_candidate_metadata')
            value[key] = entry
        return value
    def invalid(_): raise ValueError('nonfinite_candidate_metadata')
    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)


def regular_bytes(path, maximum):
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('regular_candidate_input_required')
        value = stream.read(maximum + 1)
    if len(value) > maximum: raise ValueError('candidate_input_limit')
    return value


def exclusive(path, raw):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, 'wb') as stream: stream.write(raw)


def tracked_bytes(root, relative, maximum):
    path = Path(relative)
    if (not isinstance(relative, str) or not relative or path.is_absolute()
            or '..' in path.parts or '\\' in relative or any(ord(c) < 32 for c in relative)):
        raise ValueError('repository_relative_trust_input_required')
    if any((root / Path(*path.parts[:i])).is_symlink() for i in range(1, len(path.parts) + 1)):
        raise ValueError('trust_input_symlink_refused')
    raw = regular_bytes(root / path, maximum)
    committed = subprocess.check_output(['git', '-C', str(root), 'show', 'HEAD:' + relative])
    if raw != committed: raise ValueError('trust_input_differs_from_checked_source')
    return raw


def candidate_registry(root, relative, destination):
    """Materialize reviewed Git public roots, never roots supplied by a packet."""
    if not relative.startswith(('config/', 'model/')):
        raise ValueError('reviewed_candidate_trust_profile_required')
    raw = tracked_bytes(root, relative, 1024 * 1024)
    profile = strict_json(raw)
    if (set(profile) != {'schema_version', 'keys'} or type(profile['schema_version']) is not int or profile['schema_version'] != 1
            or type(profile['keys']) is not list or not profile['keys']):
        raise ValueError('candidate_public_trust_profile_invalid')
    for row in profile['keys']:
        public = tracked_bytes(root, row['public_key_path'], 64 * 1024)
        if hashlib.sha512(public).hexdigest() != row['public_key_sha512']:
            raise ValueError('candidate_public_key_digest_mismatch')
        row['public_key_path'] = str(root / row['public_key_path'])
    exclusive(destination, json.dumps(profile, sort_keys=True).encode())
    return hashlib.sha256(raw).hexdigest()


def verified_candidate(root, archive, registry, expected_source):
    sys.path.insert(0, str(root / 'scripts'))
    from lib.axiom_runtime.packaging import load_trust_registry, verify_package
    package = verify_package(archive, load_trust_registry(registry))
    if package['source']['revision'] != expected_source:
        raise ValueError('candidate_package_revision_mismatch')
    return package


def candidate_packet(root, directory, source, digest, profile, *, received=False):
    if not SHA.fullmatch(source) or not DIGEST.fullmatch(digest):
        raise ValueError('exact_candidate_identity_required')
    if checked_source(source, root)['source_sha'] != source:
        raise ValueError('candidate_source_mismatch')
    run_id = os.environ.get('GITHUB_RUN_ID', '')
    if not re.fullmatch('[1-9][0-9]*', run_id): raise ValueError('candidate_run_identity_required')
    registry = directory.parent / ('candidate-registry-' + directory.name + '.json')
    profile_digest = candidate_registry(root, profile, registry)
    if received:
        if directory.is_symlink() or {p.name for p in directory.iterdir()} != {'candidate.tar.gz', 'binding.json'}:
            raise ValueError('exact_candidate_packet_required')
        binding = strict_json(regular_bytes(directory / 'binding.json', 32768))
        if (binding.get('profile') != 'axiom-ci-candidate-artifact-binding-v1'
                or binding.get('workflow_run_id') != run_id or binding.get('source_sha') != source
                or binding.get('archive_sha256') != digest or binding.get('trust_profile_sha256') != profile_digest
                or str(binding.get('artifact_id')) != os.environ['CANDIDATE_ARTIFACT_ID']
                or binding.get('release_authorized') is not False or binding.get('signature_verified') is not True):
            raise ValueError('candidate_packet_context_mismatch')
    else:
        archive_zip = Path(os.environ['CANDIDATE_ZIP'])
        metadata = strict_json(regular_bytes(Path(os.environ['CANDIDATE_METADATA']), 1024 * 1024))
        if str(metadata['id']) != os.environ['CANDIDATE_ARTIFACT_ID']:
            raise ValueError('candidate_artifact_identity_mismatch')
        binding = artifact_binding(archive_zip, digest, source, metadata)
        directory.mkdir(mode=0o700)
        with zipfile.ZipFile(archive_zip) as bundle:
            exclusive(directory / 'candidate.tar.gz', bundle.read('candidate.tar.gz'))
    raw = regular_bytes(directory / 'candidate.tar.gz', 32 * 1024 * 1024)
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError('candidate_artifact_digest_mismatch')
    package = verified_candidate(root, directory / 'candidate.tar.gz', registry, source)
    if received and (binding.get('release_id') != package['release_id']
                     or binding.get('archive_sha512') != hashlib.sha512(raw).hexdigest()):
        raise ValueError('candidate_packet_content_mismatch')
    binding.update(workflow_run_id=run_id, trust_profile_sha256=profile_digest,
                   archive_sha512=hashlib.sha512(raw).hexdigest(), release_id=package['release_id'],
                   signature_verified=True)
    if not received: exclusive(directory / 'binding.json', json.dumps(binding, sort_keys=True).encode())
    return binding, registry


def candidate_result(directory, summary, family, source, digest, *, root=None, expected_profile=None):
    if family not in ('install', 'update'): raise ValueError('candidate_family_required')
    if not SHA.fullmatch(source) or not DIGEST.fullmatch(digest):
        raise ValueError('exact_candidate_identity_required')
    binding = strict_json(regular_bytes(directory / 'binding.json', 32768))
    raw = regular_bytes(directory / 'candidate.tar.gz', 32 * 1024 * 1024)
    if (binding.get('source_sha') != source or binding.get('archive_sha256') != digest
            or binding.get('workflow_run_id') != os.environ['GITHUB_RUN_ID']
            or binding.get('signature_verified') is not True
            or binding['archive_sha256'] != hashlib.sha256(raw).hexdigest()
            or binding['archive_sha512'] != hashlib.sha512(raw).hexdigest()):
        raise ValueError('qualified_candidate_input_changed')
    observed = strict_json(regular_bytes(summary, 8 * 1024 * 1024))
    if observed.get('status') != 'passed':
        raise ValueError('candidate_operating_qualification_incomplete')
    if family == 'install' and (observed.get('package_mode') != 'supplied_candidate'
                               or observed.get('signature_verified') is not True):
        raise ValueError('supplied_candidate_installation_required')
    if family == 'install':
        identity = checked_source(source, root)
        reader = subprocess.check_output(['git', 'show', source + ':scripts/lib/axiom_runtime/permissions.py'],
                                         cwd=root)
        acl = observed.get('checks', {}).get('installed-private-configuration-acl')
        if (type(acl) is not dict or acl.get('passed') is not True
                or acl.get('reader_sha256') != hashlib.sha256(reader).hexdigest()
                or acl.get('cases') != ['reader', 'masked-user', 'extra-user', 'owning-group', 'named-group']):
            raise ValueError('candidate_source_profile_or_operating_checks_mismatch')
        required_checks = ('native-https-tls13-and-refusals', 'authenticated-worker-evidence',
            'staged-tls-keeps-active-material', 'restart-durable-state-and-idempotency',
            'tamper-rejected', 'package-inputs-preserved')
        if (expected_profile not in [dict(ubuntu_version=v, architecture=a)
                for v in ('24.04', '26.04') for a in ('x86_64', 'aarch64')]
                or observed.get('source_revision') != source
                or observed.get('qualified_source_tree') != identity['source_tree']
                or observed.get('expected_profile') != expected_profile
                or any(observed.get(key) != value for key, value in expected_profile.items())
                or any(observed.get('checks', {}).get(name, {}).get('passed') is not True
                       for name in required_checks)):
            raise ValueError('candidate_source_profile_or_operating_checks_mismatch')
    package = observed if family == 'install' else observed['packages']['B']
    if (package['release_id'], package['archive_sha512']) != (binding['release_id'], binding['archive_sha512']):
        raise ValueError('qualified_candidate_summary_mismatch')
    binding['installation_qualified' if family == 'install' else 'update_qualified'] = True
    if family == 'install': binding['installed_artifact_qualified'] = True
    return binding


def artifact_binding(archive_zip: Path, expected_digest: str, source_sha: str, metadata: dict) -> dict:
    """Bind actual RC bytes to CI. Signature/installed-payload qualification stays separate."""
    if not DIGEST.fullmatch(expected_digest) or not SHA.fullmatch(source_sha):
        raise ValueError("exact_candidate_identity_required")
    if archive_zip.stat().st_size > 64 * 1024**2:
        raise ValueError("candidate_artifact_too_large")
    if metadata.get("expired") is not False or metadata.get("workflow_run", {}).get("head_sha") != source_sha:
        raise ValueError("candidate_artifact_source_mismatch")
    with zipfile.ZipFile(archive_zip) as bundle:
        entries = bundle.infolist()
        if len(entries) != 1 or entries[0].filename != "candidate.tar.gz" or entries[0].file_size > 32 * 1024**2:
            raise ValueError("single_candidate_tarball_required")
        item = entries[0]
        if item.flag_bits & 1 or ((item.external_attr >> 16) & 0o170000) not in (0, 0o100000):
            raise ValueError("regular_candidate_tarball_required")
        digest = hashlib.sha256(bundle.read(item)).hexdigest()
    if digest != expected_digest:
        raise ValueError("candidate_artifact_digest_mismatch")
    return {"profile": "axiom-ci-candidate-artifact-binding-v1", "source_sha": source_sha,
            "artifact_id": metadata["id"], "archive_sha256": digest, "digest_verified": True,
            "signature_verified": False, "installed_artifact_qualified": False, "release_authorized": False}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "check", "bind-artifact", "smoke", "measured-postgres", "record-source",
                                          "prepare-candidate", "use-candidate", "candidate-result", "check-qualification"))
    parser.add_argument("--family", choices=("runtime", "vm", "install", "update"))
    args = parser.parse_args()
    if args.command == 'check-qualification':
        qualification_results(json.loads(os.environ['JOB_RESULTS']))
        return
    if args.command in ('prepare-candidate', 'use-candidate', 'candidate-result'):
        directory = Path(os.environ['CANDIDATE_DIR'])
        if args.command == 'candidate-result':
            result = candidate_result(directory, Path(os.environ['CANDIDATE_SUMMARY']), args.family,
                                      os.environ['SOURCE_SHA'], os.environ['CANDIDATE_SHA256'],
                                      root=Path(__file__).resolve().parents[2], expected_profile={
                                          'ubuntu_version': os.environ.get('CANDIDATE_UBUNTU'),
                                          'architecture': os.environ.get('CANDIDATE_ARCHITECTURE')})
        else:
            result, registry = candidate_packet(Path(__file__).resolve().parents[2], directory,
                os.environ['SOURCE_SHA'], os.environ['CANDIDATE_SHA256'], os.environ['CANDIDATE_TRUST_PROFILE'],
                received=args.command == 'use-candidate')
            with open(os.environ['GITHUB_ENV'], 'a') as output:
                output.write('CANDIDATE_ARCHIVE=' + str(directory / 'candidate.tar.gz') + '\n')
                output.write('CANDIDATE_SHA512=' + result['archive_sha512'] + '\n')
                output.write('CANDIDATE_REGISTRY=' + str(registry) + '\n')
        with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
            output.write('binding=' + json.dumps(result, sort_keys=True, separators=(',', ':')) + '\n')
        print(json.dumps(result, sort_keys=True))
        return
    if args.command == "measured-postgres":
        run_measured_postgres(Path(__file__).resolve().parents[2])
        return
    if args.command == "smoke":
        run_smoke(Path(__file__).resolve().parents[2])
        return
    if args.command == "record-source":
        requested = os.environ.get("REQUESTED_SOURCE_SHA", "")
        if not SHA.fullmatch(requested):
            raise ValueError("exact_source_identity_required")
        value = json.dumps(checked_source(requested), sort_keys=True)
        print(value)
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            summary.write("Checked-out source identity: `" + value + "`\n")
        return
    if args.command == "check":
        check_results(json.loads(os.environ["TEST_PLAN"]), json.loads(os.environ["JOB_RESULTS"]), args.family)
        return
    if args.command == "bind-artifact":
        result = artifact_binding(Path(os.environ["CANDIDATE_ZIP"]), os.environ["CANDIDATE_SHA256"],
                                  os.environ["SOURCE_SHA"], json.loads(Path(os.environ["CANDIDATE_METADATA"]).read_text()))
        print(json.dumps(result, sort_keys=True))
        return
    requested = os.environ.get("REQUESTED_SOURCE_SHA", "")
    identity = checked_source(requested)
    source = identity["source_sha"]
    mode = os.environ.get("QUALIFICATION_MODE", "full") or "full"
    if mode not in ("full", "release"):
        raise ValueError("unknown_qualification_mode")
    artifact = os.environ.get("CANDIDATE_SHA256", "")
    artifact_id = os.environ.get("CANDIDATE_ARTIFACT_ID", "")
    if mode == "release" and (not requested or not DIGEST.fullmatch(artifact) or not re.fullmatch(r"[1-9][0-9]*", artifact_id)):
        raise ValueError("release_source_and_artifact_required")
    if mode == 'release':
        profile = os.environ.get('CANDIDATE_TRUST_PROFILE', '')
        if not profile.startswith(('config/', 'model/')) or '..' in Path(profile).parts:
            raise ValueError('reviewed_candidate_trust_profile_required')
        if args.family == 'vm' and not re.fullmatch('[1-9][0-9]*', os.environ.get('CANDIDATE_PACKET_ID', '')):
            raise ValueError('admitted_current_run_candidate_packet_required')
        # Refuse missing/stale roots before starting any expensive matrix or
        # privileged operating check. No candidate can supply these roots.
        with tempfile.TemporaryDirectory(prefix='axiom-ci-public-root-check-') as folder:
            candidate_registry(Path.cwd().resolve(), profile, Path(folder) / 'public-trust.json')
    full = os.environ["GITHUB_EVENT_NAME"] != "pull_request"
    changes = []
    base = os.environ.get("PR_BASE_SHA", "")
    if not full and SHA.fullmatch(base):
        raw = subprocess.check_output(["git", "diff", "--name-status", "--no-renames", "-z", base, source])
        fields = raw.decode("utf-8").split("\0")[:-1]
        if len(fields) % 2:
            raise ValueError("ambiguous_change_inventory")
        changes = list(zip(fields[::2], fields[1::2]))
    plan = selection(changes, full=full)
    plan.update(**identity, qualification_mode=mode,
                candidate_artifact_sha256=artifact, candidate_artifact_id=artifact_id)
    value = json.dumps(plan, separators=(",", ":"), sort_keys=True)
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        output.write("plan=" + value + "\nsource_sha=" + source + "\n")
        for key in ("runtime", "postgres", "update", "long_vm", "full_matrix"):
            output.write(key + "=" + str(plan[key]).lower() + "\n")
        output.write("matrix=" + json.dumps(plan["matrix"], separators=(",", ":")) + "\n")
    print(value)


if __name__ == "__main__":
    main()
