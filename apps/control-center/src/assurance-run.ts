import { runtimeApi } from './runtime-api.ts';
import { nativeCanonicalJson, nativeSha512 } from './native-report-bytes.ts';
import { joinedMeasuredProfile, joinedStandaloneProfile } from './runtime-types.ts';
import type { AssuranceReferenceKind, LinkedAssuranceV2, RuntimeJob } from './runtime-types.ts';

function requireMatch(condition: unknown): asserts condition {
  if (!condition) throw new Error('Laufbezug nicht eindeutig.');
}

function record(value: unknown): Record<string, unknown> {
  requireMatch(value && typeof value === 'object' && !Array.isArray(value));
  return value as Record<string, unknown>;
}

const digest = (value: unknown) => nativeSha512(new TextEncoder().encode(nativeCanonicalJson(value)));
const jobId = (id: unknown): id is string => typeof id === 'string' && /^job_[a-f0-9]{32}$/.test(id);

const equal = (a: unknown, b: unknown) => nativeCanonicalJson(a) === nativeCanonicalJson(b);
const traceRole = 'repository/quality/traceability.json';
const measuredProfile = 'ha-cpswms-l1-measured-v2';

// The worker owns proof verification. Bind this read-only projection to the
// recorded assessment, its original receipts and the two selected parents.
async function measuredRun(job: RuntimeJob, linked: LinkedAssuranceV2,
  ci: Record<string, unknown>, scm: Record<string, unknown>) {
  const payload = record(job.payload);
  const assessment = record(job.result?.assessment);
  const content = record(job.result?.assessment_content_digest);
  const { result_digest, ...result } = record(assessment.measured_result);
  const base = record(result.base_result);
  const binding = record(result.binding);
  const measured = record(result.measured_assessment);
  const run = record(measured.run);
  const repo = record(result.repository);
  const { provider, instance, native_id } = repo;
  requireMatch(content.algorithm === 'sha512' && await digest(assessment) === content.value &&
    await digest(result) === result_digest && result.profile === joinedMeasuredProfile &&
    result.enforcement === 'report-only' && result.blocking_authorized === false &&
    result.governance_acceptance === false && result.production_approval === false &&
    result.risk_acceptance === false && result.official_compliance_result === false &&
    equal(result.linked_assurance, linked) && base.profile === measuredProfile &&
    equal(base.measured_assessment, measured) && equal(base.repository, repo) &&
    equal(base.binding, binding) && equal(binding, payload.domain_binding) &&
    binding.profile === measuredProfile && binding.repository_id === job.repository_id &&
    binding.scope === payload.scope && result.scope === payload.scope &&
    (result.scope === 'selected_measured' || result.scope === 'container_verified'));
  requireMatch(provider === 'github' && typeof instance === 'string' && typeof native_id === 'string' &&
    repo.id === job.repository_id && 'repo_' + await digest({ provider, instance, native_id }) === repo.id &&
    repo.path === 'joku-dev/ha-CPsWMS' && measured.repository_id === repo.path &&
    measured.profile === measuredProfile && measured.enforcement === 'report-only' &&
    run.event === 'push' && run.branch === 'main' && typeof run.id === 'string' && /^[1-9][0-9]{0,19}$/.test(run.id) &&
    typeof run.commit === 'string' && /^[a-f0-9]{40}$/.test(run.commit) &&
    typeof run.attempt === 'number' && Number.isSafeInteger(run.attempt) && run.attempt > 0 &&
    run.id === ci.run_id && run.attempt === ci.attempt && run.commit === ci.revision && run.commit === scm.commit);

  const originals = record(binding.originals);
  const selected = record(payload.originals);
  requireMatch(await digest(originals) === binding.input_digest &&
    Object.keys(originals).length === linked.roles.length && Object.keys(selected).length === linked.roles.length &&
    linked.roles.every(({ role }) => equal(record(originals[role]).reference, selected[role])));
  const trace = record(record(originals[traceRole]).custody);
  const source = record(trace.source_facts);
  const capture = record(record(originals['platform/run.json']).custody);
  const observed = record(capture.ci);
  requireMatch(trace.origin === 'scm_source_acquisition' && trace.job_id === payload.source_job_id &&
    equal(trace.reference, selected[traceRole]) && equal(trace.reference, scm.original_reference) &&
    scm.path === 'quality/traceability.json' && source.path === scm.path && source.commit === run.commit &&
    source.repository_id === repo.id && equal(source.repository, { provider, instance, native_id }) &&
    record(capture.binding).run_revision === 'provider_observed' && observed.revision_role === 'source' &&
    observed.provider === 'github-actions' && observed.instance === instance && observed.native_id === native_id &&
    observed.path === repo.path && observed.run_id === run.id && observed.attempt === run.attempt &&
    observed.revision === run.commit);
  return { run: run.id, attempt: run.attempt, source: run.commit, checkout: scm.commit, producer: repo.path };
}

// Never substitute the comparison run, latest job or a history entry.
export async function readAssuranceRun(job: RuntimeJob, repository: string, linked: LinkedAssuranceV2, signal: AbortSignal) {
  const { kind, payload, repository_id } = job;
  const measured = kind === 'assess_measured' && payload?.profile === joinedMeasuredProfile;
  requireMatch(jobId(job.id) && !job.recovery && job.state === 'succeeded' &&
    repository_id === repository && /^repo_[a-f0-9]{128}$/.test(repository) && payload &&
    (measured || (kind === 'verify_evidence' && payload.profile === joinedStandaloneProfile)) &&
    await digest({ kind, payload, repository_id }) === job.plan_digest);
  const ciJob = payload.run_facts_job_id, sourceJob = payload.source_job_id;
  requireMatch(jobId(ciJob) && jobId(sourceJob) && ciJob !== sourceJob);
  const baseline = payload.baseline_run_facts_job_id;
  if (measured && baseline != null) requireMatch(jobId(baseline) && baseline !== ciJob && baseline !== sourceJob);
  async function reference(id: string, type: AssuranceReferenceKind) {
    signal.throwIfAborted();
    const ref = await runtimeApi.assuranceReference(repository, id, type, signal);
    requireMatch(ref.job_id === id && ref.repository_id === repository && ref.kind === type && ref.state === 'succeeded');
    return ref.selector;
  }
  const [ci, scm] = await Promise.all([reference(ciJob, 'capture_ci_facts'), reference(sourceJob, 'capture_scm_source')]);
  signal.throwIfAborted();
  if (measured) return measuredRun(job, linked, ci, scm);
  const result = record(record(job.result?.verification).typed_result);
  const binding = record(result.binding);
  const context = record(result.receipt_context);
  const identity = record(context.repository);
  requireMatch(result.profile === joinedStandaloneProfile && result.revision_provenance === 'declared_tested_revision' &&
    binding.repository_id === repository && identity.id === repository && binding.profile === 'vulnerability-scan-v1' &&
    nativeCanonicalJson(binding) === nativeCanonicalJson(payload.domain_binding) &&
    nativeCanonicalJson(result.repository) === nativeCanonicalJson(identity) &&
    payload.revision === result.revision && payload.revision === binding.revision && payload.revision === context.revision &&
    await digest(context) === binding.context_digest);

  requireMatch(typeof ci.run_id === 'string' && /^[A-Za-z0-9._:-]{1,128}$/.test(ci.run_id) &&
    typeof ci.attempt === 'number' && typeof ci.revision === 'string' && typeof scm.commit === 'string' &&
    scm.commit === payload.revision);
  const receipts = record(context.receipts), acquisitions = record(context.acquisitions);
  const producers = record(payload.producer_context_jobs), proofs = record(payload.proof_jobs);
  const roles = ['scan', 'subject'];
  requireMatch(linked.roles.length === roles.length && [...Object.keys(producers), ...Object.keys(proofs)].every(k => roles.includes(k)));
  for (const role of roles) {
    const row = linked.roles.find(r => r.role === role);
    const input = payload[role + '_evidence_id'];
    const acquired = record(acquisitions[role]);
    const observed = record(acquired.ci);
    requireMatch(row && typeof input === 'string' && /^[a-f0-9]{32}$/.test(input) && record(receipts[role]).evidence_id === input &&
      observed.revision_role === 'source' && record(acquired.binding).run_revision === 'provider_observed' &&
      observed.native_id === identity.native_id && observed.instance === identity.instance && observed.path === identity.path &&
      observed.run_id === ci.run_id && observed.attempt === ci.attempt && observed.revision === ci.revision);
    const selected = [producers[role], proofs[role]].filter(id => id !== undefined);
    requireMatch(selected.length === row.proof_diagnostics.length && new Set(selected).size === selected.length &&
      selected.every(id => jobId(id) && row.proof_job_ids.includes(id)));
    for (const diagnostic of row.proof_diagnostics) {
      const producer = diagnostic.scope === 'direct_subject';
      requireMatch((producer || diagnostic.scope === 'legacy_statement_only') &&
        diagnostic.job_id === (producer ? producers[role] : proofs[role]));
      const proof = await reference(diagnostic.job_id, 'verify_assurance_proof');
      const subject = record(proof.subject);
      requireMatch(proof.profile === (producer ? 'native-producer-context-proof-v1' : 'native-legacy-subject-proof-v1') &&
        proof.proof_id === diagnostic.proof_id && proof.run_facts_job_id === ciJob &&
        proof.source_job_id === sourceJob && subject.profile === 'axiom-evidence-v1' && subject.id === input &&
        proof.subject_kind === (role === 'scan' ? 'vulnerability_scan_report' : 'evaluated_artifact'));
    }
  }
  return { run: ci.run_id, attempt: ci.attempt, source: ci.revision, checkout: scm.commit };
}
