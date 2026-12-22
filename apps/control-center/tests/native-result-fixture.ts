import { createHash } from 'node:crypto';

function canonical(value: unknown): string {
  const ordered = (entry: unknown): unknown => Array.isArray(entry) ? entry.map(ordered)
    : entry && typeof entry === 'object' ? Object.fromEntries(Object.entries(entry).sort(([a], [b]) => a < b ? -1 : a > b ? 1 : 0).map(([key, item]) => [key, ordered(item)])) : entry;
  return JSON.stringify(ordered(value));
}
const sha512 = (raw: string) => createHash('sha512').update(raw, 'utf8').digest('hex');
import { domainReportProfile, nativeReportProfile } from '../src/runtime-types.ts';
import type { RuntimeJob } from '../src/runtime-types.ts';

// Deliberate transport/DOM fixtures. Real assessment/report/receipt joins are
// qualified independently by Python API/runtime tests, not these JSON values.
export function fixture(kind = 'devsecops', working = false, change?: (row: Record<string, any>) => void) {
  const parent = 'job_' + 'b'.repeat(32), id = 'job_' + 'a'.repeat(32), at = '2026-12-11T01:00:00Z';
  const flags = { governance_acceptance: false, blocking_authorized: false, official_compliance_result: false,
    production_approval: false, risk_acceptance: false, producer_authority: false, freshness_renewed: false };
  const identity = { provider: 'github', instance: 'https://api.github.com', native_id: '42' };
  const repository = { ...identity, path: kind === 'measured' ? 'joku-dev/ha-CPsWMS' : 'team/project' };
  const repositoryId = 'repo_' + sha512(canonical(identity));
  const control = (i: number) => 'DSCB-L1-REQ-' + String(i + 1).padStart(3, '0');
  const common = { export_id: 'a'.repeat(128), parent_result_digest: 'b'.repeat(128), repository, ...flags };
  const facets = { recorded_effective_level: 'unverified', content_integrity: 'not_evaluated', provenance: 'not_evaluated',
    replay: 'not_evaluated', custody: 'not_evaluated', attestation: 'not_evaluated',
    freshness: { result: 'not_evaluated', recorded_evaluated_at: at } };
  const technical = Array.from({ length: 16 }, (_, i) => ({ control_id: control(i), assessment: i ? 'measured' : 'partial' }));
  const present = { ...facets, ordinal: 1, status: 'present', required: true, content_integrity: 'pass', custody: 'pass' };
  const missing = { ...facets, ordinal: 2, status: 'missing', required: true };
  const projection = kind === 'measured' ? { ...common, export_profile: nativeReportProfile,
    schema_version: 1, record_type: 'axiom-native-assessment-candidate', projection: 'redacted_recorded_assessment',
    source_kind: 'assess_measured', source_scope: 'selected_measured', source_profile: 'ha-cpswms-l1-measured-v2',
    context_authority: 'recorded_assessment', enforcement: 'report-only', recorded_assessed_at: at,
    assessment_content_digest: { algorithm: 'sha512', value: common.export_id }, native_result_digest: common.export_id,
    baseline_ref: 'l1-baseline-v1.1.3', baseline_binding_digest: common.export_id, scope_unknown_count: 0,
    coverage: { technical_controls: 16, assurance_rows: 16, measured_original_count: 94, staging_original_count: 0, compose_original_count: 0 },
    recorded_context: { id: '123', attempt: 2, commit: 'c'.repeat(40), branch: 'main', event: 'push' },
    technical, assurance: technical.map((row, i) => ({ ...row, ...facets, coverage: i ? 'complete' : 'partial',
      decision_context: 'mainline', subject_binding: 'commit', missing_scope_count: i ? 0 : 1,
      evidence: structuredClone(i ? [present] : [present, missing]) })),
    summary: { technical: { measured: 15, partial: 1, findings: 0, gap: 0 }, coverage: { complete: 15, partial: 1, missing: 0 },
      recorded_effective_levels: { unverified: 16, integrity_verified: 0, provenance_verified: 0, attested: 0 } } }
    : { ...common, export_profile: domainReportProfile, source_profile: working ? 'repository-model' : 'released-l1',
      domain: kind, revision: 'c'.repeat(40), context_authority: 'declared_input', source_evidence_trust: 'unverified',
      ...(kind === 'devsecops' ? { controls: Array.from({ length: working ? 46 : 16 }, (_, i) => ({ control_id: control(i), status: i ? 'not_tested' : 'fail' })) }
        : { gates: Array.from({ length: 4 }, (_, i) => ({ id: 'gate-' + i, status: i ? 'pass' : 'findings', finding_count: i ? 0 : 1, remediation_ids: i ? [] : ['FIX-01'] })),
          advice: [{ severity: 'info', evidence_type: 'runtime_signal', coarse_type: 'runtime' }],
          requirements: Array.from({ length: working ? 11 : 4 }, (_, i) => ({ requirement_id: 'ARCH-' + i, status: 'not_individually_assessed' })) }) };
  // Apply semantic counterexamples before sealing all bytes and digests.
  change?.(projection);
  const raw = canonical(projection) + '\n';
  const member = { name: 'assessment.json', path: 'axiom-candidates/report/assessment.json',
    size_bytes: Buffer.byteLength(raw), sha256: createHash('sha256').update(raw).digest('hex'),
    content_digest: { algorithm: 'sha512', value: sha512(raw) } };
  const markdown = '# Recorded synthetic candidate\n';
  const textMember = { name: 'report.md', path: 'axiom-candidates/report/report.md',
    size_bytes: Buffer.byteLength(markdown), sha256: createHash('sha256').update(markdown).digest('hex'),
    content_digest: { algorithm: 'sha512', value: sha512(markdown) } };
  const job = { id, repository_id: repositoryId, kind: 'prepare_proposal', state: 'succeeded', actor: 'actor',
    plan_digest: 'd'.repeat(128), created_at: at, updated_at: at, error: null, cancellation_requested: false,
    result: { evaluation_job_id: parent, parent_result_digest: common.parent_result_digest,
      plan: { files: [{ path: member.path, content_base64: Buffer.from(raw).toString('base64'), size: member.size_bytes, sha512: member.content_digest.value },
        { path: textMember.path, content_base64: Buffer.from(markdown).toString('base64'), size: textMember.size_bytes, sha512: textMember.content_digest.value }] },
      native_export: { profile: projection.export_profile, export_id: projection.export_id, public_manifest: [member, textMember],
        binding: { publication: { repository }, parent: { job_id: parent } } } } } as RuntimeJob;
  const candidate = { schema_version: 1, profile: 'axiom-native-result-view-v1', classification: 'recorded_native_candidate',
    repository_id: job.repository_id, report_job_id: job.id, parent_job_id: parent, report_recorded_at: at,
    report_result_digest: sha512(canonical(job.result)), projection_sha512: sha512(raw), recorded_projection: projection,
    verification_scope: 'retained_parent_and_report_bytes', replay_admission: 'not_performed', history_completeness: 'not_established',
    official_latest: false, governance_acceptance: false, blocking_authorized: false, freshness_renewed: false };
  return { job, candidate, model: { version: 1, repositories: [], native_result_candidates: [candidate] } };
}
