"""Synthetic decisions and real signed installations. No external Git index at projection time."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

import yaml

import test_axiom_runtime_packaging as fixtures
from scripts.lib.axiom_runtime.packaging import extract_package, verify_installed

ROOT = Path(__file__).resolve().parents[2]
REGISTER = "model/documents/source-document-register.yaml"
SNAPSHOT = "status/document-consistency-public-projection.json"
CLI = ROOT / "scripts/package_axiom_runtime.py"


def digest(data):
    return hashlib.sha256(data).hexdigest()


class InstalledDocumentReviewTests(unittest.TestCase):
    def setUp(self):
        f = self.fixture = fixtures.RuntimePackagingTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.register = (ROOT / REGISTER).read_bytes()
        self.documents = {d["id"]: d for d in yaml.safe_load(self.register)["documents"]
                          if d["source_path"].endswith(".requirements.md")}
        self.sources = [d["source_path"] for d in self.documents.values()]
        for name in [REGISTER, SNAPSHOT, *self.sources,
                     *(str(p.relative_to(ROOT)) for p in (ROOT / "schemas").glob("document-consistency-*.json"))]:
            path = f.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, path)
        self.registry = f.root / "operator.json"
        self.registry.write_text(json.dumps({"schema_version": 1, "keys": [
            {**vars(f.key), "public_key_path": str(f.public)}
        ]}))
        self.destination = f.root / "installed"

    def install(self):
        self.fixture.git("add", ".")
        self.release = self.fixture.build()["release_id"]
        extract_package(self.fixture.archive, self.destination, self.fixture.registry)

    def invoke(self, *args, refused=False, release=None, registry=None):
        result = subprocess.run(
            [sys.executable, "-B", str(CLI), "document-review", "--destination", self.destination,
             "--release-id", release or self.release, "--trust-registry", registry or self.registry, *args],
            cwd=self.fixture.root, env={**os.environ, "PATH": "", "PYTHONPATH": ""},
            capture_output=True, text=True, timeout=30)
        self.assertNotIn("PRIVATE-CANARY", result.stdout + result.stderr)
        if refused:
            self.assertEqual((result.returncode, result.stdout, result.stderr),
                             (2, "", "AXIOM document review refused.\n"))
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout)

    def inputs(self, *, change=None):
        manifest = json.loads((ROOT / "docs/examples/document-consistency-review-phase1-source-manifest.json").read_bytes())
        manifest["source_register_sha256"] = digest(self.register)
        for doc in manifest["source_documents"]:
            doc["status"] = self.documents[doc["id"]]["status"]
        if change:
            change(manifest)
        raw = json.dumps(manifest, indent=2).encode()
        report = json.loads((ROOT / "docs/examples/document-consistency-review-phase2-live-pilot-report.json").read_bytes())
        report["scope"]["source_manifest_sha256"] = digest(raw)
        report["review_id"] = "synthetic-installed-review"
        report["overall_status"] = "synthetic_only"
        report["execution"].update(mode="synthetic_fixture", status="completed")
        report["semantic_review"].update(status="synthetic_only", finding_count=1, validated_count=1)
        finding = {
            "finding_id": "DCR-SEM-001", "category": "conflict", "statement": "PRIVATE-CANARY",
            "interpretation": "PRIVATE-CANARY", "recommendation": "PRIVATE-CANARY",
            "semantic_state": "proposed", "confidence": 0.8,
            "applicability": {"status": "same_context", "rationale": "PRIVATE-CANARY"},
            "evidence": [{"excerpt": "PRIVATE-CANARY"}], "search_scope": None, "evidence_status": "valid",
            "disposition": "unconfirmed", "validation_errors": [],
        }
        report["findings"] = [finding]
        decision = {
            "schema_version": "1.0.0", "decision_type": "document_consistency_human_decision",
            "decision_id": "DCR-DEC-001", "review_id": report["review_id"], "finding_id": finding["finding_id"],
            "source_manifest_sha256": digest(raw),
            "finding_sha256": digest(json.dumps(finding, sort_keys=True, separators=(",", ":")).encode()),
            "classification": "unclear", "decided_at": "2026-12-14T17:00:00Z",
            "reviewer": {"reviewer_id": "PRIVATE-CANARY", "reviewer_role": "SYNTHETIC"},
            "rationale": "PRIVATE-CANARY", "next_action": None,
        }
        self.report, self.manifest, self.decision = (self.fixture.root / name for name in ("report", "manifest", "decision"))
        self.report.write_text(json.dumps(report))
        self.manifest.write_bytes(raw)
        self.decision.write_text(json.dumps(decision))
        return ["--report", self.report, "--manifest", self.manifest,
                "--decision", self.decision, "--comparison-count", "2"]

    def test_signed_snapshot_stays_stale_without_git(self):
        self.install()
        snapshot = self.invoke()
        self.assertEqual(snapshot["audience"], "public_redacted")
        self.assertEqual(snapshot["freshness"]["status"], "stale")
        self.assertEqual(snapshot["coverage"]["source_integrity_verified_count"], 0)
        self.assertFalse((self.destination / ".git").exists())
        self.assertEqual(verify_installed(self.destination, self.fixture.registry)["release_id"], self.release)

    def test_private_decisions_project_without_installation_writes(self):
        self.install()
        result = self.invoke(*self.inputs())
        self.assertEqual(result["freshness"]["status"], "current")
        self.assertEqual(result["overall_status"], "synthetic_only")
        self.assertEqual(result["scope"]["source_ids"], [])
        self.assertEqual(result["documents"], [])
        self.assertEqual(result["coverage"]["source_population_count"], len(self.sources))
        self.assertEqual(result["semantic_comparison_coverage"]["assessed_count"], 2)
        self.assertEqual(result["sections"]["human_decisions"], "recorded_locally_details_withheld")
        self.assertEqual(verify_installed(self.destination, self.fixture.registry)["release_id"], self.release)

    def test_invalid_identity_tamper_and_untrusted_inputs_refused(self):
        self.install()
        self.invoke(release="0" * 128, refused=True)
        self.invoke(registry=self.destination / SNAPSHOT, refused=True)
        unknown = self.fixture.root / "no-trusted-keys.json"
        unknown.write_text(json.dumps({"schema_version": 1, "keys": []}))
        self.invoke(registry=unknown, refused=True)
        signature = self.destination / ".axiom-package-signature.json"
        original = signature.read_bytes()
        signature.write_text("{}")
        self.invoke(refused=True)
        signature.write_bytes(original)
        # An unrelated member must still be verified, even if it is never projected.
        (self.destination / "model/example.json").write_text("PRIVATE-CANARY")
        self.invoke(refused=True)

    def test_partial_or_stale_reviews_never_fall_back_to_saved_snapshot(self):
        self.install()
        self.invoke("--comparison-count", "1", refused=True)
        args = self.inputs()
        self.decision.write_text('{"private":"PRIVATE-CANARY"}')
        self.invoke(*args, refused=True)
        args = self.inputs()
        self.manifest.write_bytes(self.manifest.read_bytes() + b"\n")
        self.invoke(*args, refused=True)
        self.invoke(*self.inputs(change=lambda m: m["source_documents"][0].update(content_sha256="0" * 64)),
                    refused=True)
        self.invoke(*self.inputs(change=lambda m: m.update(source_register_sha256="0" * 64)), refused=True)
        self.invoke(*self.inputs(change=lambda m: m["source_documents"][0].update(status="intake")), refused=True)
        self.invoke(*self.inputs(change=lambda m: m["source_documents"].append(deepcopy(m["source_documents"][0]))),
                    refused=True)

    def test_signed_but_incomplete_register_population_is_refused(self):
        (self.fixture.source / self.sources[-1]).unlink()
        self.install()
        self.invoke(refused=True)
