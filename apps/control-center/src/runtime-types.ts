export type RuntimeSession = {
  subject: string;
  service_identity: boolean;
  csrf: string;
  repository_roles: Record<string, string[]>;
};

export type RuntimeRepository = {
  id?: string;
  repository_id?: string;
  provider?: string;
  instance?: string;
  native_id?: string;
  path?: string;
  display_name?: string;
};

export type RuntimeJob = {
  id: string;
  repository_id: string;
  kind: string;
  state: string;
  actor: string;
  plan_digest: string;
  created_at: string;
  updated_at: string;
  result: Record<string, unknown> | null;
  error: string | null;
  cancellation_requested: boolean;
  recovery?: { state: 'blocked' | 'held'; reason: string; checkpoint_id: string };
};

export const nativeReportProfile = 'ha-cpswms-l1-native-report-v1';
export const domainReportProfile = 'governance-domain-native-report-v1';
export type RuntimeReportArtifact = 'assessment.json' | 'report.md';

export function hasNativeReport(job: RuntimeJob): boolean {
  const value = job.result?.native_export;
  return job.kind === 'prepare_proposal' && job.state === 'succeeded'
    && !!value && typeof value === 'object' && !Array.isArray(value)
    && ((value as Record<string, unknown>).profile === nativeReportProfile
      || (value as Record<string, unknown>).profile === domainReportProfile);
}

export type RuntimeJobKind = 'capture_assurance_history' | 'verify_assurance_proof' | 'intake_native_result' | 'intake_source' | 'intake_evidence' | 'evaluate' | 'prepare_proposal' | 'apply_proposal' | 'inspect_ci' | 'catalog_ci' | 'collect_ci' | 'assess_evidence' | 'compare_sources' | 'record_source_review' | 'verify_evidence' | 'import_original' | 'capture_ci_facts' | 'capture_scm_source' | 'collect_ci_originals' | 'assess_measured' | 'assess_consolidated';

export type ProposalReviewV1 = {
  version: 1;
  job_id: string;
  repository_id: string;
  proposal_job_id: string;
  approval_plan_digest: string;
  provider_plan_digest: string;
  title: string;
  description: string;
  base_revision: string;
  source_branch: string;
  source_revision: string | null;
  target_branch: string;
  target_revision: string;
  revision_observation: 'prepared_snapshot';
  provider_refreshed: false;
  approval_allowed: boolean;
  files: { path: string; sha512: string; size_bytes: number; content_utf8: string; diff: string }[];
};

export type ProposalReviewV2 = Omit<ProposalReviewV1, 'version'> & { version: 2; profile: 'axiom-native-joined-report-plan-v1'; native_origin_digest: string };
export type ProposalReview = ProposalReviewV1 | ProposalReviewV2;

function validateProposalReviewV1(input: unknown, job: RuntimeJob): ProposalReviewV1 {
  const invalid = () => { throw new Error('Der Änderungsplan ist nicht vollständig an diesen Auftrag gebunden. Eine Freigabe ist nicht möglich.'); };
  if (!input || typeof input !== 'object' || Array.isArray(input)) return invalid();
  const value = input as Record<string, unknown>;
  const digest = (entry: unknown): entry is string => typeof entry === 'string' && /^[a-f0-9]{128}$/.test(entry);
  const revision = (entry: unknown): entry is string => typeof entry === 'string' && /^(?:[a-f0-9]{40}|[a-f0-9]{64})$/.test(entry);
  if (value.version !== 1 || job.kind !== 'apply_proposal' || value.job_id !== job.id
      || value.repository_id !== job.repository_id || value.approval_plan_digest !== job.plan_digest
      || !digest(value.approval_plan_digest) || !digest(value.provider_plan_digest)
      || typeof value.proposal_job_id !== 'string' || typeof value.title !== 'string' || typeof value.description !== 'string'
      || !revision(value.base_revision) || value.target_revision !== value.base_revision
      || value.source_revision !== null || typeof value.source_branch !== 'string' || !value.source_branch
      || typeof value.target_branch !== 'string' || !value.target_branch
      || value.revision_observation !== 'prepared_snapshot' || value.provider_refreshed !== false
      || typeof value.approval_allowed !== 'boolean'
      || !Array.isArray(value.files) || !value.files.length || value.files.length > 8) return invalid();
  const paths = new Set<string>();
  for (const file of value.files) {
    if (!file || typeof file !== 'object' || Array.isArray(file)) return invalid();
    const row = file as Record<string, unknown>;
    if (typeof row.path !== 'string' || !row.path || paths.has(row.path) || !digest(row.sha512)
        || typeof row.size_bytes !== 'number' || !Number.isInteger(row.size_bytes) || row.size_bytes < 0 || row.size_bytes > 128 * 1024
        || typeof row.content_utf8 !== 'string' || typeof row.diff !== 'string'
        || new TextEncoder().encode(row.content_utf8).byteLength !== row.size_bytes) return invalid();
    paths.add(row.path);
  }
  return value as unknown as ProposalReviewV1;
}

/** Form/budget validation only. The server authenticates the sealed parent and native origin. */
export function validateProposalReview(input: unknown, job: RuntimeJob): ProposalReview {
  const invalid = (): never => { throw new Error('Der Änderungsplan ist nicht vollständig an diesen Auftrag gebunden. Eine Freigabe ist nicht möglich.'); };
  if (!input || typeof input !== 'object' || Array.isArray(input)) return invalid();
  const value = input as Record<string, unknown>;
  if (value.version === 1) return validateProposalReviewV1(input, job);
  const keys = ['version', 'profile', 'native_origin_digest', 'job_id', 'repository_id', 'proposal_job_id', 'approval_plan_digest', 'provider_plan_digest', 'title', 'description', 'base_revision', 'source_branch', 'source_revision', 'target_branch', 'target_revision', 'revision_observation', 'provider_refreshed', 'approval_allowed', 'files'];
  const exact = (row: Record<string, unknown>, fields: string[]) => Object.keys(row).length === fields.length && fields.every(key => Object.hasOwn(row, key));
  const digest = (entry: unknown): entry is string => typeof entry === 'string' && /^[a-f0-9]{128}$/.test(entry);
  const revision = (entry: unknown): entry is string => typeof entry === 'string' && /^(?:[a-f0-9]{40}|[a-f0-9]{64})$/.test(entry);
  if (!exact(value, keys) || value.version !== 2 || value.profile !== 'axiom-native-joined-report-plan-v1'
      || !digest(value.native_origin_digest) || job.kind !== 'apply_proposal' || value.job_id !== job.id
      || value.repository_id !== job.repository_id || value.approval_plan_digest !== job.plan_digest
      || !digest(value.approval_plan_digest) || !digest(value.provider_plan_digest)
      || typeof value.proposal_job_id !== 'string' || !/^job_[a-f0-9]{32}$/.test(value.proposal_job_id)
      || typeof value.title !== 'string' || typeof value.description !== 'string'
      || !revision(value.base_revision) || value.target_revision !== value.base_revision
      || value.source_revision !== null || typeof value.source_branch !== 'string' || !value.source_branch
      || typeof value.target_branch !== 'string' || !value.target_branch
      || value.revision_observation !== 'prepared_snapshot' || value.provider_refreshed !== false
      || typeof value.approval_allowed !== 'boolean' || !Array.isArray(value.files) || value.files.length !== 2) return invalid();
  const paths = new Set<string>(); let total = 0;
  const files: ProposalReviewV2['files'] = value.files.map(file => {
    if (!file || typeof file !== 'object' || Array.isArray(file)) return invalid();
    const row = file as Record<string, unknown>;
    if (!exact(row, ['path', 'sha512', 'size_bytes', 'content_utf8', 'diff'])
        || typeof row.path !== 'string' || !row.path || paths.has(row.path) || !digest(row.sha512)
        || typeof row.size_bytes !== 'number' || !Number.isInteger(row.size_bytes) || row.size_bytes < 0 || row.size_bytes > 512 * 1024
        || typeof row.content_utf8 !== 'string' || typeof row.diff !== 'string'
        || new TextEncoder().encode(row.content_utf8).byteLength !== row.size_bytes) return invalid();
    paths.add(row.path); total += row.size_bytes;
    return { path: row.path, sha512: row.sha512, size_bytes: row.size_bytes, content_utf8: row.content_utf8, diff: row.diff };
  });
  if (total > 2 * 1024 * 1024) return invalid();
  return { version: 2, profile: value.profile, native_origin_digest: value.native_origin_digest,
    job_id: job.id, repository_id: job.repository_id, proposal_job_id: value.proposal_job_id,
    approval_plan_digest: value.approval_plan_digest, provider_plan_digest: value.provider_plan_digest,
    title: value.title, description: value.description, base_revision: value.base_revision,
    source_branch: value.source_branch, source_revision: null, target_branch: value.target_branch,
    target_revision: value.target_revision, revision_observation: 'prepared_snapshot', provider_refreshed: false,
    approval_allowed: value.approval_allowed, files };
}

export function recoveryStateLabel(value: unknown): string | null {
  if (!value) return null;
  if (typeof value !== 'object' || Array.isArray(value)) return 'Wiederaufnahmestatus ungeklärt';
  const reason = (value as Record<string, unknown>).reason;
  const labels: Record<string, string> = {
    recovery_resume_required: 'Ausführung bis zur kontrollierten Wiederaufnahme gesperrt',
    recovery_source_retired: 'Diese Installation wurde stillgelegt',
    recovery_fresh_review_required: 'Erneute unabhängige Freigabe erforderlich',
    recovery_human_decision_required: 'Neue getrennte Entscheidung erforderlich',
    recovery_uncertain_outcome: 'Ungeklärte Wirkung; keine automatische Wiederholung',
    package_update_admission_required: 'Paketwechsel: Ausführung bis zur kontrollierten Zulassung gesperrt',
    package_update_reprepare_required: 'Paketwechsel: neue Vorbereitung erforderlich',
  };
  return typeof reason === 'string' && Object.hasOwn(labels, reason) ? labels[reason] : 'Wiederaufnahmestatus ungeklärt';
}

export function canReviewRecoveredJob(job: RuntimeJob): boolean {
  if (!job.recovery) return true;
  return job.recovery.state === 'held' && job.recovery.reason === 'recovery_fresh_review_required';
}

export const runtimeJobLabels: Record<RuntimeJobKind, string> = {
  capture_assurance_history: 'Erhaltene Replay-Historie erfassen',
  verify_assurance_proof: 'Signatur- und Wiederverwendungsbeleg prüfen',
  import_original: 'Originaldatei aufnehmen',
  capture_ci_facts: 'CI-Lauffakten bewahren',
  capture_scm_source: 'Repository-Original aufnehmen',
  collect_ci_originals: 'Großes CI-Artefakt aufnehmen',
  assess_measured: 'Vollständige L1-Messbewertung',
  assess_consolidated: 'L1-Bewertung mit Staging-Belegen',
  verify_evidence: 'Scanner-Nachweis prüfen',
  compare_sources: 'Quellversionen vergleichen',
  record_source_review: 'Quellenreview dokumentieren',
  intake_source: 'Governance-Quelle aufnehmen',
  intake_evidence: 'Evidenz aufnehmen',
  intake_native_result: 'L1-Bewertungsbericht dauerhaft aufnehmen',
  evaluate: 'Pipeline-L1-Gates bewerten',
  prepare_proposal: 'Maßnahme vorschlagen',
  apply_proposal: 'Freigegebene Maßnahme beauftragen',
  inspect_ci: 'CI-Lauf prüfen',
  catalog_ci: 'CI-Jobs und Artefakte anzeigen',
  collect_ci: 'CI-Artefakt aufnehmen',
  assess_evidence: 'Fachmodell bewerten',
};

export function repositoryIdentity(repository: RuntimeRepository): string {
  return repository.id || repository.repository_id || '';
}

export function jobStateLabel(state: string): string {
  const states: Record<string, string> = {
    queued: 'Wartend', awaiting_approval: 'Freigabe erforderlich', running: 'In Ausführung',
    succeeded: 'Ausführung abgeschlossen', failed: 'Ausführung fehlgeschlagen',
    cancellation_requested: 'Abbruch angefordert', cancelled: 'Abbruch bestätigt',
    outcome_unknown: 'Ausgang ungewiss — Prüfung erforderlich',
  };
  return states[state] || state;
}


export type NativeResultProjection = {
  export_profile: string;
  export_id: string;
  parent_result_digest: string;
  repository: { provider: string; instance: string; native_id: string; path: string };
  source_profile: string;
  domain?: 'devsecops' | 'architecture';
  revision?: string;
  context_authority: string;
  source_evidence_trust?: string;
  recorded_context?: { id: string; attempt: number; commit: string; branch: string; event: string };
  recorded_assessed_at?: string;
  controls?: { control_id: string; status: string }[];
  gates?: { id: string; status: string; finding_count: number; remediation_ids: string[] }[];
  advice?: { severity: string; evidence_type: string; coarse_type: string }[];
  requirements?: { requirement_id: string; status: string }[];
  technical?: { control_id: string; assessment: string }[];
  assurance?: { control_id: string; assessment: string; recorded_effective_level: string;
    content_integrity: string; provenance: string; replay: string; custody: string; attestation: string }[];
};

export type NativeResultCandidate = {
  schema_version: 1;
  profile: 'axiom-native-result-view-v1';
  classification: 'recorded_native_candidate';
  repository_id: string;
  report_job_id: string;
  parent_job_id: string;
  report_recorded_at: string;
  report_result_digest: string;
  projection_sha512: string;
  recorded_projection: NativeResultProjection;
  verification_scope: 'retained_parent_and_report_bytes';
  replay_admission: 'not_performed';
  history_completeness: 'not_established';
  official_latest: false;
  governance_acceptance: false;
  blocking_authorized: false;
  freshness_renewed: false;
};

export function nativeCanonicalJson(value: unknown): string {
  const invalid = (): never => { throw new Error('Die gespeicherten Berichtsbytes sind nicht eindeutig gebunden.'); };
  const compare = (left: string, right: string) => {
    const a = Array.from(left), b = Array.from(right);
    for (let i = 0; i < Math.min(a.length, b.length); i++) {
      const difference = a[i].codePointAt(0)! - b[i].codePointAt(0)!;
      if (difference) return difference;
    }
    return a.length - b.length;
  };
  const ordered = (entry: unknown, depth = 0): unknown => {
    if (depth > 64) return invalid();
    if (entry === null || typeof entry === 'string' || typeof entry === 'boolean') return entry;
    if (typeof entry === 'number') return Number.isSafeInteger(entry) ? entry : invalid();
    if (Array.isArray(entry)) return entry.map(item => ordered(item, depth + 1));
    if (entry && typeof entry === 'object') return Object.fromEntries(Object.keys(entry).sort(compare)
      .map(key => [key, ordered((entry as Record<string, unknown>)[key], depth + 1)]));
    return invalid();
  };
  const raw = JSON.stringify(ordered(value));
  if (new TextEncoder().encode(raw).byteLength > 2 * 1024 * 1024) return invalid();
  return raw;
}

export async function nativeSha512(raw: Uint8Array<ArrayBuffer>): Promise<string> {
  const bytes = new Uint8Array(await crypto.subtle.digest('SHA-512', raw));
  return [...bytes].map(value => value.toString(16).padStart(2, '0')).join('');
}

export async function validateNativeResult(input: unknown, job: RuntimeJob): Promise<NativeResultCandidate> {
  const invalid = (): never => { throw new Error('Die Ergebnisansicht ist nicht vollständig an diesen Bericht gebunden.'); };
  const object = (entry: unknown): entry is Record<string, unknown> => !!entry && typeof entry === 'object' && !Array.isArray(entry);
  const hash = (entry: unknown): entry is string => typeof entry === 'string' && /^[a-f0-9]{128}$/.test(entry);
  const revision = (entry: unknown): entry is string => typeof entry === 'string' && /^(?:[a-f0-9]{40}|[a-f0-9]{64})$/.test(entry);
  if (!object(input) || input.version !== 1 || !Array.isArray(input.repositories) || input.repositories.length
      || !Array.isArray(input.native_result_candidates) || input.native_result_candidates.length !== 1) return invalid();
  const candidate = input.native_result_candidates[0];
  if (!object(candidate) || !hasNativeReport(job) || candidate.schema_version !== 1
      || candidate.profile !== 'axiom-native-result-view-v1' || candidate.classification !== 'recorded_native_candidate'
      || candidate.report_job_id !== job.id || candidate.repository_id !== job.repository_id
      || candidate.parent_job_id !== job.result?.evaluation_job_id || candidate.report_recorded_at !== job.updated_at
      || typeof candidate.parent_job_id !== 'string' || !/^job_[a-f0-9]{32}$/.test(candidate.parent_job_id)
      || typeof candidate.report_recorded_at !== 'string' || !Number.isFinite(Date.parse(candidate.report_recorded_at))
      || !hash(candidate.report_result_digest) || !hash(candidate.projection_sha512)
      || candidate.verification_scope !== 'retained_parent_and_report_bytes'
      || candidate.replay_admission !== 'not_performed' || candidate.history_completeness !== 'not_established'
      || ['official_latest', 'governance_acceptance', 'blocking_authorized', 'freshness_renewed'].some(key => candidate[key] !== false)
      || !object(candidate.recorded_projection)) return invalid();
  const value = candidate.recorded_projection;
  const manifest = job.result?.native_export;
  const repository = value.repository;
  if (!object(manifest) || value.export_profile !== manifest.profile || value.export_id !== manifest.export_id
      || !hash(value.export_id) || !hash(value.parent_result_digest)
      || value.parent_result_digest !== job.result?.parent_result_digest
      || !object(repository) || ['provider', 'instance', 'native_id', 'path'].some(key => typeof repository[key] !== 'string')
      || ['governance_acceptance', 'blocking_authorized', 'official_compliance_result', 'production_approval', 'risk_acceptance', 'producer_authority', 'freshness_renewed'].some(key => value[key] !== false)
      || typeof value.source_profile !== 'string') return invalid();
  // Bind the read DTO to the independently fetched, authenticated report job.
  // These v1 profiles store compact sorted UTF-8 JSON followed by one LF.
  const binding = manifest.binding, plan = job.result?.plan;
  if (!object(binding) || !object(binding.publication) || !object(binding.publication.repository)
      || !object(plan) || !Array.isArray(plan.files) || !Array.isArray(manifest.public_manifest)) return invalid();
  const recordedRepository = binding.publication.repository;
  if (['provider', 'instance', 'native_id'].some(key => repository[key] !== recordedRepository[key])) return invalid();
  const members = manifest.public_manifest.filter(row => object(row) && row.name === 'assessment.json');
  if (members.length !== 1 || !object(members[0])) return invalid();
  const member = members[0], commitment = member.content_digest;
  if (!object(commitment) || commitment.algorithm !== 'sha512' || !hash(commitment.value)
      || typeof member.path !== 'string' || !Number.isInteger(member.size_bytes)) return invalid();
  const files = plan.files.filter(row => object(row) && row.path === member.path);
  if (files.length !== 1 || !object(files[0])) return invalid();
  const file = files[0];
  if (typeof file.content_base64 !== 'string' || file.content_base64.length > 180 * 1024
      || file.sha512 !== commitment.value || candidate.projection_sha512 !== commitment.value
      || file.size !== member.size_bytes) return invalid();
  let raw: Uint8Array<ArrayBuffer>;
  try {
    const binary = atob(file.content_base64);
    if (btoa(binary) !== file.content_base64 || binary.length > 128 * 1024 || binary.length !== member.size_bytes) return invalid();
    raw = Uint8Array.from(binary, char => char.charCodeAt(0));
    if (new TextDecoder('utf-8', { fatal: true }).decode(raw) !== nativeCanonicalJson(value) + '\n') return invalid();
  } catch { return invalid(); }
  const [resultDigest, projectionDigest] = await Promise.all([
    nativeSha512(new TextEncoder().encode(nativeCanonicalJson(job.result))), nativeSha512(raw),
  ]);
  if (candidate.report_result_digest !== resultDigest || candidate.projection_sha512 !== projectionDigest) return invalid();
  const rows = (items: unknown, key: string, values: readonly string[], size: number): boolean => Array.isArray(items)
    && items.length === size && items.every(row => object(row) && typeof row[key] === 'string'
      && values.includes(String(row.status ?? row.assessment)))
    && new Set(items.map(row => row[key])).size === size;
  if (value.export_profile === domainReportProfile) {
    if (!revision(value.revision) || value.context_authority !== 'declared_input' || value.source_evidence_trust !== 'unverified'
        || !['released-l1', 'repository-model'].includes(String(value.source_profile))) return invalid();
    if (value.domain === 'devsecops') {
      if (!rows(value.controls, 'control_id', ['pass', 'fail', 'not_tested', 'not_applicable'], value.source_profile === 'released-l1' ? 16 : 46)) return invalid();
    } else if (value.domain === 'architecture') {
      if (!rows(value.gates, 'id', ['pass', 'findings'], 4)
          || !Array.isArray(value.gates) || value.gates.some(row => !object(row) || !Number.isInteger(row.finding_count)
            || !Array.isArray(row.remediation_ids) || row.remediation_ids.some((id: unknown) => typeof id !== 'string'))
          || !Array.isArray(value.advice) || value.advice.some(row => !object(row)
            || ['severity', 'evidence_type', 'coarse_type'].some(key => typeof row[key] !== 'string'))
          || !rows(value.requirements, 'requirement_id', ['not_individually_assessed'], value.source_profile === 'released-l1' ? 4 : 11)) return invalid();
    } else return invalid();
  } else if (value.export_profile === nativeReportProfile) {
    const context = value.recorded_context;
    if (value.context_authority !== 'recorded_assessment' || !object(context) || typeof context.id !== 'string'
        || !Number.isInteger(context.attempt) || !revision(context.commit) || context.branch !== 'main' || context.event !== 'push'
        || !rows(value.technical, 'control_id', ['measured', 'partial', 'findings', 'gap'], 16)
        || !rows(value.assurance, 'control_id', ['measured', 'partial', 'findings', 'gap'], 16)
        || !Array.isArray(value.assurance) || value.assurance.some(row => !object(row)
          || !['unverified', 'integrity_verified', 'provenance_verified', 'attested'].includes(String(row.recorded_effective_level))
          || ['content_integrity', 'provenance', 'replay', 'custody', 'attestation'].some(key => !['pass', 'fail', 'not_evaluated'].includes(String(row[key]))))) return invalid();
  } else return invalid();
  return candidate as unknown as NativeResultCandidate;
}

// Versioned assurance DTOs. Public projections never contain private history rows.
export const joinedStandaloneProfile = 'native-typed-assurance-joined-v2';
export const joinedMeasuredProfile = 'ha-cpswms-l1-measured-joined-v3';
export const joinedConsolidatedProfile = 'ha-cpswms-l1-staging-consolidated-joined-v2';
export const joinedReportProfile = 'axiom-native-joined-assurance-report-v1';
export const joinedManualProfile = 'native-manual-joined-assurance-intake-v1';
export const joinedManualHistoryProfile = 'axiom-native-manual-joined-assurance-history-v1';
export const assuranceReferenceKinds = ['capture_ci_facts', 'capture_scm_source', 'collect_ci', 'collect_ci_originals', 'verify_assurance_proof', 'capture_assurance_history', 'assess_measured', 'prepare_proposal'] as const;
export type AssuranceReferenceKind = typeof assuranceReferenceKinds[number];
export type AssuranceOriginalReference = { profile: 'axiom-evidence-v1' | 'axiom-original-stream-v1'; id: string };
export type AssuranceFamily = { kind: 'verify_evidence' | 'assess_measured' | 'assess_consolidated'; profile: string; scope: 'selected_measured' | 'container_verified' | null; original_roles: string[]; proof_roles: string[]; producer_context_roles: string[]; staging_roles: string[]; compose_role: 'compose' | null; report_export_profile: typeof joinedReportProfile; manual_intake_profile: typeof joinedManualProfile };
export type AssuranceContracts = { profile: 'axiom-native-assurance-contracts-v1'; repository_id: string; history_sources: { source_id: string; revision: string; source_profile: 'pinned-git-tree-v1' | 'admitted-package-manifest-v1' }[]; families: AssuranceFamily[]; proof_profiles: string[]; subject_kinds: string[]; services: string[]; limits: { role_selectors: 128; selector_bytes: 32768; reference_page: 20 } };
export type AssuranceReference = { job_id: string; repository_id: string; kind: AssuranceReferenceKind; state: 'succeeded'; created_at: string; profile: string | null; selector: Record<string, unknown> };
export type AssuranceReferencePage = { profile: 'axiom-native-assurance-reference-page-v1'; repository_id: string; entries: AssuranceReference[]; next_cursor: string | null };
export type AssuranceMemberPage = { profile: 'axiom-native-original-member-page-v1'; repository_id: string; capture_job_id: string; entries: { member: string; reference: AssuranceOriginalReference; content_digest: { algorithm: 'sha512'; value: string }; sha256: string | null; size_bytes: number | null }[]; next_cursor: string | null };
export type AssuranceLevel = 'unverified' | 'integrity_verified' | 'provenance_verified' | 'attested';
export type AssuranceCheck = { id: string; result: 'pass' | 'fail' | 'not_evaluated'; reason_code: string };
export type AssuranceTechnicalSummary = { id: string; rating: 'pass' | 'fail' | 'not_tested' | 'not_applicable' | 'measured' | 'partial' | 'findings' | 'gap' | 'present' | 'unknown' }[];
export type AssuranceHistoryReference = { profile: 'axiom-native-assurance-history-v1'; id: string; digest: string; sequence: number; recorded_at: string; whole_database_rollback_protected: false };
export const assuranceReplayReasons = [
  'Replay identity is incomplete and cannot be evaluated.',
  'The same run context was previously recorded with different subject digests.',
  'A subject digest was reused across an incompatible repository, commit, or artifact context.',
  'An identical replay key already exists; intake is idempotent.',
  'Digest reuse is confined to the same repository, commit, and artifact context.',
  'No prior replay key or incompatible digest reuse was found.',
] as const;
export type AssuranceRawReplayCheck = { id: 'replay_key_unique'; result: 'pass' | 'fail' | 'not_evaluated'; reason: typeof assuranceReplayReasons[number] };
export type LinkedAssuranceV1 = { profile: 'axiom-native-linked-assurance-v1'; history: AssuranceHistoryReference; technical_summary: AssuranceTechnicalSummary; evidence_trust: AssuranceLevel; roles: { role: string; proof_job_ids: string[]; proof_ids: string[]; recorded_checks: AssuranceCheck[]; current_policy_checks: AssuranceCheck[]; effective_level: AssuranceLevel; replay: { raw_v1_check: AssuranceRawReplayCheck; logical_execution_check: AssuranceRawReplayCheck; reservation_policy: 'axiom-native-eligible-first-v1'; reservation_eligible: boolean; check: { id: 'replay_key_unique'; result: 'pass' | 'fail' | 'not_evaluated'; reason_code: 'declared_frontier_no_conflict' | 'declared_frontier_conflict' | 'declared_frontier_incomplete' }; outcome: 'new' | 'duplicate' | 'conflict' | 'not_evaluated'; related_history: string | null; coverage_gap_count: number; whole_database_rollback_protected: false } }[]; authority: { governance_acceptance: false; blocking_authorized: false; production_approval: false; freshness_renewed: false } };
type AssuranceGroupDecision = Omit<LinkedAssuranceV1['roles'][number]['replay'], 'raw_v1_check' | 'reservation_policy'> & { reservation_policy: 'axiom-native-eligible-group-first-v3' };
export type AssuranceReplayGroup = { reference: string } & (
  { category: 'ci_v1_aggregate'; scope_profile: 'axiom-native-ci-v1-aggregate-replay-group-v1'; decision: AssuranceGroupDecision & { raw_v1_check: AssuranceRawReplayCheck } }
  | { category: 'native_composite_inputs'; scope_profile: 'axiom-native-composite-input-replay-v1'; decision: AssuranceGroupDecision & { kernel_v1_input_set_check: AssuranceRawReplayCheck } });
export type AssuranceProofDiagnostic = { job_id: string; proof_id: string; scope: 'direct_subject' | 'hash_transitive_archive_member' | 'legacy_statement_only'; recorded_checks: AssuranceCheck[]; current_policy_checks: AssuranceCheck[] };
export type LinkedAssuranceV2 = Omit<LinkedAssuranceV1, 'profile' | 'roles'> & {
  profile: 'axiom-native-linked-assurance-v2'; replay_groups: AssuranceReplayGroup[];
  coverage: { native_input_inventory_complete: boolean; typed_v1_groups_complete: boolean; ci_execution_complete: boolean };
  roles: { role: string; proof_job_ids: string[]; proof_ids: string[]; proof_diagnostics: AssuranceProofDiagnostic[]; model_checks: AssuranceCheck[]; effective_level: AssuranceLevel;
    replay: { base_check_result: 'pass' | 'fail' | 'not_evaluated'; check: { id: 'replay_key_unique'; result: 'pass' | 'fail' | 'not_evaluated'; reason_code: 'ci_groups_no_conflict' | 'ci_groups_conflict' | 'ci_groups_incomplete' }; ci_group_references: string[] }; input_group_references: string[] }[];
};
export type LinkedAssurance = LinkedAssuranceV1 | LinkedAssuranceV2;
export type HistoryCaptureResult = { profile: 'axiom-native-history-capture-v1'; history: AssuranceHistoryReference; source_id: string; revision: string; frontier_digest: string; inventory_complete: boolean; replay_context_complete: boolean; inventory_count: number; coverage_gap_count: number; scope: 'immutable_legacy_cutoff_plus_serialized_native_head'; governance_acceptance: false; blocking_authorized: false; whole_database_rollback_protected: false };
export type JoinedHistoryEvidenceReference = { profile: 'axiom-evidence-v1'; id: string; content_digest: { algorithm: 'sha512'; value: string } };
export type NativeManualJoinedHistory = { schema_version: 1; profile: typeof joinedManualHistoryProfile; repository_id: string; entries: { entry_kind: 'recorded_manual' | 'conflict'; conflict_reference: JoinedHistoryEvidenceReference | null; record_reference: JoinedHistoryEvidenceReference; recorded_report_at: string; recorded_intake_at: string; source_kind: 'verify_evidence' | 'assess_measured' | 'assess_consolidated'; source_parent_job_id: string; source_report_job_id: string; recorded_projection: { profile: 'axiom-native-joined-assurance-projection-v1'; source_profile: string; technical_summary: AssuranceTechnicalSummary; evidence_trust: AssuranceLevel; linked_assurance: LinkedAssurance }; authority: { official_latest: false; official_acceptance: false; governance_acceptance: false; blocking_authorized: false; producer_authority: false; freshness_renewed: false } }[]; next_cursor: string | null };

function assuranceFault(): never { throw new Error('assurance_response_invalid'); }
function assuranceObject(value: unknown): Record<string, unknown> { if (!value || typeof value !== 'object' || Array.isArray(value) || ![Object.prototype, null].includes(Object.getPrototypeOf(value))) assuranceFault(); return value as Record<string, unknown>; }
function assuranceShape(value: unknown, fields: string[]): Record<string, unknown> { const v = assuranceObject(value); if (Object.keys(v).sort().join('\0') !== fields.slice().sort().join('\0')) assuranceFault(); return v; }
function assuranceString(value: unknown, maximum = 1024): string { if (typeof value !== 'string' || !value || value.length > maximum || /[\u0000-\u001f\u007f]/.test(value)) assuranceFault(); return value; }
function assurancePattern(value: unknown, expression: RegExp): string { const v = assuranceString(value); if (!expression.test(v)) assuranceFault(); return v; }
function assurancePath(value: unknown, maximum = 1024): string {
  const path = assuranceString(value, maximum);
  if (path.startsWith('/') || /^[A-Za-z]:/.test(path) || path.includes('\\')
      || path.split('/').some(part => !part || part === '.' || part === '..')) assuranceFault();
  return path;
}
function assuranceSourcePath(value: unknown): string {
  const path = assurancePath(value, 512);
  if (/[:%?#\s]/.test(path) || path.split('/').length > 16 || path.split('/').includes('.git')) assuranceFault();
  return path;
}
function assuranceStream(value: unknown): AssuranceOriginalReference {
  const reference = assuranceOriginal(value);
  if (reference.profile !== 'axiom-original-stream-v1') assuranceFault();
  return reference;
}
function assuranceEvidence(value: unknown): AssuranceOriginalReference {
  const reference = assuranceOriginal(value);
  if (reference.profile !== 'axiom-evidence-v1') assuranceFault();
  return reference;
}
function assuranceNumber(value: unknown, maximum = 10000, minimum = 0): number { if (typeof value !== 'number' || !Number.isSafeInteger(value) || value < minimum || value > maximum) assuranceFault(); return value; }
function assuranceEnum<T extends string>(value: unknown, allowed: readonly T[]): T { if (typeof value !== 'string' || !allowed.includes(value as T)) assuranceFault(); return value as T; }
function assuranceArray(value: unknown, maximum: number): unknown[] { if (!Array.isArray(value) || value.length > maximum) assuranceFault(); return value; }
function assuranceStrings(value: unknown, maximum = 128): string[] { const rows = assuranceArray(value, maximum).map(v => assuranceString(v, 256)); if (new Set(rows).size !== rows.length) assuranceFault(); return rows; }
function assuranceTime(value: unknown): string { const v = assuranceString(value, 64); if (!/(Z|[+-]\d\d:\d\d)$/.test(v) || !Number.isFinite(Date.parse(v))) assuranceFault(); return v; }
function assuranceCursor(value: unknown): string | null { return value === null ? null : assuranceString(value, 8192); }
function assuranceRepository(value: unknown, repository: string): void { if (value !== repository || !/^repo_[a-f0-9]{128}$/.test(repository)) assuranceFault(); }
function assuranceJob(value: unknown): string { return assurancePattern(value, /^job_[a-f0-9]{32}$/); }
function assuranceRevision(value: unknown): string { return assurancePattern(value, /^(?:[a-f0-9]{40}|[a-f0-9]{64})$/); }
function assuranceDigest(value: unknown): { algorithm: 'sha512'; value: string } { const v = assuranceShape(value, ['algorithm', 'value']); if (v.algorithm !== 'sha512') assuranceFault(); return { algorithm: 'sha512', value: assurancePattern(v.value, /^[a-f0-9]{128}$/) }; }
function assuranceOriginal(value: unknown): AssuranceOriginalReference { const v = assuranceShape(value, ['profile', 'id']); return { profile: assuranceEnum(v.profile, ['axiom-evidence-v1', 'axiom-original-stream-v1']), id: assurancePattern(v.id, /^[a-f0-9]{32}$/) }; }
function assuranceFalse(value: unknown): false { if (value !== false) assuranceFault(); return false; }
function assuranceBounded(value: unknown, maximum: number): void { let nodes = 0; const active = new Set<object>(); function visit(v: unknown, depth: number) { if (++nodes > 200000 || depth > 32) assuranceFault(); if (v && typeof v === 'object') { if (active.has(v)) assuranceFault(); active.add(v); if (Array.isArray(v)) v.forEach(x => visit(x, depth + 1)); else Object.entries(assuranceObject(v)).forEach(([k, x]) => { if (k.length > 1024) assuranceFault(); visit(x, depth + 1); }); active.delete(v); } else if (typeof v === 'number' ? !Number.isFinite(v) : !['string', 'number', 'boolean'].includes(typeof v) && v !== null) assuranceFault(); } visit(value, 0); if (new TextEncoder().encode(JSON.stringify(value)).length > maximum) assuranceFault(); }
function assuranceHistoryRef(value: unknown): AssuranceHistoryReference { const v = assuranceShape(value, ['profile', 'id', 'digest', 'sequence', 'recorded_at', 'whole_database_rollback_protected']); if (v.profile !== 'axiom-native-assurance-history-v1') assuranceFault(); return { profile: 'axiom-native-assurance-history-v1', id: assurancePattern(v.id, /^hist_[a-f0-9]{64}$/), digest: assurancePattern(v.digest, /^[a-f0-9]{128}$/), sequence: assuranceNumber(v.sequence, Number.MAX_SAFE_INTEGER, 1), recorded_at: assuranceTime(v.recorded_at), whole_database_rollback_protected: assuranceFalse(v.whole_database_rollback_protected) }; }
function assuranceSummary(value: unknown): AssuranceTechnicalSummary { const seen = new Set<string>(); return assuranceArray(value, 256).map(row => { const v = assuranceShape(row, ['id', 'rating']); const id = assuranceString(v.id, 128); if (seen.has(id)) assuranceFault(); seen.add(id); return { id, rating: assuranceEnum(v.rating, ['pass', 'fail', 'not_tested', 'not_applicable', 'measured', 'partial', 'findings', 'gap', 'present', 'unknown']) }; }); }
function assuranceLevel(value: unknown): AssuranceLevel { return assuranceEnum(value, ['unverified', 'integrity_verified', 'provenance_verified', 'attested']); }
const recordedAssuranceCheckIds = ["legacy.trust_root_known", "legacy.attestation_signature_valid", "legacy.attestation_subject_matches", "legacy.attestation_context_matches", "legacy.unsigned_time_plausible", "legacy.root_eligible_at_observed_and_current_time", "producer.signature_valid", "producer.context_matches", "producer.subject_matches", "producer.job_association", "producer.tested_checkout_consistent", "producer.authority_known", "producer.authority_scope", "producer.authority_valid_at_capture_and_verification", "producer.independent_capture_time", "producer.issued_time_plausible"] as const;
const currentAssuranceCheckIds = ["current.authority_known", "current.authority_scope", "current.authority_valid_at_capture_and_verification", "current.record_admissible", "current.same_verified_public_key", "current.current_action_not_before_record"] as const;
const assuranceReasonCodes = ["recorded_legacy_check", "recorded_producer_check", "current_producer_policy", "independent_base_check", "required_proof_unavailable", "declared_frontier_no_conflict", "declared_frontier_conflict", "declared_frontier_incomplete", "unsupported_issuer_authority_scope", "current_policy_unavailable"] as const;
function assuranceChecks(value: unknown, allowed: readonly string[]): AssuranceCheck[] {
  const seen = new Set<string>();
  return assuranceArray(value, allowed.length).map(row => {
    const v = assuranceShape(row, ['id', 'result', 'reason_code']);
    const id = assuranceEnum(v.id, allowed);
    if (seen.has(id)) assuranceFault();
    seen.add(id);
    return { id, result: assuranceEnum(v.result, ['pass', 'fail', 'not_evaluated']), reason_code: assuranceEnum(v.reason_code, assuranceReasonCodes) };
  });
}
function assuranceRoleChecks(value: Record<string, unknown>) {
  const recorded_checks = assuranceChecks(value.recorded_checks, recordedAssuranceCheckIds);
  const current_policy_checks = assuranceChecks(value.current_policy_checks, currentAssuranceCheckIds);
  const legacy = recorded_checks.filter(row => row.id.startsWith('legacy.')).length;
  const producer = recorded_checks.filter(row => row.id.startsWith('producer.')).length;
  const proof_job_ids = assuranceStrings(value.proof_job_ids, 2).map(assuranceJob);
  const proof_ids = assuranceStrings(value.proof_ids, 2).map(id => assurancePattern(id, /^proof_[a-f0-9]{64}$/));
  if (![0, 6].includes(legacy) || ![0, 10].includes(producer) || current_policy_checks.length !== (producer ? 6 : 0)
      || proof_job_ids.length !== Number(legacy > 0) + Number(producer > 0) || proof_ids.length !== proof_job_ids.length) assuranceFault();
  return { recorded_checks, current_policy_checks, proof_job_ids, proof_ids };
}

const standardSubjects = ['vulnerability_scan_report', 'sbom_document', 'evaluated_artifact'];
const auditSubjects = ['dependency_audit_report', 'dependency_audit_execution'];
const producerSubjects = [...standardSubjects, ...auditSubjects];

export function validateAssuranceContracts(input: unknown, repository: string): AssuranceContracts {
  assuranceBounded(input, 128 * 1024); const v = assuranceShape(input, ['profile', 'repository_id', 'history_sources', 'families', 'proof_profiles', 'subject_kinds', 'services', 'limits']); if (v.profile !== 'axiom-native-assurance-contracts-v1') assuranceFault(); assuranceRepository(v.repository_id, repository);
  const sources = assuranceArray(v.history_sources, 32).map(row => { const x = assuranceShape(row, ['source_id', 'revision', 'source_profile']); return { source_id: assurancePattern(x.source_id, /^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/), revision: assuranceRevision(x.revision), source_profile: assuranceEnum(x.source_profile, ['pinned-git-tree-v1', 'admitted-package-manifest-v1']) }; }); if (new Set(sources.map(s => s.source_id)).size !== sources.length) assuranceFault();
  const families = assuranceArray(v.families, 4).map((row): AssuranceFamily => { const x = assuranceShape(row, ['kind', 'profile', 'scope', 'original_roles', 'proof_roles', 'producer_context_roles', 'staging_roles', 'compose_role', 'report_export_profile', 'manual_intake_profile']); const kind = assuranceEnum(x.kind, ['verify_evidence', 'assess_measured', 'assess_consolidated']); const profile = assuranceEnum(x.profile, [joinedStandaloneProfile, joinedMeasuredProfile, joinedConsolidatedProfile]); if ((kind === 'verify_evidence' ? joinedStandaloneProfile : kind === 'assess_measured' ? joinedMeasuredProfile : joinedConsolidatedProfile) !== profile || x.report_export_profile !== joinedReportProfile || x.manual_intake_profile !== joinedManualProfile) assuranceFault(); const originals = assuranceStrings(x.original_roles).map(role => assurancePath(role, 256)); const proofs = assuranceStrings(x.proof_roles).map(role => assurancePath(role, 256)); const producers = assuranceStrings(x.producer_context_roles).map(role => assurancePath(role, 256)); const staging = assuranceStrings(x.staging_roles).map(role => assurancePath(role, 256)); if (!originals.length) assuranceFault(); if (originals.slice().sort().join('\0') !== proofs.slice().sort().join('\0') || producers.some(r => !originals.includes(r))) assuranceFault(); const scope = x.scope === null ? null : assuranceEnum(x.scope, ['selected_measured', 'container_verified']); const compose = x.compose_role === null ? null : assuranceEnum(x.compose_role, ['compose']); if (kind === 'assess_measured' ? scope === null || compose !== null || staging.length !== 0 : scope !== null) assuranceFault(); if (kind === 'verify_evidence' && (compose !== null || staging.length !== 0 || originals.slice().sort().join('\0') !== 'scan\0subject')) assuranceFault(); if (kind === 'assess_consolidated' && (compose !== 'compose' || !originals.includes('compose') || staging.slice().sort().join('\0') !== originals.filter(r => r !== 'compose').sort().join('\0'))) assuranceFault(); return { kind, profile, scope, original_roles: originals, proof_roles: proofs, producer_context_roles: producers, staging_roles: staging, compose_role: compose, report_export_profile: joinedReportProfile, manual_intake_profile: joinedManualProfile }; });
  if (new Set(families.map(f => f.kind + ':' + f.scope)).size !== families.length) assuranceFault(); const limits = assuranceShape(v.limits, ['role_selectors', 'selector_bytes', 'reference_page']); if (limits.role_selectors !== 128 || limits.selector_bytes !== 32768 || limits.reference_page !== 20) assuranceFault(); const proof_profiles = assuranceStrings(v.proof_profiles, 3); if (proof_profiles.slice().sort().join('\0') !== ['native-legacy-subject-proof-v1', 'native-container-subject-proof-v1', 'native-producer-context-proof-v1'].sort().join('\0')) assuranceFault();
  const subject_kinds = assuranceStrings(v.subject_kinds, producerSubjects.length);
  const supported = subject_kinds.length === standardSubjects.length ? standardSubjects : producerSubjects;
  if (supported.length !== subject_kinds.length || !supported.every(kind => subject_kinds.includes(kind))) assuranceFault();
  const services = assuranceStrings(v.services, 5); if (services.slice().sort().join('\0') !== ['ha-sync', 'query-api', 'semantic-enrichment', 'world-model-chat', 'neo4j'].sort().join('\0')) assuranceFault();
  return { profile: 'axiom-native-assurance-contracts-v1', repository_id: repository, history_sources: sources, families, proof_profiles, subject_kinds, services, limits: { role_selectors: 128, selector_bytes: 32768, reference_page: 20 } };
}

export function validateAssuranceReference(input: unknown, repository: string, kind: AssuranceReferenceKind): AssuranceReference {
  assuranceBounded(input, 32 * 1024); const v = assuranceShape(input, ['job_id', 'repository_id', 'kind', 'state', 'created_at', 'profile', 'selector']); assuranceRepository(v.repository_id, repository); if (v.kind !== kind || !assuranceReferenceKinds.includes(kind) || v.state !== 'succeeded') assuranceFault(); const profile = v.profile === null ? null : assuranceString(v.profile, 128); let selector: Record<string, unknown>; const s = v.selector;
  if (kind === 'capture_ci_facts') { if (profile !== 'ci-provider-facts-capture-v1') assuranceFault(); const x = assuranceShape(s, ['run_id', 'attempt', 'revision', 'original_reference']); selector = { run_id: assuranceString(x.run_id, 128), attempt: assuranceNumber(x.attempt, 1000000, 1), revision: assuranceRevision(x.revision), original_reference: assuranceStream(x.original_reference) }; }
  else if (kind === 'capture_scm_source') { if (profile !== 'scm-source-capture-v1') assuranceFault(); const x = assuranceShape(s, ['commit', 'path', 'original_reference']); selector = { commit: assuranceRevision(x.commit), path: assuranceSourcePath(x.path), original_reference: assuranceStream(x.original_reference) }; }
  else if (kind === 'collect_ci' || kind === 'collect_ci_originals') { if (profile !== (kind === 'collect_ci' ? null : 'ci-original-archive-stream-v1')) assuranceFault(); const x = assuranceShape(s, ['run_id', 'attempt', 'revision', 'job_id', 'artifact_id', 'archive_reference', 'member_count']); selector = { run_id: assuranceString(x.run_id, 128), attempt: assuranceNumber(x.attempt, 1000000, 1), revision: assuranceRevision(x.revision), job_id: assuranceString(x.job_id, 128), artifact_id: assuranceString(x.artifact_id, 128), archive_reference: kind === 'collect_ci' ? assuranceEvidence(x.archive_reference) : assuranceStream(x.archive_reference), member_count: assuranceNumber(x.member_count) }; }
  else if (kind === 'verify_assurance_proof') { const x = assuranceShape(s, ['profile', 'subject_kind', 'service', 'subject', 'attestation', 'run_facts_job_id', 'source_job_id', 'proof_id']); const p = assuranceEnum(x.profile, ['native-legacy-subject-proof-v1', 'native-container-subject-proof-v1', 'native-producer-context-proof-v1']); if (profile !== p || (p === 'native-legacy-subject-proof-v1' && x.service !== null) || (p === 'native-container-subject-proof-v1' && x.service === null)) assuranceFault(); selector = { profile: p, subject_kind: assuranceEnum(x.subject_kind, p === 'native-producer-context-proof-v1' && x.service === null ? producerSubjects : standardSubjects), service: x.service === null ? null : assuranceEnum(x.service, ['ha-sync', 'query-api', 'semantic-enrichment', 'world-model-chat', 'neo4j']), subject: assuranceOriginal(x.subject), attestation: assuranceOriginal(x.attestation), run_facts_job_id: assuranceJob(x.run_facts_job_id), source_job_id: assuranceJob(x.source_job_id), proof_id: assurancePattern(x.proof_id, /^proof_[a-f0-9]{64}$/) }; }
  else if (kind === 'capture_assurance_history') { const x = assuranceShape(s, ['profile', 'source_id', 'revision', 'frontier_digest', 'inventory_complete', 'replay_context_complete']); if (profile !== 'axiom-native-history-capture-v1' || x.profile !== profile || typeof x.inventory_complete !== 'boolean' || typeof x.replay_context_complete !== 'boolean') assuranceFault(); selector = { profile, source_id: assurancePattern(x.source_id, /^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/), revision: assuranceRevision(x.revision), frontier_digest: assurancePattern(x.frontier_digest, /^[a-f0-9]{128}$/), inventory_complete: x.inventory_complete, replay_context_complete: x.replay_context_complete }; }
  else if (kind === 'assess_measured') { const x = assuranceShape(s, ['profile', 'scope', 'assessment_reference', 'linked_assurance_available']); if (typeof x.linked_assurance_available !== 'boolean' || profile !== x.profile) assuranceFault(); selector = { profile: assuranceEnum(x.profile, ['ha-cpswms-l1-measured-v2', joinedMeasuredProfile]), scope: assuranceEnum(x.scope, ['selected_measured', 'container_verified']), assessment_reference: assuranceEvidence(x.assessment_reference), linked_assurance_available: x.linked_assurance_available }; }
  else { const x = assuranceShape(s, ['export_profile', 'evaluation_job_id', 'artifact_count']); if (profile !== joinedReportProfile || x.export_profile !== joinedReportProfile) assuranceFault(); selector = { export_profile: joinedReportProfile, evaluation_job_id: assuranceJob(x.evaluation_job_id), artifact_count: assuranceNumber(x.artifact_count, 16) }; }
  return { job_id: assuranceJob(v.job_id), repository_id: repository, kind, state: 'succeeded', created_at: assuranceTime(v.created_at), profile, selector };
}

export function validateAssuranceReferencePage(input: unknown, repository: string, kind: AssuranceReferenceKind): AssuranceReferencePage { assuranceBounded(input, 128 * 1024); const v = assuranceShape(input, ['profile', 'repository_id', 'entries', 'next_cursor']); if (v.profile !== 'axiom-native-assurance-reference-page-v1') assuranceFault(); assuranceRepository(v.repository_id, repository); const entries = assuranceArray(v.entries, 20).map(row => validateAssuranceReference(row, repository, kind)); if (new Set(entries.map(e => e.job_id)).size !== entries.length) assuranceFault(); return { profile: 'axiom-native-assurance-reference-page-v1', repository_id: repository, entries, next_cursor: assuranceCursor(v.next_cursor) }; }
export function validateAssuranceMemberPage(input: unknown, repository: string, jobId: string): AssuranceMemberPage { assuranceBounded(input, 128 * 1024); const v = assuranceShape(input, ['profile', 'repository_id', 'capture_job_id', 'entries', 'next_cursor']); assuranceRepository(v.repository_id, repository); if (v.profile !== 'axiom-native-original-member-page-v1' || assuranceJob(v.capture_job_id) !== jobId) assuranceFault(); const names = new Set<string>(); const entries = assuranceArray(v.entries, 20).map(row => { const x = assuranceShape(row, ['member', 'reference', 'content_digest', 'sha256', 'size_bytes']); const member = assurancePath(x.member); if (names.has(member)) assuranceFault(); names.add(member); return { member, reference: assuranceOriginal(x.reference), content_digest: assuranceDigest(x.content_digest), sha256: x.sha256 === null ? null : assurancePattern(x.sha256, /^[a-f0-9]{64}$/), size_bytes: x.size_bytes === null ? null : assuranceNumber(x.size_bytes, Number.MAX_SAFE_INTEGER) }; }); return { profile: 'axiom-native-original-member-page-v1', repository_id: repository, capture_job_id: jobId, entries, next_cursor: assuranceCursor(v.next_cursor) }; }

function assuranceRawReplayCheck(input: unknown): AssuranceRawReplayCheck {
  const value = assuranceShape(input, ['id', 'result', 'reason']);
  if (value.id !== 'replay_key_unique') assuranceFault();
  const reason = assuranceEnum(value.reason, assuranceReplayReasons);
  const result = assuranceEnum(value.result, ['pass', 'fail', 'not_evaluated']);
  const expected = reason === assuranceReplayReasons[0] ? 'not_evaluated'
    : reason === assuranceReplayReasons[1] || reason === assuranceReplayReasons[2] ? 'fail' : 'pass';
  if (result !== expected) assuranceFault();
  return { id: 'replay_key_unique', result, reason };
}

function validateLinkedAssuranceV1(input: unknown): LinkedAssuranceV1 {
  assuranceBounded(input, 512 * 1024);
  const v = assuranceShape(input, ['profile', 'history', 'technical_summary', 'evidence_trust', 'roles', 'authority']);
  if (v.profile !== 'axiom-native-linked-assurance-v1') assuranceFault();
  const seen = new Set<string>();
  const roles = assuranceArray(v.roles, 128).map((row): LinkedAssuranceV1['roles'][number] => {
    const x = assuranceShape(row, ['role', 'proof_job_ids', 'proof_ids', 'recorded_checks', 'current_policy_checks', 'effective_level', 'replay']);
    const role = assuranceString(x.role, 256);
    if (seen.has(role)) assuranceFault();
    seen.add(role);
    const r = assuranceShape(x.replay, ['check', 'outcome', 'related_history', 'coverage_gap_count', 'whole_database_rollback_protected', 'raw_v1_check', 'logical_execution_check', 'reservation_policy', 'reservation_eligible']);
    const c = assuranceShape(r.check, ['id', 'result', 'reason_code']);
    if (c.id !== 'replay_key_unique' || r.reservation_policy !== 'axiom-native-eligible-first-v1' || typeof r.reservation_eligible !== 'boolean') assuranceFault();
    const raw = assuranceRawReplayCheck(r.raw_v1_check);
    const logical = assuranceRawReplayCheck(r.logical_execution_check);
    const result = assuranceEnum(c.result, ['pass', 'fail', 'not_evaluated']);
    const reason = assuranceEnum(c.reason_code, ['declared_frontier_no_conflict', 'declared_frontier_conflict', 'declared_frontier_incomplete']);
    if (reason !== (result === 'pass' ? 'declared_frontier_no_conflict' : result === 'fail' ? 'declared_frontier_conflict' : 'declared_frontier_incomplete')) assuranceFault();
    if ((raw.result === 'fail' || logical.result === 'fail') && result !== 'fail') assuranceFault();
    const gaps = assuranceNumber(r.coverage_gap_count, 1000000);
    const level = assuranceLevel(x.effective_level);
    if (r.reservation_eligible && (result !== 'pass' || gaps !== 0 || level !== 'attested')) assuranceFault();
    return { role, ...assuranceRoleChecks(x), effective_level: level, replay: {
      raw_v1_check: raw, logical_execution_check: logical,
      reservation_policy: 'axiom-native-eligible-first-v1', reservation_eligible: r.reservation_eligible,
      check: { id: 'replay_key_unique', result, reason_code: reason },
      outcome: assuranceEnum(r.outcome, ['new', 'duplicate', 'conflict', 'not_evaluated']),
      related_history: r.related_history === null ? null : assurancePattern(r.related_history, /^hist_[a-f0-9]{64}$/),
      coverage_gap_count: gaps, whole_database_rollback_protected: assuranceFalse(r.whole_database_rollback_protected),
    } };
  });
  const a = assuranceShape(v.authority, ['governance_acceptance', 'blocking_authorized', 'production_approval', 'freshness_renewed']);
  return { profile: 'axiom-native-linked-assurance-v1', history: assuranceHistoryRef(v.history), technical_summary: assuranceSummary(v.technical_summary), evidence_trust: assuranceLevel(v.evidence_trust), roles,
    authority: { governance_acceptance: assuranceFalse(a.governance_acceptance), blocking_authorized: assuranceFalse(a.blocking_authorized), production_approval: assuranceFalse(a.production_approval), freshness_renewed: assuranceFalse(a.freshness_renewed) } };
}
export const assuranceModelCheckIds = ['subject_identity_complete', 'content_digest_verified', 'producer_run_resolved', 'commit_matches_run', 'artifact_belongs_to_run', 'baseline_ref_resolved', 'freshness_evaluated', 'replay_key_unique', 'custody_recorded', 'attestation_signature_valid', 'attestation_issuer_trusted', 'attestation_subject_matches'] as const;
function assuranceCompleteChecks(input: unknown, ids: readonly string[], reason: string): AssuranceCheck[] {
  const seen = new Set<string>();
  const checks = assuranceArray(input, ids.length).map(row => {
    const v = assuranceShape(row, ['id', 'result', 'reason_code']); const id = assuranceEnum(v.id, ids);
    if (seen.has(id) || v.reason_code !== reason) assuranceFault(); seen.add(id);
    return { id, result: assuranceEnum(v.result, ['pass', 'fail', 'not_evaluated']), reason_code: reason };
  });
  if (checks.length !== ids.length) assuranceFault(); return checks;
}
function assuranceProofDiagnostic(input: unknown): AssuranceProofDiagnostic {
  const x = assuranceShape(input, ['job_id', 'proof_id', 'scope', 'recorded_checks', 'current_policy_checks']);
  const scope = assuranceEnum(x.scope, ['direct_subject', 'hash_transitive_archive_member', 'legacy_statement_only']);
  const legacy = scope === 'legacy_statement_only';
  const recorded_checks = assuranceCompleteChecks(x.recorded_checks, recordedAssuranceCheckIds.filter(id => id.startsWith(legacy ? 'legacy.' : 'producer.')), legacy ? 'recorded_legacy_check' : 'recorded_producer_check');
  const current = assuranceArray(x.current_policy_checks, legacy ? 0 : 6);
  const current_policy_checks = current.length ? assuranceCompleteChecks(current, currentAssuranceCheckIds, 'current_producer_policy') : [];
  return { job_id: assuranceJob(x.job_id), proof_id: assurancePattern(x.proof_id, /^proof_[a-f0-9]{64}$/), scope, recorded_checks, current_policy_checks };
}
function assuranceGroup(input: unknown): AssuranceReplayGroup {
  const g = assuranceShape(input, ['reference', 'category', 'scope_profile', 'decision']);
  const reference = assurancePattern(g.reference, /^grp_[a-f0-9]{64}$/);
  const category = assuranceEnum(g.category, ['ci_v1_aggregate', 'native_composite_inputs']);
  const ci = category === 'ci_v1_aggregate'; const rawKey = ci ? 'raw_v1_check' : 'kernel_v1_input_set_check';
  if (g.scope_profile !== (ci ? 'axiom-native-ci-v1-aggregate-replay-group-v1' : 'axiom-native-composite-input-replay-v1')) assuranceFault();
  const d = assuranceShape(g.decision, ['check', 'outcome', 'related_history', 'coverage_gap_count', 'whole_database_rollback_protected', rawKey, 'logical_execution_check', 'reservation_policy', 'reservation_eligible']);
  if (d.reservation_policy !== 'axiom-native-eligible-group-first-v3' || typeof d.reservation_eligible !== 'boolean') assuranceFault();
  const raw = assuranceRawReplayCheck(d[rawKey]); const logical = assuranceRawReplayCheck(d.logical_execution_check);
  const c = assuranceShape(d.check, ['id', 'result', 'reason_code']); if (c.id !== 'replay_key_unique') assuranceFault();
  const result = assuranceEnum(c.result, ['pass', 'fail', 'not_evaluated']);
  const reason_code = assuranceEnum(c.reason_code, ['declared_frontier_no_conflict', 'declared_frontier_conflict', 'declared_frontier_incomplete']);
  const gaps = assuranceNumber(d.coverage_gap_count, 1000000);
  const expected = raw.result === 'fail' || logical.result === 'fail' ? 'fail' : gaps || raw.result === 'not_evaluated' || logical.result === 'not_evaluated' ? 'not_evaluated' : 'pass';
  if (result !== expected || reason_code !== (result === 'pass' ? 'declared_frontier_no_conflict' : result === 'fail' ? 'declared_frontier_conflict' : 'declared_frontier_incomplete')) assuranceFault();
  const outcome = assuranceEnum(d.outcome, ['new', 'duplicate', 'conflict', 'not_evaluated']);
  if ((result === 'pass' && !['new', 'duplicate'].includes(outcome)) || (result === 'fail' && outcome !== 'conflict') || (result === 'not_evaluated' && outcome !== 'not_evaluated')) assuranceFault();
  if (d.reservation_eligible && (!ci || result !== 'pass' || gaps !== 0)) assuranceFault();
  const decision: AssuranceGroupDecision = { check: { id: 'replay_key_unique', result, reason_code }, outcome,
    related_history: d.related_history === null ? null : assurancePattern(d.related_history, /^hist_[a-f0-9]{64}$/),
    coverage_gap_count: gaps, whole_database_rollback_protected: assuranceFalse(d.whole_database_rollback_protected),
    logical_execution_check: logical, reservation_policy: 'axiom-native-eligible-group-first-v3', reservation_eligible: d.reservation_eligible };
  return ci ? { reference, category: 'ci_v1_aggregate', scope_profile: 'axiom-native-ci-v1-aggregate-replay-group-v1', decision: { ...decision, raw_v1_check: raw } }
    : { reference, category: 'native_composite_inputs', scope_profile: 'axiom-native-composite-input-replay-v1', decision: { ...decision, kernel_v1_input_set_check: raw } };
}
function validateLinkedAssuranceV2(input: unknown): LinkedAssuranceV2 {
  assuranceBounded(input, 512 * 1024);
  const v = assuranceShape(input, ['profile', 'history', 'technical_summary', 'evidence_trust', 'roles', 'authority', 'replay_groups', 'coverage']);
  if (v.profile !== 'axiom-native-linked-assurance-v2') assuranceFault();
  const replay_groups = assuranceArray(v.replay_groups, 4).map(assuranceGroup);
  const groups = new Map(replay_groups.map(g => [g.reference, g])); if (groups.size !== replay_groups.length) assuranceFault();
  const references = (input: unknown, category: AssuranceReplayGroup['category']) => assuranceStrings(input, 2).map(ref => {
    const value = assurancePattern(ref, /^grp_[a-f0-9]{64}$/); if (groups.get(value)?.category !== category) assuranceFault(); return value;
  });
  const seen = new Set<string>();
  const roles = assuranceArray(v.roles, 119).map((input): LinkedAssuranceV2['roles'][number] => {
    const x = assuranceShape(input, ['role', 'proof_job_ids', 'proof_ids', 'proof_diagnostics', 'model_checks', 'effective_level', 'replay', 'input_group_references']);
    const role = assuranceString(x.role, 256); if (seen.has(role)) assuranceFault(); seen.add(role);
    const proof_diagnostics = assuranceArray(x.proof_diagnostics, 4).map(assuranceProofDiagnostic);
    const proof_job_ids = assuranceStrings(x.proof_job_ids, 4).map(assuranceJob);
    const proof_ids = assuranceStrings(x.proof_ids, 4).map(id => assurancePattern(id, /^proof_[a-f0-9]{64}$/));
    if (JSON.stringify(proof_job_ids) !== JSON.stringify(proof_diagnostics.map(p => p.job_id)) || JSON.stringify(proof_ids) !== JSON.stringify(proof_diagnostics.map(p => p.proof_id))) assuranceFault();
    const model_checks = assuranceCompleteChecks(x.model_checks, assuranceModelCheckIds, 'joined_model_check');
    const r = assuranceShape(x.replay, ['check', 'base_check_result', 'ci_group_references']);
    const ci_group_references = references(r.ci_group_references, 'ci_v1_aggregate');
    const c = assuranceShape(r.check, ['id', 'result', 'reason_code']);
    const base_check_result = assuranceEnum(r.base_check_result, ['pass', 'fail', 'not_evaluated']);
    const results = ci_group_references.map(ref => groups.get(ref)!.decision.check.result);
    const expected = base_check_result === 'fail' || results.includes('fail') ? 'fail' : !results.length || results.includes('not_evaluated') ? 'not_evaluated' : 'pass';
    const result = assuranceEnum(c.result, ['pass', 'fail', 'not_evaluated']);
    const reason_code = assuranceEnum(c.reason_code, ['ci_groups_no_conflict', 'ci_groups_conflict', 'ci_groups_incomplete']);
    if (c.id !== 'replay_key_unique' || result !== expected || reason_code !== (result === 'pass' ? 'ci_groups_no_conflict' : result === 'fail' ? 'ci_groups_conflict' : 'ci_groups_incomplete') || model_checks.find(c => c.id === 'replay_key_unique')!.result !== result) assuranceFault();
    return { role, proof_job_ids, proof_ids, proof_diagnostics, model_checks, effective_level: assuranceLevel(x.effective_level),
      replay: { base_check_result, check: { id: 'replay_key_unique', result, reason_code }, ci_group_references }, input_group_references: references(x.input_group_references, 'native_composite_inputs') };
  });
  for (const group of replay_groups) if (group.decision.reservation_eligible) {
    const members = roles.filter(role => role.replay.ci_group_references.includes(group.reference));
    if (!members.length || members.some(role => role.effective_level !== 'attested' || role.model_checks.some(c => c.result !== 'pass')
      || !role.proof_diagnostics.some(p => p.scope !== 'legacy_statement_only')
      || role.proof_diagnostics.some(p => p.recorded_checks.some(c => c.result !== 'pass') || (p.scope !== 'legacy_statement_only' && (p.current_policy_checks.length !== 6 || p.current_policy_checks.some(c => c.result !== 'pass')))))) assuranceFault();
  }
  const cov = assuranceShape(v.coverage, ['native_input_inventory_complete', 'typed_v1_groups_complete', 'ci_execution_complete']);
  if (typeof cov.native_input_inventory_complete !== 'boolean' || typeof cov.typed_v1_groups_complete !== 'boolean' || typeof cov.ci_execution_complete !== 'boolean') assuranceFault();
  const a = assuranceShape(v.authority, ['governance_acceptance', 'blocking_authorized', 'production_approval', 'freshness_renewed']);
  return { profile: 'axiom-native-linked-assurance-v2', history: assuranceHistoryRef(v.history), technical_summary: assuranceSummary(v.technical_summary), evidence_trust: assuranceLevel(v.evidence_trust), roles, replay_groups,
    coverage: { native_input_inventory_complete: cov.native_input_inventory_complete, typed_v1_groups_complete: cov.typed_v1_groups_complete, ci_execution_complete: cov.ci_execution_complete },
    authority: { governance_acceptance: assuranceFalse(a.governance_acceptance), blocking_authorized: assuranceFalse(a.blocking_authorized), production_approval: assuranceFalse(a.production_approval), freshness_renewed: assuranceFalse(a.freshness_renewed) } };
}
export function validateLinkedAssurance(input: unknown): LinkedAssurance {
  return assuranceObject(input).profile === 'axiom-native-linked-assurance-v2' ? validateLinkedAssuranceV2(input) : validateLinkedAssuranceV1(input);
}

export function validateHistoryCaptureResult(input: unknown, repository: string): HistoryCaptureResult { assuranceBounded(input, 128 * 1024); if (!/^repo_[a-f0-9]{128}$/.test(repository)) assuranceFault(); const v = assuranceShape(input, ['profile', 'history', 'source_id', 'revision', 'frontier_digest', 'inventory_complete', 'replay_context_complete', 'inventory_count', 'coverage_gap_count', 'scope', 'governance_acceptance', 'blocking_authorized', 'whole_database_rollback_protected']); if (v.profile !== 'axiom-native-history-capture-v1' || v.scope !== 'immutable_legacy_cutoff_plus_serialized_native_head' || typeof v.inventory_complete !== 'boolean' || typeof v.replay_context_complete !== 'boolean') assuranceFault(); return { profile: 'axiom-native-history-capture-v1', history: assuranceHistoryRef(v.history), source_id: assurancePattern(v.source_id, /^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/), revision: assuranceRevision(v.revision), frontier_digest: assurancePattern(v.frontier_digest, /^[a-f0-9]{128}$/), inventory_complete: v.inventory_complete, replay_context_complete: v.replay_context_complete, inventory_count: assuranceNumber(v.inventory_count, 20000), coverage_gap_count: assuranceNumber(v.coverage_gap_count, 1000000), scope: 'immutable_legacy_cutoff_plus_serialized_native_head', governance_acceptance: assuranceFalse(v.governance_acceptance), blocking_authorized: assuranceFalse(v.blocking_authorized), whole_database_rollback_protected: assuranceFalse(v.whole_database_rollback_protected) }; }
function joinedHistoryEvidence(value: unknown): JoinedHistoryEvidenceReference {
  const r = assuranceShape(value, ['profile', 'id', 'content_digest']);
  if (r.profile !== 'axiom-evidence-v1') assuranceFault();
  return { profile: 'axiom-evidence-v1', id: assurancePattern(r.id, /^[a-f0-9]{32}$/), content_digest: assuranceDigest(r.content_digest) };
}

export function validateNativeManualJoinedHistory(input: unknown, repository: string): NativeManualJoinedHistory {
  assuranceBounded(input, 5 * 1024 * 1024);
  const v = assuranceShape(input, ['schema_version', 'profile', 'repository_id', 'entries', 'next_cursor']);
  if (v.schema_version !== 1 || v.profile !== joinedManualHistoryProfile) assuranceFault();
  assuranceRepository(v.repository_id, repository);
  const pairs = new Set<string>(), receipts = new Map<string, string>();
  const retainIdentity = (ref: JoinedHistoryEvidenceReference) => {
    const known = receipts.get(ref.id);
    if (known !== undefined && known !== ref.content_digest.value) assuranceFault();
    receipts.set(ref.id, ref.content_digest.value);
  };
  const entries = assuranceArray(v.entries, 20).map((row): NativeManualJoinedHistory['entries'][number] => {
    assuranceBounded(row, 512 * 1024);
    const x = assuranceShape(row, ['entry_kind', 'conflict_reference', 'record_reference', 'recorded_report_at', 'recorded_intake_at', 'source_kind', 'source_parent_job_id', 'source_report_job_id', 'recorded_projection', 'authority']);
    const entry_kind = assuranceEnum(x.entry_kind, ['recorded_manual', 'conflict']);
    const record = joinedHistoryEvidence(x.record_reference);
    const conflict = x.conflict_reference === null ? null : joinedHistoryEvidence(x.conflict_reference);
    if ((entry_kind === 'recorded_manual') !== (conflict === null) || conflict?.id === record.id) assuranceFault();
    retainIdentity(record); if (conflict) retainIdentity(conflict);
    const pair = record.id + ':' + (conflict?.id ?? '');
    if (pairs.has(pair)) assuranceFault(); pairs.add(pair);
    const projection = assuranceShape(x.recorded_projection, ['profile', 'source_profile', 'technical_summary', 'evidence_trust', 'linked_assurance']);
    if (projection.profile !== 'axiom-native-joined-assurance-projection-v1') assuranceFault();
    const kind = assuranceEnum(x.source_kind, ['verify_evidence', 'assess_measured', 'assess_consolidated']);
    const profile = assuranceEnum(projection.source_profile, [joinedStandaloneProfile, joinedMeasuredProfile, joinedConsolidatedProfile]);
    if ((kind === 'verify_evidence' ? joinedStandaloneProfile : kind === 'assess_measured' ? joinedMeasuredProfile : joinedConsolidatedProfile) !== profile) assuranceFault();
    const linked = validateLinkedAssurance(projection.linked_assurance);
    const summary = assuranceSummary(projection.technical_summary);
    const trust = assuranceLevel(projection.evidence_trust);
    if (trust !== linked.evidence_trust || JSON.stringify(summary) !== JSON.stringify(linked.technical_summary)) assuranceFault();
    const a = assuranceShape(x.authority, ['official_latest', 'official_acceptance', 'governance_acceptance', 'blocking_authorized', 'producer_authority', 'freshness_renewed']);
    return { entry_kind, conflict_reference: conflict, record_reference: record,
      recorded_report_at: assuranceTime(x.recorded_report_at), recorded_intake_at: assuranceTime(x.recorded_intake_at),
      source_kind: kind, source_parent_job_id: assuranceJob(x.source_parent_job_id), source_report_job_id: assuranceJob(x.source_report_job_id),
      recorded_projection: { profile: 'axiom-native-joined-assurance-projection-v1', source_profile: profile, technical_summary: summary, evidence_trust: trust, linked_assurance: linked },
      authority: { official_latest: assuranceFalse(a.official_latest), official_acceptance: assuranceFalse(a.official_acceptance), governance_acceptance: assuranceFalse(a.governance_acceptance), blocking_authorized: assuranceFalse(a.blocking_authorized), producer_authority: assuranceFalse(a.producer_authority), freshness_renewed: assuranceFalse(a.freshness_renewed) } };
  });
  return { schema_version: 1, profile: joinedManualHistoryProfile, repository_id: repository, entries, next_cursor: assuranceCursor(v.next_cursor) };
}
