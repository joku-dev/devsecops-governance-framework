import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import generate_pra_requirement_platform_review as review
import validate_requirement_lifecycle as validator


def catalog(authorized=("controls",)):
    return {"requirements": [{
        "id": "GRQ-000001", "active_revision": 1,
        "revisions": [{"revision": 1, "status": "effective", "authorized_derivations": list(authorized),
                       "runtime_enforcement": "none"}],
    }]}


def entry(digest, artifact_type="controls", requirement_ref="GRQ-000001@rev1"):
    return {
        "id": "RTA-000001", "requirement_ref": requirement_ref, "source_requirement_refs": ["SRC-1"],
        "artifact": {"path": "model/controls/control.yaml", "type": artifact_type,
                     "artifact_id": "CONTROL-1", "sha256": digest},
        "relationship": "adopts",
        "decision": {"kind": "adoption", "status": "effective", "decided_by": "owner",
                     "decision_role": "governance-owner", "decided_at": "2026-10-10T00:00:00Z",
                     "decision_ref": "docs/governance/change-requests/GCR.md", "equivalence": "equivalent",
                     "equivalence_evidence": ["review:1"]},
        "enforcement": "none",
    }


class RequirementArtifactRegisterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "model/controls").mkdir(parents=True)
        (self.root / "docs/governance/change-requests").mkdir(parents=True)
        self.artifact = self.root / "model/controls/control.yaml"
        self.artifact.write_text("control: stable\n", encoding="utf-8")
        (self.root / "docs/governance/change-requests/GCR.md").write_text("decision\n", encoding="utf-8")
        self.digest = hashlib.sha256(self.artifact.read_bytes()).hexdigest()

    def tearDown(self):
        self.temp.cleanup()

    def validate(self, row, catalog_value=None):
        errors = []
        with patch.object(validator, "ROOT", self.root):
            validator.validate_artifact_register(
                {"entries": [row]}, catalog_value or catalog(), {"sources": []}, None, errors,
            )
        return errors

    def test_accepts_exact_active_authorized_revision_and_hash(self):
        self.assertEqual(self.validate(entry(self.digest)), [])

    def test_decision_target_binding_keeps_legacy_and_historical_revisions_valid(self):
        requirements = {'GRQ-000001':{'active_revision':2,'revisions':[{'revision':1},{'revision':2}]}}
        for bound in (False, True):
            decision = {'disposition':'approve','classification':'change','target_requirement_id':'GRQ-000001'}
            if bound: decision['target_requirement_revision'] = 1
            errors = []
            validator.validate_decision_target(decision,requirements,'SYNTHETIC',errors)
            self.assertEqual(errors,[])
        for change in ({'target_requirement_revision':3},{'target_requirement_revision':True},
                       {'target_requirement_revision':1,'disposition':'reject'},
                       {'target_requirement_revision':1,'target_requirement_id':'GRQ-999999'}):
            errors = []
            validator.validate_decision_target({**decision,**change},requirements,'SYNTHETIC',errors)
            self.assertEqual(len(errors),1)

    def test_rejects_unknown_or_inactive_revision(self):
        errors = self.validate(entry(self.digest, requirement_ref="GRQ-000001@rev2"))
        self.assertTrue(any("unknown or inactive" in item for item in errors))

    def test_rejects_unauthorized_artifact_type(self):
        errors = self.validate(entry(self.digest, artifact_type="policies"))
        self.assertTrue(any("unauthorized artifact type" in item for item in errors))

    def test_detects_artifact_hash_change(self):
        errors = self.validate(entry("0" * 64))
        self.assertTrue(any("artifact hash changed" in item for item in errors))

    def test_unchanged_legacy_artifact_is_allowed_during_migration(self):
        errors = []
        with patch.object(validator, "ROOT", self.root), patch.object(validator, "changed_paths", return_value=set()):
            validator.validate_artifact_register(
                {"entries": []}, {"requirements": []},
                {"sources": [{"source_id": "SRC-1", "authority_mode": "migration_in_progress"}]},
                "base", errors,
            )
        self.assertEqual(errors, [])

    def test_changed_legacy_artifact_requires_effective_mapping(self):
        errors = []
        with patch.object(validator, "ROOT", self.root), \
                patch.object(validator, "changed_paths", return_value={"model/controls/control.yaml"}), \
                patch.object(validator, "git_path_exists", return_value=True):
            validator.validate_artifact_register({"entries": []}, {"requirements": []}, {"sources": []}, "base", errors)
        self.assertTrue(any("requires an effective GRQ mapping" in item for item in errors))

    def test_git_authoritative_source_rejects_legacy_adoption(self):
        errors = []
        with patch.object(validator, "ROOT", self.root):
            validator.validate_artifact_register(
                {"entries": [entry(self.digest)]}, catalog(),
                {"sources": [{"source_id": "DOC-1", "authority_mode": "git_authoritative"}]}, None, errors,
                {"SRC-1": "DOC-1"},
            )
        self.assertTrue(any("legacy adoption" in item for item in errors))


class PlatformReviewTests(unittest.TestCase):
    def test_absent_candidates_preserve_recorded_decisions_without_similarity_scores(self):
        reference = review.build()
        migration = json.loads(review.CANDIDATES.read_text(encoding="utf-8"))
        for row in migration["requirement_candidates"]:
            if row["source_id"] == reference["source"]["source_id"]:
                row["mapping_candidates"] = []
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "migration.json"
            path.write_text(json.dumps(migration), encoding="utf-8")
            with patch.object(review, "CANDIDATES", path):
                report = review.build()

        summary = report["summary"]
        self.assertGreater(summary["requirements"], 0)
        self.assertEqual(summary["without_platform_candidates"], summary["requirements"])
        self.assertEqual(summary["with_platform_candidates"], 0)
        self.assertIsNone(summary["top_similarity_min"])
        self.assertIsNone(summary["top_similarity_max"])
        self.assertEqual(report["status"], reference["status"])
        for row, original in zip(report["requirements"], reference["requirements"], strict=True):
            self.assertEqual(row["platform_candidates"], [])
            for key in ("proposal_id", "requirement_decision", "platform_equivalence_decision"):
                self.assertEqual(row[key], original[key])
        self.assertIn("| Lowest top similarity | — |", review.render(report))
        self.assertIn("| Highest top similarity | — |", review.render(report))

    def test_platform_review_excludes_superseded_decisions(self):
        source = review.build()["requirements"][0]["source_requirement_id"]
        old = entry("a" * 64, artifact_type="platform")
        old["source_requirement_refs"] = [source]
        current = dict(old, id="RTA-000002", supersedes=[old["id"]],
                       decision=dict(old["decision"], kind="derivation"))
        with tempfile.TemporaryDirectory() as directory:
            register = Path(directory) / "synthetic-register.json"
            register.write_text(json.dumps({"entries": [current, old]}))
            with patch.object(review, "ARTIFACT_REGISTER", register):
                row = review.build()["requirements"][0]
        self.assertEqual(row["platform_equivalence_decision"]["register_entries"], [current["id"]])

    def test_zero_similarity_is_a_measured_score(self):
        report = review.build()
        report["summary"].update(top_similarity_min=0.0, top_similarity_max=0.0)
        rendered = review.render(report)
        self.assertIn("| Lowest top similarity | 0.0000 |", rendered)
        self.assertIn("| Highest top similarity | 0.0000 |", rendered)


if __name__ == "__main__":
    unittest.main()
