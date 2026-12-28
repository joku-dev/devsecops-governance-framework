import { runtimeApi } from './runtime-api.ts';
import { nativeCanonicalJson, nativeSha512 } from './native-report-bytes.ts';
import { joinedStandaloneProfile } from './runtime-types.ts';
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

// Only the standalone joined profile has a single pair of explicit CI and SCM
// parents. Never use the latest run, a matching timestamp or a history entry.
export async function readAssuranceRun(job: RuntimeJob, repository: string, linked: LinkedAssuranceV2, signal: AbortSignal) {
  const { kind, payload, repository_id } = job;
  requireMatch(jobId(job.id) && kind === 'verify_evidence' && job.state === 'succeeded' &&
    repository_id === repository && /^repo_[a-f0-9]{128}$/.test(repository) && payload?.profile === joinedStandaloneProfile &&
    await digest({ kind, payload, repository_id }) === job.plan_digest);
  const ciJob = payload.run_facts_job_id, sourceJob = payload.source_job_id;
  requireMatch(jobId(ciJob) && jobId(sourceJob) && ciJob !== sourceJob);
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

  async function reference(id: string, type: AssuranceReferenceKind) {
    signal.throwIfAborted();
    const ref = await runtimeApi.assuranceReference(repository, id, type, signal);
    requireMatch(ref.job_id === id && ref.repository_id === repository && ref.kind === type && ref.state === 'succeeded');
    return ref.selector;
  }
  const [ci, scm] = await Promise.all([reference(ciJob, 'capture_ci_facts'), reference(sourceJob, 'capture_scm_source')]);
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
