import type { RuntimeJob } from './runtime-types.ts';

export type ProposalReference = {
  job_id: string; repository_id: string; kind: 'prepare_proposal'; state: 'succeeded';
  recorded_created_at: string; recorded_updated_at: string;
  job_metadata_binding: 'authenticated_header_state_events';
  native_classification: 'not_classified'; report_body_verification: 'not_performed';
  recorded_result_ciphertext_digest: string | null;
};
export type ProposalReferencePage = {
  schema_version: 1; profile: 'axiom-proposal-reference-page-v1'; classification: 'retained_proposal_references';
  repository_id: string; references: ProposalReference[]; next_cursor: string | null;
  scope: 'retained_live_browse'; history_completeness: 'not_established';
  official_latest: false; governance_acceptance: false; blocking_authorized: false; freshness_renewed: false;
};
const object = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const timestamp = (v: unknown): v is string => typeof v === 'string' && v.length <= 64 && Number.isFinite(Date.parse(v));
const hash = (v: unknown): v is string => typeof v === 'string' && /^[a-f0-9]{128}$/.test(v);
const invalid = (): never => { throw new Error('Die gespeicherten Vorschlagsbezüge konnten nicht an dieses Repository gebunden werden.'); };
const exact = (v: Record<string, unknown>, keys: string[]) => Object.keys(v).length === keys.length && keys.every(k => Object.hasOwn(v, k));

export function validateProposalReferencePage(input: unknown, repository: string): ProposalReferencePage {
  if (!object(input) || !exact(input, ['schema_version', 'profile', 'classification', 'repository_id', 'references', 'next_cursor', 'scope', 'history_completeness', 'official_latest', 'governance_acceptance', 'blocking_authorized', 'freshness_renewed'])
      || input.schema_version !== 1 || input.profile !== 'axiom-proposal-reference-page-v1' || input.classification !== 'retained_proposal_references'
      || input.repository_id !== repository || input.scope !== 'retained_live_browse' || input.history_completeness !== 'not_established'
      || !Array.isArray(input.references) || input.references.length > 20
      || !(input.next_cursor === null || typeof input.next_cursor === 'string' && input.next_cursor.length > 0 && new TextEncoder().encode(input.next_cursor).length <= 4096)) return invalid();
  for (const key of ['official_latest', 'governance_acceptance', 'blocking_authorized', 'freshness_renewed']) if (input[key] !== false) return invalid();
  const ids = new Set<string>();
  for (const ref of input.references) {
    if (!object(ref) || !exact(ref, ['job_id', 'repository_id', 'kind', 'state', 'recorded_created_at', 'recorded_updated_at', 'job_metadata_binding', 'native_classification', 'report_body_verification', 'recorded_result_ciphertext_digest'])
        || typeof ref.job_id !== 'string' || !/^job_[a-f0-9]{32}$/.test(ref.job_id) || ids.has(ref.job_id)
        || ref.repository_id !== repository || ref.kind !== 'prepare_proposal' || ref.state !== 'succeeded'
        || !timestamp(ref.recorded_created_at) || !timestamp(ref.recorded_updated_at)
        || ref.job_metadata_binding !== 'authenticated_header_state_events' || ref.native_classification !== 'not_classified'
        || ref.report_body_verification !== 'not_performed' || !(ref.recorded_result_ciphertext_digest === null || hash(ref.recorded_result_ciphertext_digest))) return invalid();
    ids.add(ref.job_id);
  }
  return input as unknown as ProposalReferencePage;
}

export function validateProposalReferenceJob(input: unknown, ref: ProposalReference): RuntimeJob {
  if (!object(input) || !object(input.job)) return invalid();
  const job = input.job;
  if (job.id !== ref.job_id || job.repository_id !== ref.repository_id || job.kind !== 'prepare_proposal' || job.state !== 'succeeded'
      || job.created_at !== ref.recorded_created_at || job.updated_at !== ref.recorded_updated_at || !hash(job.plan_digest)
      || typeof job.actor !== 'string' || job.actor.length > 1024 || !(job.result === null || object(job.result))
      || !(job.error === null || typeof job.error === 'string') || typeof job.cancellation_requested !== 'boolean') return invalid();
  // The reference commitment hashes stored RESULT CIPHERTEXT, not semantic JSON.
  // Only the existing selected-job/native-result reader verifies that full body.
  return job as unknown as RuntimeJob;
}
