from pathlib import Path
import importlib.util
import json
import sys
import tempfile
import unittest

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from lib.result_ledger import (  # noqa: E402
    AppendOnlyConflictError,
    apply_replay_assessment,
    write_collection_attempt_append_only,
    write_intake_event_append_only,
    write_snapshot_append_only,
)


def load_script(name: str):
    path = ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


repository_index = load_script("generate_repository_results_index")
architecture_index = load_script("generate_architecture_results_index")
viewer = load_script("generate_status_viewer")


def trust_record(*, repository="owner/repo", commit="abc123", run="42", attempt=1, artifact="evidence", digest="a" * 64, artifact_digest=None):
    return {
        "model_id": "evidence-trust-model-v1",
        "capture_phase": "additive_capture",
        "effective_level": "integrity_verified",
        "assessment_status": "evaluated",
        "verifier": "test/v1",
        "verified_at": "2026-07-17T12:01:00Z",
        "checks": [
            {"id": "replay_key_unique", "result": "not_evaluated", "evidence_refs": []}
        ],
        "capture": {
            "source": {
                "repository_id": repository,
                "commit_id": commit,
                "workflow_name": "Governance",
                "run_id": run,
                "run_attempt": attempt,
                "artifact_name": artifact,
                **({"artifact_digest": artifact_digest} if artifact_digest else {}),
            },
            "subjects": [{"id": "report", "digest": digest}],
        },
    }


class ResultLedgerTests(unittest.TestCase):
    def test_snapshot_write_is_idempotent_for_same_evidence_identity(self):
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            path = root / "results" / "snapshot.json"
            first = {"generated_at": "2026-07-17T12:00:00Z", "trust": trust_record()}
            second = {"generated_at": "2026-07-17T12:00:00Z", "trust": trust_record()}
            second["trust"]["verified_at"] = "2026-07-17T13:00:00Z"
            write_snapshot_append_only(path, first, conflict_root=root / "conflicts")
            write_snapshot_append_only(path, second, conflict_root=root / "conflicts")

            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), first)
            self.assertFalse((root / "conflicts").exists())

    def test_snapshot_write_is_idempotent_when_generated_timestamp_changes(self):
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            first_path = root / "results" / "2026-07-17T12-00-00Z-run-42.json"
            retry_path = root / "results" / "2026-07-17T12-05-00Z-run-42.json"
            first = {"generated_at": "2026-07-17T12:00:00Z", "trust": trust_record()}
            retry = {"generated_at": "2026-07-17T12:05:00Z", "trust": trust_record()}
            write_snapshot_append_only(first_path, first, conflict_root=root / "conflicts")
            selected = write_snapshot_append_only(retry_path, retry, conflict_root=root / "conflicts")

            self.assertEqual(selected, first_path)
            self.assertFalse(retry_path.exists())
            self.assertFalse((root / "conflicts").exists())

    def test_snapshot_write_accepts_legacy_identity_enriched_with_artifact_digest(self):
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            path = root / "results" / "2026-07-17T12-00-00Z-run-42.json"
            legacy = {"generated_at": "2026-07-17T12:00:00Z", "trust": trust_record()}
            enriched = {
                "generated_at": "2026-07-17T12:05:00Z",
                "trust": trust_record(artifact_digest="b" * 64),
            }
            write_snapshot_append_only(path, legacy, conflict_root=root / "conflicts")
            selected = write_snapshot_append_only(
                path,
                enriched,
                conflict_root=root / "conflicts",
            )

            self.assertEqual(selected, path)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), legacy)
            self.assertFalse((root / "conflicts").exists())

    def test_snapshot_write_rejects_different_present_artifact_digests(self):
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            path = root / "results" / "owner__repo" / "snapshot.json"
            first = {
                "generated_at": "2026-07-17T12:00:00Z",
                "trust": trust_record(artifact_digest="b" * 64),
            }
            changed = {
                "generated_at": "2026-07-17T12:05:00Z",
                "trust": trust_record(artifact_digest="c" * 64),
            }
            write_snapshot_append_only(path, first, conflict_root=root / "conflicts")

            with self.assertRaises(AppendOnlyConflictError):
                write_snapshot_append_only(
                    path,
                    changed,
                    conflict_root=root / "conflicts",
                    raise_on_conflict=True,
                )

            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), first)

    def test_snapshot_write_does_not_downgrade_an_existing_artifact_digest(self):
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            path = root / "results" / "owner__repo" / "snapshot.json"
            enriched = {
                "generated_at": "2026-07-17T12:00:00Z",
                "trust": trust_record(artifact_digest="b" * 64),
            }
            legacy = {
                "generated_at": "2026-07-17T12:05:00Z",
                "trust": trust_record(),
            }
            write_snapshot_append_only(path, enriched, conflict_root=root / "conflicts")

            with self.assertRaises(AppendOnlyConflictError):
                write_snapshot_append_only(
                    path,
                    legacy,
                    conflict_root=root / "conflicts",
                    raise_on_conflict=True,
                )

            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), enriched)

    def test_snapshot_conflict_is_quarantined_without_overwrite(self):
        schema = json.loads((ROOT / "schemas" / "intake-conflict.schema.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            path = root / "results" / "owner__repo" / "snapshot.json"
            first = {"generated_at": "2026-07-17T12:00:00Z", "trust": trust_record()}
            changed = {"generated_at": "2026-07-17T12:00:00Z", "trust": trust_record(digest="b" * 64)}
            write_snapshot_append_only(path, first, conflict_root=root / "conflicts")

            with self.assertRaises(AppendOnlyConflictError) as raised:
                write_snapshot_append_only(
                    path,
                    changed,
                    conflict_root=root / "conflicts",
                    raise_on_conflict=True,
                )

            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), first)
            conflict = json.loads(raised.exception.conflict_path.read_text(encoding="utf-8"))
            Draft202012Validator(schema).validate(conflict)
            self.assertEqual(conflict["enforcement"], "report_only")

    def test_replay_assessment_distinguishes_safe_and_conflicting_reuse(self):
        current = trust_record()
        unseen = apply_replay_assessment(current, [])
        exact = apply_replay_assessment(current, [{"trust": trust_record()}])
        compatible = apply_replay_assessment(
            current,
            [{"trust": trust_record(run="41", attempt=2)}],
        )
        conflicting_context = apply_replay_assessment(
            current,
            [{"trust": trust_record(digest="b" * 64)}],
        )
        incompatible = apply_replay_assessment(
            current,
            [{"trust": trust_record(repository="other/repo")}],
        )

        def replay_check(value):
            return next(check for check in value["checks"] if check["id"] == "replay_key_unique")

        self.assertEqual(replay_check(unseen)["result"], "pass")
        self.assertIn("idempotent", replay_check(exact)["reason"])
        self.assertEqual(replay_check(compatible)["result"], "pass")
        self.assertEqual(replay_check(conflicting_context)["result"], "fail")
        self.assertEqual(replay_check(incompatible)["result"], "fail")
        self.assertEqual(incompatible["effective_level"], "integrity_verified")

    def test_deterministic_report_reuse_is_safe_when_artifact_digest_changes(self):
        current = trust_record(
            commit="new-commit",
            run="43",
            artifact_digest="b" * 64,
            digest="a" * 64,
            artifact="devsecops-pipeline-evidence",
        )
        prior = trust_record(
            artifact_digest="c" * 64,
            digest="a" * 64,
            artifact="devsecops-pipeline-evidence",
        )
        current["capture"]["subjects"][0]["id"] = "control_evaluation_report"
        prior["capture"]["subjects"][0]["id"] = "control_evaluation_report"
        assessed = apply_replay_assessment(current, [{"trust": prior}])
        replay = next(check for check in assessed["checks"] if check["id"] == "replay_key_unique")
        self.assertEqual(replay["result"], "pass")
        self.assertIn("same repository", replay["reason"])

    def test_result_indexes_keep_payload_and_source_path_paired(self):
        for module, domain in (
            (repository_index, "devsecops"),
            (architecture_index, "architecture"),
        ):
            with self.subTest(domain=domain), tempfile.TemporaryDirectory() as tempdir:
                root = Path(tempdir)
                results_root = root / "results"
                repo_dir = results_root / "owner__repo"
                repo_dir.mkdir(parents=True)
                common = {
                    "repository_id": "owner/repo",
                    "pipeline": {"event": "push", "status": "success", "pipeline_url": "https://example.test"},
                    "repository": {"branch": "main", "commit_id": "abc123"},
                    "overall_status": "pass",
                }
                early = {
                    **common,
                    "generated_at": "2026-07-17T10:00:00Z",
                    "pipeline": {**common["pipeline"], "pipeline_run_id": "10"},
                }
                late = {
                    **common,
                    "generated_at": "2026-07-17T11:00:00Z",
                    "pipeline": {**common["pipeline"], "pipeline_run_id": "11"},
                }
                if domain == "devsecops":
                    early["governance_baseline_ref"] = late["governance_baseline_ref"] = "baseline"
                else:
                    early["architecture_baseline_ref"] = late["architecture_baseline_ref"] = "architecture-baseline"
                    early["architecture_summary"] = late["architecture_summary"] = {"finding_count": 0}
                (repo_dir / "a-late.json").write_text(json.dumps(late), encoding="utf-8")
                (repo_dir / "z-early.json").write_text(json.dumps(early), encoding="utf-8")

                old_values = module.ROOT, module.STATUS_RESULTS, module.INDEX_PATH
                module.ROOT, module.STATUS_RESULTS, module.INDEX_PATH = root, results_root, root / "index.json"
                try:
                    module.main()
                    index = json.loads(module.INDEX_PATH.read_text(encoding="utf-8"))
                finally:
                    module.ROOT, module.STATUS_RESULTS, module.INDEX_PATH = old_values

                history = {item["pipeline_run_id"]: item["source_file"] for item in index["repositories"][0]["history"]}
                self.assertEqual(history["10"], "results/owner__repo/z-early.json")
                self.assertEqual(history["11"], "results/owner__repo/a-late.json")
                self.assertEqual(index["repositories"][0]["latest_result"]["source_file"], "results/owner__repo/a-late.json")

    def test_viewer_exposes_report_only_conflict_quarantine(self):
        section = viewer.build_intake_conflicts_section(
            [
                {
                    "enforcement": "report_only",
                    "detected_at": "2026-07-17T12:00:00Z",
                    "target_path": "status/results/owner__repo/result.json",
                    "existing_payload_sha256": "a" * 64,
                    "incoming_payload_sha256": "b" * 64,
                }
            ]
        )
        self.assertIn("Intake Conflict Quarantine", section)
        self.assertIn("report_only", section)
        self.assertIn("status/results/owner__repo/result.json", section)

    def test_collection_attempt_is_append_only_and_idempotent(self):
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            payload = {
                "attempt_id": "attempt-1",
                "attempted_at": "2026-07-17T12:00:00Z",
                "status": "failed",
            }
            path = root / "attempts" / "attempt-1.json"
            first = write_collection_attempt_append_only(path, payload, conflict_root=root / "conflicts")
            second = write_collection_attempt_append_only(path, payload, conflict_root=root / "conflicts")
            self.assertEqual(first, second)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), payload)

    def test_intake_event_is_append_only_and_idempotent(self):
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            payload = {
                "event_id": "a" * 64,
                "completed_at": "2026-07-17T12:00:03Z",
                "status": "success",
            }
            path = root / "events" / "event.json"
            first = write_intake_event_append_only(path, payload, conflict_root=root / "conflicts")
            second = write_intake_event_append_only(path, payload, conflict_root=root / "conflicts")
            self.assertEqual(first, second)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), payload)

    def test_changed_intake_event_is_quarantined(self):
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            path = root / "status" / "intake-events" / "owner__repo" / "event.json"
            original = {
                "event_id": "a" * 64,
                "completed_at": "2026-07-17T12:00:03Z",
                "status": "success",
            }
            changed = {**original, "status": "failed"}
            write_intake_event_append_only(path, original, conflict_root=root / "conflicts")
            result = write_intake_event_append_only(path, changed, conflict_root=root / "conflicts")
            self.assertEqual(result, path)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), original)
            self.assertEqual(len(list((root / "conflicts").glob("*.json"))), 1)

    def test_collection_attempt_example_validates(self):
        schema = json.loads((ROOT / "schemas" / "evidence-collection-attempt.schema.json").read_text(encoding="utf-8"))
        example = json.loads((ROOT / "docs" / "examples" / "evidence-collection-attempt.example.json").read_text(encoding="utf-8"))
        Draft202012Validator(schema).validate(example)

    def test_collection_attempt_lifecycle_resolves_only_on_matching_snapshot(self):
        attempt = {
            "repository_id": "owner/repo",
            "status": "failed",
            "evidence_type": "governance_result",
            "attempted_at": "2026-07-17T12:00:00Z",
            "source": {"run_id": "42", "artifact_name": "governance-control-evaluation"},
            "errors": [{"code": "intake_failed", "message": "failed", "retryable": True}],
        }
        matching_snapshot = {
            "repository_id": "owner/repo",
            "generated_at": "2026-07-16T12:05:00Z",
            "overall_status": "fail",
            "_source_file": "status/results/owner__repo/result.json",
            "trust": {
                "verified_at": "2026-07-17T12:05:00Z",
                "capture": {
                    "status": "collected",
                    "evidence_type": "governance_result",
                    "source": {
                        "repository_id": "owner/repo",
                        "run_id": "42",
                        "artifact_name": "governance-control-evaluation",
                    },
                },
            },
        }
        resolved = viewer.project_collection_attempt_lifecycle([attempt], [matching_snapshot])[0]
        self.assertEqual(resolved["lifecycle"]["state"], "resolved")
        self.assertEqual(resolved["lifecycle"]["resolved_at"], "2026-07-17T12:05:00Z")
        self.assertEqual(
            resolved["lifecycle"]["resolution_source"],
            "status/results/owner__repo/result.json",
        )

        matching_snapshot["trust"]["capture"]["source"]["artifact_name"] = "different-artifact"
        open_attempt = viewer.project_collection_attempt_lifecycle([attempt], [matching_snapshot])[0]
        self.assertEqual(open_attempt["lifecycle"]["state"], "open")

    def test_collection_resolution_requires_later_success_of_same_evidence_type(self):
        source = {"repository_id": "owner/repo", "run_id": "42", "artifact_name": "l1-control-coverage"}
        attempt = {"repository_id": "owner/repo", "source": source, "evidence_type": "vulnerability_scan",
                   "attempted_at": "2026-07-17T12:00:00Z", "errors": [{"retryable": True}]}

        def snapshot(verified_at, kind="vulnerability_scan", status="collected", **changes):
            return {"repository_id": "owner/repo", "evidence_type": kind, "generated_at": "2026-07-19T12:05:00Z",
                    "trust": {"verified_at": verified_at,
                              "capture": {"status": status, "evidence_type": kind, "source": {**source, **changes}}}}

        later = "2026-07-17T12:01:00Z"
        for candidate in (
            snapshot("2026-07-17T11:59:59Z"), snapshot("2026-07-17T14:00:00+02:00"),
            snapshot("2026-07-17T12:01:00"), snapshot("invalid"), snapshot(None),
            snapshot(later, kind="sbom"), snapshot(later, status="partial"), snapshot(later, status="failed"),
            snapshot(later, repository_id="another/repo"), snapshot(later, run_id="43"),
            dict(snapshot(later), evidence_type="sbom"),
        ):
            with self.subTest(candidate=candidate):
                result, = viewer.project_collection_attempt_lifecycle([attempt], [candidate])
                self.assertEqual(result["lifecycle"], {"state": "open", "retryable": True,
                                                       "resolved_at": None, "resolution_source": None})

        first = dict(snapshot("2026-07-17T14:00:01+02:00"), _source_file="first.json")
        second = dict(snapshot(later), _source_file="second.json")
        for candidates in ([first, second], [second, first]):
            attempts = [attempt, dict(attempt, attempted_at="2026-07-17T12:00:02Z"),
                        dict(attempt, attempted_at="bad"), dict(attempt, attempted_at=None)]
            result = viewer.project_collection_attempt_lifecycle(attempts, candidates)
            self.assertEqual([x["lifecycle"]["resolution_source"] for x in result],
                             ["first.json", "second.json", None, None])
            self.assertEqual(result[0]["lifecycle"]["resolved_at"], "2026-07-17T14:00:01+02:00")
            self.assertTrue(all("lifecycle" not in item for item in attempts))

    def test_identical_retry_resolves_only_with_bound_success_and_original_snapshot(self):
        from datetime import datetime, timezone
        from record_intake_event import build_event

        health = load_script("generate_intake_health")
        attempt = {
            "repository_id": "owner/repo", "status": "failed", "evidence_type": "vulnerability_scan",
            "source": {"run_id": "42", "artifact_name": "l1-control-coverage"},
            "collector": {"id": "central-vulnerability-scan-collector"},
            "attempted_at": "2026-07-17T12:15:00Z", "errors": [{"retryable": True}],
        }
        event = build_event(
            repository_id="owner/repo", downstream_run_id="42", evidence_type="vulnerability_scan",
            collector_id=attempt["collector"]["id"], collector_version="0.1.0", artifact_name="l1-control-coverage",
            intake_type="typed_evidence", status="success", started_at="2026-07-17T12:20:00Z",
            completed_at="2026-07-17T12:21:00Z", intake_repository_id="owner/governance",
            intake_workflow_name="SYNTHETIC", intake_run_id="99", intake_run_attempt=1, trigger_event="workflow_dispatch",
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = {"repository_id": "owner/repo", "trust": trust_record(artifact="l1-control-coverage")}
            original["trust"]["capture"].update(status="collected", evidence_type="vulnerability_scan")
            path = root / "snapshot.json"
            write_snapshot_append_only(path, original, conflict_root=root / "conflicts")
            retry = json.loads(path.read_text())
            retry["trust"]["verified_at"] = "2026-07-17T12:20:30Z"
            retained = write_snapshot_append_only(root / "retry.json", retry, conflict_root=root / "conflicts")
            self.assertEqual(retained, path)
            self.assertEqual(json.loads(path.read_text()), original)
            write_intake_event_append_only(root / "event.json", event, conflict_root=root / "conflicts")
            event = dict(json.loads((root / "event.json").read_text()), _source_file="event.json")
        original["_source_file"] = "snapshot.json"

        def project(events, snapshots=None, **options):
            result, = viewer.project_collection_attempt_lifecycle(
                [attempt], [original] if snapshots is None else snapshots, events=events, **options
            )
            return result["lifecycle"]

        self.assertEqual(project([])["state"], "open")
        self.assertEqual(project([event], snapshots=[])["state"], "open")
        for changed in (
            dict(status="failed"), dict(status="partial"), dict(collector={"id": "other"}),
            dict(evidence_type="sbom"), dict(repository_id="owner/other"),
            dict(source={"run_id": "43", "artifact_name": "l1-control-coverage"}),
            dict(started_at=attempt["attempted_at"]), dict(completed_at="2026-07-17T12:16:00Z"),
            dict(errors=[{"code": "conflict"}]),
        ):
            self.assertEqual(project([{**event, **changed}])["state"], "open", changed)
        for disputed in ("event.json", "snapshot.json"):
            self.assertEqual(project([event], conflicts=[{"target_path": disputed}])["state"], "open")
        self.assertEqual(project([event])["resolution_source"], "event.json")
        self.assertEqual(project([event])["resolved_at"], event["completed_at"])
        for hour, expected in ((12, 0), (13, 1)):
            payload = health.build_payload(
                events=[event], attempts=[attempt], snapshots=[original], intake_conflict_count=0, indexes={},
                as_of=datetime(2026, 7, 17, hour, 19, tzinfo=timezone.utc),
            )
            self.assertEqual(payload["summary"]["collection_attempts"]["resolved"], expected)

    def test_non_retryable_collection_attempt_is_permanent(self):
        attempt = {
            "repository_id": "owner/repo",
            "source": {"run_id": "42", "artifact_name": "application-evidence"},
            "errors": [{"code": "invalid", "message": "invalid", "retryable": False}],
        }
        projected = viewer.project_collection_attempt_lifecycle([attempt], [])[0]
        self.assertEqual(projected["lifecycle"]["state"], "permanent")
        self.assertFalse(projected["lifecycle"]["retryable"])

    def test_collection_attempt_viewer_shows_lifecycle_counts(self):
        attempts = [
            {"lifecycle": {"state": "open"}, "errors": []},
            {"lifecycle": {"state": "resolved", "resolved_at": "2026-07-17T12:05:00Z"}, "errors": []},
            {"lifecycle": {"state": "permanent"}, "errors": []},
        ]
        section = viewer.build_collection_attempts_section(attempts)
        self.assertIn("<h3>Open</h3><div class=\"value\">1</div>", section)
        self.assertIn("<h3>Resolved</h3><div class=\"value\">1</div>", section)
        self.assertIn("<h3>Permanent</h3><div class=\"value\">1</div>", section)

    def test_intake_health_viewer_is_report_only_and_shows_projection_metrics(self):
        health = {
            "generated_at": "2026-07-17T13:00:00Z",
            "observation_status": "observed",
            "window": {
                "days": 30,
                "started_at": "2026-06-17T13:00:00Z",
                "ended_at": "2026-07-17T13:00:00Z",
            },
            "summary": {
                "events": {
                    "total": 3,
                    "success": 3,
                    "partial": 0,
                    "failed": 0,
                    "success_rate_pct": 100.0,
                    "duration_ms": {"p50": 2000, "p95": 3000},
                },
                "collection_attempts": {"open": 0, "permanent": 0},
                "intake_conflicts": 2,
            },
            "dimensions": [{
                "dimension": "repository_id",
                "value": "owner/repo",
                "metrics": {
                    "total": 3,
                    "success": 3,
                    "partial": 0,
                    "failed": 0,
                    "success_rate_pct": 100.0,
                    "duration_ms": {"p95": 3000},
                },
            }],
            "latest_results": [{
                "repository_id": "owner/repo",
                "domain": "devsecops",
                "run_id": "42",
                "generated_at": "2026-07-17T12:00:00Z",
                "age_ms": 3_600_000,
            }],
        }

        section = viewer.build_intake_health_section(health)

        self.assertIn('id="intake-health"', section)
        self.assertIn("100.00%", section)
        self.assertIn("2.0 s", section)
        self.assertIn("3.0 s", section)
        self.assertIn("No SLO", section)
        self.assertIn("owner/repo", section)
        self.assertIn("1 h", section)


if __name__ == "__main__":
    unittest.main()
