import { runtimeJobLabels } from './runtime-types.ts';
import type { RuntimeJobKind } from './runtime-types.ts';

export const packageUpdateProfile = 'axiom-runtime-package-update-v1';
export const updatePhases = ['blocked', 'captured', 'restore_verified', 'activated', 'admitted', 'held', 'aborted'] as const;
export const updateDispositions = ['retained_history', 'held_unknown', 'reprepare', 'fresh_capture', 'input_revision', 'restage_required', 'refused'] as const;
const reasons = ['terminal_record', 'uncertain_outcome', 'active_claim', 'requires_current_context', 'requires_fresh_capture', 'requires_owned_stage', 'public_request_ready'];
const states = ['queued', 'awaiting_approval', 'running', 'cancellation_requested', 'succeeded', 'failed', 'cancelled', 'outcome_unknown'];
export type UpdateWork = { job_id: string; kind: RuntimeJobKind; state: string; disposition: typeof updateDispositions[number]; reason_code: string;
  dependencies: { kind: 'job' | 'evidence' | 'original' | 'stage'; id: string; profile?: 'axiom-evidence-v1' | 'axiom-original-stream-v1' }[]; new_job_id?: string };
export type UpdateStatus = { profile: typeof packageUpdateProfile; update_id: string; phase: typeof updatePhases[number];
  pair: { source: { release_id: string }; target: { release_id: string } }; s0_digest: string; s1_digest: string | null;
  checkpoint: { content_digest: string; context_digest: string; size_bytes: number } | null;
  restore: { checkpoint_digest: string; s1_digest: string; closure_digest: string } | null; rollback_allowed: false; admitted: boolean };
export type UpdatePage = UpdateStatus & { work: UpdateWork[]; next_cursor: string | null; total_work_count: number };
export type UpdateSelection = { source_kind: 'job' | 'evidence' | 'original'; source_id: string; target_id: string; profile?: 'axiom-evidence-v1' | 'axiom-original-stream-v1' };
const hash = (v: unknown) => typeof v === 'string' && /^[a-f0-9]{128}$/.test(v);
const id = (v: unknown) => typeof v === 'string' && /^[a-f0-9]{32}$/.test(v);
const jobId = (v: unknown) => typeof v === 'string' && /^job_[a-f0-9]{32}$/.test(v);
const object = (v: unknown): v is Record<string, any> => !!v && typeof v === 'object' && !Array.isArray(v);
function exact(v: unknown, keys: string[], optional: string[] = []): asserts v is Record<string, any> {
  if (!object(v) || keys.some(k => !Object.hasOwn(v, k)) || Object.keys(v).some(k => !keys.includes(k) && !optional.includes(k))) throw Error('package_update_response_invalid');
}
function requireValue(value: unknown): asserts value { if (!value) throw Error('package_update_response_invalid'); }
export function validateUpdateStatus(value: unknown, paging = false): UpdateStatus {
  exact(value, ['profile', 'update_id', 'phase', 'pair', 's0_digest', 's1_digest', 'checkpoint', 'restore', 'rollback_allowed', 'admitted', ...(paging ? ['work', 'next_cursor', 'total_work_count'] : [])]);
  requireValue(value.profile === packageUpdateProfile && id(value.update_id) && updatePhases.includes(value.phase) && hash(value.s0_digest)
    && (value.s1_digest === null || hash(value.s1_digest)) && value.rollback_allowed === false && value.admitted === (value.phase === 'admitted'));
  exact(value.pair, ['source', 'target']);
  for (const pair of [value.pair.source, value.pair.target]) { exact(pair, ['release_id']); requireValue(hash(pair.release_id)); }
  requireValue(value.pair.source.release_id !== value.pair.target.release_id);
  if (value.checkpoint !== null) {
    exact(value.checkpoint, ['content_digest', 'context_digest', 'size_bytes']);
    requireValue(hash(value.checkpoint.content_digest) && hash(value.checkpoint.context_digest) && Number.isSafeInteger(value.checkpoint.size_bytes) && value.checkpoint.size_bytes >= 0 && value.checkpoint.size_bytes <= 68719476704);
  }
  if (value.restore !== null) {
    exact(value.restore, ['checkpoint_digest', 's1_digest', 'closure_digest']);
    requireValue(hash(value.restore.checkpoint_digest) && hash(value.restore.s1_digest) && hash(value.restore.closure_digest)
      && value.checkpoint !== null && value.restore.checkpoint_digest === value.checkpoint.content_digest && value.restore.s1_digest === value.s1_digest);
  }
  if (value.phase === 'blocked') requireValue(value.s1_digest === null && value.checkpoint === null && value.restore === null);
  if (value.phase === 'captured') requireValue(value.restore === null);
  if (['captured', 'restore_verified', 'activated', 'admitted'].includes(value.phase)) requireValue(value.checkpoint !== null && value.s1_digest !== null);
  if (['restore_verified', 'activated', 'admitted'].includes(value.phase)) requireValue(value.restore !== null);
  return value as UpdateStatus;
}
export function validateUpdatePage(value: unknown): UpdatePage {
  validateUpdateStatus(value, true); const v = value as UpdatePage;
  requireValue(Array.isArray(v.work) && v.work.length <= 100 && Number.isSafeInteger(v.total_work_count) && v.total_work_count >= v.work.length && v.total_work_count <= 10000);
  requireValue(v.next_cursor === null || typeof v.next_cursor === 'string' && /^[A-Za-z0-9_-]{1,2048}$/.test(v.next_cursor));
  const seen = new Set<string>();
  for (const row of v.work) {
    exact(row, ['job_id', 'kind', 'state', 'disposition', 'reason_code', 'dependencies'], ['new_job_id']);
    requireValue(jobId(row.job_id) && !seen.has(row.job_id) && Object.hasOwn(runtimeJobLabels, row.kind) && states.includes(row.state) && updateDispositions.includes(row.disposition) && reasons.includes(row.reason_code)); seen.add(row.job_id);
    if (row.new_job_id !== undefined) requireValue(jobId(row.new_job_id) && row.new_job_id !== row.job_id);
    requireValue(Array.isArray(row.dependencies) && row.dependencies.length <= 256);
    for (const dep of row.dependencies) {
      exact(dep, ['kind', 'id'], ['profile']); requireValue(['job', 'evidence', 'original', 'stage'].includes(dep.kind) && (dep.kind === 'job' ? jobId(dep.id) : id(dep.id)));
      requireValue(dep.kind === 'original' ? ['axiom-evidence-v1', 'axiom-original-stream-v1'].includes(dep.profile || '') : dep.profile === undefined);
    }
  }
  return v;
}
export function validateReplacement(value: unknown, update: string, oldJob: string) {
  exact(value, ['update_id', 'old_job_id', 'new_job_id', 'state']);
  requireValue(value.update_id === update && value.old_job_id === oldJob && jobId(value.new_job_id) && value.new_job_id !== oldJob && states.includes(value.state));
  return value as { update_id: string; old_job_id: string; new_job_id: string; state: string };
}
