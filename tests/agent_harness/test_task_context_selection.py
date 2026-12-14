"""Exercise actual neutral routing for narrow and shared task boundaries."""
import unittest
from scripts.lib.agent_routing import evaluate_scenario


class TaskContextSelection(unittest.TestCase):
    def roles(self, paths):
        return set(evaluate_scenario({'changed_files': paths})['selected_agents'])

    def test_explanation_keeps_focused_existing_perspectives(self):
        self.assertEqual(self.roles(['docs/operations/agents/efficient-workflow.md']),
                         {'governance-analyst', 'repo-steward'})

    def test_runtime_keeps_architecture_evidence_and_release(self):
        self.assertTrue({'architecture-runtime-governance', 'evidence-and-intake', 'release-manager',
                         'governance-analyst', 'repo-steward'} <= self.roles(['scripts/lib/axiom_runtime/recovery.py']))

    def test_storage_and_credentials_expand_beyond_generic_fallback(self):
        self.assertTrue({'architecture-runtime-governance', 'devsecops-baseline', 'evidence-and-intake',
                         'release-manager', 'governance-analyst', 'repo-steward'} <= self.roles([
                             'scripts/lib/axiom_runtime/store.py', 'scripts/lib/private_credentials.py']))

    def test_shared_fixture_adds_perspectives_without_dropping_existing_ones(self):
        narrow = self.roles(['docs/operations/agents/efficient-workflow.md'])
        broad = self.roles(['docs/operations/agents/efficient-workflow.md', 'tests/axiom_runtime/schema4_postgres_fixture.py'])
        self.assertTrue(narrow < broad)
        self.assertTrue({'architecture-runtime-governance', 'evidence-and-intake', 'release-manager'} <= broad)

    def test_measurement_logic_gets_evidence_review_and_steward(self):
        self.assertTrue({'governance-analyst', 'evidence-and-intake', 'repo-steward'} <= self.roles([
            'scripts/lib/axiom_measurements/diagnostics.py']))
