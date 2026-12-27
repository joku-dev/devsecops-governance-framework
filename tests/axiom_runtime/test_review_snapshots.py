"""Synthetic GitHub snapshots and a private CLI config. No live credentials."""
import base64
import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'services/control-center-api')]
from lib.axiom_runtime import github_review_reader, review_snapshots
from lib.axiom_runtime.bootstrap import load_config
from lib.axiom_runtime.contracts import RuntimeFault, repository_identity


class ReviewSnapshots(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = self.root / 'config.json'
        self.config.touch(mode=0o600)
        repo = dict(provider='github', instance='https://github.com', path='team/repo', native_id='123')
        self.rid = repository_identity(repo)[0]
        self.settings = dict(cache_dir=str(self.root), app_id=2, installation_id=3,
                             target_branch='main', private_key_file=str(self.root/'does-not-exist.pem'))
        self.raw = dict(state_root=str(self.root/'state'), database={'driver': 'sqlite'},
                        repositories=[repo], github_review_sources={self.rid: self.settings},
                        evidence_key_base64=base64.b64encode(bytes(32)).decode(),
                        oidc=dict(issuer='https://example.test', audience='test', jwks_url='https://example.test/keys',
                                  grants={'op': {self.rid: ['operator']}, 'viewer': {self.rid: ['viewer']}}))
        self.config.write_text(json.dumps(self.raw))
        self.loaded = load_config(self.config)
        self.source = review_snapshots.configured_sources(self.loaded)[self.rid]
        self.row = dict(number=14, head='1'*40, base='2'*40, draft=True,
                        states={'COMMENTED': 2, 'APPROVED': 1}, participants=1)
        self.data = dict(repository_id=self.rid, checked_at=datetime.now(timezone.utc).isoformat(),
                         partial=False, rows=[self.row])

    def test_operator_only_and_read_only_projection(self):
        with patch.object(github_review_reader, 'read_github_reviews', return_value=self.data) as read:
            with self.assertRaisesRegex(RuntimeFault, 'operator_authority_required'):
                review_snapshots.refresh(self.loaded, self.rid, 'viewer')
            read.assert_not_called()
            self.assertEqual(review_snapshots.refresh(self.loaded, self.rid, 'op')['count'], 1)
            self.assertEqual(self.source.read(), self.data)
            read.assert_called_once()
        self.assertFalse((self.root/'state').exists())
        self.assertEqual(self.source.snapshot().stat().st_mode & 0o777, 0o600)
        self.assertNotIn('private_key', self.source.snapshot().read_text())

    def test_permission_revocation_and_provider_failure_clear_success(self):
        for error in ('revoked', 'provider'):
            with self.subTest(error=error):
                self.config.write_text(json.dumps(self.raw))
                self.source.write(self.source.snapshot(), self.data)

                def during_read(*args):
                    if error == 'provider':
                        raise RuntimeFault('provider_failed')
                    self.config.write_text(json.dumps({**self.raw, 'oidc': {**self.raw['oidc'], 'grants': {}}}))
                    return self.data

                with patch.object(github_review_reader, 'read_github_reviews', side_effect=during_read):
                    with self.assertRaises(RuntimeFault):
                        review_snapshots.refresh(self.loaded, self.rid, 'op')
                self.assertFalse(self.source.snapshot().exists())

    def test_changed_branch_or_path_does_not_inherit_snapshot(self):
        self.source.write(self.source.snapshot(), self.data)
        for override in ('branch', 'path'):
            if override == 'branch':
                self.settings['target_branch'] = 'another'
            else:
                self.settings['target_branch'] = 'main'
                self.raw['repositories'][0]['path'] = 'team/renamed'
            other = review_snapshots.configured_sources(self.raw)[self.rid]
            with self.assertRaisesRegex(RuntimeFault, 'github_reviews_unavailable'):
                other.read()

    def test_reject_unsafe_and_unbound_cache(self):
        file = self.source.snapshot()
        for delta in (-900, 600):
            stamp = (datetime.now(timezone.utc) + timedelta(seconds=delta)).isoformat()
            with self.assertRaises(ValueError):
                self.source.write(file, dict(self.data, checked_at=stamp))
        for bad in (dict(self.data, repository_id='other'), dict(self.data, rows=[self.row]*2),
                    dict(self.data, actor='login'), dict(self.data, rows=[dict(self.row, participants=2)]),
                    dict(self.data, rows=[dict(self.row, head='invalid')])):
            with self.assertRaises(ValueError):
                self.source.write(file, bad)
        self.source.write(file, self.data)
        file.chmod(0o644)
        with self.assertRaises(RuntimeFault):
            self.source.read()
        file.unlink()
        file.symlink_to(self.config)
        with self.assertRaises(RuntimeFault):
            self.source.read()

    def test_reject_unknown_repo_secret_in_config_and_relative_path(self):
        for mapping in ({'other': self.settings}, {self.rid: dict(self.settings, token='SYNTHETIC')},
                        {self.rid: dict(self.settings, cache_dir='relative')}, []):
            self.config.write_text(json.dumps(dict(self.raw, github_review_sources=mapping)))
            with self.assertRaises(RuntimeFault):
                load_config(self.config)

    def test_watch_renews_and_rechecks_grant(self):
        spec = importlib.util.spec_from_file_location('cli', ROOT/'scripts/axiom_runtime.py')
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        from lib.axiom_runtime import bootstrap
        reloads = [self.loaded, self.loaded, OSError('private config unavailable'), self.loaded, self.loaded]
        with patch.object(bootstrap, 'load_config', side_effect=reloads), \
             patch.object(github_review_reader, 'read_github_reviews', return_value=self.data) as read, \
             patch.object(cli.signal, 'signal'), patch.object(cli.threading.Event, 'wait', side_effect=[False, False, True]) as wait, \
             patch('builtins.print') as output:
            cli.main(['refresh-github-reviews', '--config', str(self.config), '--watch-reviews',
                      '--subject', 'op', '--repository-id', self.rid])
        self.assertEqual(read.call_count, 2)
        self.assertEqual(wait.call_count, 3)
        wait.assert_called_with(600)
        self.assertNotIn('does-not-exist', str(output.call_args_list))
        self.assertNotIn('private config unavailable', str(output.call_args_list))
