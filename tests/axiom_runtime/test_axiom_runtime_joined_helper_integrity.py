"""Actual transitive helper/body/alias tamper probes; no worker helper mocks."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import sys
import unittest
from lib.axiom_runtime import assurance_proofs as proof, measured_assurance as measured
from lib.axiom_runtime.contracts import RuntimeFault
from lib import measured_l1


class JoinedHelperIntegrityTests(unittest.TestCase):
    def alias(self):
        name = 'SYNTHETIC_same_source_measured_alias'
        spec = importlib.util.spec_from_file_location(name, measured_l1.__file__)
        module = importlib.util.module_from_spec(spec); sys.modules[name] = module
        self.addCleanup(sys.modules.pop, name, None); spec.loader.exec_module(module)
        return module

    def test_exact_canonical_and_separately_loaded_alias_pass_full_closure(self):
        alias = self.alias()
        snapshot, binding = proof._source_snapshot(lambda: False)
        self.assertIn('scripts/lib/measured_l1.py', snapshot['files'])
        self.assertTrue(proof._loaded_source_matches(alias, Path(alias.__file__).read_bytes(), 'scripts/lib/measured_l1.py'))
        self.assertEqual(len(binding), 128)

    def test_changed_alias_final_registry_cannot_hide_behind_canonical_proxy(self):
        alias = self.alias()
        for field in ('LEGACY_FILES', 'FILES'):
            with self.subTest(field=field):
                original = deepcopy(getattr(alias, field)); changed = deepcopy(original)
                changed['source'] = (*changed['source'], 'SYNTHETIC-unadmitted-member')
                setattr(alias, field, changed)
                try:
                    with self.assertRaisesRegex(RuntimeFault, 'helper_reload_required'): proof._source_snapshot(lambda: False)
                finally: setattr(alias, field, original)

    def test_changed_canonical_registry_and_function_body_refuse(self):
        original = deepcopy(measured_l1.LEGACY_FILES)
        measured_l1.LEGACY_FILES['source'] += ('SYNTHETIC-unadmitted-member',)
        try:
            with self.assertRaisesRegex(RuntimeFault, 'helper_reload_required'): proof._source_snapshot(lambda: False)
        finally: measured_l1.LEGACY_FILES.clear(); measured_l1.LEGACY_FILES.update(original)
        alias = self.alias(); actual = alias.digest
        namespace = {}; exec("def digest(raw):\n    return 'SYNTHETIC-untrusted-body'\n", namespace)
        alias.digest = namespace['digest']
        try:
            with self.assertRaisesRegex(RuntimeFault, 'helper_reload_required'): proof._source_snapshot(lambda: False)
        finally: alias.digest = actual

    def test_alias_declared_baseline_scope_and_imported_services_refuse(self):
        alias = self.alias()
        for field, altered in (('BASELINE', 'SYNTHETIC-unadmitted-baseline'), ('SERVICES', ('SYNTHETIC-other-service',))):
            original = getattr(alias, field); setattr(alias, field, altered)
            try:
                with self.assertRaisesRegex(RuntimeFault, 'helper_reload_required'): proof._source_snapshot(lambda: False)
            finally: setattr(alias, field, original)

    def test_same_code_detached_function_globals_cannot_launder_alias(self):
        import types
        alias = self.alias(); original = alias.raw_record
        detached = dict(vars(alias)); detached['digest'] = lambda raw: 'SYNTHETIC-wrong-digest'
        alias.raw_record = types.FunctionType(original.__code__, detached, original.__name__, original.__defaults__, original.__closure__)
        self.assertNotEqual(alias.digest(b'original'), alias.raw_record(b'original', 'artifact', 'verified')['sha256'])
        try:
            with self.assertRaisesRegex(RuntimeFault, 'helper_reload_required'): proof._source_snapshot(lambda: False)
        finally: alias.raw_record = original
