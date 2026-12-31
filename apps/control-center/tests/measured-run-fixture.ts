// Synthetic, reduced transport data for the UI. No producer or worker authority.
import { nativeCanonicalJson, nativeSha512 } from '../src/native-report-bytes.ts';
import { assuranceModelCheckIds, joinedMeasuredProfile } from '../src/runtime-types.ts';

const digest = (v: unknown) => nativeSha512(new TextEncoder().encode(nativeCanonicalJson(v)));
const jobId = (digit: string) => 'job_' + digit.repeat(32);
const stream = (digit: string) => ({ profile: 'axiom-original-stream-v1', id: digit.repeat(32) });

export async function syntheticMeasuredRun() {
  const identity = { provider: 'github', instance: 'https://github.com', native_id: '1236254434' };
  const id = 'repo_' + await digest(identity);
  const path = 'joku-dev/ha-CPsWMS', commit = 'a'.repeat(40);
  const run = { id: '42', attempt: 2, commit, event: 'push', branch: 'main' };
  const scope = 'selected_measured', profile = 'ha-cpswms-l1-measured-v2';
  const ref = { state: 'succeeded', repository_id: id, created_at: '2026-12-01T10:00:00Z' };
  const ci = { ...ref, job_id: jobId('1'), kind: 'capture_ci_facts', profile: 'ci-provider-facts-capture-v1',
    selector: { run_id: run.id, attempt: run.attempt, revision: commit, original_reference: stream('1') } };
  const source = { ...ref, job_id: jobId('2'), kind: 'capture_scm_source', profile: 'scm-source-capture-v1',
    selector: { commit, path: 'quality/traceability.json', original_reference: stream('2') } };
  const trace = 'repository/quality/traceability.json';
  const originals = {
    [trace]: { reference: stream('2'), custody: { reference: stream('2'), origin: 'scm_source_acquisition',
      job_id: source.job_id, source_facts: { repository_id: id, repository: identity, commit, path: source.selector.path } } },
    'platform/run.json': { reference: stream('3'), custody: { binding: { run_revision: 'provider_observed' },
      ci: { ...identity, provider: 'github-actions', path, run_id: run.id, attempt: run.attempt, revision: commit, revision_role: 'source' } } },
  };
  const binding = { repository_id: id, scope, profile, originals, input_digest: await digest(originals) };
  const linked = { profile: 'axiom-native-linked-assurance-v2', evidence_trust: 'integrity_verified',
    technical_summary: [{ id: 'DSCB-L1-REQ-001', rating: 'partial' }], replay_groups: [],
    history: { profile: 'axiom-native-assurance-history-v1', id: 'hist_' + 'e'.repeat(64), sequence: 1,
      digest: 'c'.repeat(128), recorded_at: ref.created_at, whole_database_rollback_protected: false },
    coverage: { native_input_inventory_complete: false, typed_v1_groups_complete: false, ci_execution_complete: false },
    authority: { governance_acceptance: false, production_approval: false, blocking_authorized: false, freshness_renewed: false },
    roles: Object.keys(originals).map(role => ({ role, effective_level: 'integrity_verified', proof_ids: [],
      proof_job_ids: [], proof_diagnostics: [], input_group_references: [],
      model_checks: assuranceModelCheckIds.map(id => ({ id, reason_code: 'joined_model_check', result: 'not_evaluated' })),
      replay: { base_check_result: 'not_evaluated', ci_group_references: [],
        check: { id: 'replay_key_unique', result: 'not_evaluated', reason_code: 'ci_groups_incomplete' } } })) };
  const base = { profile, repository: { ...identity, id, path }, scope, binding, enforcement: 'report-only',
    governance_acceptance: false, blocking_authorized: false, risk_acceptance: false, production_approval: false,
    official_compliance_result: false, measured_assessment: { profile, repository_id: path, run, enforcement: 'report-only' } };
  const body = { ...base, base_result: structuredClone(base), profile: joinedMeasuredProfile, linked_assurance: linked };
  const assessment = { measured_result: { ...body, result_digest: await digest(body) } };
  const plan = { kind: 'assess_measured', repository_id: id, payload: { scope, profile: joinedMeasuredProfile,
    run_facts_job_id: ci.job_id, source_job_id: source.job_id, baseline_run_facts_job_id: jobId('3'),
    originals: { [trace]: stream('2'), 'platform/run.json': stream('3') }, domain_binding: structuredClone(binding) } };
  const job = { ...plan, id: jobId('4'), state: 'succeeded', actor: 'synthetic', plan_digest: await digest(plan),
    result: { assessment, assessment_content_digest: { algorithm: 'sha512', value: await digest(assessment) } } };
  return { job, ci, source, linked, base, run, originals, async reseal() {
    binding.input_digest = await digest(originals);
    body.base_result.binding = structuredClone(binding);
    plan.payload.domain_binding = structuredClone(binding);
    job.plan_digest = await digest(plan);
    assessment.measured_result.result_digest = await digest(body);
    job.result.assessment_content_digest.value = await digest(assessment);
  } };
}
