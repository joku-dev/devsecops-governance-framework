import { createHash } from 'node:crypto';
import { nativeCanonicalJson } from '../src/native-report-bytes.ts';

// SYNTHETIC UI transport only. Physical document closure is verified by
// the authenticated runtime, never by these test digests or this browser.
export function lineageFixture(architecture = false) {
  const repository = 'repo_' + '1'.repeat(128), profile = 'axiom-native-source-lineage-v1';
  const purpose = 'native-source-lineage-manifest-v1';
  const domain = architecture ? 'architecture' : 'devsecops';
  const selected = ['SYNTHETIC-001', 'SYNTHETIC-002'];
  const manifest = {
    schema_version: 1, profile, repository_id: repository, domain, selected_ids: selected, complete_items: [selected[0]],
    completeness: 'incomplete', authority: 'recorded_source_lineage_not_governance_acceptance', documents: [],
    edges: [{ id: 'RTA-000001', requirement_ref: 'GRQ-000001@rev3', item_id: selected[0],
      status: 'signed_formal', artifact_path: 'policies/opa/branch_protection.rego',
      origins: [{ source_id: 'SYNTHETIC-SOURCE', source_version: '1', version_basis: 'signed_admission',
        case_id: 'SYNTHETIC-CASE', source_sha256: 'a'.repeat(64), source_path: 'docs/governance/source-documents/test.md', locator: '§ 2' }] }],
  };
  const raw = nativeCanonicalJson(manifest) + '\n';
  const digest = createHash('sha256').update(raw).digest('hex');
  const id = createHash('sha512').update(nativeCanonicalJson(['AXIOM-DETERMINISTIC-RECEIPT-ID-v1', purpose, repository, digest])).digest('hex').slice(0, 32);
  const binding = { version: 2, domain, profile: 'repository-model', repository_id: repository, selected_item_count: 2,
    authority: 'repository_source_snapshot_not_released_baseline', baseline: null,
    lineage: { profile, manifest_reference: id, manifest_sha256: digest, lineage_digest: digest, selected_items: 2,
      mapped_items: 1, completeness: 'incomplete' } };
  const evaluation = { schema_version: 1, domain, profile: binding.profile, execution: 'complete', binding,
    requested_enforcement: 'report-only', governance_acceptance: false,
    ...(architecture ? { scope_coverage: { selected_requirements: 2, individually_assessed_requirements: 0 },
      requirements: selected.map(requirement_id => ({ requirement_id, mapped_policy: null, status: 'not_individually_assessed' })) }
      : { scope_coverage: { selected_controls: 2 }, controls: selected.map((control_id, index) => ({ control_id,
        status: index ? 'not_tested' : 'fail', policy_id: index ? null : 'branch_protection',
        policy_rule: index ? null : manifest.edges[0].artifact_path, decision_basis: index ? [] : ['branch_protection'] })) }) };
  const job = { id: 'job_' + 'c'.repeat(32), kind: 'assess_evidence', state: 'succeeded', repository_id: repository,
    payload: { evidence_id: 'e'.repeat(32), binding: structuredClone(binding) }, actor: 'synthetic', plan_digest: 'f'.repeat(128),
    created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-01T00:00:01Z', error: null, cancellation_requested: false,
    result: { evaluation, evidence_trust: 'unverified', blocking_authorized: false, governance_acceptance: false } };
  const response = { evidence: { schema_version: 1, id, repository_id: repository,
    content_digest: { algorithm: 'sha512', value: createHash('sha512').update(raw).digest('hex') }, size_bytes: Buffer.byteLength(raw),
    metadata: { kind: 'manifest', profile, lineage: manifest,
      _deterministic_receipt: { version: 1, profile, repository_id: repository, purpose, key: digest } } } };
  return { job, repository, response, id };
}
