"""Synthetic contexts exercise the real index generators and the viewer projections."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import generate_architecture_results_index as architecture
import generate_repository_results_index as devsecops
import generate_status_viewer as viewer
from lib.viewer_app import project


REPO = "synthetic/repository"


class MainlineContextTests(unittest.TestCase):
    def generate(self, module, contexts):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            results = root / "status" / module.STATUS_RESULTS.name
            folder = results / "synthetic__repository"
            folder.mkdir(parents=True)
            index = root / "status" / module.INDEX_PATH.name
            for number, (event, branch) in enumerate(contexts, start=1):
                payload = {
                    "repository_id": REPO, "generated_at": f"2026-12-01T00:00:0{number}Z",
                    "pipeline": {"event": event, "pipeline_run_id": str(number),
                                 "pipeline_url": f"https://example.invalid/{number}"},
                    "repository": {"branch": branch, "commit_id": str(number) * 40},
                    "overall_status": "pass" if number == 1 else "fail",
                }
                (folder / f"{number}.json").write_text(json.dumps(payload), encoding="utf-8")
            with patch.multiple(module, ROOT=root, STATUS_RESULTS=results, INDEX_PATH=index), redirect_stdout(io.StringIO()):
                self.assertEqual(module.main(), 0)
            return json.loads(index.read_text(encoding="utf-8"))

    def test_only_push_to_main_counts_and_survives_later_diagnostics(self):
        contexts = [("push", "main"), ("pull_request", "main"), ("push", "feature"),
                    ("workflow_dispatch", "feature"), ("schedule", "main")]
        indexes = [self.generate(module, contexts) for module in (devsecops, architecture)]
        for index in indexes:
            with self.subTest(path=index["repositories"][0]["results_path"]):
                summary = index["summary"]
                self.assertEqual([summary[key + "_results"] for key in ("mainline", "branch", "manual")], [1, 3, 1])
                row = index["repositories"][0]
                self.assertEqual(len(row["history"]), 5)
                self.assertEqual(row["latest_result"]["pipeline_run_id"], "1")
        item = project(*indexes, [])["repositories"][0]
        self.assertEqual([item[key]["pipeline_run_id"] for key in ("devsecops", "architecture")], ["1", "1"])
        rows = viewer.build_repository_history_rows(indexes[0])
        self.assertEqual([row["attrs"]["data-scope"] for row in rows],
                         ["branch", "manual", "branch", "branch", "mainline"])

    def test_fallback_stays_in_history_without_official_projection(self):
        for context in (("workflow_dispatch", "main"), ("pull_request", "main"), ("push", "topic"),
                        ("unknown", "main")):
            with self.subTest(context=context):
                indexes = [self.generate(module, [context]) for module in (devsecops, architecture)]
                before = deepcopy(indexes)
                item = project(*indexes, [])["repositories"][0]
                self.assertIsNone(item["architecture"])
                self.assertIsNone(item["devsecops"])
                self.assertNotIn("mainline", viewer.build_repository_status_board(*indexes).lower())
                cards = viewer.build_latest_repository_cards(indexes[0])
                self.assertIn("Tracked", cards)
                self.assertNotIn("Official latest", cards)
                self.assertIn("Tracked", viewer.build_latest_architecture_cards(indexes[1]))
                self.assertEqual(before, indexes)
                self.assertEqual(len(viewer.build_repository_history_rows(indexes[0])), 1)

    def test_ambiguous_or_mismatched_selection_cannot_gain_official_status(self):
        for module in (devsecops, architecture):
            for mutation in ("duplicate", "absent", "commit", "source", "event"):
                with self.subTest(module=module.__name__, mutation=mutation):
                    index = self.generate(module, [("push", "main")])
                    row = index["repositories"][0]
                    selected = row["history"][0]
                    if mutation == "duplicate":
                        row["history"].append(dict(selected, pipeline_event="pull_request"))
                    elif mutation == "absent":
                        row["history"].clear()
                    elif mutation == "commit":
                        selected["commit_id"] = "b" * 40
                    elif mutation == "source":
                        selected["source_file"] += ".other"
                    else:
                        selected["pipeline_event"] = "pull_request"
                    item = project(index, index, [])["repositories"][0]
                    self.assertIsNone(item["architecture"])
                    self.assertIsNone(item["devsecops"])

    def test_same_run_number_does_not_replace_selected_link_or_context(self):
        index = self.generate(devsecops, [("push", "main")])
        history = index["repositories"][0]["history"]
        history.append(dict(history[0], source_file="other.json", pipeline_event="pull_request",
                            pipeline_url="https://example.invalid/different"))
        cards = viewer.build_latest_repository_cards(index)
        self.assertIn("Mainline", cards)
        self.assertIn("https://example.invalid/1", cards)
        self.assertNotIn("https://example.invalid/different", cards)
