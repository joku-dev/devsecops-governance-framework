from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from lib.requirement_lifecycle import analyze_statement, activate_case, parse_native_requirement, parse_requirement_table, record_decision


def catalog_with(statement="Existing requirement"):
    return {
        "schema_version": "1.0.0", "catalog_id": "GOVERNANCE-REQUIREMENT-CATALOG",
        "version": "0.1.0", "next_sequence": 2,
        "requirements": [{"id": "GRQ-000001", "active_revision": 1, "revisions": [{
            "revision": 1, "status": "effective", "title": "Existing", "statement": statement,
            "normative_strength": "MUST", "domain": "devsecops", "owner": "owner",
            "approved_at": "2026-10-09T00:00:00Z", "effective_from": "2026-10-09",
            "effective_until": None, "source_refs": ["SRC-REQ-001"], "relationships": [],
            "decision_ref": "GCR-1", "authorized_derivations": [], "runtime_enforcement": "none"
        }]}],
    }


def lifecycle_case(statement="New requirement"):
    return {
        "schema_version": "1.0.0", "case_id": "RLC-TEST", "intake_type": "native_git",
        "status": "decision_required", "created_at": "2026-10-09T00:00:00Z",
        "source": {"source_id": "NATIVE-1", "source_path": "docs/native.md", "source_sha256": "0" * 64, "owner": "owner", "decision_ref": "GCR-2"},
        "proposals": [{"proposal_id": "RLC-TEST-P0001", "source_requirement_id": "NATIVE-1",
                       "title": "New", "statement": statement, "normative_strength": "MUST",
                       "domain": "devsecops", "analysis": analyze_statement(statement, catalog_with()),
                       "decision": None, "activation": None}],
    }


class RequirementLifecycleTests(unittest.TestCase):
    def test_native_requirement_uses_versioned_markdown_body(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "requirement.md"
            path.write_text(
                "---\nid: NATIVE-REQ-2026-001\ntitle: Native\nnormative_strength: MUST\n"
                "domain: devsecops\nowner: owner\ndecision_ref: docs/governance/change-requests/GCR-1.md\n"
                "---\n\nThe governed statement.\n",
                encoding="utf-8",
            )
            parsed = parse_native_requirement(path)
            self.assertEqual(parsed["id"], "NATIVE-REQ-2026-001")
            self.assertEqual(parsed["statement"], "The governed statement.")

    def test_new_import_excludes_unlabelled_rows_and_preserves_explicit_id(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "source.md"
            path.write_text(
                "| ID | Strength | Context | Requirement |\n|---|---|---|---|\n"
                "| `DSCB-STD-SRC-001-REQ-001` | MUST | Purpose | All software shall be safe. |\n"
                "| `DSCB-STD-SRC-001-REQ-002` | MUST | Control | [DSCB-L1-REQ-001] Retain logs. |\n",
                encoding="utf-8",
            )
            rows = parse_requirement_table(path)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["source_requirement_id"], "DSCB-L1-REQ-001")
            path.write_text("The system SHALL retain logs.", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "no explicitly labelled"):
                parse_requirement_table(path)

    def test_exact_match_is_duplicate(self):
        analysis = analyze_statement("Existing requirement", catalog_with())
        self.assertEqual(analysis["suggested_classification"], "duplicate")
        self.assertEqual(analysis["confidence"], 1.0)

    def test_cross_case_exact_match_is_duplicate(self):
        analysis = analyze_statement("Same obligation", {"requirements": []}, [("RLC-OTHER-P0001", "Same obligation")])
        self.assertEqual(analysis["suggested_classification"], "duplicate")
        self.assertEqual(analysis["candidate_matches"][0]["requirement_id"], "RLC-OTHER-P0001")

    def test_decision_requires_target_for_non_new_classification(self):
        with self.assertRaisesRegex(ValueError, "requires a target"):
            record_decision(lifecycle_case(), proposal_id="RLC-TEST-P0001", disposition="approve",
                            classification="extend", target_requirement_id=None, decided_by="user",
                            decision_role="owner", rationale="approved", authorized_derivations=[],
                            runtime_enforcement="none")

    def test_blocking_requires_separate_authorization(self):
        with self.assertRaisesRegex(ValueError, "separate enforcement"):
            record_decision(lifecycle_case(), proposal_id="RLC-TEST-P0001", disposition="approve",
                            classification="new", target_requirement_id=None, decided_by="user",
                            decision_role="owner", rationale="approved", authorized_derivations=[],
                            runtime_enforcement="blocking")

    def test_activation_requires_all_decisions(self):
        with self.assertRaisesRegex(ValueError, "explicit decision"):
            activate_case(lifecycle_case(), catalog_with(), effective_from="2026-10-10", commit="abc")

    def test_approved_new_requirement_activates_immutable_revision(self):
        case = lifecycle_case()
        catalog = catalog_with()
        record_decision(case, proposal_id="RLC-TEST-P0001", disposition="approve", classification="new",
                        target_requirement_id=None, decided_by="user", decision_role="owner",
                        rationale="approved", authorized_derivations=["documentation"], runtime_enforcement="report_only")
        activate_case(case, catalog, effective_from="2026-10-10", commit="abc")
        created = catalog["requirements"][-1]
        self.assertEqual(created["id"], "GRQ-000002")
        self.assertEqual(created["active_revision"], 1)
        self.assertEqual(created["revisions"][0]["status"], "effective")
        self.assertEqual(case["status"], "activated")

    def test_change_supersedes_previous_revision(self):
        case = lifecycle_case("Changed requirement")
        catalog = catalog_with()
        record_decision(case, proposal_id="RLC-TEST-P0001", disposition="approve", classification="change",
                        target_requirement_id="GRQ-000001", decided_by="user", decision_role="owner",
                        rationale="change approved", authorized_derivations=[], runtime_enforcement="none")
        activate_case(case, catalog, effective_from="2026-10-10", commit="abc")
        revisions = catalog["requirements"][0]["revisions"]
        self.assertEqual([item["status"] for item in revisions], ["effective", "effective"])
        self.assertIsNone(revisions[0]["effective_until"])
        self.assertEqual(catalog["requirements"][0]["active_revision"], 2)

    def test_conflict_cannot_activate(self):
        case = lifecycle_case()
        catalog = catalog_with()
        record_decision(case, proposal_id="RLC-TEST-P0001", disposition="approve", classification="conflict",
                        target_requirement_id="GRQ-000001", decided_by="user", decision_role="owner",
                        rationale="unresolved conflict", authorized_derivations=[], runtime_enforcement="none")
        with self.assertRaisesRegex(ValueError, "conflict"):
            activate_case(case, catalog, effective_from="2026-10-10", commit="abc")

    def test_partial_activation_preserves_open_proposals(self):
        case = lifecycle_case("First requirement")
        second = dict(case["proposals"][0])
        second.update(proposal_id="RLC-TEST-P0002", source_requirement_id="SRC-2", statement="Second requirement")
        case["proposals"].append(second)
        catalog = catalog_with()
        record_decision(case, proposal_id="RLC-TEST-P0001", disposition="approve", classification="new",
                        target_requirement_id=None, decided_by="user", decision_role="owner",
                        rationale="approved", authorized_derivations=["controls"], runtime_enforcement="none")
        activate_case(case, catalog, effective_from="2026-10-10", commit="abc",
                      proposal_ids=["RLC-TEST-P0001"])
        self.assertEqual(case["status"], "partially_activated")
        self.assertIsNotNone(case["proposals"][0]["activation"])
        self.assertIsNone(case["proposals"][1]["decision"])
        self.assertEqual(len(catalog["requirements"]), 2)

    def test_partial_activation_rejects_undecided_selection(self):
        case = lifecycle_case()
        with self.assertRaisesRegex(ValueError, "explicit decision"):
            activate_case(case, catalog_with(), effective_from="2026-10-10", commit="abc",
                          proposal_ids=["RLC-TEST-P0001"])

    def test_duplicate_resolves_to_existing_canonical_requirement(self):
        case = lifecycle_case()
        catalog = catalog_with()
        record_decision(case, proposal_id="RLC-TEST-P0001", disposition="approve", classification="duplicate",
                        target_requirement_id="GRQ-000001", decided_by="user", decision_role="owner",
                        rationale="same requirement", authorized_derivations=[], runtime_enforcement="none")
        activate_case(case, catalog, effective_from="2026-10-10", commit="abc")
        self.assertEqual(case["status"], "activated")
        self.assertEqual(len(catalog["requirements"]), 1)

    def test_failed_activation_batch_preserves_both_inputs(self):
        case = lifecycle_case()
        other = deepcopy(case['proposals'][0])
        other['proposal_id'] = 'RLC-TEST-P0002'
        case['proposals'].append(other)
        for proposal, classification, target in [(case['proposals'][0], 'new', None),
                                                   (other, 'conflict', 'GRQ-000001')]:
            record_decision(case, proposal_id=proposal['proposal_id'], disposition='approve',
                classification=classification, target_requirement_id=target, decided_by='owner',
                decision_role='governance-owner', rationale='SYNTHETIC fixture',
                authorized_derivations=[], runtime_enforcement='none')
        catalog = catalog_with()
        before_case, before_catalog = deepcopy(case), deepcopy(catalog)
        with self.assertRaisesRegex(ValueError, 'conflict'):
            activate_case(case, catalog, effective_from='2026-12-12', commit='synthetic')
        self.assertEqual(case, before_case)
        self.assertEqual(catalog, before_catalog)

    def test_bound_target_revision_cannot_follow_a_later_revision(self):
        case, catalog = lifecycle_case('Changed requirement'), catalog_with()
        record_decision(case, proposal_id='RLC-TEST-P0001', disposition='approve',
            classification='change', target_requirement_id='GRQ-000001', decided_by='owner',
            decision_role='governance-owner', rationale='SYNTHETIC exact revision',
            authorized_derivations=['policies'], runtime_enforcement='none', target_requirement_revision=1)
        newer = deepcopy(catalog['requirements'][0]['revisions'][0])
        newer.update(revision=2, statement='A different intervening decision')
        catalog['requirements'][0]['revisions'].append(newer)
        catalog['requirements'][0]['active_revision'] = 2
        before_case, before_catalog = deepcopy(case), deepcopy(catalog)
        with self.assertRaisesRegex(ValueError, 'target revision changed'):
            activate_case(case, catalog, effective_from='2026-12-12', commit='synthetic')
        self.assertEqual(case, before_case)
        self.assertEqual(catalog, before_catalog)

    def test_extension_cannot_activate_an_unknown_target(self):
        case, catalog = lifecycle_case(), catalog_with()
        record_decision(case, proposal_id='RLC-TEST-P0001', disposition='approve',
            classification='extend', target_requirement_id='GRQ-999999', decided_by='owner',
            decision_role='governance-owner', rationale='SYNTHETIC missing target',
            authorized_derivations=[], runtime_enforcement='none')
        before_case, before_catalog = deepcopy(case), deepcopy(catalog)
        with self.assertRaisesRegex(ValueError, 'unknown target'):
            activate_case(case, catalog, effective_from='2026-12-12', commit='synthetic')
        self.assertEqual(case, before_case)
        self.assertEqual(catalog, before_catalog)

    def test_exact_duplicate_target_cannot_silently_follow_a_newer_revision(self):
        case, catalog = lifecycle_case(), catalog_with()
        record_decision(case, proposal_id='RLC-TEST-P0001', disposition='approve',
            classification='duplicate', target_requirement_id='GRQ-000001', decided_by='owner',
            decision_role='governance-owner', rationale='SYNTHETIC duplicate of revision1',
            authorized_derivations=[], runtime_enforcement='none', target_requirement_revision=1)
        newer = deepcopy(catalog['requirements'][0]['revisions'][0])
        newer.update(revision=2,statement='Different semantics')
        catalog['requirements'][0]['revisions'].append(newer)
        catalog['requirements'][0]['active_revision'] = 2
        before_case, before_catalog = deepcopy(case), deepcopy(catalog)
        with self.assertRaisesRegex(ValueError, 'target revision changed'):
            activate_case(case,catalog,effective_from='2026-12-12',commit='synthetic')
        self.assertEqual(case,before_case)
        self.assertEqual(catalog,before_catalog)

    def test_invalid_new_decision_metadata_is_refused_before_recording(self):
        fields = dict(proposal_id='RLC-TEST-P0001',disposition='approve',classification='new',
            target_requirement_id=None,decided_by='SYNTHETIC-owner',decision_role='governance-owner',
            rationale='SYNTHETIC decision',authorized_derivations=['policies'],runtime_enforcement='none')
        for change in ({'authorized_derivations':['not-an-artifact-type']},
                       {'authorized_derivations':['policies','policies']},
                       {'decided_by':' '},{'decision_role':''},{'runtime_enforcement':'unknown'}):
            with self.subTest(change=change):
                case = lifecycle_case()
                before = deepcopy(case)
                with self.assertRaises(ValueError):
                    record_decision(case,**{**fields,**change})
                self.assertEqual(case,before)

    def test_change_links_exact_active_revision_even_when_newer_history_exists(self):
        case, catalog = lifecycle_case('Based on the selected active revision'), catalog_with()
        newer = deepcopy(catalog['requirements'][0]['revisions'][0])
        newer.update(revision=2,statement='Preserved inactive historical revision')
        catalog['requirements'][0]['revisions'].append(newer)
        before = deepcopy(catalog['requirements'][0]['revisions'])
        record_decision(case,proposal_id='RLC-TEST-P0001',disposition='approve',classification='change',
            target_requirement_id='GRQ-000001',target_requirement_revision=1,decided_by='SYNTHETIC-owner',
            decision_role='governance-owner',rationale='SYNTHETIC explicit active target',
            authorized_derivations=[],runtime_enforcement='none')
        activate_case(case,catalog,effective_from='2026-12-12',commit='synthetic')
        requirement = catalog['requirements'][0]
        self.assertEqual(requirement['active_revision'],3)
        self.assertEqual(requirement['revisions'][:2],before)
        self.assertIn({'type':'revises','target':'GRQ-000001@rev1'},requirement['revisions'][2]['relationships'])


if __name__ == "__main__":
    unittest.main()
