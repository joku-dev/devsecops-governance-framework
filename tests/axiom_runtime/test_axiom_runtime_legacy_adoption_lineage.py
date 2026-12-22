"""SYNTHETIC V1 legacy adoption through native OPA and signed fresh restore.

Old unrecorded ancestry is incomplete. It never substitutes for a missing
declared original, a modern signature, or a git-authoritative derivation.
Only private temporary fixtures and test keys are used; no ROOT mocks.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from source_lineage_fixture import NativeLineageFixture


SIGNED_RESTORE = r'''
import hashlib,json,os,sys
from copy import deepcopy
from pathlib import Path
root=Path(sys.argv[1]).resolve();sys.path.insert(0,str(root/'scripts'))
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
from lib.axiom_runtime import assessments,snapshots
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.crypto import CryptographySigner,KeyRegistry,TrustKey
from lib.axiom_runtime.source_lineage import validate_binding_retained
assert assessments.ROOT==root
assert Path(assessments.__file__).resolve().is_relative_to(root)
config=json.loads(Path(sys.argv[2]).read_text());job_id=sys.argv[3]
app=create_runtime(config)
try:
 before=app.jobs.get(job_id);events=app.jobs.events(job_id)
 binding=before['payload']['binding'];repo=before['repository_id']
 lineage=validate_binding_retained(app.evidence,repo,binding)
 manifest=app.get_evidence(repo,lineage['manifest_reference'])
finally:app.close()
folder=Path(sys.argv[2]).parent
private=MLDSA65PrivateKey.generate();private_path=folder/'SYNTHETIC-legacy-snapshot.key'
public_path=folder/'SYNTHETIC-legacy-snapshot.pub'
private_path.write_bytes(private.private_bytes(serialization.Encoding.PEM,
 serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));private_path.chmod(0o600)
public_path.write_bytes(private.public_key().public_bytes(serialization.Encoding.PEM,
 serialization.PublicFormat.SubjectPublicKeyInfo))
key_id='SYNTHETIC-legacy-snapshot'
signer=CryptographySigner(KeyRegistry({key_id:TrustKey(key_id,public_path,
 '2020-01-01T00:00:00Z','2100-01-01T00:00:00Z')}))
options={'deployment_id':'SYNTHETIC-legacy','runtime_revision':'a'*40,
 'snapshot_id':'SYNTHETIC-unrecorded-adoption','encryption_key':os.urandom(32),
 'signer':signer,'key_id':key_id,'private_key_path':private_path}
context=snapshots.snapshot_context(config,**{k:options[k] for k in
 ('deployment_id','runtime_revision','snapshot_id')},signing_key_id=key_id)
bundle=snapshots.backup_runtime(config,**options)
target=deepcopy(config);target['state_root']=str(folder/'SYNTHETIC-fresh-legacy-restore')
assert not Path(target['state_root']).exists()
restored=snapshots.restore_runtime(target,bundle,expected_context=context,
 encryption_key=options['encryption_key'],verifier=signer)
app=create_runtime(target)
try:
 assert app.jobs.get(job_id)==before
 assert app.jobs.events(job_id)==events
 assert validate_binding_retained(app.evidence,repo,binding)==lineage
 assert app.get_evidence(repo,lineage['manifest_reference'])==manifest
finally:app.close()
print(json.dumps({'synthetic':True,'signed_fresh_restore':restored,
 'snapshot_sha256':hashlib.sha256(bundle).hexdigest(),'snapshot_bytes':len(bundle),
 'historical_job_events_and_lineage_equal':True,'context':context}))
'''


class NativeLegacyAdoptionLineageTests(NativeLineageFixture):
    def historical_adoption(self, source_ref='SYNTHETIC-UNRECORDED-REQ-001'):
        # Reconstruct the genuine adopted generation, before the fixture's
        # separate modern decision/activation. No native assessment of that
        # modern generation has been captured or relabelled as legacy.
        catalog = self.f.load(self.f.catalog)
        requirement = catalog['requirements'][0]
        requirement['active_revision'] = 1
        requirement['revisions'] = requirement['revisions'][:1]
        requirement['revisions'][0].update(
            status='effective', effective_until=None, source_refs=[source_ref])
        self.f.save(self.f.catalog, catalog)
        register = self.f.load(self.formal.artifacts)
        self.assertEqual(len(register['entries']), 1)
        self.assertEqual(register['entries'][0]['decision']['kind'], 'adoption')
        register['entries'][0]['source_requirement_refs'] = [source_ref]
        self.f.save(self.formal.artifacts, register)
        (self.f.root / self.f.case).unlink()
        for path in (self.f.root / 'model/requirements/owner-approvals').glob('*.json'):
            path.unlink()
        self.assertEqual(list((self.f.root / 'model/requirements/lifecycle-cases').glob('*.json')), [])
        # Actual unchanged V1 validator establishes that this is a permitted
        # historical adoption, rather than a deliberately invalid source case.
        self.formal.validate()

    def evidence_bytes(self):
        root = Path(json.loads(self.config.read_text())['state_root']) / 'evidence'
        return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in root.rglob('*') if p.is_file()}

    def refused_before_capture(self):
        before = self.evidence_bytes()
        result = self.native('stable_prepare', evidence_id=self.evidence_id)
        self.assertNotIn('job', result)
        self.assertIn('fault', result)
        self.assertTrue(result['fault'].startswith('assessment_lineage_'), result)
        self.assertEqual(self.evidence_bytes(), before, 'Invalid ancestry must not publish replacement custody')
        return result['fault']

    def test_unrecorded_legacy_adoption_stays_incomplete_in_history_and_signed_fresh_restore(self):
        self.historical_adoption()
        recorded = self.assess('pass')
        lineage = recorded['payload']['binding']['lineage']
        self.assertEqual(lineage['completeness'], 'incomplete')
        manifest = self.native('manifest', evidence_id=lineage['manifest_reference'])['job']['metadata']['lineage']
        self.assertEqual(manifest['complete_items'], [])
        self.assertEqual(len(manifest['edges']), 1)
        self.assertEqual(manifest['edges'][0]['status'], 'legacy_unsigned')
        self.assertEqual(manifest['edges'][0]['origins'], [])
        self.assertFalse(any(row['path'].startswith('model/requirements/lifecycle-cases/')
                             for row in manifest['documents']))
        self.assertEqual(self.native('stable_prepare', evidence_id=self.evidence_id)['job']['binding'],
                         recorded['payload']['binding'])
        # Today's absent catalog does not erase the exact previously retained
        # history, nor may restore re-derive it from present authoring state.
        catalog = self.f.root / self.f.catalog
        old_catalog = catalog.read_bytes()
        try:
            catalog.unlink()
            self.assertEqual(self.native('lineage', job_id=recorded['id'])['job'], lineage)
            self.native('snapshot_closure', job_id=recorded['id'])
            self.preserved_jobs()
            result = subprocess.run([sys.executable, '-B', '-c', SIGNED_RESTORE,
                str(self.f.root), str(self.config), recorded['id']], cwd=self.f.root,
                env=self.env, capture_output=True, text=True, timeout=90)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            proof = json.loads(result.stdout)
            self.observations.append({'operation': 'SYNTHETIC-signed-fresh-legacy-restore', 'result': proof})
            self.assertTrue(proof['signed_fresh_restore']['restored'])
            self.assertTrue(proof['historical_job_events_and_lineage_equal'])
            self.assertIn('axiom-native-source-lineage-v1', proof['context']['required_closure_profiles'])
        finally:
            catalog.write_bytes(old_catalog)

    def test_direct_source_id_cannot_keep_adoption_after_becoming_git_authoritative(self):
        ledger = self.f.load(self.f.ledger)
        source_id = ledger['sources'][0]['source_id']
        self.historical_adoption(source_id)
        old = self.assess('pass')
        self.assertEqual(old['payload']['binding']['lineage']['completeness'], 'incomplete')
        path = self.f.root / self.f.ledger
        raw = path.read_bytes()
        ledger = self.f.load(self.f.ledger)
        ledger['sources'][0].update(authority_mode='git_authoritative',
                                    catalog_release='SYNTHETIC-completed-catalog')
        self.f.save(self.f.ledger, ledger)
        try:
            refused = self.formal.validate(expected=1)
            self.assertIn('retains legacy adoption after source became git_authoritative',
                          refused.stdout + refused.stderr)
            self.assertEqual(self.refused_before_capture(),
                             'assessment_lineage_git_authoritative_derivation_required')
            # Current authority cannot retroactively rewrite the old receipt.
            self.assertEqual(self.native('lineage', job_id=old['id'])['job'], old['payload']['binding']['lineage'])
            self.preserved_jobs()
        finally:
            path.write_bytes(raw)
        self.assertEqual(self.native('stable_prepare', evidence_id=self.evidence_id)['job']['binding'],
                         old['payload']['binding'])

    def test_matching_declared_source_missing_cannot_fall_back_to_unrecorded_adoption(self):
        original = self.assess('pass')
        path = self.f.root / self.f.source
        raw = path.read_bytes()
        try:
            path.unlink()
            self.refused_before_capture()
            self.assertEqual(self.native('lineage', job_id=original['id'])['job'],
                             original['payload']['binding']['lineage'])
            self.native('snapshot_closure', job_id=original['id'])
            self.preserved_jobs()
        finally:
            path.write_bytes(raw)
        self.assertEqual(self.native('stable_prepare', evidence_id=self.evidence_id)['job']['binding'],
                         original['payload']['binding'])

    def test_modern_signed_edges_cannot_be_removed_to_claim_legacy_compatibility(self):
        self.apply(self.formal.signed(self.formal.packet('OPA-SYNTHETIC-LEGACY-NEGATIVE')))
        original = self.assess('fail')
        self.assertEqual(original['payload']['binding']['lineage']['completeness'], 'complete')
        owner = next(p for p in (self.f.root / 'model/requirements/owner-approvals').glob('*.json')
                     if json.loads(p.read_text())['payload']['purpose'] == 'activate')
        derivation = next((self.f.root / 'model/requirements/derivation-approvals').glob('*.json'))
        for path in (owner, derivation, self.f.root / self.f.case):
            with self.subTest(missing=path.relative_to(self.f.root).as_posix()):
                raw = path.read_bytes()
                try:
                    path.unlink()
                    self.refused_before_capture()
                    self.assertEqual(self.native('lineage', job_id=original['id'])['job'],
                                     original['payload']['binding']['lineage'])
                    self.native('snapshot_closure', job_id=original['id'])
                finally:
                    path.write_bytes(raw)
        self.assertEqual(self.native('stable_prepare', evidence_id=self.evidence_id)['job']['binding'],
                         original['payload']['binding'])
        self.preserved_jobs()
