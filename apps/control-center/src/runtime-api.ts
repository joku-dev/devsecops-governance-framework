import { validateLifecycle, type LifecycleSelection } from './lifecycle.ts';
import { validateMeasuredCase, type ScanSelection } from './measured-case.ts';
import { validateUpdatePage, validateUpdateStatus, validateReplacement } from './package-update-types.ts';
import type { UpdateSelection } from './package-update-types.ts';
import { validateNativeManualHistory } from './native-manual-result-types.ts';
import { nativeManualDomainProfile, validateNativeManualDomainHistory } from './native-manual-domain-result-types.ts';
import { nativeManualMeasuredProfile, nativeManualMeasuredHistoryBytes, validateNativeManualMeasuredHistory } from './native-manual-measured-result-types.ts';
import { validateProposalReferencePage, validateProposalReferenceJob } from './proposal-reference-types.ts';
import type { ProposalReference } from './proposal-reference-types.ts';
import { validateSourceCase } from './source-case-types.ts';
import { validateGitHubReviews } from './github-review-types.ts';
import type { RuntimeJob, RuntimeJobKind, RuntimeRepository, RuntimeSession, RuntimeReportArtifact } from './runtime-types.ts';
import { validateNativeResult, validateProposalReview, validateAssuranceContracts, validateAssuranceReferencePage, validateAssuranceReference, validateAssuranceMemberPage, validateNativeManualJoinedHistory, joinedManualProfile } from './runtime-types.ts';
import type { AssuranceReferenceKind } from './runtime-types.ts';

const root = '/api/runtime/v1';

export class RuntimeApiError extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string) {
    super(code); this.status = status; this.code = code;
  }
}

async function failedResponse(response: Response): Promise<never> {
  let code = 'runtime_request_failed';
  try { const error = await response.json(); if (typeof error?.detail?.code === 'string') code = error.detail.code; } catch { /* No server body is surfaced. */ }
  throw new RuntimeApiError(response.status, code);
}

async function reportArtifact(job: string, name: RuntimeReportArtifact): Promise<Blob> {
  if (name !== 'assessment.json' && name !== 'report.md') throw new RuntimeApiError(400, 'report_artifact_name_invalid');
  const response = await fetch(root + `/jobs/${encodeURIComponent(job)}/artifacts/${name}`, { credentials: 'same-origin', cache: 'no-store' });
  if (!response.ok) await failedResponse(response);
  const expectedType = name === 'assessment.json' ? 'application/json' : 'text/plain';
  const maximum = (name === 'assessment.json' ? 17 : 32) * 1024 * 1024;
  const contentType = response.headers.get('Content-Type')?.split(';', 1)[0].trim().toLowerCase();
  const declared = response.headers.get('Content-Length');
  if (contentType !== expectedType || !response.body || (declared !== null && !/^[0-9]+$/.test(declared))) {
    throw new RuntimeApiError(502, 'report_artifact_response_invalid');
  }
  if (declared !== null && Number(declared) > maximum) {
    await response.body.cancel();
    throw new RuntimeApiError(413, 'report_artifact_too_large');
  }
  const reader = response.body.getReader(); const chunks: BlobPart[] = []; let size = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > maximum) { await reader.cancel(); throw new RuntimeApiError(413, 'report_artifact_too_large'); }
      chunks.push(value.slice().buffer);
    }
  } finally { reader.releaseLock(); }
  if (!size || (declared !== null && Number(declared) !== size)) throw new RuntimeApiError(502, 'report_artifact_response_invalid');
  return new Blob(chunks, { type: expectedType });
}

async function nativeResult(job: RuntimeJob, signal?: AbortSignal) {
  const response = await fetch(root + `/jobs/${encodeURIComponent(job.id)}/native-result`, {
    signal, credentials: 'same-origin', cache: 'no-store',
  });
  if (!response.ok) await failedResponse(response);
  const maximum = 140 * 1024;
  const declared = response.headers.get('Content-Length');
  if (response.headers.get('Content-Type')?.split(';', 1)[0].trim().toLowerCase() !== 'application/json'
      || !response.body || (declared !== null && !/^[0-9]+$/.test(declared))) {
    await response.body?.cancel(); throw new RuntimeApiError(502, 'native_result_response_invalid');
  }
  if (declared !== null && Number(declared) > maximum) {
    await response.body.cancel(); throw new RuntimeApiError(413, 'native_result_too_large');
  }
  const reader = response.body.getReader(); const chunks: Uint8Array[] = []; let size = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > maximum) { await reader.cancel(); throw new RuntimeApiError(413, 'native_result_too_large'); }
      chunks.push(value);
    }
  } finally { reader.releaseLock(); }
  if (!size || (declared !== null && Number(declared) !== size)) throw new RuntimeApiError(502, 'native_result_response_invalid');
  const raw = new Uint8Array(size); let offset = 0;
  for (const chunk of chunks) { raw.set(chunk, offset); offset += chunk.byteLength; }
  let value: unknown;
  try { value = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(raw)); }
  catch { throw new RuntimeApiError(502, 'native_result_response_invalid'); }
  return validateNativeResult(value, job);
}

async function sourceCase(job: RuntimeJob, signal?: AbortSignal) {
  const response = await fetch(root + `/jobs/${encodeURIComponent(job.id)}/source-case`, {
    signal, credentials: 'same-origin', cache: 'no-store',
  });
  if (!response.ok) await failedResponse(response);
  const maximum = 1024 * 1024;
  const declared = response.headers.get('Content-Length');
  if (response.headers.get('Content-Type')?.split(';', 1)[0].trim().toLowerCase() !== 'application/json'
      || !response.body || (declared !== null && !/^[0-9]+$/.test(declared))) {
    await response.body?.cancel(); throw new RuntimeApiError(502, 'source_case_response_invalid');
  }
  if (declared !== null && Number(declared) > maximum) {
    await response.body.cancel(); throw new RuntimeApiError(413, 'source_case_too_large');
  }
  const reader = response.body.getReader(); const chunks: Uint8Array[] = []; let size = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > maximum) { await reader.cancel(); throw new RuntimeApiError(413, 'source_case_too_large'); }
      chunks.push(value);
    }
  } finally { reader.releaseLock(); }
  if (!size || (declared !== null && Number(declared) !== size)) throw new RuntimeApiError(502, 'source_case_response_invalid');
  const raw = new Uint8Array(size); let offset = 0;
  for (const chunk of chunks) { raw.set(chunk, offset); offset += chunk.byteLength; }
  let value: unknown;
  try { value = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(raw)); }
  catch { throw new RuntimeApiError(502, 'source_case_response_invalid'); }
  return validateSourceCase(value, job);
}

async function proposalReview(job: RuntimeJob, signal?: AbortSignal) {
  const response = await fetch(root + `/jobs/${encodeURIComponent(job.id)}/proposal-review`, {
    signal, credentials: 'same-origin', cache: 'no-store',
  });
  if (!response.ok) await failedResponse(response);
  const maximum = 5 * 1024 * 1024, declared = response.headers.get('Content-Length');
  // Preserve legacy JSON responses without a media-type header; bound actual bytes independently.
  if (!response.body || declared !== null && !/^[0-9]+$/.test(declared)) {
    await response.body?.cancel(); throw new RuntimeApiError(502, 'proposal_review_response_invalid');
  }
  if (declared !== null && Number(declared) > maximum) {
    await response.body.cancel(); throw new RuntimeApiError(413, 'proposal_review_response_too_large');
  }
  const reader = response.body.getReader(), chunks: Uint8Array[] = []; let size = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read(); if (done) break;
      size += value.byteLength;
      if (size > maximum) { await reader.cancel(); throw new RuntimeApiError(413, 'proposal_review_response_too_large'); }
      chunks.push(value);
    }
  } finally { reader.releaseLock(); }
  if (!size || declared !== null && Number(declared) !== size) throw new RuntimeApiError(502, 'proposal_review_response_invalid');
  const raw = new Uint8Array(size); let offset = 0;
  for (const chunk of chunks) { raw.set(chunk, offset); offset += chunk.byteLength; }
  let value: unknown;
  try { value = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(raw)); }
  catch { throw new RuntimeApiError(502, 'proposal_review_response_invalid'); }
  return validateProposalReview(value, job);
}

async function referenceJson(path: string, maximum: number, signal?: AbortSignal): Promise<unknown> {
  const response = await fetch(root + path, { signal, credentials: 'same-origin', cache: 'no-store' });
  if (!response.ok) await failedResponse(response);
  const declared = response.headers.get('Content-Length');
  if (!response.body || response.headers.get('Content-Type')?.split(';', 1)[0].trim().toLowerCase() !== 'application/json'
      || declared !== null && !/^[0-9]+$/.test(declared)) {
    await response.body?.cancel(); throw new RuntimeApiError(502, 'proposal_reference_response_invalid');
  }
  if (declared !== null && Number(declared) > maximum) {
    await response.body.cancel(); throw new RuntimeApiError(413, 'proposal_reference_response_too_large');
  }
  const reader = response.body.getReader(), chunks: Uint8Array[] = []; let size = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read(); if (done) break;
      size += value.byteLength;
      if (size > maximum) { await reader.cancel(); throw new RuntimeApiError(413, 'proposal_reference_response_too_large'); }
      chunks.push(value);
    }
  } finally { reader.releaseLock(); }
  if (!size || declared !== null && Number(declared) !== size) throw new RuntimeApiError(502, 'proposal_reference_response_invalid');
  const raw = new Uint8Array(size); let offset = 0;
  for (const chunk of chunks) { raw.set(chunk, offset); offset += chunk.byteLength; }
  try { return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(raw)); }
  catch { throw new RuntimeApiError(502, 'proposal_reference_response_invalid'); }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(root + path, { ...options, credentials: 'same-origin', cache: 'no-store' });
  if (!response.ok) await failedResponse(response);
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

function mutation(csrf: string, body?: unknown, idempotencyKey?: string): RequestInit {
  return { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-AXIOM-CSRF': csrf,
    ...(idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : {}) },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }) };
}

export const runtimeApi = {
  lifecycle: async (target: LifecycleSelection, signal?: AbortSignal) => validateLifecycle(
    await referenceJson(`/repositories/${encodeURIComponent(target.repository)}/evidence/${encodeURIComponent(target.id)}/lifecycle`,
      64 * 1024, signal), target),
  lineageReceipt: (repository: string, reference: string, signal?: AbortSignal) =>
    referenceJson(`/repositories/${encodeURIComponent(repository)}/evidence/${encodeURIComponent(reference)}`, 128 * 1024, signal),
  githubReviews: async (repository: string, signal?: AbortSignal) => validateGitHubReviews(
    await referenceJson(`/repositories/${encodeURIComponent(repository)}/github-reviews`, 16 * 1024, signal), repository),
  assuranceContracts: async (repository: string, signal?: AbortSignal) => validateAssuranceContracts(await referenceJson(`/repositories/${encodeURIComponent(repository)}/assurance-contracts`, 128 * 1024, signal), repository),
  assuranceReferences: async (repository: string, kind: AssuranceReferenceKind, cursor: string | null = null, signal?: AbortSignal) => {
    const query = new URLSearchParams({ kind, limit: '20' }); if (cursor !== null) query.set('cursor', cursor);
    return validateAssuranceReferencePage(await referenceJson(`/repositories/${encodeURIComponent(repository)}/assurance-references?${query}`, 128 * 1024, signal), repository, kind);
  },
  assuranceReference: async (repository: string, jobId: string, kind: AssuranceReferenceKind, signal?: AbortSignal) => validateAssuranceReference(await referenceJson(`/repositories/${encodeURIComponent(repository)}/assurance-references/${encodeURIComponent(jobId)}?kind=${encodeURIComponent(kind)}`, 128 * 1024, signal), repository, kind),
  assuranceMembers: async (repository: string, jobId: string, cursor: string | null = null, signal?: AbortSignal) => {
    const query = new URLSearchParams({ limit: '20' }); if (cursor !== null) query.set('cursor', cursor);
    return validateAssuranceMemberPage(await referenceJson(`/repositories/${encodeURIComponent(repository)}/assurance-references/${encodeURIComponent(jobId)}/members?${query}`, 128 * 1024, signal), repository, jobId);
  },
  nativeManualJoinedResults: async (repository: string, cursor: string | null = null, signal?: AbortSignal) => {
    const query = new URLSearchParams({ limit: '20', profile: joinedManualProfile }); if (cursor !== null) query.set('cursor', cursor);
    return validateNativeManualJoinedHistory(await referenceJson(`/repositories/${encodeURIComponent(repository)}/native-manual-results?${query}`, 5 * 1024 * 1024, signal), repository);
  },
  packageUpdateStatus: async (cursor: string | null = null, updateId?: string, signal?: AbortSignal) => {
    const query = new URLSearchParams({ limit: '20' });
    if (cursor !== null) query.set('cursor', cursor);
    if (updateId) query.set('update_id', updateId);
    return validateUpdatePage(await referenceJson('/package-updates?' + query, 256 * 1024, signal));
  },
  packageUpdateAdmit: async (update: string, csrf: string, signal?: AbortSignal) => validateUpdateStatus(
    await request<unknown>('/package-updates/' + encodeURIComponent(update) + '/admit', { ...mutation(csrf, {}), signal })),
  packageUpdateReprepare: async (update: string, oldJob: string, key: string, csrf: string, selection?: UpdateSelection[], signal?: AbortSignal) => validateReplacement(
    await request<unknown>('/package-updates/' + encodeURIComponent(update) + '/reprepare', { ...mutation(csrf, { old_job_id: oldJob, ...(selection ? { selection } : {}) }, key), signal }), update, oldJob),
  nativeManualDomainResults: async (repository: string, cursor: string | null = null, signal?: AbortSignal) => {
    const query = '?limit=20&profile=' + encodeURIComponent(nativeManualDomainProfile) + (cursor === null ? '' : '&cursor=' + encodeURIComponent(cursor));
    return validateNativeManualDomainHistory(await referenceJson('/repositories/' + encodeURIComponent(repository) + '/native-manual-results' + query, 128 * 1024, signal), repository);
  },
  nativeManualMeasuredResults: async (repository: string, cursor: string | null = null, signal?: AbortSignal) => {
    const query = '?limit=20&profile=' + encodeURIComponent(nativeManualMeasuredProfile) + (cursor === null ? '' : '&cursor=' + encodeURIComponent(cursor));
    return validateNativeManualMeasuredHistory(await referenceJson('/repositories/' + encodeURIComponent(repository) + '/native-manual-results' + query, nativeManualMeasuredHistoryBytes, signal), repository);
  },
  nativeManualResults: async (repository: string, cursor: string | null = null, signal?: AbortSignal) => {
    const query = '?limit=20' + (cursor === null ? '' : '&cursor=' + encodeURIComponent(cursor));
    return validateNativeManualHistory(await referenceJson(`/repositories/${encodeURIComponent(repository)}/native-manual-results` + query, 128 * 1024, signal), repository);
  },
  reportArtifact,
  nativeResult,
  sourceCase,
  measuredCase: async (target: ScanSelection, signal?: AbortSignal) => validateMeasuredCase(
    await referenceJson(`/jobs/${encodeURIComponent(target.job)}/measured-case`, 4096, signal), target),
  proposalReferences: async (repository: string, cursor: string | null = null, signal?: AbortSignal) => {
    const query = '?limit=20' + (cursor === null ? '' : '&cursor=' + encodeURIComponent(cursor));
    return validateProposalReferencePage(await referenceJson(`/repositories/${encodeURIComponent(repository)}/proposal-references` + query, 128 * 1024, signal), repository);
  },
  proposalReferenceJob: async (ref: ProposalReference, signal?: AbortSignal) => validateProposalReferenceJob(
    await referenceJson(`/jobs/${encodeURIComponent(ref.job_id)}`, 17 * 1024 * 1024, signal), ref),
  stageOriginal: (repository: string, file: File, csrf: string, key: string) => request<{ staged_facts: Record<string, unknown> }>(`/repositories/${encodeURIComponent(repository)}/originals/stages`, {
    method: 'POST', headers: { 'Content-Type': 'application/octet-stream', 'X-AXIOM-CSRF': csrf, 'Idempotency-Key': key }, body: file,
  }),
  recoverOriginals: (repository: string, csrf: string, key: string) => request<{ staged_inputs: Record<string, unknown>[] }>(`/repositories/${encodeURIComponent(repository)}/originals/stages/recover`, mutation(csrf, { idempotency_key: key })),
  session: () => request<RuntimeSession>('/session'),
  repositories: () => request<{ repositories: RuntimeRepository[] }>('/repositories'),
  jobs: (repository: string) => request<{ jobs: RuntimeJob[] }>(`/repositories/${encodeURIComponent(repository)}/jobs`),
  evidence: (repository: string) => request<{ evidence: Record<string, unknown>[] }>(`/repositories/${encodeURIComponent(repository)}/evidence`),
  events: (job: string) => request<{ events: Record<string, unknown>[] }>(`/jobs/${encodeURIComponent(job)}/events`),
  proposalReview,
  submit: (kind: RuntimeJobKind, repository_id: string, payload: Record<string, unknown>, csrf: string, key: string) => request<{ job: RuntimeJob }>('/jobs', mutation(csrf, { kind, repository_id, payload }, key)),
  cancel: (job: string, csrf: string) => request<{ job: RuntimeJob }>(`/jobs/${encodeURIComponent(job)}/cancel`, mutation(csrf)),
  approve: (job: string, plan_digest: string, csrf: string) => request<{ job: RuntimeJob }>(`/jobs/${encodeURIComponent(job)}/approve`, mutation(csrf, { plan_digest })),
  revoke: (job: string, csrf: string) => request<{ job: RuntimeJob }>(`/jobs/${encodeURIComponent(job)}/revoke`, mutation(csrf)),
  logout: (csrf: string) => request<void>('/auth/logout', mutation(csrf)),
};

export async function fileBase64(file: File): Promise<string> {
  if (file.size > 16 * 1024 * 1024) throw new Error('Die Datei überschreitet die Grenze von 16 MiB.');
  const bytes = new Uint8Array(await file.arrayBuffer());
  let binary = '';
  for (let offset = 0; offset < bytes.length; offset += 16384) binary += String.fromCharCode(...bytes.subarray(offset, offset + 16384));
  return btoa(binary);
}
