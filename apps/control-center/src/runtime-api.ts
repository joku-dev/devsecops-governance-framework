import type { RuntimeJob, RuntimeJobKind, RuntimeRepository, RuntimeSession } from './runtime-types.ts';
import { validateProposalReview } from './runtime-types.ts';

const root = '/api/runtime/v1';

export class RuntimeApiError extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string) {
    super(code); this.status = status; this.code = code;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(root + path, { ...options, credentials: 'same-origin', cache: 'no-store' });
  if (!response.ok) {
    let code = 'runtime_request_failed';
    try { const error = await response.json(); if (typeof error?.detail?.code === 'string') code = error.detail.code; } catch { /* No server body is surfaced. */ }
    throw new RuntimeApiError(response.status, code);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

function mutation(csrf: string, body?: unknown, idempotencyKey?: string): RequestInit {
  return { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-AXIOM-CSRF': csrf,
    ...(idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : {}) },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }) };
}

export const runtimeApi = {
  stageOriginal: (repository: string, file: File, csrf: string, key: string) => request<{ staged_facts: Record<string, unknown> }>(`/repositories/${encodeURIComponent(repository)}/originals/stages`, {
    method: 'POST', headers: { 'Content-Type': 'application/octet-stream', 'X-AXIOM-CSRF': csrf, 'Idempotency-Key': key }, body: file,
  }),
  recoverOriginals: (repository: string, csrf: string, key: string) => request<{ staged_inputs: Record<string, unknown>[] }>(`/repositories/${encodeURIComponent(repository)}/originals/stages/recover`, mutation(csrf, { idempotency_key: key })),
  session: () => request<RuntimeSession>('/session'),
  repositories: () => request<{ repositories: RuntimeRepository[] }>('/repositories'),
  jobs: (repository: string) => request<{ jobs: RuntimeJob[] }>(`/repositories/${encodeURIComponent(repository)}/jobs`),
  evidence: (repository: string) => request<{ evidence: Record<string, unknown>[] }>(`/repositories/${encodeURIComponent(repository)}/evidence`),
  events: (job: string) => request<{ events: Record<string, unknown>[] }>(`/jobs/${encodeURIComponent(job)}/events`),
  proposalReview: async (job: RuntimeJob, signal?: AbortSignal) => validateProposalReview(await request<unknown>(`/jobs/${encodeURIComponent(job.id)}/proposal-review`, { signal }), job),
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
