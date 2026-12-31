import type { ControlResponse, RepositoriesResponse, RepositoryResponse, SessionResponse } from './types.ts';

export class ApiError extends Error {
  readonly status: number | null;
  constructor(message: string, status: number | null = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

const object = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value);
const text = (value: unknown): value is string => typeof value === 'string';

export function parseSession(value: unknown): SessionResponse {
  const invalidSession = () => new ApiError('Der Anmeldestatus konnte nicht sicher gelesen werden. Es werden keine Repository-Daten angezeigt.');
  if (!object(value) || (value.runtime_enabled !== undefined && typeof value.runtime_enabled !== 'boolean') || (value.mode !== 'public' && value.mode !== 'oidc')) throw invalidSession();
  if (value.authenticated === false && value.user === null && value.csrf_token === null && value.expires_at === null) return value as SessionResponse;
  if (value.mode !== 'oidc' || value.authenticated !== true || !object(value.user)
    || !text(value.user.issuer) || !value.user.issuer || !text(value.user.subject) || !value.user.subject
    || !text(value.user.display_name) || !Array.isArray(value.user.roles) || !value.user.roles.every(text)
    || !text(value.csrf_token) || !value.csrf_token || !text(value.expires_at)
    || !Number.isFinite(Date.parse(value.expires_at))) throw invalidSession();
  return value as SessionResponse;
}

function validMeta(value: unknown): boolean {
  return object(value) && value.api_version === '1' && value.mode === 'public_snapshot'
    && value.read_only === true && value.live === false && text(value.loaded_at)
    && (value.source_revision === null || text(value.source_revision))
    && typeof value.source_revision_verified === 'boolean';
}

function validSource(value: unknown): boolean {
  return object(value) && text(value.path) && text(value.sha256)
    && (value.revision === null || text(value.revision)) && (value.url === null || text(value.url));
}

function validOfficial(value: unknown): boolean {
  return value === null || (object(value) && text(value.status) && text(value.pipeline_run_id)
    && text(value.commit_id) && text(value.generated_at) && validSource(value.source));
}

function validMeasured(value: unknown): boolean {
  if (value === null) return true;
  return object(value) && object(value.run) && text(value.run.id) && text(value.run.commit)
    && Number.isInteger(value.run.attempt) && text(value.run.updated_at)
    && text(value.reference_baseline) && text(value.profile) && text(value.enforcement)
    && object(value.summary) && validSource(value.source);
}

function validRepository(value: unknown): boolean {
  return object(value) && text(value.repository_id) && object(value.official_results)
    && validOfficial(value.official_results.devsecops) && validOfficial(value.official_results.architecture)
    && validMeasured(value.measured_l1);
}

function validControl(value: unknown): boolean {
  return object(value) && text(value.control_id) && text(value.title) && text(value.assessment)
    && text(value.observation) && text(value.remaining) && Array.isArray(value.evidence_refs)
    && value.evidence_refs.every(text) && Array.isArray(value.tools) && value.tools.every(text);
}

const invalid = () => new ApiError('Die Antwort entspricht nicht dem lesenden AXIOM-Datenvertrag. Es werden keine Ergebnisse daraus angezeigt.');

export function parseRepositories(value: unknown): RepositoriesResponse {
  if (!object(value) || !validMeta(value.meta) || !Array.isArray(value.repositories) || !value.repositories.every(validRepository)) throw invalid();
  return value as unknown as RepositoriesResponse;
}

export function parseRepository(value: unknown, expectedId: string): RepositoryResponse {
  if (!object(value) || !validMeta(value.meta) || !validRepository(value.repository)) throw invalid();
  const response = value as unknown as RepositoryResponse;
  if (response.repository.repository_id !== expectedId) throw invalid();
  if (response.repository.measured_l1 && (!Array.isArray(response.repository.measured_l1.controls)
    || !response.repository.measured_l1.controls.every(validControl))) throw invalid();
  return response;
}

export function parseControl(value: unknown, repositoryId: string, controlId: string): ControlResponse {
  if (!object(value) || !validMeta(value.meta) || value.repository_id !== repositoryId
    || !validMeasured(value.assessment) || value.assessment === null || !validControl(value.control)
    || !Array.isArray(value.evidence_sources)) throw invalid();
  const response = value as unknown as ControlResponse;
  if (response.control.control_id !== controlId || response.evidence_sources.some(source => !object(source)
    || !text(source.ref) || !text(source.sha256) || !text(source.artifact_id)
    || typeof source.bytes !== 'number' || !text(source.verification)
    || !response.control.evidence_refs.includes(source.ref))) throw invalid();
  if (response.assurance !== null && (!object(response.assurance) || response.assurance.control_id !== controlId)) throw invalid();
  if (response.assurance_source !== null && !validSource(response.assurance_source)) throw invalid();
  return response;
}

export function repositoryPath(repositoryId: string): string {
  const parts = repositoryId.split('/');
  if (parts.length !== 2 || parts.some(part => !part || part === '.' || part === '..')) throw new ApiError('Ungültige Repository-Referenz.');
  return `/api/v1/repositories/${parts.map(encodeURIComponent).join('/')}`;
}

async function requestResponse(path: string, signal?: AbortSignal, options?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(path, { ...options, signal, headers: { Accept: 'application/json', ...options?.headers }, credentials: 'same-origin', cache: 'no-store' });
  } catch (error) {
    if (error instanceof Error && error.name === 'AbortError') throw error;
    throw new ApiError('Die AXIOM-API ist nicht erreichbar. Verbindung und Dienst prüfen.');
  }
  if (!response.ok) {
    const messages: Record<number, string> = {
      401: 'Für diese Daten ist eine Anmeldung erforderlich.',
      403: 'Für diesen Prüfgegenstand liegt keine Zugriffsberechtigung vor.',
      404: 'Der angeforderte Prüfgegenstand ist nicht verfügbar oder für diese Sitzung nicht freigegeben.',
      503: 'Der gespeicherte Datenstand konnte nicht gültig bereitgestellt werden. Es wird kein Ergebnis daraus abgeleitet.',
    };
    throw new ApiError(messages[response.status] || `Die Daten konnten nicht geladen werden (HTTP ${response.status}).`, response.status);
  }
  return response;
}

async function request(path: string, signal?: AbortSignal): Promise<unknown> {
  const response = await requestResponse(path, signal);
  try { return await response.json(); } catch { throw invalid(); }
}

export const api = {
  async session(signal?: AbortSignal) { return parseSession(await request('/api/v1/auth/session', signal)); },
  async logout(csrfToken: string, signal?: AbortSignal) {
    const response = await requestResponse('/api/v1/auth/logout', signal, { method: 'POST', headers: { 'X-CSRF-Token': csrfToken } });
    if (response.status !== 204) throw new ApiError('Die Abmeldung wurde vom Dienst nicht bestätigt.');
  },
  async repositories(signal?: AbortSignal) { return parseRepositories(await request('/api/v1/repositories', signal)); },
  async repository(id: string, signal?: AbortSignal) { return parseRepository(await request(repositoryPath(id), signal), id); },
  async control(id: string, controlId: string, signal?: AbortSignal) {
    return parseControl(await request(`${repositoryPath(id)}/controls/${encodeURIComponent(controlId)}`, signal), id, controlId);
  },
};
